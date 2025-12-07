from rest_framework import serializers
from .models import Location, Measurement, Variable, UpdateCycle


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = "__all__"


class VariableSerializer(serializers.ModelSerializer):
    class Meta:
        model = Variable
        fields = "__all__"


class UpdateCycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = UpdateCycle
        fields = "__all__"


class MeasurementSerializer(serializers.ModelSerializer):
    location = LocationSerializer(read_only=True)
    variable = VariableSerializer(read_only=True)
    update_cycle = UpdateCycleSerializer(read_only=True)

    class Meta:
        model = Measurement
        fields = "__all__"
