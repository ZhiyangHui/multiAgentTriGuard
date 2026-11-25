<!-- Keep navigation mounted while the router swaps the setup and report views. -->
<script setup lang="ts">
import { t } from '../lib/i18n'
import LanguagePicker from '../components/LanguagePicker.vue'
import { computed } from 'vue'
import en from 'element-plus/es/locale/lang/en'
import simplifiedChinese from 'element-plus/es/locale/lang/zh-cn'
import { locale } from '../lib/i18n'

// Localize the Element Plus controls in these screens by writing system.
const traditionalChinese = {
  name: 'zh-Hant',
  el: {
    ...en.el,
    dialog: { close: '關閉此對話框' },
    input: { characters: '{count} / {max} 個字元' },
    select: { loading: '載入中', noMatch: '無相符資料', noData: '無資料', placeholder: '請選擇' },
  },
}

const elementLocale = computed(() => ({ 'zh-Hans': simplifiedChinese, 'zh-Hant': traditionalChinese, en })[locale.value])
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
