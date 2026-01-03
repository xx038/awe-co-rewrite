"""
Upload Repository

Manages upload records, file metadata, and folder statistics in Firebase.
"""

from typing import Dict, List, Optional
from datetime import datetime

from database.repositories.base_repository import BaseRepository
from database.schema import FirebaseSchema
from shared.logger import get_logger

logger = get_logger(__name__)


class UploadRepository(BaseRepository):
    """
    Upload repository for managing upload records

    Firebase structure:
    uploads/{guild_id}/{folder_name}/{file_hash} = {
        file_path, file_size, channel_id, message_id, uploaded_at, uploaded_by
    }
    """

    def __init__(self):
        """Initialize upload repository"""
        super().__init__("uploads")

    async def record_upload(
        self,
        guild_id: int,
        folder_name: str,
        file_path: str,
        file_hash: str,
        file_size: int,
        channel_id: int,
        message_id: Optional[int] = None,
        uploaded_by: Optional[str] = None
    ) -> bool:
        """
        Record successful upload

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name (channel mapping)
            file_path: Path to uploaded file
            file_hash: SHA256 hash of file
            file_size: File size in bytes
            channel_id: Discord channel ID where uploaded
            message_id: Discord message ID (optional)
            uploaded_by: Worker instance ID (optional)

        Returns:
            True if recorded successfully
        """
        path = f"{guild_id}/{folder_name}/{file_hash}"

        data = {
            "file_path": file_path,
            "file_hash": file_hash,
            "file_size": file_size,
            "channel_id": channel_id,
            "message_id": message_id,
            "uploaded_at": self._format_timestamp(),
            "uploaded_by": uploaded_by,
            "folder_name": folder_name,
            "guild_id": guild_id
        }

        success = await self._set(path, data)

        if success:
            logger.info(
                f"Recorded upload: {file_path}",
                guild_id=guild_id,
                folder=folder_name,
                file_hash=file_hash[:12]
            )

        return success

    async def is_duplicate(self, guild_id: int, file_hash: str) -> bool:
        """
        Check if file hash already uploaded in this guild

        Args:
            guild_id: Discord guild ID
            file_hash: SHA256 hash of file

        Returns:
            True if file already uploaded
        """
        # Search all folders for this hash
        guild_data = await self._get(str(guild_id))

        if not guild_data:
            return False

        # Check each folder
        for folder_name, folder_data in guild_data.items():
            if isinstance(folder_data, dict) and file_hash in folder_data:
                logger.debug(
                    f"Duplicate file found",
                    guild_id=guild_id,
                    folder=folder_name,
                    file_hash=file_hash[:12]
                )
                return True

        return False

    async def get_upload_record(
        self,
        guild_id: int,
        folder_name: str,
        file_hash: str
    ) -> Optional[Dict]:
        """
        Get upload record for specific file

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name
            file_hash: SHA256 hash of file

        Returns:
            Upload record dict, or None if not found
        """
        path = f"{guild_id}/{folder_name}/{file_hash}"
        return await self._get(path)

    async def get_folder_uploads(
        self,
        guild_id: int,
        folder_name: str
    ) -> Dict[str, Dict]:
        """
        Get all upload records for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            Dict mapping file_hash -> upload record
        """
        path = f"{guild_id}/{folder_name}"
        data = await self._get(path)
        return data if isinstance(data, dict) else {}

    async def get_guild_uploads(self, guild_id: int) -> Dict[str, Dict]:
        """
        Get all upload records for a guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict mapping folder_name -> {file_hash -> upload record}
        """
        data = await self._get(str(guild_id))
        return data if isinstance(data, dict) else {}

    async def delete_upload_record(
        self,
        guild_id: int,
        folder_name: str,
        file_hash: str
    ) -> bool:
        """
        Delete upload record

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name
            file_hash: SHA256 hash of file

        Returns:
            True if deleted successfully
        """
        path = f"{guild_id}/{folder_name}/{file_hash}"
        return await self._delete(path)

    async def get_folder_stats(
        self,
        guild_id: int,
        folder_name: str
    ) -> Dict:
        """
        Get statistics for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            Dict with stats: {count, total_size, latest_upload}
        """
        uploads = await self.get_folder_uploads(guild_id, folder_name)

        if not uploads:
            return {
                "count": 0,
                "total_size": 0,
                "latest_upload": None
            }

        total_size = sum(u.get("file_size", 0) for u in uploads.values())
        latest_upload = max(
            (u.get("uploaded_at") for u in uploads.values() if u.get("uploaded_at")),
            default=None
        )

        return {
            "count": len(uploads),
            "total_size": total_size,
            "latest_upload": latest_upload
        }

    async def get_guild_stats(self, guild_id: int) -> Dict:
        """
        Get statistics for entire guild

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with stats: {total_files, total_size, folders, latest_upload}
        """
        all_uploads = await self.get_guild_uploads(guild_id)

        if not all_uploads:
            return {
                "total_files": 0,
                "total_size": 0,
                "folders": 0,
                "latest_upload": None
            }

        total_files = 0
        total_size = 0
        latest_upload = None

        for folder_data in all_uploads.values():
            if not isinstance(folder_data, dict):
                continue

            for upload in folder_data.values():
                if not isinstance(upload, dict):
                    continue

                total_files += 1
                total_size += upload.get("file_size", 0)

                upload_time = upload.get("uploaded_at")
                if upload_time and (not latest_upload or upload_time > latest_upload):
                    latest_upload = upload_time

        return {
            "total_files": total_files,
            "total_size": total_size,
            "folders": len(all_uploads),
            "latest_upload": latest_upload
        }

    async def get_recent_uploads(
        self,
        guild_id: int,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get most recent uploads for a guild

        Args:
            guild_id: Discord guild ID
            limit: Maximum number of uploads to return

        Returns:
            List of upload records sorted by upload time (newest first)
        """
        all_uploads = await self.get_guild_uploads(guild_id)

        # Flatten all uploads into a list
        uploads_list = []
        for folder_name, folder_data in all_uploads.items():
            if not isinstance(folder_data, dict):
                continue

            for file_hash, upload in folder_data.items():
                if isinstance(upload, dict):
                    uploads_list.append(upload)

        # Sort by uploaded_at (newest first)
        uploads_list.sort(
            key=lambda x: x.get("uploaded_at", ""),
            reverse=True
        )

        return uploads_list[:limit]

    async def clear_folder(self, guild_id: int, folder_name: str) -> bool:
        """
        Clear all upload records for a folder

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name

        Returns:
            True if cleared successfully
        """
        path = f"{guild_id}/{folder_name}"
        success = await self._delete(path)

        if success:
            logger.info(
                f"Cleared folder uploads",
                guild_id=guild_id,
                folder=folder_name
            )

        return success

    async def clear_guild(self, guild_id: int) -> bool:
        """
        Clear all upload records for a guild

        Args:
            guild_id: Discord guild ID

        Returns:
            True if cleared successfully
        """
        success = await self._delete(str(guild_id))

        if success:
            logger.info(f"Cleared guild uploads", guild_id=guild_id)

        return success

    async def get_uploader_stats(self, guild_id: int, folder_name: str) -> Dict:
        """
        Get statistics for a specific uploader (folder)

        Args:
            guild_id: Discord guild ID
            folder_name: Folder name (represents uploader)

        Returns:
            Dict with stats: {folder_name, total_files, total_size, first_upload, latest_upload}
        """
        uploads = await self.get_folder_uploads(guild_id, folder_name)

        if not uploads:
            return {
                "folder_name": folder_name,
                "total_files": 0,
                "total_size": 0,
                "first_upload": None,
                "latest_upload": None
            }

        total_size = sum(u.get("file_size", 0) for u in uploads.values())

        # Get upload timestamps
        timestamps = [
            u.get("uploaded_at") for u in uploads.values()
            if u.get("uploaded_at")
        ]

        first_upload = min(timestamps) if timestamps else None
        latest_upload = max(timestamps) if timestamps else None

        return {
            "folder_name": folder_name,
            "total_files": len(uploads),
            "total_size": total_size,
            "first_upload": first_upload,
            "latest_upload": latest_upload
        }

    async def get_top_uploaders(self, guild_id: int, limit: int = 10) -> List[Dict]:
        """
        Get top uploaders ranked by file count

        Args:
            guild_id: Discord guild ID
            limit: Maximum number of uploaders to return

        Returns:
            List of dicts: {rank, folder_name, file_count, total_size, latest_upload}
        """
        all_uploads = await self.get_guild_uploads(guild_id)

        # Calculate stats per folder
        folder_stats = {}

        for folder_name, folder_data in all_uploads.items():
            if not isinstance(folder_data, dict):
                continue

            total_files = len(folder_data)
            total_size = sum(
                u.get("file_size", 0) for u in folder_data.values()
                if isinstance(u, dict)
            )

            # Get latest upload timestamp
            timestamps = [
                u.get("uploaded_at") for u in folder_data.values()
                if isinstance(u, dict) and u.get("uploaded_at")
            ]
            latest_upload = max(timestamps) if timestamps else None

            folder_stats[folder_name] = {
                "folder_name": folder_name,
                "file_count": total_files,
                "total_size": total_size,
                "latest_upload": latest_upload
            }

        # Sort by file count (descending)
        sorted_folders = sorted(
            folder_stats.values(),
            key=lambda x: x["file_count"],
            reverse=True
        )

        # Add rank
        for rank, folder in enumerate(sorted_folders[:limit], start=1):
            folder["rank"] = rank

        return sorted_folders[:limit]

    async def get_upload_leaderboard(self, guild_id: int) -> Dict:
        """
        Get comprehensive upload leaderboard data

        Args:
            guild_id: Discord guild ID

        Returns:
            Dict with: {total_files, total_size, total_uploaders, top_uploaders, recent_uploads}
        """
        # Get guild stats
        guild_stats = await self.get_guild_stats(guild_id)

        # Get top uploaders
        top_uploaders = await self.get_top_uploaders(guild_id, limit=10)

        # Get recent uploads
        recent_uploads = await self.get_recent_uploads(guild_id, limit=5)

        return {
            "total_files": guild_stats.get("total_files", 0),
            "total_size": guild_stats.get("total_size", 0),
            "total_uploaders": guild_stats.get("folders", 0),
            "top_uploaders": top_uploaders,
            "recent_uploads": recent_uploads
        }
