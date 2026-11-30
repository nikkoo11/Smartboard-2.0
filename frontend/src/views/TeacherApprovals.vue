<script setup>
import { ref, onMounted } from 'vue'
import { Users, User, RefreshCw, Clock, Check, X } from 'lucide-vue-next'
import { api } from '../services/api.js'
import { useAuth } from '../composables/useAuth.js'

const { isAdmin } = useAuth()

const loading = ref(true)
const refreshing = ref(false)
const error = ref(null)
const success = ref(null)
const teachers = ref([])

const pendingApprovals = new Set()
const pendingRejections = new Set()

function formatDate(s) {
  if (!s) return '—'
  try { return new Date(s).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) } catch { return s }
}

function clearMessages() {
  error.value = null
  success.value = null
}

async function fetchTeachers() {
  loading.value = true
  error.value = null
  try {
    const data = await api.teacherApprovals()
    teachers.value = Array.isArray(data) ? data : (data.results || [])
  } catch (err) {
    error.value = err && err.message ? err.message : 'Failed to load pending teachers.'
    teachers.value = []
  } finally {
    loading.value = false
  }
}

async function refresh() {
  clearMessages()
  refreshing.value = true
  try { await fetchTeachers() } catch {}
  finally { refreshing.value = false }
}

async function approveTeacher(id) {
  if (pendingApprovals.has(id)) return
  if (!window.confirm('Approve this teacher registration? The teacher will gain access to teacher features after approval.')) return

  clearMessages()
  pendingApprovals.add(id)
  try {
    await api.approveTeacher(id)
    success.value = 'Teacher approved successfully.'
    await fetchTeachers()
  } catch (err) {
    error.value = err && err.message ? err.message : 'Failed to approve teacher.'
  } finally {
    pendingApprovals.delete(id)
  }
}

async function rejectTeacher(id) {
  if (pendingRejections.has(id)) return
  if (!window.confirm('Reject this teacher registration? The teacher will not gain access to teacher features.')) return

  clearMessages()
  pendingRejections.add(id)
  try {
    await api.rejectTeacher(id)
    success.value = 'Teacher rejected successfully.'
    await fetchTeachers()
  } catch (err) {
    error.value = err && err.message ? err.message : 'Failed to reject teacher.'
  } finally {
    pendingRejections.delete(id)
  }
}

onMounted(fetchTeachers)
</script>

<template>
  <div>
    <!-- Page header -->
    <div class="page-header flex items-center justify-between">
      <div>
        <h1>Teacher Approvals</h1>
        <p>Review and approve or reject pending teacher registrations.</p>
      </div>
      <button class="btn btn-secondary btn-sm" @click="refresh" :disabled="refreshing">
        <RefreshCw v-if="refreshing" style="width:12px;height:12px;animation:spin 1s linear infinite;" />
        <span v-else>Refresh</span>
      </button>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="success" class="alert alert-success">{{ success }}</div>

    <!-- Pending teachers list -->
    <div class="card mb-6" style="padding:0; overflow:hidden;">
      <div style="display:flex; align-items:center; justify-content:space-between; padding:1rem 1.25rem; border-bottom:1px solid var(--border);">
        <h2 style="font-size:.9375rem; font-weight:600; color:var(--text); margin:0;">Pending Teacher Registrations</h2>
        <p style="font-size:.8125rem; color:var(--muted); margin:0;">Teachers awaiting administrator approval</p>
      </div>

      <div v-if="loading" style="padding:2rem 1rem; text-align:center;">
        <span class="spinner" style="width:16px;height:16px;border-width:2px;"></span>
        <span style="margin-left:.5rem; color:var(--muted);">Loading pending registrations…</span>
      </div>

      <div v-if="!loading && teachers.length === 0" class="empty-state" style="padding:2rem 1rem;">
        <Users style="width:40px;height:40px;opacity:.4;" />
        <span>No pending teacher registrations.</span>
      </div>

      <div v-if="!loading && teachers.length > 0" style="display:flex; flex-direction:column; gap:0;">
        <div v-for="t in teachers" :key="t.id" style="display:flex; align-items:center; justify-content:space-between; gap:.75rem; padding:.875rem 1.25rem; border-bottom:1px solid var(--border);">
          <div style="min-width:0; flex:1;">
            <div style="font-size:.9375rem; font-weight:500; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{{ t.full_name || t.username }}</div>
            <div style="font-size:.8125rem; color:var(--muted); margin-top:.125rem;">{{ t.email }}</div>
            <div style="font-size:.8125rem; color:var(--muted); margin-top:.125rem;">
              Registered {{ formatDate(t.created_at) }} &bull; ID: {{ t.id }}
            </div>
          </div>
          <div style="flex-shrink:0; display:flex; align-items:center; gap:.5rem;">
            <span class="badge badge-processing" style="font-size:.75rem;">Pending</span>
            <button
              class="btn btn-primary btn-sm"
              @click="approveTeacher(t.id)"
              :disabled="pendingApprovals.has(t.id) || loading"
            >
              <Check style="width:12px;height:12px;" />
              <span v-if="pendingApprovals.has(t.id)" style="font-size:.75rem;">Approving…</span>
              <span v-else style="font-size:.75rem;">Approve</span>
            </button>
            <button
              class="btn btn-danger btn-sm"
              @click="rejectTeacher(t.id)"
              :disabled="pendingRejections.has(t.id) || loading"
            >
              <X style="width:12px;height:12px;" />
              <span v-if="pendingRejections.has(t.id)" style="font-size:.75rem;">Rejecting…</span>
              <span v-else style="font-size:.75rem;">Reject</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
