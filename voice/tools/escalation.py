import os
import httpx
import logging
import requests

logger = logging.getLogger('ira.tools.escalation')


async def escalate_to_human(call_sid: str, reason: str) -> dict:
    logger.info(f'Escalating call {call_sid}: {reason}')

    _send_telegram_alert(call_sid, reason)

    try:
        async with httpx.AsyncClient() as client:
            await client.patch(
                f"{os.getenv('BASE_URL')}/api/calls/{call_sid}/status/",
                json={'status': 'escalated', 'escalation_reason': reason},
                timeout=3.0,
            )
    except Exception as e:
        logger.error(f'Failed to update escalation status: {e}')

    return {
        'success': True,
        'message': 'Escalated. A team member will call you back shortly.',
    }


def _send_telegram_alert(call_sid: str, reason: str):
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    text = f'🚨 *IRA Escalation*\nCall: `{call_sid}`\nReason: {reason}'

    try:
        requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={'chat_id': chat_id, 'text': text, 'parse_mode': 'Markdown'},
            timeout=3,
        )
    except Exception as e:
        logger.error(f'Telegram alert failed: {e}')
