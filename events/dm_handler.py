"""
DM Handler

Handles DM messages for bypass key redemption.
Users can DM the bot a bypass key to get instantly verified.
"""

import discord
from discord.ext import commands
import re
from typing import Optional
from collections import defaultdict
import time

from config import Config
from shared.logger import get_logger
from database.repositories import VerificationRepository, GuildConfigRepository

logger = get_logger(__name__)


class DmHandler(commands.Cog):
    """Handle DM messages for verification key redemption"""

    # Key format: URL-safe base64, 16 bytes = ~22 characters
    KEY_PATTERN = re.compile(r'^[A-Za-z0-9_-]{22}$')

    # Rate limiting: max 5 attempts per hour per user
    MAX_ATTEMPTS = 5
    RATE_LIMIT_WINDOW = 3600  # 1 hour in seconds

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.verification_repo = VerificationRepository()
        self.guild_config_repo = GuildConfigRepository()

        # Rate limiting tracker: {user_id: [timestamp1, timestamp2, ...]}
        self.attempts = defaultdict(list)

        logger.info("DM handler cog loaded")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Listen for DM messages"""
        # Ignore bot messages
        if message.author.bot:
            return

        # Only process DMs
        if message.guild is not None:
            return

        # Check if message matches key format
        if not self.KEY_PATTERN.match(message.content.strip()):
            return

        # Rate limiting check
        if not self._check_rate_limit(message.author.id):
            await message.channel.send(
                "You've made too many key redemption attempts. "
                "Please wait an hour before trying again."
            )
            return

        # Track this attempt
        self._track_attempt(message.author.id)

        key = message.content.strip()

        # Find all mutual guilds
        mutual_guilds = message.author.mutual_guilds

        if not mutual_guilds:
            await message.channel.send(
                "You must be in a server with this bot to redeem a verification key."
            )
            return

        # Try to redeem key in each guild
        success_guild = None

        for guild in mutual_guilds:
            # Try to use the key
            if await self.verification_repo.use_bypass_key(guild.id, key, message.author.id):
                success_guild = guild
                break

        if not success_guild:
            await message.channel.send(
                "Invalid or expired verification key. Please check the key and try again."
            )
            logger.info(
                f"Failed key redemption attempt in DM",
                user_id=message.author.id,
                key=key[:8]
            )
            return

        # Verify the user
        success = await self.verification_repo.verify_user(
            guild_id=success_guild.id,
            user_id=message.author.id,
            username=str(message.author),
            bypass_used=True,
            verification_method="dm_key",
            key_used=key
        )

        if not success:
            await message.channel.send(
                "Failed to complete verification. Please contact an administrator."
            )
            return

        # Assign verification role
        await self._assign_verification_role(success_guild, message.author)

        # Send success message
        await message.channel.send(
            f"**Verification Successful**\n\n"
            f"You have been verified in **{success_guild.name}**!\n"
            f"You now have access to the server."
        )

        logger.info(
            f"User verified via DM key",
            user_id=message.author.id,
            guild_id=success_guild.id,
            guild_name=success_guild.name
        )

    def _check_rate_limit(self, user_id: int) -> bool:
        """
        Check if user is within rate limit

        Args:
            user_id: Discord user ID

        Returns:
            True if within limit, False if exceeded
        """
        now = time.time()

        # Clean up old attempts
        self.attempts[user_id] = [
            timestamp for timestamp in self.attempts[user_id]
            if now - timestamp < self.RATE_LIMIT_WINDOW
        ]

        # Check if under limit
        return len(self.attempts[user_id]) < self.MAX_ATTEMPTS

    def _track_attempt(self, user_id: int):
        """Track a redemption attempt"""
        self.attempts[user_id].append(time.time())

    async def _assign_verification_role(self, guild: discord.Guild, member: discord.Member):
        """
        Assign verification role to member

        Args:
            guild: Discord guild
            member: Discord member
        """
        try:
            # Get guild config
            guild_config = Config.get_guild_config(guild.id)
            admin_role_id = guild_config.get_admin_role_id()

            if not admin_role_id:
                logger.warning(
                    f"No verification role configured for guild",
                    guild_id=guild.id
                )
                return

            # Get role
            role = guild.get_role(admin_role_id)

            if not role:
                logger.error(
                    f"Verification role not found",
                    guild_id=guild.id,
                    role_id=admin_role_id
                )
                return

            # Get member in guild context
            guild_member = guild.get_member(member.id)

            if not guild_member:
                logger.error(
                    f"Member not found in guild",
                    guild_id=guild.id,
                    user_id=member.id
                )
                return

            # Assign role
            await guild_member.add_roles(role, reason="Verified via DM bypass key")

            logger.info(
                f"Assigned verification role",
                guild_id=guild.id,
                user_id=member.id,
                role=role.name
            )

        except discord.Forbidden:
            logger.error(
                f"Missing permissions to assign role",
                guild_id=guild.id,
                user_id=member.id
            )
        except Exception as e:
            logger.error(
                f"Failed to assign verification role: {e}",
                guild_id=guild.id,
                user_id=member.id,
                exc_info=True
            )


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(DmHandler(bot))
