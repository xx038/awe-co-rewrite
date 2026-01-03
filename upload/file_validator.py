"""
File Validation Pipeline

Validates files before upload with size, extension, integrity checks.
Supports special handling for Roblox profile links in .txt files.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import hashlib
import re

from config import Config
from shared.logger import get_logger
from core.exceptions import ValidationError

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of file validation"""
    is_valid: bool
    file_path: str
    file_size: int
    file_hash: str
    error: Optional[str] = None
    warnings: List[str] = None
    metadata: dict = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.metadata is None:
            self.metadata = {}


class FileValidator:
    """
    File validation pipeline

    Validates files before upload:
    - File existence and readability
    - File size within limits
    - Extension allowed
    - File integrity (SHA256 hash)
    - Special handling for Roblox .txt files
    """

    # Roblox profile link patterns
    ROBLOX_PATTERNS = [
        r"roblox\.com/users/(\d+)/profile",
        r"www\.roblox\.com/users/(\d+)/profile",
        r"roblox\.com/users/(\d+)",
        r"www\.roblox\.com/users/(\d+)"
    ]

    def __init__(self):
        """Initialize file validator"""
        self.max_size_bytes = Config.MAX_FILE_SIZE_MB * 1024 * 1024
        self.supported_extensions = Config.SUPPORTED_EXTENSIONS
        logger.info(
            "File validator initialized",
            max_size_mb=Config.MAX_FILE_SIZE_MB,
            extensions=len(self.supported_extensions)
        )

    async def validate(self, file_path: str) -> ValidationResult:
        """
        Validate file for upload

        Args:
            file_path: Path to file to validate

        Returns:
            ValidationResult with validation status and details
        """
        warnings = []
        metadata = {}

        try:
            # Convert to Path object
            path = Path(file_path)

            # Check existence
            if not path.exists():
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=0,
                    file_hash="",
                    error="File does not exist"
                )

            # Check if file (not directory)
            if not path.is_file():
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=0,
                    file_hash="",
                    error="Path is not a file"
                )

            # Check readability
            if not os.access(file_path, os.R_OK):
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=0,
                    file_hash="",
                    error="File is not readable"
                )

            # Get file size
            file_size = path.stat().st_size

            # Check size
            if file_size == 0:
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=0,
                    file_hash="",
                    error="File is empty (0 bytes)"
                )

            if file_size > self.max_size_bytes:
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=file_size,
                    file_hash="",
                    error=f"File size ({file_size / 1024 / 1024:.2f} MB) exceeds limit ({Config.MAX_FILE_SIZE_MB} MB)"
                )

            # Check extension
            extension = path.suffix.lower()
            if extension not in self.supported_extensions:
                return ValidationResult(
                    is_valid=False,
                    file_path=file_path,
                    file_size=file_size,
                    file_hash="",
                    error=f"File extension '{extension}' not supported"
                )

            # Calculate hash
            file_hash = await self._calculate_hash(file_path)

            # Special handling for .txt files (Roblox links)
            if extension == ".txt":
                roblox_result = await self._check_roblox_content(file_path)
                if roblox_result['is_roblox']:
                    metadata['is_roblox'] = True
                    metadata['roblox_user_id'] = roblox_result['user_id']
                    metadata['roblox_link'] = roblox_result['link']
                    warnings.append(f"Roblox profile link detected: {roblox_result['link']}")
                else:
                    # Text file but not Roblox link
                    warnings.append("Text file does not contain Roblox profile link")

            # Warn if file is close to size limit (90%)
            size_percent = (file_size / self.max_size_bytes) * 100
            if size_percent > 90:
                warnings.append(f"File size is {size_percent:.1f}% of maximum allowed")

            logger.info(
                f"File validated successfully: {path.name}",
                file_size=file_size,
                file_hash=file_hash[:12],
                extension=extension,
                warnings=len(warnings)
            )

            return ValidationResult(
                is_valid=True,
                file_path=file_path,
                file_size=file_size,
                file_hash=file_hash,
                warnings=warnings,
                metadata=metadata
            )

        except Exception as e:
            logger.error(f"Validation failed for {file_path}: {e}", exc_info=True)
            return ValidationResult(
                is_valid=False,
                file_path=file_path,
                file_size=0,
                file_hash="",
                error=f"Validation error: {str(e)}"
            )

    async def _calculate_hash(self, file_path: str) -> str:
        """
        Calculate SHA256 hash of file

        Args:
            file_path: Path to file

        Returns:
            SHA256 hash as hex string
        """
        sha256_hash = hashlib.sha256()

        try:
            with open(file_path, "rb") as f:
                # Read in chunks to handle large files
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)

            return sha256_hash.hexdigest()

        except Exception as e:
            logger.error(f"Failed to calculate hash for {file_path}: {e}")
            raise ValidationError(f"Hash calculation failed: {e}")

    async def _check_roblox_content(self, file_path: str) -> dict:
        """
        Check if .txt file contains Roblox profile link

        Args:
            file_path: Path to .txt file

        Returns:
            dict with is_roblox, user_id, link
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()

            # Try each pattern
            for pattern in self.ROBLOX_PATTERNS:
                match = re.search(pattern, content)
                if match:
                    user_id = match.group(1)
                    # Construct canonical link
                    link = f"https://www.roblox.com/users/{user_id}/profile"
                    return {
                        'is_roblox': True,
                        'user_id': user_id,
                        'link': link
                    }

            return {'is_roblox': False, 'user_id': None, 'link': None}

        except UnicodeDecodeError:
            # File is not valid UTF-8 text
            logger.warning(f"File {file_path} is not valid UTF-8 text")
            return {'is_roblox': False, 'user_id': None, 'link': None}
        except Exception as e:
            logger.error(f"Failed to check Roblox content for {file_path}: {e}")
            return {'is_roblox': False, 'user_id': None, 'link': None}

    async def validate_batch(self, file_paths: List[str]) -> List[ValidationResult]:
        """
        Validate multiple files

        Args:
            file_paths: List of file paths to validate

        Returns:
            List of ValidationResult objects
        """
        results = []

        for file_path in file_paths:
            result = await self.validate(file_path)
            results.append(result)

        valid_count = sum(1 for r in results if r.is_valid)
        logger.info(
            f"Batch validation complete: {valid_count}/{len(results)} files valid",
            total=len(results),
            valid=valid_count,
            invalid=len(results) - valid_count
        )

        return results

    def get_extension_category(self, file_path: str) -> Optional[str]:
        """
        Get category of file based on extension

        Args:
            file_path: Path to file

        Returns:
            Category name (video, image, text, etc.) or None
        """
        extension = Path(file_path).suffix.lower()

        video_exts = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv'}
        image_exts = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}
        text_exts = {'.txt', '.md', '.log'}

        if extension in video_exts:
            return "video"
        elif extension in image_exts:
            return "image"
        elif extension in text_exts:
            return "text"
        else:
            return "other"
