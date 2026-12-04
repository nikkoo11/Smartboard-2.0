<script setup>
import { ref, onMounted, watch } from 'vue'
import { Copy, Check, Trash2, ChevronDown, ChevronUp, AlertCircle, RefreshCw } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const courses = ref([])
const enrollmentCodes = ref([])
const loading = ref(true)
const error = ref('')
const selectedCourseId = ref(null)
const generating = ref(false)
const copyFeedback = ref({ show: false, id: null, copied: false })
const deactivating = ref({ id: null, loading: false })

async function fetchCourses() {
  try {
    const data = await api.teacherCourses()
    courses.value = Array.isArray(data) ? data : (data?.results || [])
    if (courses.value.length > 0 && !selectedCourseId.value) {
      selectedCourseId.value = courses.value[0].id
    }
  } catch {
    courses.value = []
  }
}

async function fetchEnrollmentCodes() {
  if (!selectedCourseId.value) return
  try {
    const data = await api.enrollmentCodes(`?course=${selectedCourseId.value}`)
    enrollmentCodes.value = Array.isArray(data) ? data : (data?.results || [])
  } catch {
    enrollmentCodes.value = []
  }
}

async function generateCode() {
  if (!selectedCourseId.value || generating.value) return
  generating.value = true
  error.value = ''
  try {
    await api.createEnrollmentCode({
      course_id: selectedCourseId.value,
      max_uses: 10,
    })
    await fetchEnrollmentCodes()
  } catch (err) {
    error.value = err.message || 'Failed to generate enrollment code.'
  } finally {
    generating.value = false
  }
}

async function deactivateCode(codeId) {
  if (!confirm('Deactivate this enrollment code? Students will no longer be able to use it to join.')) return
  deactivating.value = { id: codeId, loading: true }
  try {
    await api.updateEnrollmentCode(codeId, { is_active: false })
    await fetchEnrollmentCodes()
  } catch (err) {
    error.value = err.message || 'Failed to deactivate code.'
  } finally {
    deactivating.value = { id: null, loading: false }
  }
}

async function copyCode(code) {
  try {
    await navigator.clipboard.writeText(code)
    copyFeedback.value = { show: true, id: code, copied: true }
    setTimeout(() => { copyFeedback.value = { show: false, id: null, copied: false } }, 2000)
  } catch {
    copyFeedback.value = { show: true, id: code, copied: false }
    setTimeout(() => { copyFeedback.value = { show: false, id: null, copied: false } }, 2000)
  }
}

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

onMounted(() => {
  fetchCourses().then(() => fetchEnrollmentCodes())
})

watch(selectedCourseId, () => {
  fetchEnrollmentCodes()
})
</script>

<template>
  <div class="se-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>Student Enrollment</h1>
        <p>Generate and manage enrollment codes for your assigned courses.</p>
      </div>
      <div v-if="loading || generating" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        {{ generating ? 'Generating…' : 'Loading…' }}
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <!-- Course Selector -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0;">Select Course</h2>
      </div>
      <div style="padding:1rem 1.25rem;">
        <div v-if="courses.length === 0" class="empty-state" style="padding:1rem;">
          <AlertCircle style="width:24px;height:24px;opacity:.5;" />
          <span>No courses assigned. Ask an admin to assign you to courses.</span>
        </div>
        <select v-model="selectedCourseId" v-else class="field-input" style="max-width:400px;">
          <option v-for="c in courses" :key="c.id" :value="c.id">
            {{ c.code }} – {{ c.name }} ({{ c.year_level || '—' }}, Section {{ c.section || '—' }})
          </option>
        </select>
      </div>
    </div>

    <!-- Generate Code -->
    <div v-if="selectedCourseId" class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0;">Generate New Code</h2>
      </div>
      <div style="padding:1rem 1.25rem;">
        <button class="btn btn-primary" @click="generateCode" :disabled="generating">
          <RefreshCw v-if="generating" style="width:14px;height:14px;animation:spin 1s linear infinite;" />
          <span v-else>Generate Enrollment Code</span>
        </button>
        <p style="font-size:.8125rem; color:var(--muted); margin:.5rem 0 0;">Creates a new code with 10 max uses and 7-day expiration.</p>
      </div>
    </div>

    <!-- Existing Codes -->
    <div v-if="selectedCourseId" class="card" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0;">Enrollment Codes for {{ courses.find(c => c.id === selectedCourseId)?.name || 'Selected Course' }}</h2>
      </div>

      <div v-if="enrollmentCodes.length === 0" class="empty-state" style="padding:2rem 1rem; margin:0;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        <span>No enrollment codes yet. Generate one to get started.</span>
      </div>

      <div v-else style="display:flex; flex-direction:column; gap:0;">
        <div v-for="code in enrollmentCodes" :key="code.id" style="display:flex; align-items:center; justify-content:space-between; gap:.75rem; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
          <div style="min-width:0; flex:1;">
            <div style="display:flex; align-items:center; gap:.75rem; flex-wrap:wrap;">
              <span style="font-size:1rem; font-weight:600; color:var(--text); font-family:monospace; letter-spacing:.05em; background:var(--panel2); padding:.375rem .75rem; border-radius:.375rem; border:1px solid var(--border);">
                {{ code.code }}
              </span>
              <button
                class="btn btn-ghost btn-sm"
                @click="copyCode(code.code)"
                :disabled="copyFeedback.show && copyFeedback.id === code.code"
                style="padding:.25rem .5rem;"
              >
                <Copy v-if="!(copyFeedback.show && copyFeedback.id === code.code && copyFeedback.copied)" style="width:14px;height:14px;" />
                <Check v-else style="width:14px;height:14px;color:var(--success);" />
                <span v-if="!(copyFeedback.show && copyFeedback.id === code.code)" class="hidden sm:inline">Copy</span>
                <span v-else class="hidden sm:inline" style="color:var(--success);">Copied!</span>
              </button>
            </div>
            <div style="font-size:.75rem; color:var(--muted); margin-top:.5rem; display:flex; gap:1rem; flex-wrap:wrap;">
              <span>Max uses: {{ code.max_uses }}</span>
              <span>Used: {{ code.use_count }}</span>
              <span :class="code.is_active ? 'badge badge-done' : 'badge badge-draft'">{{ code.is_active ? 'Active' : 'Inactive' }}</span>
              <span>Created: {{ formatDate(code.created_at) }}</span>
              <span>Expires: {{ formatDate(code.expires_at) }}</span>
            </div>
          </div>
          <div style="display:flex; align-items:center; gap:.5rem; flex-shrink:0;">
            <button
              v-if="code.is_active"
              class="btn btn-danger btn-sm"
              @click="deactivateCode(code.id)"
              :disabled="deactivating.loading && deactivating.id === code.id"
            >
              <RefreshCw v-if="deactivating.loading && deactivating.id === code.id" style="width:12px;height:12px;animation:spin 1s linear infinite;" />
              <Trash2 v-else style="width:14px;height:14px;" />
              <span v-if="!(deactivating.loading && deactivating.id === code.id)" class="hidden sm:inline">Deactivate</span>
            </button>
            <button v-else class="btn btn-ghost btn-sm" :disabled="true">
              <Trash2 style="width:14px;height:14px;opacity:.4;" />
              <span class="hidden sm:inline" style="opacity:.4;">Deactivated</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.se-page {
  min-height: 100vh;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  overflow-x: hidden;
}

.se-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 1rem;
  margin-bottom: 1rem;
}
</style>