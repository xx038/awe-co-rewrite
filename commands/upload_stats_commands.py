"""
Upload Statistics Commands

Commands for viewing upload statistics and leaderboards.
"""

import discord
from discord import app_commands
from discord.ext import commands

from config import Config
from shared.logger import get_logger
from database.repositories import UploadRepository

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


class UploadStatsCommands(commands.Cog):
    """Upload statistics commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.upload_repo = UploadRepository()
        logger.info("Upload stats commands cog loaded")

    @app_commands.command(name="uploadstats", description="Show upload statistics and leaderboard")
    @is_admin_or_owner()
    async def upload_stats(self, interaction: discord.Interaction):
        """Show guild-wide upload statistics"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Get leaderboard data
            leaderboard = await self.upload_repo.get_upload_leaderboard(interaction.guild_id)

            total_files = leaderboard.get("total_files", 0)
            total_size = leaderboard.get("total_size", 0)
            total_uploaders = leaderboard.get("total_uploaders", 0)
            top_uploaders = leaderboard.get("top_uploaders", [])
            recent_uploads = leaderboard.get("recent_uploads", [])

            if total_files == 0:
                await interaction.followup.send("No upload data available", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"Upload Statistics - {interaction.guild.name}",
                color=discord.Color.green()
            )

            # Guild totals
            embed.add_field(
                name="Total Files",
                value=str(total_files),
                inline=True
            )

            embed.add_field(
                name="Total Size",
                value=self._format_file_size(total_size),
                inline=True
            )

            embed.add_field(
                name="Active Uploaders",
                value=str(total_uploaders),
                inline=True
            )

            # Top uploaders
            if top_uploaders:
                leaderboard_text = []
                for uploader in top_uploaders[:10]:
                    rank = uploader.get("rank", 0)
                    folder_name = uploader.get("folder_name", "Unknown")
                    file_count = uploader.get("file_count", 0)
                    total_size_bytes = uploader.get("total_size", 0)
                    size_str = self._format_file_size(total_size_bytes)

                    leaderboard_text.append(
                        f"{rank}. **{folder_name}** - {file_count} files ({size_str})"
                    )

                embed.add_field(
                    name="Top Uploaders",
                    value="\n".join(leaderboard_text),
                    inline=False
                )

            # Recent activity
            if recent_uploads:
                recent_text = []
                for upload in recent_uploads[:5]:
                    folder_name = upload.get("folder_name", "Unknown")
                    file_path = upload.get("file_path", "")
                    filename = file_path.split("/")[-1] if "/" in file_path else file_path.split("\\")[-1] if "\\" in file_path else file_path
                    uploaded_at = upload.get("uploaded_at", "")

                    # Truncate filename if too long
                    if len(filename) > 30:
                        filename = filename[:27] + "..."

                    time_str = uploaded_at[:16] if len(uploaded_at) > 16 else uploaded_at

                    recent_text.append(f"{folder_name} - {filename} ({time_str})")

                embed.add_field(
                    name="Recent Activity",
                    value="\n".join(recent_text),
                    inline=False
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/uploadstats failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @staticmethod
    def _format_file_size(size_bytes: int) -> str:
        """Format file size in human-readable format"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.2f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(UploadStatsCommands(bot))
