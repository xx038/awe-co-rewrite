"""
Custom exception hierarchy for Royauté Discord Bot

This module defines all custom exceptions used throughout the application,
providing clear error types for different failure scenarios.
"""


class RoyauteException(Exception):
    """Base exception for all Royauté custom errors"""
    pass


# ==================== Database Exceptions ====================

class DatabaseError(RoyauteException):
    """Base class for database operation failures"""
    pass


class ConnectionError(DatabaseError):
    """Failed to connect to database (Firebase or fallback)"""
    pass


class TransactionError(DatabaseError):
    """Database transaction failed"""
    pass


class DataNotFoundError(DatabaseError):
    """Requested data not found in database"""
    pass


class DuplicateEntryError(DatabaseError):
    """Attempted to create duplicate entry"""
    pass


# ==================== Upload Exceptions ====================

class UploadError(RoyauteException):
    """Base class for upload pipeline errors"""
    pass


class FileValidationError(UploadError):
    """File failed validation (size, extension, integrity)"""
    pass


class DuplicateFileError(UploadError):
    """File already uploaded (duplicate hash detected)"""
    pass


class DiscordUploadError(UploadError):
    """Failed to upload file to Discord"""
    pass


class WebhookError(UploadError):
    """Webhook operation failed"""
    pass


class QueueError(UploadError):
    """Upload queue operation failed"""
    pass


# ==================== Coordination Exceptions ====================

class CoordinationError(RoyauteException):
    """Base class for multi-instance coordination failures"""
    pass


class WorkerRegistrationError(CoordinationError):
    """Failed to register worker instance"""
    pass


class LockAcquisitionError(CoordinationError):
    """Failed to acquire distributed lock"""
    pass


class HeartbeatError(CoordinationError):
    """Worker heartbeat failed"""
    pass


class LeaderElectionError(CoordinationError):
    """Leader election process failed"""
    pass


class TaskDistributionError(CoordinationError):
    """Failed to distribute task to worker"""
    pass


# ==================== Validation Exceptions ====================

class ValidationError(RoyauteException):
    """Base class for input validation errors"""
    pass


class ConfigurationError(ValidationError):
    """Invalid configuration detected"""
    pass


class PermissionError(ValidationError):
    """User lacks required permissions"""
    pass


class InvalidInputError(ValidationError):
    """Invalid user input or parameters"""
    pass


# ==================== Service Exceptions ====================

class ServiceError(RoyauteException):
    """Base class for business logic service errors"""
    pass


class WhitelistError(ServiceError):
    """Whitelist operation failed"""
    pass


class VerificationError(ServiceError):
    """Verification process failed"""
    pass


class InviteError(ServiceError):
    """Invite tracking operation failed"""
    pass


# ==================== Discord Integration Exceptions ====================

class DiscordError(RoyauteException):
    """Base class for Discord API errors"""
    pass


class ChannelCreationError(DiscordError):
    """Failed to create Discord channel"""
    pass


class RoleAssignmentError(DiscordError):
    """Failed to assign role to user"""
    pass


class RateLimitError(DiscordError):
    """Discord rate limit exceeded"""
    pass


# ==================== Migration Exceptions ====================

class MigrationError(RoyauteException):
    """Base class for schema migration errors"""
    pass


class MigrationValidationError(MigrationError):
    """Migration data validation failed"""
    pass


class RollbackError(MigrationError):
    """Failed to rollback migration"""
    pass
