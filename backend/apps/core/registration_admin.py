"""Admin-only registration code management.

Endpoints (all under /api/registration-codes/, admin only):
    GET    /api/registration-codes/                    list codes
    POST   /api/registration-codes/                    create a code
    GET    /api/registration-codes/<id>/               one code
    PATCH  /api/registration-codes/<id>/               update permitted fields or deactivate

Rules:
- Only superusers (admins) can use these endpoints.
- Codes are never deleted. Deactivate them instead, so registration history
  is preserved.
- The registration code itself is generated server-side; clients cannot
  choose it.
- registration_count and created_by are read-only.
- max_registrations cannot be lowered below registration_count.
- Expired codes remain listed but cannot be used for registration.
"""
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.response import Response

from .models import RegistrationCode
from .permissions import IsAdminRole


class RegistrationCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegistrationCode
        fields = [
            'id', 'code', 'program', 'year_level', 'section',
            'expires_at', 'max_registrations', 'registration_count',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'code', 'registration_count', 'created_at', 'updated_at']

    def validate_max_registrations(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError(
                'Maximum registrations must be greater than zero.')
        return value

    def validate(self, attrs):
        # Prevent lowering max_registrations below registration_count.
        instance = self.instance
        new_max = attrs.get('max_registrations')
        if instance is not None and new_max is not None:
            if new_max < instance.registration_count:
                raise serializers.ValidationError({
                    'max_registrations': (
                        'Cannot set maximum registrations below the current '
                        f'registration count ({instance.registration_count}).'
                    )
                })
        # Validate expiration date is not in the past.
        expires_at = attrs.get('expires_at')
        if expires_at is not None and expires_at < timezone.now():
            raise serializers.ValidationError({
                'expires_at': 'Expiration date cannot be in the past.'
            })
        return attrs

    def create(self, validated_data):
        # created_by is set by the view via perform_create -> serializer.save().
        # It is not a serializer field, so it is not in validated_data from
        # client input. Pass it through to model creation.
        return super().create(validated_data)


class RegistrationCodeViewSet(mixins.ListModelMixin,
                              mixins.CreateModelMixin,
                              mixins.RetrieveModelMixin,
                              mixins.UpdateModelMixin,
                              viewsets.GenericViewSet):
    """Registration code CRUD for admins. No delete: deactivate instead."""
    serializer_class = RegistrationCodeSerializer
    permission_classes = [IsAdminRole]
    queryset = RegistrationCode.objects.all().order_by('-created_at')
    lookup_field = 'id'

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        # code and registration_count are read-only; ignore if sent.
        serializer.save()
