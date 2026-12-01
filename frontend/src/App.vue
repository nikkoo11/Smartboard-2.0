<template>
  <div class="layout" :class="{ 'layout--public': isPublic }">
    <AppSidebar
      v-if="!isPublic"
      :unread-count="unreadCount"
      :auth-error="authError"
      @toggle-notifications="notificationPanelOpen = !notificationPanelOpen"
      @logout="handleLogout"
    />

    <main :class="['main', { 'main--public': isPublic }]">
      <router-view />
    </main>

    <!-- Notification panel -->
    <NotificationPanel
      v-if="isAuthenticated && !isPublic"
      :open="notificationPanelOpen"
      @close="notificationPanelOpen = false"
      @mark-all-read="fetchUnreadCount"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from './composables/useAuth.js'
import { api } from './services/api.js'
import AppSidebar from './components/AppSidebar.vue'
import NotificationPanel from './components/NotificationPanel.vue'

const route = useRoute()
const router = useRouter()
const isPublic = computed(() => !!route.meta.public)
const { isAuthenticated, loading, logout } = useAuth()
const authError = ref('')
const unreadCount = ref(0)
const notificationPanelOpen = ref(false)

async function fetchUnreadCount() {
  if (!isAuthenticated.value) return
  try {
    const data = await api.notificationUnreadCount()
    unreadCount.value = data && typeof data.unread_count === 'number' ? data.unread_count : 0
  } catch {
    unreadCount.value = 0
  }
}

async function handleLogout() {
  if (loading.value) return
  authError.value = ''
  try {
    await logout()
  } catch (e) {
    authError.value = e && e.message ? e.message : 'Logout failed.'
  } finally {
    unreadCount.value = 0
    notificationPanelOpen.value = false
    router.push('/login')
  }
}

const THEME_KEY = 'smartboard_theme'
function applyLightTheme() {
  document.documentElement.setAttribute('data-theme', 'light')
  try { localStorage.setItem(THEME_KEY, 'light') } catch {}
}

onMounted(() => {
  applyLightTheme()
  fetchUnreadCount()
  document.body.classList.toggle('public-page', isPublic.value)
})

watch(isAuthenticated, (isAuth) => {
  if (isAuth) {
    fetchUnreadCount()
  } else {
    unreadCount.value = 0
    notificationPanelOpen.value = false
  }
})

watch(isPublic, (isPub) => {
  document.body.classList.toggle('public-page', isPub)
})
</script>
