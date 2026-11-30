<script setup>
import { ref, onMounted, computed } from 'vue'
import { Users, User, FileText, Download, RefreshCw, Calendar, Image, Settings as SettingsIcon, Shield, Server } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useAuth } from '../composables/useAuth.js'

const { user } = useAuth()

const loading = ref(true)
const error = ref('')
const sessions = ref([])
const courses = ref([])
const pdfs = ref([])
const teachers = ref([])
const refreshing = ref(false)

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

const stats = computed(() => {
  const totalSessions = sessions.value.length
  const totalTeachers = teachers.value.length
  const totalCourses = courses.value.length
  const totalPdfs = pdfs.value.length
  // Backend has no user list endpoint, so total users and student count
  // cannot be retrieved. Marked as unavailable rather than guessed.
  const totalUsers = null
  const totalStudents = null
  return { totalUsers, totalStudents, totalTeachers, totalSessions, totalCourses, totalPdfs }
})

const statusCounts = ref({ draft: 0, capturing: 0, processing: 0, finalized: 0 })
const statusLabels = { draft: 'Draft', capturing: 'Capturing', processing: 'Processing', finalized: 'Finalized' }

async function fetchData() {
  loading.value = true
  error.value = ''
  try {
    await Promise.all([
      (async () => {
        try { const d = await api.sessions(); sessions.value = Array.isArray(d) ? d : (d.results || []) } catch { sessions.value = [] }
      })(),
      (async () => {
        try { const d = await api.courses(); courses.value = Array.isArray(d) ? d : (d.results || []) } catch { courses.value = [] }
      })(),
      (async () => {
        try { const d = await api.pdfs(); pdfs.value = Array.isArray(d) ? d : (d.results || []) } catch { pdfs.value = [] }
      })(),
      (async () => {
        try { const d = await api.teachers(); teachers.value = Array.isArray(d) ? d : (d.results || []) } catch { teachers.value = [] }
      })(),
    ])
    statusCounts.value = { draft: 0, capturing: 0, processing: 0, finalized: 0 }
    sessions.value.forEach(s => { if (statusCounts.value[s.status] !== undefined) statusCounts.value[s.status]++ })
  } catch {
    error.value = 'Failed to load system data. Is the API running?'
  } finally {
    loading.value = false
  }
}

async function refresh() {
  refreshing.value = true
  try { await fetchData() } catch {}
  finally { refreshing.value = false }
}

function viewPdf(p) {
  window.open(`/api/pdfs/${p.id}/download/`, '_blank')
}
function downloadPdf(p) {
  const a = document.createElement('a')
  a.href = `/api/pdfs/${p.id}/download/?download=1`
  a.download = ''
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

onMounted(fetchData)
</script>

<template>
  <div>
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>Admin Dashboard</h1>
        <p>System overview, user management, and academic administration.</p>
      </div>
      <div v-if="loading || refreshing" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        {{ refreshing ? 'Updating…' : 'Loading…' }}
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <!-- Welcome -->
    <div v-if="user" class="card mb-6" style="padding:1.25rem 1.375rem; background:color-mix(in srgb,var(--accent) 8%,transparent); border-color:color-mix(in srgb,var(--accent) 30%,transparent);">
      <div style="display:flex; align-items:flex-start; gap:1rem;">
        <div style="width:40px;height:40px;border-radius:.5rem;background:var(--accent);color:var(--on-accent);display:flex;align-items:center;justify-content:center;flex-shrink:0;font-weight:700;font-size:1.125rem;">
          {{ (user.display_name || user.username || 'U').charAt(0).toUpperCase() }}
        </div>
        <div style="min-width:0;">
          <div style="font-size:.875rem; font-weight:600; color:var(--text);">{{ user.display_name || user.username }}</div>
          <div style="font-size:.8125rem; color:var(--muted);">Administrator &bull; {{ user.role || 'admin' }}</div>
        </div>
      </div>
    </div>

    <!-- Overview stats -->
    <div class="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Total Users</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ stats.totalUsers ?? '—' }}</div>
          </div>
          <Users style="width:18px; height:18px; color:var(--accent);" />
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Total Teachers</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ stats.totalTeachers }}</div>
          </div>
          <User style="width:18px; height:18px; color:var(--accent);" />
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Total Students</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ stats.totalStudents ?? '—' }}</div>
          </div>
          <div style="width:36px; height:36px; border-radius:.5rem; background:color-mix(in srgb,var(--muted) 15%,transparent); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            <Users style="width:18px; height:18px; color:var(--muted);" />
          </div>
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Total Lessons</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ stats.totalSessions }}</div>
          </div>
          <Calendar style="width:18px; height:18px; color:var(--accent);" />
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Published PDFs</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ stats.totalPdfs }}</div>
          </div>
          <div style="width:36px; height:36px; border-radius:.5rem; background:color-mix(in srgb,var(--success) 15%,transparent); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            <FileText style="width:18px; height:18px; color:var(--success);" />
          </div>
        </div>
      </div>
    </div>

    <!-- Session status -->
    <div class="card mb-6" style="padding:1rem 1.25rem;">
      <div class="section-title mb-3">All Lesson Sessions — Status</div>
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div style="text-align:center;">
          <div style="font-size:1.375rem; font-weight:700; color:var(--muted);">{{ statusCounts.draft }}</div>
          <div class="badge badge-draft" style="margin-top:.25rem;">Draft</div>
        </div>
        <div style="text-align:center;">
          <div style="font-size:1.375rem; font-weight:700; color:var(--warning);">{{ statusCounts.capturing }}</div>
          <div class="badge badge-capturing" style="margin-top:.25rem;">Capturing</div>
        </div>
        <div style="text-align:center;">
          <div style="font-size:1.375rem; font-weight:700; color:var(--accent);">{{ statusCounts.processing }}</div>
          <div class="badge badge-processing" style="margin-top:.25rem;">Processing</div>
        </div>
        <div style="text-align:center;">
          <div style="font-size:1.375rem; font-weight:700; color:var(--success);">{{ statusCounts.finalized }}</div>
          <div class="badge badge-finalized" style="margin-top:.25rem;">Finalized</div>
        </div>
      </div>
    </div>

    <!-- Admin feature cards -->
    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
      <!-- User Management -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <Users style="width:20px;height:20px;color:var(--accent);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">User Management</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">View and manage system users and teachers.</p>
        <div class="alert alert-info" style="margin-bottom:0; font-size:.8125rem;">
          Backend user management endpoint not yet implemented. This section is a frontend placeholder.
        </div>
      </div>

      <!-- Registration Code Management -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <Shield style="width:20px;height:20px;color:var(--warning);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">Registration Codes</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">Issue and manage student registration codes.</p>
        <div class="alert alert-info" style="margin-bottom:0; font-size:.8125rem;">
          Backend registration code API not yet implemented. This section is a frontend placeholder.
        </div>
      </div>

      <!-- Academic Management -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <BookOpen style="width:20px;height:20px;color:var(--accent);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">Academic Management</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">Manage courses, sections, and academic terms.</p>
        <router-link to="/courses" class="btn btn-secondary btn-sm">Manage Courses</router-link>
      </div>

      <!-- All Lesson Sessions -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <Calendar style="width:20px;height:20px;color:var(--accent);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">All Lesson Sessions</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">View every session across all teachers.</p>
        <router-link to="/sessions" class="btn btn-secondary btn-sm">View Sessions</router-link>
      </div>

      <!-- Device Management -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <Server style="width:20px;height:20px;color:var(--muted);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">Device Management</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">Monitor ESP32-CAM devices and LCD dashboards.</p>
        <div class="alert alert-info" style="margin-bottom:0; font-size:.8125rem;">
          Backend device management API not yet implemented. Device status is available via the capture workflow.
        </div>
      </div>

      <!-- System Settings -->
      <div class="card" style="margin-bottom:0; padding:1.25rem 1.375rem;">
        <div style="display:flex; align-items:center; gap:.75rem; margin-bottom:1rem;">
          <SettingsIcon style="width:20px;height:20px;color:var(--muted);" />
          <h3 style="font-size:1rem; font-weight:600; color:var(--text); margin:0;">System Settings</h3>
        </div>
        <p style="font-size:.875rem; color:var(--muted); margin-bottom:1rem;">Configure system-wide preferences.</p>
        <router-link to="/settings" class="btn btn-secondary btn-sm">Open Settings</router-link>
      </div>
    </div>

    <!-- All Sessions table -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">All Lesson Sessions</h2>
        <p style="font-size:.8125rem; color:var(--muted); margin:0;">Every session in the system</p>
      </div>

      <div v-if="sessions.length === 0" class="empty-state" style="padding:2rem 1rem;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        <span>No sessions found.</span>
      </div>

      <div v-else style="display:flex; flex-direction:column; gap:0;">
        <div v-for="s in sessions" :key="s.id" style="display:flex; align-items:center; justify-content:space-between; gap:.75rem; padding:.875rem 1.25rem; border-bottom:1px solid var(--border);">
          <div style="min-width:0; flex:1; cursor:pointer;" @click="() => {}">
            <div style="font-size:.9375rem; font-weight:500; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{{ s.title }}</div>
            <div style="font-size:.8125rem; color:var(--muted); margin-top:.125rem;">{{ s.course_code }} – {{ s.course_name }} &bull; {{ formatDate(s.date) }} &bull; Owner: {{ s.owner_id || '—' }}</div>
          </div>
          <div style="flex-shrink:0; display:flex; align-items:center; gap:.5rem;">
            <span :class="'badge badge-' + s.status" style="font-size:.75rem;">{{ statusLabels[s.status] || s.status }}</span>
            <span v-if="s.pdf_count > 0" style="font-size:.75rem; color:var(--muted);">{{ s.pdf_count }} PDF{{ s.pdf_count > 1 ? 's' : '' }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Admin profile -->
    <div v-if="user" class="card" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Admin Profile</h2>
      </div>
      <div style="padding:1rem 1.25rem;">
        <div style="display:flex; flex-direction:column; gap:.5rem;">
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:100px;">Name</span>
            <span style="color:var(--text);">{{ user.display_name || user.username }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:100px;">Username</span>
            <span style="color:var(--text);">{{ user.username }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:100px;">Role</span>
            <span style="color:var(--text); font-size:.8125rem;">{{ user.role || 'admin' }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:100px;">ID</span>
            <span style="color:var(--text); font-size:.8125rem; font-family:monospace;">{{ user.id }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
