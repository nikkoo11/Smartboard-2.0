<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { api } from '../services/api.js'
import { useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const course = ref(null)
const loading = ref(true)
const error = ref('')
const courseId = computed(() => route.params.id)

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

async function fetchCourseDetail() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.teacherCourse(courseId.value)
    course.value = data
  } catch {
    error.value = 'Failed to load course details. Is the API running?'
    course.value = null
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  fetchCourseDetail()
})

// Refresh course when course changes
watch(courseId, () => {
  fetchCourseDetail()
})
</script>

<template>
  <div class="ts-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <router-link to="/courses" style="font-size:.875rem; color:var(--muted); margin-bottom:.5rem; display:inline-block;">
          ← Back to My Courses
        </router-link>
        <h1 v-if="course">{{ course.name }}</h1>
        <h1 v-else>Loading…</h1>
        <p v-if="course">
          {{ course.code }} &bull; {{ course.year_level || '—' }} &bull; Section {{ course.section || '—' }}
          <span v-if="course.schedule"> &bull; {{ course.schedule }}</span>
        </p>
      </div>
      <div v-if="loading" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        Loading…
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <!-- Course Info & Enrollment Codes -->
    <div v-if="course" class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
      <div class="card">
        <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:1rem;">
          <h2 class="section-title" style="margin:0;">Course Details</h2>
        </div>
        <div style="display:flex; flex-direction:column; gap:.5rem;">
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Course Code</span>
            <span style="color:var(--text); font-family:monospace;">{{ course.code }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Name</span>
            <span style="color:var(--text);">{{ course.name }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Year Level</span>
            <span style="color:var(--text);">{{ course.year_level || '—' }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Section</span>
            <span style="color:var(--text);">{{ course.section || '—' }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Schedule</span>
            <span style="color:var(--text);">{{ course.schedule || '—' }}</span>
          </div>
          <div style="display:flex; align-items:center; gap:.75rem;">
            <span style="font-size:.8125rem; color:var(--muted); font-weight:600; min-width:120px;">Enrolled Students</span>
            <span style="color:var(--text); font-weight:600;">{{ course.enrollment_count || 0 }}</span>
          </div>
        </div>
      </div>

      <div class="card">
        <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:1rem;">
          <h2 class="section-title" style="margin:0;">Enrollment Codes</h2>
          <router-link :to="'/teacher/enrollment'" class="btn btn-primary btn-sm">
            Generate Code
          </router-link>
        </div>
        <div v-if="!course.active_enrollment_codes || course.active_enrollment_codes.length === 0" class="empty-state" style="padding:1.5rem 1rem; margin:-1.25rem -1.375rem -1.25rem -1.375rem;">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          <span>No enrollment codes generated yet.</span>
        </div>
        <div v-else style="display:flex; flex-direction:column; gap:0;">
          <div v-for="code in course.active_enrollment_codes" :key="code.id" style="display:flex; align-items:center; justify-content:space-between; gap:.75rem; padding:.875rem 1.25rem; border-bottom:1px solid var(--border);">
            <div style="min-width:0; flex:1;">
              <div style="font-size:.875rem; font-weight:600; color:var(--text); font-family:monospace; letter-spacing:.05em;">{{ code.code }}</div>
              <div style="font-size:.75rem; color:var(--muted); margin-top:.125rem; display:flex; gap:1rem; flex-wrap:wrap;">
                <span>{{ code.use_count }}/{{ code.max_uses }} used</span>
                <span :class="code.is_active ? 'badge badge-done' : 'badge badge-draft'">{{ code.is_active ? 'Active' : 'Inactive' }}</span>
                <span>Expires: {{ formatDate(code.expires_at) }}</span>
              </div>
            </div>
            <router-link :to="'/teacher/enrollment'" class="btn btn-ghost btn-sm">View All</router-link>
          </div>
        </div>
      </div>
    </div>

    <!-- Enrolled Students -->
    <div v-if="course" class="card" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0;">Enrolled Students ({{ course.enrolled_students ? course.enrolled_students.length : 0 }})</h2>
      </div>

      <div v-if="!course.enrolled_students || course.enrolled_students.length === 0" class="empty-state" style="padding:2rem 1rem; margin:0;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="10"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><line x1="9" y1="9" x2="9.01" y2="9"/><line x1="15" y1="9" x2="15.01" y2="9"/></svg>
        <span>No students enrolled yet. Generate an enrollment code and share it with students.</span>
      </div>

      <div v-else style="display:flex; flex-direction:column; gap:0;">
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr>
                <th>Student ID</th>
                <th>Name</th>
                <th>Program</th>
                <th>Year Level</th>
                <th>Section</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in course.enrolled_students" :key="s.user_id">
                <td style="color:var(--text); font-family:monospace; font-size:.875rem;">{{ s.student_id || '—' }}</td>
                <td style="font-weight:500; color:var(--text);">{{ s.full_name }}</td>
                <td style="color:var(--muted);">{{ s.program || '—' }}</td>
                <td style="color:var(--muted);">{{ s.year_level || '—' }}</td>
                <td style="color:var(--muted);">{{ s.section || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ts-page {
  min-height: 100vh;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  overflow-x: hidden;
}

.ts-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 1rem;
  margin-bottom: 1rem;
}

.ts-page .grid {
  display: grid;
}

.ts-page .grid-cols-1 {
  grid-template-columns: 1fr;
}

@media (min-width: 768px) {
  .ts-page .md\\:grid-cols-2 {
    grid-template-columns: repeat(2, 1fr);
  }
}

.ts-page .gap-4 {
  gap: 1rem;
}

.ts-page .mb-6 {
  margin-bottom: 1.5rem;
}
</style>