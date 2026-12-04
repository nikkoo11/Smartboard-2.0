<script setup>
import { computed, ref, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import {
  Monitor,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  LogOut,
  ChevronRight,
} from 'lucide-vue-next'
import { useAuth } from '../composables/useAuth.js'
import { getSidebarMenu } from '../config/sidebarMenu.js'

const props = defineProps({
  unreadCount: {
    type: Number,
    default: 0,
  },
  authError: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['toggle-notifications', 'logout'])

const route = useRoute()
const { user, role, isAuthenticated, loading } = useAuth()

const mobileOpen = ref(false)
const COLLAPSE_KEY = 'smartboard_sidebar_collapsed'
const collapsed = ref(false)

try {
  collapsed.value = localStorage.getItem(COLLAPSE_KEY) === '1'
} catch {}

function toggleCollapse() {
  collapsed.value = !collapsed.value
  try {
    localStorage.setItem(COLLAPSE_KEY, collapsed.value ? '1' : '0')
  } catch {}
}

function closeMobile() {
  mobileOpen.value = false
}

watch(
  () => route.fullPath,
  () => {
    mobileOpen.value = false
  }
)

const menuItems = computed(() => getSidebarMenu(role.value))

// Track expanded categories (by key)
const expandedCategories = ref(new Set())

// Track which category contains the active route (for auto-expand)
const activeCategoryKey = ref(null)

const roleLabel = computed(() => {
  if (role.value === 'admin') return 'Administrator'
  if (role.value === 'teacher') return 'Teacher'
  if (role.value === 'student') return 'Student'
  return ''
})

const displayName = computed(() => {
  if (!user.value) return ''
  return user.value.display_name || user.value.username || 'User'
})

const userInitial = computed(() => {
  return (displayName.value || '?').charAt(0).toUpperCase()
})

// Check if a leaf item is active
function isItemActive(item) {
  if (!item.to) return false
  if (route.path === item.to) return true
  if (item.to === '/sessions' && route.path.startsWith('/sessions/')) return true
  if (item.to === '/archive' && route.path.startsWith('/archive')) return true
  if (item.to === '/capture' && route.path.startsWith('/capture')) return true
  if (item.to === '/courses' && route.path.startsWith('/courses')) return true
  if (item.to === '/student' && route.path.startsWith('/student')) return true
  if (item.to === '/teacher' && route.path.startsWith('/teacher')) return true
  if (item.to === '/admin' && route.path.startsWith('/admin')) return true
  return false
}

// Recursively check if any descendant of a category is active
function getActiveCategoryKey(items, parentKey = null) {
  for (const item of items) {
    if (item.children && item.children.length > 0) {
      const foundInChildren = getActiveCategoryKey(item.children, item.key)
      if (foundInChildren) {
        return item.key
      }
    } else if (isItemActive(item)) {
      return parentKey
    }
  }
  return null
}

// Check if a category (or any descendant) is active
function isCategoryActive(item) {
  if (!item.children || item.children.length === 0) {
    return isItemActive(item)
  }
  return item.children.some(child => isCategoryActive(child))
}

// Toggle category expansion (accordion: only one open at a time)
function toggleCategory(categoryKey) {
  if (expandedCategories.value.has(categoryKey)) {
    expandedCategories.value.delete(categoryKey)
  } else {
    expandedCategories.value.clear()
    expandedCategories.value.add(categoryKey)
  }
}

// Handle leaf item click (route link or action)
function handleLeafItem(item) {
  if (item.action === 'notifications') {
    emit('toggle-notifications')
    closeMobile()
  }
  closeMobile()
}

function onLogout() {
  closeMobile()
  emit('logout')
}

// Auto-expand the category containing the active route on mount and route change
function updateActiveCategory() {
  const key = getActiveCategoryKey(menuItems.value)
  activeCategoryKey.value = key
  if (key && !expandedCategories.value.has(key)) {
    expandedCategories.value.add(key)
  }
}

onMounted(updateActiveCategory)

watch(
  () => route.fullPath,
  () => {
    updateActiveCategory()
    mobileOpen.value = false
  }
)

// Provide expandedCategories for recursive component
import { provide } from 'vue'
provide('expandedCategories', expandedCategories)
provide('collapsed', collapsed)
provide('unreadCount', computed(() => props.unreadCount))
provide('emitLeafClick', handleLeafItem)
provide('isItemActive', isItemActive)
provide('isCategoryActive', isCategoryActive)
</script>

<template>
  <!-- Mobile backdrop -->
  <div
    v-if="mobileOpen"
    class="sb-backdrop"
    @click="closeMobile"
    aria-hidden="true"
  />

  <!-- Mobile drawer toggle -->
  <button
    type="button"
    class="sb-mobile-toggle"
    @click="mobileOpen = !mobileOpen"
    :aria-expanded="mobileOpen"
    aria-label="Toggle navigation"
  >
    <X v-if="mobileOpen" :size="18" aria-hidden="true" />
    <Menu v-else :size="18" aria-hidden="true" />
    <span>{{ mobileOpen ? 'Close' : 'Menu' }}</span>
  </button>

  <!-- Sidebar -->
  <aside
    class="sb-sidebar"
    :class="{ 'sb-sidebar--collapsed': collapsed, 'sb-sidebar--open': mobileOpen }"
    aria-label="Primary navigation"
  >
    <!-- Brand + Desktop Collapse Toggle -->
    <div class="sb-header">
      <div class="sb-brand">
        <div class="sb-brand-icon" aria-hidden="true">
          <Monitor :size="20" />
        </div>
        <div v-show="!collapsed" class="sb-brand-text">
          <div class="sb-brand-name">SmartBoard</div>
          <div class="sb-brand-sub">Retrofit System</div>
        </div>
      </div>

      <button
        type="button"
        class="sb-collapse-btn"
        @click="toggleCollapse"
        :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        :title="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
      >
        <PanelLeftOpen v-if="collapsed" :size="18" aria-hidden="true" />
        <PanelLeftClose v-else :size="18" aria-hidden="true" />
      </button>
    </div>

    <!-- Role-based navigation items -->
    <nav class="sb-nav">
      <MenuCategory
        v-for="item in menuItems"
        :key="item.key"
        :item="item"
      />
    </nav>

    <!-- Footer: User Profile & Separated Logout -->
    <div v-if="isAuthenticated" class="sb-footer">
      <div class="sb-user" :title="collapsed ? `${displayName} (${roleLabel})` : undefined">
        <span class="sb-avatar" aria-hidden="true">{{ userInitial }}</span>
        <div v-show="!collapsed" class="sb-user-meta">
          <div class="sb-user-name">{{ displayName }}</div>
          <div v-if="roleLabel" class="sb-user-role">{{ roleLabel }}</div>
        </div>
      </div>

      <div class="sb-logout-wrap">
        <button
          type="button"
          class="sb-item sb-item--logout"
          :disabled="loading"
          :title="collapsed ? 'Logout' : undefined"
          @click="onLogout"
        >
          <LogOut :size="18" class="sb-item-icon" aria-hidden="true" />
          <span v-show="!collapsed" class="sb-item-label">{{ loading ? 'Signing out…' : 'Logout' }}</span>
        </button>
        <p v-if="authError && !collapsed" class="sb-error" role="alert">{{ authError }}</p>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sb-sidebar {
  width: 260px;
  flex-shrink: 0;
  background: #ffffff;
  border-right: 1px solid #e2e8f0;
  padding: 1rem .75rem;
  display: flex;
  flex-direction: column;
  gap: .75rem;
  position: sticky;
  top: 0;
  height: 100vh;
  height: 100dvh;
  overflow-y: auto;
  overflow-x: hidden;
  transition: width .2s ease, transform .25s ease;
  z-index: 30;
}

.sb-sidebar--collapsed {
  width: 72px;
  padding: 1rem .5rem;
}

/* Header / Brand */
.sb-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .5rem;
  padding: .25rem .25rem .875rem;
  border-bottom: 1px solid #e2e8f0;
}

.sb-sidebar--collapsed .sb-header {
  flex-direction: column;
  gap: .625rem;
  padding-bottom: .75rem;
}

.sb-brand {
  display: flex;
  align-items: center;
  gap: .625rem;
  min-width: 0;
}

.sb-brand-icon {
  width: 36px;
  height: 36px;
  border-radius: .5rem;
  background: #1e3a8a;
  color: #ffffff;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.sb-brand-text {
  min-width: 0;
}

.sb-brand-name {
  font-size: 1rem;
  font-weight: 700;
  color: #1e3a8a;
  letter-spacing: -.02em;
  line-height: 1.2;
  white-space: nowrap;
}

.sb-brand-sub {
  font-size: .7rem;
  color: #64748b;
  line-height: 1.2;
  white-space: nowrap;
}

.sb-collapse-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: .375rem;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  color: #1e3a8a;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
  transition: background .15s, border-color .15s;
}

.sb-collapse-btn:hover {
  background: #f1f5f9;
  border-color: #cbd5e1;
}

/* Navigation list */
.sb-nav {
  display: flex;
  flex-direction: column;
  gap: .25rem;
  flex: 1;
}

/* Base item styles */
.sb-item {
  display: flex;
  align-items: center;
  gap: .75rem;
  width: 100%;
  min-height: 40px;
  padding: .5rem .75rem;
  border-radius: .5rem;
  border: none;
  background: transparent;
  color: #1e3a8a;
  font-family: inherit;
  font-size: .875rem;
  font-weight: 500;
  line-height: 1.25;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
  transition: background .15s ease, color .15s ease;
}

.sb-sidebar--collapsed .sb-item {
  justify-content: center;
  padding: .5rem;
}

.sb-item:hover:not(:disabled):not(.sb-item--active) {
  background: #eff6ff;
  color: #1e3a8a;
  text-decoration: none;
}

.sb-item--active,
.sb-item--active:hover {
  background: #1e3a8a;
  color: #ffffff;
  font-weight: 600;
  text-decoration: none;
}

.sb-item--disabled {
  opacity: .45;
  cursor: not-allowed;
}

.sb-item-icon {
  flex-shrink: 0;
  display: block;
}

.sb-item-label {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sb-icon-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.sb-dot {
  position: absolute;
  top: -2px;
  right: -2px;
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #dc2626;
  border: 1.5px solid #ffffff;
}

.sb-badge {
  margin-left: auto;
  padding: .1rem .45rem;
  border-radius: 999px;
  background: #dc2626;
  color: #ffffff;
  font-size: .6875rem;
  font-weight: 700;
  line-height: 1.3;
  flex-shrink: 0;
}

/* Category header (expandable) */
.sb-category {
  width: 100%;
}

.sb-category-header {
  display: flex;
  align-items: center;
  gap: .75rem;
  width: 100%;
  min-height: 40px;
  padding: .5rem .75rem;
  border-radius: .5rem;
  border: none;
  background: transparent;
  color: #1e3a8a;
  font-family: inherit;
  font-size: .875rem;
  font-weight: 500;
  line-height: 1.25;
  text-align: left;
  cursor: pointer;
  transition: background .15s ease, color .15s ease;
}

.sb-category-header:hover:not(:disabled) {
  background: #eff6ff;
  color: #1e3a8a;
}

.sb-category-header--active {
  background: #1e3a8a;
  color: #ffffff;
  font-weight: 600;
}

.sb-sidebar--collapsed .sb-category-header {
  justify-content: center;
  padding: .5rem;
}

.sb-category-chevron {
  margin-left: auto;
  flex-shrink: 0;
  transition: transform .2s ease;
}

.sb-category-chevron--expanded {
  transform: rotate(90deg);
}

.sb-category-children {
  overflow: hidden;
  transition: max-height .25s ease, opacity .2s ease;
}

.sb-category-children--collapsed {
  max-height: 0;
  opacity: 0;
  padding: 0;
}

.sb-category-children--expanded {
  max-height: 500px; /* enough for all children */
  opacity: 1;
}

.sb-category-children-inner {
  display: flex;
  flex-direction: column;
  gap: .125rem;
  padding-left: 2.5rem; /* indent for nested items */
}

.sb-sidebar--collapsed .sb-category-children-inner {
  padding-left: 0;
}

/* Footer: User profile + Separated Logout */
.sb-footer {
  margin-top: auto;
  padding-top: .75rem;
  border-top: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: .5rem;
}

.sb-user {
  display: flex;
  align-items: center;
  gap: .625rem;
  padding: .375rem .5rem;
  min-width: 0;
}

.sb-sidebar--collapsed .sb-user {
  justify-content: center;
  padding: .375rem 0;
}

.sb-avatar {
  width: 32px;
  height: 32px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1e3a8a;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: .8125rem;
  font-weight: 700;
  flex-shrink: 0;
}

.sb-user-meta {
  min-width: 0;
  flex: 1;
}

.sb-user-name {
  font-size: .84rem;
  font-weight: 600;
  color: #172b4d;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.25;
}

.sb-user-role {
  font-size: .72rem;
  font-weight: 500;
  color: #64748b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.25;
}

.sb-logout-wrap {
  padding-top: .375rem;
  border-top: 1px solid #f1f5f9;
}

.sb-item--logout {
  color: #1e3a8a;
}

.sb-item--logout:hover:not(:disabled) {
  background: #fef2f2;
  color: #9b1c1c;
}

.sb-error {
  margin: .25rem .5rem 0;
  font-size: .75rem;
  color: #9b1c1c;
}

/* Mobile drawer controls */
.sb-mobile-toggle {
  display: none;
  position: fixed;
  top: .875rem;
  left: .875rem;
  z-index: 40;
  background: #ffffff;
  color: #1e3a8a;
  border: 1px solid #cbd5e1;
  padding: .45rem .75rem;
  border-radius: .5rem;
  cursor: pointer;
  align-items: center;
  gap: .4rem;
  font-size: .875rem;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(23, 43, 77, 0.08);
}

.sb-backdrop {
  display: none;
}

@media (max-width: 768px) {
  .sb-mobile-toggle {
    display: inline-flex;
  }
  .sb-collapse-btn {
    display: none;
  }
  .sb-sidebar,
  .sb-sidebar--collapsed {
    position: fixed;
    top: 0;
    left: 0;
    width: 260px;
    height: 100vh;
    height: 100dvh;
    padding: 4rem .75rem 1rem;
    transform: translateX(-100%);
    box-shadow: 0 24px 64px rgba(23, 43, 77, 0.15);
  }
  .sb-sidebar--open {
    transform: translateX(0);
  }
  .sb-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(23, 43, 77, 0.45);
    z-index: 25;
  }
}
</style>

<!-- Recursive MenuCategory Component -->
<script>
import { h, inject, computed } from 'vue'
import { ChevronRight } from 'lucide-vue-next'

export default {
  name: 'MenuCategory',
  props: {
    item: { type: Object, required: true },
  },
  setup(props) {
    const expandedCategories = inject('expandedCategories')
    const collapsed = inject('collapsed')
    const unreadCount = inject('unreadCount')
    const emitLeafClick = inject('emitLeafClick')
    const isItemActive = inject('isItemActive')
    const isCategoryActive = inject('isCategoryActive')

    const isExpanded = computed(() => expandedCategories.value.has(props.item.key))
    const active = computed(() => isCategoryActive(props.item))

    function renderItem(item) {
      const hasChildren = item.children && item.children.length > 0
      const itemActive = hasChildren ? active.value : isItemActive(item)

      if (hasChildren) {
        // Category with children
        return h('div', { class: 'sb-category' }, [
          h(
            'button',
            {
              type: 'button',
              class: ['sb-category-header', itemActive && 'sb-category-header--active'],
              onClick: () => {
                if (expandedCategories.value.has(item.key)) {
                  expandedCategories.value.delete(item.key)
                } else {
                  expandedCategories.value.clear()
                  expandedCategories.value.add(item.key)
                }
              },
              'aria-expanded': isExpanded.value,
              title: collapsed.value ? item.label : undefined,
            },
            [
              h(item.icon, { size: 18, class: 'sb-item-icon', 'aria-hidden': 'true' }),
              h('span', { class: 'sb-item-label', style: { display: collapsed.value ? 'none' : 'block' } }, item.label),
              h(ChevronRight, {
                size: 16,
                class: ['sb-category-chevron', isExpanded.value && 'sb-category-chevron--expanded'],
                'aria-hidden': 'true',
              }),
            ]
          ),
          h(
            'div',
            {
              class: [
                'sb-category-children',
                isExpanded.value ? 'sb-category-children--expanded' : 'sb-category-children--collapsed',
              ],
            },
            [
              h('div', { class: 'sb-category-children-inner' }, item.children.map(renderItem)),
            ]
          ),
        ])
      } else {
        // Leaf item (link, action, or disabled)
        if (item.to) {
          return h(
            'router-link',
            {
              to: item.to,
              class: ['sb-item', itemActive && 'sb-item--active'],
              title: collapsed.value ? item.label : undefined,
              onClick: () => emitLeafClick(item),
            },
            [
              h(item.icon, { size: 18, class: 'sb-item-icon', 'aria-hidden': 'true' }),
              h('span', { class: 'sb-item-label', style: { display: collapsed.value ? 'none' : 'block' } }, item.label),
            ]
          )
        } else if (item.action) {
          return h(
            'button',
            {
              type: 'button',
              class: 'sb-item sb-item--btn',
              title: collapsed.value ? item.label : undefined,
              'aria-label': item.action === 'notifications' ? `Notifications (${unreadCount.value} unread)` : item.label,
              onClick: () => emitLeafClick(item),
            },
            [
              h('span', { class: 'sb-icon-wrap' }, [
                h(item.icon, { size: 18, class: 'sb-item-icon', 'aria-hidden': 'true' }),
                collapsed.value && item.action === 'notifications' && unreadCount.value > 0
                  ? h('span', { class: 'sb-dot' })
                  : null,
              ]),
              h('span', { class: 'sb-item-label', style: { display: collapsed.value ? 'none' : 'block' } }, item.label),
              !collapsed.value && item.action === 'notifications' && unreadCount.value > 0
                ? h('span', { class: 'sb-badge' }, unreadCount.value)
                : null,
            ]
          )
        } else {
          return h(
            'button',
            {
              type: 'button',
              class: 'sb-item sb-item--disabled',
              disabled: true,
              'aria-disabled': 'true',
              title: `${item.label} (route not yet available)`,
            },
            [
              h(item.icon, { size: 18, class: 'sb-item-icon', 'aria-hidden': 'true' }),
              h('span', { class: 'sb-item-label', style: { display: collapsed.value ? 'none' : 'block' } }, item.label),
            ]
          )
        }
      }
    }

    return () => renderItem(props.item)
  },
}
</script>