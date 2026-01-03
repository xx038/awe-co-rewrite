"""
Base Repository

Abstract base class for all repository implementations.
Provides common patterns for Firebase operations.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from datetime import datetime

from integrations.firebase.client import FirebaseClient
from shared.logger import get_logger

logger = get_logger(__name__)


class BaseRepository(ABC):
    """
    Base repository class with common Firebase operations

    All repositories should extend this class and implement
    their specific data access methods.
    """

    def __init__(self, base_path: str):
        """
        Initialize base repository

        Args:
            base_path: Base Firebase path for this repository (e.g., "uploads", "whitelist")
        """
        self.base_path = base_path
        self.db_ref = FirebaseClient.get_database_ref(base_path)

    def _get_ref(self, path: str = ""):
        """
        Get Firebase reference for a specific path

        Args:
            path: Relative path from base_path

        Returns:
            Firebase database reference
        """
        if path:
            return self.db_ref.child(path)
        return self.db_ref

    async def _get(self, path: str = "") -> Optional[Any]:
        """
        Get data from Firebase path

        Args:
            path: Relative path from base_path

        Returns:
            Data at path, or None if not found
        """
        try:
            ref = self._get_ref(path)
            return ref.get()
        except Exception as e:
            logger.error(f"Failed to get data from {self.base_path}/{path}: {e}")
            return None

    async def _set(self, path: str, data: Dict) -> bool:
        """
        Set data at Firebase path

        Args:
            path: Relative path from base_path
            data: Data to set

        Returns:
            True if successful, False otherwise
        """
        try:
            ref = self._get_ref(path)
            ref.set(data)
            return True
        except Exception as e:
            logger.error(f"Failed to set data at {self.base_path}/{path}: {e}")
            return False

    async def _update(self, path: str, data: Dict) -> bool:
        """
        Update data at Firebase path (merges with existing data)

        Args:
            path: Relative path from base_path
            data: Data to update

        Returns:
            True if successful, False otherwise
        """
        try:
            ref = self._get_ref(path)
            ref.update(data)
            return True
        except Exception as e:
            logger.error(f"Failed to update data at {self.base_path}/{path}: {e}")
            return False

    async def _delete(self, path: str) -> bool:
        """
        Delete data at Firebase path

        Args:
            path: Relative path from base_path

        Returns:
            True if successful, False otherwise
        """
        try:
            ref = self._get_ref(path)
            ref.delete()
            return True
        except Exception as e:
            logger.error(f"Failed to delete data at {self.base_path}/{path}: {e}")
            return False

    async def _push(self, data: Dict) -> Optional[str]:
        """
        Push data to Firebase (generates unique key)

        Args:
            data: Data to push

        Returns:
            Generated key, or None if failed
        """
        try:
            result = self.db_ref.push(data)
            return result.key
        except Exception as e:
            logger.error(f"Failed to push data to {self.base_path}: {e}")
            return None

    async def _transaction(self, path: str, transaction_func) -> bool:
        """
        Execute Firebase transaction

        Args:
            path: Relative path from base_path
            transaction_func: Function to execute in transaction

        Returns:
            True if successful, False otherwise
        """
        try:
            ref = self._get_ref(path)
            ref.transaction(transaction_func)
            return True
        except Exception as e:
            logger.error(f"Transaction failed at {self.base_path}/{path}: {e}")
            return False

    @staticmethod
    def _format_timestamp(dt: datetime = None) -> str:
        """
        Format datetime as ISO string with Z suffix

        Args:
            dt: Datetime to format (default: now)

        Returns:
            ISO formatted timestamp string
        """
        if dt is None:
            dt = datetime.utcnow()
        return dt.isoformat() + 'Z'

    @staticmethod
    def _parse_timestamp(timestamp_str: str) -> Optional[datetime]:
        """
        Parse ISO timestamp string to datetime

        Args:
            timestamp_str: ISO formatted timestamp

        Returns:
            Datetime object, or None if parsing failed
        """
        try:
            # Remove 'Z' suffix if present
            if timestamp_str.endswith('Z'):
                timestamp_str = timestamp_str[:-1]
            return datetime.fromisoformat(timestamp_str)
        except Exception:
            return None
