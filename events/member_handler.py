"""
Member Handler

Handles member join events for invite tracking and auto-verification.
"""

import discord
from discord.ext import commands
from typing import Optional, Dict

from config import Config
from shared.logger import get_logger
from database.repositories import InviteRepository, VerificationRepository

logger = get_logger(__name__)


class MemberHandler(commands.Cog):
    """Handle member join events"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.invite_repo = InviteRepository()
        self.verification_repo = VerificationRepository()

        # Cache of invites per guild: {guild_id: {invite_code: uses}}
        self.invite_cache: Dict[int, Dict[str, int]] = {}

        logger.info("Member handler cog loaded")

    @commands.Cog.listener()
    async def on_ready(self):
        """Cache invites when bot is ready"""
        for guild in self.bot.guilds:
            await self._cache_guild_invites(guild)

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        """Cache invites when bot joins a guild"""
        await self._cache_guild_invites(guild)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Handle member join"""
        if member.bot:
            return

        try:
            # Detect which invite was used
            invite_code = await self._detect_used_invite(member.guild)

            if not invite_code:
                # Record join without invite
                await self.invite_repo.record_join(
                    guild_id=member.guild.id,
                    user_id=member.id,
                    username=str(member),
                    invited_by=None,
                    invite_code=None,
                    auto_verified=False
                )
                logger.info(
                    f"Member joined (invite unknown)",
                    guild_id=member.guild.id,
                    user_id=member.id
                )
                return

            # Get invite data
            invite_data = await self.invite_repo.get_invite(member.guild.id, invite_code)

            if not invite_data:
                # Invite not tracked, just record join
                await self.invite_repo.record_join(
                    guild_id=member.guild.id,
                    user_id=member.id,
                    username=str(member),
                    invited_by=None,
                    invite_code=invite_code,
                    auto_verified=False
                )
                return

            # Get inviter info
            inviter_id = invite_data.get("inviter_id")
            grants_verification = invite_data.get("grants_verification", False)
            auto_role_id = invite_data.get("auto_role_id")

            # Auto-verify if enabled
            auto_verified = False
            if grants_verification:
                auto_verified = await self._auto_verify_member(member, invite_code, auto_role_id)

            # Record join
            await self.invite_repo.record_join(
                guild_id=member.guild.id,
                user_id=member.id,
                username=str(member),
                invited_by=inviter_id,
                invite_code=invite_code,
                auto_verified=auto_verified
            )

            # Update invite uses in database
            current_uses = invite_data.get("uses", 0)
            await self.invite_repo.update_invite_uses(
                guild_id=member.guild.id,
                invite_code=invite_code,
                uses=current_uses + 1
            )

            logger.info(
                f"Member joined via invite",
                guild_id=member.guild.id,
                user_id=member.id,
                invite_code=invite_code,
                inviter_id=inviter_id,
                auto_verified=auto_verified
            )

        except discord.Forbidden:
            logger.error(f"Missing permissions to track invites", guild_id=member.guild.id)
        except Exception as e:
            logger.error(f"Error handling member join: {e}", exc_info=True)

    async def _cache_guild_invites(self, guild: discord.Guild):
        """Cache guild invites"""
        try:
            invites = await guild.invites()
            self.invite_cache[guild.id] = {invite.code: invite.uses for invite in invites}

            logger.debug(f"Cached {len(invites)} invites for guild", guild_id=guild.id)

        except discord.Forbidden:
            logger.warning(f"Missing permissions to fetch invites", guild_id=guild.id)
        except Exception as e:
            logger.error(f"Error caching invites: {e}", guild_id=guild.id, exc_info=True)

    async def _detect_used_invite(self, guild: discord.Guild) -> Optional[str]:
        """Detect which invite was used"""
        try:
            current_invites = await guild.invites()
            current_dict = {invite.code: invite.uses for invite in current_invites}

            # Compare with cache
            cached_invites = self.invite_cache.get(guild.id, {})

            for code, uses in current_dict.items():
                cached_uses = cached_invites.get(code, 0)
                if uses > cached_uses:
                    # Update cache
                    self.invite_cache[guild.id] = current_dict
                    return code

            # Check for new invites (vanity URL case)
            for code in current_dict:
                if code not in cached_invites:
                    self.invite_cache[guild.id] = current_dict
                    return code

            return None

        except discord.Forbidden:
            logger.error(f"Missing permissions to fetch invites", guild_id=guild.id)
            return None
        except Exception as e:
            logger.error(f"Error detecting invite: {e}", guild_id=guild.id, exc_info=True)
            return None

    async def _auto_verify_member(
        self,
        member: discord.Member,
        invite_code: str,
        auto_role_id: Optional[int]
    ) -> bool:
        """Auto-verify member via invite"""
        try:
            # Verify user in database
            success = await self.verification_repo.verify_user(
                guild_id=member.guild.id,
                user_id=member.id,
                username=str(member),
                bypass_used=False,
                verification_method="auto_invite",
                verified_by=None,
                key_used=invite_code
            )

            if not success:
                logger.error(f"Failed to auto-verify member", guild_id=member.guild.id, user_id=member.id)
                return False

            # Assign role
            if auto_role_id:
                role = member.guild.get_role(auto_role_id)
                if role:
                    await member.add_roles(role, reason=f"Auto-verified via invite {invite_code}")
                else:
                    logger.warning(f"Auto-verify role not found", guild_id=member.guild.id, role_id=auto_role_id)

            # Send welcome DM
            try:
                await member.send(
                    f"Welcome to **{member.guild.name}**!\n\n"
                    f"You have been automatically verified and now have access to the server."
                )
            except discord.Forbidden:
                pass  # User has DMs disabled

            logger.info(
                f"Auto-verified member via invite",
                guild_id=member.guild.id,
                user_id=member.id,
                invite_code=invite_code
            )

            return True

        except discord.Forbidden:
            logger.error(f"Missing permissions to assign role", guild_id=member.guild.id, user_id=member.id)
            return False
        except Exception as e:
            logger.error(f"Error auto-verifying member: {e}", guild_id=member.guild.id, user_id=member.id, exc_info=True)
            return False


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(MemberHandler(bot))
