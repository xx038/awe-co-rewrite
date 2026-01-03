"""
Verification Repository

Manages user verification records and bypass keys.
"""

from typing import Dict, List, Optional
import secrets
from datetime import datetime, timedelta

from database.repositories.base_repository import BaseRepository
from shared.logger import get_logger

logger = get_logger(__name__)


class VerificationRepository(BaseRepository):
    """
    Verification repository for managing user verification

    Firebase structure:
    verification/{guild_id}/users/{user_id} = {
        username, verified_at, verified, bypass_used
    }
    verification/{guild_id}/keys/{key_hash} = {
        created_at, created_by, uses, max_uses, expires_at
    }
    """

    def __init__(self):
        """Initialize verification repository"""
        super().__init__("verification")

    # ==================== User Verification ====================

    async def verify_user(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        bypass_used: bool = False,
        verification_method: str = "manual",
        verified_by: Optional[int] = None,
        key_used: Optional[str] = None
    ) -> bool:
        """
        Mark user as verified

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID
            username: Discord username
            bypass_used: Whether verification bypass key was used
            verification_method: How user was verified (manual, bypass_key, modal, dm_key, auto_invite)
            verified_by: Admin user_id if manual verification
            key_used: Which bypass key was used (if applicable)

        Returns:
            True if verified successfully
        """
        path = f"{guild_id}/users/{user_id}"

        data = {
            "user_id": user_id,
            "username": username,
            "verified": True,
            "verified_at": self._format_timestamp(),
            "bypass_used": bypass_used,
            "verification_method": verification_method,
            "verified_by": verified_by,
            "key_used": key_used
        }

        success = await self._set(path, data)

        if success:
            logger.info(
                f"User verified: {username}",
                guild_id=guild_id,
                user_id=user_id,
                method=verification_method,
                bypass=bypass_used
            )

        return success

    async def unverify_user(self, guild_id: int, user_id: int) -> bool:
        """
        Remove user verification

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID

        Returns:
            True if unverified successfully
        """
        path = f"{guild_id}/users/{user_id}"
        success = await self._delete(path)

        if success:
            logger.info(f"User unverified", guild_id=guild_id, user_id=user_id)

        return success

    async def is_verified(self, guild_id: int, user_id: int) -> bool:
        """
        Check if user is verified

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID

        Returns:
            True if user is verified
        """
        path = f"{guild_id}/users/{user_id}"
        data = await self._get(path)

        if not data:
            return False

        return data.get("verified", False)

    async def get_user_verification(
        self,
        guild_id: int,
        user_id: int
    ) -> Optional[Dict]:
        """
        Get user verification data

        Args:
            guild_id: Discord guild ID
            user_id: Discord user ID

        Returns:
            Verification data dict, or None if not verified
        """
        path = f"{guild_id}/users/{user_id}"
        return await self._get(path)

    async def get_all_verified_users(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all verified users for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping user_id -> verification data
        """
        path = f"{guild_id}/users"
        data = await self._get(path)
        return data if isinstance(data, dict) else {}

    async def count_verified_users(self, guild_id: int) -> int:
        """
        Count verified users in guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Number of verified users
        """
        users = await self.get_all_verified_users(guild_id)
        return len(users)

    # ==================== Bypass Keys ====================

    async def create_bypass_key(
        self,
        guild_id: int,
        created_by: int,
        max_uses: int = 1,
        expires_hours: Optional[int] = None
    ) -> Optional[str]:
        """
        Create verification bypass key

        Args:
            guild_id: Discord guild ID
            created_by: User ID who created the key
            max_uses: Maximum number of uses (0 = unlimited)
            expires_hours: Hours until expiration (None = never expires)

        Returns:
            Bypass key string, or None if failed
        """
        # Generate secure random key
        key = secrets.token_urlsafe(16)

        # Calculate expiration
        expires_at = None
        if expires_hours:
            expires_at = self._format_timestamp(
                datetime.utcnow() + timedelta(hours=expires_hours)
            )

        path = f"{guild_id}/keys/{key}"

        data = {
            "key": key,
            "created_at": self._format_timestamp(),
            "created_by": created_by,
            "uses": 0,
            "max_uses": max_uses,
            "expires_at": expires_at,
            "active": True
        }

        success = await self._set(path, data)

        if success:
            logger.info(
                f"Created bypass key",
                guild_id=guild_id,
                max_uses=max_uses,
                expires_hours=expires_hours
            )
            return key

        return None

    async def use_bypass_key(
        self,
        guild_id: int,
        key: str,
        user_id: int
    ) -> bool:
        """
        Use a bypass key (increment uses, check validity)

        Args:
            guild_id: Discord guild ID
            key: Bypass key string
            user_id: User ID using the key

        Returns:
            True if key is valid and can be used
        """
        path = f"{guild_id}/keys/{key}"
        key_data = await self._get(path)

        if not key_data:
            logger.warning(f"Invalid bypass key", guild_id=guild_id)
            return False

        # Check if key is active
        if not key_data.get("active", False):
            logger.warning(f"Bypass key is inactive", guild_id=guild_id)
            return False

        # Check if user already used this key
        used_by = key_data.get("used_by", [])
        if user_id in used_by:
            logger.warning(f"User already used this bypass key", guild_id=guild_id, user_id=user_id)
            return False

        # Check expiration
        expires_at = key_data.get("expires_at")
        if expires_at:
            expires_dt = self._parse_timestamp(expires_at)
            if expires_dt and datetime.utcnow() > expires_dt:
                logger.warning(f"Bypass key expired", guild_id=guild_id)
                await self._update(path, {"active": False})
                return False

        # Check uses
        uses = key_data.get("uses", 0)
        max_uses = key_data.get("max_uses", 0)

        if max_uses > 0 and uses >= max_uses:
            logger.warning(f"Bypass key max uses reached", guild_id=guild_id)
            await self._update(path, {"active": False})
            return False

        # Increment uses and track user
        new_uses = uses + 1
        used_by.append(user_id)

        update_data = {
            "uses": new_uses,
            "last_used_at": self._format_timestamp(),
            "last_used_by": user_id,
            "used_by": used_by
        }

        # Deactivate if max uses reached
        if max_uses > 0 and new_uses >= max_uses:
            update_data["active"] = False

        await self._update(path, update_data)

        logger.info(
            f"Bypass key used",
            guild_id=guild_id,
            user_id=user_id,
            uses=f"{new_uses}/{max_uses if max_uses > 0 else '∞'}"
        )

        return True

    async def get_bypass_key(self, guild_id: int, key: str) -> Optional[Dict]:
        """
        Get bypass key data

        Args:
            guild_id: Discord guild ID
            key: Bypass key string

        Returns:
            Key data dict, or None if not found
        """
        path = f"{guild_id}/keys/{key}"
        return await self._get(path)

    async def get_all_bypass_keys(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all bypass keys for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping key -> key data
        """
        path = f"{guild_id}/keys"
        data = await self._get(path)
        return data if isinstance(data, dict) else {}

    async def get_active_bypass_keys(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all active bypass keys for guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping key -> key data (only active keys)
        """
        all_keys = await self.get_all_bypass_keys(guild_id)

        active_keys = {}
        for key, key_data in all_keys.items():
            if not isinstance(key_data, dict):
                continue

            if not key_data.get("active", False):
                continue

            # Check expiration
            expires_at = key_data.get("expires_at")
            if expires_at:
                expires_dt = self._parse_timestamp(expires_at)
                if expires_dt and datetime.utcnow() > expires_dt:
                    continue

            active_keys[key] = key_data

        return active_keys

    async def revoke_bypass_key(self, guild_id: int, key: str) -> bool:
        """
        Revoke (deactivate) bypass key

        Args:
            guild_id: Discord guild ID
            key: Bypass key string

        Returns:
            True if revoked successfully
        """
        path = f"{guild_id}/keys/{key}"

        data = {
            "active": False,
            "revoked_at": self._format_timestamp()
        }

        success = await self._update(path, data)

        if success:
            logger.info(f"Bypass key revoked", guild_id=guild_id)

        return success

    async def cleanup_expired_keys(self, guild_id: int) -> int:
        """
        Remove expired bypass keys

        Args:
            guild_id: Discord guild ID

        Returns:
            Number of keys cleaned up
        """
        all_keys = await self.get_all_bypass_keys(guild_id)
        count = 0

        now = datetime.utcnow()

        for key, key_data in all_keys.items():
            if not isinstance(key_data, dict):
                continue

            expires_at = key_data.get("expires_at")
            if not expires_at:
                continue

            expires_dt = self._parse_timestamp(expires_at)
            if expires_dt and now > expires_dt:
                path = f"{guild_id}/keys/{key}"
                success = await self._delete(path)
                if success:
                    count += 1

        if count > 0:
            logger.info(f"Cleaned up {count} expired bypass keys", guild_id=guild_id)

        return count

    async def get_key_info(self, guild_id: int, key: str) -> Optional[Dict]:
        """
        Get detailed information about a specific bypass key

        Args:
            guild_id: Discord guild ID
            key: Bypass key string

        Returns:
            Dict with key details including usage history, or None if not found
        """
        key_data = await self.get_bypass_key(guild_id, key)

        if not key_data:
            return None

        # Add computed fields
        used_by = key_data.get("used_by", [])
        max_uses = key_data.get("max_uses", 0)
        uses = key_data.get("uses", 0)

        key_data["total_users"] = len(used_by)
        key_data["remaining_uses"] = max(0, max_uses - uses) if max_uses > 0 else None

        # Check if expired
        expires_at = key_data.get("expires_at")
        if expires_at:
            expires_dt = self._parse_timestamp(expires_at)
            key_data["is_expired"] = expires_dt and datetime.utcnow() > expires_dt
        else:
            key_data["is_expired"] = False

        return key_data

    async def get_key_usage_history(self, guild_id: int, key: str) -> List[Dict]:
        """
        Get list of all users who used this bypass key

        Args:
            guild_id: Discord guild ID
            key: Bypass key string

        Returns:
            List of user_ids who used the key
        """
        key_data = await self.get_bypass_key(guild_id, key)

        if not key_data:
            return []

        used_by = key_data.get("used_by", [])

        # Return list of user info dicts
        return [{"user_id": user_id} for user_id in used_by]

    async def track_key_usage(self, guild_id: int, key: str, user_id: int) -> bool:
        """
        Add user to key's used_by array (used internally by use_bypass_key)

        Args:
            guild_id: Discord guild ID
            key: Bypass key string
            user_id: User ID to track

        Returns:
            True if tracked successfully
        """
        path = f"{guild_id}/keys/{key}"
        key_data = await self._get(path)

        if not key_data:
            return False

        used_by = key_data.get("used_by", [])

        if user_id not in used_by:
            used_by.append(user_id)
            success = await self._update(path, {"used_by": used_by})

            if success:
                logger.info(
                    f"Tracked key usage",
                    guild_id=guild_id,
                    user_id=user_id
                )

            return success

        return True  # Already tracked
