<!-- Keep navigation mounted while the router swaps the setup and report views. -->
<script setup lang="ts">
import { t } from '../lib/i18n'
import LanguagePicker from '../components/LanguagePicker.vue'
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <div class="topbar-inner">
        <RouterLink
          class="brand"
          to="/tasks"
          :aria-label="'TriGuard · ' + t('Experiment setup')"
        >
          <span
            class="brand-symbol"
            aria-hidden="true"
          >
            <i></i>
            <i></i>
            <i></i>
          </span>
          TriGuard
        </RouterLink>
        <nav class="workspace-nav" :aria-label="t('Workspace navigation')">
          <RouterLink to="/tasks">{{ t('Experiment setup') }}</RouterLink>
          <RouterLink to="/experiments" :class="{ selected: $route.path.startsWith('/experiments/') }">
            {{ t('Experiment history') }}
          </RouterLink>
        </nav>

        <LanguagePicker />
      </div>
    </header>

    <main>
      <RouterView v-slot="{ Component, route }">
        <!-- Keep imported files and unfinished setup forms in this tab, while reports release their live connections. -->
        <KeepAlive include="TasksPage">
          <component :is="Component" :key="route.path" />
        </KeepAlive>
      </RouterView>
    </main>
  </div>
</template>
