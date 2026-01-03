"""
Rate Limiter

Handles Discord API rate limiting with exponential backoff and retry logic.
"""

import asyncio
from typing import Callable, Any
import discord
from discord import HTTPException

from shared.logger import get_logger
from shared.constants import (
    RATE_LIMIT_INITIAL_DELAY,
    RATE_LIMIT_MAX_DELAY,
    RATE_LIMIT_BACKOFF_FACTOR,
    MAX_RATE_LIMIT_RETRIES
)

logger = get_logger(__name__)


class RateLimiter:
    """
    Handle Discord rate limiting with exponential backoff

    Features:
    - Automatic retry on 429 (rate limit) responses
    - Exponential backoff for server errors (5xx)
    - Respects Discord's retry_after header
    - Configurable delay and retry limits
    """

    def __init__(
        self,
        initial_delay: float = RATE_LIMIT_INITIAL_DELAY,
        max_delay: float = RATE_LIMIT_MAX_DELAY,
        backoff_factor: float = RATE_LIMIT_BACKOFF_FACTOR
    ):
        """
        Initialize rate limiter

        Args:
            initial_delay: Initial delay between requests in seconds
            max_delay: Maximum delay in seconds
            backoff_factor: Multiplier for exponential backoff
        """
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.current_delay = initial_delay

    async def execute_with_retry(
        self,
        func: Callable,
        *args,
        max_retries: int = MAX_RATE_LIMIT_RETRIES,
        **kwargs
    ) -> Any:
        """
        Execute async function with rate limit handling and retries

        Args:
            func: Async function to execute
            *args: Positional arguments for the function
            max_retries: Maximum number of retry attempts
            **kwargs: Keyword arguments for the function

        Returns:
            Result from the function

        Raises:
            Exception: If all retries are exhausted
        """
        retries = 0
        last_exception = None

        while retries < max_retries:
            try:
                # Execute the function
                result = await func(*args, **kwargs)

                # Success - reset delay
                self.current_delay = self.initial_delay

                return result

            except HTTPException as e:
                # Check if it's a rate limit error (429)
                if e.status == 429:
                    # Get retry_after from Discord's response
                    retry_after = e.retry_after if hasattr(e, 'retry_after') else self.current_delay

                    logger.warning(
                        f"Rate limited by Discord",
                        retry_after=f"{retry_after:.2f}s",
                        attempt=f"{retries + 1}/{max_retries}"
                    )

                    # Wait for the retry_after period
                    await asyncio.sleep(retry_after)

                    # Increase delay for next potential rate limit
                    self.current_delay = min(self.current_delay * self.backoff_factor, self.max_delay)

                    retries += 1
                    last_exception = e

                elif e.status in [500, 502, 503, 504]:
                    # Server errors - retry with exponential backoff
                    logger.warning(
                        f"Discord server error {e.status}",
                        retry_in=f"{self.current_delay:.2f}s",
                        attempt=f"{retries + 1}/{max_retries}"
                    )

                    await asyncio.sleep(self.current_delay)
                    self.current_delay = min(self.current_delay * self.backoff_factor, self.max_delay)

                    retries += 1
                    last_exception = e

                else:
                    # Other HTTP errors - don't retry
                    logger.error(f"Discord HTTP error {e.status}: {e.text}")
                    raise e

            except asyncio.TimeoutError as e:
                logger.warning(
                    f"Request timeout",
                    retry_in=f"{self.current_delay:.2f}s",
                    attempt=f"{retries + 1}/{max_retries}"
                )

                await asyncio.sleep(self.current_delay)
                self.current_delay = min(self.current_delay * self.backoff_factor, self.max_delay)

                retries += 1
                last_exception = e

            except Exception as e:
                # Unexpected error - don't retry
                logger.error(f"Unexpected error in rate limited execution: {e}", exc_info=True)
                raise e

        # All retries exhausted
        logger.error(f"Max retries ({max_retries}) exhausted")
        raise last_exception if last_exception else Exception("Max retries exhausted")

    async def delay(self):
        """Add a standard delay between requests"""
        await asyncio.sleep(self.current_delay)

    def reset(self):
        """Reset the rate limiter to initial state"""
        self.current_delay = self.initial_delay


class GlobalRateLimiter:
    """
    Global rate limiter manager

    Tracks multiple rate limiters for different operations.
    Useful for managing different rate limit buckets (uploads, channel creation, etc.)
    """

    def __init__(self):
        """Initialize global rate limiter"""
        self.limiters = {}

    def get_limiter(self, key: str) -> RateLimiter:
        """
        Get or create a rate limiter for a specific key

        Args:
            key: Identifier for the rate limiter (e.g., 'upload', 'channel_create')

        Returns:
            RateLimiter instance
        """
        if key not in self.limiters:
            self.limiters[key] = RateLimiter()
        return self.limiters[key]

    def reset_all(self):
        """Reset all rate limiters"""
        for limiter in self.limiters.values():
            limiter.reset()


# Global instance for convenience
global_rate_limiter = GlobalRateLimiter()
