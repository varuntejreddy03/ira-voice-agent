"""
Repeat Caller Detection — Recognizes returning callers by phone number.

Stores caller history (phone → past interactions) so IRA can say
"Welcome back sir" and remember what they discussed last time.
Works for Exotel calls (has phone number) and WebRTC (by session/IP).
"""

import os
import json
import logging
from datetime import datetime

logger = logging.getLogger("ira.caller")

CALLERS_FILE = os.path.join(os.path.dirname(__file__), "..", "caller_history.json")
_callers: dict[str, dict] = {}


def _load():
    global _callers
    if _callers:
        return
    try:
        if os.path.exists(CALLERS_FILE):
            with open(CALLERS_FILE, "r", encoding="utf-8") as f:
                _callers = json.load(f)
    except Exception:
        _callers = {}


def _save():
    try:
        with open(CALLERS_FILE, "w", encoding="utf-8") as f:
            json.dump(_callers, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Failed to save caller history: {e}")


def get_caller_context(phone: str) -> str:
    """Get context string for a returning caller (injected into LLM prompt)."""
    _load()
    if phone not in _callers:
        return ""

    caller = _callers[phone]
    call_count = caller.get("call_count", 0)
    last_summary = caller.get("last_summary", "")
    interested_in = caller.get("interested_in", "")

    context = f"\n[RETURNING CALLER — call #{call_count + 1}]"
    if interested_in:
        context += f"\nPreviously interested in: {interested_in}"
    if last_summary:
        context += f"\nLast call summary: {last_summary}"
    context += "\nGreet them warmly as a returning caller. Don't repeat basic intro."

    return context


def update_caller(phone: str, summary: str = "", interested_in: str = ""):
    """Update caller record after a call ends."""
    _load()

    if phone not in _callers:
        _callers[phone] = {"first_call": datetime.now().isoformat(), "call_count": 0}

    _callers[phone]["call_count"] = _callers[phone].get("call_count", 0) + 1
    _callers[phone]["last_call"] = datetime.now().isoformat()

    if summary:
        _callers[phone]["last_summary"] = summary
    if interested_in:
        _callers[phone]["interested_in"] = interested_in

    _save()
    logger.info(f"Caller {phone}: call #{_callers[phone]['call_count']}")


def is_repeat_caller(phone: str) -> bool:
    """Check if this phone number has called before."""
    _load()
    return phone in _callers
