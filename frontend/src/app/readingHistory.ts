// Remember reading controls per browser history entry while live report components can unmount.
import { computed, shallowReactive, shallowRef, type ObjectDirective, type ShallowRef } from 'vue'
import { useRouter, type Router } from 'vue-router'

// Only navigation metadata lives in browser history. The tab holds the actual reading state in memory.
interface ReadingVisit {
  values: Map<string, string | number | boolean>
  scroll: number
  link?: { href: string; scope: string | undefined; index: number }
}

// Each router has its own active visit, including independent routers used by tests.
function newVisit(previous?: ReadingVisit): ReadingVisit {
  const values = new Map<string, string | number | boolean>()
  // Following a timeline event keeps the selected tab and layer, but the event opens its own evidence.
  for (const key of ['record-tab', 'record-layer']) {
    const choice = previous?.values.get(key)
    if (choice !== undefined) values.set(key, choice)
  }
  return { values: shallowReactive(values), scroll: 0 }
}

const activeVisits = new WeakMap<Router, ShallowRef<ReadingVisit | undefined>>()

// Deep-link defaults apply only when this visit has no explicit reading choice yet.
export function hasReadingValue(router: Router, key: string) {
  return activeVisits.get(router)?.value?.values.has(key) ?? false
}

// Keep a normal component ref in isolated views. The application ties the same control to a visit.
export function useReadingValue<T extends string | boolean | number>(key: string, fallback: T) {
  const active = activeVisits.get(useRouter())
  const local = shallowRef<T>(fallback)

  return computed<T>({
    get: () => (active?.value?.values.get(key) as T | undefined) ?? local.value,
    set(value) {
      if (active?.value) active.value.values.set(key, value)
      else local.value = value
    },
  })
}

// Use stable semantic keys for repeated disclosures. Native details keep their original defaults on first open.
export const vReading: ObjectDirective<HTMLDetailsElement, string> = {
  mounted(element, binding) {
    const router = binding.instance?.$router
    const active = router && activeVisits.get(router)
    element.dataset.readingKey = binding.value
    const key = 'open:' + binding.value
    const saved = active?.value?.values.get(key)
    if (typeof saved === 'boolean') element.open = saved
  },
  updated(element, binding) {
    element.dataset.readingKey = binding.value
  },
}

// Some URLs occur in several tables. Match the disclosure and the occurrence within that disclosure.
function matchingLinks(href: string, scope?: string) {
  return Array.from(document.querySelectorAll<HTMLAnchorElement>('main a[href]')).filter(link =>
    link.getAttribute('href') === href && link.closest<HTMLElement>('[data-reading-key]')?.dataset.readingKey === scope,
  )
}

// Wait for freshly fetched rows before restoring focus or scroll. User input always takes precedence.
function restorePosition(visit: ReadingVisit) {
  const main = document.querySelector('main')
  if (!main) return () => {}

  const controller = new AbortController()
  let frame = 0
  const observer = new ResizeObserver(schedule)
  const changes = new MutationObserver(schedule)
  const restoredDetails = new WeakSet<HTMLDetailsElement>()
  const deadline = window.setTimeout(stop, 15_000)

  // A removed record or failed read must not keep observing the report indefinitely.
  function stop() {
    window.clearTimeout(deadline)
    cancelAnimationFrame(frame)
    observer.disconnect()
    changes.disconnect()
    controller.abort()
  }

  // Read layout only after Vue has attached the latest asynchronous report section.
  function restore() {
    // Event links can reuse the mounted record view when only its query string changes.
    for (const detail of Array.from(main!.querySelectorAll<HTMLDetailsElement>('details[data-reading-key]'))) {
      if (restoredDetails.has(detail)) continue
      restoredDetails.add(detail)
      const open = visit.values.get('open:' + detail.dataset.readingKey)
      if (typeof open === 'boolean') detail.open = open
    }

    const target = visit.link
    const link = target && matchingLinks(target.href, target.scope)[target.index]
    if (link?.getClientRects().length) {
      window.scrollTo(0, visit.scroll)
      link.focus({ preventScroll: true })
      link.scrollIntoView({ block: 'nearest' })
      stop()
      return
    }

    window.scrollTo(0, visit.scroll)
    if (!target && Math.abs(window.scrollY - visit.scroll) < 2) stop()
  }

  // A report can append many rows at once. Restore at most once per frame.
  function schedule() {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(restore)
  }

  observer.observe(main)
  changes.observe(main, { childList: true, subtree: true, attributes: true, attributeFilter: ['open'] })
  for (const event of ['pointerdown', 'wheel', 'keydown', 'touchstart']) {
    window.addEventListener(event, stop, { capture: true, passive: true, signal: controller.signal })
  }
  schedule()
  return stop
}

// Install once before the initial navigation. Pushing a fresh visit never inherits another experiment's state.
export function installReadingHistory(router: Router) {
  const history = router.options.history
  const visits = new Map<string, ReadingVisit>()
  const active = shallowRef<ReadingVisit>()
  activeVisits.set(router, active)
  let activeId = ''
  let previousPosition = Number(history.state.position)
  let previousParent = history.state.readingParent
  let clicked: HTMLAnchorElement | null = null
  let stopRestoring = () => {}

  // Safari can follow a pointer-activated link without first giving it keyboard focus.
  document.addEventListener('click', event => {
    clicked = event.target instanceof Element ? event.target.closest('main a[href]') : null
  }, true)

  router.beforeResolve((to, from) => {
    stopRestoring()
    const current = active.value
    if (!current || to.fullPath === from.fullPath) return

    current.scroll = window.scrollY
    const anchor = clicked ?? (document.activeElement instanceof HTMLAnchorElement ? document.activeElement : null)
    clicked = null
    current.link = undefined
    if (anchor && anchor.closest('main') && anchor.getAttribute('href') === router.resolve(to).href) {
      const href = anchor.getAttribute('href')!
      const scope = anchor.closest<HTMLElement>('[data-reading-key]')?.dataset.readingKey
      current.link = { href, scope, index: matchingLinks(href, scope).indexOf(anchor) }
    }

    // Capture both open and closed sections, including unchanged native browser defaults.
    for (const detail of Array.from(document.querySelectorAll<HTMLDetailsElement>('main details[data-reading-key]'))) {
      current.values.set('open:' + detail.dataset.readingKey, detail.open)
    }
  })

  router.afterEach((to, from, failure) => {
    if (failure) return
    const state = history.state
    let id = typeof state.readingVisit === 'string' ? state.readingVisit : ''
    if (!id || (id === activeId && to.path !== from.path)) {
      id = crypto.randomUUID()
      const fromList = from.path === '/experiments' || from.path === '/tasks'
      const fromReport = from.name === 'experiment-result' && to.name === 'execution-record'
      const fromSetup = from.path === '/tasks' && to.path === '/experiments'
      const parent = (fromList && to.name === 'experiment-result') || fromReport || fromSetup
        ? { url: from.fullPath, position: previousPosition }
        : to.path === from.path ? previousParent : null
      history.replace(to.fullPath, { ...state, readingVisit: id, readingParent: parent })
    }
    if (id === activeId) return

    const saved = visits.get(id)
    const visit = saved ?? newVisit(to.path === from.path ? active.value : undefined)
    visits.delete(id)
    visits.set(id, visit)
    if (visits.size > 80) visits.delete(visits.keys().next().value!)

    activeId = id
    previousPosition = Number(history.state.position)
    previousParent = history.state.readingParent
    active.value = visit
    if (saved) stopRestoring = restorePosition(saved)
    else if (to.path !== from.path) window.scrollTo(0, 0)
  })
}
