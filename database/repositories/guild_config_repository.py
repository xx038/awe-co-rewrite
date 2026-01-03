"""
Guild Configuration Repository

Manages per-guild configuration including roles, settings, and features.
"""

from typing import Dict, List, Optional
from datetime import datetime

from database.repositories.base_repository import BaseRepository
from config import GuildConfig
from shared.logger import get_logger

logger = get_logger(__name__)


class GuildConfigRepository(BaseRepository):
    """
    Guild configuration repository

    Firebase structure:
    guild_configs/{guild_id} = {
        roles: {admin_role_id, whitelist_role_id, view_only_role_id},
        settings: {category_name, verification_channel_id, ...},
        features: {auto_upload, verification_required, ...},
        created_at, updated_at
    }
    """

    def __init__(self):
        """Initialize guild config repository"""
        super().__init__("guild_configs")

    async def create_default_config(self, guild_id: int) -> bool:
        """
        Create default configuration for a new guild

        Args:
            guild_id: Discord guild ID

        Returns:
            True if created successfully
        """
        # Check if config already exists
        existing = await self._get(str(guild_id))
        if existing:
            logger.info(f"Guild config already exists", guild_id=guild_id)
            return True

        default_config = {
            "guild_id": guild_id,
            "roles": {
                "admin_role_id": None,
                "whitelist_role_id": None,
                "view_only_role_id": None
            },
            "settings": {
                "category_name": "Media Uploads",
                "unamed_category_name": "Whitelist Content",
                "verification_channel_id": None,
                "streaming_status": None,
                "streaming_url": None
            },
            "features": {
                "auto_upload": True,
                "verification_required": True,
                "invite_tracking": True,
                "auto_nuke": False,
                "auto_rename": False
            },
            "admin_only_folders": ["milou"],
            "created_at": self._format_timestamp(),
            "updated_at": self._format_timestamp()
        }

        success = await self._set(str(guild_id), default_config)

        if success:
            logger.info(f"Created default guild config", guild_id=guild_id)

        return success

    async def get_config(self, guild_id: int) -> Optional[Dict]:
        """
        Get guild configuration

        Args:
            guild_id: Discord guild ID

        Returns:
            Guild config dict, or None if not found
        """
        return await self._get(str(guild_id))

    async def update_roles(
        self,
        guild_id: int,
        admin_role_id: Optional[int] = None,
        whitelist_role_id: Optional[int] = None,
        view_only_role_id: Optional[int] = None
    ) -> bool:
        """
        Update role configuration for guild

        Args:
            guild_id: Discord guild ID
            admin_role_id: Admin role ID (None = don't update)
            whitelist_role_id: Whitelist role ID (None = don't update)
            view_only_role_id: View-only role ID (None = don't update)

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/roles"

        update_data = {}
        if admin_role_id is not None:
            update_data["admin_role_id"] = admin_role_id
        if whitelist_role_id is not None:
            update_data["whitelist_role_id"] = whitelist_role_id
        if view_only_role_id is not None:
            update_data["view_only_role_id"] = view_only_role_id

        if not update_data:
            return True

        # Also update the updated_at timestamp
        await self._update(str(guild_id), {"updated_at": self._format_timestamp()})

        success = await self._update(path, update_data)

        if success:
            logger.info(
                f"Updated guild roles",
                guild_id=guild_id,
                roles=update_data
            )

        return success

    async def get_roles(self, guild_id: int) -> Dict:
        """
        Get role configuration for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with role IDs: {admin_role_id, whitelist_role_id, view_only_role_id}
        """
        path = f"{guild_id}/roles"
        roles = await self._get(path)

        if not roles:
            return {
                "admin_role_id": None,
                "whitelist_role_id": None,
                "view_only_role_id": None
            }

        return roles

    async def update_settings(self, guild_id: int, settings: Dict) -> bool:
        """
        Update guild settings

        Args:
            guild_id: Discord guild ID
            settings: Dict of settings to update

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/settings"

        # Update timestamp
        await self._update(str(guild_id), {"updated_at": self._format_timestamp()})

        success = await self._update(path, settings)

        if success:
            logger.info(
                f"Updated guild settings",
                guild_id=guild_id,
                settings=settings
            )

        return success

    async def get_settings(self, guild_id: int) -> Dict:
        """
        Get guild settings

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with settings
        """
        path = f"{guild_id}/settings"
        settings = await self._get(path)

        if not settings:
            return {
                "category_name": "Media Uploads",
                "unamed_category_name": "Whitelist Content",
                "verification_channel_id": None
            }

        return settings

    async def update_features(self, guild_id: int, features: Dict) -> bool:
        """
        Update guild feature flags

        Args:
            guild_id: Discord guild ID
            features: Dict of feature flags to update

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/features"

        # Update timestamp
        await self._update(str(guild_id), {"updated_at": self._format_timestamp()})

        success = await self._update(path, features)

        if success:
            logger.info(
                f"Updated guild features",
                guild_id=guild_id,
                features=features
            )

        return success

    async def get_features(self, guild_id: int) -> Dict:
        """
        Get guild feature flags

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with feature flags
        """
        path = f"{guild_id}/features"
        features = await self._get(path)

        if not features:
            return {
                "auto_upload": True,
                "verification_required": True,
                "invite_tracking": True,
                "auto_nuke": False,
                "auto_rename": False
            }

        return features

    async def set_verification_channel(
        self,
        guild_id: int,
        channel_id: int
    ) -> bool:
        """
        Set verification channel for guild

        Args:
            guild_id: Discord guild ID
            channel_id: Discord channel ID

        Returns:
            True if set successfully
        """
        return await self.update_settings(
            guild_id,
            {"verification_channel_id": channel_id}
        )

    async def get_verification_channel(self, guild_id: int) -> Optional[int]:
        """
        Get verification channel ID for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Channel ID, or None if not set
        """
        settings = await self.get_settings(guild_id)
        return settings.get("verification_channel_id")

    async def delete_config(self, guild_id: int) -> bool:
        """
        Delete guild configuration (when bot leaves)

        Args:
            guild_id: Discord guild ID

        Returns:
            True if deleted successfully
        """
        success = await self._delete(str(guild_id))

        if success:
            logger.info(f"Deleted guild config", guild_id=guild_id)

        return success

    async def get_all_guilds(self) -> List[int]:
        """
        Get list of all configured guild IDs

        Returns:
            List of guild IDs
        """
        all_data = await self._get("")

        if not all_data or not isinstance(all_data, dict):
            return []

        # Parse guild IDs from keys
        guild_ids = []
        for key in all_data.keys():
            try:
                guild_id = int(key)
                guild_ids.append(guild_id)
            except ValueError:
                continue

        return guild_ids

    async def to_guild_config(self, guild_id: int) -> Optional[GuildConfig]:
        """
        Convert Firebase data to GuildConfig dataclass

        Args:
            guild_id: Discord guild ID

        Returns:
            GuildConfig object, or None if not found
        """
        data = await self.get_config(guild_id)

        if not data:
            return None

        roles = data.get("roles", {})
        settings = data.get("settings", {})
        features = data.get("features", {})

        return GuildConfig(
            guild_id=guild_id,
            verification_channel_id=settings.get("verification_channel_id"),
            category_name=settings.get("category_name", "Media Uploads"),
            unamed_category_name=settings.get("unamed_category_name", "Whitelist Content"),
            admin_only_folders=set(data.get("admin_only_folders", ["milou"])),
            admin_role_id=roles.get("admin_role_id"),
            whitelist_role_id=roles.get("whitelist_role_id"),
            view_only_role_id=roles.get("view_only_role_id"),
            streaming_status=settings.get("streaming_status"),
            streaming_url=settings.get("streaming_url"),
            features=features
        )
