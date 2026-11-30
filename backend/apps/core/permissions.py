"""Admin / Teacher / Student roles for SmartBoard.

Simple rule, using Django's built-in accounts (no custom user model):
- Admin   = an active superuser.
- Student = an active user with a StudentProfile.
- Teacher = an active user with a TeacherProfile whose approval_status
            is 'approved'. Only an admin can approve a teacher.

Every check here runs on the backend. The Vue pages may hide buttons, but
this file is what really decides who can see or change data.
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


def is_student(user):
    """Return True if the user has a StudentProfile."""
    if not user or not user.is_authenticated:
        return False
    return hasattr(user, 'student_profile')


def is_teacher(user):
    """Return True only if the user has an approved TeacherProfile."""
    if not user or not user.is_authenticated:
        return False
    return hasattr(user, 'teacher_profile') and user.teacher_profile.is_approved()


def is_pending_teacher(user):
    """Return True if the user has a pending TeacherProfile."""
    if not user or not user.is_authenticated:
        return False
    return (
        hasattr(user, 'teacher_profile')
        and user.teacher_profile.approval_status == 'pending'
    )


def is_rejected_teacher(user):
    """Return True if the user has a rejected TeacherProfile."""
    if not user or not user.is_authenticated:
        return False
    return (
        hasattr(user, 'teacher_profile')
        and user.teacher_profile.approval_status == 'rejected'
    )


def role_of(user):
    """'admin', 'student', 'teacher', or None for an anonymous visitor.

    Priority:
      1. Unauthenticated user -> None
      2. Superuser -> admin
      3. User with StudentProfile -> student
      4. User with approved TeacherProfile -> teacher
      5. User with pending/rejected TeacherProfile -> None (no teacher access)
      6. Any other user -> None (no role)
    """
    if not user or not user.is_authenticated:
        return None
    if is_admin(user):
        return 'admin'
    if is_student(user):
        return 'student'
    if is_teacher(user):
        return 'teacher'
    return None


def can_access_session(user, session):
    """True for admins, and for the teacher who owns the session."""
    if is_admin(user):
        return True
    return bool(session is not None and user and user.is_authenticated
                and session.owner_id == user.pk)


class IsAdminRole(BasePermission):
    message = 'Admin access required.'

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsAdminOrReadOnly(BasePermission):
    """Any logged-in user may read; only an admin may create, edit or delete."""
    message = 'Only an admin can change this.'

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_admin(user)


class OwnedQuerysetMixin:
    """Teachers only ever see rows they own. Admins see everything.

    Set owner_lookup to the path from the model to the owner user, for
    example 'owner' or 'session__owner'. Because get_object() uses this
    queryset, a teacher who guesses another teacher's id gets a 404.
    """
    owner_lookup = 'owner'

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_admin(user):
            return qs
        if not (user and user.is_authenticated):
            return qs.none()
        return qs.filter(**{self.owner_lookup: user})


class IsTeacherRole(BasePermission):
    """Only an approved teacher may access this endpoint."""
    message = 'Approved teacher access required.'

    def has_permission(self, request, view):
        return is_teacher(request.user)


class IsAdminOrTeacherRole(BasePermission):
    """Admin or approved teacher access required."""
    message = 'Admin or approved teacher access required.'

    def has_permission(self, request, view):
        return (
            is_admin(request.user)
            or is_teacher(request.user)
        )