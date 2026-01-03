"""
Shared constants for Royauté Discord Bot

This module defines constants used throughout the application.
"""

from enum import Enum


# ==================== Worker Status ====================

class WorkerStatus(str, Enum):
    """Worker instance status"""
    STARTING = "starting"
    ACTIVE = "active"
    DEGRADED = "degraded"
    DEAD = "dead"


# ==================== Queue Task Status ====================

class TaskStatus(str, Enum):
    """Upload queue task status"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


# ==================== Task Priority ====================

class TaskPriority(int, Enum):
    """Upload task priority levels"""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4
    CRITICAL = 5


# ==================== Worker Names ====================

# Dom Corleo song names for worker instances
DOM_CORLEO_SONGS = [
    "backpack", "diamonds", "molly", "paparazzi", "ghost",
    "antisocial", "vacation", "stuntin", "rockstar", "chrome",
    "motorsport"
]

# Destroy Lonely song names for worker instances
DESTROY_LONELY_SONGS = [
    "nostylist", "bane", "cameinwithablame", "allday", "redlight",
    "cometrue", "raver", "superstar", "jetlag", "ontop"
]


# ==================== Timing Constants ====================

# Worker heartbeat interval (seconds)
HEARTBEAT_INTERVAL = 30

# Worker considered dead after this many seconds without heartbeat
HEARTBEAT_TIMEOUT = 120

# Leader lease TTL (seconds)
LEADER_LEASE_TTL = 300  # 5 minutes

# Leader lease refresh interval (seconds)
LEADER_LEASE_REFRESH = 120  # 2 minutes

# Distributed lock TTL (seconds)
LOCK_TTL = 60

# Upload queue poll interval (seconds)
QUEUE_POLL_INTERVAL = 5

# Task retry max attempts
MAX_TASK_RETRIES = 3


# ==================== Discord Constants ====================

# Discord file size limits (MB)
DISCORD_FILE_SIZE_LIMIT_FREE = 25
DISCORD_FILE_SIZE_LIMIT_NITRO = 100

# Discord rate limit delays (seconds)
RATE_LIMIT_INITIAL_DELAY = 1
RATE_LIMIT_MAX_DELAY = 60
RATE_LIMIT_BACKOFF_FACTOR = 2
MAX_RATE_LIMIT_RETRIES = 5


# ==================== Database Constants ====================

# Firebase transaction retry attempts
FIREBASE_MAX_RETRIES = 3

# Firebase transaction timeout (seconds)
FIREBASE_TRANSACTION_TIMEOUT = 10


# ==================== Folder Constants ====================

# Default folder access value for "all folders"
ALL_FOLDERS_ACCESS = "all"

# Admin-only folders (hardcoded, can be overridden per-guild)
DEFAULT_ADMIN_ONLY_FOLDERS = {"milou"}


# ==================== Color Constants (for embeds) ====================

class EmbedColor(int, Enum):
    """Discord embed colors"""
    SUCCESS = 0x2ECC71  # Green
    ERROR = 0xE74C3C    # Red
    WARNING = 0xF39C12  # Orange
    INFO = 0x2B2D31     # Discord dark grey
    PRIMARY = 0x3498DB  # Blue
    CREAMY = 0xC0B9A8   # Creamy grey (verification)


# ==================== Bot Version ====================

BOT_VERSION = "2.0.0"
BOT_NAME = "Royauté"
BOT_DESCRIPTION = "Multi-Agent Discord Upload Bot"


# ==================== API Constants ====================

# Future API versioning
API_VERSION = "v1"


# ==================== Logging Constants ====================

# Log format for structured logging
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Max log file size (MB)
MAX_LOG_FILE_SIZE = 100

# Log rotation backup count
LOG_BACKUP_COUNT = 5
