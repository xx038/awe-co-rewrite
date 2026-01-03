"""
Firebase-Backed Upload Queue

Implements a distributed, persistent upload queue using Firebase Realtime Database.
Supports atomic task claiming, retry logic, and multi-worker coordination.
"""

import secrets
from typing import Optional, List
from datetime import datetime

from firebase_admin import db

from models.queue_task import UploadTask, QueueStats
from database.schema import FirebaseSchema
from integrations.firebase.client import FirebaseClient, ensure_firebase_initialized
from shared.logger import get_logger
from shared.constants import TaskStatus, TaskPriority, MAX_TASK_RETRIES
from core.exceptions import QueueError

logger = get_logger(__name__)


class UploadQueue:
    """
    Firebase-backed upload queue with atomic operations

    Provides distributed task queue with:
    - Atomic task claiming via Firebase transactions
    - Automatic retry for failed tasks
    - Priority-based task ordering
    - Worker assignment tracking
    """

    def __init__(self):
        """Initialize upload queue"""
        ensure_firebase_initialized()
        self.queue_ref = FirebaseClient.get_database_ref("upload_queue")
        logger.info("Upload queue initialized")

    async def enqueue(
        self,
        guild_id: int,
        folder_name: str,
        file_path: str,
        file_hash: str,
        priority: TaskPriority = TaskPriority.NORMAL
    ) -> str:
        """
        Add upload task to queue

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name (for channel mapping)
            file_path: Path to file
            file_hash: SHA256 hash of file
            priority: Task priority (default: NORMAL)

        Returns:
            Task ID

        Raises:
            QueueError: If enqueue fails
        """
        try:
            # Generate unique task ID
            task_id = f"task-{secrets.token_urlsafe(16)}"

            # Create task
            task = UploadTask(
                task_id=task_id,
                guild_id=guild_id,
                folder_name=folder_name,
                file_path=file_path,
                file_hash=file_hash,
                priority=priority,
                status=TaskStatus.PENDING
            )

            # Store in Firebase
            task_ref = self.queue_ref.child(task_id)
            task_ref.set(task.to_dict())

            logger.info(
                f"Enqueued task {task_id}",
                guild_id=guild_id,
                folder=folder_name,
                file=file_path,
                priority=priority.name
            )

            return task_id

        except Exception as e:
            logger.error(f"Failed to enqueue task: {e}", exc_info=True)
            raise QueueError(f"Failed to enqueue upload task: {e}")

    async def dequeue(self, instance_id: str) -> Optional[UploadTask]:
        """
        Claim next task from queue (atomic operation)

        Uses Firebase transaction to atomically:
        1. Find first pending task (ordered by priority desc, created_at asc)
        2. Mark as processing and assign to this instance
        3. Return task

        Args:
            instance_id: Worker instance ID claiming the task

        Returns:
            UploadTask if available, None if queue empty
        """
        try:
            # Query pending tasks ordered by priority (desc) and created_at (asc)
            pending_tasks = (
                self.queue_ref
                .order_by_child("status")
                .equal_to(TaskStatus.PENDING.value)
                .limit_to_first(10)  # Get first 10 to allow priority sorting
                .get()
            )

            if not pending_tasks:
                return None

            # Sort by priority (desc) then created_at (asc)
            sorted_tasks = sorted(
                pending_tasks.items(),
                key=lambda x: (
                    -x[1].get('priority', TaskPriority.NORMAL.value),  # Higher priority first
                    x[1].get('created_at', '')  # Older tasks first
                )
            )

            # Try to claim first task
            for task_id, task_data in sorted_tasks:
                claimed = await self._claim_task_atomic(task_id, instance_id)
                if claimed:
                    task_data['task_id'] = task_id
                    task = UploadTask.from_dict(task_data)
                    logger.info(
                        f"Claimed task {task_id}",
                        instance_id=instance_id,
                        guild_id=task.guild_id,
                        folder=task.folder_name
                    )
                    return task

            # All tasks already claimed by other workers
            return None

        except Exception as e:
            logger.error(f"Failed to dequeue task: {e}", exc_info=True)
            return None

    async def _claim_task_atomic(self, task_id: str, instance_id: str) -> bool:
        """
        Atomically claim a task using Firebase transaction

        Args:
            task_id: Task ID to claim
            instance_id: Instance claiming the task

        Returns:
            True if claimed successfully, False if already claimed
        """
        task_ref = self.queue_ref.child(task_id)

        def claim_transaction(current_value):
            """Transaction function to claim task"""
            if current_value is None:
                return None  # Task doesn't exist

            if current_value.get('status') != TaskStatus.PENDING.value:
                return None  # Task no longer pending

            # Claim the task
            current_value['status'] = TaskStatus.PROCESSING.value
            current_value['assigned_to'] = instance_id
            current_value['started_at'] = datetime.utcnow().isoformat() + 'Z'

            return current_value

        try:
            result = task_ref.transaction(claim_transaction)
            return result is not None and result.get('status') == TaskStatus.PROCESSING.value
        except Exception as e:
            logger.error(f"Transaction failed for task {task_id}: {e}")
            return False

    async def mark_completed(self, task_id: str) -> bool:
        """
        Mark task as completed and remove from queue

        Args:
            task_id: Task ID

        Returns:
            True if marked successfully
        """
        try:
            task_ref = self.queue_ref.child(task_id)
            task_data = task_ref.get()

            if not task_data:
                logger.warning(f"Task {task_id} not found")
                return False

            # Update status
            task_ref.update({
                'status': TaskStatus.COMPLETED.value,
                'completed_at': datetime.utcnow().isoformat() + 'Z'
            })

            logger.info(f"Task {task_id} marked as completed")

            # Optionally delete completed tasks after some time
            # For now, keep them for audit trail
            # task_ref.delete()

            return True

        except Exception as e:
            logger.error(f"Failed to mark task {task_id} as completed: {e}")
            return False

    async def mark_failed(self, task_id: str, error: str) -> bool:
        """
        Mark task as failed

        If attempts < MAX_TASK_RETRIES, status is reset to pending for retry.
        Otherwise, marked as permanently failed.

        Args:
            task_id: Task ID
            error: Error message

        Returns:
            True if marked successfully
        """
        try:
            task_ref = self.queue_ref.child(task_id)
            task_data = task_ref.get()

            if not task_data:
                logger.warning(f"Task {task_id} not found")
                return False

            attempts = task_data.get('attempts', 0) + 1

            if attempts < MAX_TASK_RETRIES:
                # Retry: reset to pending
                task_ref.update({
                    'status': TaskStatus.PENDING.value,
                    'assigned_to': None,
                    'attempts': attempts,
                    'last_error': error
                })
                logger.warning(
                    f"Task {task_id} failed (attempt {attempts}/{MAX_TASK_RETRIES}), will retry",
                    error=error
                )
            else:
                # Permanent failure
                task_ref.update({
                    'status': TaskStatus.FAILED.value,
                    'attempts': attempts,
                    'last_error': error,
                    'completed_at': datetime.utcnow().isoformat() + 'Z'
                })
                logger.error(
                    f"Task {task_id} permanently failed after {attempts} attempts",
                    error=error
                )

            return True

        except Exception as e:
            logger.error(f"Failed to mark task {task_id} as failed: {e}")
            return False

    async def get_stats(self) -> QueueStats:
        """
        Get upload queue statistics

        Returns:
            QueueStats with counts for each status
        """
        try:
            all_tasks = self.queue_ref.get()

            if not all_tasks:
                return QueueStats()

            stats = QueueStats()

            for task_id, task_data in all_tasks.items():
                status = task_data.get('status', TaskStatus.PENDING.value)

                if status == TaskStatus.PENDING.value:
                    stats.pending += 1
                elif status == TaskStatus.PROCESSING.value:
                    stats.processing += 1
                elif status == TaskStatus.COMPLETED.value:
                    stats.completed += 1
                elif status == TaskStatus.FAILED.value:
                    stats.failed += 1

            return stats

        except Exception as e:
            logger.error(f"Failed to get queue stats: {e}")
            return QueueStats()

    async def get_tasks_by_worker(self, instance_id: str) -> List[UploadTask]:
        """
        Get all tasks assigned to a worker

        Args:
            instance_id: Worker instance ID

        Returns:
            List of tasks assigned to this worker
        """
        try:
            tasks = (
                self.queue_ref
                .order_by_child("assigned_to")
                .equal_to(instance_id)
                .get()
            )

            if not tasks:
                return []

            result = []
            for task_id, task_data in tasks.items():
                task_data['task_id'] = task_id
                result.append(UploadTask.from_dict(task_data))

            return result

        except Exception as e:
            logger.error(f"Failed to get tasks for worker {instance_id}: {e}")
            return []

    async def reassign_worker_tasks(self, dead_worker_id: str) -> int:
        """
        Reassign all tasks from a dead worker back to pending

        Args:
            dead_worker_id: Instance ID of dead worker

        Returns:
            Number of tasks reassigned
        """
        try:
            tasks = await self.get_tasks_by_worker(dead_worker_id)

            count = 0
            for task in tasks:
                if task.status == TaskStatus.PROCESSING:
                    task_ref = self.queue_ref.child(task.task_id)
                    task_ref.update({
                        'status': TaskStatus.PENDING.value,
                        'assigned_to': None
                    })
                    count += 1

            logger.info(
                f"Reassigned {count} tasks from dead worker {dead_worker_id}",
                dead_worker=dead_worker_id,
                tasks_reassigned=count
            )

            return count

        except Exception as e:
            logger.error(f"Failed to reassign tasks from {dead_worker_id}: {e}")
            return 0
