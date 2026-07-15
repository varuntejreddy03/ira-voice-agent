import os
import logging
import httpx

logger = logging.getLogger('ira.tools.notifications')


async def send_email(call_sid: str, to: str = None, subject: str = '', body: str = '') -> dict:
    logger.info(f'[{call_sid}] Sending email to {to}: {subject}')
    # TODO: Integrate with your email provider (SendGrid, SES, etc.)
    return {
        'success': True,
        'message': f'Email sent to {to}',
    }


async def send_sms(call_sid: str, to: str = None, message: str = '') -> dict:
    logger.info(f'[{call_sid}] Sending SMS to {to}')
    # TODO: Integrate with Exotel SMS or other provider
    return {
        'success': True,
        'message': f'SMS sent to {to}',
    }
