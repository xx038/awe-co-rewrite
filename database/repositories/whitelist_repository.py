"""
Whitelist Repository

Manages user whitelist for accessing restricted folders (e.g., "unamed").
"""

from typing import Dict, List, Optional, Set
from datetime import datetime

from database.repositories.base_repository import BaseRepository
from shared.logger import get_logger

logger = get_logger(__name__)


class WhitelistRepository(BaseRepository):
    """
    Whitelist repository for managing user access to restricted folders

    Firebase structure:
    whitelist/{guild_id}/{user_id} = {
        username, added_at, added_by, folders
    }
    """

    def __init__(self):
        """Initialize whitelist repository"""
        super().__init__("whitelist")

    async def add_user(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        folders: List[str] = None,
        added_by: Optional[int] = None
    ) -> bool:
        """
        Add user to whitelist

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID
            username: Discord username (for reference)
            folders: List of folders user can access (None = all folders)
            added_by: User ID who added them (optional)

        Returns:
            True if added successfully
        """
        path = f"{guild_id}/{user_id}"

        # Check if user already whitelisted
        existing = await self._get(path)
        if existing:
            logger.info(
                f"User already whitelisted: {username}",
                guild_id=guild_id,
                user_id=user_id
            )
            # Update folders if provided
            if folders is not None:
                return await self.update_user_folders(guild_id, user_id, folders)
            return True

        data = {
            "user_id": user_id,
            "username": username,
            "added_at": self._format_timestamp(),
            "added_by": added_by,
            "folders": folders if folders else ["all"]  # "all" means all folders
        }

        success = await self._set(path, data)

        if success:
            logger.info(
                f"Added user to whitelist: {username}",
                guild_id=guild_id,
                user_id=user_id,
                folders=folders or ["all"]
            )

        return success

    async def remove_user(self, guild_id: int, user_id: int) -> bool:
        """
        Remove user from whitelist

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID

        Returns:
            True if removed successfully
        """
        path = f"{guild_id}/{user_id}"
        success = await self._delete(path)

        if success:
            logger.info(
                f"Removed user from whitelist",
                guild_id=guild_id,
                user_id=user_id
            )

        return success

    async def is_whitelisted(
        self,
        guild_id: int,
        user_id: int,
        folder_name: Optional[str] = None
    ) -> bool:
        """
        Check if user is whitelisted

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID
            folder_name: Optional folder to check access for

        Returns:
            True if user is whitelisted (and has access to folder if specified)
        """
        path = f"{guild_id}/{user_id}"
        user_data = await self._get(path)

        if not user_data:
            return False

        # If no folder specified, just check if whitelisted
        if folder_name is None:
            return True

        # Check folder access
        folders = user_data.get("folders", [])

        # "all" means access to all folders
        if "all" in folders:
            return True

        # Check specific folder access
        return folder_name in folders

    async def get_user(self, guild_id: int, user_id: int) -> Optional[Dict]:
        """
        Get whitelist entry for user

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID

        Returns:
            User whitelist data, or None if not whitelisted
        """
        path = f"{guild_id}/{user_id}"
        return await self._get(path)

    async def get_all_users(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all whitelisted users for a guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping user_id -> whitelist data
        """
        data = await self._get(str(guild_id))
        return data if isinstance(data, dict) else {}

    async def update_user_folders(
        self,
        guild_id: int,
        user_id: int,
        folders: List[str]
    ) -> bool:
        """
        Update folder access for whitelisted user

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID
            folders: List of folders user can access

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/{user_id}"

        data = {
            "folders": folders,
            "updated_at": self._format_timestamp()
        }

        success = await self._update(path, data)

        if success:
            logger.info(
                f"Updated user folder access",
                guild_id=guild_id,
                user_id=user_id,
                folders=folders
            )

        return success

    async def get_folder_users(
        self,
        guild_id: int,
        folder_name: str
    ) -> List[Dict]:
        """
        Get all users with access to a specific folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            List of user whitelist entries with access to folder
        """
        all_users = await self.get_all_users(guild_id)

        users_with_access = []
        for user_id, user_data in all_users.items():
            if not isinstance(user_data, dict):
                continue

            folders = user_data.get("folders", [])
            if "all" in folders or folder_name in folders:
                users_with_access.append(user_data)

        return users_with_access

    async def count_whitelisted(self, guild_id: int) -> int:
        """
        Count whitelisted users in a guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Number of whitelisted users
        """
        all_users = await self.get_all_users(guild_id)
        return len(all_users)

    async def clear_guild(self, guild_id: int) -> bool:
        """
        Clear all whitelist entries for a guild

        Args:
            guild_id: Discord guild ID

        Returns:
            True if cleared successfully
        """
        success = await self._delete(str(guild_id))

        if success:
            logger.info(f"Cleared guild whitelist", guild_id=guild_id)

        return success

    async def bulk_add_users(
        self,
        guild_id: int,
        user_data_list: List[Dict],
        added_by: Optional[int] = None
    ) -> int:
        """
        Bulk add multiple users to whitelist

        Args:
            guild_id: Discord guild ID
            user_data_list: List of dicts with {user_id, username, folders}
            added_by: User ID who added them

        Returns:
            Number of users successfully added
        """
        count = 0

        for user_data in user_data_list:
            user_id = user_data.get("user_id")
            username = user_data.get("username", f"User-{user_id}")
            folders = user_data.get("folders")

            if user_id:
                success = await self.add_user(
                    guild_id=guild_id,
                    user_id=user_id,
                    username=username,
                    folders=folders,
                    added_by=added_by
                )
                if success:
                    count += 1

        logger.info(
            f"Bulk added {count}/{len(user_data_list)} users to whitelist",
            guild_id=guild_id
        )

        return count
