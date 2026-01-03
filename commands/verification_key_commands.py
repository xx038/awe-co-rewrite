"""
Verification Key Management Commands

Commands for managing verification bypass keys.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from datetime import datetime

from config import Config
from shared.logger import get_logger
from database.repositories import VerificationRepository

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


class VerificationKeyCommands(commands.Cog):
    """Key management commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.verification_repo = VerificationRepository()
        logger.info("Verification key commands cog loaded")

    @app_commands.command(name="listkeys", description="List all active bypass keys")
    @is_admin_or_owner()
    async def list_keys(self, interaction: discord.Interaction):
        """List active bypass keys"""
        await interaction.response.defer(ephemeral=True)

        try:
            active_keys = await self.verification_repo.get_active_bypass_keys(interaction.guild_id)

            if not active_keys:
                await interaction.followup.send("No active bypass keys", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"Active Bypass Keys ({len(active_keys)})",
                color=discord.Color.blue()
            )

            # Show up to 10 keys
            keys_shown = 0
            for key, key_data in list(active_keys.items())[:10]:
                keys_shown += 1

                # Format key info
                created_at = key_data.get("created_at", "Unknown")
                created_by = key_data.get("created_by", "Unknown")
                uses = key_data.get("uses", 0)
                max_uses = key_data.get("max_uses", 0)
                expires_at = key_data.get("expires_at")

                # Build value text
                value_lines = []
                value_lines.append(f"Key: `{key}`")
                value_lines.append(f"Created: {created_at[:16] if len(created_at) > 16 else created_at}")
                value_lines.append(f"Created by: <@{created_by}>")

                if max_uses > 0:
                    value_lines.append(f"Uses: {uses}/{max_uses}")
                else:
                    value_lines.append(f"Uses: {uses}/unlimited")

                if expires_at:
                    value_lines.append(f"Expires: {expires_at[:16]}")
                else:
                    value_lines.append("Expires: Never")

                embed.add_field(
                    name=f"Key #{keys_shown}",
                    value="\n".join(value_lines),
                    inline=False
                )

            if len(active_keys) > 10:
                embed.set_footer(text=f"Showing 10 of {len(active_keys)} active keys")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/listkeys failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="keyinfo", description="Get detailed info about a bypass key")
    @is_admin_or_owner()
    async def key_info(self, interaction: discord.Interaction, key: str):
        """Get detailed key information"""
        await interaction.response.defer(ephemeral=True)

        try:
            key_info = await self.verification_repo.get_key_info(interaction.guild_id, key)

            if not key_info:
                await interaction.followup.send("Key not found", ephemeral=True)
                return

            embed = discord.Embed(
                title="Bypass Key Information",
                color=discord.Color.blue()
            )

            # Basic info
            embed.add_field(
                name="Key",
                value=f"`{key}`",
                inline=False
            )

            embed.add_field(
                name="Created",
                value=key_info.get("created_at", "Unknown"),
                inline=True
            )

            embed.add_field(
                name="Created By",
                value=f"<@{key_info.get('created_by', 'Unknown')}>",
                inline=True
            )

            # Status
            is_active = key_info.get("active", False)
            is_expired = key_info.get("is_expired", False)

            status = "Active"
            if is_expired:
                status = "Expired"
            elif not is_active:
                status = "Revoked"

            embed.add_field(
                name="Status",
                value=status,
                inline=True
            )

            # Usage
            uses = key_info.get("uses", 0)
            max_uses = key_info.get("max_uses", 0)
            remaining = key_info.get("remaining_uses")

            if max_uses > 0:
                usage_text = f"{uses}/{max_uses} ({remaining} remaining)"
            else:
                usage_text = f"{uses}/unlimited"

            embed.add_field(
                name="Usage",
                value=usage_text,
                inline=True
            )

            # Expiration
            expires_at = key_info.get("expires_at")
            embed.add_field(
                name="Expiration",
                value=expires_at if expires_at else "Never",
                inline=True
            )

            # Total users
            total_users = key_info.get("total_users", 0)
            embed.add_field(
                name="Total Users",
                value=str(total_users),
                inline=True
            )

            # List users who used it
            used_by = key_info.get("used_by", [])
            if used_by:
                users_text = "\n".join([f"<@{user_id}>" for user_id in used_by[:10]])
                if len(used_by) > 10:
                    users_text += f"\n...and {len(used_by) - 10} more"

                embed.add_field(
                    name="Used By",
                    value=users_text,
                    inline=False
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/keyinfo failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="revokekey", description="Revoke (disable) a bypass key")
    @is_admin_or_owner()
    async def revoke_key(self, interaction: discord.Interaction, key: str):
        """Revoke bypass key"""
        await interaction.response.defer(ephemeral=True)

        try:
            success = await self.verification_repo.revoke_bypass_key(interaction.guild_id, key)

            if success:
                await interaction.followup.send(
                    f"**Key Revoked**\n\n"
                    f"The key `{key}` has been deactivated and can no longer be used.",
                    ephemeral=True
                )

                logger.info(
                    f"Bypass key revoked",
                    guild_id=interaction.guild_id,
                    key=key[:8],
                    by=interaction.user.id
                )
            else:
                await interaction.followup.send("Key not found or already revoked", ephemeral=True)

        except Exception as e:
            logger.error(f"/revokekey failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(VerificationKeyCommands(bot))
