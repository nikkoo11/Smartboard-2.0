<script setup>
import { ref, onMounted, computed } from 'vue'
import { BookOpen, FileText, Download, Search, RefreshCw } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useAuth } from '../composables/useAuth.js'

const { user } = useAuth()

const loading = ref(true)
const error = ref('')
const sessions = ref([])
const courses = ref([])
const pdfs = ref([])
const search = ref('')
const courseFilter = ref('')
const refreshing = ref(false)

// Join Section state
const enrollmentCode = ref('')
const enrollmentLoading = ref(false)
const enrollmentError = ref(null)
const enrollmentSuccess = ref(null)

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

const filteredSessions = computed(() => {
  let list = sessions.value.filter(s => s.status === 'finalized')
  if (search.value) {
    const q = search.value.toLowerCase()
    list = list.filter(s => (s.title || '').toLowerCase().includes(q) || (s.course_code || '').toLowerCase().includes(q))
  }
  if (courseFilter.value) {
    list = list.filter(s => String(s.course) === courseFilter.value)
  }
  return list
})

const filteredPdfs = computed(() => {
  let list = pdfs.value
  if (search.value) {
    const q = search.value.toLowerCase()
    list = list.filter(p => (p.session_title || '').toLowerCase().includes(q) || (p.course_name || '').toLowerCase().includes(q))
  }
  if (courseFilter.value) {
    list = list.filter(p => String(p.course) === courseFilter.value)
  }
  return list
})

async function fetchData() {
  loading.value = true
  error.value = ''
  try {
    await Promise.all([
      (async () => {
        try { const d = await api.sessions('?status=finalized'); sessions.value = Array.isArray(d) ? d : (d.results || []) } catch { sessions.value = [] }
      })(),
      (async () => {
        try { const d = await api.courses(); courses.value = Array.isArray(d) ? d : (d.results || []) } catch { courses.value = [] }
      })(),
      (async () => {
        try { const d = await api.pdfs(); pdfs.value = Array.isArray(d) ? d : (d.results || []) } catch { pdfs.value = [] }
      })(),
    ])
  } catch {
    error.value = 'Failed to load lessons. Is the API running?'
  } finally {
    loading.value = false
  }
}

async function refresh() {
  refreshing.value = true
  try { await fetchData() } catch {}
  finally { refreshing.value = false }
}

// ---- Join Section -----------------------------------------------------------
async function handleJoinSection() {
  enrollmentError.value = null
  enrollmentSuccess.value = null
  if (enrollmentLoading.value) return

  const code = (enrollmentCode.value || '').trim()
  if (!code) {
    enrollmentError.value = 'Enrollment code is required.'
    return
  }

  enrollmentLoading.value = true
  try {
    await api.joinSection({ code })
    enrollmentSuccess.value = 'Successfully enrolled in section.'
    enrollmentLoading.value = false
    // Refresh dashboard data so the newly joined section appears.
    await fetchData()
    enrollmentCode.value = ''
  } catch (err) {
    enrollmentLoading.value = false
    enrollmentError.value = err && err.message ? err.message : 'Enrollment failed. Please try again.'
  }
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
  <div class="sd-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>Student Dashboard</h1>
        <p>Your lessons, subjects, and published materials.</p>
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
          <div style="font-size:.8125rem; color:var(--muted);">Student &bull; {{ user.role || 'student' }}</div>
        </div>
      </div>
    </div>

    <!-- Overview stats -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Available Lessons</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ filteredSessions.length }}</div>
          </div>
          <BookOpen style="width:18px; height:18px; color:var(--accent);" />
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">My Subjects</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ courses.length }}</div>
          </div>
          <div style="width:36px; height:36px; border-radius:.5rem; background:color-mix(in srgb,var(--accent) 15%,transparent); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            <BookOpen style="width:18px; height:18px; color:var(--accent);" />
          </div>
        </div>
      </div>
      <div class="card stat-card" style="margin-bottom:0;">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:.5rem;">
          <div>
            <div style="font-size:.75rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:.35rem;">Published PDFs</div>
            <div style="font-size:2rem; font-weight:700; line-height:1; color:var(--text);">{{ filteredPdfs.length }}</div>
          </div>
          <div style="width:36px; height:36px; border-radius:.5rem; background:color-mix(in srgb,var(--success) 15%,transparent); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            <FileText style="width:18px; height:18px; color:var(--success);" />
          </div>
        </div>
      </div>
    </div>

    <!-- Filters -->
    <div style="display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; margin-bottom:1.25rem;">
      <div style="position:relative; flex:1; min-width:220px; max-width:320px;">
        <Search style="position:absolute;left:.625rem;top:50%;transform:translateY(-50%);width:14px;height:14px;color:var(--muted);pointer-events:none;" />
        <input v-model="search" placeholder="Search lessons…" style="padding-left:2rem;" />
      </div>
      <select v-model="courseFilter" style="flex:1; min-width:160px; max-width:220px;">
        <option value="">All Subjects</option>
        <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.code }} – {{ c.name }}</option>
      </select>
      <button class="btn btn-secondary btn-sm" @click="refresh" :disabled="refreshing">
        <RefreshCw v-if="refreshing" style="width:12px;height:12px;animation:spin 1s linear infinite;" />
        <span v-else>Refresh</span>
      </button>
    </div>

    <!-- Lesson Archives -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Lesson Archives</h2>
        <p style="font-size:.8125rem; color:var(--muted); margin:0;">Published lessons you can view and download</p>
      </div>

      <div v-if="filteredSessions.length === 0" class="empty-state" style="padding:2rem 1rem;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        <span>No published lessons available yet.</span>
      </div>

      <div v-else style="display:flex; flex-direction:column; gap:0;">
        <div v-for="s in filteredSessions" :key="s.id" style="display:flex; align-items:center; justify-content:space-between; gap:.75rem; padding:.875rem 1.25rem; border-bottom:1px solid var(--border); cursor:pointer;" @click="() => {}">
          <div style="min-width:0; flex:1;">
            <div style="font-size:.9375rem; font-weight:500; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{{ s.title }}</div>
            <div style="font-size:.8125rem; color:var(--muted); margin-top:.125rem;">{{ s.course_code }} – {{ s.course_name }} &bull; {{ formatDate(s.date) }}</div>
          </div>
          <div style="flex-shrink:0; display:flex; align-items:center; gap:.5rem;">
            <span class="badge badge-finalized" style="font-size:.75rem;">Finalized</span>
            <span v-if="s.pdf_count > 0" style="font-size:.75rem; color:var(--muted);">{{ s.pdf_count }} PDF{{ s.pdf_count > 1 ? 's' : '' }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Published PDFs -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Published PDFs</h2>
        <p style="font-size:.8125rem; color:var(--muted); margin:0;">Download your lesson materials</p>
      </div>

      <div v-if="filteredPdfs.length === 0" class="empty-state" style="padding:2rem 1rem;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
        <span>No PDFs available yet. Join a section using an enrollment code to access your class materials.</span>
      </div>

      <ul v-else style="margin:0; padding:0; list-style:none; display:flex; flex-direction:column; gap:0;">
        <li v-for="p in filteredPdfs" :key="p.id" style="display:flex; align-items:center; justify-content:space-between; gap:1rem; padding:.875rem 1.25rem; border-bottom:1px solid var(--border);">
          <div style="min-width:0; flex:1;">
            <div style="font-size:.875rem; font-weight:500; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{{ p.session_title || 'Untitled' }}</div>
            <div style="font-size:.8125rem; color:var(--muted); margin-top:.125rem;">{{ p.course_name || '—' }} &bull; {{ formatDate(p.created_at) }}</div>
          </div>
          <div style="display:flex; align-items:center; gap:.375rem; flex-shrink:0;">
            <button class="btn btn-secondary btn-sm" @click="viewPdf(p)" title="View PDF">
              <FileText style="width:13px;height:13px;" />
            </button>
            <button class="btn btn-secondary btn-sm" @click="downloadPdf(p)" title="Download PDF">
              <Download style="width:13px;height:13px;" />
            </button>
          </div>
        </li>
      </ul>
    </div>

    <!-- My Subjects -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">My Subjects</h2>
      </div>
      <div v-if="courses.length === 0" class="empty-state" style="padding:1.5rem 1rem;">
        <span>No subjects enrolled yet.</span>
      </div>
      <ul v-else style="margin:0; padding:0; list-style:none; display:flex; flex-direction:column; gap:0;">
        <li v-for="c in courses" :key="c.id" style="display:flex; align-items:center; justify-content:space-between; padding:.75rem 1.25rem; border-bottom:1px solid var(--border);">
          <div style="font-size:.875rem; color:var(--text); font-weight:500;">{{ c.code }} – {{ c.name }}</div>
          <span class="badge badge-draft" style="font-size:.75rem;">Active</span>
        </li>
      </ul>
    </div>

    <!-- Join Section -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Join Section</h2>
        <p style="font-size:.8125rem; color:var(--muted); margin:0;">Enter your enrollment code</p>
      </div>
      <div style="padding:1rem 1.25rem;">
        <div v-if="enrollmentSuccess" class="alert alert-success" style="margin-bottom:1rem;">{{ enrollmentSuccess }}</div>
        <div v-if="enrollmentError" class="alert alert-error" style="margin-bottom:1rem;">{{ enrollmentError }}</div>
        <form @submit.prevent="handleJoinSection" class="login-form" novalidate>
          <div class="field">
            <label for="join-section-code" class="field-label">Enrollment Code</label>
            <input
              id="join-section-code"
              v-model="enrollmentCode"
              type="text"
              name="code"
              required
              class="field-input"
              :disabled="enrollmentLoading"
              placeholder="Enter enrollment code"
            />
          </div>
          <p style="font-size:.8125rem; color:var(--muted); margin:.25rem 0 1rem;">
            Enter the enrollment code provided by your teacher or administrator.
          </p>
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="enrollmentLoading || !enrollmentCode"
          >
            <span v-if="enrollmentLoading" class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
            <span v-else>Join Section</span>
          </button>
        </form>
      </div>
    </div>

    <!-- Student profile -->
    <div v-if="user" class="card" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Student Profile</h2>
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
            <span style="color:var(--text); font-size:.8125rem;">{{ user.role || 'student' }}</span>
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
