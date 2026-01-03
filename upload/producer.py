"""
Upload Producer

Discovers files in media directory and enqueues upload tasks.
Handles folder scanning, duplicate detection, and task creation.
"""

import os
from pathlib import Path
from typing import Dict, List, Set, Optional
from datetime import datetime

from config import Config
from shared.logger import get_logger
from shared.constants import TaskPriority
from core.exceptions import ProducerError, ValidationError
from upload.queue import UploadQueue
from upload.file_validator import FileValidator, ValidationResult
from database.repositories.upload_repository import UploadRepository

logger = get_logger(__name__)


class MediaScanner:
    """
    Scan media directory and discover files

    Scans folder structure and returns mapping of folder names to file paths.
    Preserves folder-to-channel mapping for upload pipeline.
    """

    def __init__(self, media_dir: str = None):
        """
        Initialize media scanner

        Args:
            media_dir: Path to media directory (default: from Config)
        """
        self.media_dir = Path(media_dir or Config.MEDIA_DIR)
        logger.info(f"Media scanner initialized", media_dir=str(self.media_dir))

    def scan(self) -> Dict[str, List[str]]:
        """
        Scan media directory and return folder -> files mapping

        Returns:
            Dict mapping folder names to lists of file paths

        Example:
            {
                "alo": ["media/alo/video1.mp4", "media/alo/video2.mp4"],
                "milou": ["media/milou/image.png"],
                "unamed": ["media/unamed/file.txt"]
            }
        """
        if not self.media_dir.exists():
            logger.warning(f"Media directory does not exist: {self.media_dir}")
            return {}

        if not self.media_dir.is_dir():
            logger.error(f"Media path is not a directory: {self.media_dir}")
            return {}

        folder_mapping = {}

        # Iterate through folders in media directory
        for folder_path in self.media_dir.iterdir():
            if not folder_path.is_dir():
                continue

            folder_name = folder_path.name

            # Skip hidden folders and system folders
            if folder_name.startswith('.') or folder_name.startswith('__'):
                continue

            # Scan files in folder
            files = []
            for file_path in folder_path.iterdir():
                if file_path.is_file():
                    # Skip hidden files and system files
                    if file_path.name.startswith('.') or file_path.name.startswith('__'):
                        continue

                    # Add file (store relative path from media dir)
                    relative_path = str(file_path.relative_to(self.media_dir.parent))
                    files.append(relative_path)

            if files:
                folder_mapping[folder_name] = files

        logger.info(
            f"Media scan complete",
            folders=len(folder_mapping),
            total_files=sum(len(files) for files in folder_mapping.values())
        )

        return folder_mapping


class UploadProducer:
    """
    Upload producer - discovers files and enqueues upload tasks

    Workflow:
    1. Scan media directory for files
    2. For each file:
       - Validate (size, extension, integrity)
       - Check if duplicate (already uploaded)
       - Enqueue if valid and not duplicate
    """

    def __init__(self, upload_repository: UploadRepository = None):
        """
        Initialize upload producer

        Args:
            upload_repository: Repository for checking duplicates
        """
        self.scanner = MediaScanner()
        self.validator = FileValidator()
        self.queue = UploadQueue()
        self.upload_repo = upload_repository
        logger.info("Upload producer initialized")

    async def scan_and_enqueue(self, guild_id: int, folders: Optional[List[str]] = None) -> Dict:
        """
        Scan media directory and enqueue new files

        Args:
            guild_id: Discord guild ID
            folders: Optional list of specific folders to scan (None = all folders)

        Returns:
            Dict with statistics:
            {
                "scanned": 150,
                "validated": 140,
                "duplicates": 30,
                "enqueued": 110,
                "errors": 10
            }
        """
        stats = {
            "scanned": 0,
            "validated": 0,
            "duplicates": 0,
            "enqueued": 0,
            "errors": 0,
            "folders": {}
        }

        try:
            # Scan media directory
            logger.info(f"Starting media scan for guild {guild_id}")
            folder_mapping = self.scanner.scan()

            # Filter to specific folders if requested
            if folders:
                folder_mapping = {
                    name: files
                    for name, files in folder_mapping.items()
                    if name in folders
                }

            # Process each folder
            for folder_name, file_paths in folder_mapping.items():
                folder_stats = await self._process_folder(
                    guild_id=guild_id,
                    folder_name=folder_name,
                    file_paths=file_paths
                )

                # Aggregate stats
                stats["scanned"] += folder_stats["scanned"]
                stats["validated"] += folder_stats["validated"]
                stats["duplicates"] += folder_stats["duplicates"]
                stats["enqueued"] += folder_stats["enqueued"]
                stats["errors"] += folder_stats["errors"]
                stats["folders"][folder_name] = folder_stats

            logger.info(
                f"Scan and enqueue complete for guild {guild_id}",
                **{k: v for k, v in stats.items() if k != "folders"}
            )

            return stats

        except Exception as e:
            logger.error(f"Scan and enqueue failed for guild {guild_id}: {e}", exc_info=True)
            raise ProducerError(f"Failed to scan and enqueue: {e}")

    async def _process_folder(self, guild_id: int, folder_name: str, file_paths: List[str]) -> Dict:
        """
        Process all files in a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name
            file_paths: List of file paths in folder

        Returns:
            Dict with folder statistics
        """
        stats = {
            "scanned": len(file_paths),
            "validated": 0,
            "duplicates": 0,
            "enqueued": 0,
            "errors": 0
        }

        logger.info(
            f"Processing folder: {folder_name}",
            files=len(file_paths),
            guild_id=guild_id
        )

        for file_path in file_paths:
            try:
                # Validate file
                validation = await self.validator.validate(file_path)

                if not validation.is_valid:
                    logger.warning(
                        f"File validation failed: {Path(file_path).name}",
                        error=validation.error,
                        folder=folder_name
                    )
                    stats["errors"] += 1
                    continue

                stats["validated"] += 1

                # Check if duplicate (only if repository available)
                if self.upload_repo:
                    is_duplicate = await self.upload_repo.is_duplicate(
                        guild_id=guild_id,
                        file_hash=validation.file_hash
                    )

                    if is_duplicate:
                        logger.debug(
                            f"Skipping duplicate file: {Path(file_path).name}",
                            file_hash=validation.file_hash[:12],
                            folder=folder_name
                        )
                        stats["duplicates"] += 1
                        continue

                # Determine priority
                priority = self._determine_priority(folder_name, validation)

                # Enqueue task
                task_id = await self.queue.enqueue(
                    guild_id=guild_id,
                    folder_name=folder_name,
                    file_path=file_path,
                    file_hash=validation.file_hash,
                    priority=priority
                )

                logger.info(
                    f"Enqueued: {Path(file_path).name}",
                    task_id=task_id,
                    folder=folder_name,
                    priority=priority.name,
                    size_mb=f"{validation.file_size / 1024 / 1024:.2f}"
                )

                stats["enqueued"] += 1

            except Exception as e:
                logger.error(
                    f"Failed to process file {file_path}: {e}",
                    folder=folder_name,
                    exc_info=True
                )
                stats["errors"] += 1

        logger.info(
            f"Folder processing complete: {folder_name}",
            **stats
        )

        return stats

    def _determine_priority(self, folder_name: str, validation: ValidationResult) -> TaskPriority:
        """
        Determine task priority based on folder and file attributes

        Args:
            folder_name: Folder name
            validation: File validation result

        Returns:
            TaskPriority enum value
        """
        # Admin-only folders get high priority
        guild_config = Config.get_guild_config(Config.GUILD_IDS[0])  # TODO: pass guild_id
        if folder_name in guild_config.admin_only_folders:
            return TaskPriority.HIGH

        # Small files (<5MB) get normal priority
        if validation.file_size < 5 * 1024 * 1024:
            return TaskPriority.NORMAL

        # Large files get low priority to not block queue
        if validation.file_size > 20 * 1024 * 1024:
            return TaskPriority.LOW

        return TaskPriority.NORMAL

    async def enqueue_single_file(
        self,
        guild_id: int,
        folder_name: str,
        file_path: str,
        priority: TaskPriority = TaskPriority.NORMAL
    ) -> Optional[str]:
        """
        Enqueue a single file for upload

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name (for channel mapping)
            file_path: Path to file
            priority: Task priority

        Returns:
            Task ID if enqueued successfully, None otherwise
        """
        try:
            # Validate file
            validation = await self.validator.validate(file_path)

            if not validation.is_valid:
                logger.error(
                    f"File validation failed: {file_path}",
                    error=validation.error
                )
                return None

            # Check duplicate
            if self.upload_repo:
                is_duplicate = await self.upload_repo.is_duplicate(
                    guild_id=guild_id,
                    file_hash=validation.file_hash
                )

                if is_duplicate:
                    logger.warning(
                        f"File already uploaded: {file_path}",
                        file_hash=validation.file_hash[:12]
                    )
                    return None

            # Enqueue
            task_id = await self.queue.enqueue(
                guild_id=guild_id,
                folder_name=folder_name,
                file_path=file_path,
                file_hash=validation.file_hash,
                priority=priority
            )

            logger.info(
                f"Single file enqueued: {Path(file_path).name}",
                task_id=task_id,
                folder=folder_name,
                priority=priority.name
            )

            return task_id

        except Exception as e:
            logger.error(f"Failed to enqueue single file {file_path}: {e}", exc_info=True)
            return None
