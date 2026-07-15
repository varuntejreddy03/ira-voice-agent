"""
Rate Limiting — Prevents abuse on WebRTC endpoint.

Limits:
- Max concurrent calls (default 5)
- Max calls per IP per hour (default 10)
- Rejects with 429 if exceeded
"""

import time
import logging
from collections import defaultdict

logger = logging.getLogger("ira.ratelimit")

MAX_CONCURRENT = int(__import__("os").getenv("MAX_CONCURRENT_CALLS", "5"))
MAX_PER_IP_PER_HOUR = int(__import__("os").getenv("MAX_CALLS_PER_IP_HOUR", "10"))

# State
_active_calls = 0
_ip_history: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(client_ip: str) -> tuple[bool, str]:
    """Check if a new call is allowed. Returns (allowed, reason)."""
    global _active_calls

    # Check concurrent limit
    if _active_calls >= MAX_CONCURRENT:
        logger.warning(f"Rate limit: max concurrent ({MAX_CONCURRENT}) reached")
        return False, "Server busy. Please try again in a few minutes."

    # Check per-IP limit
    now = time.time()
    hour_ago = now - 3600
    _ip_history[client_ip] = [t for t in _ip_history[client_ip] if t > hour_ago]

    if len(_ip_history[client_ip]) >= MAX_PER_IP_PER_HOUR:
        logger.warning(f"Rate limit: IP {client_ip} exceeded {MAX_PER_IP_PER_HOUR}/hr")
        return False, "Too many calls. Please try again later."

    return True, ""


def call_started(client_ip: str):
    """Track a new call starting."""
    global _active_calls
    _active_calls += 1
    _ip_history[client_ip].append(time.time())
    logger.info(f"Call started (active: {_active_calls}, IP: {client_ip})")


def call_ended():
    """Track a call ending."""
    global _active_calls
    _active_calls = max(0, _active_calls - 1)
    logger.info(f"Call ended (active: {_active_calls})")


def get_status() -> dict:
    """Current rate limit status."""
    return {
        "active_calls": _active_calls,
        "max_concurrent": MAX_CONCURRENT,
        "max_per_ip_hour": MAX_PER_IP_PER_HOUR,
    }
