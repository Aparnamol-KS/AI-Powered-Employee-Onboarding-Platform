from collections.abc import Callable
from typing import TypeVar

from groq import APIConnectionError

GROQ_TIMEOUT_SECONDS = 8.0
GROQ_MAX_OUTPUT_TOKENS = 1024

T = TypeVar("T")


def invoke_groq(request: Callable[[], T]) -> T:
    """Retry a transport failure once. Both SDK clients disable their own retries."""
    try:
        return request()
    except APIConnectionError:
        return request()
