<script setup>
import { ref, onMounted } from 'vue'
import { Search, Users, ChevronRight } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useRouter } from 'vue-router'

const router = useRouter()

const courses = ref([])
const loading = ref(true)
const error = ref('')

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

async function fetchCourses() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.teacherCourses()
    courses.value = Array.isArray(data) ? data : (data?.results || [])
  } catch {
    error.value = 'Failed to load courses. Is the API running?'
    courses.value = []
  } finally {
    loading.value = false
  }
}

function goToCourse(course) {
  router.push(`/teacher/courses/${course.id}`)
}

onMounted(fetchCourses)
</script>

<template>
  <div class="tc-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>My Courses</h1>
        <p>View your assigned courses and their enrollment status.</p>
      </div>
      <div v-if="loading" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        Loading…
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <div v-if="loading === false && courses.length === 0" class="card">
      <div class="empty-state">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
        <span>No courses assigned yet. Ask an admin to assign you to courses.</span>
      </div>
    </div>

    <div v-else-if="courses.length > 0" class="card" style="padding:0; overflow:hidden;">
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Course</th>
              <th>Code</th>
              <th>Year Level</th>
              <th>Section</th>
              <th>Schedule</th>
              <th>Enrolled</th>
              <th style="text-align:right;">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in courses" :key="c.id" style="cursor:pointer;" @click="goToCourse(c)">
              <td style="font-weight:600; color:var(--text);">{{ c.name }}</td>
              <td style="color:var(--text); font-family:monospace; font-size:.875rem;">{{ c.code }}</td>
              <td style="color:var(--muted);">{{ c.year_level || '—' }}</td>
              <td style="color:var(--muted);">{{ c.section || '—' }}</td>
              <td style="color:var(--muted);">{{ c.schedule || '—' }}</td>
              <td style="color:var(--text); font-weight:500;">{{ c.enrollment_count || 0 }}</td>
              <td style="text-align:right;">
                <div style="display:inline-flex; align-items:center; gap:.25rem;">
                  <router-link :to="'/teacher/courses/' + c.id" class="btn btn-ghost" title="View Details">
                    <Users style="width:15px;height:15px;" />
                    <span>Students</span>
                  </router-link>
                  <ChevronRight style="width:16px;height:16px;color:var(--muted);" />
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tc-page {
  min-height: 100vh;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  overflow-x: hidden;
}

.tc-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 1rem;
  margin-bottom: 1rem;
}
</style>