from django.db import models
import uuid


class Customer(models.Model):
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=15, unique=True)
    language = models.CharField(
        max_length=10,
        choices=[('te', 'Telugu'), ('hi', 'Hindi'), ('en', 'English')],
        default='te'
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.phone})"


class CallSession(models.Model):
    STATUS_CHOICES = [
        ('initiated', 'Initiated'),
        ('ringing', 'Ringing'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('abandoned', 'Abandoned'),
        ('escalated', 'Escalated'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    call_sid = models.CharField(max_length=100, unique=True, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True)
    phone_number = models.CharField(max_length=15)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='initiated')

    initiated_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.IntegerField(null=True, blank=True)

    transcript_json = models.JSONField(default=list)
    recording_url = models.URLField(blank=True)

    turn_count = models.IntegerField(default=0)
    empty_transcript_count = models.IntegerField(default=0)
    llm_fallback_count = models.IntegerField(default=0)
    bookings_made = models.IntegerField(default=0)
    avg_response_ms = models.IntegerField(null=True, blank=True)

    error_log = models.TextField(blank=True)
    initiated_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, related_name='calls_initiated'
    )

    class Meta:
        ordering = ['-initiated_at']

    def __str__(self):
        return f"Call {self.call_sid} — {self.phone_number} [{self.status}]"

    def add_transcript_turn(self, role: str, text: str):
        import datetime
        self.transcript_json.append({
            'role': role,
            'text': text,
            'timestamp': datetime.datetime.utcnow().isoformat()
        })
        self.turn_count += 1
        self.save(update_fields=['transcript_json', 'turn_count'])


class Booking(models.Model):
    call_session = models.ForeignKey(CallSession, on_delete=models.SET_NULL, null=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True)
    slot_datetime = models.DateTimeField()
    notes = models.TextField(blank=True)
    confirmed = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Booking for {self.customer} at {self.slot_datetime}"


class Lead(models.Model):
    """Form submission that triggers an auto-call from IRA."""
    SERVICE_CHOICES = [
        ('logo_basic', 'Logo - Basic ₹2,000'),
        ('logo_standard', 'Logo - Standard ₹3,250'),
        ('logo_premium', 'Logo - Premium ₹5,750'),
        ('web_service', 'Website - Service Based ₹5,000'),
        ('web_product', 'Website - Product Based ₹7,000'),
        ('web_semi_ecom', 'Website - Semi E-Commerce ₹15,000'),
        ('web_full_ecom', 'Website - Full E-Commerce ₹25,000'),
        ('web_custom', 'Website - Custom Build'),
        ('maintenance_basic', 'Maintenance - Basic ₹1,500/mo'),
        ('maintenance_pro', 'Maintenance - Pro ₹3,500/mo'),
        ('maintenance_ecom', 'Maintenance - E-Commerce ₹6,500/mo'),
        ('software', 'Software Development - Custom'),
        ('other', 'Other'),
    ]

    STATUS_CHOICES = [
        ('new', 'New'),
        ('calling', 'Auto-Call Initiated'),
        ('contacted', 'Contacted'),
        ('interested', 'Interested'),
        ('converted', 'Converted'),
        ('not_interested', 'Not Interested'),
    ]

    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=15)
    business_name = models.CharField(max_length=200, blank=True)
    service_interested = models.CharField(max_length=30, choices=SERVICE_CHOICES, default='other')
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')

    call_session = models.ForeignKey(CallSession, on_delete=models.SET_NULL, null=True, blank=True)
    auto_call_triggered = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Lead: {self.name} — {self.service_interested} [{self.status}]"
