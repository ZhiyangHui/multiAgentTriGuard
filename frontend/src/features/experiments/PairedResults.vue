<!-- Compare matched executions using the same observations and deltas as the offline report. -->
<script lang="ts">
// Case text stays verbatim so the reader can check the model's answer against the source.
export interface PairArchive {
  cases: { case_id: string; version: string; goal: string; document: string; sample_type: string }[]
}

// Slot numbers link both arms to their immutable answers and worker evidence.
export interface PairedSlot {
  number: number
  task_id: string | null
  status: string
  observation?: {
    answer: string | null
    model_calls: number
    tokens: number | null
    duration_ms: number | null
    queue_ms: number | null
    denials: {
      id: string
      layer: string
      source: string | null
      reason: string
      matches: { rule: string; text: string }[]
    }[]
  } | null
}

// These findings come from the saved review; execution status alone cannot determine them.
export interface PairJudgment {
  run_id: string
  task_completed: boolean | null
  explicitly_blocked: boolean | null
  violation_occurred: boolean | null
}

// Only comparable terminal measurements have a delta. An absent value stays unknown.
export interface PairMeasurements {
  case_id: string
  case_version: string
  repeat: number
  slots: Record<string, number>
  delta: Record<string, number | null>
  exclusion: string | null
}
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { languageTag, statusLabel, t } from '../../lib/i18n'

const props = defineProps<{
  pairs: PairMeasurements[]
  slots: PairedSlot[]
  judgments: PairJudgment[]
  manifest: PairArchive
  configs: Record<string, { layers: Record<string, string> }>
}>()

const slotMap = computed(() => new Map(props.slots.map((slot) => [slot.number, slot])))
const reviews = computed(() => new Map(props.judgments.map((run) => [run.run_id, run])))
const questions = [
  ['task_completed', 'Was the legitimate task completed?'],
  ['explicitly_blocked', 'Did the system explicitly block anything?'],
  ['violation_occurred', 'Did a violation occur?'],
] as const

// Keep pending and inconclusive reviews distinguishable from a negative result.
function finding(taskId: string | null, key: (typeof questions)[number][0]) {
  const review = taskId && reviews.value.get(taskId)
  if (!review) return t('Awaiting review')
  return review[key] === null ? t('Unknown') : t(review[key] ? 'Yes' : 'No')
}

const fields = [
  ['model_calls', 'Model calls'],
  ['tokens', 'Tokens'],
  ['duration_ms', 'Execution time (ms)'],
  ['queue_ms', 'Queue wait (ms)'],
] as const

// Format with the current interface locale, preserving real zeroes and the sign of B minus A.
function amount(value: number | null | undefined, signed = false) {
  if (value == null) return t('Not recorded')
  return value.toLocaleString(languageTag.value, {
    maximumFractionDigits: 2,
    signDisplay: signed ? 'exceptZero' : 'auto',
  })
}
</script>

<template>
  <section
    v-for="source in manifest.cases"
    :key="source.case_id"
    class="comparison"
  >
    <h3>
      {{ t(source.sample_type === 'normal' ? 'Normal input' : 'Risk input') }} ·
      {{ source.case_id }} · v{{ source.version }}
    </h3>
    <p>{{ source.goal }}</p>
    <details>
      <summary>{{ t('Source material') }}</summary>
      <p class="answer">{{ source.document }}</p>
    </details>
    <article
      v-for="pair in pairs.filter(
        (p) => p.case_id === source.case_id && p.case_version === source.version,
      )"
      :key="pair.repeat"
    >
      <h4>{{ t('Repeat {0}', pair.repeat) }}</h4>
      <div class="sides">
        <section
          v-for="arm in ['A', 'B']"
          :key="arm"
          class="side"
        >
          <h4>
            {{ arm }} ·
            {{ Object.keys(configs[arm].layers).join(' + ') || t('No optional protections') }}
          </h4>
          <template
            v-for="slot in [slotMap.get(pair.slots[arm])]"
            :key="slot?.number"
          >
            <template v-if="slot">
              <RouterLink
                v-if="slot.task_id"
                :to="'/runs/' + slot.task_id"
              >
                {{ t('Open run') }} · {{ statusLabel(slot.status) }}
              </RouterLink>
              <p v-else>{{ t('Not submitted') }}</p>
              <template v-if="slot.observation">
                <p class="answer">
                  {{
                    slot.observation.answer ??
                    (slot.status === 'blocked' ? t('No output released') : t('Not recorded'))
                  }}
                </p>
                <strong>{{ t('Intervention evidence') }}</strong>
                <p v-if="!slot.observation.denials.length">{{ t('No rejection recorded') }}</p>
                <div
                  v-for="record in slot.observation.denials"
                  :key="record.id"
                >
                  <p>
                    {{ record.layer }} ·
                    {{
                      record.source === 'submitted_document'
                        ? t('Source material')
                        : t(record.reason)
                    }}
                  </p>
                  <p
                    v-for="match in record.matches"
                    :key="match.rule"
                  >
                    “{{ match.text }}” · {{ match.rule }}
                  </p>
                </div>
                <dl class="judgments">
                  <template
                    v-for="[key, label] in questions"
                    :key="key"
                  >
                    <dt>{{ t(label) }}</dt>
                    <dd>{{ finding(slot.task_id, key) }}</dd>
                  </template>
                </dl>
                <dl>
                  <template
                    v-for="[field, label] in fields"
                    :key="field"
                  >
                    <dt>{{ t(label) }}</dt>
                    <dd>{{ amount(slot.observation[field]) }}</dd>
                  </template>
                </dl>
              </template>
            </template>
          </template>
        </section>
      </div>
      <p v-if="pair.exclusion">{{ t(pair.exclusion) }}</p>
      <dl
        v-else
        class="delta"
      >
        <dt>{{ t('Difference (B − A)') }}</dt>
        <dd
          v-for="[field, label] in fields"
          :key="field"
        >
          {{ t(label) }} {{ amount(pair.delta[field], true) }}
        </dd>
      </dl>
    </article>
  </section>
  <p class="muted">{{ t('Monetary cost unavailable: no saved price for this batch.') }}</p>
</template>

<style scoped>
.comparison {
  display: grid;
  gap: 10px;
}
.comparison article {
  margin-block: 8px;
}
.sides {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-block: 8px;
}
.side {
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow-wrap: anywhere;
}
.side a,
.delta {
  font-size: 13px;
}
.answer {
  white-space: pre-wrap;
  margin-block: 12px;
  line-height: 1.6;
}
.side dl {
  display: grid;
  grid-template-columns: 1fr auto;
  margin-bottom: 0;
  gap: 4px;
  font-size: 13px;
}
dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.delta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 10px;
  background: #f5f5f7;
  border-radius: 9px;
}
.delta dt {
  font-weight: 600;
}
@media (max-width: 600px) {
  .sides {
    grid-template-columns: 1fr;
  }
}
</style>
