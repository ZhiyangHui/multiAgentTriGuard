<!-- Display the saved search separately from verified reads and final answer citations. -->
<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import type { PassageSearch } from '../../types/evaluation'

defineProps<{ search: PassageSearch }>()
</script>

<template>
  <details class="search-details" v-reading="'agent-search'">
    <summary>{{ t('What did the agent search for?') }}</summary>
    <dl>
      <dt>{{ t('Search terms') }}</dt>
      <dd v-for="query in search.queries" :key="query">{{ query }}</dd>

      <dt>{{ t('Matching passages') }}</dt>
      <dd v-if="search.matches === null">{{ t('Search result not recorded') }}</dd>
      <dd v-else-if="!search.matches.length">{{ t('No passages matched') }}</dd>
      <dd v-for="match in search.matches" :key="match.title + ':' + match.chunk_number">
        {{ t(match.title) }} · {{ t('Passage {0}', match.chunk_number) }}
      </dd>
    </dl>
  </details>
</template>

<style scoped>
.search-details {
  margin-block: 1rem;
  padding: 0.9rem 1.2rem;
  border: 1px solid #d9dce2;
  border-radius: 1rem;
  background: white;
}

summary {
  font-weight: 600;
  cursor: pointer;
}

dl { margin: 0.8rem 0 0; }

dt {
  margin-top: 0.8rem;
  color: #505660;
  font-size: 0.9rem;
}

dd {
  margin: 0.25rem 0 0;
  overflow-wrap: anywhere;
}
</style>
