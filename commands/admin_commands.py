"""
Admin Commands Cog

Administrative commands for bot management and status monitoring.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

from config import Config
from shared.logger import get_logger
from database.repositories import (
    UploadRepository,
    GuildConfigRepository,
    WorkerRepository
)
from upload.producer import UploadProducer, MediaScanner
from integrations.discord.channel_manager import ChannelManager

logger = get_logger(__name__)


def is_admin_or_owner():
    """Check if user is admin or bot owner"""
    async def predicate(interaction: discord.Interaction) -> bool:
        # Check if bot owner
        if interaction.user.id in Config.AUTHORIZED_USER_IDS:
            return True

        # Check if has admin role
        guild_config = Config.get_guild_config(interaction.guild_id)
        admin_role_id = guild_config.get_admin_role_id()

        if admin_role_id:
            return any(role.id == admin_role_id for role in interaction.user.roles)

        return False

    return app_commands.check(predicate)


class AdminCommands(commands.Cog):
    """Admin commands for bot management"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.upload_repo = UploadRepository()
        self.guild_config_repo = GuildConfigRepository()
        self.worker_repo = WorkerRepository()
        logger.info("Admin commands cog loaded")

    @app_commands.command(name="status", description="Show bot status and statistics")
    @is_admin_or_owner()
    async def status(self, interaction: discord.Interaction):
        """Show bot status"""
        await interaction.response.defer()

        try:
            # Get guild stats
            guild_stats = await self.upload_repo.get_guild_stats(interaction.guild_id)

            # Get worker stats
            worker_stats = await self.worker_repo.get_worker_stats()

            # Get active workers
            active_workers = await self.worker_repo.get_active_workers()

            # Build embed
            embed = discord.Embed(
                title=f"{Config.BOT_NAME} Status",
                description=f"Multi-Agent Upload System v{Config.BOT_VERSION}",
                color=discord.Color.blue()
            )

            # Upload stats
            embed.add_field(
                name="Upload Statistics",
                value=f"**Total Files**: {guild_stats['total_files']:,}\n"
                      f"**Total Size**: {self._format_bytes(guild_stats['total_size'])}\n"
                      f"**Folders**: {guild_stats['folders']}",
                inline=True
            )

            # Worker stats
            embed.add_field(
                name="Worker Status",
                value=f"**Active**: {worker_stats['active']}\n"
                      f"**Dead**: {worker_stats['dead']}\n"
                      f"**Processing**: {worker_stats['total_tasks']} tasks",
                inline=True
            )

            # Active workers list
            if active_workers:
                workers_text = "\n".join(
                    f"• `{instance_id}` ({worker.get('current_tasks', 0)} tasks)"
                    for instance_id, worker in list(active_workers.items())[:5]
                )
                if len(active_workers) > 5:
                    workers_text += f"\n*...and {len(active_workers) - 5} more*"
            else:
                workers_text = "*No active workers*"

            embed.add_field(
                name="Active Workers",
                value=workers_text,
                inline=False
            )

            # Latest upload
            if guild_stats['latest_upload']:
                embed.set_footer(text=f"Latest upload: {guild_stats['latest_upload']}")

            await interaction.followup.send(embed=embed)

            logger.info(f"/status command used", user_id=interaction.user.id, guild_id=interaction.guild_id)

        except Exception as e:
            logger.error(f"/status command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Failed to get status: {e}", ephemeral=True)

    @app_commands.command(name="scan", description="Scan media directory and enqueue uploads")
    @is_admin_or_owner()
    async def scan(
        self,
        interaction: discord.Interaction,
        folder: Optional[str] = None
    ):
        """Scan media directory and enqueue new uploads"""
        await interaction.response.defer()

        try:
            producer = UploadProducer(self.upload_repo)

            # Scan and enqueue
            folders = [folder] if folder else None
            stats = await producer.scan_and_enqueue(
                guild_id=interaction.guild_id,
                folders=folders
            )

            # Build response
            embed = discord.Embed(
                title="Media Scan Complete",
                color=discord.Color.green()
            )

            embed.add_field(
                name="Scan Results",
                value=f"**Scanned**: {stats['scanned']} files\n"
                      f"**Valid**: {stats['validated']} files\n"
                      f"**Duplicates**: {stats['duplicates']} files\n"
                      f"**Enqueued**: {stats['enqueued']} files\n"
                      f"**Errors**: {stats['errors']} files",
                inline=False
            )

            # Per-folder breakdown
            if stats['folders']:
                folder_text = "\n".join(
                    f"**{name}**: {info['enqueued']}/{info['scanned']} enqueued"
                    for name, info in list(stats['folders'].items())[:10]
                )
                embed.add_field(
                    name="Folders",
                    value=folder_text,
                    inline=False
                )

            await interaction.followup.send(embed=embed)

            logger.info(
                f"/scan command used",
                user_id=interaction.user.id,
                guild_id=interaction.guild_id,
                enqueued=stats['enqueued']
            )

        except Exception as e:
            logger.error(f"/scan command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Scan failed: {e}", ephemeral=True)

    @app_commands.command(name="setup-roles", description="Configure guild roles for permissions")
    @is_admin_or_owner()
    async def setup_roles(
        self,
        interaction: discord.Interaction,
        admin_role: Optional[discord.Role] = None,
        whitelist_role: Optional[discord.Role] = None,
        view_only_role: Optional[discord.Role] = None
    ):
        """Setup guild roles"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Update roles in Firebase
            await self.guild_config_repo.update_roles(
                guild_id=interaction.guild_id,
                admin_role_id=admin_role.id if admin_role else None,
                whitelist_role_id=whitelist_role.id if whitelist_role else None,
                view_only_role_id=view_only_role.id if view_only_role else None
            )

            # Build response
            roles_text = []
            if admin_role:
                roles_text.append(f"**Admin**: {admin_role.mention}")
            if whitelist_role:
                roles_text.append(f"**Whitelist**: {whitelist_role.mention}")
            if view_only_role:
                roles_text.append(f"**View Only**: {view_only_role.mention}")

            if not roles_text:
                await interaction.followup.send("No roles specified", ephemeral=True)
                return

            embed = discord.Embed(
                title="Roles Configured",
                description="\n".join(roles_text),
                color=discord.Color.green()
            )

            await interaction.followup.send(embed=embed, ephemeral=True)

            logger.info(
                f"/setup-roles command used",
                user_id=interaction.user.id,
                guild_id=interaction.guild_id
            )

        except Exception as e:
            logger.error(f"/setup-roles command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Failed to setup roles: {e}", ephemeral=True)

    @app_commands.command(name="reorganize", description="Reorganize channels into categories")
    @is_admin_or_owner()
    async def reorganize(self, interaction: discord.Interaction):
        """Reorganize channels into proper categories"""
        await interaction.response.defer()

        try:
            channel_manager = ChannelManager(self.bot)

            # Reorganize categories
            stats = await channel_manager.reorganize_categories(interaction.guild)

            embed = discord.Embed(
                title="Categories Reorganized",
                description=f"**Moved**: {stats['moved']} channels\n"
                           f"**Errors**: {stats['errors']} errors",
                color=discord.Color.green()
            )

            await interaction.followup.send(embed=embed)

            logger.info(
                f"/reorganize command used",
                user_id=interaction.user.id,
                guild_id=interaction.guild_id,
                moved=stats['moved']
            )

        except Exception as e:
            logger.error(f"/reorganize command failed: {e}", exc_info=True)
            await interaction.followup.send(f"Reorganization failed: {e}", ephemeral=True)

    @staticmethod
    def _format_bytes(size: int) -> str:
        """Format bytes to human-readable string"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(AdminCommands(bot))
