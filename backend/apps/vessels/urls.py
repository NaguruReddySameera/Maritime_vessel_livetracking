from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .realtime_views import (
    RealtimeVesselsAPI, RealtimeShipsAPI, AnalystDataRealtimeAPI,
    RealtimeNotificationsAPI, VesselPositionStreamAPI, FleetHealthStatusAPI
)

router = DefaultRouter()
router.register(r'vessels', views.VesselViewSet, basename='vessel')
router.register(r'positions', views.VesselPositionViewSet, basename='vessel-position')
router.register(r'notes', views.VesselNoteViewSet, basename='vessel-note')
router.register(r'routes', views.VesselRouteViewSet, basename='vessel-route')

urlpatterns = [
    path('', include(router.urls)),
    # Real-time APIs
    path('realtime/vessels/', RealtimeVesselsAPI.as_view(), name='realtime-vessels'),
    path('realtime/ships/', RealtimeShipsAPI.as_view(), name='realtime-ships'),
    path('realtime/analyst/', AnalystDataRealtimeAPI.as_view(), name='realtime-analyst'),
    path('realtime/notifications/', RealtimeNotificationsAPI.as_view(), name='realtime-notifications'),
    path('realtime/positions/', VesselPositionStreamAPI.as_view(), name='realtime-positions'),
    path('realtime/fleet-health/', FleetHealthStatusAPI.as_view(), name='fleet-health'),
]
