"""
Worker Repository

Manages worker instance registration, heartbeats, and health monitoring.
"""

from typing import Dict, List, Optional
from datetime import datetime, timedelta

from database.repositories.base_repository import BaseRepository
from shared.logger import get_logger
from shared.constants import WorkerStatus, HEARTBEAT_TIMEOUT

logger = get_logger(__name__)


class WorkerRepository(BaseRepository):
    """
    Worker repository for managing worker instances

    Firebase structure:
    coordination/workers/{instance_id} = {
        instance_id, status, started_at, last_heartbeat,
        current_tasks, guild_ids, hostname
    }
    """

    def __init__(self):
        """Initialize worker repository"""
        super().__init__("coordination/workers")

    async def register_worker(
        self,
        instance_id: str,
        hostname: Optional[str] = None,
        guild_ids: Optional[List[int]] = None
    ) -> bool:
        """
        Register worker instance

        Args:
            instance_id: Unique worker instance ID
            hostname: Hostname/machine name (optional)
            guild_ids: List of guild IDs worker is serving

        Returns:
            True if registered successfully
        """
        data = {
            "instance_id": instance_id,
            "status": WorkerStatus.STARTING.value,
            "started_at": self._format_timestamp(),
            "last_heartbeat": self._format_timestamp(),
            "current_tasks": 0,
            "guild_ids": guild_ids or [],
            "hostname": hostname
        }

        success = await self._set(instance_id, data)

        if success:
            logger.info(
                f"Registered worker: {instance_id}",
                hostname=hostname,
                guilds=len(guild_ids or [])
            )

        return success

    async def unregister_worker(self, instance_id: str) -> bool:
        """
        Unregister worker instance

        Args:
            instance_id: Worker instance ID

        Returns:
            True if unregistered successfully
        """
        success = await self._delete(instance_id)

        if success:
            logger.info(f"Unregistered worker: {instance_id}")

        return success

    async def update_heartbeat(
        self,
        instance_id: str,
        current_tasks: int = 0
    ) -> bool:
        """
        Update worker heartbeat

        Args:
            instance_id: Worker instance ID
            current_tasks: Number of tasks currently processing

        Returns:
            True if updated successfully
        """
        data = {
            "last_heartbeat": self._format_timestamp(),
            "current_tasks": current_tasks,
            "status": WorkerStatus.ACTIVE.value
        }

        return await self._update(instance_id, data)

    async def update_status(
        self,
        instance_id: str,
        status: WorkerStatus
    ) -> bool:
        """
        Update worker status

        Args:
            instance_id: Worker instance ID
            status: New worker status

        Returns:
            True if updated successfully
        """
        data = {
            "status": status.value,
            "last_heartbeat": self._format_timestamp()
        }

        return await self._update(instance_id, data)

    async def get_worker(self, instance_id: str) -> Optional[Dict]:
        """
        Get worker data

        Args:
            instance_id: Worker instance ID

        Returns:
            Worker data dict, or None if not found
        """
        return await self._get(instance_id)

    async def get_all_workers(self) -> Dict[str, Dict]:
        """
        Get all registered workers

        Returns:
            Dict mapping instance_id -> worker data
        """
        data = await self._get("")
        return data if isinstance(data, dict) else {}

    async def get_active_workers(self) -> Dict[str, Dict]:
        """
        Get all active workers (based on heartbeat)

        Returns:
            Dict mapping instance_id -> worker data
        """
        all_workers = await self.get_all_workers()
        active_workers = {}

        now = datetime.utcnow()
        timeout_seconds = HEARTBEAT_TIMEOUT

        for instance_id, worker_data in all_workers.items():
            if not isinstance(worker_data, dict):
                continue

            # Check heartbeat timestamp
            last_heartbeat_str = worker_data.get("last_heartbeat")
            if not last_heartbeat_str:
                continue

            last_heartbeat = self._parse_timestamp(last_heartbeat_str)
            if not last_heartbeat:
                continue

            # Check if heartbeat is recent
            time_since_heartbeat = (now - last_heartbeat).total_seconds()
            if time_since_heartbeat < timeout_seconds:
                active_workers[instance_id] = worker_data

        return active_workers

    async def get_dead_workers(self) -> Dict[str, Dict]:
        """
        Get all dead workers (heartbeat expired)

        Returns:
            Dict mapping instance_id -> worker data
        """
        all_workers = await self.get_all_workers()
        dead_workers = {}

        now = datetime.utcnow()
        timeout_seconds = HEARTBEAT_TIMEOUT

        for instance_id, worker_data in all_workers.items():
            if not isinstance(worker_data, dict):
                continue

            # Check heartbeat timestamp
            last_heartbeat_str = worker_data.get("last_heartbeat")
            if not last_heartbeat_str:
                dead_workers[instance_id] = worker_data
                continue

            last_heartbeat = self._parse_timestamp(last_heartbeat_str)
            if not last_heartbeat:
                dead_workers[instance_id] = worker_data
                continue

            # Check if heartbeat expired
            time_since_heartbeat = (now - last_heartbeat).total_seconds()
            if time_since_heartbeat >= timeout_seconds:
                dead_workers[instance_id] = worker_data

        return dead_workers

    async def mark_worker_dead(self, instance_id: str) -> bool:
        """
        Mark worker as dead

        Args:
            instance_id: Worker instance ID

        Returns:
            True if marked successfully
        """
        data = {
            "status": WorkerStatus.DEAD.value,
            "died_at": self._format_timestamp()
        }

        success = await self._update(instance_id, data)

        if success:
            logger.warning(f"Marked worker as dead: {instance_id}")

        return success

    async def count_active_workers(self) -> int:
        """
        Count active workers

        Returns:
            Number of active workers
        """
        active_workers = await self.get_active_workers()
        return len(active_workers)

    async def get_worker_stats(self) -> Dict:
        """
        Get worker statistics

        Returns:
            Dict with stats: {total, active, dead, total_tasks}
        """
        all_workers = await self.get_all_workers()
        active_workers = await self.get_active_workers()
        dead_workers = await self.get_dead_workers()

        total_tasks = sum(
            worker.get("current_tasks", 0)
            for worker in all_workers.values()
            if isinstance(worker, dict)
        )

        return {
            "total": len(all_workers),
            "active": len(active_workers),
            "dead": len(dead_workers),
            "total_tasks": total_tasks
        }

    async def cleanup_dead_workers(self, max_age_hours: int = 24) -> int:
        """
        Remove dead worker records older than specified age

        Args:
            max_age_hours: Maximum age in hours before cleanup

        Returns:
            Number of workers cleaned up
        """
        dead_workers = await self.get_dead_workers()
        count = 0

        now = datetime.utcnow()
        max_age = timedelta(hours=max_age_hours)

        for instance_id, worker_data in dead_workers.items():
            died_at_str = worker_data.get("died_at")
            if not died_at_str:
                # If no died_at, use last_heartbeat
                died_at_str = worker_data.get("last_heartbeat")

            if not died_at_str:
                continue

            died_at = self._parse_timestamp(died_at_str)
            if not died_at:
                continue

            # Check age
            age = now - died_at
            if age > max_age:
                success = await self.unregister_worker(instance_id)
                if success:
                    count += 1

        if count > 0:
            logger.info(f"Cleaned up {count} dead worker records")

        return count
