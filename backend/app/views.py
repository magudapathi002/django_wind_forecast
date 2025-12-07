from rest_framework import viewsets
from .models import Location, Measurement
from .serializers import LocationSerializer, MeasurementSerializer

class LocationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Location.objects.all()
    serializer_class = LocationSerializer

class MeasurementViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Measurement.objects.all().order_by('-datetime')
    serializer_class = MeasurementSerializer
