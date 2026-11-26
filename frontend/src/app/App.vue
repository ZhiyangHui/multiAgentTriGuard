<!-- Keep navigation mounted while the router swaps the setup and report views. -->
<script setup lang="ts">
import { languageTag, t } from '../lib/i18n'
import LanguagePicker from '../components/LanguagePicker.vue'
import { computed } from 'vue'
import en from 'element-plus/es/locale/lang/en'

// The dialog supplies its own close button. Translate its accessible name with the page.
const elementLocale = computed(() => ({
  name: languageTag.value,
  el: { ...en.el, dialog: { close: t('Close this dialog') } },
}))
</script>

<template>
  <el-config-provider :locale="elementLocale">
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
          <span class="brand-context">{{ t('Multi-agent security research') }}</span>

          <LanguagePicker />
        </div>
      </header>

      <main><RouterView /></main>
    </div>
  </el-config-provider>
</template>
