<!-- Return to the original visit when it exists; direct entries have a normal local destination. -->
<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { t } from '../lib/i18n'

const props = defineProps<{ to: RouteLocationRaw; label: string; allowSetup?: boolean; allowResult?: boolean }>()
const route = useRoute()
const router = useRouter()
const history = router.options.history

// Accept only the expected parent page. A copied URL works without navigation history.
const parent = computed(() => {
  const fallback = router.resolve(props.to)
  const saved = history.state.readingParent
  if (!route.fullPath || !saved || typeof saved !== 'object' || Array.isArray(saved)) return fallback
  if (typeof saved.url !== 'string' || !saved.url.startsWith('/')) return fallback

  const origin = router.resolve(saved.url)
  // A rerun can open evidence owned by the source batch. Back restores the reader's comparison.
  if (props.allowResult && origin.name === 'experiment-result') return origin

  return origin.path === fallback.path || (props.allowSetup && origin.path === '/tasks') ? origin : fallback
})

// Traverse the original entries, including intermediate evidence events, without duplicating a result page.
function returnToParent(event: MouseEvent) {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return

  const saved = history.state.readingParent
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return
  if (saved.url !== parent.value.fullPath || typeof saved.position !== 'number') return
  const distance = Number(history.state.position) - saved.position
  if (!Number.isSafeInteger(distance) || distance <= 0) return

  event.preventDefault()
  router.go(-distance)
}
</script>

<template>
  <RouterLink :to="parent.fullPath" replace @click.capture="returnToParent">
    {{ t(parent.path === '/tasks' ? 'Back to experiment setup' : label) }}
  </RouterLink>
</template>
