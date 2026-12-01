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
} from 'lucide-vue-next'

/**
 * Role-based sidebar navigation configurations.
 * Only existing routes in router/index.js are linked.
 * Items without an existing route are marked `missing: true` and `to: null`.
 * Logout is rendered separately in the sidebar footer.
 */
export const SIDEBAR_MENUS = {
  admin: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/admin' },
    { key: 'users', label: 'User Management', icon: Users, to: null, missing: true },
    { key: 'teacher-approvals', label: 'Teacher Approvals', icon: UserCheck, to: '/admin/teacher-approvals' },
    { key: 'courses', label: 'Courses & Sections', icon: BookOpen, to: '/courses' },
    { key: 'enrollment-codes', label: 'Enrollment Codes', icon: KeyRound, to: null, missing: true },
    { key: 'sessions', label: 'SmartBoard Sessions', icon: Calendar, to: '/sessions' },
    { key: 'pdfs', label: 'PDF Records', icon: FileText, to: '/archive' },
    { key: 'analytics', label: 'Analytics', icon: BarChart3, to: null, missing: true },
    { key: 'device-status', label: 'Device & Processing Status', icon: Cpu, to: null, missing: true },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
    { key: 'settings', label: 'Settings', icon: Settings, to: '/settings' },
  ],
  teacher: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/teacher' },
    { key: 'courses', label: 'My Courses', icon: BookOpen, to: '/courses' },
    { key: 'capture', label: 'Whiteboard Capture', icon: Camera, to: '/capture' },
    { key: 'sessions', label: 'My Sessions', icon: Calendar, to: '/sessions' },
    { key: 'pdfs', label: 'PDF Records', icon: FileText, to: '/archive' },
    { key: 'students', label: 'My Students', icon: GraduationCap, to: null, missing: true },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
    { key: 'profile', label: 'My Profile', icon: User, to: null, missing: true },
  ],
  student: [
    { key: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, to: '/student' },
    { key: 'courses', label: 'My Course', icon: BookOpen, to: '/courses' },
    { key: 'pdfs', label: 'My Notes / PDF Materials', icon: FileText, to: '/archive' },
    { key: 'join-course', label: 'Join a Course', icon: PlusCircle, to: null, missing: true },
    { key: 'assistant', label: 'AI Study Assistant', icon: Bot, to: '/assistant' },
    { key: 'notifications', label: 'Notifications', icon: Bell, action: 'notifications' },
    { key: 'profile', label: 'My Profile', icon: User, to: null, missing: true },
  ],
}

export function getSidebarMenu(role) {
  if (role && Object.prototype.hasOwnProperty.call(SIDEBAR_MENUS, role)) {
    return SIDEBAR_MENUS[role]
  }
  return []
}
