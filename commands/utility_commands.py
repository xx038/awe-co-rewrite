"""
Utility Commands Cog

General utility commands (ping, help, info).
"""

import discord
from discord import app_commands
from discord.ext import commands
import time

from config import Config
from shared.logger import get_logger
from shared.constants import BOT_VERSION, BOT_NAME, BOT_DESCRIPTION

logger = get_logger(__name__)


class UtilityCommands(commands.Cog):
    """Utility commands"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        logger.info("Utility commands cog loaded")

    @app_commands.command(name="ping", description="Check bot latency")
    async def ping(self, interaction: discord.Interaction):
        """Check bot latency"""
        # Measure response time
        start = time.perf_counter()
        await interaction.response.defer(ephemeral=True)
        end = time.perf_counter()

        response_time = (end - start) * 1000
        websocket_latency = self.bot.latency * 1000

        embed = discord.Embed(
            title="Pong",
            color=discord.Color.blue()
        )

        embed.add_field(
            name="Response Time",
            value=f"{response_time:.2f}ms",
            inline=True
        )

        embed.add_field(
            name="WebSocket Latency",
            value=f"{websocket_latency:.2f}ms",
            inline=True
        )

        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="info", description="Show bot information")
    async def info(self, interaction: discord.Interaction):
        """Show bot info"""
        await interaction.response.defer(ephemeral=True)

        embed = discord.Embed(
            title=f"{BOT_NAME}",
            description=BOT_DESCRIPTION,
            color=discord.Color.blue()
        )

        embed.add_field(
            name="Version",
            value=f"v{BOT_VERSION}",
            inline=True
        )

        embed.add_field(
            name="Guilds",
            value=str(len(self.bot.guilds)),
            inline=True
        )

        embed.add_field(
            name="Framework",
            value=f"discord.py {discord.__version__}",
            inline=True
        )

        embed.add_field(
            name="Features",
            value="Multi-agent upload system\n"
                  "Automatic file processing\n"
                  "Whitelist & verification\n"
                  "Invite tracking\n"
                  "Worker coordination",
            inline=False
        )

        embed.set_footer(text=f"Instance: {getattr(self.bot, 'instance_id', 'unknown')}")

        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="help", description="Show available commands")
    async def help(self, interaction: discord.Interaction):
        """Show help"""
        await interaction.response.defer(ephemeral=True)

        # Check if user is admin
        is_admin = False
        if interaction.user.id in Config.AUTHORIZED_USER_IDS:
            is_admin = True
        else:
            guild_config = Config.get_guild_config(interaction.guild_id)
            admin_role_id = guild_config.get_admin_role_id()
            if admin_role_id:
                is_admin = any(role.id == admin_role_id for role in interaction.user.roles)

        embed = discord.Embed(
            title=f"{BOT_NAME} Commands",
            color=discord.Color.blue()
        )

        # Utility commands (everyone)
        embed.add_field(
            name="Utility",
            value="`/ping` - Check bot latency\n"
                  "`/info` - Show bot information\n"
                  "`/help` - Show this message",
            inline=False
        )

        # Whitelist commands (everyone can check)
        embed.add_field(
            name="Whitelist",
            value="`/whitelist-check` - Check whitelist status",
            inline=False
        )

        # Admin commands
        if is_admin:
            embed.add_field(
                name="Admin Commands",
                value="`/status` - Show bot status\n"
                      "`/scan` - Scan media directory\n"
                      "`/setup-roles` - Configure roles\n"
                      "`/reorganize` - Reorganize categories",
                inline=False
            )

            embed.add_field(
                name="Whitelist Management",
                value="`/whitelist-add` - Add user to whitelist\n"
                      "`/whitelist-remove` - Remove from whitelist\n"
                      "`/whitelist-list` - List whitelisted users",
                inline=False
            )

            embed.add_field(
                name="Verification Management",
                value="`/verify` - Post verification button\n"
                      "`/key` - Generate bypass key\n"
                      "`/verify-user` - Manually verify user\n"
                      "`/unverify-user` - Remove verification\n"
                      "`/verified-list` - List verified users",
                inline=False
            )

        embed.set_footer(text="Use /help to see this message again")

        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    """Setup function for cog"""
    await bot.add_cog(UtilityCommands(bot))
