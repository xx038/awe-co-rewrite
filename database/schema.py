"""
Firebase Realtime Database Schema Definition for Royauté Bot

This module documents the complete Firebase schema structure and provides
validation utilities for schema migrations and data integrity checks.
"""

from typing import Dict, Any, List
from datetime import datetime


class FirebaseSchema:
    """
    Firebase Realtime Database schema definition and validation

    Schema Version: 2.0
    Migration from: v1 (flat structure) to v2 (guild-scoped)
    """

    VERSION = "2.0"

    # ==================== Schema Structure ====================

    SCHEMA_STRUCTURE = {
        "uploads": {
            "{guild_id}": {
                "{folder_name}": {
                    "files": {
                        "{file_hash}": {
                            "filename": "str",
                            "size": "int",
                            "uploaded_at": "ISO8601",
                            "uploaded_by": "str (instance_id)",
                            "channel_id": "int",
                            "message_id": "int"
                        }
                    },
                    "metadata": {
                        "channel_id": "int",
                        "webhook_id": "str",
                        "total_files": "int",
                        "total_size": "int"
                    }
                }
            }
        },
        "upload_queue": {
            "{task_id}": {
                "guild_id": "int",
                "folder_name": "str",
                "file_path": "str",
                "file_hash": "str",
                "priority": "int (1-5)",
                "status": "str (pending|processing|completed|failed)",
                "assigned_to": "str (instance_id) | null",
                "created_at": "ISO8601",
                "started_at": "ISO8601 | null",
                "completed_at": "ISO8601 | null",
                "attempts": "int",
                "last_error": "str | null"
            }
        },
        "whitelist": {
            "{guild_id}": {
                "{user_id}": {
                    "added_at": "ISO8601",
                    "added_by": "str (user_id)",
                    "reason": "str",
                    "expires_at": "ISO8601 | null",
                    "folder_access": ["str (folder_name) | 'all']"
                }
            }
        },
        "invite_links": {
            "{guild_id}": {
                "{invite_code}": {
                    "created_at": "ISO8601",
                    "created_by": "str (user_id)",
                    "role_id": "int",
                    "folder_access": ["str"],
                    "expires_at": "ISO8601 | null",
                    "max_uses": "int",
                    "uses": "int",
                    "webhook_url": "str | null"
                }
            }
        },
        "verification_keys": {
            "{guild_id}": {
                "{key_id}": {
                    "invite_code": "str",
                    "created_at": "ISO8601",
                    "created_by": "str (user_id)",
                    "role_id": "int",
                    "folder_access": ["str"],
                    "expires_at": "ISO8601 | null",
                    "max_uses": "int",
                    "uses": "int",
                    "used_by": ["str (user_id)"],
                    "description": "str",
                    "enabled": "bool"
                }
            }
        },
        "verification_config": {
            "{guild_id}": {
                "questions": ["str"],
                "role_name": "str",
                "channel_name": "str",
                "approval_required": "bool"
            }
        },
        "coordination": {
            "workers": {
                "{instance_id}": {
                    "started_at": "ISO8601",
                    "last_heartbeat": "ISO8601",
                    "guild_ids": ["int"],
                    "status": "str (starting|active|degraded|dead)",
                    "current_tasks": "int",
                    "version": "str"
                }
            },
            "leader_lease": {
                "instance_id": "str",
                "acquired_at": "ISO8601",
                "expires_at": "ISO8601"
            },
            "locks": {
                "{lock_name}": {
                    "held_by": "str (instance_id)",
                    "acquired_at": "ISO8601",
                    "expires_at": "ISO8601"
                }
            }
        },
        "guild_configs": {
            "{guild_id}": {
                "features": {
                    "auto_upload": "bool",
                    "verification_required": "bool",
                    "invite_tracking": "bool",
                    "auto_nuke": "bool",
                    "auto_rename": "bool"
                },
                "settings": {
                    "category_name": "str",
                    "unamed_category_name": "str",
                    "verification_channel_id": "int | null"
                }
            }
        }
    }

    # ==================== Schema Validation ====================

    @staticmethod
    def validate_upload_record(data: Dict[str, Any]) -> bool:
        """Validate upload file record structure"""
        required_fields = ["filename", "size", "uploaded_at", "uploaded_by", "channel_id", "message_id"]
        return all(field in data for field in required_fields)

    @staticmethod
    def validate_queue_task(data: Dict[str, Any]) -> bool:
        """Validate upload queue task structure"""
        required_fields = ["guild_id", "folder_name", "file_path", "file_hash", "status", "created_at"]
        return all(field in data for field in required_fields)

    @staticmethod
    def validate_worker_record(data: Dict[str, Any]) -> bool:
        """Validate worker registration record"""
        required_fields = ["started_at", "last_heartbeat", "guild_ids", "status"]
        return all(field in data for field in required_fields)

    # ==================== Default Values ====================

    @staticmethod
    def default_verification_config() -> Dict[str, Any]:
        """Get default verification configuration"""
        return {
            "questions": [
                "Are you a boss?",
                "Who are you?",
                "Who do you know that is in here?"
            ],
            "role_name": "baka",
            "channel_name": "verification-requests",
            "approval_required": True
        }

    @staticmethod
    def default_guild_config() -> Dict[str, Any]:
        """Get default guild configuration"""
        return {
            "features": {
                "auto_upload": True,
                "verification_required": True,
                "invite_tracking": True,
                "auto_nuke": False,
                "auto_rename": False
            },
            "settings": {
                "category_name": "Media Uploads",
                "unamed_category_name": "Whitelist Content",
                "verification_channel_id": None
            }
        }

    # ==================== Utility Functions ====================

    @staticmethod
    def format_timestamp(dt: datetime = None) -> str:
        """Format datetime as ISO8601 timestamp with Z suffix"""
        if dt is None:
            dt = datetime.utcnow()
        return dt.isoformat() + 'Z'

    @staticmethod
    def parse_timestamp(timestamp_str: str) -> datetime:
        """Parse ISO8601 timestamp string to datetime"""
        # Remove 'Z' suffix and parse
        clean_str = timestamp_str.replace('Z', '+00:00')
        return datetime.fromisoformat(clean_str)

    @staticmethod
    def is_timestamp_expired(timestamp_str: str) -> bool:
        """Check if timestamp is in the past"""
        expires_at = FirebaseSchema.parse_timestamp(timestamp_str)
        return datetime.utcnow().replace(tzinfo=expires_at.tzinfo) > expires_at

    # ==================== Path Generators ====================

    @staticmethod
    def upload_path(guild_id: int, folder_name: str) -> str:
        """Get Firebase path for folder uploads"""
        return f"uploads/{guild_id}/{folder_name}"

    @staticmethod
    def upload_file_path(guild_id: int, folder_name: str, file_hash: str) -> str:
        """Get Firebase path for specific file"""
        return f"uploads/{guild_id}/{folder_name}/files/{file_hash}"

    @staticmethod
    def upload_metadata_path(guild_id: int, folder_name: str) -> str:
        """Get Firebase path for folder metadata"""
        return f"uploads/{guild_id}/{folder_name}/metadata"

    @staticmethod
    def queue_task_path(task_id: str) -> str:
        """Get Firebase path for queue task"""
        return f"upload_queue/{task_id}"

    @staticmethod
    def whitelist_path(guild_id: int, user_id: int = None) -> str:
        """Get Firebase path for whitelist"""
        if user_id:
            return f"whitelist/{guild_id}/{user_id}"
        return f"whitelist/{guild_id}"

    @staticmethod
    def invite_path(guild_id: int, invite_code: str = None) -> str:
        """Get Firebase path for invite links"""
        if invite_code:
            return f"invite_links/{guild_id}/{invite_code}"
        return f"invite_links/{guild_id}"

    @staticmethod
    def verification_key_path(guild_id: int, key_id: str = None) -> str:
        """Get Firebase path for verification keys"""
        if key_id:
            return f"verification_keys/{guild_id}/{key_id}"
        return f"verification_keys/{guild_id}"

    @staticmethod
    def worker_path(instance_id: str = None) -> str:
        """Get Firebase path for worker coordination"""
        if instance_id:
            return f"coordination/workers/{instance_id}"
        return "coordination/workers"

    @staticmethod
    def leader_lease_path() -> str:
        """Get Firebase path for leader lease"""
        return "coordination/leader_lease"

    @staticmethod
    def lock_path(lock_name: str = None) -> str:
        """Get Firebase path for distributed locks"""
        if lock_name:
            return f"coordination/locks/{lock_name}"
        return "coordination/locks"

    @staticmethod
    def guild_config_path(guild_id: int) -> str:
        """Get Firebase path for guild configuration"""
        return f"guild_configs/{guild_id}"

    @staticmethod
    def verification_config_path(guild_id: int) -> str:
        """Get Firebase path for verification configuration"""
        return f"verification_config/{guild_id}"


# ==================== Schema Documentation ====================

SCHEMA_DOCS = """
Firebase Realtime Database Schema v2.0
======================================

This schema is designed for multi-guild Discord bot operations with
distributed worker coordination and queue-based upload processing.

Key Design Principles:
- Guild-scoped: All data organized by guild_id for multi-guild support
- Denormalized: Metadata cached for fast stats queries
- Atomic operations: Queue and locks use Firebase transactions
- Indexed: Structure supports efficient queries

Example Queries:
- Get all uploads for guild: /uploads/{guild_id}
- Get pending queue tasks: /upload_queue?orderBy="status"&equalTo="pending"
- Get active workers: /coordination/workers?orderBy="last_heartbeat"
- Check if user whitelisted: /whitelist/{guild_id}/{user_id}

Migration Notes:
- Old schema (v1) used flat structure without guild_id scoping
- Migration script transforms old data to new structure
- All timestamps use ISO8601 format with 'Z' suffix (UTC)
- File hashes use SHA256 for deduplication
"""


# Export schema version for validation
__version__ = FirebaseSchema.VERSION
