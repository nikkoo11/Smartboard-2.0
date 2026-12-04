<script setup>
import { ref, onMounted } from 'vue'
import { BookOpen, User, Calendar, AlertCircle, RefreshCw } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useRouter } from 'vue-router'

const router = useRouter()

const section = ref(null)
const loading = ref(true)
const error = ref('')
const joinLoading = ref(false)
const joinCode = ref('')
const joinError = ref('')
const joinSuccess = ref('')

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

async function fetchSection() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.studentSection()
    section.value = data
  } catch (err) {
    // Student not enrolled - this is expected (404 = no profile or not enrolled)
    if (err.status === 404) {
      section.value = { is_enrolled: false }
      error.value = ''
    } else {
      error.value = 'Failed to load section information. Is the API running?'
      section.value = null
    }
  } finally {
    loading.value = false
  }
}

async function handleJoinSection() {
  joinError.value = ''
  joinSuccess.value = ''
  if (joinLoading.value) return

  const code = (joinCode.value || '').trim()
  if (!code) {
    joinError.value = 'Enrollment code is required.'
    return
  }

  joinLoading.value = true
  try {
    await api.joinSection({ code })
    joinSuccess.value = 'Successfully enrolled in section.'
    joinCode.value = ''
    await fetchSection()
  } catch (err) {
    joinError.value = err.message || 'Enrollment failed. Please check the code and try again.'
  } finally {
    joinLoading.value = false
  }
}

onMounted(fetchSection)
</script>

<template>
  <div class="si-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>Section Information</h1>
        <p>View your current section details and enrollment status.</p>
      </div>
      <div v-if="loading" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        Loading…
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <!-- Not Enrolled State -->
    <div v-if="section && !section.is_enrolled" class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
          <AlertCircle style="width:18px;height:18px;color:var(--warning);" />
          Not Enrolled in a Section
        </h2>
      </div>
      <div style="padding:1.5rem 1.25rem; text-align:center;">
        <div style="font-size:1.125rem; color:var(--text); margin-bottom:.5rem;">You are not currently enrolled in any section.</div>
        <div style="font-size:.875rem; color:var(--muted); margin-bottom:1.5rem; max-width:480px; margin-left:auto; margin-right:auto;">
          Enter an enrollment code provided by your teacher to join a section and access your class materials.
        </div>
        <form @submit.prevent="handleJoinSection" style="display:flex; flex-direction:column; gap:1rem; max-width:360px; margin:0 auto;">
          <div class="field">
            <label for="enrollment-code" class="field-label">Enrollment Code</label>
            <input
              id="enrollment-code"
              v-model="joinCode"
              type="text"
              name="code"
              required
              class="field-input"
              :disabled="joinLoading"
              placeholder="Enter enrollment code"
              autocomplete="off"
            />
          </div>
          <div v-if="joinError" class="alert alert-error" style="margin:0;">{{ joinError }}</div>
          <div v-if="joinSuccess" class="alert alert-success" style="margin:0;">{{ joinSuccess }}</div>
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="joinLoading || !joinCode"
          >
            <RefreshCw v-if="joinLoading" style="width:14px;height:14px;animation:spin 1s linear infinite;" />
            <span v-else>Join Section</span>
          </button>
        </form>
      </div>
    </div>

    <!-- Enrolled Section Details -->
    <div v-else-if="section && section.is_enrolled" class="space-y-4">
      <!-- Course Info -->
      <div class="card" style="padding:0; overflow:hidden;">
        <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
          <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
            <BookOpen style="width:18px;height:18px;color:var(--accent);" />
            Course Information
          </h2>
        </div>
        <div style="padding:1.25rem 1.375rem; display:grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap:1rem;">
          <div v-if="section.course">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Course Code</span>
              <span style="color:var(--text); font-family:monospace; font-size:1.125rem; font-weight:600;">{{ section.course.code }}</span>
            </div>
          </div>
          <div v-if="section.course">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Course Name</span>
              <span style="color:var(--text); font-weight:500;">{{ section.course.name }}</span>
            </div>
          </div>
          <div v-if="section.course">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Year Level</span>
              <span style="color:var(--text);">{{ section.course.year_level || '—' }}</span>
            </div>
          </div>
          <div v-if="section.course">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Section</span>
              <span style="color:var(--text);">{{ section.course.section || '—' }}</span>
            </div>
          </div>
          <div v-if="section.course">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Schedule</span>
              <span style="color:var(--text);">{{ section.course.schedule || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Enrollment Details -->
      <div class="card" style="padding:0; overflow:hidden;">
        <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
          <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
            <User style="width:18px;height:18px;color:var(--accent);" />
            Your Enrollment
          </h2>
        </div>
        <div style="padding:1.25rem 1.375rem; display:grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap:1rem;">
          <div v-if="section.student">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Student ID</span>
              <span style="color:var(--text); font-family:monospace;">{{ section.student.student_id || '—' }}</span>
            </div>
          </div>
          <div v-if="section.student">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Full Name</span>
              <span style="color:var(--text); font-weight:500;">{{ section.student.full_name || '—' }}</span>
            </div>
          </div>
          <div v-if="section.student">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Program</span>
              <span style="color:var(--text);">{{ section.student.program || '—' }}</span>
            </div>
          </div>
          <div v-if="section.student">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Year Level</span>
              <span style="color:var(--text);">{{ section.student.year_level || '—' }}</span>
            </div>
          </div>
          <div v-if="section.student">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:140px;">Section</span>
              <span style="color:var(--text);">{{ section.student.section || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Quick Links -->
      <div class="card" style="padding:1rem 1.25rem;">
        <h3 style="font-size:.875rem; font-weight:600; color:var(--muted); margin:0 0 .75rem;">Quick Links</h3>
        <div style="display:flex; flex-wrap:wrap; gap:.5rem;">
          <router-link to="/student/classmates" class="btn btn-secondary btn-sm">
            <User style="width:14px;height:14px;" />
            View Classmates
          </router-link>
          <router-link to="/archive" class="btn btn-secondary btn-sm">
            <Calendar style="width:14px;height:14px;" />
            Lesson Materials
          </router-link>
        </div>
      </div>
    </div>

    <!-- Loading/Error State -->
    <div v-else-if="!loading && !section" class="card">
      <div class="empty-state">
        <AlertCircle style="width:40px;height:40px;opacity:.4;color:var(--danger);" />
        <span>Unable to load section information.</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.si-page {
  min-height: 100vh;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  overflow-x: hidden;
}

.si-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 1rem;
  margin-bottom: 1rem;
}
</style>