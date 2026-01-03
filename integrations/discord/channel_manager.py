"""
Channel Manager

Manages Discord channel and webhook operations for upload system.
Handles category organization, channel creation, and webhook management.
"""

import discord
from typing import Dict, List, Optional
from shared.logger import get_logger
from shared.rate_limiter import RateLimiter
from config import Config, GuildConfig
from core.exceptions import ChannelManagerError

logger = get_logger(__name__)


class ChannelManager:
    """
    Discord channel and webhook manager

    Responsibilities:
    - Create/manage categories (Media Uploads, Whitelist Content)
    - Create channels per folder (folder -> channel mapping)
    - Create/manage webhooks for uploads
    - Handle permissions (view-only role, whitelist role)
    """

    def __init__(self, bot: discord.Client):
        """
        Initialize channel manager

        Args:
            bot: Discord bot instance
        """
        self.bot = bot
        self.rate_limiter = RateLimiter()
        self._webhook_cache: Dict[int, discord.Webhook] = {}  # channel_id -> webhook
        logger.info("Channel manager initialized")

    async def get_or_create_category(
        self,
        guild: discord.Guild,
        category_name: str,
        position: Optional[int] = None
    ) -> Optional[discord.CategoryChannel]:
        """
        Get or create category channel

        Args:
            guild: Discord guild
            category_name: Name of category
            position: Optional position in channel list

        Returns:
            CategoryChannel, or None if failed
        """
        # Check if category already exists
        for category in guild.categories:
            if category.name == category_name:
                logger.debug(f"Found existing category: {category_name}", guild_id=guild.id)
                return category

        # Create new category
        try:
            async def create_cat():
                return await guild.create_category(
                    name=category_name,
                    position=position
                )

            category = await self.rate_limiter.execute_with_retry(create_cat)

            logger.info(
                f"Created category: {category_name}",
                guild_id=guild.id,
                category_id=category.id
            )

            return category

        except discord.Forbidden:
            logger.error(f"Missing permissions to create category", guild_id=guild.id)
            return None
        except Exception as e:
            logger.error(f"Failed to create category: {e}", guild_id=guild.id, exc_info=True)
            return None

    async def get_or_create_channel(
        self,
        guild: discord.Guild,
        folder_name: str,
        guild_config: Optional[GuildConfig] = None
    ) -> Optional[discord.TextChannel]:
        """
        Get or create text channel for folder

        Args:
            guild: Discord guild
            folder_name: Folder name (becomes channel name)
            guild_config: Optional guild configuration

        Returns:
            TextChannel, or None if failed
        """
        if not guild_config:
            guild_config = Config.get_guild_config(guild.id)

        # Determine category based on folder
        is_whitelist_folder = folder_name in ["unamed"] or folder_name in guild_config.admin_only_folders
        category_name = guild_config.unamed_category_name if is_whitelist_folder else guild_config.category_name

        # Get or create category
        category = await self.get_or_create_category(guild, category_name)
        if not category:
            logger.error(f"Failed to get/create category: {category_name}", guild_id=guild.id)
            return None

        # Check if channel already exists in category
        for channel in category.text_channels:
            if channel.name == folder_name:
                logger.debug(f"Found existing channel: {folder_name}", guild_id=guild.id)
                return channel

        # Create new channel
        try:
            async def create_chan():
                return await guild.create_text_channel(
                    name=folder_name,
                    category=category
                )

            channel = await self.rate_limiter.execute_with_retry(create_chan)

            logger.info(
                f"Created channel: {folder_name}",
                guild_id=guild.id,
                channel_id=channel.id,
                category=category_name
            )

            # Set permissions if needed
            await self._setup_channel_permissions(channel, folder_name, guild_config)

            return channel

        except discord.Forbidden:
            logger.error(f"Missing permissions to create channel", guild_id=guild.id)
            return None
        except Exception as e:
            logger.error(f"Failed to create channel: {e}", guild_id=guild.id, exc_info=True)
            return None

    async def _setup_channel_permissions(
        self,
        channel: discord.TextChannel,
        folder_name: str,
        guild_config: GuildConfig
    ) -> bool:
        """
        Setup channel permissions based on folder type

        Args:
            channel: Text channel to configure
            folder_name: Folder name
            guild_config: Guild configuration

        Returns:
            True if permissions set successfully
        """
        try:
            guild = channel.guild

            # Admin-only folders
            if folder_name in guild_config.admin_only_folders:
                admin_role_id = guild_config.get_admin_role_id()
                if admin_role_id:
                    admin_role = guild.get_role(admin_role_id)
                    if admin_role:
                        # Only admins can view
                        await channel.set_permissions(guild.default_role, view_channel=False)
                        await channel.set_permissions(admin_role, view_channel=True)
                        logger.debug(f"Set admin-only permissions on {folder_name}")

            # Whitelist folders (unamed)
            elif folder_name in ["unamed"]:
                whitelist_role_id = guild_config.get_whitelist_role_id()
                view_only_role_id = guild_config.get_view_only_role_id()

                # Whitelist users can view and upload
                if whitelist_role_id:
                    whitelist_role = guild.get_role(whitelist_role_id)
                    if whitelist_role:
                        await channel.set_permissions(whitelist_role, view_channel=True)

                # View-only users can only view
                if view_only_role_id:
                    view_only_role = guild.get_role(view_only_role_id)
                    if view_only_role:
                        await channel.set_permissions(
                            view_only_role,
                            view_channel=True,
                            send_messages=False,
                            add_reactions=False
                        )

                logger.debug(f"Set whitelist permissions on {folder_name}")

            return True

        except Exception as e:
            logger.error(f"Failed to set channel permissions: {e}", exc_info=True)
            return False

    async def get_or_create_webhook(
        self,
        channel: discord.TextChannel,
        webhook_name: Optional[str] = None
    ) -> Optional[discord.Webhook]:
        """
        Get or create webhook for channel

        Args:
            channel: Text channel
            webhook_name: Optional webhook name (default: "Royauté Upload")

        Returns:
            Webhook, or None if failed
        """
        # Check cache
        if channel.id in self._webhook_cache:
            webhook = self._webhook_cache[channel.id]
            try:
                # Verify webhook still exists
                await webhook.fetch()
                return webhook
            except (discord.NotFound, discord.HTTPException):
                # Webhook deleted, remove from cache
                del self._webhook_cache[channel.id]

        webhook_name = webhook_name or "Royauté Upload"

        # Check existing webhooks
        try:
            webhooks = await channel.webhooks()
            for webhook in webhooks:
                if webhook.name == webhook_name:
                    logger.debug(f"Found existing webhook in {channel.name}")
                    self._webhook_cache[channel.id] = webhook
                    return webhook

        except discord.Forbidden:
            logger.error(f"Missing permissions to list webhooks", channel_id=channel.id)
            return None

        # Create new webhook
        try:
            async def create_hook():
                return await channel.create_webhook(name=webhook_name)

            webhook = await self.rate_limiter.execute_with_retry(create_hook)

            logger.info(
                f"Created webhook in {channel.name}",
                channel_id=channel.id,
                webhook_id=webhook.id
            )

            self._webhook_cache[channel.id] = webhook
            return webhook

        except discord.Forbidden:
            logger.error(f"Missing permissions to create webhook", channel_id=channel.id)
            return None
        except Exception as e:
            logger.error(f"Failed to create webhook: {e}", channel_id=channel.id, exc_info=True)
            return None

    async def reorganize_categories(
        self,
        guild: discord.Guild,
        guild_config: Optional[GuildConfig] = None
    ) -> Dict:
        """
        Reorganize existing channels into proper categories

        Moves channels to correct categories (Media Uploads vs Whitelist Content)
        without deleting any channels or content.

        Args:
            guild: Discord guild
            guild_config: Optional guild configuration

        Returns:
            Dict with stats: {moved, created_categories, errors}
        """
        if not guild_config:
            guild_config = Config.get_guild_config(guild.id)

        stats = {
            "moved": 0,
            "created_categories": 0,
            "errors": 0
        }

        # Get or create categories
        media_category = await self.get_or_create_category(guild, guild_config.category_name)
        unamed_category = await self.get_or_create_category(guild, guild_config.unamed_category_name)

        if not media_category or not unamed_category:
            logger.error("Failed to create categories for reorganization", guild_id=guild.id)
            return stats

        # Find all text channels (without category or in wrong category)
        for channel in guild.text_channels:
            try:
                # Determine correct category
                is_whitelist = channel.name in ["unamed"] or channel.name in guild_config.admin_only_folders
                correct_category = unamed_category if is_whitelist else media_category

                # Check if channel needs to be moved
                if channel.category != correct_category:
                    await channel.edit(category=correct_category)
                    logger.info(
                        f"Moved channel {channel.name} to {correct_category.name}",
                        guild_id=guild.id
                    )
                    stats["moved"] += 1

            except Exception as e:
                logger.error(f"Failed to move channel {channel.name}: {e}", guild_id=guild.id)
                stats["errors"] += 1

        logger.info(
            f"Category reorganization complete",
            guild_id=guild.id,
            moved=stats["moved"],
            errors=stats["errors"]
        )

        return stats

    async def delete_channel(self, channel: discord.TextChannel) -> bool:
        """
        Delete channel

        Args:
            channel: Text channel to delete

        Returns:
            True if deleted successfully
        """
        try:
            # Remove from webhook cache
            if channel.id in self._webhook_cache:
                del self._webhook_cache[channel.id]

            await channel.delete()
            logger.info(f"Deleted channel: {channel.name}", channel_id=channel.id)
            return True

        except discord.Forbidden:
            logger.error(f"Missing permissions to delete channel", channel_id=channel.id)
            return False
        except Exception as e:
            logger.error(f"Failed to delete channel: {e}", channel_id=channel.id, exc_info=True)
            return False

    def clear_cache(self):
        """Clear webhook cache"""
        self._webhook_cache.clear()
        logger.debug("Cleared webhook cache")
