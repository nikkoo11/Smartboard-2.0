<script setup>
import { ref, onMounted } from 'vue'
import { Users, User, AlertCircle, RefreshCw, ChevronLeft } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useRouter } from 'vue-router'

const router = useRouter()

const classmates = ref([])
const loading = ref(true)
const error = ref('')

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

async function fetchClassmates() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.studentClassmates()
    classmates.value = data.classmates || []
  } catch (err) {
    // Student not enrolled - this is expected (404 = no profile or not enrolled)
    if (err.status === 404) {
      classmates.value = []
      error.value = 'not_enrolled'
    } else {
      error.value = 'Failed to load classmates. Is the API running?'
      classmates.value = []
    }
  } finally {
    loading.value = false
  }
}

onMounted(fetchClassmates)
</script>

<template>
  <div class="sc-page">
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <router-link to="/student/section" class="btn btn-ghost btn-sm" style="margin-bottom:.5rem; padding:.375rem .75rem;">
          <ChevronLeft style="width:14px;height:14px;" />
          Back to Section
        </router-link>
        <h1>Classmates</h1>
        <p>View students in your section.</p>
      </div>
      <div v-if="loading" class="flex items-center gap-2 text-sm" style="color:var(--muted)">
        <span class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
        Loading…
      </div>
    </div>

    <div v-if="error && error !== 'not_enrolled'" class="alert alert-error">{{ error }}</div>

    <!-- Not Enrolled State -->
    <div v-if="error === 'not_enrolled'" class="card" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
          <AlertCircle style="width:18px;height:18px;color:var(--warning);" />
          Not Enrolled in a Section
        </h2>
      </div>
      <div style="padding:2rem 1.25rem; text-align:center;">
        <Users style="width:48px;height:48px;color:var(--muted);opacity:.5;margin-bottom:1rem;" />
        <div style="font-size:1.125rem; color:var(--text); margin-bottom:.5rem;">You are not enrolled in any section.</div>
        <div style="font-size:.875rem; color:var(--muted); margin-bottom:1.5rem; max-width:480px; margin-left:auto; margin-right:auto;">
          Join a section using an enrollment code to see your classmates.
        </div>
        <router-link to="/student/section" class="btn btn-primary">
          <Users style="width:14px;height:14px;" />
          Join Section
        </router-link>
      </div>
    </div>

    <!-- Classmates List -->
    <div v-else-if="classmates.length === 0 && !loading" class="card" style="padding:0; overflow:hidden;">
      <div style="padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
          <Users style="width:18px;height:18px;color:var(--accent);" />
          Classmates
        </h2>
      </div>
      <div class="empty-state" style="padding:2rem 1rem; margin:0;">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="10"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><line x1="9" y1="9" x2="9.01" y2="9"/><line x1="15" y1="9" x2="15.01" y2="9"/></svg>
        <span>No classmates yet. Other students will appear here once they join the section.</span>
      </div>
    </div>

    <!-- Classmates Grid -->
    <div v-else-if="classmates.length > 0" class="card" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 class="section-title" style="margin:0; display:flex; align-items:center; gap:.5rem;">
          <Users style="width:18px;height:18px;color:var(--accent);" />
          Classmates ({{ classmates.length }})
        </h2>
      </div>
      <div style="padding:1rem 1.25rem;">
        <div style="display:grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap:1rem;">
          <div v-for="c in classmates" :key="c.user_id" class="card" style="padding:1rem; display:flex; flex-direction:column; gap:.75rem; min-height:160px;">
            <div style="display:flex; align-items:flex-start; gap:.75rem;">
              <div style="width:44px;height:44px;border-radius:.5rem;background:color-mix(in srgb,var(--accent) 15%,transparent);color:var(--accent);display:flex;align-items:center;justify-content:center;flex-shrink:0;font-weight:700;font-size:1.125rem;">
                {{ (c.full_name || 'U').charAt(0).toUpperCase() }}
              </div>
              <div style="min-width:0; flex:1;">
                <div style="font-size:.9375rem; font-weight:600; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{{ c.full_name }}</div>
                <div style="font-size:.75rem; color:var(--muted); margin-top:.125rem; font-family:monospace;">{{ c.student_id }}</div>
              </div>
            </div>
            <div style="display:flex; flex-direction:column; gap:.375rem; padding-top:.25rem; border-top:1px solid var(--border);">
              <div style="display:flex; align-items:center; gap:.5rem; font-size:.8125rem;">
                <User style="width:13px;height:13px;color:var(--muted);flex-shrink:0;" />
                <span style="color:var(--text);">{{ c.program || '—' }}</span>
              </div>
              <div style="display:flex; align-items:center; gap:.5rem; font-size:.8125rem;">
                <span style="width:13px;height:13px;color:var(--muted);flex-shrink:0;">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 3v18"/><path d="M3 12h18"/></svg>
                </span>
                <span style="color:var(--text);">Year {{ c.year_level || '—' }}, Section {{ c.section || '—' }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sc-page {
  min-height: 100vh;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  overflow-x: hidden;
}

.sc-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 1rem;
  margin-bottom: 1rem;
}
</style>