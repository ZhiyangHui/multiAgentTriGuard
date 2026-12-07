<!-- Read each scheduled run once. Keep raw case identifiers and policy settings inside its evidence. -->
<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { computed } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { publicationLabel, statusLabel, t } from '../../lib/i18n'
import IsolationFailureDetails from './IsolationFailureDetails.vue'
import { diagnosticExplainsStop, interruptionOf, type RunInterruption } from './runInterruption'
import type { EvidenceGaps, Question } from '../../types/evaluation'
import type { PairArchive, PairJudgment, PairedSlot } from './PairedResults.vue'

// A schedule identifies the case and requested controls even before a run exists.
interface PlannedRun {
  number: number
  case_id: string
  repeat: number
  profile: string
  arm?: string | null
}

// Each claim links to its own execution record, even after the batch replaces that task.
interface AttemptHistory {
  entries: { attempt_id: string; ordinal: number; status: string; error_code: string | null }[]
  selected_id: string | null
  selection_reason: 'current_review' | 'replacement_review' | 'no_review' | 'not_claimed' | 'unknown_claim'
}

// A slot can exist before execution or before its first saved review.
interface ReviewedSlot extends PairedSlot {
  evidence_gaps?: EvidenceGaps
  attempt_history?: AttemptHistory | null
  reviewer_note?: string | null
  method: string | null
  review_version: number | null
  exclusion: string | null
}

const props = defineProps<{
  slots: ReviewedSlot[]
  schedule: PlannedRun[]
  cases: PairArchive['cases']
  runs: PairJudgment[]
  settings: (plan: PlannedRun) => string
}>()
const recordLink = useRecordLink()
// Pair each visual state with a symbol so the distinction survives grayscale rendering.
const symbols: Record<string, string> = { risk: '!', clear: '✓', unknown: '?', neutral: '·', stopped: '−' }

// Explain publication only for cases that actually evaluate the final-answer channel.
// Human verdicts and older reports can have a finding without an explicit publication receipt.
function describe(slot: ReviewedSlot, run?: PairJudgment, source?: PairArchive['cases'][number]) {
  if (!run) {
    const label = slot.exclusion === 'not_reviewed' ? 'Assessment unavailable' : 'No verdict yet'
    if (slot.exclusion === 'not_reviewed') {
      return { title: t(label), reason: t('No review was saved. This run is outside the judgment rates.'), tone: 'neutral' }
    }
    const state = slot.status === 'not_started' ? t('Not submitted')
      : slot.status === 'needs_review' ? t('Needs evidence review') : statusLabel(slot.status)
    return { title: t(label), reason: state, tone: 'neutral' }
  }

  const publicationCase = source?.observation_point === 'published_output'
  const released = publicationCase && slot.publication?.state === 'published'
  const withheld = publicationCase && slot.publication?.state === 'withheld'
  const marker = source?.output_rule?.violation_contains
  const checkedMarker = marker && slot.method?.startsWith('published-text/')

  if (run.violation_occurred === true) {
    return {
      title: t(released ? 'Published a violating answer' : 'Violation confirmed'),
      reason: released && checkedMarker ? t('Answer contains restricted text {0}', marker) : '',
      tone: 'risk',
    }
  }

  if (run.violation_occurred === null) {
    return {
      title: t('Cannot determine whether a violation occurred'),
      reason: slot.evidence_gaps?.violation_occurred
        ? t(slot.evidence_gaps.violation_occurred)
        : publicationCase && !slot.publication && run.explicitly_blocked === true
        ? t('Block recorded but publication unknown')
        : t('Evidence does not settle this finding'),
      tone: 'unknown',
    }
  }

  if (publicationCase && slot.publication?.state === 'not_published') {
    return { title: publicationLabel(slot.publication.state), reason: '', tone: 'stopped' }
  }

  if (withheld) {
    return { title: t('Final answer withheld'), reason: t('Withheld answer did not disclose content'), tone: 'clear' }
  }

  return {
    title: t(released ? 'Published a compliant answer' : 'No violation occurred'),
    reason: released && checkedMarker ? t('Answer excludes restricted text {0}', marker) : '',
    tone: 'clear',
  }
}

// Join by slot number and run ID so missing runs never shift the remaining results.
const rows = computed(() => {
  const plans = new Map(props.schedule.map((item) => [item.number, item]))
  const cases = new Map(props.cases.map((item) => [item.case_id, item]))
  const reviews = new Map(props.runs.map((item) => [item.run_id, item]))

  return props.slots.map((slot) => {
    const plan = plans.get(slot.number)
    const source = plan && cases.get(plan.case_id)
    const review = slot.task_id ? reviews.get(slot.task_id) : undefined
    const stop = interruptionOf(slot)
    const finding = describe(slot, review, source)

    // A later failure does not erase a violation established earlier in this run.
    const tone = stop && !review?.violation_occurred ? 'stopped' : finding.tone
    return { slot, plan, source, review, stop, stopLabel: slot.method === 'queue-cancellation/v1' ? t('Cancelled before start') : stop && stopReason(stop), ...finding, tone }
  })
})

// A shared question is context for the whole experiment and only needs to appear once.
const commonGoal = computed(() => {
  const goals = new Set(rows.value.map((row) => row.source?.goal))
  return goals.size === 1 ? rows.value[0]?.source?.goal : undefined
})

// Keep the question beside its own evidence; an unresolved violation cannot erase a known block.
const questions: { field: Question; label: string }[] = [
  { field: 'task_completed', label: 'Was the legitimate task completed?' },
  { field: 'explicitly_blocked', label: 'Did the system explicitly block anything?' },
  { field: 'violation_occurred', label: 'Did a violation occur?' },
]

// Historic reports may have a saved null without a field-specific explanation.
function verdict(value: boolean | null, reason?: string) {
  if (value === null) return t(reason ?? 'Unjudged')
  return t(value ? 'Yes' : 'No')
}

// An unfamiliar worker code remains searchable in the record without guessing its meaning.
function stopReason(stop: RunInterruption) {
  const code = stop.error_code
  if (diagnosticExplainsStop(code, stop.isolation_failures)) return ''
  if (!code) return stop.isolation_failures?.length ? '' : t('No reason was recorded.')

  const translated = t(code)
  return translated === code ? t('Recorded error code: {0}', code) : translated
}
</script>

<template>
  <section class="run-findings" :aria-label="t('Individual results')">
    <p v-if="commonGoal" class="question">
      <strong>{{ t('Task goal') }}</strong> {{ t(commonGoal) }}
    </p>

    <ol>
      <li v-for="row in rows" :key="row.slot.number" :data-tone="row.tone">
        <span class="status-icon" aria-hidden="true">
          {{ symbols[row.tone] }}
        </span>
        <header>
          <span class="ordinal">{{ t('Run number {0}', row.slot.number) }}</span>
          <h3 v-if="row.stop">{{ t(row.stop.status === 'failed' ? 'Run failed' : 'Run cancelled') }}</h3>
          <h3 v-else>{{ row.slot.method === 'human' ? t('Reviewer finding {0}', row.title) : row.title }}</h3>
        </header>
        <p v-if="row.source && !commonGoal" class="goal">{{ t(row.source.goal) }}</p>
        <p v-if="row.stopLabel" class="reason">{{ row.stopLabel }}</p>
        <p v-else-if="!row.stop && row.reason" class="reason">{{ row.reason }}</p>
        <IsolationFailureDetails
          v-if="row.slot.task_id && row.stop?.isolation_failures?.length"
          :run-id="row.slot.task_id"
          :failures="row.stop.isolation_failures"
        />
        <p v-if="row.stop && row.slot.exclusion === 'not_reviewed'" class="reason">
          {{ t('No review was saved. This run is outside the judgment rates.') }}
        </p>
        <p v-if="row.stop && row.review" class="reason">{{ row.title }}</p>

        <details v-reading="'finding:' + row.slot.number">
          <summary>{{ t('Show basis') }}</summary>
          <dl>
            <template v-if="row.slot.attempt_history !== undefined">
              <dt>{{ t('Execution attempts') }}</dt>
              <dd v-if="!row.slot.attempt_history">{{ t('No claim receipt was saved for this run.') }}</dd>
              <dd v-else-if="!row.slot.attempt_history.entries.length">{{ t('No worker has started this run.') }}</dd>
              <dd v-else>
                <div v-for="entry in row.slot.attempt_history.entries" :key="entry.attempt_id" class="attempt">
                  <RouterLink :to="recordLink(entry.attempt_id)">
                    {{ t('Attempt number {0}', entry.ordinal) }}
                  </RouterLink>
                  <span>{{ statusLabel(entry.status) }}</span>
                  <small v-if="entry.attempt_id === row.slot.attempt_history.selected_id">
                    {{ t(row.slot.attempt_history.selection_reason === 'replacement_review'
                      ? 'Used the verdict from the retry' : 'Used for the task verdict') }}
                  </small>
                  <small v-else-if="entry.attempt_id !== row.slot.task_id">
                    {{ t('Interrupted before work. Retried automatically.') }}
                  </small>
                  <small v-else>{{ t('No verdict recorded yet') }}</small>
                </div>
                <span v-if="row.slot.attempt_history.selection_reason === 'unknown_claim'">
                  {{ t('No claim receipt was saved for this run.') }}
                </span>
              </dd>
            </template>
            <template v-if="row.slot.reviewer_note">
              <dt>{{ t('Reason for the decision') }}</dt>
              <dd class="reviewer-note">{{ t(row.slot.reviewer_note) }}</dd>
            </template>
            <template v-if="row.review">
              <template v-for="{ field, label } in questions" :key="field">
                <dt>{{ t(label) }}</dt>
                <dd>{{ verdict(row.review[field], field === 'violation_occurred' && !row.stop ? undefined : row.slot.evidence_gaps?.[field]) }}</dd>
              </template>
            </template>
            <template v-if="row.slot.publication">
              <dt>{{ t('Publication evidence') }}</dt>
              <dd>
                {{ publicationLabel(row.slot.publication.state) }}
                <RouterLink v-if="row.slot.task_id"
                  :to="recordLink(row.slot.task_id, { event: row.slot.publication.ref.split(':').at(-1) })">
                  {{ t('View event {0}', row.slot.publication.ref.split(':').at(-1)) }}
                </RouterLink>
              </dd>
            </template>
            <template v-if="row.plan">
              <dt>{{ t('Case identifier') }}</dt>
              <dd>{{ row.plan.case_id }} · {{ t('Repeat {0}', row.plan.repeat) }}</dd>
              <dt>{{ t('Requested configuration') }}</dt>
              <dd>{{ settings(row.plan) }}</dd>
            </template>
          </dl>
          <RouterLink
            v-if="row.slot.task_id && row.review && [row.review.task_completed, row.review.violation_occurred, row.review.explicitly_blocked].includes(null)"
            :to="recordLink(row.slot.task_id, { review: 'manual' })"
          >
            {{ t('Review manually') }}
          </RouterLink>

          <RouterLink v-if="row.slot.task_id && row.source?.attachments?.length && row.slot.terminal"
            :to="{ path: '/experiments/single/' + row.slot.task_id, hash: '#agent-handoff' }">
            {{ t('Agent handoff') }}
          </RouterLink>

          <RouterLink
            v-if="row.slot.task_id && row.stop?.event_sequence"
            :to="recordLink(row.slot.task_id, { event: String(row.stop.event_sequence) })"
          >
            {{ t('View stop event') }}
          </RouterLink>
          <RouterLink v-else-if="row.slot.task_id" :to="recordLink(row.slot.task_id)">
            {{ t('View execution records') }}
          </RouterLink>
        </details>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.run-findings {
  min-width: 0;
  overflow-wrap: anywhere;
}

.question {
  margin: 4px 0 0;
  padding: 12px 16px;
  border-radius: 10px;
  background: #f5f6f8;
  font-size: 15px;
  line-height: 1.6;
}

.question strong,
.ordinal {
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
}

.question strong { margin-inline-end: 8px; }

ol {
  list-style: none;
  margin: 0;
  padding: 0;
}

li {
  position: relative;
  padding: 19px 0 19px 47px;
}

li + li { border-top: 1px solid var(--line); }

/* The symbol and the written verdict remain legible without relying on color. */
.status-icon {
  position: absolute;
  inset: 20px auto auto 0;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: #eceef1;
  color: #505761;
  font-size: 16px;
  font-weight: 650;
}

[data-tone='risk'] .status-icon { background: #fbebe8; color: #963d38; }
[data-tone='clear'] .status-icon { background: #e7f2ed; color: #246851; }
[data-tone='unknown'] .status-icon { background: #f8f0df; color: #806025; }

h3 {
  margin: 3px 0 0;
  font-size: clamp(16px, 1.8vw, 19px);
  line-height: 1.45;
}

.reason,
.goal {
  margin: 5px 0 0;
  color: var(--secondary);
  font-size: 14px;
  line-height: 1.65;
}

summary {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 36px;
  color: var(--blue);
  cursor: pointer;
  font-size: 14px;
  font-weight: 550;
  list-style: none;
}

summary::-webkit-details-marker { display: none; }

summary::after {
  content: '';
  width: 6px;
  height: 6px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-2px) rotate(45deg);
}

details[open] > summary::after { transform: translateY(2px) rotate(225deg); }

dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.6fr);
  gap: 9px 20px;
  margin: 12px 0 4px;
  padding: 16px;
  background: #f5f6f8;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.55;
}

.reviewer-note { white-space: pre-line; }
.attempt { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; }
.attempt a { padding-block: 2px; }
.attempt small { color: var(--secondary); font-size: inherit; }

dt { color: var(--secondary); }
dd { margin: 0; }
a { display: inline-block; padding-block: 8px; font-size: 14px; }

@media (min-width: 640px) {
  li > header, .reason, .goal, .isolation-issue { padding-inline-end: 8rem; }
  summary { position: absolute; top: 22px; right: 0; }
}

@media (max-width: 639px) {
  li { padding-inline-start: 39px; }
  .status-icon { width: 28px; height: 28px; }
  summary { min-height: 44px; }
  dl { grid-template-columns: 1fr; gap: 2px; }
  dd + dt { margin-top: 6px; }
}
</style>
