<!-- Keep navigation mounted while the router swaps the setup and report views. -->
<script setup lang="ts">
import { t } from '../lib/i18n'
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

const elementLocale = computed(() => ({'zh-Hans': simplifiedChinese,'zh-Hant': traditionalChinese,en})[locale.value])
</script>
<template><el-config-provider :locale="elementLocale">
  <div class="shell"><aside><div class="brand">TRI<span>GUARD</span></div><p>{{ t('Multi-agent security research') }}</p>
  <label>{{ t('Interface language') }} <select v-model="locale" aria-label="Language"><option value="zh-Hans">简体中文</option><option value="zh-Hant">繁體中文</option><option value="en">English</option></select></label><nav><RouterLink to="/tasks">{{ t('Experiment setup') }}</RouterLink></nav>
  <div class="layers"><p>{{ t('Three protection layers') }}</p><div>{{ t('01 · Communication') }}</div><div>{{ t('02 · Authorization') }}</div><div>{{ t('03 · Isolation') }}</div></div>
  <small>{{ t('M1 · Local prototype') }}</small></aside><main><RouterView /></main></div>
</el-config-provider></template>
