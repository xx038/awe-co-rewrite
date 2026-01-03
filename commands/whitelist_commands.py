"""
Whitelist Commands Cog

Commands for managing user whitelist for restricted folders.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

from config import Config
from shared.logger import get_logger
from database.repositories import WhitelistRepository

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


class WhitelistCommands(commands.Cog):
    """Whitelist management commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.whitelist_repo = WhitelistRepository()
        logger.info("Whitelist commands cog loaded")

    @app_commands.command(name="whitelist-add", description="Add user to whitelist")
    @is_admin_or_owner()
    async def whitelist_add(
        self,
        interaction: discord.Interaction,
        user: discord.Member
    ):
        """Add user to whitelist"""
        await interaction.response.defer(ephemeral=True)

        try:
            success = await self.whitelist_repo.add_user(
                guild_id=interaction.guild_id,
                user_id=user.id,
                username=str(user),
                folders=["all"],
                added_by=interaction.user.id
            )

            if success:
                embed = discord.Embed(
                    title="User Whitelisted",
                    description=f"{user.mention} has been added to the whitelist",
                    color=discord.Color.green()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)

                logger.info(
                    f"User whitelisted: {user}",
                    user_id=user.id,
                    guild_id=interaction.guild_id,
                    by=interaction.user.id
                )
            else:
                await interaction.followup.send("Failed to whitelist user", ephemeral=True)

        except Exception as e:
            logger.error(f"/whitelist-add failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="whitelist-remove", description="Remove user from whitelist")
    @is_admin_or_owner()
    async def whitelist_remove(
        self,
        interaction: discord.Interaction,
        user: discord.Member
    ):
        """Remove user from whitelist"""
        await interaction.response.defer(ephemeral=True)

        try:
            success = await self.whitelist_repo.remove_user(
                guild_id=interaction.guild_id,
                user_id=user.id
            )

            if success:
                embed = discord.Embed(
                    title="User Removed",
                    description=f"{user.mention} has been removed from the whitelist",
                    color=discord.Color.orange()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)

                logger.info(
                    f"User removed from whitelist: {user}",
                    user_id=user.id,
                    guild_id=interaction.guild_id
                )
            else:
                await interaction.followup.send("User not in whitelist", ephemeral=True)

        except Exception as e:
            logger.error(f"/whitelist-remove failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="whitelist-list", description="List all whitelisted users")
    @is_admin_or_owner()
    async def whitelist_list(self, interaction: discord.Interaction):
        """List whitelisted users"""
        await interaction.response.defer(ephemeral=True)

        try:
            all_users = await self.whitelist_repo.get_all_users(interaction.guild_id)

            if not all_users:
                await interaction.followup.send("No users in whitelist", ephemeral=True)
                return

            # Build embed
            embed = discord.Embed(
                title=f"Whitelisted Users ({len(all_users)})",
                color=discord.Color.blue()
            )

            # Group users (max 25 per embed)
            users_text = []
            for user_id, user_data in list(all_users.items())[:25]:
                username = user_data.get("username", f"User-{user_id}")
                folders = user_data.get("folders", ["all"])
                folder_text = ", ".join(folders[:3])
                if len(folders) > 3:
                    folder_text += f" +{len(folders) - 3} more"

                users_text.append(f"<@{user_id}> - `{folder_text}`")

            embed.description = "\n".join(users_text)

            if len(all_users) > 25:
                embed.set_footer(text=f"Showing 25 of {len(all_users)} users")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/whitelist-list failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="whitelist-check", description="Check if user is whitelisted")
    async def whitelist_check(
        self,
        interaction: discord.Interaction,
        user: Optional[discord.Member] = None
    ):
        """Check whitelist status"""
        await interaction.response.defer(ephemeral=True)

        check_user = user or interaction.user

        try:
            is_whitelisted = await self.whitelist_repo.is_whitelisted(
                guild_id=interaction.guild_id,
                user_id=check_user.id
            )

            if is_whitelisted:
                user_data = await self.whitelist_repo.get_user(
                    guild_id=interaction.guild_id,
                    user_id=check_user.id
                )

                folders = user_data.get("folders", ["all"])
                added_at = user_data.get("added_at", "Unknown")

                embed = discord.Embed(
                    title="User is Whitelisted",
                    description=f"{check_user.mention}",
                    color=discord.Color.green()
                )
                embed.add_field(name="Folders", value=", ".join(folders))
                embed.add_field(name="Added", value=added_at)

                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                embed = discord.Embed(
                    title="User Not Whitelisted",
                    description=f"{check_user.mention} is not in the whitelist",
                    color=discord.Color.red()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/whitelist-check failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(WhitelistCommands(bot))
