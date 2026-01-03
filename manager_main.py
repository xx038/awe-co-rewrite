"""
Royauté Discord Bot - Manager Bot Entry Point

This is the main entry point for the manager bot. The manager bot coordinates
worker instances, distributes tasks, monitors health, and provides admin commands.
"""

import asyncio
import sys
from pathlib import Path

# Add royauté to Python path
sys.path.insert(0, str(Path(__file__).parent))

from config import Config
from shared.logger import setup_logging, get_logger
from core.exceptions import ConfigurationError


async def main():
    """Main entry point for manager bot"""

    print("=" * 60)
    print("Royauté Discord Bot - Manager Instance")
    print("Worker Coordination & Task Distribution v2.0")
    print("=" * 60)

    try:
        # Validate configuration
        Config.validate()

        # Ensure manager bot is enabled
        if not Config.MANAGER_BOT_ENABLED:
            raise ConfigurationError(
                "Manager bot started with MANAGER_BOT_ENABLED=false. "
                "Set MANAGER_BOT_ENABLED=true in .env to enable manager bot."
            )

        if not Config.MANAGER_BOT_TOKEN:
            raise ConfigurationError(
                "MANAGER_BOT_TOKEN not set in .env file. "
                "Manager bot requires a separate Discord bot token."
            )

        # Initialize logging
        setup_logging(instance_id="manager")
        logger = get_logger(__name__, instance_id="manager")

        logger.info("=" * 60)
        logger.info("Starting Royauté Manager Bot")
        logger.info("=" * 60)
        logger.info(f"Coordinating workers across {len(Config.GUILD_IDS)} guild(s)")

        # Import here to avoid circular dependencies
        from manager.manager_bot import ManagerBot

        # Create and start manager bot
        manager = ManagerBot()
        logger.info("Initializing manager bot...")

        # Run manager (blocking)
        manager.run()

    except ConfigurationError as e:
        print(f"❌ Configuration Error: {e}")
        print("\nPlease check your .env file and ensure all required values are set.")
        print("See .env.example for reference.")
        sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Received shutdown signal (Ctrl+C)")
        logger.info("Shutting down gracefully...")
        logger.info("Releasing leader lease...")
        # Graceful shutdown handled by manager_bot

    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Manager bot stopped")
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)
