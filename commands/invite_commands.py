"""
Invite Commands

Commands for viewing invite statistics and leaderboards.
"""

import discord
from discord import app_commands
from discord.ext import commands

from config import Config
from shared.logger import get_logger
from database.repositories import InviteRepository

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


class InviteCommands(commands.Cog):
    """Invite statistics commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.invite_repo = InviteRepository()
        logger.info("Invite commands cog loaded")

    @app_commands.command(name="invitestats", description="Show invite statistics")
    @is_admin_or_owner()
    async def invite_stats(self, interaction: discord.Interaction):
        """Show guild-wide invite statistics"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Get detailed stats
            stats = await self.invite_repo.get_invite_stats_detailed(interaction.guild_id)

            embed = discord.Embed(
                title=f"Invite Statistics - {interaction.guild.name}",
                color=discord.Color.blue()
            )

            # Total joins
            embed.add_field(
                name="Total Joins",
                value=str(stats.get("total_joins", 0)),
                inline=True
            )

            # Tracked joins
            embed.add_field(
                name="Tracked Joins",
                value=str(stats.get("tracked_joins", 0)),
                inline=True
            )

            # Unknown joins
            embed.add_field(
                name="Unknown Joins",
                value=str(stats.get("unknown_joins", 0)),
                inline=True
            )

            # Auto-verified joins
            embed.add_field(
                name="Auto-Verified",
                value=str(stats.get("auto_verified_joins", 0)),
                inline=True
            )

            # Active invites
            embed.add_field(
                name="Active Invites",
                value=str(stats.get("active_invites", 0)),
                inline=True
            )

            # Verification invites
            embed.add_field(
                name="Verification Invites",
                value=str(stats.get("verification_invites", 0)),
                inline=True
            )

            # Top 5 inviters
            top_inviters = await self.invite_repo.get_top_inviters(interaction.guild_id, limit=5)

            if top_inviters:
                inviters_text = "\n".join([
                    f"{i+1}. <@{inv['inviter_id']}> - {inv['invite_count']} invites"
                    for i, inv in enumerate(top_inviters)
                ])
                embed.add_field(
                    name="Top Inviters",
                    value=inviters_text,
                    inline=False
                )

            # Recent joins
            recent_joins = (await self.invite_repo.get_all_joins(interaction.guild_id))
            if recent_joins:
                # Get last 5 joins
                joins_list = list(recent_joins.values())
                joins_list.sort(key=lambda x: x.get("joined_at", ""), reverse=True)

                recent_text = "\n".join([
                    f"<@{join.get('user_id')}> - {join.get('joined_at', 'Unknown')[:16]}"
                    for join in joins_list[:5]
                ])

                embed.add_field(
                    name="Recent Joins",
                    value=recent_text,
                    inline=False
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/invitestats failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)

    @app_commands.command(name="inviteleaderboard", description="Show invite leaderboard")
    @is_admin_or_owner()
    async def invite_leaderboard(self, interaction: discord.Interaction):
        """Show invite leaderboard"""
        await interaction.response.defer(ephemeral=True)

        try:
            # Get top 10 inviters
            top_inviters = await self.invite_repo.get_top_inviters(interaction.guild_id, limit=10)

            if not top_inviters:
                await interaction.followup.send("No invite data available", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"Invite Leaderboard - {interaction.guild.name}",
                color=discord.Color.gold()
            )

            # Build leaderboard
            leaderboard_text = []
            for i, inviter in enumerate(top_inviters, start=1):
                inviter_id = inviter.get("inviter_id")
                invite_count = inviter.get("invite_count", 0)

                # Medal for top 3
                medal = ""
                if i == 1:
                    medal = ""
                elif i == 2:
                    medal = ""
                elif i == 3:
                    medal = ""

                leaderboard_text.append(
                    f"{medal}{i}. <@{inviter_id}> - **{invite_count}** invite{'s' if invite_count != 1 else ''}"
                )

            embed.description = "\n".join(leaderboard_text)

            # Footer
            total_stats = await self.invite_repo.get_invite_stats(interaction.guild_id)
            embed.set_footer(text=f"Total invites tracked: {total_stats.get('tracked_joins', 0)}")

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"/inviteleaderboard failed: {e}", exc_info=True)
            await interaction.followup.send(f"Error: {e}", ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(InviteCommands(bot))
