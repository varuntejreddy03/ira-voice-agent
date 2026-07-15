from django.contrib import admin
from django.utils.html import format_html
from .models import CallSession, Customer, Booking, Lead


@admin.register(CallSession)
class CallSessionAdmin(admin.ModelAdmin):
    list_display = ['call_sid_short', 'customer', 'status_badge', 'duration_seconds',
                    'turn_count', 'bookings_made', 'llm_fallback_count', 'initiated_at']
    list_filter = ['status', 'initiated_at']
    search_fields = ['call_sid', 'phone_number', 'customer__name']
    readonly_fields = ['call_sid', 'transcript_display', 'recording_player']

    def call_sid_short(self, obj):
        return obj.call_sid[:12] + '...' if len(obj.call_sid) > 12 else obj.call_sid
    call_sid_short.short_description = 'Call SID'

    def status_badge(self, obj):
        colors = {
            'completed': 'green', 'failed': 'red',
            'in_progress': 'orange', 'abandoned': 'gray',
            'escalated': 'purple', 'initiated': 'blue',
        }
        color = colors.get(obj.status, 'gray')
        return format_html(
            '<span style="color:{}; font-weight:bold;">{}</span>',
            color, obj.status.upper()
        )
    status_badge.short_description = 'Status'

    def recording_player(self, obj):
        if obj.recording_url:
            return format_html(
                '<audio controls><source src="{}"></audio>', obj.recording_url
            )
        return '—'
    recording_player.short_description = 'Recording'

    def transcript_display(self, obj):
        if not obj.transcript_json:
            return '—'
        html = '<div style="font-family:monospace; white-space:pre-wrap; max-height:400px; overflow-y:auto;">'
        for turn in obj.transcript_json:
            color = '#0066cc' if turn['role'] == 'agent' else '#333'
            html += f'<span style="color:{color}"><b>{turn["role"].upper()}:</b> {turn["text"]}</span>\n'
        html += '</div>'
        return format_html(html)
    transcript_display.short_description = 'Transcript'


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['name', 'phone', 'language', 'created_at']
    search_fields = ['name', 'phone']


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ['customer', 'slot_datetime', 'confirmed', 'created_at']
    list_filter = ['confirmed', 'slot_datetime']


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ['name', 'phone', 'service_interested', 'status', 'auto_call_triggered', 'created_at']
    list_filter = ['status', 'service_interested', 'auto_call_triggered']
    search_fields = ['name', 'phone', 'business_name']
