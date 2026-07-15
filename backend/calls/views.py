import os
import json
import requests
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from .models import CallSession, Customer, Booking, Lead


# ── Lead Form Submission + Auto Call ──────────────────────────────────────

@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def submit_lead(request):
    """
    POST /api/calls/lead/
    Public endpoint — called from StaffArc website form.
    Creates lead, creates/updates customer, triggers auto-call.
    """
    name = request.data.get('name', '').strip()
    phone = request.data.get('phone', '').strip()
    business_name = request.data.get('business_name', '').strip()
    service = request.data.get('service_interested', 'other')
    message = request.data.get('message', '').strip()

    if not name or not phone:
        return Response({'error': 'Name and phone are required'}, status=400)

    # Normalize phone
    if not phone.startswith('+91') and len(phone) == 10:
        phone = f'+91{phone}'

    # Create or update customer
    customer, _ = Customer.objects.update_or_create(
        phone=phone,
        defaults={'name': name, 'notes': f'Business: {business_name}'}
    )

    # Create lead
    lead = Lead.objects.create(
        name=name,
        phone=phone,
        business_name=business_name,
        service_interested=service,
        message=message,
    )

    # Auto-trigger call from IRA
    call_result = _trigger_exotel_call(customer, lead)

    if call_result.get('success'):
        lead.auto_call_triggered = True
        lead.status = 'calling'
        lead.call_session_id = call_result.get('session_id')
        lead.save()

    return Response({
        'success': True,
        'lead_id': lead.id,
        'message': 'Thank you! Our AI assistant IRA will call you shortly.',
        'call_initiated': lead.auto_call_triggered,
    }, status=201)


def _trigger_exotel_call(customer, lead) -> dict:
    """Trigger outbound call via Exotel."""
    subdomain = os.getenv('EXOTEL_SUBDOMAIN', 'api.exotel.com')
    account_sid = os.getenv('EXOTEL_ACCOUNT_SID')
    exotel_url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/connect.json"

    try:
        response = requests.post(
            exotel_url,
            auth=(os.getenv('EXOTEL_API_KEY'), os.getenv('EXOTEL_API_TOKEN')),
            data={
                'From': customer.phone,
                'To': os.getenv('EXOTEL_CALLER_ID', customer.phone),
                'CallerId': os.getenv('EXOTEL_CALLER_ID', customer.phone),
                'Url': f"{os.getenv('BASE_URL')}/api/calls/exotel-app/",
                'StatusCallback': os.getenv('WEBHOOK_URL'),
                'StatusCallbackEvents[]': ['terminal'],
            }
        )

        if response.status_code not in (200, 201):
            return {'success': False, 'error': response.text}

        call_data = response.json().get('Call', {})
        call_sid = call_data.get('Sid', f'lead-{lead.id}')

        session = CallSession.objects.create(
            call_sid=call_sid,
            customer=customer,
            phone_number=customer.phone,
            status='initiated',
        )

        return {'success': True, 'session_id': str(session.id), 'call_sid': call_sid}

    except Exception as e:
        return {'success': False, 'error': str(e)}


# ── Trigger outbound call (dashboard) ────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def trigger_call(request):
    customer_id = request.data.get('customer_id')
    try:
        customer = Customer.objects.get(id=customer_id)
    except Customer.DoesNotExist:
        return Response({'error': 'Customer not found'}, status=404)

    subdomain = os.getenv('EXOTEL_SUBDOMAIN', 'api.exotel.com')
    account_sid = os.getenv('EXOTEL_ACCOUNT_SID')
    exotel_url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/connect.json"

    response = requests.post(
        exotel_url,
        auth=(os.getenv('EXOTEL_API_KEY'), os.getenv('EXOTEL_API_TOKEN')),
        data={
            'From': customer.phone,
            'To': os.getenv('EXOTEL_CALLER_ID', customer.phone),
            'CallerId': os.getenv('EXOTEL_CALLER_ID', customer.phone),
            'Url': f"{os.getenv('BASE_URL')}/api/calls/exotel-app/",
            'StatusCallback': os.getenv('WEBHOOK_URL'),
            'StatusCallbackEvents[]': ['terminal'],
        }
    )

    if response.status_code not in (200, 201):
        return Response({'error': 'Exotel call failed', 'detail': response.text}, status=500)

    call_data = response.json().get('Call', {})
    call_sid = call_data.get('Sid', '')

    session = CallSession.objects.create(
        call_sid=call_sid,
        customer=customer,
        phone_number=customer.phone,
        status='initiated',
        initiated_by=request.user,
    )

    return Response({'call_sid': call_sid, 'session_id': str(session.id)}, status=201)


# ── Exotel status callback ───────────────────────────────────────────────

@csrf_exempt
def call_webhook(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    call_sid = request.POST.get('CallSid', '')
    status = request.POST.get('Status', '')
    duration = request.POST.get('DialCallDuration', 0)
    recording_url = request.POST.get('RecordingUrl', '')

    try:
        session = CallSession.objects.get(call_sid=call_sid)
    except CallSession.DoesNotExist:
        return JsonResponse({'error': 'Session not found'}, status=404)

    status_map = {
        'completed': 'completed',
        'busy': 'failed',
        'no-answer': 'failed',
        'failed': 'failed',
        'canceled': 'failed',
    }

    session.status = status_map.get(status, 'completed')
    session.duration_seconds = int(duration)
    session.recording_url = recording_url
    session.ended_at = timezone.now()

    import redis as redis_lib
    r = redis_lib.from_url(os.getenv('REDIS_URL', 'redis://localhost:6379/0'))
    transcript_raw = r.get(f"transcript:{call_sid}")
    if transcript_raw:
        session.transcript_json = json.loads(transcript_raw)
        r.delete(f"transcript:{call_sid}")

    session.save()

    # Update lead status if linked
    Lead.objects.filter(call_session=session).update(
        status='contacted' if session.status == 'completed' else 'new'
    )

    return JsonResponse({'status': 'ok'})


# ── Booking API ──────────────────────────────────────────────────────────

@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def create_booking(request):
    call_sid = request.data.get('call_sid')
    phone = request.data.get('phone')
    slot_datetime = request.data.get('slot_datetime')

    try:
        customer = Customer.objects.get(phone=phone)
        session = CallSession.objects.get(call_sid=call_sid)
    except (Customer.DoesNotExist, CallSession.DoesNotExist) as e:
        return Response({'success': False, 'error': str(e)}, status=404)

    booking = Booking.objects.create(
        call_session=session,
        customer=customer,
        slot_datetime=slot_datetime,
    )
    session.bookings_made += 1
    session.save(update_fields=['bookings_made'])

    return Response({'success': True, 'booking_id': booking.id})


# ── Slots API ────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([AllowAny])
def check_availability(request):
    date = request.GET.get('date')
    available_slots = ['09:00', '10:00', '11:00', '14:00', '15:00', '16:00']

    booked = Booking.objects.filter(
        slot_datetime__date=date
    ).values_list('slot_datetime__time', flat=True)

    booked_str = [t.strftime('%H:%M') for t in booked]
    free_slots = [s for s in available_slots if s not in booked_str]

    return Response({'date': date, 'available_slots': free_slots})


# ── Exotel XML App ───────────────────────────────────────────────────────

def exotel_app(request):
    call_sid = request.GET.get('CallSid', '')
    ws_url = f"wss://{os.getenv('DOMAIN', 'localhost')}/ws/{call_sid}"

    exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" bidirectional="true">
            <Parameter name="call_sid" value="{call_sid}"/>
        </Stream>
    </Connect>
</Response>"""

    return HttpResponse(exoml, content_type='application/xml')
