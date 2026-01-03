"""
Firebase Client Initialization

Handles Firebase Admin SDK initialization and provides singleton access
to the Firebase database.
"""

import os
import firebase_admin
from firebase_admin import credentials, db
from typing import Optional
from config import Config
from shared.logger import get_logger
from core.exceptions import ConnectionError

logger = get_logger(__name__)


class FirebaseClient:
    """
    Singleton Firebase client manager

    Ensures only one Firebase app is initialized and provides
    access to the database reference.
    """

    _initialized: bool = False
    _database_url: str = ""

    @classmethod
    def initialize(cls) -> bool:
        """
        Initialize Firebase Admin SDK

        Returns:
            True if initialized successfully, False otherwise
        """
        if cls._initialized:
            logger.debug("Firebase already initialized")
            return True

        try:
            # Check if Firebase is configured
            if not Config.FIREBASE_DATABASE_URL:
                logger.warning("Firebase database URL not configured, skipping initialization")
                return False

            if not os.path.exists(Config.FIREBASE_KEY_PATH):
                logger.error(f"Firebase key file not found: {Config.FIREBASE_KEY_PATH}")
                return False

            # Load credentials
            cred = credentials.Certificate(Config.FIREBASE_KEY_PATH)

            # Initialize app
            firebase_admin.initialize_app(cred, {
                'databaseURL': Config.FIREBASE_DATABASE_URL
            })

            cls._database_url = Config.FIREBASE_DATABASE_URL
            cls._initialized = True

            logger.info(f"Firebase initialized successfully: {Config.FIREBASE_DATABASE_URL}")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize Firebase: {e}", exc_info=True)
            return False

    @classmethod
    def get_database_ref(cls, path: str = "/") -> Optional[db.Reference]:
        """
        Get Firebase database reference for a specific path

        Args:
            path: Database path (default: root)

        Returns:
            Database reference or None if not initialized
        """
        if not cls._initialized:
            if not cls.initialize():
                return None

        try:
            return db.reference(path)
        except Exception as e:
            logger.error(f"Failed to get database reference for path '{path}': {e}")
            return None

    @classmethod
    def is_initialized(cls) -> bool:
        """Check if Firebase is initialized"""
        return cls._initialized

    @classmethod
    def get_database_url(cls) -> str:
        """Get configured database URL"""
        return cls._database_url


def ensure_firebase_initialized():
    """
    Ensure Firebase is initialized

    Raises:
        ConnectionError: If Firebase initialization fails
    """
    if not FirebaseClient.is_initialized():
        success = FirebaseClient.initialize()
        if not success:
            raise ConnectionError(
                "Failed to initialize Firebase. "
                "Check FIREBASE_DATABASE_URL and firebase-key.json configuration."
            )
