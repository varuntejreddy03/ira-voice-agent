import os
import httpx
import logging
from datetime import datetime

logger = logging.getLogger('ira.tools.booking')


def _get_base_url():
    return os.getenv('BASE_URL', 'http://localhost:8000')


async def check_availability(call_sid: str, date: str) -> dict:
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f'{_get_base_url()}/api/calls/slots/',
                params={'date': date},
                timeout=3.0,
            )
            r.raise_for_status()
            data = r.json()
            slots = data.get('available_slots', [])

            if not slots:
                return {'success': True, 'available': False, 'message': 'No slots available on this date'}

            return {
                'success': True,
                'available': True,
                'slots': slots,
                'message': f"{len(slots)} slots available: {', '.join(slots[:3])}"
            }
    except httpx.TimeoutException:
        logger.error(f'check_availability timeout for date={date}')
        return {'success': False, 'error': 'timeout'}
    except Exception as e:
        logger.error(f'check_availability error: {e}')
        return {'success': False, 'error': str(e)}


async def book_slot(call_sid: str, date: str, time: str, phone: str = None) -> dict:
    try:
        slot_datetime = f"{date}T{time}:00"

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f'{_get_base_url()}/api/calls/bookings/',
                json={
                    'call_sid': call_sid,
                    'phone': phone,
                    'slot_datetime': slot_datetime,
                },
                timeout=5.0,
            )

            if r.status_code == 404:
                return {'success': False, 'error': 'customer_not_found'}

            r.raise_for_status()
            data = r.json()

            dt = datetime.fromisoformat(slot_datetime)
            day_name = dt.strftime('%A')
            time_12h = dt.strftime('%I:%M %p')

            return {
                'success': True,
                'booking_id': data.get('booking_id'),
                'confirmation': f"{day_name} {date} at {time_12h}",
                'message': f'Booking confirmed for {day_name} at {time_12h}',
            }
    except httpx.TimeoutException:
        return {'success': False, 'error': 'timeout'}
    except Exception as e:
        return {'success': False, 'error': str(e)}
