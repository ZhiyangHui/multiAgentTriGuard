<!-- Expose the language action by name and keep each language readable in its own script. -->
<script setup lang="ts">
import { nextTick, onMounted, onBeforeUnmount, ref, useId } from 'vue'
import { languages, languageTag, locale, t, type Locale } from '../lib/i18n'

const panelId = useId()
const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const open = ref(false)

// On open, focus the current language. Tab can then leave the disclosure naturally.
async function toggle() {
  open.value = !open.value
  if (open.value) {
    await nextTick()
    root.value?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
  }
}

// Selecting a language or pressing Escape returns focus to the same visible control.
function closeAndFocus() {
  open.value = false
  trigger.value?.focus()
}

// The shared locale updates the current view and persists the preference across routes.
function selectLanguage(value: Locale) {
  locale.value = value
  closeAndFocus()
}

// Arrow keys move between the choices without changing the language until activation.
function moveFocus(event: KeyboardEvent) {
  const choices = Array.from(
    root.value?.querySelectorAll<HTMLButtonElement>('.language-choice') ?? [],
  )
  const current = choices.indexOf(event.target as HTMLButtonElement)
  if (current < 0) {
    return
  }

  let next = current
  switch (event.key) {
    case 'ArrowDown':
      next = (current + 1) % choices.length
      break
    case 'ArrowUp':
      next = (current + choices.length - 1) % choices.length
      break
    case 'Home':
      next = 0
      break
    case 'End':
      next = choices.length - 1
      break
    default:
      return
  }

  event.preventDefault()
  choices[next]?.focus()
}

// Closing on an outside click or tab should leave focus at the user's new destination.
function dismissOutside(event: Event) {
  if (event.target instanceof Node && !root.value?.contains(event.target)) {
    open.value = false
  }
}

onMounted(() => {
  document.addEventListener('pointerdown', dismissOutside)
  document.addEventListener('focusin', dismissOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', dismissOutside)
  document.removeEventListener('focusin', dismissOutside)
})
</script>

<template>
  <div
    ref="root"
    class="language-menu"
    @keydown.esc="open && closeAndFocus()"
  >
    <button
      ref="trigger"
      class="language-trigger"
      type="button"
      :aria-expanded="open"
      :aria-controls="panelId"
      @click="toggle"
      @keydown.down.prevent="!open && toggle()"
    >
      <span
        class="globe"
        aria-hidden="true"
      ></span>
      <span>{{ t('Change language') }}</span>
      <strong :lang="languageTag">{{ languages[locale].nativeName }}</strong>
      <span
        class="chevron"
        aria-hidden="true"
      ></span>
    </button>

    <div
      v-show="open"
      :id="panelId"
      class="language-panel"
      role="group"
      :aria-label="t('Interface language')"
      @keydown="moveFocus"
    >
      <button
        v-for="(language, name) in languages"
        :key="name"
        class="language-choice"
        type="button"
        :aria-pressed="locale === name"
        :lang="language.tag"
        @click="selectLanguage(name)"
      >
        <span>
          {{ language.nativeName }}
          <small v-if="name !== 'English'" lang="en">{{ name }}</small>
        </span>
        <span
          v-if="locale === name"
          aria-hidden="true"
        >
          ✓
        </span>
      </button>
    </div>
  </div>
</template>
