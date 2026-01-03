"""
Centralized configuration management for Royauté Discord Bot

This module provides type-safe configuration with per-guild support,
feature flags, and environment-based settings.
"""

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


@dataclass
class GuildConfig:
    """Per-guild configuration with dynamic role management"""
    guild_id: int
    verification_channel_id: Optional[int] = None
    category_name: str = "Media Uploads"
    unamed_category_name: str = "Whitelist Content"
    admin_only_folders: Set[str] = field(default_factory=lambda: {"milou"})

    # Dynamic role IDs (stored in Firebase, managed per-guild)
    admin_role_id: Optional[int] = None
    whitelist_role_id: Optional[int] = None
    view_only_role_id: Optional[int] = None

    # Streaming status (per-guild or global)
    streaming_status: Optional[str] = None
    streaming_url: Optional[str] = None

    features: Dict[str, bool] = field(default_factory=lambda: {
        "auto_upload": True,
        "verification_required": True,
        "invite_tracking": True,
        "auto_nuke": False,
        "auto_rename": False
    })

    def get_admin_role_id(self) -> Optional[int]:
        """Get admin role ID (guild-specific or global fallback)"""
        return self.admin_role_id

    def get_whitelist_role_id(self) -> Optional[int]:
        """Get whitelist role ID (guild-specific or global fallback)"""
        return self.whitelist_role_id

    def get_view_only_role_id(self) -> Optional[int]:
        """Get view-only role ID (guild-specific or global fallback)"""
        return self.view_only_role_id


class Config:
    """Global configuration manager"""

    # ==================== Bot Credentials ====================
    DISCORD_BOT_TOKEN: str = os.getenv("DISCORD_BOT_TOKEN", "")
    DISCORD_CLIENT_ID: str = os.getenv("DISCORD_CLIENT_ID", "")
    DISCORD_CLIENT_SECRET: str = os.getenv("DISCORD_CLIENT_SECRET", "")

    # Manager bot token (separate Discord application)
    MANAGER_BOT_TOKEN: str = os.getenv("MANAGER_BOT_TOKEN", "")

    # ==================== Multi-Guild Support ====================
    # IMPORTANT: Bot can be used in ANY server - guilds are auto-discovered on startup
    # No need to manually configure guild IDs in .env
    GUILD_IDS: List[int] = []  # Auto-populated from bot.guilds on ready

    @classmethod
    def register_guild(cls, guild_id: int):
        """
        Register a guild dynamically when bot joins

        Args:
            guild_id: Discord guild ID to register
        """
        if guild_id not in cls.GUILD_IDS:
            cls.GUILD_IDS.append(guild_id)

    @classmethod
    def unregister_guild(cls, guild_id: int):
        """
        Unregister a guild when bot leaves

        Args:
            guild_id: Discord guild ID to unregister
        """
        if guild_id in cls.GUILD_IDS:
            cls.GUILD_IDS.remove(guild_id)

    # ==================== Role & Permission Management ====================
    # IMPORTANT: Roles are now per-guild and dynamically managed via Firebase
    # These are fallback values only - use guild_config.get_role() for actual values

    # Authorized user IDs (hardcoded for maximum security - bot owner)
    AUTHORIZED_USER_IDS: Set[int] = {
        382368863544672258,  # Primary admin
    }

    # ==================== File Management ====================
    MEDIA_DIR: str = os.getenv("MEDIA_DIR", "media")
    MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "25"))
    DELETE_AFTER_UPLOAD: bool = os.getenv("DELETE_AFTER_UPLOAD", "true").lower() == "true"
    AUTO_CLEANUP_AFTER_UPLOAD: bool = os.getenv("AUTO_CLEANUP_AFTER_UPLOAD", "true").lower() == "true"
    CLEANUP_RETENTION_HOURS: int = int(os.getenv("CLEANUP_RETENTION_HOURS", "0"))

    # Supported file extensions
    SUPPORTED_EXTENSIONS: Set[str] = {
        # Video
        ".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".m4v",
        # Audio
        ".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac", ".wma",
        # Images
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg",
        # Text (special handling for Roblox links)
        ".txt"
    }

    # ==================== Firebase Configuration ====================
    FIREBASE_DATABASE_URL: str = os.getenv("FIREBASE_DATABASE_URL", "")
    FIREBASE_KEY_PATH: str = os.getenv("FIREBASE_KEY_PATH", "firebase-key.json")

    # ==================== Multi-Instance Configuration ====================
    WORKER_MODE: bool = os.getenv("WORKER_MODE", "true").lower() == "true"
    MANAGER_BOT_ENABLED: bool = os.getenv("MANAGER_BOT_ENABLED", "false").lower() == "true"
    INSTANCE_ID: str = ""  # Generated at runtime using worker names

    # Redis URL for future distributed locking (optional)
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL", None)

    # ==================== Logging Configuration ====================
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
    LOGS_DIR: str = "logs"

    # ==================== Directory Paths ====================
    BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR: str = "data"
    DATABASE_FILE: str = os.path.join(DATA_DIR, "uploads.json")

    # ==================== Per-Guild Configurations ====================
    guilds: Dict[int, GuildConfig] = {}

    @classmethod
    def get_guild_config(cls, guild_id: int) -> GuildConfig:
        """
        Get configuration for specific guild

        Creates default config if guild not found
        """
        if guild_id not in cls.guilds:
            cls.guilds[guild_id] = GuildConfig(guild_id=guild_id)
        return cls.guilds[guild_id]

    @classmethod
    def add_guild_config(cls, config: GuildConfig):
        """Add or update guild configuration"""
        cls.guilds[config.guild_id] = config

    # ==================== Bot Status Configuration ====================
    # Worker bot streaming status
    STREAMING_STATUS: str = os.getenv("STREAMING_STATUS", ":p")
    STREAMING_URL: str = os.getenv("STREAMING_URL", "https://twitch.tv/royaute")

    # Manager bot rotating lyrics (Mac Miller - Fight the Feeling)
    MANAGER_STATUS_LYRICS = [
        "I don't know much at all",
        "But I'll fight to the death to do it well",
        "So live and let, live and let die",
        "I'm still living so I'm supposed to try",
        "They say drugs are bad, but I live a dream",
        "I don't need another day of your disdain",
        "Everything will be okay in the end",
        "If it's not okay, it's not the end",
        "Always felt like I'm supposed to be here",
        "Yeah, I'm supposed to be here",
        "Everything good, you know we got it",
        "I ain't worried about nothin'",
        "I put my one up in the air",
        "If you got love, baby we can share",
        "And we'll fight to the death to do it well",
        "So live and let, live and let die"
    ]

    # Rotate manager status every 15 minutes
    MANAGER_STATUS_ROTATION_INTERVAL = 900  # seconds (15 minutes)

    # ==================== Validation ====================
    @classmethod
    def validate(cls):
        """
        Validate required configuration

        Raises:
            ValueError: If required configuration is missing
        """
        if not cls.DISCORD_BOT_TOKEN:
            raise ValueError("DISCORD_BOT_TOKEN is required in .env file")

        # Guilds are now auto-discovered, no need to check GUILD_IDS

        # Validate Firebase if configured
        if cls.FIREBASE_DATABASE_URL and not os.path.exists(cls.FIREBASE_KEY_PATH):
            raise ValueError(f"Firebase key file not found: {cls.FIREBASE_KEY_PATH}")

        # Create required directories
        os.makedirs(cls.LOGS_DIR, exist_ok=True)
        os.makedirs(cls.DATA_DIR, exist_ok=True)
        os.makedirs(cls.MEDIA_DIR, exist_ok=True)

    @classmethod
    def display(cls) -> str:
        """Display current configuration (safe for logging)"""
        return f"""
Royauté Bot Configuration
==========================
Worker Mode: {cls.WORKER_MODE}
Manager Enabled: {cls.MANAGER_BOT_ENABLED}
Guilds: {len(cls.GUILD_IDS)} configured
Media Directory: {cls.MEDIA_DIR}
Max File Size: {cls.MAX_FILE_SIZE_MB}MB
Firebase: {'Configured' if cls.FIREBASE_DATABASE_URL else 'Not configured'}
Log Level: {cls.LOG_LEVEL}
        """


# Initialize configuration on module import
try:
    Config._load_guild_ids()
except Exception as e:
    print(f"Warning: Failed to load configuration: {e}")
