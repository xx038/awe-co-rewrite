"""
Media Uploader

Handles Discord file uploads via webhooks with embeds.
Supports special handling for Roblox profile links in .txt files.
"""

import discord
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict
import re

from shared.logger import get_logger
from shared.rate_limiter import RateLimiter
from shared.constants import EmbedColor
from config import Config
from core.exceptions import UploadError

logger = get_logger(__name__)


class RobloxLinkExtractor:
    """Extract and format Roblox profile links from text files"""

    # Roblox profile URL patterns
    ROBLOX_PATTERNS = [
        r'https?://(?:www\.)?roblox\.com/users/(\d+)/profile/?',
        r'https?://(?:www\.)?roblox\.com/users/(\d+)/?(?:\s|$)',
        r'https?://(?:www\.)?roblox\.com/users/(\d+)/[^/\s]+/?',
    ]

    @classmethod
    def extract_profile_links(cls, file_path: str) -> Optional[list]:
        """
        Extract Roblox profile links from .txt file

        Args:
            file_path: Path to .txt file

        Returns:
            List of normalized Roblox profile URLs, or None if no links found
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            found_links = set()
            user_ids = set()

            for pattern in cls.ROBLOX_PATTERNS:
                matches = re.finditer(pattern, content, re.IGNORECASE)
                for match in matches:
                    user_id = match.group(1)
                    if user_id not in user_ids:
                        user_ids.add(user_id)
                        # Normalize to standard format
                        normalized_url = f"https://www.roblox.com/users/{user_id}/profile"
                        found_links.add(normalized_url)

            if not found_links:
                return None

            return sorted(list(found_links))

        except UnicodeDecodeError:
            logger.warning(f"Failed to decode {file_path} as UTF-8")
            return None
        except Exception as e:
            logger.error(f"Error extracting Roblox links from {file_path}: {e}")
            return None


class MediaUploader:
    """
    Handle Discord media uploads via webhooks

    Features:
    - Upload files with minimalistic embeds
    - Special handling for Roblox .txt files
    - Rate limiting with exponential backoff
    - Automatic file cleanup after upload
    """

    def __init__(self, rate_limiter: RateLimiter = None):
        """
        Initialize media uploader

        Args:
            rate_limiter: Optional rate limiter (creates new one if not provided)
        """
        self.rate_limiter = rate_limiter or RateLimiter()
        logger.info("Media uploader initialized")

    async def upload_file(
        self,
        file_path: str,
        webhook: discord.Webhook,
        folder_name: str
    ) -> Dict:
        """
        Upload file with minimalistic embed via webhook

        For .txt files containing Roblox links, posts the links instead.

        Args:
            file_path: Path to file to upload
            webhook: Discord webhook to use
            folder_name: Folder name (used as username)

        Returns:
            Dict with result:
            {
                "success": True/False,
                "message_id": 123456789,  # if successful
                "error": "error message"   # if failed
            }
        """
        filename = Path(file_path).name

        # Check file exists
        if not Path(file_path).exists():
            return {"success": False, "error": "File not found"}

        # Special handling for .txt files with Roblox links
        if file_path.lower().endswith('.txt'):
            return await self._handle_roblox_txt(file_path, webhook, folder_name)

        # Get file size
        file_size_bytes = Path(file_path).stat().st_size
        file_size_mb = file_size_bytes / (1024 * 1024)

        # Check file size limit
        if file_size_mb > Config.MAX_FILE_SIZE_MB:
            error = f"File size ({file_size_mb:.2f}MB) exceeds limit ({Config.MAX_FILE_SIZE_MB}MB)"
            logger.warning(error, file=filename)
            return {"success": False, "error": error}

        # Create embed
        embed = self._create_embed(filename, file_size_bytes, folder_name)

        # Upload file via webhook with rate limiting
        try:
            async def upload():
                file = discord.File(file_path, filename=filename)
                return await webhook.send(
                    file=file,
                    embed=embed,
                    wait=True,
                    username=folder_name
                )

            message = await self.rate_limiter.execute_with_retry(upload)

            logger.info(
                f"Uploaded: {filename}",
                size=self._format_file_size(file_size_bytes),
                folder=folder_name,
                message_id=message.id
            )

            return {
                "success": True,
                "message_id": message.id
            }

        except discord.Forbidden as e:
            error = "Missing permissions to upload via webhook"
            logger.error(error, file=filename)
            return {"success": False, "error": error}

        except discord.HTTPException as e:
            if "Request entity too large" in str(e):
                error = f"File too large for upload"
            else:
                error = f"Discord HTTP error: {e}"
            logger.error(error, file=filename)
            return {"success": False, "error": error}

        except Exception as e:
            error = f"Unexpected upload error: {str(e)}"
            logger.error(error, file=filename, exc_info=True)
            return {"success": False, "error": error}

    async def _handle_roblox_txt(
        self,
        file_path: str,
        webhook: discord.Webhook,
        folder_name: str
    ) -> Dict:
        """
        Handle .txt files containing Roblox profile links

        Extracts links and posts them instead of uploading the file.

        Args:
            file_path: Path to .txt file
            webhook: Discord webhook to use
            folder_name: Folder name (used as username)

        Returns:
            Dict with result (same format as upload_file)
        """
        filename = Path(file_path).name

        # Extract Roblox profile links
        links = RobloxLinkExtractor.extract_profile_links(file_path)

        if not links:
            error = "No Roblox profile links found in .txt file"
            logger.info(error, file=filename)
            return {"success": False, "error": error}

        # Format message (one link per line)
        message_content = "\n".join(links)

        # Post links via webhook with rate limiting
        try:
            async def post_links():
                return await webhook.send(
                    content=message_content,
                    wait=True,
                    username=folder_name
                )

            message = await self.rate_limiter.execute_with_retry(post_links)

            logger.info(
                f"Posted Roblox links: {filename}",
                links=len(links),
                folder=folder_name,
                message_id=message.id
            )

            return {
                "success": True,
                "message_id": message.id,
                "roblox_links": links
            }

        except discord.Forbidden as e:
            error = "Missing permissions to post via webhook"
            logger.error(error, file=filename)
            return {"success": False, "error": error}

        except discord.HTTPException as e:
            error = f"Discord HTTP error: {e}"
            logger.error(error, file=filename)
            return {"success": False, "error": error}

        except Exception as e:
            error = f"Unexpected error posting Roblox links: {str(e)}"
            logger.error(error, file=filename, exc_info=True)
            return {"success": False, "error": error}

    def _create_embed(self, filename: str, file_size_bytes: int, folder_name: str) -> discord.Embed:
        """
        Create minimalistic embed for file upload

        Args:
            filename: Name of file
            file_size_bytes: File size in bytes
            folder_name: Folder name (for author)

        Returns:
            Discord embed
        """
        # Format file size
        file_size_str = self._format_file_size(file_size_bytes)

        # Format upload date
        upload_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

        # Create embed with dark theme
        embed = discord.Embed(color=EmbedColor.INFO.value)  # Discord dark grey

        # Author name = folder name
        embed.set_author(name=folder_name)

        # Footer = file size + upload date
        embed.set_footer(text=f"{file_size_str}  - {upload_date}")

        return embed

    @staticmethod
    def _format_file_size(size_bytes: int) -> str:
        """
        Format file size in human-readable format

        Args:
            size_bytes: Size in bytes

        Returns:
            Formatted string (e.g., "1.5 MB", "150 KB")
        """
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.2f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
