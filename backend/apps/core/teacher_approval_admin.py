"""Admin-only teacher approval and rejection API.

Endpoints (all under /api/teacher-approvals/, admin only):
    GET    /api/teacher-approvals/                    list pending teachers
    GET    /api/teacher-approvals/<id>/               view one pending teacher
    POST   /api/teacher-approvals/<id>/approve/       approve a pending teacher
    POST   /api/teacher-approvals/<id>/reject/        reject a pending teacher

Rules:
- Only superusers (admins) can use these endpoints.
- Only pending teachers are eligible for approval or rejection.
- Approved teachers receive the teacher role through role_of().
- Rejected teachers do not receive the teacher role.
- Accounts are never deleted on rejection.
- In-app notifications are sent to the teacher on approve/reject.
- Clients cannot directly set approval_status.
"""
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Notification, TeacherProfile
from .permissions import IsAdminRole


class TeacherApprovalSerializer(serializers.ModelSerializer):
    """Serializer for pending teacher approval/rejection."""
    full_name = serializers.SerializerMethodField()
    email = serializers.CharField(source='user.email', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)
    date_joined = serializers.DateTimeField(source='user.date_joined', read_only=True)

    class Meta:
        model = TeacherProfile
        fields = [
            'id', 'username', 'email', 'full_name', 'date_joined',
            'approval_status', 'created_at', 'updated_at',
        ]
        read_only_fields = fields  # all fields read-only; status changes via actions

    def get_full_name(self, obj):
        first = obj.user.first_name or ''
        last = obj.user.last_name or ''
        return (first + ' ' + last).strip() or obj.user.username


class TeacherApprovalViewSet(mixins.ListModelMixin,
                             mixins.RetrieveModelMixin,
                             viewsets.GenericViewSet):
    """List and retrieve pending teachers for admin approval."""
    serializer_class = TeacherApprovalSerializer
    permission_classes = [IsAdminRole]
    lookup_field = 'user__id'
    lookup_url_kwarg = 'id'

    def get_queryset(self):
        # List and retrieve only pending teachers.
        return TeacherProfile.objects.filter(
            approval_status='pending'
        ).select_related('user').order_by('created_at')

    def get_object(self):
        # Use all TeacherProfiles for approve/reject actions so we can
        # return a 400 error if the teacher is not pending, rather than
        # a 404. List and retrieve still use the pending-only queryset.
        queryset = TeacherProfile.objects.all().select_related('user')
        lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
        assert lookup_url_kwarg in self.kwargs, (
            'Expected view %s to be called with a URL keyword argument named "%s".'
            % (self.__class__.__name__, lookup_url_kwarg)
        )
        filter_kwargs = {self.lookup_field: self.kwargs[lookup_url_kwarg]}
        obj = get_object_or_404(queryset, **filter_kwargs)
        self.check_object_permissions(self.request, obj)
        return obj

    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, id=None):
        """Approve a pending teacher."""
        teacher_profile = self.get_object()

        if teacher_profile.approval_status != 'pending':
            return Response({
                'detail': f'Teacher is already {teacher_profile.approval_status}.',
            }, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            teacher_profile.approval_status = 'approved'
            teacher_profile.save(update_fields=['approval_status', 'updated_at'])

            # Notify the teacher.
            Notification.objects.create(
                recipient=teacher_profile.user,
                actor=request.user,
                verb='teacher_approved',
                description='Your teacher account has been approved. You can now access teacher features.',
            )

        serializer = self.get_serializer(teacher_profile)
        return Response({
            'detail': 'Teacher approved successfully.',
            'teacher': serializer.data,
        })

    @action(detail=True, methods=['post'], url_path='reject')
    def reject(self, request, id=None):
        """Reject a pending teacher."""
        teacher_profile = self.get_object()

        if teacher_profile.approval_status != 'pending':
            return Response({
                'detail': f'Teacher is already {teacher_profile.approval_status}.',
            }, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            teacher_profile.approval_status = 'rejected'
            teacher_profile.save(update_fields=['approval_status', 'updated_at'])

            # Notify the teacher.
            Notification.objects.create(
                recipient=teacher_profile.user,
                actor=request.user,
                verb='teacher_rejected',
                description='Your teacher account registration has been rejected.',
            )

        serializer = self.get_serializer(teacher_profile)
        return Response({
            'detail': 'Teacher rejected successfully.',
            'teacher': serializer.data,
        })
