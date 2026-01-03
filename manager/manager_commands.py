"""
Manager Commands Cog

Special commands for manager bot to monitor and control workers.
"""

import discord
from discord import app_commands
from discord.ext import commands

from config import Config
from shared.logger import get_logger
from database.repositories import WorkerRepository
from upload.queue import UploadQueue

logger = get_logger(__name__)


def is_owner():
    """Check if user is bot owner"""
    async def predicate(interaction: discord.Interaction) -> bool:
        return interaction.user.id in Config.AUTHORIZED_USER_IDS

    return app_commands.check(predicate)


class ManagerCommands(commands.Cog):
    """Manager bot monitoring commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.worker_repo = WorkerRepository()
        self.upload_queue = UploadQueue()
        logger.info("Manager commands cog loaded")

    @app_commands.command(name="manager-status", description="Show manager system status")
    @is_owner()
    async def manager_status(self, interaction: discord.Interaction):
        """Show manager status"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Get worker stats
            worker_stats = await self.worker_repo.get_worker_stats()
            active_workers = await self.worker_repo.get_active_workers()
            dead_workers = await self.worker_repo.get_dead_workers()

            # Get queue stats
            queue_stats = await self.upload_queue.get_stats()

            # Build embed
            embed = discord.Embed(
                title="Manager System Status",
                description="Worker coordination and task distribution",
                color=discord.Color.blue()
            )

            # Worker stats
            embed.add_field(
                name="Worker Status",
                value=f"Active: {worker_stats['active']}\n"
                      f"Dead: {worker_stats['dead']}\n"
                      f"Total: {worker_stats['total']}",
                inline=True
            )

            # Queue stats
            embed.add_field(
                name="Queue Status",
                value=f"Pending: {queue_stats.get('pending', 0)}\n"
                      f"Processing: {queue_stats.get('processing', 0)}\n"
                      f"Completed: {queue_stats.get('completed', 0)}",
                inline=True
            )

            # Active workers list
            if active_workers:
                workers_text = "\n".join(
                    f"`{instance_id}` - {worker.get('current_tasks', 0)} tasks\n"
                    f"└ {worker.get('hostname', 'unknown')}"
                    for instance_id, worker in list(active_workers.items())[:5]
                )
                if len(active_workers) > 5:
                    workers_text += f"\n...and {len(active_workers) - 5} more"

                embed.add_field(
                    name="Active Workers",
                    value=workers_text,
                    inline=False
                )

            # Dead workers (if any)
            if dead_workers:
                dead_text = "\n".join(
                    f"`{instance_id}` - died {worker.get('died_at', 'unknown')}"
                    for instance_id, worker in list(dead_workers.items())[:3]
                )
                if len(dead_workers) > 3:
                    dead_text += f"\n...and {len(dead_workers) - 3} more"

                embed.add_field(
                    name="Dead Workers",
                    value=dead_text,
                    inline=False
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

            logger.info(
                "/manager-status command used",
                user_id=interaction.user.id
            )

        except Exception as e:
            logger.error(f"/manager-status failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="manager-workers", description="List all workers with details")
    @is_owner()
    async def manager_workers(self, interaction: discord.Interaction):
        """List all workers"""
        await interaction.response.defer(ephemeral=True)

        try:
            all_workers = await self.worker_repo.get_all_workers()

            if not all_workers:
                await interaction.followup.send("No workers registered", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"Worker Instances ({len(all_workers)})",
                color=discord.Color.blue()
            )

            # List each worker
            for instance_id, worker in list(all_workers.items())[:10]:
                status = worker.get("status", "unknown")
                started_at = worker.get("started_at", "unknown")
                last_heartbeat = worker.get("last_heartbeat", "unknown")
                current_tasks = worker.get("current_tasks", 0)
                hostname = worker.get("hostname", "unknown")
                guilds = worker.get("guild_ids", [])

                status_text = {
                    "active": "Active",
                    "starting": "Starting",
                    "degraded": "Degraded",
                    "dead": "Dead"
                }.get(status, "Unknown")

                embed.add_field(
                    name=f"{status_text}: {instance_id}",
                    value=f"Status: `{status}`\n"
                          f"Tasks: {current_tasks}\n"
                          f"Host: {hostname}\n"
                          f"Guilds: {len(guilds)}\n"
                          f"Heartbeat: {last_heartbeat[:19] if len(last_heartbeat) > 19 else last_heartbeat}",
                    inline=True
                )

            if len(all_workers) > 10:
                embed.set_footer(text=f"Showing 10 of {len(all_workers)} workers")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/manager-workers failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="manager-queue", description="Show upload queue statistics")
    @is_owner()
    async def manager_queue(self, interaction: discord.Interaction):
        """Show queue stats"""
        await interaction.response.defer(ephemeral=True)

        try:
            queue_stats = await self.upload_queue.get_stats()

            embed = discord.Embed(
                title="Upload Queue Statistics",
                color=discord.Color.blue()
            )

            embed.add_field(
                name="Task Status",
                value=f"Pending: {queue_stats.get('pending', 0)}\n"
                      f"Processing: {queue_stats.get('processing', 0)}\n"
                      f"Completed: {queue_stats.get('completed', 0)}\n"
                      f"Failed: {queue_stats.get('failed', 0)}",
                inline=True
            )

            embed.add_field(
                name="Totals",
                value=f"Total Tasks: {queue_stats.get('total', 0)}\n"
                      f"Success Rate: {queue_stats.get('success_rate', 0):.1f}%",
                inline=True
            )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/manager-queue failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(ManagerCommands(bot))
