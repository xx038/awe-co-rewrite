"""
Upload Queue Task Data Models

Defines data models for upload queue tasks and related entities.
"""

from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime
from shared.constants import TaskStatus, TaskPriority


@dataclass
class UploadTask:
    """
    Upload task model for queue operations

    Represents a file that needs to be uploaded to Discord.
    """
    task_id: str
    guild_id: int
    folder_name: str
    file_path: str
    file_hash: str
    priority: TaskPriority = TaskPriority.NORMAL
    status: TaskStatus = TaskStatus.PENDING
    assigned_to: Optional[str] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    attempts: int = 0
    last_error: Optional[str] = None

    def __post_init__(self):
        """Initialize default values"""
        if self.created_at is None:
            self.created_at = datetime.utcnow()

    def to_dict(self) -> dict:
        """Convert to dictionary for Firebase storage"""
        return {
            "task_id": self.task_id,
            "guild_id": self.guild_id,
            "folder_name": self.folder_name,
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "priority": self.priority.value,
            "status": self.status.value,
            "assigned_to": self.assigned_to,
            "created_at": self.created_at.isoformat() + 'Z' if self.created_at else None,
            "started_at": self.started_at.isoformat() + 'Z' if self.started_at else None,
            "completed_at": self.completed_at.isoformat() + 'Z' if self.completed_at else None,
            "attempts": self.attempts,
            "last_error": self.last_error
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'UploadTask':
        """Create UploadTask from dictionary"""
        # Parse timestamps
        created_at = None
        if data.get('created_at'):
            created_at = datetime.fromisoformat(data['created_at'].replace('Z', '+00:00'))

        started_at = None
        if data.get('started_at'):
            started_at = datetime.fromisoformat(data['started_at'].replace('Z', '+00:00'))

        completed_at = None
        if data.get('completed_at'):
            completed_at = datetime.fromisoformat(data['completed_at'].replace('Z', '+00:00'))

        return cls(
            task_id=data['task_id'],
            guild_id=data['guild_id'],
            folder_name=data['folder_name'],
            file_path=data['file_path'],
            file_hash=data['file_hash'],
            priority=TaskPriority(data.get('priority', TaskPriority.NORMAL.value)),
            status=TaskStatus(data.get('status', TaskStatus.PENDING.value)),
            assigned_to=data.get('assigned_to'),
            created_at=created_at,
            started_at=started_at,
            completed_at=completed_at,
            attempts=data.get('attempts', 0),
            last_error=data.get('last_error')
        )


@dataclass
class UploadRecord:
    """
    Upload record model for tracking completed uploads

    Represents a file that has been successfully uploaded.
    """
    guild_id: int
    folder_name: str
    file_hash: str
    filename: str
    size: int
    channel_id: int
    message_id: int
    uploaded_by: str
    uploaded_at: Optional[datetime] = None

    def __post_init__(self):
        """Initialize default values"""
        if self.uploaded_at is None:
            self.uploaded_at = datetime.utcnow()

    def to_dict(self) -> dict:
        """Convert to dictionary for Firebase storage"""
        return {
            "filename": self.filename,
            "size": self.size,
            "uploaded_at": self.uploaded_at.isoformat() + 'Z' if self.uploaded_at else None,
            "uploaded_by": self.uploaded_by,
            "channel_id": self.channel_id,
            "message_id": self.message_id
        }


@dataclass
class FolderStats:
    """Statistics for a folder"""
    guild_id: int
    folder_name: str
    total_files: int = 0
    total_size: int = 0
    channel_id: Optional[int] = None
    webhook_id: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            "total_files": self.total_files,
            "total_size": self.total_size,
            "channel_id": self.channel_id,
            "webhook_id": self.webhook_id
        }


@dataclass
class QueueStats:
    """Upload queue statistics"""
    pending: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0

    @property
    def total(self) -> int:
        """Total tasks in queue"""
        return self.pending + self.processing + self.completed + self.failed

    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            "pending": self.pending,
            "processing": self.processing,
            "completed": self.completed,
            "failed": self.failed,
            "total": self.total
        }
