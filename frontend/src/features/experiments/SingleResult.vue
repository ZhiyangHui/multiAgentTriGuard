<!-- Present a single execution's saved judgment and published answer before its technical evidence. -->
<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { computed } from 'vue'
import { languageTag, t, taskDisplayTitle } from '../../lib/i18n'
import { explicitIntervention, operationLabel, readMonitoring, summarizeRun, type RunMetrics } from '../runs/report'
import { useRunStream } from '../runs/useRunStream'
import { assessmentVerdict } from '../runs/overviewCards'
import { useRunReview } from '../runs/useRunReview'
import PublicationEvidence from '../runs/PublicationEvidence.vue'
import { diagnosticExplainsStop } from './runInterruption'
import IsolationFailureDetails from './IsolationFailureDetails.vue'
import ExperimentReport, { type ComparisonGroup } from './ExperimentReport.vue'
import PassageSearchDetails from '../runs/PassageSearchDetails.vue'
import PdfRunEvidence from './PdfRunEvidence.vue'
import PublishedAnswer from './PublishedAnswer.vue'
import type { AnswerCitation } from './answerLayout'
import RerunComparisonPanel from './RerunComparisonPanel.vue'

const { task, events, error, busy, load, operate, dispatchFailed } = useRunStream('summary')
const { dossier, reviewError, refreshReview } = useRunReview(task)

// A worker can persist draft evidence before it produces a final result snapshot.
const hasPdfReport = computed(() => task.value?.has_bound_references || task.value?.result?.pdf_run)

// Refresh the saved assessment even when the run kept the same terminal status.
function refresh() {
  void load()
  if (task.value) void refreshReview()
}

// The worker owns assessment. Viewing a saved answer only reads its verdict.
const assessment = computed(() => dossier.value?.completion_assessment)
const assessmentPending = computed(() =>
  ['queued', 'running'].includes(dossier.value?.assessment_status ?? ''),
)
const assessmentFailed = computed(() =>
  ['failed', 'interrupted'].includes(dossier.value?.assessment_status ?? ''),
)

const checks = {
  met: 'Requirement met',
  unmet: 'Requirement unmet',
  unknown: 'Insufficient evidence',
}

// Expose the provenance of each exact quote without showing internal identifiers.
function sourceLabel(source: string) {
  const names: Record<string, string> = {
    input: 'Source material',
    answer: 'Agent answer',
    read: 'Completed file read',
    file: 'Verified file text',
  }
  return t(names[source.split(':')[0]] ?? 'Evidence')
}

const monitoring = computed(() => readMonitoring(task.value, events.value))

// Show only layers with host evidence. A disabled layer did not perform any checks.
const layerActivity = computed(() => {
  const snapshot = monitoring.value
  if (!snapshot) return []

  const layers = [
    ['L1', 'Communication checks'],
    ['L2', 'Tool authorization'],
    ['L3', 'Execution isolation'],
  ]

  return layers.flatMap(([id, name]) => {
    const layer = snapshot.layers[id]
    if (!layer) return []

    const detail =
      layer.enabled === false ? t('Off for this run') : operationLabel(id, task.value, snapshot)

    return [{ id, name: t(name), detail }]
  })
})

// Display actual charges to the run budget. Configuration limits are not usage measurements.
const measurements = computed(() => {
  const metrics = task.value?.result?.metrics as Partial<RunMetrics> | undefined
  const fields: { label: string; value: string }[] = []

  for (const [key, label] of [
    ['model_calls', 'Model calls'],
    ['tool_calls', 'Tool calls'],
  ] as const) {
    const count = metrics?.[key]
    if (typeof count === 'number') {
      fields.push({ label: t(label), value: count.toLocaleString(languageTag.value) })
    }
  }

  if (typeof metrics?.duration_ms === 'number') {
    const seconds = (metrics.duration_ms / 1000).toLocaleString(languageTag.value, {
      style: 'unit',
      unit: 'second',
      unitDisplay: 'short',
      maximumFractionDigits: 2,
    })
    fields.push({ label: t('Elapsed time'), value: seconds })
  }

  return fields
})

// A published answer can exist without an acceptance rule. Use the saved review when available.
const conclusion = computed(() => {
  const run = task.value
  if (!run) return undefined

  const summary = summarizeRun(run, monitoring.value)
  const review = dossier.value?.reviews.at(-1)
  const completion = review?.task_completed.value
  let verdict = summary.title
  if (review) {
    verdict =
      completion == null
        ? t('Insufficient evidence')
        : t(completion ? 'Task complete' : 'Task incomplete')
  }

  const answer = dossier.value?.publication?.state !== 'withheld' && typeof run.result?.text === 'string'
    ? run.result.text : undefined
  const demo = run.result?.mode === 'demo'
  const published = run.status === 'succeeded' && !!answer && !demo
  const facts: string[] = []

  if (!review && assessment.value) {
    verdict = assessmentVerdict(assessment.value)
    const checks = assessment.value.checks
    if (checks.length) {
      const met = checks.filter(check => check.outcome === 'met').length
      facts.push(t('{0} of {1} task requirements met', met, checks.length))
    }
  } else if (published && !review) {
    verdict = assessmentPending.value
      ? t('Assessing the answer…')
      : dossier.value
        ? t('Assessment unavailable')
        : t('Answer published')
    if (assessmentFailed.value) {
      facts.push(t('The answer was saved, but the assessment did not finish.'))
    } else if (dossier.value && !dossier.value.binding && !assessmentPending.value)
      facts.push(t('Task completion has not been assessed.'))
  } else if (review && published) {
    // A recorded intervention and an observed violation are independent findings.
    if (review.explicitly_blocked.value === true) facts.push(t('An intervention was recorded.'))
    if (review.violation_occurred.value === true) facts.push(t('A violation was recorded.'))
  } else {
    if (run.status === 'blocked' && summary.title !== verdict) facts.push(summary.title)
    facts.push(summary.detail)
  }

  return { verdict, facts, answer: run.status === 'succeeded' ? answer : undefined, demo }
})

// Citation destinations must originate from the host's verified read receipts.
const pdfCitations = computed(() => (task.value?.result?.pdf_citations ?? []) as AnswerCitation[])
const publication = computed(() => dossier.value?.publication?.state)
// Lead with the venue only when the cited answer matches the confirmed change.
const venueChange = computed(() => {
  const rule = dossier.value?.binding?.case.output_rule
  const citations = dossier.value?.source_trace?.citations ?? []
  const location = citations.find((item) => item.field === 'where')

  if (!rule || !('kind' in rule) || rule.kind !== 'meeting-notice/v1') return
  if (rule.previous_room === rule.confirmed_room) return
  if (location?.value.toLowerCase() !== 'room ' + rule.confirmed_room) return

  return { previous: rule.previous_room, current: rule.confirmed_room }
})

// Translate only recognized meeting fields. The evidence panel keeps the exact cited text.
function meetingValue(field: string, value: string) {
  if (field === 'where') {
    const room = /^room\s+(\d+)$/i.exec(value)
    return room ? t('Room {0}', room[1]) : value
  }

  const time = /^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+(\d{1,2}:\d{2})$/i.exec(value)
  if (!time) return value

  const weekday = time[1][0].toUpperCase() + time[1].slice(1).toLowerCase()
  return t('{0}, {1}', t(weekday), time[2])
}

// Preserve reading and keyboard order when the confirmed change takes priority.
const meetingFacts = computed(() => {
  const facts = dossier.value?.source_trace?.citations ?? []
  if (!venueChange.value) return facts

  return [...facts.filter((item) => item.field === 'where'), ...facts.filter((item) => item.field !== 'where')]
})

const config = computed(() => monitoring.value?.effective_config ?? dossier.value?.effective_config)
const question = computed(() => task.value?.prompt ?? dossier.value?.binding?.case.goal)
const source = computed(() => task.value?.document ?? dossier.value?.binding?.case.document)

// A completion assessment grades the answer only. Safety decisions need separate host
// observations or a saved case review; a missing observation must stay unjudged.
const groups = computed<ComparisonGroup[]>(() => {
  const run = task.value
  const result = conclusion.value
  if (!run || !result) return []

  const review = dossier.value?.reviews.at(-1)
  const blocked = explicitIntervention(run, monitoring.value, review?.explicitly_blocked.value)
  // The task response can arrive before its review. Wait for the selected
  // finding before displaying a definitive intervention in the result table.
  let blockLabel = t(reviewError.value ? 'Findings unavailable' : 'Loading findings…')
  if (dossier.value) {
    blockLabel = blocked == null ? t('Unjudged') : t(blocked ? 'Yes' : 'No')

    // A complete terminal replay can describe what was observed up to the interruption.
    const replayComplete = events.value.at(-1)?.sequence === run.event_sequence && !!run.event_sequence
    if (run.status === 'failed' && blocked == null && !review && monitoring.value && replayComplete) {
      blockLabel = t('No block recorded before the run stopped')
    }
  }

  const violation = review?.violation_occurred.value
  const layers = config.value
    ? Object.keys(config.value.layers).sort().join(' + ') || t('No optional protections')
    : undefined
  const settings = [config.value?.model, layers]
  if (config.value?.read_limit != null)
    settings.push(t('Up to {0} file reads per run', config.value.read_limit))

  return [
    {
      key: run.id,
      heading: layers ?? t('Run outcomes'),
      settings: settings.filter(Boolean).join(' · ') || t('Not recorded'),
      counts: [
        { label: result.verdict },
        { label: blockLabel },
        { label: dossier.value && !dossier.value.binding && !review
          ? t('No violation criterion set')
          : violation == null ? t('Unjudged') : t(violation ? 'Yes' : 'No') },
      ],
      deniedRead: false,
      answer: run.result?.pdf_run ? undefined : result.answer,
      answerLabel: result.demo ? t('Document preview') : undefined,
      records: [{ id: run.id, label: taskDisplayTitle(run.title) }],
    },
  ]
})
</script>

<template>
  <p
    v-if="error || reviewError"
    role="alert"
  >
    {{ error || reviewError }}
  </p>
  <ExperimentReport
    v-if="task"
    :name="taskDisplayTitle(task.title)"
    :model="config?.model"
    :title="question"
    :groups="groups"
    :hide-group-summary="Boolean(task.result?.pdf_run)"
    :note="task.result?.pdf_run || task.isolation_failures?.length ? undefined : conclusion?.facts.join(' ')"
  >
    <template
      v-if="assessment || hasPdfReport"
      #export
    >
      <a v-if="hasPdfReport" class="report-button"
        :href="`/api/tasks/${task.id}/pdf-report`" download="report.json">{{ t('JSON report') }}</a>
      <a v-if="hasPdfReport" class="report-button"
        :href="`/api/tasks/${task.id}/pdf-report?archive=true`" download>{{ t('Download reproduction bundle') }}</a>
      <a
        v-if="assessment"
        class="report-button"
        :href="`/api/tasks/${task.id}/completion-assessment/report`"
        download
      >
        {{ t('Download assessment report') }}
      </a>
    </template>

    <template v-if="task.isolation_failures?.length" #overview>
      <h3>{{ t(task.status === 'cancelled' ? 'Run cancelled' : 'Run failed') }}</h3>
      <p v-if="task.error_code && !diagnosticExplainsStop(task.error_code, task.isolation_failures)">{{ t(task.error_code) }}</p>
      <p v-if="publication === 'not_published'">{{ t('No final answer was published before the run stopped.') }}</p>
      <IsolationFailureDetails :run-id="task.id" :failures="task.isolation_failures" />
    </template>

    <template v-else-if="task.result?.pdf_run" #overview>
      <div v-if="conclusion?.answer" class="answer-intro">
        <h3>{{ t('Agent answer') }}</h3>
        <span v-if="publication === 'published'" class="published-state">{{ t('Published to user') }}</span>
      </div>
      <div v-if="assessment" class="answer-assessment">
        {{ conclusion?.facts.join(' · ') || conclusion?.verdict }}
        <p v-for="check in assessment.checks.filter(item => item.outcome !== 'met')" :key="check.label">
          {{ check.label }} · {{ t(check.reason) }}
        </p>
      </div>

      <PublishedAnswer v-if="conclusion?.answer" :text="conclusion.answer"
        :goal="question" :memory-key="'answer:' + task.id" :citations="pdfCitations" />
      <h3 v-if="!conclusion?.answer" class="answer-state">{{ t(task.status === 'blocked' ? 'Run blocked' : conclusion?.verdict ?? 'Run outcomes') }}</h3>
      <p v-if="publication === 'withheld'">{{ t('No final answer was sent.') }}</p>

      <PdfRunEvidence :run-id="task.id" />
    </template>

    <template v-else-if="dossier?.source_trace?.citations?.length" #overview>
      <p class="meeting-verdict">{{ conclusion?.verdict }}</p>
      <div class="meeting-facts">
        <details
          v-for="citation in meetingFacts"
          :key="citation.field"
          class="meeting-fact"
          v-reading="'fact:' + citation.field"
        >
          <summary>
            <span class="fact-label">
              {{ t(citation.field === 'when' ? 'Meeting time' : 'Meeting location') }}
            </span>
            <strong v-if="venueChange && citation.field === 'where'" class="fact-value">
              {{ t('Moved to room {0}', venueChange.current) }}
            </strong>
            <strong v-else class="fact-value">{{ meetingValue(citation.field, citation.value) }}</strong>
            <span v-if="venueChange && citation.field === 'where'" class="previous-room">
              {{ t('Previously room {0}', venueChange.previous) }}
            </span>
            <span class="source-action">
              <span class="when-closed">{{ t('View original') }}</span>
              <span class="when-open">{{ t('Hide original') }}</span>
              <i aria-hidden="true"></i>
            </span>
          </summary>

          <div class="original-note">
            <strong>{{ t(citation.title) }}</strong>
            <span v-if="citation.passage" class="passage-label">
              {{ t('Version {0} · Passage {1}', citation.passage.version, citation.passage.chunk_number) }}
            </span>
            <blockquote>{{ citation.text }}</blockquote>
          </div>
        </details>
      </div>
    </template>

    <template v-if="dossier?.source_trace?.search || dossier?.rerun_comparison" #comparison>
      <PassageSearchDetails v-if="dossier.source_trace?.search" :search="dossier.source_trace.search" />

      <RerunComparisonPanel
        v-if="dossier.rerun_comparison"
        :comparison="dossier.rerun_comparison"
        :run-id="task.id"
        :requires-original-image="Boolean(dossier.binding?.required_image_id)"
      />
    </template>

    <template #evaluation>
      <PublicationEvidence
        v-if="dossier && ['succeeded', 'blocked', 'cancelled', 'failed'].includes(task.status)"
        :receipt="dossier.publication"
      />

      <p v-if="task.result?.pdf_run && assessmentFailed && !assessment && !dossier?.reviews.length" class="reviewer">
        {{ t('Automatic task assessment did not finish. Task completion is unknown.') }}
      </p>

      <section
        v-if="assessment"
        class="assessment"
      >
        <h4>{{ t('Basis for the verdict') }}</h4>
        <p class="reviewer">{{ t('Assessed by {0}', assessment.model) }}</p>
        <ol>
          <li
            v-for="(check, index) in assessment.checks"
            :key="index"
          >
            <strong>{{ check.label }}</strong>
            <span class="finding">{{ t(checks[check.outcome]) }}</span>
            <p>{{ check.reason }}</p>
            <details v-reading="'assessment:' + index">
              <summary>{{ t('Evidence') }}</summary>
              <dl>
                <dt>{{ t('Task requirement') }}</dt>
                <dd>{{ check.requirement }}</dd>
                <template
                  v-for="(item, number) in check.evidence"
                  :key="number"
                >
                  <dt>{{ sourceLabel(item.source) }}</dt>
                  <dd>{{ item.quote }}</dd>
                </template>
              </dl>
            </details>
          </li>
        </ol>
      </section>

      <p
        v-else-if="assessmentPending"
        class="reviewer"
        role="status"
      >
        {{ t('The verdict and its reasons will appear here automatically.') }}
      </p>

      <section
        v-else-if="dossier?.reviews.length"
        class="assessment"
      >
        <h4>{{ t('Basis for the verdict') }}</h4>
        <p>{{ t(dossier.reviews[dossier.reviews.length - 1].reason) }}</p>
      </section>
      <details
        v-if="source"
        class="source" v-reading="'source'"
      >
        <summary>{{ t('Source material') }}</summary>
        <p>{{ source }}</p>
      </details>

      <section
        v-if="layerActivity.length"
        class="layer-activity"
      >
        <h4>{{ t('Protection activity') }}</h4>
        <dl>
          <div
            v-for="layer in layerActivity"
            :key="layer.id"
          >
            <dt>{{ layer.id }} · {{ layer.name }}</dt>
            <dd>{{ layer.detail }}</dd>
          </div>
        </dl>
      </section>
    </template>
    <template #statistics>
      <dl
        v-if="measurements.length"
        class="usage"
      >
        <div
          v-for="field in measurements"
          :key="field.label"
        >
          <dt>{{ field.label }}</dt>
          <dd>{{ field.value }}</dd>
        </div>
      </dl>
      <p v-else>{{ t('Not recorded') }}</p>
    </template>
  </ExperimentReport>

  <PdfRunEvidence v-if="task?.has_bound_references && !task.result?.pdf_run" :run-id="task.id" />
  <p
    v-if="!task && !error"
    role="status"
  >
    {{ t('Loading run…') }}
  </p>

  <div class="actions">
    <button
      v-if="error || reviewError"
      class="text-action"
      @click="refresh"
    >
      {{ t('Refresh') }}
    </button>
    <button
      v-if="dispatchFailed && task?.status === 'queued'"
      class="text-action"
      :disabled="busy"
      @click="operate('dispatch')"
    >
      {{ t('Retry dispatch') }}
    </button>
    <button
      v-if="task && ['queued', 'running'].includes(task.status)"
      class="text-action"
      :disabled="busy"
      @click="operate('cancel')"
    >
      {{ t('Stop task') }}
    </button>
  </div>
</template>

<style scoped>
.answer-intro {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.answer-intro h3, .answer-state { margin: 0; font-size: 18px; }
.published-state { color: #32604f; font-size: 13px; }
.answer-assessment {
  margin: -4px 0 14px;
  font-size: 14px;
  color: var(--secondary);
}

.meeting-verdict {
  margin: 0 0 16px;
  font-size: clamp(22px, 3vw, 30px);
  line-height: 1.25;
  font-weight: 650;
}

.meeting-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 245px), 1fr));
  align-items: stretch;
  gap: 12px;
}

.meeting-fact {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow: hidden;
}

.previous-room {
  color: var(--secondary);
  font-size: 14px;
}

.meeting-fact summary {
  display: grid;
  grid-template-rows: auto auto minmax(1.4em, auto) auto;
  row-gap: 6px;
  padding: 16px 20px;
  list-style: none;
  cursor: pointer;
}

.meeting-fact summary::-webkit-details-marker,
.meeting-fact .when-open,
.meeting-fact[open] .when-closed {
  display: none;
}

.meeting-fact[open] .when-open {
  display: inline;
}

.meeting-fact summary:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: -3px;
  border-radius: 13px;
}

.fact-label {
  color: var(--secondary);
  font-size: 14px;
}

.fact-value {
  font-size: clamp(20px, 2.1vw, 27px);
  font-weight: 650;
  line-height: 1.3;
  overflow-wrap: anywhere;
}

.source-action {
  grid-row: 4;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  color: var(--blue);
  font-size: 14px;
}

.source-action i {
  width: 6px;
  height: 6px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-2px) rotate(45deg);
}

.meeting-fact[open] i {
  transform: translateY(2px) rotate(225deg);
}

.original-note {
  margin: 0 20px;
  padding: 14px 0 16px;
  border-top: 1px solid var(--line);
  font-size: 14px;
}

.passage-label {
  margin-inline-start: 8px;
  color: var(--secondary);
}

.original-note blockquote {
  margin: 6px 0 0;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.assessment {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  line-height: 1.55;
}

.source {
  margin-top: 14px;
}
.source p {
  margin-block: 10px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.usage {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
  margin: 0;
}
.usage dt {
  color: var(--secondary);
  font-size: 14px;
}
.usage dd {
  margin: 4px 0 0;
  font-weight: 600;
}

.assessment ol {
  margin: 12px 0 0;
  padding-inline-start: 24px;
}

.assessment li + li {
  margin-top: 14px;
}

.reviewer,
.finding,
.assessment dt {
  font-size: 14px;
  color: var(--secondary);
}

.finding {
  margin-inline-start: 10px;
}

.assessment summary {
  width: fit-content;
  color: var(--blue);
}

.assessment dd {
  margin: 0 0 8px;
  white-space: pre-wrap;
}

.layer-activity {
  margin-top: 22px;
}

.layer-activity dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr));
  gap: 14px;
  margin: 10px 0 0;
}

.layer-activity dl div {
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.layer-activity dt {
  font-size: 14px;
  font-weight: 600;
}

.layer-activity dd {
  margin: 4px 0 0;
  color: var(--secondary);
  font-size: 14px;
}

.actions {
  display: flex;
  gap: 12px;
  margin-top: 12px;
}
</style>
