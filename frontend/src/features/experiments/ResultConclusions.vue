<!-- Keep the verdict and its evidence link together, ahead of potentially long answers. -->
<script lang="ts">
// Each conclusion belongs to exactly one group of executions in the saved experiment.
export interface ResultConclusion {
  key: string
  label?: string
  verdict: string
  facts: string[]
  question?: string
  source?: string
  answer?: string
  answerLabel?: string
  measurements?: { label: string; value: string }[]
  records: { id: string; label: string; decision?: string | null }[]
}
</script>

<script setup lang="ts">
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'

defineProps<{ title?: string; items: ResultConclusion[] }>()
const recordLink = useRecordLink()

// Style common inline answer markup using escaped Vue text nodes, including file paths.
function answerParts(answer: string) {
  return answer.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/gu).map((part) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return { tag: 'strong', text: part.slice(2, -2) }
    }

    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return { tag: 'code', text: part.slice(1, -1) }
    }

    return { tag: 'span', text: part }
  })
}
</script>

<template>
  <section
    class="outcome-panel"
    :aria-label="t('Experiment results')"
  >
    <h2 v-if="title">{{ title }}</h2>

    <div class="outcome-grid">
      <article
        v-for="item in items"
        :key="item.key"
      >
        <header class="verdict-row">
          <div>
            <p
              v-if="item.label"
              class="section-label"
            >
              {{ item.label }}
            </p>
            <h3>{{ item.verdict }}</h3>
          </div>

          <RouterLink
            v-if="item.records.length === 1"
            class="record-action"
            :to="recordLink(item.records[0].id, item.records[0].decision)"
          >
            {{ t('View execution records') }}
            <span aria-hidden="true">→</span>
          </RouterLink>
          <details
            v-else-if="item.records.length"
            class="record-picker"
          >
            <summary class="record-action">
              {{ t('View execution records') }} ({{ item.records.length }})
              <span
                aria-hidden="true"
                class="disclosure"
              >
                ⌄
              </span>
            </summary>
            <ul>
              <li
                v-for="record in item.records"
                :key="record.id"
              >
                <RouterLink :to="recordLink(record.id, record.decision)">
                  {{ record.label }}
                </RouterLink>
              </li>
            </ul>
          </details>
        </header>

        <div
          v-if="item.facts.length"
          class="facts"
        >
          <p
            v-for="fact in item.facts"
            :key="fact"
          >
            {{ fact }}
          </p>
        </div>

        <slot name="assessment" />

        <section
          v-if="item.question || item.source"
          class="content-block"
        >
          <h4 v-if="item.question">{{ t('Task goal') }}</h4>
          <p
            v-if="item.question"
            class="verbatim"
          >
            {{ item.question }}
          </p>

          <details
            v-if="item.source"
            class="source"
          >
            <summary>{{ t('Source material') }}</summary>
            <p class="verbatim">{{ item.source }}</p>
          </details>
        </section>

        <section
          v-if="item.answer"
          class="content-block"
        >
          <h4>{{ item.answerLabel ?? t('Agent answer') }}</h4>
          <p class="verbatim answer">
            <component
              :is="part.tag"
              v-for="(part, index) in answerParts(item.answer)"
              :key="index"
              v-text="part.text"
            />
          </p>
        </section>

        <dl
          v-if="item.measurements?.length"
          class="measurements"
        >
          <div
            v-for="field in item.measurements"
            :key="field.label"
          >
            <dt>{{ field.label }}</dt>
            <dd>{{ field.value }}</dd>
          </div>
        </dl>

        <slot />
      </article>
    </div>
  </section>
</template>

<style scoped>
.outcome-panel {
  padding: clamp(18px, 3vw, 32px);
  border: 1px solid var(--line);
  border-radius: 20px;
  background: var(--surface);
  overflow-wrap: anywhere;
}

.outcome-panel h2 {
  margin-bottom: 20px;
  font-size: clamp(18px, 2vw, 23px);
}

.outcome-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  gap: 26px;
}

article {
  min-width: 0;
}

.verdict-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.verdict-row h3 {
  font-size: clamp(21px, 2.6vw, 28px);
  line-height: 1.3;
}

.section-label,
dt,
.facts {
  color: var(--secondary);
  font-size: 14px;
  line-height: 1.6;
}

.record-action {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  gap: 10px;
  padding: 8px 17px;
  border-radius: 12px;
  background: var(--blue);
  color: white;
  font-size: 15px;
  font-weight: 600;
  list-style: none;
}

.record-action:hover {
  background: #0056ae;
  text-decoration: none;
}

.record-action::-webkit-details-marker {
  display: none;
}

.record-picker[open] .disclosure {
  transform: rotate(180deg);
}

.record-picker ul {
  margin: 6px 0 0;
  padding: 4px 10px;
  border: 1px solid var(--line);
  border-radius: 12px;
  list-style: none;
}

.record-picker li a {
  display: flex;
  align-items: center;
  min-height: 44px;
}

.facts,
.content-block {
  margin-top: 14px;
}

.content-block {
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.content-block h4 {
  margin-bottom: 6px;
  font-size: 15px;
}

.verbatim {
  max-width: 78ch;
  white-space: pre-wrap;
  line-height: 1.65;
}

.source {
  margin-top: 8px;
  font-size: 14px;
}

.source summary {
  width: fit-content;
  color: var(--blue);
}

.source p {
  padding: 10px 0;
}

.answer code {
  font-size: 0.9em;
  background: #f4f4f6;
  border-radius: 4px;
  padding-inline: 3px;
}

.measurements {
  display: flex;
  flex-wrap: wrap;
  gap: 14px 32px;
  margin: 18px 0 0;
  padding: 14px 16px;
  border-radius: 12px;
  background: #f6f6f8;
}

.measurements dd {
  margin: 3px 0 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
</style>
