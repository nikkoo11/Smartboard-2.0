<template>
  <div class="login-page">
    <!-- Login form panel -->
    <div class="login-card">
      <h2 class="login-heading">Welcome back</h2>
      <p class="login-sub">Sign in to continue to SmartBoard.</p>

        <!-- Student / Teacher toggle -->
        <div class="role-toggle">
          <button
            type="button"
            class="role-btn"
            :class="{ 'role-btn-active': loginRole === 'student' }"
            @click="loginRole = 'student'"
            aria-pressed="loginRole === 'student'"
            aria-label="Student"
          >
            Student
          </button>
          <button
            type="button"
            class="role-btn"
            :class="{ 'role-btn-active': loginRole === 'teacher' }"
            @click="loginRole = 'teacher'"
            aria-pressed="loginRole === 'teacher'"
            aria-label="Teacher"
          >
            Teacher
          </button>
        </div>

        <form @submit.prevent="handleSubmit" class="login-form" novalidate>
          <div class="field">
            <label for="email" class="field-label">Email Address</label>
            <div class="field-input-wrapper">
              <span class="field-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/></svg>
              </span>
              <input
                id="email"
                v-model="email"
                type="email"
                name="username"
                autocomplete="email"
                required
                class="field-input"
                :disabled="loading"
                placeholder="Enter your email address"
              />
            </div>
          </div>

          <div class="field">
            <label for="password" class="field-label">Password</label>
            <div class="field-input-wrapper">
              <span class="field-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
              </span>
              <input
                id="password"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                name="password"
                autocomplete="current-password"
                required
                class="field-input"
                :disabled="loading"
                placeholder="Enter your password"
              />
              <button
                type="button"
                class="field-toggle"
                @click="showPassword = !showPassword"
                :aria-label="showPassword ? 'Hide password' : 'Show password'"
              >
                <Eye v-if="showPassword" size="18" />
                <EyeOff v-else size="18" />
              </button>
            </div>
          </div>

          <p v-if="error" class="login-error" role="alert">{{ error }}</p>

          <button
            type="submit"
            class="btn-login"
            :disabled="loading || !email || !password"
          >
            <span v-if="loading" class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
            {{ loading ? 'Signing in…' : 'Log in' }}
          </button>
        </form>

        <div class="login-note">
          <p>Don't have an account? <router-link to="/register/student">Register</router-link></p>
        </div>
      </div>
    </div>
  </template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Eye, EyeOff } from 'lucide-vue-next'
import { useAuth } from '../composables/useAuth.js'

const router = useRouter()
const { login, loading, error, user } = useAuth()

const email = ref('')
const password = ref('')
const showPassword = ref(false)
const loginRole = ref('student')

function rolePath(role, teacherApprovalStatus) {
  if (role === 'admin') return '/admin'
  if (role === 'teacher') return '/teacher'
  if (role === 'student') return '/student'
  if (teacherApprovalStatus === 'pending') return '/pending-approval'
  if (teacherApprovalStatus === 'rejected') return '/application-rejected'
  return '/dashboard'
}

async function handleSubmit() {
  if (loading.value) return
  error.value = null
  try {
    await login(email.value, password.value)
    password.value = ''
    await router.push(rolePath(user.value.role, user.value.teacher_approval_status))
  } catch (e) {
    // error already surfaced by useAuth
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  min-height: 100dvh;
  width: 100vw;
  margin: 0;
  padding: 0;
  overflow-x: hidden;
  overflow-y: auto;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #ffffff;
  color: #172b4d;
  --bg: #ffffff;
  --panel: #ffffff;
  --panel2: #f8fafc;
  --input-bg: #ffffff;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;
  --accent: #1e3a8a;
  --accent-h: #1e40af;
  --on-accent: #ffffff;
  --text: #172b4d;
  --muted: #64748b;
  --success: #15803d;
  --warning: #b45309;
  --danger: #dc2626;
  --success-text: #136c43;
  --warning-text: #7a4f05;
  --danger-text: #9b1c1c;
  --info-text: #1e3a8a;
  --shadow-modal: 0 1px 3px rgba(23, 43, 77, 0.08), 0 1px 2px rgba(23, 43, 77, 0.04);
}

.login-card {
  width: 100%;
  max-width: 400px;
  margin: 0 auto;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 2rem 1.75rem;
  box-shadow: var(--shadow-modal);
}

.login-heading {
  font-size: 1.5rem;
  font-weight: 650;
  color: var(--text);
  margin: 0 0 .25rem;
  letter-spacing: -.015em;
}

.login-sub {
  font-size: .875rem;
  color: var(--muted);
  margin: 0 0 1.5rem;
}

/* Role toggle */
.role-toggle {
  display: flex;
  justify-content: center;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: var(--radius);
  padding: .25rem;
  margin: 0 auto 1rem;
  max-width: 260px;
  width: 100%;
}

.role-btn {
  flex: 1;
  padding: .55rem 1rem;
  font-size: .875rem;
  font-weight: 500;
  color: #172b4d;
  background: transparent;
  border: none;
  border-radius: .375rem;
  cursor: pointer;
  transition: all .15s;
  text-align: center;
}

.role-btn:hover { background: #f1f5f9; }

.role-btn:focus-visible {
  outline: 2px solid #1e3a8a;
  outline-offset: 2px;
}

.role-btn-active {
  background: #1e3a8a;
  color: #ffffff;
  border-radius: .375rem;
}

/* Form */
.login-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.field {
  display: flex;
  flex-direction: column;
  gap: .375rem;
}

.field-label {
  font-size: .8125rem;
  font-weight: 600;
  color: var(--muted);
}

.field-input-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.field-icon {
  position: absolute;
  left: .75rem;
  color: var(--muted);
  pointer-events: none;
}

.field-icon svg {
  width: 18px;
  height: 18px;
}

.field-input {
  width: 100%;
  padding-left: 2.5rem;
}

.field-toggle {
  position: absolute;
  right: .625rem;
  background: transparent;
  border: none;
  cursor: pointer;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
}
.field-toggle:hover { color: var(--text); }

.login-error {
  font-size: .8125rem;
  color: var(--danger-text);
  margin: 0 0 .5rem;
  text-align: center;
}

.btn-login {
  width: 100%;
  padding: .65rem 1rem;
  border-radius: var(--radius);
  border: none;
  background: var(--accent);
  color: var(--on-accent);
  font-weight: 600;
  font-size: .9375rem;
  cursor: pointer;
  transition: background .15s, opacity .15s;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: .5rem;
}
.btn-login:hover:not(:disabled) { background: var(--accent-h); }
.btn-login:disabled { opacity: .5; cursor: not-allowed; }

.login-note {
  margin-top: 1.25rem;
  padding-top: 1rem;
  border-top: 1px solid var(--border);
  text-align: center;
  font-size: .8125rem;
  color: var(--muted);
}
.login-note a {
  color: var(--accent);
  text-decoration: underline;
  text-underline-offset: 2px;
  font-weight: 500;
}
.login-note a:hover { color: var(--accent-h); }

/* Desktop */
@media (min-width: 769px) {
  .login-page {
    padding: 0;
  }
}

/* Mobile: allow vertical scrolling on short screens */
@media (max-width: 768px) {
  .login-page {
    padding: 0;
    align-items: stretch;
    justify-content: flex-start;
  }
  .login-card {
    padding: 1.5rem 1rem;
    margin: 0 auto;
  }
  .login-heading { font-size: 1.25rem; }
}
</style>
