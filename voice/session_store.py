"""
Simple session store for IRA - no Redis needed.
Stores call transcripts in memory + JSON file backup.
"""

import os
import json
import logging
from datetime import datetime

logger = logging.getLogger('ira.session')

# In-memory store
_sessions = {}
SESSIONS_FILE = os.path.join(os.path.dirname(__file__), '..', 'call_logs.json')


def save_call(call_sid: str, conversation: list, duration: float, summary: str = ""):
    """Save completed call to memory and file."""
    record = {
        'call_sid': call_sid,
        'timestamp': datetime.now().isoformat(),
        'duration_seconds': int(duration),
        'turns': len(conversation) // 2,
        'summary': summary,
        'transcript': conversation,
    }

    _sessions[call_sid] = record

    # Append to file
    try:
        if os.path.exists(SESSIONS_FILE):
            with open(SESSIONS_FILE, 'r', encoding='utf-8') as f:
                logs = json.load(f)
        else:
            logs = []

        logs.append(record)

        # Keep last 100 calls
        if len(logs) > 100:
            logs = logs[-100:]

        with open(SESSIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)

        logger.info(f'Call saved: {call_sid} ({len(conversation)//2} turns, {int(duration)}s)')
    except Exception as e:
        logger.error(f'Failed to save call: {e}')


def get_call(call_sid: str) -> dict | None:
    """Get a call record."""
    return _sessions.get(call_sid)


def get_all_calls() -> list:
    """Get all call records."""
    try:
        if os.path.exists(SESSIONS_FILE):
            with open(SESSIONS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return list(_sessions.values())


def get_stats() -> dict:
    """Get call statistics."""
    calls = get_all_calls()
    if not calls:
        return {'total_calls': 0}

    total = len(calls)
    total_duration = sum(c.get('duration_seconds', 0) for c in calls)
    avg_turns = sum(c.get('turns', 0) for c in calls) / total if total else 0

    return {
        'total_calls': total,
        'total_duration_minutes': total_duration // 60,
        'avg_turns_per_call': round(avg_turns, 1),
        'last_call': calls[-1].get('timestamp', ''),
    }
