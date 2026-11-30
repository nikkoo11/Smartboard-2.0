"""Admin-only teacher account management.

Endpoints (all under /api/teachers/, admin only):
    GET    /api/teachers/                    list teachers
    POST   /api/teachers/                    create a teacher
    GET    /api/teachers/<id>/               one teacher
    PATCH  /api/teachers/<id>/               edit name/email, or activate/deactivate
    POST   /api/teachers/<id>/set-password/  give a teacher a new password

Rules:
- Only superusers (admins) can use these endpoints.
- Only non-superuser accounts are listed, so an admin account can never be
  edited or deactivated from here.
- Teachers are never deleted. Deactivate them instead, so their sessions and
  PDFs keep a real owner. A deactivated teacher is logged out right away.
- Passwords are checked with Django's password validators and are stored
  hashed. They are never returned by the API.
- is_staff and is_superuser cannot be set through this API, so nobody can
  promote an account to admin from the website.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .permissions import IsAdminRole

User = get_user_model()


class TeacherSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, required=False, trim_whitespace=False,
        style={'input_type': 'password'})
    session_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'email',
            'is_active', 'date_joined', 'last_login', 'password', 'session_count',
        ]
        read_only_fields = ['id', 'date_joined', 'last_login']

    def get_session_count(self, obj):
        return obj.lesson_sessions.count()

    def validate(self, attrs):
        if self.instance is None:
            password = attrs.get('password')
            if not password:
                raise serializers.ValidationError(
                    {'password': 'A starting password is required.'})
            candidate = User(
                username=attrs.get('username', ''),
                first_name=attrs.get('first_name', ''),
                last_name=attrs.get('last_name', ''),
                email=attrs.get('email', ''))
            try:
                validate_password(password, user=candidate)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'password': list(exc.messages)})
        elif 'password' in attrs:
            raise serializers.ValidationError(
                {'password': 'Use the set-password action to change a password.'})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        # create_user hashes the password and leaves is_staff/is_superuser False.
        return User.objects.create_user(password=password, **validated_data)


class TeacherViewSet(mixins.CreateModelMixin,
                     mixins.ListModelMixin,
                     mixins.RetrieveModelMixin,
                     mixins.UpdateModelMixin,
                     viewsets.GenericViewSet):
    """No delete on purpose: deactivate a teacher instead."""
    serializer_class = TeacherSerializer
    permission_classes = [IsAdminRole]
    queryset = User.objects.filter(is_superuser=False).order_by('username')

    @action(detail=True, methods=['post'], url_path='set-password')
    def set_password(self, request, pk=None):
        teacher = self.get_object()
        password = request.data.get('password') or ''
        if not password:
            return Response({'password': ['A new password is required.']},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password, user=teacher)
        except DjangoValidationError as exc:
            return Response({'password': list(exc.messages)},
                            status=status.HTTP_400_BAD_REQUEST)
        teacher.set_password(password)
        teacher.save(update_fields=['password'])
        return Response({'id': teacher.pk, 'password_changed': True})