"""DRF serializers for route analysis requests."""
from datetime import datetime, timezone
from rest_framework import serializers


class RouteAnalyzeRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=255, trim_whitespace=True)
    destination = serializers.CharField(max_length=255, trim_whitespace=True)
    departure_date = serializers.DateField()
    departure_time = serializers.TimeField()
    load_weight_lb = serializers.FloatField(min_value=0, max_value=200000)
    sampling_interval_miles = serializers.ChoiceField(choices=[10, 25, 50])

    def validate(self, attrs):
        if attrs["origin"].lower() == attrs["destination"].lower():
            raise serializers.ValidationError(
                "Origin and destination must be different locations."
            )
        dep_dt = datetime.combine(
            attrs["departure_date"], attrs["departure_time"]
        ).replace(tzinfo=timezone.utc)
        attrs["departure_dt"] = dep_dt
        return attrs
