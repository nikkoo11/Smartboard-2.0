from rest_framework import serializers
from .models import (Course, CourseMeeting, LessonSession, Capture, PdfDocument,
                     CaptureCommand, Notification, SectionEnrollmentCode,
                     StudentProfile, TeacherProfile, Course as CourseModel,
                     SessionSetup)


class CourseMeetingSerializer(serializers.ModelSerializer):
    weekday_label = serializers.CharField(source='get_weekday_display', read_only=True)
    course_code = serializers.CharField(source='course.code', read_only=True)

    class Meta:
        model = CourseMeeting
        fields = '__all__'

    def validate(self, attrs):
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        if start and end and end <= start:
            raise serializers.ValidationError({'end_time': 'End time must be after start time.'})
        return attrs


class CourseSerializer(serializers.ModelSerializer):
    session_count = serializers.SerializerMethodField()
    meetings = CourseMeetingSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = '__all__'

    def get_session_count(self, obj):
        return obj.sessions.count()


class LessonSessionSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course.name', read_only=True)
    course_code = serializers.CharField(source='course.code', read_only=True)
    # The owner is set by the server. A value sent by the browser is ignored.
    owner = serializers.PrimaryKeyRelatedField(read_only=True)
    owner_name = serializers.CharField(source='owner.username', read_only=True)
    capture_count = serializers.SerializerMethodField()
    pdf_count = serializers.SerializerMethodField()

    class Meta:
        model = LessonSession
        fields = '__all__'

    def get_capture_count(self, obj):
        return obj.captures.count()

    def get_pdf_count(self, obj):
        return obj.pdfs.count()

    def validate(self, attrs):
        """Allow only one open (draft/capturing) session per course.

        The rule is checked when a session is created, or when an existing
        session changes from a closed status to an open one. Editing the title
        or notes of an already-open session is never blocked.
        The message does not name the other session, because it may belong
        to another teacher.
        """
        open_statuses = LessonSession.OPEN_STATUSES
        creating = self.instance is None
        course = attrs.get('course') or (self.instance.course if self.instance else None)
        new_status = attrs.get('status', self.instance.status if self.instance else 'draft')
        becoming_open = (
            not creating
            and new_status in open_statuses
            and self.instance.status not in open_statuses
        )
        if course is not None and new_status in open_statuses and (creating or becoming_open):
            others = LessonSession.objects.filter(course=course, status__in=open_statuses)
            if self.instance is not None:
                others = others.exclude(pk=self.instance.pk)
            if others.exists():
                raise serializers.ValidationError({
                    'course': 'An open session already exists for this class. '
                              'Finalize it first.'
                })
        return attrs


class CaptureSerializer(serializers.ModelSerializer):
    session_title = serializers.CharField(source='session.title', read_only=True)
    command_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    tab_id = serializers.CharField(write_only=True, required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = Capture
        fields = '__all__'
        read_only_fields = ['original_extracted_text']

    def create(self, validated_data):
        # command_id and tab_id are not model fields; pop them before save
        validated_data.pop('command_id', None)
        validated_data.pop('tab_id', None)
        return super().create(validated_data)


class PdfDocumentSerializer(serializers.ModelSerializer):
    session_title = serializers.CharField(source='session.title', read_only=True)
    course_name = serializers.CharField(source='session.course.name', read_only=True)
    download_url = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = PdfDocument
        fields = [
            'id', 'session', 'capture', 'session_title', 'course_name',
            'download_url', 'created_at',
        ]

    def get_download_url(self, obj):
        request = self.context.get('request')
        if request is None:
            return None
        return request.build_absolute_uri(f'/api/pdfs/{obj.id}/download/')


class NotificationSerializer(serializers.ModelSerializer):
    """Serializer for a user's own notifications.

    Only identity information about the actor is exposed. The recipient is
    never writable through this serializer.
    """
    actor = serializers.PrimaryKeyRelatedField(read_only=True)
    actor_username = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Notification
        fields = [
            'id', 'actor', 'actor_username', 'verb', 'description',
            'read', 'created_at',
        ]
        read_only_fields = fields

    def get_actor_username(self, obj):
        return obj.actor.username if obj.actor else None


class CourseMinimalSerializer(serializers.ModelSerializer):
    """Minimal course info for enrollment code responses."""
    class Meta:
        model = CourseModel
        fields = ['id', 'code', 'name', 'section', 'year_level', 'schedule']


class SectionEnrollmentCodeSerializer(serializers.ModelSerializer):
    course = CourseMinimalSerializer(read_only=True)
    course_id = serializers.PrimaryKeyRelatedField(
        queryset=CourseModel.objects.all(), write_only=True, source='course')
    teacher = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = SectionEnrollmentCode
        fields = [
            'id', 'code', 'course', 'course_id', 'teacher',
            'max_uses', 'use_count', 'expires_at',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'code', 'teacher', 'use_count', 'created_at', 'updated_at']

    def validate_max_uses(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError('Maximum uses must be greater than zero.')
        return value

    def validate(self, attrs):
        # Validate expiration date is not in the past.
        expires_at = attrs.get('expires_at')
        if expires_at is not None:
            from django.utils import timezone
            if expires_at < timezone.now():
                raise serializers.ValidationError({
                    'expires_at': 'Expiration date cannot be in the past.'
                })
        # Prevent lowering max_uses below use_count on update.
        instance = self.instance
        new_max = attrs.get('max_uses')
        if instance is not None and new_max is not None:
            if new_max < instance.use_count:
                raise serializers.ValidationError({
                    'max_uses': (
                        'Cannot set maximum uses below the current '
                        f'use count ({instance.use_count}).'
                    )
                })
        return attrs


class StudentMinimalSerializer(serializers.ModelSerializer):
    """Minimal student info for teacher views and classmate lists."""
    user_id = serializers.IntegerField(source='user.id', read_only=True)
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = StudentProfile
        fields = [
            'user_id', 'full_name',
            'student_id', 'program', 'year_level', 'section',
        ]

    def get_full_name(self, obj):
        first = obj.user.first_name or ''
        last = obj.user.last_name or ''
        return (first + ' ' + last).strip() or obj.user.username


class CourseWithStudentsSerializer(serializers.ModelSerializer):
    """Course with enrolled students for teacher views."""
    enrolled_students = StudentMinimalSerializer(many=True, read_only=True)
    enrollment_count = serializers.SerializerMethodField()
    active_enrollment_codes = serializers.SerializerMethodField()

    class Meta:
        model = CourseModel
        fields = [
            'id', 'code', 'name', 'year_level', 'section', 'schedule',
            'enrolled_students', 'enrollment_count', 'active_enrollment_codes',
        ]

    def get_enrollment_count(self, obj):
        return obj.enrolled_students.count()

    def get_active_enrollment_codes(self, obj):
        """Return active enrollment codes created by the requesting teacher for this course."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return []
        from .models import SectionEnrollmentCode
        codes = SectionEnrollmentCode.objects.filter(
            course=obj,
            teacher=request.user,
            is_active=True,
        ).values('id', 'code', 'max_uses', 'use_count', 'expires_at')
        return list(codes)


class SessionSetupSerializer(serializers.ModelSerializer):
    """Serializer for SessionSetup records."""
    teacher = serializers.PrimaryKeyRelatedField(read_only=True)
    validated_course = CourseMinimalSerializer(read_only=True)
    validated_course_id = serializers.PrimaryKeyRelatedField(
        queryset=CourseModel.objects.all(), write_only=True, source='validated_course', required=False, allow_null=True)

    class Meta:
        model = SessionSetup
        fields = [
            'id', 'teacher', 'image', 'cleaned_image',
            'ocr_raw_text', 'extracted_course_code', 'extracted_lesson_title',
            'validated_course', 'validated_course_id',
            'lesson_title', 'status', 'error_message',
            'session', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'teacher', 'validated_course', 'session', 'created_at', 'updated_at']

    def validate(self, attrs):
        # Validate that lesson_title is provided when confirming
        if self.instance and self.instance.status == 'awaiting_confirmation':
            lesson_title = attrs.get('lesson_title', self.instance.lesson_title)
            if not lesson_title or not lesson_title.strip():
                raise serializers.ValidationError({
                    'lesson_title': 'Lesson title is required for confirmation.'
                })
        return attrs
class StudentSectionInfoSerializer(serializers.ModelSerializer):
    """Student's own section information."""
    course = CourseMinimalSerializer(read_only=True)
    student = serializers.SerializerMethodField()
    is_enrolled = serializers.SerializerMethodField()

    class Meta:
        model = StudentProfile
        fields = [
            'student', 'course', 'is_enrolled',
        ]

    def get_student(self, obj):
        return StudentMinimalSerializer(obj, context=self.context).data

    def get_is_enrolled(self, obj):
        return obj.course is not None