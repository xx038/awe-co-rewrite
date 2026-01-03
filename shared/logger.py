"""
Structured logging system for Royauté Discord Bot

Provides JSON-based structured logging with context tracking,
colored console output, and file logging.
"""

import logging
import sys
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from config import Config


# ANSI color codes for console output
class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    # Foreground colors
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    GRAY = "\033[90m"

    # Background colors
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"


# Level-specific styling
LEVEL_COLORS = {
    "DEBUG": Colors.GRAY,
    "INFO": Colors.CYAN,
    "WARNING": Colors.YELLOW,
    "ERROR": Colors.RED,
    "CRITICAL": Colors.BG_RED + Colors.WHITE
}

LEVEL_ICONS = {
    "DEBUG": "•",
    "INFO": "→",
    "WARNING": "⚠",
    "ERROR": "✗",
    "CRITICAL": "⊗"
}


class StructuredFormatter(logging.Formatter):
    """Formatter that outputs JSON for file logging"""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }

        # Add extra context if available
        if hasattr(record, "context"):
            log_data["context"] = record.context

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)


class ColoredConsoleFormatter(logging.Formatter):
    """Formatter that outputs colored text for console"""

    def format(self, record: logging.LogRecord) -> str:
        # Get level color and icon
        level_color = LEVEL_COLORS.get(record.levelname, Colors.WHITE)
        icon = LEVEL_ICONS.get(record.levelname, "•")

        # Format timestamp
        timestamp = datetime.now().strftime("%H:%M:%S")

        # Build colored output
        parts = [
            f"{Colors.GRAY}{timestamp}{Colors.RESET}",
            f"{level_color}{icon} {record.levelname}{Colors.RESET}",
            f"{Colors.DIM}[{record.name}]{Colors.RESET}",
            record.getMessage()
        ]

        output = " ".join(parts)

        # Add exception if present
        if record.exc_info:
            output += f"\n{Colors.RED}{self.formatException(record.exc_info)}{Colors.RESET}"

        return output


class ContextLogger:
    """
    Logger wrapper that supports structured logging with context

    Provides methods to log with additional context information like
    instance_id, guild_id, user_id, trace_id, etc.
    """

    def __init__(self, name: str, instance_id: Optional[str] = None):
        self.logger = logging.getLogger(name)
        self.instance_id = instance_id or "unknown"
        self.default_context: Dict[str, Any] = {
            "instance_id": self.instance_id
        }

    def _log_with_context(self, level: int, message: str, **context):
        """Log message with structured context"""
        # Merge default context with provided context
        full_context = {**self.default_context, **context}

        # Create log record with context
        extra = {"context": full_context}
        self.logger.log(level, message, extra=extra)

    def debug(self, message: str, **context):
        """Log debug message"""
        self._log_with_context(logging.DEBUG, message, **context)

    def info(self, message: str, **context):
        """Log info message"""
        self._log_with_context(logging.INFO, message, **context)

    def warning(self, message: str, **context):
        """Log warning message"""
        self._log_with_context(logging.WARNING, message, **context)

    def error(self, message: str, exc_info: bool = False, **context):
        """Log error message"""
        self._log_with_context(logging.ERROR, message, **context)
        if exc_info:
            self.logger.error(message, exc_info=True)

    def critical(self, message: str, exc_info: bool = False, **context):
        """Log critical message"""
        self._log_with_context(logging.CRITICAL, message, **context)
        if exc_info:
            self.logger.critical(message, exc_info=True)

    def exception(self, message: str, **context):
        """Log exception with traceback"""
        self._log_with_context(logging.ERROR, message, **context)
        self.logger.exception(message)


def setup_logging(instance_id: Optional[str] = None):
    """
    Configure logging system for the entire application

    Sets up dual handlers:
    - File handler: JSON structured logs to file (DEBUG level)
    - Console handler: Colored output to stdout (INFO level or configured)
    """
    # Create logs directory
    log_dir = Path(Config.LOGS_DIR)
    log_dir.mkdir(exist_ok=True)

    # Determine log file name based on mode
    if Config.WORKER_MODE:
        log_file = log_dir / f"worker-{instance_id or 'unknown'}.log"
    else:
        log_file = log_dir / "manager.log"

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Clear existing handlers
    root_logger.handlers.clear()

    # File handler (JSON structured logging)
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(StructuredFormatter())
    root_logger.addHandler(file_handler)

    # Console handler (colored output)
    console_handler = logging.StreamHandler(sys.stdout)
    console_level = getattr(logging, Config.LOG_LEVEL, logging.INFO)
    console_handler.setLevel(console_level)
    console_handler.setFormatter(ColoredConsoleFormatter())
    root_logger.addHandler(console_handler)

    # Log initialization
    init_logger = get_logger("royauté")
    init_logger.info(
        f"Logging initialized for {'worker' if Config.WORKER_MODE else 'manager'}",
        instance_id=instance_id or "unknown",
        log_file=str(log_file),
        log_level=Config.LOG_LEVEL
    )


def get_logger(name: str, instance_id: Optional[str] = None) -> ContextLogger:
    """
    Get a logger instance for a specific module

    Args:
        name: Logger name (usually __name__)
        instance_id: Optional worker/manager instance ID

    Returns:
        ContextLogger instance with structured logging support
    """
    return ContextLogger(name, instance_id)


# Module-level logger for internal use
logger = get_logger(__name__)
