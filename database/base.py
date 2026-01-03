"""
Abstract database adapter interface for Royauté Discord Bot

Defines the contract that all database implementations (Firebase, JSON, etc.)
must follow. This enables easy swapping of database backends without changing
business logic.
"""

from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from datetime import datetime


class DatabaseAdapter(ABC):
    """
    Abstract base class for database adapters

    All database implementations must inherit from this class and
    implement all abstract methods.
    """

    # ==================== Upload Operations ====================

    @abstractmethod
    async def is_file_uploaded(self, guild_id: int, folder_name: str, file_hash: str) -> bool:
        """
        Check if file with given hash already uploaded

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name (channel mapping)
            file_hash: SHA256 hash of file

        Returns:
            True if file exists, False otherwise
        """
        pass

    @abstractmethod
    async def add_upload(
        self,
        guild_id: int,
        folder_name: str,
        file_hash: str,
        filename: str,
        size: int,
        channel_id: int,
        message_id: int,
        uploaded_by: str
    ) -> bool:
        """
        Record successful file upload

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name
            file_hash: SHA256 hash
            filename: Original filename
            size: File size in bytes
            channel_id: Discord channel ID
            message_id: Discord message ID
            uploaded_by: Worker instance ID

        Returns:
            True if recorded successfully
        """
        pass

    @abstractmethod
    async def get_folder_uploads(self, guild_id: int, folder_name: str) -> Dict[str, Dict]:
        """
        Get all uploaded files for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            Dictionary mapping file_hash -> file metadata
        """
        pass

    @abstractmethod
    async def get_folder_stats(self, guild_id: int, folder_name: str) -> Dict[str, Any]:
        """
        Get statistics for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            Dict with total_files, total_size, channel_id, webhook_id
        """
        pass

    @abstractmethod
    async def clear_folder_tracking(self, guild_id: int, folder_name: str) -> bool:
        """
        Clear all upload tracking for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            True if cleared successfully
        """
        pass

    # ==================== Channel & Webhook Management ====================

    @abstractmethod
    async def set_channel(self, guild_id: int, folder_name: str, channel_id: int) -> bool:
        """Store channel ID for folder"""
        pass

    @abstractmethod
    async def get_channel(self, guild_id: int, folder_name: str) -> Optional[int]:
        """Get channel ID for folder"""
        pass

    @abstractmethod
    async def set_webhook(self, guild_id: int, folder_name: str, webhook_id: str) -> bool:
        """Store webhook ID for folder"""
        pass

    @abstractmethod
    async def get_webhook(self, guild_id: int, folder_name: str) -> Optional[str]:
        """Get webhook ID for folder"""
        pass

    # ==================== Whitelist Operations ====================

    @abstractmethod
    async def is_whitelisted(self, guild_id: int, user_id: int) -> bool:
        """Check if user is whitelisted"""
        pass

    @abstractmethod
    async def add_to_whitelist(
        self,
        guild_id: int,
        user_id: int,
        added_by: int,
        reason: str = "",
        expires_at: Optional[str] = None,
        folder_access: List[str] = None
    ) -> bool:
        """Add user to whitelist"""
        pass

    @abstractmethod
    async def remove_from_whitelist(self, guild_id: int, user_id: int) -> bool:
        """Remove user from whitelist"""
        pass

    @abstractmethod
    async def get_whitelist(self, guild_id: int) -> Dict[str, Dict]:
        """Get all whitelisted users"""
        pass

    @abstractmethod
    async def cleanup_expired_whitelist(self, guild_id: int) -> int:
        """Remove expired whitelist entries, returns count removed"""
        pass

    # ==================== Invite Link Operations ====================

    @abstractmethod
    async def create_invite(
        self,
        guild_id: int,
        invite_code: str,
        created_by: int,
        role_id: int,
        folder_access: List[str],
        expires_at: Optional[str] = None,
        max_uses: int = 0,
        webhook_url: Optional[str] = None
    ) -> bool:
        """Create tracked invite link"""
        pass

    @abstractmethod
    async def get_invite(self, guild_id: int, invite_code: str) -> Optional[Dict]:
        """Get invite metadata"""
        pass

    @abstractmethod
    async def increment_invite_uses(self, guild_id: int, invite_code: str) -> bool:
        """Increment invite use count"""
        pass

    @abstractmethod
    async def delete_invite(self, guild_id: int, invite_code: str) -> bool:
        """Delete tracked invite"""
        pass

    @abstractmethod
    async def get_all_invites(self, guild_id: int) -> Dict[str, Dict]:
        """Get all tracked invites"""
        pass

    # ==================== Verification Key Operations ====================

    @abstractmethod
    async def create_verification_key(
        self,
        guild_id: int,
        key_id: str,
        invite_code: str,
        created_by: int,
        role_id: int,
        expires_at: Optional[str] = None,
        max_uses: int = 1,
        description: str = ""
    ) -> bool:
        """Create verification bypass key"""
        pass

    @abstractmethod
    async def get_verification_key(self, guild_id: int, key_id: str) -> Optional[Dict]:
        """Get verification key metadata"""
        pass

    @abstractmethod
    async def get_verification_key_by_invite(
        self,
        guild_id: int,
        invite_code: str
    ) -> Optional[Dict]:
        """Get verification key by invite code"""
        pass

    @abstractmethod
    async def use_verification_key(
        self,
        guild_id: int,
        key_id: str,
        user_id: int
    ) -> bool:
        """Mark verification key as used by user"""
        pass

    # ==================== Upload Queue Operations ====================

    @abstractmethod
    async def enqueue_upload(
        self,
        task_id: str,
        guild_id: int,
        folder_name: str,
        file_path: str,
        file_hash: str,
        priority: int = 1
    ) -> bool:
        """Add upload task to queue"""
        pass

    @abstractmethod
    async def dequeue_upload(self, instance_id: str) -> Optional[Dict]:
        """
        Claim next upload task from queue (atomic operation)

        Returns task metadata if available, None if queue empty
        """
        pass

    @abstractmethod
    async def mark_upload_completed(self, task_id: str) -> bool:
        """Mark upload task as completed"""
        pass

    @abstractmethod
    async def mark_upload_failed(self, task_id: str, error: str) -> bool:
        """Mark upload task as failed"""
        pass

    @abstractmethod
    async def get_queue_stats(self) -> Dict[str, int]:
        """
        Get upload queue statistics

        Returns:
            Dict with pending, processing, completed, failed counts
        """
        pass

    # ==================== Worker Coordination Operations ====================

    @abstractmethod
    async def register_worker(
        self,
        instance_id: str,
        guild_ids: List[int],
        version: str = "2.0.0"
    ) -> bool:
        """Register worker instance"""
        pass

    @abstractmethod
    async def update_worker_heartbeat(
        self,
        instance_id: str,
        current_tasks: int = 0,
        status: str = "active"
    ) -> bool:
        """Update worker heartbeat"""
        pass

    @abstractmethod
    async def get_active_workers(self) -> List[Dict]:
        """Get all active workers (heartbeat < 2 min)"""
        pass

    @abstractmethod
    async def mark_worker_dead(self, instance_id: str) -> bool:
        """Mark worker as dead"""
        pass

    # ==================== Distributed Locking Operations ====================

    @abstractmethod
    async def acquire_lock(self, lock_name: str, instance_id: str, ttl: int = 60) -> bool:
        """
        Acquire distributed lock

        Args:
            lock_name: Lock identifier
            instance_id: Instance acquiring lock
            ttl: Lock time-to-live in seconds

        Returns:
            True if lock acquired, False if already held
        """
        pass

    @abstractmethod
    async def release_lock(self, lock_name: str, instance_id: str) -> bool:
        """Release distributed lock"""
        pass

    @abstractmethod
    async def is_lock_held(self, lock_name: str) -> bool:
        """Check if lock is currently held"""
        pass

    # ==================== Leader Election Operations ====================

    @abstractmethod
    async def try_acquire_leader_lease(self, instance_id: str, ttl: int = 300) -> bool:
        """
        Attempt to become leader

        Args:
            instance_id: Manager instance ID
            ttl: Lease time-to-live in seconds (default 5 minutes)

        Returns:
            True if became leader, False if leader exists
        """
        pass

    @abstractmethod
    async def refresh_leader_lease(self, instance_id: str, ttl: int = 300) -> bool:
        """Refresh leader lease to extend TTL"""
        pass

    @abstractmethod
    async def get_current_leader(self) -> Optional[str]:
        """Get current leader instance ID"""
        pass

    # ==================== Guild Configuration Operations ====================

    @abstractmethod
    async def get_guild_config(self, guild_id: int) -> Dict[str, Any]:
        """Get guild-specific configuration"""
        pass

    @abstractmethod
    async def update_guild_config(self, guild_id: int, config: Dict[str, Any]) -> bool:
        """Update guild configuration"""
        pass

    # ==================== Verification Configuration ====================

    @abstractmethod
    async def get_verification_config(self, guild_id: int) -> Dict[str, Any]:
        """Get verification configuration for guild"""
        pass

    @abstractmethod
    async def update_verification_config(
        self,
        guild_id: int,
        questions: Optional[List[str]] = None,
        role_name: Optional[str] = None,
        channel_name: Optional[str] = None
    ) -> bool:
        """Update verification configuration"""
        pass
