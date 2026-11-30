<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Eye, EyeOff } from 'lucide-vue-next'
import { api } from '../services/api.js'

const router = useRouter()

const loading = ref(false)
const error = ref(null)
const success = ref(null)

const form = {
  full_name: '',
  email: '',
  student_id: '',
  password: '',
  confirm_password: '',
}

const showPassword = ref(false)
const showConfirmPassword = ref(false)
const passwordRequirements = ref({
  minLength: false,
  notNumeric: false,
})

function clearMessages() {
  error.value = null
  success.value = null
}

function checkPasswordRequirements() {
  const pw = form.password || ''
  passwordRequirements.value.minLength = pw.length >= 8
  passwordRequirements.value.notNumeric = !/^\d+$/.test(pw)
}

function formatBackendError(err) {
  if (!err) return 'Registration failed. Please try again.'
  if (err.message) return err.message
  return 'Registration failed. Please try again.'
}

async function handleSubmit() {
  clearMessages()
  if (loading.value) return

  // Client-side validation.
  if (!form.full_name || !form.email || !form.student_id || !form.password || !form.confirm_password) {
    error.value = 'All fields are required.'
    return
  }

  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
  if (!emailRegex.test(form.email)) {
    error.value = 'Please enter a valid email address.'
    return
  }

  if (form.password !== form.confirm_password) {
    error.value = 'Passwords do not match.'
    return
  }

  loading.value = true
  try {
    await api.registerStudent({
      full_name: form.full_name.trim(),
      email: form.email.trim().toLowerCase(),
      student_id: form.student_id.trim(),
      password: form.password,
      confirm_password: form.confirm_password,
    })
    success.value = 'Student registration submitted successfully.'
    // Reset form after success.
    form.full_name = ''
    form.email = ''
    form.student_id = ''
    form.password = ''
    form.confirm_password = ''
  } catch (err) {
    error.value = formatBackendError(err)
  } finally {
    loading.value = false
  }
}

function goToLogin() {
  router.push('/login')
}
</script>

<template>
  <div class="register-page">
    <div class="register-card">
      <!-- App brand -->
      <div class="login-brand text-center mb-6">
        <div class="login-brand-icon">
          <svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>
        </div>
        <div>
          <div class="login-brand-name">SmartBoard</div>
          <div class="login-brand-sub">Retrofit System</div>
        </div>
      </div>

      <!-- Heading -->
      <h2 class="login-heading">Create Student Account</h2>
      <p class="login-sub">Register as a student. You will join a class section using an enrollment code.</p>

      <!-- Form -->
      <form @submit.prevent="handleSubmit" class="login-form" novalidate>
        <div class="field">
          <label for="reg-student-full-name" class="field-label">Full Name</label>
          <input
            id="reg-student-full-name"
            v-model="form.full_name"
            type="text"
            name="full_name"
            autocomplete="name"
            required
            class="field-input"
            :disabled="loading"
            placeholder="Enter your full name"
          />
        </div>

        <div class="field">
          <label for="reg-student-email" class="field-label">Email Address</label>
          <input
            id="reg-student-email"
            v-model="form.email"
            type="email"
            name="email"
            autocomplete="email"
            required
            class="field-input"
            :disabled="loading"
            placeholder="Enter your email address"
          />
        </div>

        <div class="field">
          <label for="reg-student-id" class="field-label">Student ID</label>
          <input
            id="reg-student-id"
            v-model="form.student_id"
            type="text"
            name="student_id"
            autocomplete="username"
            required
            class="field-input"
            :disabled="loading"
            placeholder="Enter your student ID"
          />
          <p class="field-helper">Your Student ID must be unique. Enter it accurately — it cannot be changed after registration.</p>
        </div>

        <div class="field">
          <label for="reg-student-password" class="field-label">Password</label>
          <div class="field-input-wrapper">
              <span class="field-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
              </span>
              <input
                id="reg-student-password"
                v-model="form.password"
                :type="showPassword ? 'text' : 'password'"
                name="password"
                autocomplete="new-password"
                required
                class="field-input"
                :disabled="loading"
                placeholder="Choose a password"
                @input="checkPasswordRequirements"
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

        <div class="field">
          <label for="reg-student-confirm-password" class="field-label">Confirm Password</label>
          <div class="field-input-wrapper">
              <span class="field-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
              </span>
              <input
                id="reg-student-confirm-password"
                v-model="form.confirm_password"
                :type="showConfirmPassword ? 'text' : 'password'"
                name="confirm_password"
                autocomplete="new-password"
                required
                class="field-input"
                :disabled="loading"
                placeholder="Confirm your password"
              />
              <button
                type="button"
                class="field-toggle"
                @click="showConfirmPassword = !showConfirmPassword"
                :aria-label="showConfirmPassword ? 'Hide password' : 'Show password'"
              >
                <Eye v-if="showConfirmPassword" size="18" />
                <EyeOff v-else size="18" />
              </button>
            </div>
        </div>

        <!-- Password requirements -->
        <div class="password-requirements">
          <p class="password-req-label">Password requirements:</p>
          <ul>
            <li :class="{ met: passwordRequirements.minLength }">At least 8 characters</li>
            <li :class="{ met: passwordRequirements.notNumeric }">Not entirely numeric</li>
            <li>Not a commonly used password</li>
            <li>Not too similar to your personal information</li>
          </ul>
          <p class="password-req-note">Final validation is performed by the server.</p>
        </div>

        <p v-if="error" class="login-error" role="alert">{{ error }}</p>
        <p v-if="success" class="login-success" role="status">{{ success }}</p>

        <button
          type="submit"
          class="btn-login"
          :disabled="loading || success"
        >
          <span v-if="loading" class="spinner" style="width:14px;height:14px;border-width:2px;"></span>
          {{ loading ? 'Submitting…' : 'Submit Registration' }}
        </button>
      </form>

      <!-- Navigation links -->
      <div class="login-note">
        <p>Already have an account? <a href="#" @click.prevent="goToLogin">Sign in</a></p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.register-page {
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

.register-card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1.75rem 1.5rem;
  box-shadow: var(--shadow-modal);
}

.login-success {
  font-size: .8125rem;
  color: var(--success-text);
  margin: 0 0 .5rem;
  text-align: center;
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
  padding-right: 2rem;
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

.password-requirements {
  margin: .75rem 0 0;
  padding: .625rem .875rem;
  background: var(--panel2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.password-req-label {
  font-size: .75rem;
  font-weight: 600;
  color: var(--muted);
  margin: 0 0 .375rem;
  text-transform: uppercase;
  letter-spacing: .02em;
}

.password-requirements ul {
  margin: 0 0 .5rem;
  padding-left: 1.25rem;
  list-style: none;
}

.password-requirements li {
  font-size: .8125rem;
  color: var(--muted);
  margin: 0 0 .25rem;
  padding-left: 1.25rem;
  position: relative;
}

.password-requirements li::before {
  content: '✗';
  position: absolute;
  left: 0;
  top: .05rem;
  font-size: .75rem;
  color: var(--danger-text);
}

.password-requirements li.met {
  color: var(--success-text);
}

.password-requirements li.met::before {
  content: '✓';
  color: var(--success);
}

.password-req-note {
  font-size: .75rem;
  color: var(--muted);
  margin: 0;
  text-align: center;
}

.field-helper {
  font-size: .75rem;
  color: var(--muted);
  margin: .25rem 0 0;
  text-align: left;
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
</style>
