<script setup>
import { reactive, ref, watch } from 'vue'
import { Mail, Lock, Eye, EyeOff, Info } from 'lucide-vue-next'

const props = defineProps({
  role: {
    type: String,
    required: true,
    validator: (v) => v === 'student' || v === 'teacher',
  },
  showTeacherNote: {
    type: Boolean,
    default: false,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  serverError: {
    type: String,
    default: null,
  },
})

const emit = defineEmits(['submit'])

const form = reactive({
  first_name: '',
  last_name: '',
  email: '',
  password: '',
  confirm_password: '',
})

const fieldErrors = reactive({
  first_name: null,
  last_name: null,
  email: null,
  password: null,
  confirm_password: null,
})

const showPassword = ref(false)
const showConfirmPassword = ref(false)

const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function validateField(name) {
  const value = form[name]
  switch (name) {
    case 'first_name':
      fieldErrors.first_name = value.trim() ? null : 'First name is required.'
      break
    case 'last_name':
      fieldErrors.last_name = value.trim() ? null : 'Last name is required.'
      break
    case 'email': {
      const trimmed = value.trim()
      if (!trimmed) {
        fieldErrors.email = 'Email is required.'
      } else if (!emailRegex.test(trimmed)) {
        fieldErrors.email = 'Please enter a valid email address.'
      } else {
        fieldErrors.email = null
      }
      break
    }
    case 'password':
      if (!value) {
        fieldErrors.password = 'Password is required.'
      } else if (value.length < 8) {
        fieldErrors.password = 'Password must be at least 8 characters.'
      } else if (/^\d+$/.test(value)) {
        fieldErrors.password = 'Password must not be entirely numeric.'
      } else {
        fieldErrors.password = null
      }
      if (form.confirm_password) {
        validateField('confirm_password')
      }
      break
    case 'confirm_password':
      if (!value) {
        fieldErrors.confirm_password = 'Please confirm your password.'
      } else if (value !== form.password) {
        fieldErrors.confirm_password = 'Passwords do not match.'
      } else {
        fieldErrors.confirm_password = null
      }
      break
  }
}

watch(
  () => form.password,
  () => {
    if (fieldErrors.confirm_password) {
      validateField('confirm_password')
    }
  }
)

function validateAll() {
  validateField('first_name')
  validateField('last_name')
  validateField('email')
  validateField('password')
  validateField('confirm_password')
  return !Object.values(fieldErrors).some(Boolean)
}

function handleSubmit() {
  if (props.loading) return
  if (!validateAll()) return
  emit('submit', {
    first_name: form.first_name.trim(),
    last_name: form.last_name.trim(),
    email: form.email.trim().toLowerCase(),
    password: form.password,
    confirm_password: form.confirm_password,
  })
}
</script>

<template>
  <form @submit.prevent="handleSubmit" class="register-form" novalidate>
    <!-- Personal details -->
    <div class="field-group">
      <p class="field-group-title">Personal details</p>

      <div class="field">
        <label for="reg-first-name" class="field-label">First name</label>
        <input
          id="reg-first-name"
          v-model="form.first_name"
          type="text"
          name="first_name"
          autocomplete="given-name"
          required
          class="field-input-plain"
          :class="{ 'field-error': fieldErrors.first_name }"
          :disabled="props.loading"
          placeholder="Enter your first name"
          @blur="validateField('first_name')"
        />
        <p v-if="fieldErrors.first_name" class="field-error-text">{{ fieldErrors.first_name }}</p>
      </div>

      <div class="field">
        <label for="reg-last-name" class="field-label">Last name</label>
        <input
          id="reg-last-name"
          v-model="form.last_name"
          type="text"
          name="last_name"
          autocomplete="family-name"
          required
          class="field-input-plain"
          :class="{ 'field-error': fieldErrors.last_name }"
          :disabled="props.loading"
          placeholder="Enter your last name"
          @blur="validateField('last_name')"
        />
        <p v-if="fieldErrors.last_name" class="field-error-text">{{ fieldErrors.last_name }}</p>
      </div>

      <div class="field">
        <label for="reg-email" class="field-label">Email address</label>
        <div class="field-input-wrapper">
          <span class="field-icon" aria-hidden="true">
            <Mail :size="18" />
          </span>
          <input
            id="reg-email"
            v-model="form.email"
            type="email"
            name="email"
            autocomplete="email"
            required
            class="field-input"
            :class="{ 'field-error': fieldErrors.email }"
            :disabled="props.loading"
            placeholder="Enter your email address"
            @blur="validateField('email')"
          />
        </div>
        <p v-if="fieldErrors.email" class="field-error-text">{{ fieldErrors.email }}</p>
      </div>
    </div>

    <!-- Account security -->
    <div class="field-group">
      <p class="field-group-title">Account security</p>

      <div class="field">
        <label for="reg-password" class="field-label">Password</label>
        <div class="field-input-wrapper">
          <span class="field-icon" aria-hidden="true">
            <Lock :size="18" />
          </span>
          <input
            id="reg-password"
            v-model="form.password"
            :type="showPassword ? 'text' : 'password'"
            name="password"
            autocomplete="new-password"
            required
            class="field-input field-input-with-toggle"
            :class="{ 'field-error': fieldErrors.password }"
            :disabled="props.loading"
            placeholder="Choose a password"
            @blur="validateField('password')"
          />
          <button
            type="button"
            class="field-toggle"
            @click="showPassword = !showPassword"
            :aria-label="showPassword ? 'Hide password' : 'Show password'"
            :disabled="props.loading"
          >
            <Eye v-if="showPassword" :size="18" />
            <EyeOff v-else :size="18" />
          </button>
        </div>
        <p v-if="fieldErrors.password" class="field-error-text">{{ fieldErrors.password }}</p>
      </div>

      <div class="field">
        <label for="reg-confirm-password" class="field-label">Confirm password</label>
        <div class="field-input-wrapper">
          <span class="field-icon" aria-hidden="true">
            <Lock :size="18" />
          </span>
          <input
            id="reg-confirm-password"
            v-model="form.confirm_password"
            :type="showConfirmPassword ? 'text' : 'password'"
            name="confirm_password"
            autocomplete="new-password"
            required
            class="field-input field-input-with-toggle"
            :class="{ 'field-error': fieldErrors.confirm_password }"
            :disabled="props.loading"
            placeholder="Confirm your password"
            @blur="validateField('confirm_password')"
          />
          <button
            type="button"
            class="field-toggle"
            @click="showConfirmPassword = !showConfirmPassword"
            :aria-label="showConfirmPassword ? 'Hide password' : 'Show password'"
            :disabled="props.loading"
          >
            <Eye v-if="showConfirmPassword" :size="18" />
            <EyeOff v-else :size="18" />
          </button>
        </div>
        <p v-if="fieldErrors.confirm_password" class="field-error-text">{{ fieldErrors.confirm_password }}</p>
      </div>
    </div>

    <!-- Teacher approval note -->
    <div v-if="props.showTeacherNote" class="teacher-note">
      <Info :size="18" aria-hidden="true" />
      <p>Teacher accounts need admin approval before you can log in.</p>
    </div>

    <!-- Server error banner -->
    <div v-if="props.serverError" class="server-error" role="alert">{{ props.serverError }}</div>

    <!-- Submit button -->
    <button
      type="submit"
      class="btn-submit"
      :disabled="props.loading"
    >
      <span v-if="props.loading" class="spinner btn-spinner" aria-hidden="true"></span>
      {{ props.loading ? 'Please wait…' : (props.role === 'teacher' ? 'Submit for approval' : 'Create account') }}
    </button>
  </form>
</template>

<style scoped>
.register-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: .75rem;
}

.field-group-title {
  font-size: .75rem;
  font-weight: 600;
  color: var(--muted);
  margin: 0;
  text-transform: uppercase;
  letter-spacing: .02em;
  padding-top: .25rem;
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
  display: flex;
  align-items: center;
  color: var(--muted);
  pointer-events: none;
}

.field-input-plain {
  width: 100%;
  min-height: 44px;
}

.field-input {
  width: 100%;
  padding-left: 2.5rem;
  min-height: 44px;
}

.field-input-with-toggle {
  padding-right: 2.75rem;
}

.field-input-plain.field-error,
.field-input.field-error {
  border-color: var(--danger);
}

.field-toggle {
  position: absolute;
  right: 0;
  width: 44px;
  height: 44px;
  background: transparent;
  border: none;
  cursor: pointer;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
}

.field-toggle:hover:not(:disabled) { color: var(--text); }
.field-toggle:disabled { opacity: .5; cursor: not-allowed; }

/* Eye button: transparent icon inside the field (overrides global button styles) */
.register-form .field-toggle {
  background: transparent !important;
  color: #475569 !important;
  border: none;
  box-shadow: none;
}

.field-error-text {
  font-size: .75rem;
  color: var(--danger-text);
  margin: 0;
}

.teacher-note {
  display: flex;
  gap: .5rem;
  align-items: flex-start;
  padding: .75rem .875rem;
  background: #eef2f9;
  color: #0f2a5c;
  border: none;
  border-radius: var(--radius);
  font-size: .8125rem;
  line-height: 1.45;
}

.teacher-note p {
  margin: 0;
}

.server-error {
  padding: .625rem .875rem;
  background: color-mix(in srgb, var(--danger) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--danger) 35%, transparent);
  border-left-width: 4px;
  border-radius: var(--radius);
  font-size: .8125rem;
  color: var(--danger-text);
}

.btn-submit {
  width: 100%;
  min-height: 44px;
  padding: .65rem 1rem;
  margin-top: .25rem;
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

.btn-submit:hover:not(:disabled) { background: var(--accent-h); }
.btn-submit:disabled { opacity: .55; cursor: not-allowed; }

.btn-spinner {
  width: 16px;
  height: 16px;
  border-width: 2px;
  border-color: rgba(255, 255, 255, 0.35);
  border-top-color: #ffffff;
}
</style>