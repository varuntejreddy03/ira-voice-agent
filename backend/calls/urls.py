from django.urls import path
from django.views.generic import TemplateView
from . import views

urlpatterns = [
    # Public form page
    path('form/', TemplateView.as_view(template_name='calls/lead_form.html'), name='lead_form'),

    # APIs
    path('lead/', views.submit_lead, name='submit_lead'),
    path('trigger/', views.trigger_call, name='trigger_call'),
    path('webhook/', views.call_webhook, name='call_webhook'),
    path('bookings/', views.create_booking, name='create_booking'),
    path('slots/', views.check_availability, name='check_availability'),
    path('exotel-app/', views.exotel_app, name='exotel_app'),
]
