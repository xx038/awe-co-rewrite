"""
Invite Repository

Manages Discord invite tracking to determine who invited each user.
"""

from typing import Dict, List, Optional
from datetime import datetime

from database.repositories.base_repository import BaseRepository
from shared.logger import get_logger

logger = get_logger(__name__)


class InviteRepository(BaseRepository):
    """
    Invite repository for tracking invite usage

    Firebase structure:
    invites/{guild_id}/codes/{invite_code} = {
        code, inviter_id, inviter_name, uses, created_at
    }
    invites/{guild_id}/joins/{user_id} = {
        user_id, username, invited_by, invite_code, joined_at
    }
    """

    def __init__(self):
        """Initialize invite repository"""
        super().__init__("invites")

    # ==================== Invite Tracking ====================

    async def store_invite(
        self,
        guild_id: int,
        invite_code: str,
        inviter_id: int,
        inviter_name: str,
        uses: int,
        grants_verification: bool = False,
        auto_role_id: Optional[int] = None
    ) -> bool:
        """
        Store invite code snapshot

        Args:
            guild_id: Discord guild ID
            invite_code: Invite code
            inviter_id: User ID who created invite
            inviter_name: Username of inviter
            uses: Current number of uses
            grants_verification: Whether this invite auto-verifies users
            auto_role_id: Role to assign on join (optional)

        Returns:
            True if stored successfully
        """
        path = f"{guild_id}/codes/{invite_code}"

        data = {
            "code": invite_code,
            "inviter_id": inviter_id,
            "inviter_name": inviter_name,
            "uses": uses,
            "last_updated": self._format_timestamp(),
            "grants_verification": grants_verification,
            "auto_role_id": auto_role_id
        }

        return await self._set(path, data)

    async def update_invite_uses(
        self,
        guild_id: int,
        invite_code: str,
        uses: int
    ) -> bool:
        """
        Update invite code use count

        Args:
            guild_id: Discord guild ID
            invite_code: Invite code
            uses: New use count

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/codes/{invite_code}"

        data = {
            "uses": uses,
            "last_updated": self._format_timestamp()
        }

        return await self._update(path, data)

    async def get_invite(
        self,
        guild_id: int,
        invite_code: str
    ) -> Optional[Dict]:
        """
        Get invite code data

        Args:
            guild_id: Discord guild ID
            invite_code: Invite code

        Returns:
            Invite data dict, or None if not found
        """
        path = f"{guild_id}/codes/{invite_code}"
        return await self._get(path)

    async def get_all_invites(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all invite codes for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping invite_code -> invite data
        """
        path = f"{guild_id}/codes"
        data = await self._get(path)
        return data if isinstance(data, dict) else {}

    async def delete_invite(self, guild_id: int, invite_code: str) -> bool:
        """
        Delete invite code (when invite is deleted)

        Args:
            guild_id: Discord guild ID
            invite_code: Invite code

        Returns:
            True if deleted successfully
        """
        path = f"{guild_id}/codes/{invite_code}"
        return await self._delete(path)

    # ==================== Join Tracking ====================

    async def record_join(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        invited_by: Optional[int] = None,
        invite_code: Optional[str] = None,
        auto_verified: bool = False
    ) -> bool:
        """
        Record user join

        Args:
            guild_id: Discord guild ID
            user_id: User ID who joined
            username: Username of user
            invited_by: User ID of inviter (if known)
            invite_code: Invite code used (if known)
            auto_verified: Whether user was auto-verified via invite

        Returns:
            True if recorded successfully
        """
        path = f"{guild_id}/joins/{user_id}"

        data = {
            "user_id": user_id,
            "username": username,
            "invited_by": invited_by,
            "invite_code": invite_code,
            "joined_at": self._format_timestamp(),
            "auto_verified": auto_verified
        }

        success = await self._set(path, data)

        if success:
            if invited_by:
                logger.info(
                    f"Recorded join: {username} invited by {invited_by}",
                    guild_id=guild_id,
                    user_id=user_id,
                    invite_code=invite_code,
                    auto_verified=auto_verified
                )
            else:
                logger.info(
                    f"Recorded join: {username} (inviter unknown)",
                    guild_id=guild_id,
                    user_id=user_id
                )

        return success

    async def get_join_info(
        self,
        guild_id: int,
        user_id: int
    ) -> Optional[Dict]:
        """
        Get join info for user

        Args:
            guild_id: Discord guild ID
            user_id: User ID

        Returns:
            Join info dict, or None if not found
        """
        path = f"{guild_id}/joins/{user_id}"
        return await self._get(path)

    async def get_all_joins(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all join records for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping user_id -> join info
        """
        path = f"{guild_id}/joins"
        data = await self._get(path)
        return data if isinstance(data, dict) else {}

    async def get_invites_by_user(
        self,
        guild_id: int,
        inviter_id: int
    ) -> List[Dict]:
        """
        Get all users invited by a specific user

        Args:
            guild_id: Discord guild ID
            inviter_id: User ID of inviter

        Returns:
            List of join info dicts for users they invited
        """
        all_joins = await self.get_all_joins(guild_id)

        invited_users = []
        for join_info in all_joins.values():
            if not isinstance(join_info, dict):
                continue

            if join_info.get("invited_by") == inviter_id:
                invited_users.append(join_info)

        return invited_users

    async def count_invites_by_user(
        self,
        guild_id: int,
        inviter_id: int
    ) -> int:
        """
        Count how many users were invited by a specific user

        Args:
            guild_id: Discord guild ID
            inviter_id: User ID of inviter

        Returns:
            Number of users invited
        """
        invited_users = await self.get_invites_by_user(guild_id, inviter_id)
        return len(invited_users)

    async def get_top_inviters(
        self,
        guild_id: int,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get top inviters by invite count

        Args:
            guild_id: Discord guild ID
            limit: Maximum number of inviters to return

        Returns:
            List of dicts: {inviter_id, inviter_name, invite_count}
        """
        all_joins = await self.get_all_joins(guild_id)

        # Count invites per user
        invite_counts = {}
        inviter_names = {}

        for join_info in all_joins.values():
            if not isinstance(join_info, dict):
                continue

            inviter_id = join_info.get("invited_by")
            if not inviter_id:
                continue

            # Get inviter name from invite codes
            invite_code = join_info.get("invite_code")
            if invite_code:
                invite_data = await self.get_invite(guild_id, invite_code)
                if invite_data:
                    inviter_names[inviter_id] = invite_data.get("inviter_name", f"User-{inviter_id}")

            # Increment count
            invite_counts[inviter_id] = invite_counts.get(inviter_id, 0) + 1

        # Convert to list and sort
        top_inviters = [
            {
                "inviter_id": inviter_id,
                "inviter_name": inviter_names.get(inviter_id, f"User-{inviter_id}"),
                "invite_count": count
            }
            for inviter_id, count in invite_counts.items()
        ]

        top_inviters.sort(key=lambda x: x["invite_count"], reverse=True)

        return top_inviters[:limit]

    async def delete_join_record(self, guild_id: int, user_id: int) -> bool:
        """
        Delete join record (when user leaves)

        Args:
            guild_id: Discord guild ID
            user_id: User ID

        Returns:
            True if deleted successfully
        """
        path = f"{guild_id}/joins/{user_id}"
        return await self._delete(path)

    async def clear_guild_invites(self, guild_id: int) -> bool:
        """
        Clear all invite data for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            True if cleared successfully
        """
        success = await self._delete(str(guild_id))

        if success:
            logger.info(f"Cleared guild invite data", guild_id=guild_id)

        return success

    # ==================== Statistics ====================

    async def get_invite_stats(self, guild_id: int) -> Dict:
        """
        Get invite statistics for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with stats: {total_joins, tracked_joins, unknown_joins, active_invites}
        """
        all_joins = await self.get_all_joins(guild_id)
        all_invites = await self.get_all_invites(guild_id)

        tracked_joins = sum(
            1 for join in all_joins.values()
            if isinstance(join, dict) and join.get("invited_by")
        )

        return {
            "total_joins": len(all_joins),
            "tracked_joins": tracked_joins,
            "unknown_joins": len(all_joins) - tracked_joins,
            "active_invites": len(all_invites)
        }

    async def create_invite_config(
        self,
        guild_id: int,
        invite_code: str,
        inviter_id: int,
        inviter_name: str,
        grants_verification: bool = False,
        auto_role_id: Optional[int] = None
    ) -> bool:
        """
        Create invite configuration with optional auto-verification

        Args:
            guild_id: Discord guild ID
            invite_code: Discord invite code
            inviter_id: User ID who created invite
            inviter_name: Username of inviter
            grants_verification: Whether this invite auto-verifies users
            auto_role_id: Role to assign on join (optional)

        Returns:
            True if created successfully
        """
        return await self.store_invite(
            guild_id=guild_id,
            invite_code=invite_code,
            inviter_id=inviter_id,
            inviter_name=inviter_name,
            uses=0,
            grants_verification=grants_verification,
            auto_role_id=auto_role_id
        )

    async def set_invite_verification(
        self,
        guild_id: int,
        invite_code: str,
        grants_verification: bool
    ) -> bool:
        """
        Enable or disable auto-verification for an invite

        Args:
            guild_id: Discord guild ID
            invite_code: Discord invite code
            grants_verification: Whether to enable auto-verification

        Returns:
            True if updated successfully
        """
        path = f"{guild_id}/codes/{invite_code}"

        data = {
            "grants_verification": grants_verification,
            "last_updated": self._format_timestamp()
        }

        success = await self._update(path, data)

        if success:
            logger.info(
                f"Updated invite verification setting",
                guild_id=guild_id,
                invite_code=invite_code,
                grants_verification=grants_verification
            )

        return success

    async def get_invite_stats_detailed(self, guild_id: int) -> Dict:
        """
        Get detailed invite statistics including auto-verification stats

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with detailed stats
        """
        all_joins = await self.get_all_joins(guild_id)
        all_invites = await self.get_all_invites(guild_id)

        # Count different types of joins
        tracked_joins = 0
        auto_verified_joins = 0

        for join in all_joins.values():
            if not isinstance(join, dict):
                continue

            if join.get("invited_by"):
                tracked_joins += 1

            if join.get("auto_verified"):
                auto_verified_joins += 1

        # Count invites with verification enabled
        verification_invites = sum(
            1 for invite in all_invites.values()
            if isinstance(invite, dict) and invite.get("grants_verification")
        )

        return {
            "total_joins": len(all_joins),
            "tracked_joins": tracked_joins,
            "unknown_joins": len(all_joins) - tracked_joins,
            "auto_verified_joins": auto_verified_joins,
            "active_invites": len(all_invites),
            "verification_invites": verification_invites
        }
