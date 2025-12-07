from django.contrib import admin
from django.urls import path, include
from rest_framework import routers
from app.views import LocationViewSet, MeasurementViewSet

router = routers.DefaultRouter()
router.register(r'locations', LocationViewSet)
router.register(r'measurements', MeasurementViewSet)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include(router.urls)),
]
