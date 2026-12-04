import {
  LayoutDashboard,
  Users,
  UserCheck,
  BookOpen,
  KeyRound,
  Calendar,
  FileText,
  BarChart3,
  Cpu,
  Bell,
  Settings,
  Camera,
  GraduationCap,
  User,
  PlusCircle,
  Bot,
  ChevronRight,
  FolderOpen,
  HardDrive,
  Database,
  Shield,
  Monitor,
  ClipboardList,
  UserRound,
} from 'lucide-vue-next'

/**
 * Role-based sidebar navigation configurations (nested).
 * Only existing routes in router/index.js are linked.
 * Items without an existing route are marked `missing: true` and `to: null`.
 * Categories have `children` array. Leaf nodes have `to` or `action`.
 * Logout is rendered separately in the sidebar footer.
 */
export const SIDEBAR_MENUS = {
  admin: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/admin' },
    {
      key: 'management',
      label: 'Management',
      icon: Users,
      children: [
        {
          key: 'users',
          label: 'Users',
          icon: Users,
          children: [
            { key: 'teachers', label: 'Teachers', icon: UserCheck, to: null, missing: true },
            { key: 'students', label: 'Students', icon: GraduationCap, to: null, missing: true },
          ],
        },
        {
          key: 'academic',
          label: 'Academic Management',
          icon: BookOpen,
          children: [
            { key: 'courses', label: 'Courses', icon: BookOpen, to: '/courses' },
            { key: 'sections', label: 'Sections', icon: FolderOpen, to: null, missing: true },
            { key: 'enrollments', label: 'Enrollments', icon: ClipboardList, to: null, missing: true },
          ],
        },
      ],
    },
    {
      key: 'system',
      label: 'System',
      icon: Monitor,
      children: [
        {
          key: 'smartboard',
          label: 'SmartBoard',
          icon: Cpu,
          children: [
            { key: 'device-monitoring', label: 'Device Monitoring', icon: HardDrive, to: null, missing: true },
            { key: 'session-monitoring', label: 'Session Monitoring', icon: Calendar, to: '/sessions' },
          ],
        },
        {
          key: 'archives',
          label: 'Archives',
          icon: Database,
          children: [
            { key: 'pdf-files', label: 'PDF Files', icon: FileText, to: '/archive' },
            { key: 'activity-logs', label: 'Activity Logs', icon: ClipboardList, to: null, missing: true },
          ],
        },
      ],
    },
    {
      key: 'settings',
      label: 'Settings',
      icon: Settings,
      children: [
        { key: 'system-settings', label: 'System Settings', icon: Settings, to: '/settings' },
        { key: 'database-backups', label: 'Database and Backups', icon: Database, to: null, missing: true },
        { key: 'my-profile', label: 'My Profile', icon: UserRound, to: null, missing: true },
      ],
    },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
  ],
  teacher: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/teacher' },
    {
      key: 'my-classes',
      label: 'My Classes',
      icon: BookOpen,
      children: [
        { key: 'my-courses', label: 'My Courses', icon: BookOpen, to: '/teacher/courses' },
        { key: 'my-sections', label: 'My Sections', icon: FolderOpen, to: '/teacher/courses' },
        { key: 'student-enrollment', label: 'Student Enrollment', icon: UserCheck, to: '/teacher/enrollment' },
      ],
    },
    {
      key: 'smartboard',
      label: 'SmartBoard',
      icon: Camera,
      children: [
        { key: 'sessions', label: 'Sessions', icon: Calendar, to: '/sessions' },
        { key: 'captured-notes', label: 'Captured Notes', icon: FileText, to: '/capture' },
        { key: 'ocr-review', label: 'OCR Review', icon: ClipboardList, to: null, missing: true },
      ],
    },
    {
      key: 'learning-materials',
      label: 'Learning Materials',
      icon: FileText,
      children: [
        { key: 'generate-pdf', label: 'Generate PDF', icon: FileText, to: '/archive' },
        { key: 'pdf-archive', label: 'PDF Archive', icon: Database, to: '/archive' },
      ],
    },
    {
      key: 'account',
      label: 'Account',
      icon: User,
      children: [
        { key: 'my-profile', label: 'My Profile', icon: UserRound, to: null, missing: true },
        { key: 'settings', label: 'Settings', icon: Settings, to: null, missing: true },
      ],
    },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
  ],
  student: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/student' },
    {
      key: 'my-section',
      label: 'My Section',
      icon: BookOpen,
      children: [
        { key: 'section-info', label: 'Section Information', icon: ClipboardList, to: '/student/section' },
        { key: 'classmates', label: 'Classmates', icon: Users, to: '/student/classmates' },
      ],
    },
    {
      key: 'learning-materials',
      label: 'Learning Materials',
      icon: FileText,
      children: [
        { key: 'lessons', label: 'Lessons', icon: BookOpen, to: '/student' },
        { key: 'pdf-files', label: 'PDF Files', icon: FileText, to: '/archive' },
        { key: 'downloads', label: 'Downloads', icon: Database, to: '/archive' },
      ],
    },
    {
      key: 'account',
      label: 'Account',
      icon: User,
      children: [
        { key: 'my-profile', label: 'My Profile', icon: UserRound, to: null, missing: true },
        { key: 'settings', label: 'Settings', icon: Settings, to: null, missing: true },
      ],
    },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
  ],
}

export function getSidebarMenu(role) {
  if (role && Object.prototype.hasOwnProperty.call(SIDEBAR_MENUS, role)) {
    return SIDEBAR_MENUS[role]
  }
  return []
}