"""
Verification Commands Cog

Commands for user verification system with bypass keys.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

from config import Config
from shared.logger import get_logger
from database.repositories import VerificationRepository, GuildConfigRepository

logger = get_logger(__name__)


def is_admin_or_owner():
    """Check if user is admin or bot owner"""
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.id in Config.AUTHORIZED_USER_IDS:
            return True

        guild_config = Config.get_guild_config(interaction.guild_id)
        admin_role_id = guild_config.get_admin_role_id()

        if admin_role_id:
            return any(role.id == admin_role_id for role in interaction.user.roles)

        return False

    return app_commands.check(predicate)


class VerificationCommands(commands.Cog):
    """Verification system commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.verification_repo = VerificationRepository()
        self.guild_config_repo = GuildConfigRepository()
        logger.info("Verification commands cog loaded")

    @app_commands.command(name="verify", description="Post verification button in current channel")
    @is_admin_or_owner()
    async def verify(self, interaction: discord.Interaction):
        """Post verification button"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Set this channel as verification channel
            await self.guild_config_repo.set_verification_channel(
                guild_id=interaction.guild_id,
                channel_id=interaction.channel_id
            )

            # Create verification embed
            embed = discord.Embed(
                title="Verification",
                description="Click the button below to verify and gain access to the server",
                color=0xC0B9A8  # Creamy grey
            )

            # TODO: Create persistent view with verification button
            # For now, send message
            await interaction.channel.send(embed=embed)

            await interaction.followup.send(
                f"Verification posted in {interaction.channel.mention}",
                ephemeral=True
            )

            logger.info(
                f"/verify command used",
                user_id=interaction.user.id,
                guild_id=interaction.guild_id,
                channel_id=interaction.channel_id
            )

        except Exception as e:
            logger.error(f"/verify command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="redeem", description="Redeem verification bypass key")
    async def redeem(self, interaction: discord.Interaction, key: str):
        """Redeem bypass key to get verified"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Check if user already verified
            is_verified = await self.verification_repo.is_verified(
                interaction.guild_id,
                interaction.user.id
            )

            if is_verified:
                await interaction.followup.send(
                    "You are already verified in this server.",
                    ephemeral=True
                )
                return

            # Validate and use key
            key_valid = await self.verification_repo.use_bypass_key(
                guild_id=interaction.guild_id,
                key=key,
                user_id=interaction.user.id
            )

            if not key_valid:
                await interaction.followup.send(
                    "Invalid or expired key. Please check the key and try again.",
                    ephemeral=True
                )
                return

            # Verify user
            success = await self.verification_repo.verify_user(
                guild_id=interaction.guild_id,
                user_id=interaction.user.id,
                username=str(interaction.user),
                bypass_used=True,
                verification_method="bypass_key",
                key_used=key
            )

            if not success:
                await interaction.followup.send(
                    "Failed to complete verification. Please contact an administrator.",
                    ephemeral=True
                )
                return

            # Get and assign verification role
            guild_config = Config.get_guild_config(interaction.guild_id)
            admin_role_id = guild_config.get_admin_role_id()

            if admin_role_id:
                role = interaction.guild.get_role(admin_role_id)
                if role:
                    await interaction.user.add_roles(role, reason="Verified via bypass key")

            # Success message
            await interaction.followup.send(
                "**Verification Successful**\n\n"
                "You have been verified and now have access to the server!",
                ephemeral=True
            )

            logger.info(
                f"User redeemed bypass key",
                user_id=interaction.user.id,
                guild_id=interaction.guild_id,
                key=key[:8]
            )

        except Exception as e:
            logger.error(f"/redeem command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="key", description="Generate verification bypass key")
    @is_admin_or_owner()
    async def key(
        self,
        interaction: discord.Interaction,
        max_uses: Optional[int] = 1,
        expires_hours: Optional[int] = None
    ):
        """Generate bypass key"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Create bypass key
            key = await self.verification_repo.create_bypass_key(
                guild_id=interaction.guild_id,
                created_by=interaction.user.id,
                max_uses=max_uses,
                expires_hours=expires_hours
            )

            if key:
                # Format key info
                uses_text = f"{max_uses} use{'s' if max_uses != 1 else ''}" if max_uses > 0 else "unlimited uses"
                expires_text = f"Expires in {expires_hours} hours" if expires_hours else "Never expires"

                # Send key in raw text format for easy sharing
                message = (
                    f"**Verification Bypass Key Generated**\n\n"
                    f"`{key}`\n\n"
                    f"**Details:**\n"
                    f"{uses_text}\n"
                    f"{expires_text}\n\n"
                    f"*Share this key with users to bypass verification*"
                )

                await interaction.followup.send(message, ephemeral=True)

                logger.info(
                    f"Bypass key created: {key}",
                    guild_id=interaction.guild_id,
                    by=interaction.user.id,
                    max_uses=max_uses
                )
            else:
                await interaction.followup.send("Failed to create key", ephemeral=True)

        except Exception as e:
            logger.error(f"/key command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="verify-user", description="Manually verify a user")
    @is_admin_or_owner()
    async def verify_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member
    ):
        """Manually verify user"""
        await interaction.response.defer(ephemeral=True)

        try:
            success = await self.verification_repo.verify_user(
                guild_id=interaction.guild_id,
                user_id=user.id,
                username=str(user),
                bypass_used=False
            )

            if success:
                embed = discord.Embed(
                    title="User Verified",
                    description=f"{user.mention} has been verified",
                    color=discord.Color.green()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)

                logger.info(
                    f"User manually verified: {user}",
                    user_id=user.id,
                    guild_id=interaction.guild_id,
                    by=interaction.user.id
                )
            else:
                await interaction.followup.send("Failed to verify user", ephemeral=True)

        except Exception as e:
            logger.error(f"/verify-user failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="unverify-user", description="Remove user verification")
    @is_admin_or_owner()
    async def unverify_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member
    ):
        """Remove user verification"""
        await interaction.response.defer(ephemeral=True)

        try:
            success = await self.verification_repo.unverify_user(
                guild_id=interaction.guild_id,
                user_id=user.id
            )

            if success:
                embed = discord.Embed(
                    title="Verification Removed",
                    description=f"{user.mention} is no longer verified",
                    color=discord.Color.orange()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)

                logger.info(
                    f"User unverified: {user}",
                    user_id=user.id,
                    guild_id=interaction.guild_id
                )
            else:
                await interaction.followup.send("User not verified", ephemeral=True)

        except Exception as e:
            logger.error(f"/unverify-user failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="verified-list", description="List all verified users")
    @is_admin_or_owner()
    async def verified_list(self, interaction: discord.Interaction):
        """List verified users"""
        await interaction.response.defer(ephemeral=True)

        try:
            all_users = await self.verification_repo.get_all_verified_users(interaction.guild_id)

            if not all_users:
                await interaction.followup.send("No verified users", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"Verified Users ({len(all_users)})",
                color=discord.Color.green()
            )

            # List users (max 25)
            users_text = []
            for user_id, user_data in list(all_users.items())[:25]:
                username = user_data.get("username", f"User-{user_id}")
                verified_at = user_data.get("verified_at", "Unknown")
                bypass = "[KEY]" if user_data.get("bypass_used") else ""

                users_text.append(f"<@{user_id}> {bypass} - `{verified_at}`")

            embed.description = "\n".join(users_text)

            if len(all_users) > 25:
                embed.set_footer(text=f"Showing 25 of {len(all_users)} users")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/verified-list failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(VerificationCommands(bot))
