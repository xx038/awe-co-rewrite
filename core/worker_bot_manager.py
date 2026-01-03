"""
Worker Bot Manager

Manages worker bot lifecycle, heartbeat system, and upload queue consumption.
"""

import discord
from discord.ext import commands, tasks
import asyncio
import secrets
import socket
from typing import Optional
from datetime import datetime

from config import Config
from shared.logger import get_logger, setup_logging
from shared.constants import (
    DOM_CORLEO_SONGS,
    DESTROY_LONELY_SONGS,
    HEARTBEAT_INTERVAL,
    WorkerStatus
)
from database.repositories import (
    WorkerRepository,
    UploadRepository,
    GuildConfigRepository
)
from integrations.discord.channel_manager import ChannelManager
from integrations.firebase.client import FirebaseClient
from upload.consumer import UploadConsumer
from upload.uploader import MediaUploader
from shared.rate_limiter import RateLimiter
from core.exceptions import WorkerError

logger = get_logger(__name__)


class WorkerBotManager:
    """
    Worker bot manager - handles worker lifecycle and coordination

    Responsibilities:
    - Generate unique worker instance ID
    - Register with Firebase coordination
    - Send heartbeats every 30 seconds
    - Consume upload queue in background
    - Handle graceful shutdown
    - Manage Discord bot lifecycle
    """

    def __init__(self):
        """Initialize worker bot manager"""
        # Generate unique instance ID
        self.instance_id = self._generate_instance_id()
        self.hostname = socket.gethostname()

        # Setup logging with instance ID
        setup_logging(instance_id=self.instance_id)
        logger.info(f"Worker bot manager initializing", instance_id=self.instance_id)

        # Initialize Firebase
        FirebaseClient.initialize()

        # Initialize repositories
        self.worker_repo = WorkerRepository()
        self.upload_repo = UploadRepository()
        self.guild_config_repo = GuildConfigRepository()

        # Initialize Discord bot
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.message_content = True
        intents.invites = True

        self.bot = commands.Bot(
            command_prefix="!",  # Legacy prefix, we use slash commands
            intents=intents,
            help_command=None  # Disable default help command
        )

        # Initialize managers
        self.channel_manager = ChannelManager(self.bot)
        self.uploader = MediaUploader(RateLimiter())

        # Upload consumer (initialized after bot ready)
        self.consumer: Optional[UploadConsumer] = None

        # Setup bot events
        self._setup_events()

        logger.info(
            f"Worker bot manager initialized",
            instance_id=self.instance_id,
            hostname=self.hostname
        )

    def _generate_instance_id(self) -> str:
        """
        Generate unique worker instance ID using song names

        Format: {artist}-{song}-{random}
        Example: corleo-diamonds-a3f2

        Returns:
            Unique instance ID string
        """
        import random

        # Randomly choose between Dom Corleo and Destroy Lonely
        if random.choice([True, False]):
            artist = "corleo"
            song = random.choice(DOM_CORLEO_SONGS)
        else:
            artist = "lonely"
            song = random.choice(DESTROY_LONELY_SONGS)

        # Add random suffix for uniqueness
        random_suffix = secrets.token_hex(2)

        return f"{artist}-{song}-{random_suffix}"

    def _setup_events(self):
        """Setup Discord bot events"""

        @self.bot.event
        async def on_ready():
            """Bot ready event"""
            await self._on_ready()

        @self.bot.event
        async def on_guild_join(guild: discord.Guild):
            """Guild join event"""
            await self._on_guild_join(guild)

        @self.bot.event
        async def on_guild_remove(guild: discord.Guild):
            """Guild remove event"""
            await self._on_guild_remove(guild)

    async def _on_ready(self):
        """Handle bot ready event"""
        logger.info(
            f"Worker bot ready!",
            instance_id=self.instance_id,
            guilds=len(self.bot.guilds),
            user=str(self.bot.user)
        )

        # Auto-discover and register all guilds
        for guild in self.bot.guilds:
            Config.register_guild(guild.id)
            # Create default config if needed
            await self.guild_config_repo.create_default_config(guild.id)

        logger.info(f"Auto-discovered {len(self.bot.guilds)} guilds")

        # Register worker in Firebase
        await self.worker_repo.register_worker(
            instance_id=self.instance_id,
            hostname=self.hostname,
            guild_ids=Config.GUILD_IDS
        )

        # Set streaming status
        activity = discord.Streaming(
            name=Config.STREAMING_STATUS,
            url=Config.STREAMING_URL
        )
        await self.bot.change_presence(activity=activity)

        logger.info(f"Set streaming status: {Config.STREAMING_STATUS}")

        # Sync slash commands
        try:
            logger.info("Syncing slash commands...")
            synced = await self.bot.tree.sync()
            logger.info(f"Synced {len(synced)} slash commands globally")
        except Exception as e:
            logger.error(f"Failed to sync slash commands: {e}", exc_info=True)

        # Initialize and start upload consumer
        self.consumer = UploadConsumer(
            instance_id=self.instance_id,
            bot=self.bot,
            upload_repository=self.upload_repo,
            channel_manager=self.channel_manager,
            uploader=self.uploader
        )
        await self.consumer.start()

        # Start heartbeat task
        self.heartbeat_task.start()

        # Update status to active
        await self.worker_repo.update_status(
            self.instance_id,
            WorkerStatus.ACTIVE
        )

        logger.info(f"Worker fully initialized and active")

    async def _on_guild_join(self, guild: discord.Guild):
        """Handle guild join event"""
        logger.info(f"Joined new guild: {guild.name}", guild_id=guild.id)

        # Register guild
        Config.register_guild(guild.id)

        # Create default config
        await self.guild_config_repo.create_default_config(guild.id)

        # Sync slash commands to new guild
        try:
            await self.bot.tree.sync(guild=guild)
            logger.info(f"Synced slash commands to {guild.name}", guild_id=guild.id)
        except Exception as e:
            logger.error(f"Failed to sync commands to {guild.name}: {e}", guild_id=guild.id)

    async def _on_guild_remove(self, guild: discord.Guild):
        """Handle guild remove event"""
        logger.info(f"Left guild: {guild.name}", guild_id=guild.id)

        # Unregister guild
        Config.unregister_guild(guild.id)

    @tasks.loop(seconds=HEARTBEAT_INTERVAL)
    async def heartbeat_task(self):
        """Send heartbeat to Firebase every 30 seconds"""
        try:
            # Get current task count from consumer
            current_tasks = 0
            if self.consumer:
                current_tasks = self.consumer.get_current_task_count()

            # Update heartbeat
            await self.worker_repo.update_heartbeat(
                self.instance_id,
                current_tasks=current_tasks
            )

            logger.debug(
                f"Heartbeat sent",
                instance_id=self.instance_id,
                current_tasks=current_tasks
            )

        except Exception as e:
            logger.error(f"Heartbeat failed: {e}", exc_info=True)

    @heartbeat_task.before_loop
    async def before_heartbeat(self):
        """Wait until bot is ready before starting heartbeat"""
        await self.bot.wait_until_ready()

    async def start(self):
        """Start worker bot"""
        logger.info(f"Starting worker bot: {self.instance_id}")

        try:
            # Load cogs
            await self._load_cogs()

            # Start Discord bot
            await self.bot.start(Config.DISCORD_BOT_TOKEN)

        except Exception as e:
            logger.error(f"Worker bot failed to start: {e}", exc_info=True)
            raise WorkerError(f"Failed to start worker bot: {e}")

    async def _load_cogs(self):
        """Load all command cogs and event handlers"""
        cogs = [
            # Command cogs
            "commands.admin_commands",
            "commands.whitelist_commands",
            "commands.verification_commands",
            "commands.verification_key_commands",
            "commands.utility_commands",
            "commands.invite_commands",
            "commands.upload_stats_commands",
            # Event handlers
            "events.dm_handler",
            "events.member_handler"
        ]

        for cog in cogs:
            try:
                await self.bot.load_extension(cog)
                logger.info(f"Loaded cog: {cog}")
            except Exception as e:
                logger.error(f"Failed to load cog {cog}: {e}", exc_info=True)

    async def stop(self):
        """Stop worker bot gracefully"""
        logger.info(f"Stopping worker bot: {self.instance_id}")

        try:
            # Stop heartbeat
            if self.heartbeat_task.is_running():
                self.heartbeat_task.cancel()

            # Stop consumer
            if self.consumer:
                await self.consumer.stop()

            # Update status to dead
            await self.worker_repo.update_status(
                self.instance_id,
                WorkerStatus.DEAD
            )

            # Unregister worker
            await self.worker_repo.unregister_worker(self.instance_id)

            # Close bot
            await self.bot.close()

            logger.info(f"Worker bot stopped cleanly")

        except Exception as e:
            logger.error(f"Error during worker shutdown: {e}", exc_info=True)

    def run(self):
        """Run worker bot (blocking)"""
        try:
            asyncio.run(self.start())
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
            asyncio.run(self.stop())
        except Exception as e:
            logger.error(f"Worker bot crashed: {e}", exc_info=True)
            raise
