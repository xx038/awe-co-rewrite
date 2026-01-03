"""
Upload Consumer

Processes upload queue and executes Discord uploads.
Runs as background task in worker bot instances.
"""

import asyncio
from pathlib import Path
from typing import Optional
from datetime import datetime

from config import Config
from shared.logger import get_logger
from shared.constants import TaskStatus, QUEUE_POLL_INTERVAL
from core.exceptions import UploadError, ConsumerError
from upload.queue import UploadQueue
from models.queue_task import UploadTask
from database.repositories.upload_repository import UploadRepository
from integrations.discord.channel_manager import ChannelManager
from upload.uploader import MediaUploader

logger = get_logger(__name__)


class UploadConsumer:
    """
    Upload queue consumer

    Continuously polls queue for pending tasks and executes uploads.
    Runs as background task in each worker instance.

    Workflow:
    1. Dequeue task (atomic claim)
    2. Get/create channel for folder
    3. Get/create webhook
    4. Upload file via MediaUploader
    5. Record upload in repository
    6. Delete file if configured
    7. Mark task completed
    """

    def __init__(
        self,
        instance_id: str,
        bot,
        upload_repository: UploadRepository,
        channel_manager: ChannelManager,
        uploader: MediaUploader
    ):
        """
        Initialize upload consumer

        Args:
            instance_id: Worker instance ID
            bot: Discord bot instance
            upload_repository: Repository for recording uploads
            channel_manager: Manager for channel/webhook operations
            uploader: Media uploader for Discord uploads
        """
        self.instance_id = instance_id
        self.bot = bot
        self.queue = UploadQueue()
        self.upload_repo = upload_repository
        self.channel_manager = channel_manager
        self.uploader = uploader
        self.running = False
        self._task: Optional[asyncio.Task] = None
        self._current_task: Optional[UploadTask] = None
        self._stats = {
            "processed": 0,
            "completed": 0,
            "failed": 0,
            "started_at": None
        }
        logger.info(f"Upload consumer initialized", instance_id=instance_id)

    async def start(self):
        """Start consumer background task"""
        if self.running:
            logger.warning("Consumer already running")
            return

        self.running = True
        self._stats["started_at"] = datetime.utcnow()
        self._task = asyncio.create_task(self._consume_loop())
        logger.info(f"Upload consumer started", instance_id=self.instance_id)

    async def stop(self):
        """Stop consumer gracefully"""
        if not self.running:
            return

        logger.info("Stopping upload consumer...")
        self.running = False

        # Wait for current task to complete (with timeout)
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=30.0)
            except asyncio.TimeoutError:
                logger.warning("Consumer stop timeout, cancelling task")
                self._task.cancel()

        logger.info(
            "Upload consumer stopped",
            processed=self._stats["processed"],
            completed=self._stats["completed"],
            failed=self._stats["failed"]
        )

    async def _consume_loop(self):
        """Main consumer loop"""
        logger.info(f"Consumer loop started", instance_id=self.instance_id)

        while self.running:
            try:
                # Dequeue task (atomic claim)
                task = await self.queue.dequeue(self.instance_id)

                if task:
                    self._current_task = task
                    self._stats["processed"] += 1

                    logger.info(
                        f"Processing task {task.task_id}",
                        guild_id=task.guild_id,
                        folder=task.folder_name,
                        file=Path(task.file_path).name,
                        attempt=task.attempts + 1
                    )

                    # Process task
                    success = await self._process_task(task)

                    if success:
                        self._stats["completed"] += 1
                    else:
                        self._stats["failed"] += 1

                    self._current_task = None

                else:
                    # Queue empty, wait before polling again
                    await asyncio.sleep(QUEUE_POLL_INTERVAL)

            except asyncio.CancelledError:
                logger.info("Consumer loop cancelled")
                break
            except Exception as e:
                logger.error(f"Consumer loop error: {e}", exc_info=True)
                await asyncio.sleep(5)  # Back off on error

        logger.info("Consumer loop exited")

    async def _process_task(self, task: UploadTask) -> bool:
        """
        Process single upload task

        Args:
            task: UploadTask to process

        Returns:
            True if successful, False if failed
        """
        try:
            # Get guild
            guild = self.bot.get_guild(task.guild_id)
            if not guild:
                error = f"Guild {task.guild_id} not found"
                logger.error(error, task_id=task.task_id)
                await self.queue.mark_failed(task.task_id, error)
                return False

            # Check file still exists
            if not Path(task.file_path).exists():
                error = f"File not found: {task.file_path}"
                logger.error(error, task_id=task.task_id)
                await self.queue.mark_failed(task.task_id, error)
                return False

            # Get or create channel for folder
            channel = await self.channel_manager.get_or_create_channel(
                guild=guild,
                folder_name=task.folder_name
            )

            if not channel:
                error = f"Failed to get/create channel for folder: {task.folder_name}"
                logger.error(error, task_id=task.task_id)
                await self.queue.mark_failed(task.task_id, error)
                return False

            # Get or create webhook
            webhook = await self.channel_manager.get_or_create_webhook(channel)

            if not webhook:
                error = f"Failed to get/create webhook for channel: {channel.name}"
                logger.error(error, task_id=task.task_id)
                await self.queue.mark_failed(task.task_id, error)
                return False

            # Upload file
            logger.info(
                f"Uploading file: {Path(task.file_path).name}",
                task_id=task.task_id,
                channel=channel.name,
                guild=guild.name
            )

            upload_result = await self.uploader.upload_file(
                file_path=task.file_path,
                webhook=webhook,
                folder_name=task.folder_name
            )

            if not upload_result["success"]:
                error = upload_result.get("error", "Unknown upload error")
                logger.error(
                    f"Upload failed: {error}",
                    task_id=task.task_id,
                    file=Path(task.file_path).name
                )
                await self.queue.mark_failed(task.task_id, error)
                return False

            # Record upload in repository
            await self.upload_repo.record_upload(
                guild_id=task.guild_id,
                folder_name=task.folder_name,
                file_path=task.file_path,
                file_hash=task.file_hash,
                file_size=Path(task.file_path).stat().st_size,
                channel_id=channel.id,
                message_id=upload_result.get("message_id"),
                uploaded_by=self.instance_id
            )

            # Delete file if configured
            if Config.DELETE_AFTER_UPLOAD:
                try:
                    Path(task.file_path).unlink()
                    logger.info(
                        f"Deleted file after upload: {Path(task.file_path).name}",
                        task_id=task.task_id
                    )
                except Exception as e:
                    logger.warning(
                        f"Failed to delete file: {e}",
                        task_id=task.task_id,
                        file=task.file_path
                    )

            # Mark task completed
            await self.queue.mark_completed(task.task_id)

            logger.info(
                f"Task completed successfully: {task.task_id}",
                file=Path(task.file_path).name,
                folder=task.folder_name,
                message_id=upload_result.get("message_id")
            )

            return True

        except Exception as e:
            error = f"Task processing error: {str(e)}"
            logger.error(
                error,
                task_id=task.task_id,
                file=task.file_path,
                exc_info=True
            )
            await self.queue.mark_failed(task.task_id, error)
            return False

    def get_stats(self) -> dict:
        """
        Get consumer statistics

        Returns:
            Dict with stats
        """
        stats = self._stats.copy()
        stats["running"] = self.running
        stats["current_task"] = None

        if self._current_task:
            stats["current_task"] = {
                "task_id": self._current_task.task_id,
                "folder": self._current_task.folder_name,
                "file": Path(self._current_task.file_path).name
            }

        return stats

    def get_current_task_count(self) -> int:
        """
        Get number of currently processing tasks

        Returns:
            1 if processing task, 0 otherwise
        """
        return 1 if self._current_task else 0
