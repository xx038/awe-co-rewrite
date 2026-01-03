"""
Manager Bot

Coordinates worker instances, monitors health, and manages task distribution.
Displays rotating Mac Miller lyrics as streaming status.
"""

import discord
from discord.ext import commands, tasks
import asyncio
from typing import Optional
from datetime import datetime

from config import Config
from shared.logger import get_logger, setup_logging
from shared.constants import HEARTBEAT_TIMEOUT, WorkerStatus
from database.repositories import WorkerRepository
from integrations.firebase.client import FirebaseClient
from upload.queue import UploadQueue
from core.exceptions import ManagerError

logger = get_logger(__name__)


class ManagerBot:
    """
    Manager bot - coordinates workers and monitors system health

    Responsibilities:
    - Monitor worker heartbeats
    - Detect dead workers (heartbeat timeout)
    - Reassign tasks from dead workers
    - Provide admin commands for monitoring
    - Rotate Mac Miller lyrics as status
    - Leader election (if multiple managers)
    """

    def __init__(self):
        """Initialize manager bot"""
        self.instance_id = "manager-main"

        # Setup logging
        setup_logging(instance_id=self.instance_id)
        logger.info("Manager bot initializing", instance_id=self.instance_id)

        # Initialize Firebase
        FirebaseClient.initialize()

        # Initialize repositories
        self.worker_repo = WorkerRepository()
        self.upload_queue = UploadQueue()

        # Initialize Discord bot
        intents = discord.Intents.default()
        intents.guilds = True

        self.bot = commands.Bot(
            command_prefix="/",
            intents=intents,
            help_command=None
        )

        # Status rotation
        self.status_index = 0

        # Setup bot events
        self._setup_events()

        logger.info("Manager bot initialized", instance_id=self.instance_id)

    def _setup_events(self):
        """Setup Discord bot events"""

        @self.bot.event
        async def on_ready():
            """Bot ready event"""
            await self._on_ready()

    async def _on_ready(self):
        """Handle bot ready event"""
        logger.info(
            f"Manager bot ready!",
            instance_id=self.instance_id,
            guilds=len(self.bot.guilds),
            user=str(self.bot.user)
        )

        # Set initial streaming status (first lyric)
        await self._update_status()

        # Sync slash commands
        try:
            logger.info("Syncing manager slash commands...")
            synced = await self.bot.tree.sync()
            logger.info(f"Synced {len(synced)} manager slash commands")
        except Exception as e:
            logger.error(f"Failed to sync slash commands: {e}", exc_info=True)

        # Start background tasks
        self.health_monitor_task.start()
        self.status_rotation_task.start()

        logger.info("Manager bot fully initialized and active")

    async def _update_status(self):
        """Update Discord streaming status with current lyric"""
        try:
            # Get current lyric
            lyric = Config.MANAGER_STATUS_LYRICS[self.status_index]

            # Update status
            activity = discord.Streaming(
                name=lyric,
                url=Config.STREAMING_URL
            )
            await self.bot.change_presence(activity=activity)

            logger.debug(
                f"Status updated",
                lyric=lyric,
                index=self.status_index
            )

        except Exception as e:
            logger.error(f"Failed to update status: {e}", exc_info=True)

    @tasks.loop(seconds=Config.MANAGER_STATUS_ROTATION_INTERVAL)
    async def status_rotation_task(self):
        """Rotate Mac Miller lyrics every 15 minutes"""
        try:
            # Move to next lyric
            self.status_index = (self.status_index + 1) % len(Config.MANAGER_STATUS_LYRICS)

            # Update status
            await self._update_status()

            logger.info(
                f"Rotated status to lyric {self.status_index + 1}/{len(Config.MANAGER_STATUS_LYRICS)}",
                lyric=Config.MANAGER_STATUS_LYRICS[self.status_index]
            )

        except Exception as e:
            logger.error(f"Status rotation failed: {e}", exc_info=True)

    @status_rotation_task.before_loop
    async def before_status_rotation(self):
        """Wait until bot is ready before starting status rotation"""
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=HEARTBEAT_TIMEOUT / 2)  # Check every 60 seconds
    async def health_monitor_task(self):
        """Monitor worker health and reassign tasks from dead workers"""
        try:
            # Get dead workers
            dead_workers = await self.worker_repo.get_dead_workers()

            if dead_workers:
                logger.warning(f"Detected {len(dead_workers)} dead workers")

                for instance_id, worker_data in dead_workers.items():
                    # Mark as dead in Firebase
                    await self.worker_repo.mark_worker_dead(instance_id)

                    # Reassign tasks
                    reassigned = await self.upload_queue.reassign_worker_tasks(instance_id)

                    logger.warning(
                        f"Dead worker handled: {instance_id}",
                        reassigned_tasks=reassigned
                    )

            # Get active workers
            active_workers = await self.worker_repo.get_active_workers()

            # Get queue stats
            queue_stats = await self.upload_queue.get_stats()

            logger.debug(
                f"Health check complete",
                active_workers=len(active_workers),
                dead_workers=len(dead_workers),
                pending_tasks=queue_stats.get("pending", 0),
                processing_tasks=queue_stats.get("processing", 0)
            )

        except Exception as e:
            logger.error(f"Health monitor failed: {e}", exc_info=True)

    @health_monitor_task.before_loop
    async def before_health_monitor(self):
        """Wait until bot is ready before starting health monitor"""
        await self.bot.wait_until_ready()

    async def start(self):
        """Start manager bot"""
        logger.info(f"Starting manager bot: {self.instance_id}")

        try:
            # Load manager cogs
            await self._load_cogs()

            # Start Discord bot
            await self.bot.start(Config.MANAGER_BOT_TOKEN)

        except Exception as e:
            logger.error(f"Manager bot failed to start: {e}", exc_info=True)
            raise ManagerError(f"Failed to start manager bot: {e}")

    async def _load_cogs(self):
        """Load manager-specific command cogs"""
        cogs = [
            "manager.manager_commands"
        ]

        for cog in cogs:
            try:
                await self.bot.load_extension(cog)
                logger.info(f"Loaded manager cog: {cog}")
            except Exception as e:
                logger.error(f"Failed to load cog {cog}: {e}", exc_info=True)

    async def stop(self):
        """Stop manager bot gracefully"""
        logger.info(f"Stopping manager bot: {self.instance_id}")

        try:
            # Stop background tasks
            if self.health_monitor_task.is_running():
                self.health_monitor_task.cancel()

            if self.status_rotation_task.is_running():
                self.status_rotation_task.cancel()

            # Close bot
            await self.bot.close()

            logger.info("Manager bot stopped cleanly")

        except Exception as e:
            logger.error(f"Error during manager shutdown: {e}", exc_info=True)

    def run(self):
        """Run manager bot (blocking)"""
        try:
            asyncio.run(self.start())
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
            asyncio.run(self.stop())
        except Exception as e:
            logger.error(f"Manager bot crashed: {e}", exc_info=True)
            raise
