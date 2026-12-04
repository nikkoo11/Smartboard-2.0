"""Admin-only teacher-course assignment management.

Endpoints (all under /api/teacher-course-assignments/, admin only):
    GET    /api/teacher-course-assignments/                    list assignments
    POST   /api/teacher-course-assignments/                    create an assignment
    GET    /api/teacher-course-assignments/<id>/               retrieve one assignment
    PATCH  /api/teacher-course-assignments/<id>/               update permitted fields (is_active)
    POST   /api/teacher-course-assignments/<id>/reactivate/    reactivate a deactivated assignment

Rules:
- Only superusers (admins) can use these endpoints.
- Only approved teachers can be assigned.
- Duplicate teacher+course assignments are rejected.
- Assignments are never hard-deleted. Deactivate instead.
- Reactivation is allowed for inactive assignments.
"""
from django.db import transaction
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import TeacherCourseAssignment, TeacherProfile
from .permissions import IsAdminRole


class TeacherCourseAssignmentSerializer(serializers.ModelSerializer):
    teacher_username = serializers.CharField(source='teacher.username', read_only=True)
    teacher_email = serializers.CharField(source='teacher.email', read_only=True)
    teacher_full_name = serializers.SerializerMethodField()
    course_code = serializers.CharField(source='course.code', read_only=True)
    course_name = serializers.CharField(source='course.name', read_only=True)
    course_section = serializers.CharField(source='course.section', read_only=True)
    assigned_by_username = serializers.CharField(source='assigned_by.username', read_only=True, allow_null=True)

    class Meta:
        model = TeacherCourseAssignment
        fields = [
            'id', 'teacher', 'teacher_username', 'teacher_email', 'teacher_full_name',
            'course', 'course_code', 'course_name', 'course_section',
            'assigned_by', 'assigned_by_username', 'assigned_at',
            'is_active',
        ]
        read_only_fields = ['id', 'assigned_by', 'assigned_at', 'assigned_by_username',
                            'teacher_username', 'teacher_email', 'teacher_full_name',
                            'course_code', 'course_name', 'course_section']

    def get_teacher_full_name(self, obj):
        first = obj.teacher.first_name or ''
        last = obj.teacher.last_name or ''
        return (first + ' ' + last).strip() or obj.teacher.username

    def validate(self, attrs):
        # Only validate on create
        if self.instance is None:
            teacher = attrs.get('teacher')
            course = attrs.get('course')

            if teacher and not (hasattr(teacher, 'teacher_profile') and teacher.teacher_profile.is_approved()):
                raise serializers.ValidationError({
                    'teacher': 'Only approved teachers can be assigned to courses.'
                })

            if teacher and course:
                if TeacherCourseAssignment.objects.filter(teacher=teacher, course=course).exists():
                    existing = TeacherCourseAssignment.objects.get(teacher=teacher, course=course)
                    if existing.is_active:
                        raise serializers.ValidationError({
                            'teacher': f'Teacher is already assigned to this course (assignment #{existing.id}).'
                        })
                    # Allow creating new assignment if existing is inactive - but unique constraint will prevent it
                    # So we should handle this in the view instead
        else:
            # On update, prevent changing teacher or course
            if 'teacher' in attrs and attrs['teacher'] != self.instance.teacher:
                raise serializers.ValidationError({'teacher': 'Teacher cannot be changed.'})
            if 'course' in attrs and attrs['course'] != self.instance.course:
                raise serializers.ValidationError({'course': 'Course cannot be changed.'})
        return attrs


class TeacherCourseAssignmentViewSet(mixins.ListModelMixin,
                                      mixins.CreateModelMixin,
                                      mixins.RetrieveModelMixin,
                                      mixins.UpdateModelMixin,
                                      viewsets.GenericViewSet):
    """Teacher-course assignment CRUD for admins. No delete: deactivate instead."""
    serializer_class = TeacherCourseAssignmentSerializer
    permission_classes = [IsAdminRole]
    queryset = TeacherCourseAssignment.objects.select_related(
        'teacher', 'teacher__teacher_profile', 'course', 'assigned_by'
    ).order_by('-assigned_at')

    def perform_create(self, serializer):
        serializer.save(assigned_by=self.request.user)

    def perform_update(self, serializer):
        # assigned_by, assigned_at, teacher, course are read-only
        serializer.save()

    @action(detail=True, methods=['post'], url_path='reactivate')
    def reactivate(self, request, pk=None):
        """Reactivate a deactivated assignment."""
        assignment = self.get_object()
        if assignment.is_active:
            return Response({
                'detail': 'Assignment is already active.',
            }, status=status.HTTP_400_BAD_REQUEST)

        # Check if another active assignment already exists (shouldn't due to unique constraint)
        if TeacherCourseAssignment.objects.filter(
            teacher=assignment.teacher, course=assignment.course, is_active=True
        ).exclude(pk=assignment.pk).exists():
            return Response({
                'detail': 'Another active assignment already exists for this teacher and course.',
            }, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            assignment.is_active = True
            assignment.save(update_fields=['is_active'])

        serializer = self.get_serializer(assignment)
        return Response({
            'detail': 'Assignment reactivated successfully.',
            'assignment': serializer.data,
        })