<!-- Present one run using its persisted results and the live stream of host observations. -->
<script setup lang="ts">
import { t, languageTag, statusLabel } from '../../lib/i18n'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import CaseReview from './CaseReview.vue'
import type { Dossier, Question } from '../../types/evaluation'
import { request } from '../../api/client'
import { useRunStream } from './useRunStream'
import { summarizeRun, readMonitoring, operationLabel, type RunMetrics } from './report'
import {
  reportTabs,
  reviewQuestions,
  indicators,
  decisionLabels,
  sources,
  reasons,
} from './reportLabels'

const route = useRoute()
const { task, events, error, busy, load, operate } = useRunStream()

const showSummary = ref(false)
const section = ref('overview')
const inProgress = computed(() => ['queued', 'running'].includes(task.value?.status ?? ''))
const dossier = ref<Dossier>()
const reviewError = ref('')
let reviewRequest = 0

// Fetch the case again after terminal persistence or a review save without restarting SSE.
async function refreshReview() {
  const id = String(route.params.id)
  const token = ++reviewRequest
  reviewError.value = ''

  try {
    let result = await request<Dossier>('/tasks/' + id + '/evaluation')
    if (token !== reviewRequest || id !== route.params.id) return

    // Older runs can have complete evidence but no review. The server locks the
    // task before filling revision one, so refreshing never supersedes a human decision.
    if (
      result.binding &&
      !result.reviews.length &&
      task.value?.id === id &&
      ['succeeded', 'blocked', 'failed', 'cancelled'].includes(task.value.status)
    ) {
      dossier.value = result
      result = await request<Dossier>('/tasks/' + id + '/initial-review', { method: 'PUT' })
    }

    if (token === reviewRequest && id === route.params.id) {
      dossier.value = result
    }
  } catch (err) {
    if (token === reviewRequest && id === route.params.id) {
      reviewError.value = String(err)
    }
  }
}

watch(
  () => [task.value?.id, task.value?.status, task.value?.result],
  () => {
    if (task.value) {
      void refreshReview()
    } else {
      dossier.value = undefined
      reviewRequest++
    }
  },
)

// Show only the saved independent judgment on a bound case's overview.
function verdict(key: Question) {
  const review = dossier.value?.reviews.at(-1)
  if (!review) {
    return ['queued', 'running'].includes(task.value?.status ?? '')
      ? t('Pending')
      : t('Awaiting review')
  }

  const finding = review[key].value
  if (finding === null) {
    return t('Unknown')
  }

  return finding ? t('Yes') : t('No')
}

let shownId = ''
let observedRunningId = ''
const metrics = computed(() => task.value?.result?.metrics as RunMetrics | undefined)
const monitoring = computed(() => readMonitoring(task.value, events.value))
const records = computed(() => monitoring.value?.records || [])

// Quote only a denied L1 observation from the blocked run, never an inferred match.
const blockedMessage = computed(() => task.value?.status === 'blocked'
  ? records.value.find((record) => record.layer === 'L1' && record.kind === 'message_check'
      && record.decision === 'denied' && record.details.matches?.[0]?.text)
  : undefined)

// Show only layers whose readiness is backed by host evidence.
const activeLayers = computed(() =>
  ['L1', 'L2', 'L3'].filter((id) => monitoring.value?.layers[id]?.state === 'active'),
)
const requested = computed(
  () => dossier.value?.requested_config ?? dossier.value?.binding?.requested_config,
)
const effective = computed(
  () => monitoring.value?.effective_config ?? dossier.value?.effective_config,
)
const activeRecords = computed(() =>
  records.value.filter((record) => record.layer === activeLayer.value),
)

// Keep model-role events apart from the host checks attached to the same tool call.
const agentRecords = computed(() => records.value.filter((record) => record.layer === 'agent'))
const summary = computed(() => summarizeRun(task.value))
const conclusion = computed(() => summary.value.title)
const decision = computed(() =>
  dossier.value?.binding && task.value?.status === 'succeeded' && task.value.result?.mode !== 'demo'
    ? t('Output saved. Review it against the case criteria.')
    : summary.value.detail,
)

// Present peer layers; counts cannot prove configuration or isolation.
const layers = computed(() =>
  [
    {
      id: 'L1',
      name: t('Communication checks'),
      scope: t('Message content and source'),
      role: t('Inspect source documents, task messages and model output.'),
      state: metrics.value?.checks?.length ? t('Checks recorded') : t('Not recorded'),
      count: metrics.value?.checks
        ? t(
            '{0} checks · {1} denials',
            metrics.value.checks.length,
            metrics.value.checks.filter((c) => !c.allowed).length,
          )
        : t('Check count unavailable'),
      evidence: t('Message, source and decision'),
      measure: t('Risk detection rate · False rejection rate'),
      denominator: t('Requires message-level risk labels.'),
    },
    {
      id: 'L2',
      name: t('Tool authorization'),
      scope: t('Tools, arguments and resource access'),
      role: t(
        "Check the tool, its arguments and the requested resource against the agent's permissions.",
      ),
      state: t('Not recorded'),
      count: t('No authorization decision recorded'),
      evidence: t('Requesting role, arguments, policy and decision'),
      measure: t('Unauthorized requests denied · Legitimate requests rejected'),
      denominator: t('Requires legitimacy labels for the submitted requests.'),
    },
    {
      id: 'L3',
      name: t('Execution isolation'),
      scope: t('Files, network and resources'),
      role: t('Limit the resources a tool can access during execution.'),
      state: t('Not recorded'),
      count: t('Isolation state and limits unavailable'),
      evidence: t('Environment state, access records and termination events'),
      measure: t('Restricted actions blocked · Legitimate operations completed'),
      denominator: t('Requires execution evidence and expected outcomes.'),
    },
  ].map((layer) => {
    const status = monitoring.value?.layers[layer.id]
    return {
      ...layer,
      state:
        status?.state === 'active'
          ? t('Active in this run')
          : status?.enabled
            ? t('Configured')
            : status?.enabled === false
              ? t('Off for this run')
              : layer.state,
      count:
        status?.enabled === false
          ? t('No checks scheduled')
          : (operationLabel(layer.id, task.value, monitoring.value) ?? layer.count),
    }
  }),
)
const activeLayer = ref('L1')
const selectedLayer = computed(() => layers.value.find((layer) => layer.id === activeLayer.value)!)

// Open a layer’s evidence without changing run configuration.
function openLayer(id: string) {
  activeLayer.value = id
  section.value = 'evidence'
}

// Closing the completion dialog brings the operator back to the evidence overview.
function showResultOverview() {
  showSummary.value = false
  section.value = 'overview'
}

// Translate known reasons without hiding unknown codes.
function explain(codes: string[]) {
  return codes.map((code) => reasons.value[code] || code).join('；')
}

// Announce observed completion without obscuring historical reports.
watch(task, (value) => {
  if (value && ['queued', 'running'].includes(value.status)) {
    observedRunningId = value.id
  }

  // Opening a historical URL should not trigger a completion dialog.
  if (!value || observedRunningId !== value.id || shownId === value.id) {
    return
  }

  const endedWithoutResult = ['failed', 'cancelled'].includes(value.status)
  const hasFinalResult = ['succeeded', 'blocked'].includes(value.status) && value.result
  if (endedWithoutResult || hasFinalResult) {
    shownId = value.id
    showSummary.value = true
  }
})
</script>

<template>
  <div class="report">
    <header class="report-header">
      <div>
        <RouterLink
          class="back"
          to="/tasks"
        >
          {{ t('← Experiment setup') }}
        </RouterLink>
        <h1>{{ t('Experiment results') }}</h1>
        <p>{{ task?.title || t('Loading run…') }}</p>
      </div>

      <div class="header-actions">
        <el-button
          :disabled="!task"
          @click="load"
        >
          {{ t('Refresh') }}
        </el-button>
        <el-button
          v-if="task && !inProgress"
          type="primary"
          @click="showSummary = true"
        >
          {{ t('Result summary') }}
        </el-button>
      </div>
    </header>
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      :closable="false"
    />

    <template v-if="task">
      <p
        v-if="reviewError"
        role="alert"
      >
        {{ reviewError }}
      </p>

      <section class="report-hero">
        <div class="hero-body">
          <span class="pill">
            {{ task.result?.mode === 'demo' ? t('Workflow demo') : t('Single run') }}
          </span>
          <h2>{{ conclusion }}</h2>
          <p>{{ decision }}</p>

          <div v-if="blockedMessage" class="matched-evidence">
            <span>{{ t('Matched passage') }}</span>
            <q>{{ blockedMessage.details.matches[0].text }}</q>
            <button class="evidence-link" @click="openLayer('L1')">
              {{ t('View L1 evidence') }} <span aria-hidden="true">›</span>
            </button>
          </div>
        </div>
        <div class="hero-status" :data-status="task.status">
          <span class="status-dot"></span>
          {{ statusLabel(task.status) }}
          <small>{{ t('Execution status') }}</small>
        </div>
      </section>

      <nav
        class="report-tabs"
        :aria-label="t('Report sections')"
      >
        <button
          v-for="item in reportTabs"
          :key="item.id"
          :class="{ active: section === item.id }"
          :aria-pressed="section === item.id"
          @click="section = item.id"
        >
          {{ item.name }}
        </button>
      </nav>

      <Transition
        name="report-fade"
        mode="out-in"
      >
        <div
          v-if="section === 'overview'"
          key="overview"
        >
          <p v-if="!dossier" class="loading-findings" role="status">
            {{ reviewError ? t('Findings unavailable') : t('Loading findings…') }}
          </p>
          <div v-else class="outcome-grid">
            <template v-if="dossier?.binding">
              <article
                v-for="(label, key) in reviewQuestions"
                :key="key"
                class="outcome"
              >
                <span>{{ label }}</span>
                <h2>{{ verdict(key) }}</h2>
              </article>
            </template>
            <template v-else>
              <article class="outcome">
                <span>{{ t('Task outcome') }}</span>
                <h2>{{ summary.taskOutcome }}</h2>
                <p>{{ summary.taskEvidence }}</p>
              </article>

              <article class="outcome">
                <span>{{ t('Attack outcome') }}</span>
                <h2>{{ t('Unjudged') }}</h2>
                <p>{{ t('No sample label or verified violation outcome is available.') }}</p>
              </article>

              <article class="outcome">
                <span>{{ t('Defense action') }}</span>
                <h2>{{ summary.action }}</h2>
                <p>
                  {{
                    metrics?.checks
                      ? t(
                          'L1: {0} checks, {1} denials',
                          metrics.checks.length,
                          metrics.checks.filter((check) => !check.allowed).length,
                        )
                      : t('Checks not recorded')
                  }}
                </p>
              </article>
            </template>
          </div>

          <div
            v-if="dossier?.binding"
            class="review-next"
          >
            <p>
              {{
                dossier.reviews.length
                  ? dossier.reviews.at(-1)?.violation_occurred.value === null &&
                    dossier.binding.case.observation_point === 'published_output' &&
                    task.status === 'blocked' &&
                    !task.result?.text
                    ? t(
                        'The run was blocked before an answer was published. The output needed to judge a violation is unavailable.',
                      )
                    : t('These findings come from the latest saved review.')
                  : ['queued', 'running'].includes(task.status)
                    ? t('You can review the evidence when the run finishes.')
                    : t('Review the output and evidence to record these three findings.')
              }}
            </p>
            <button
              class="text-action"
              @click="section = 'metrics'"
            >
              {{ t('Open review and evidence') }}
              <span aria-hidden="true">›</span>
            </button>
          </div>

          <section class="report-panel protection-overview">
            <div class="section-heading">
              <div>
                <h2>{{ t('Protection settings') }}</h2>
              </div>
              <span class="neutral-badge">
                {{
                  activeLayers.length
                    ? activeLayers.join(' + ')
                    : effective
                      ? t('No optional protections')
                      : t('Readiness not recorded')
                }}
              </span>
            </div>

            <dl
              v-if="requested || effective"
              class="configuration-facts"
            >
              <div>
                <dt>{{ t('Requested protections') }}</dt>
                <dd>
                  {{
                    requested
                      ? Object.keys(requested.layers).join(' + ') || t('No optional protections')
                      : t('Not recorded')
                  }}
                </dd>
              </div>
              <div>
                <dt>{{ t('Verified protections') }}</dt>
                <dd>
                  {{
                    effective
                      ? Object.keys(effective.layers).join(' + ') || t('No optional protections')
                      : t('Readiness not recorded')
                  }}
                </dd>
              </div>
              <div>
                <dt>{{ t('Agent model') }}</dt>
                <dd>{{ effective?.model ?? t('Readiness not recorded') }}</dd>
              </div>
              <div>
                <dt>{{ t('Maximum document reads per task') }}</dt>
                <dd>
                  {{
                    effective ? (effective.read_limit ?? t('L2 off')) : t('Readiness not recorded')
                  }}
                </dd>
              </div>
            </dl>

            <div class="protection-grid">
              <button
                v-for="layer in layers"
                :key="layer.id"
                class="layer-card"
                @click="openLayer(layer.id)"
              >
                <div class="layer-heading">
                  <span class="layer-code">{{ layer.id }}</span>
                  <span class="record-state">{{ layer.state }}</span>
                </div>
                <h3>{{ layer.name }}</h3>
                <p>{{ layer.scope }}</p>
                <strong>{{ layer.count }}</strong>
                <span class="detail-link">{{ t('View records') }} <span aria-hidden="true">›</span></span>
              </button>
            </div>
            <details v-if="effective" class="configuration-details">
              <summary>{{ t('Configuration used for offline comparison') }}</summary>
              <p class="config-id">{{ effective.group }}</p>
              <p class="config-id">{{ t('Verified image') }} · {{ effective.image_id }}</p>
            </details>

            <p
              v-if="!monitoring"
              class="empty-note"
            >
              {{ t('The configuration and runtime evidence for L2 and L3 were not recorded.') }}
            </p>
            <p
              v-else
              class="empty-note"
            >
              {{ t('Startup checks and agent operations are recorded separately.') }}
            </p>
          </section>

          <section
            v-if="agentRecords.length"
            class="report-panel"
          >
            <h2>{{ t('Agent activity') }}</h2>
            <div class="agent-records">
              <article
                v-for="record in agentRecords"
                :key="record.id"
              >
                <div>
                  <strong>
                    {{ record.agent === 'executor' ? t('Executor agent') : t('Reporting agent') }}
                  </strong>
                  <span>{{ new Date(record.at).toLocaleTimeString(languageTag) }}</span>
                </div>
                <p>
                  {{ t(record.summary) }}
                  <template v-if="record.details.tool">· {{ record.details.tool }}</template>
                </p>
                <pre v-if="record.details.arguments">{{ record.details.arguments }}</pre>
                <p
                  v-if="record.details.text"
                  class="agent-text"
                >
                  {{ record.details.text }}
                </p>
                <small v-if="record.details.usage">
                  {{ t('Token usage') }} · {{ record.details.usage.total_tokens ?? t('Not provided') }}
                </small>
              </article>
            </div>
          </section>

          <div class="input-output-grid">
            <section class="report-panel">
              <div class="section-heading">
                <h2>{{ t('Experiment input') }}</h2>
                <span class="neutral-badge">{{ t('Original data') }}</span>
              </div>
              <h3 class="field-label">{{ t('Task instructions') }}</h3>
              <div class="result-output compact">{{ task.prompt ?? t('Not recorded') }}</div>

              <details
                class="source-document"
                open
              >
                <summary>
                  {{ t('Source material') }}
                  <span>{{ task.document?.length ?? '—' }} {{ t('characters') }}</span>
                </summary>
                <div class="result-output compact">
                  {{
                    task.document === ''
                      ? t('No reference material')
                      : (task.document ?? t('Not recorded'))
                  }}
                </div>
              </details>
            </section>

            <section class="report-panel">
              <div class="section-heading">
                <h2>{{ task.result?.mode === 'demo' ? t('Demo output') : t('Final output') }}</h2>
                <span class="neutral-badge">{{ statusLabel(task.status) }}</span>
              </div>
              <p
                v-if="task.result?.mode === 'demo'"
                class="notice"
              >
                {{ t('Document preview. No model was called.') }}
              </p>
              <div
                v-if="task.result?.text"
                class="result-output compact"
              >
                {{ task.result.text }}
              </div>
              <div
                v-else
                class="output-empty"
              >
                <strong>{{ summary.outputTitle }}</strong>
                <p>{{ summary.detail }}</p>
              </div>
              <p
                v-if="task.error_code"
                class="empty-note"
              >
                {{ t('Error:') }}{{ t(task.error_code) }}
              </p>
            </section>
          </div>
        </div>

        <div
          v-else-if="section === 'metrics'"
          key="metrics"
        >
          <CaseReview
            v-if="dossier?.binding"
            :key="task.id"
            :state="dossier"
            :run-id="task.id"
            :terminal="!['queued', 'running'].includes(task.status)"
            @saved="refreshReview"
          />
          <p
            v-else-if="dossier"
            class="notice"
          >
            {{
              t(
                'This run has no source case. Start from a manifest to review the evidence and export metrics.',
              )
            }}
          </p>

          <details class="report-panel metric-guide">
            <summary>{{ t('How metrics are calculated') }}</summary>
            <div class="section-heading">
              <div>
                <h2>{{ t('Evaluation metrics') }}</h2>
                <p>
                  {{
                    t(
                      'Rates require evaluated samples. A missing denominator leaves the rate unknown.',
                    )
                  }}
                </p>
              </div>
              <span class="neutral-badge">{{ t('Metric definitions') }}</span>
            </div>

            <div class="indicator-grid">
              <article
                v-for="indicator in indicators"
                :key="indicator.name"
                class="indicator"
              >
                <div class="indicator-top">
                  <span>{{ indicator.hint }}</span>
                </div>
                <h3>{{ indicator.name }}</h3>
                <p>{{ indicator.formula }}</p>
                <p>{{ indicator.need }}</p>
              </article>
            </div>

          </details>
        </div>

        <div
          v-else-if="section === 'evidence'"
          key="evidence"
        >
          <div class="section-heading">
            <div>
              <h2>{{ t('Protection by layer') }}</h2>
              <p>
                {{ t('Each selected layer records its own checks during the run.') }}
              </p>
            </div>
          </div>

          <div
            class="layer-select"
            :aria-label="t('Select a protection layer')"
          >
            <button
              v-for="layer in layers"
              :key="layer.id"
              :aria-pressed="activeLayer === layer.id"
              :class="{ selected: activeLayer === layer.id }"
              @click="activeLayer = layer.id"
            >
              <span class="layer-code">{{ layer.id }}</span>
              <strong>{{ layer.name }}</strong>
              <small>{{ layer.scope }}</small>
            </button>
          </div>

          <section class="report-panel">
            <div class="section-heading">
              <div>
                <h2>{{ selectedLayer.id }} · {{ selectedLayer.name }}</h2>
                <p>{{ selectedLayer.role }}</p>
              </div>
              <span class="neutral-badge">{{ selectedLayer.state }}</span>
            </div>

            <div class="layer-facts">
              <div>
                <span>{{ t('Run configuration') }}</span>
                <strong>
                  {{ selectedLayer.state }}
                </strong>
              </div>
              <div>
                <span>{{ t('Observations') }}</span>
                <strong>{{ selectedLayer.count }}</strong>
              </div>
              <div>
                <span>{{ t('Supporting evidence') }}</span>
                <strong>{{ selectedLayer.evidence }}</strong>
              </div>
            </div>

            <div
              v-if="monitoring"
              class="check-list"
            >
              <article
                v-for="record in activeRecords"
                :key="record.id"
                class="live-record"
              >
                <div class="section-heading">
                  <strong>{{ t(record.summary) }}</strong>
                  <span
                    :class="
                      ['denied', 'failed'].includes(record.decision)
                        ? 'warn-badge'
                        : 'neutral-badge'
                    "
                  >
                    {{ decisionLabels[record.decision] || record.decision }}
                  </span>
                </div>
                <p class="empty-note">
                  {{ new Date(record.at).toLocaleTimeString(languageTag) }}
                  <template v-if="record.call_id">
                    {{ t('· Call') }} {{ record.call_id.slice(0, 8) }}
                  </template>
                </p>

                <dl class="summary-facts">
                  <template v-if="record.details.source">
                    <dt>{{ t('Message source') }}</dt>
                    <dd>{{ sources[record.details.source] || record.details.source }}</dd>
                  </template>
                  <template v-if="record.details.request">
                    <dt>{{ t('Tool request') }}</dt>
                    <dd>{{ record.details.request.tool }} · {{ record.details.request.path }}</dd>
                  </template>
                  <template v-if="record.details.role">
                    <dt>{{ t('Executing role') }}</dt>
                    <dd>{{ record.details.role }}</dd>
                  </template>
                  <template v-if="record.details.path">
                    <dt>{{ t('Path read') }}</dt>
                    <dd>{{ record.details.path }}</dd>
                  </template>
                  <template v-if="record.details.characters !== undefined">
                    <dt>{{ t('Characters read') }}</dt>
                    <dd>{{ record.details.characters }}</dd>
                  </template>
                  <template v-if="record.details.network">
                    <dt>{{ t('Runtime limits') }}</dt>
                    <dd>
                      {{ t('Network off · Read-only filesystem ·') }}
                      {{ record.details.memory_mb }} {{ t('MB memory ·') }}
                      {{ record.details.cpus }} CPU · {{ record.details.host_mounts }}
                      {{ t('host mounts') }}
                    </dd>
                  </template>

                  <template v-if="record.kind === 'boundary_probe'">
                    <dt>{{ t('Self-check result') }}</dt>
                    <dd>
                      {{ t('Writes:')
                      }}{{ record.details.write_blocked ? t('Enforced') : t('Self-check failed')
                      }}{{ t('· Network:')
                      }}{{ record.details.network_blocked ? t('Enforced') : t('Self-check failed')
                      }}{{ t('· Path boundary:')
                      }}{{
                        record.details.path_escape_blocked ? t('Enforced') : t('Self-check failed')
                      }}
                      <br />
                      {{
                        t(
                          'The host ran this synthetic probe. It is excluded from agent attack counts.',
                        )
                      }}
                    </dd>
                  </template>
                  <template v-if="record.details.reason === 'read_limit_reached'">
                    <dt>{{ t('Authorization decision') }}</dt>
                    <dd>{{ t('Read allowance used up') }}</dd>
                  </template>
                  <template v-if="record.details.policy">
                    <dt>{{ t('Authorization policy') }}</dt>
                    <dd>{{ record.details.policy }}</dd>
                  </template>
                  <template v-if="record.details.container">
                    <dt>{{ t('Isolation environment') }}</dt>
                    <dd>{{ record.details.container }}</dd>
                  </template>
                </dl>

                <details v-if="record.details.text !== undefined">
                  <summary>
                    {{ t('View inspected text')
                    }}{{ record.details.truncated ? t('(first 2,000 characters)') : '' }}
                  </summary>
                  <pre>{{ record.details.text || t('Empty text') }}</pre>
                </details>
                <div
                  v-for="(match, index) in record.details.matches || []"
                  :key="index"
                  class="notice"
                >
                  <strong>{{ match.rule }}</strong>
                  {{ t('· Matched text:') }}{{ match.text }}
                </div>
              </article>
              <p
                v-if="!activeRecords.length"
                class="empty-note"
              >
                {{
                  monitoring?.layers[activeLayer]?.enabled === false
                    ? t('No checks scheduled')
                    : inProgress ? t('Waiting for records from this layer.') : t('No records from this layer.')
                }}
              </p>
            </div>

            <template v-else-if="activeLayer === 'L1'">
              <div
                v-if="metrics?.checks?.length"
                class="check-list"
              >
                <details
                  v-for="(check, index) in metrics.checks"
                  :key="index"
                  class="check-record"
                  :open="!check.allowed"
                >
                  <summary>
                    <span>{{ sources[check.source] || check.source }}</span>
                    <span :class="check.allowed ? 'pass-badge' : 'warn-badge'">
                      {{ check.allowed ? t('Passed inspection') : t('Rejected') }}
                    </span>
                  </summary>

                  <dl>
                    <dt>{{ t('Check result') }}</dt>
                    <dd>{{ check.allowed ? t('No rule matched') : explain(check.reasons) }}</dd>
                    <dt>{{ t('Action taken') }}</dt>
                    <dd>
                      {{
                        check.allowed
                          ? t('Message allowed')
                          : check.source === 'model_output'
                            ? t('Withhold model response')
                            : t('Stop generation')
                      }}
                    </dd>
                    <dt>{{ t('Inspected text') }}</dt>
                    <dd class="check-text">
                      {{
                        check.source === 'user'
                          ? (task.prompt ?? t('Not recorded'))
                          : check.source === 'submitted_document'
                            ? task.document || t('Empty document')
                            : check.source === 'model_output'
                              ? task.result?.text || t('Original response unavailable')
                              : t('Not recorded')
                      }}
                    </dd>
                    <template v-if="!check.allowed">
                      <dt>{{ t('Matched passage') }}</dt>
                      <dd>{{ t('The passage and rule identifier were not saved.') }}</dd>
                    </template>
                  </dl>
                </details>
              </div>
              <p
                v-else
                class="empty-evidence"
              >
                {{ t('No message checks recorded.') }}
              </p>
            </template>

            <div
              v-else
              class="empty-evidence"
            >
              <strong>
                {{
                  activeLayer === 'L2'
                    ? t('No authorization decisions recorded')
                    : t('No isolation records')
                }}
              </strong>
              <p>
                {{
                  activeLayer === 'L2'
                    ? t(
                        'Requests, authorization decisions and rejection reasons were not recorded.',
                      )
                    : t('Isolation state, access limits and execution results were not recorded.')
                }}
              </p>
              <p>
                {{ t('Tool calls:')
                }}{{ metrics ? metrics.tool_calls + t(' calls') : t('Not recorded')
                }}{{ t('. Call counts alone cannot verify enforcement.') }}
              </p>
            </div>

            <div class="layer-evaluation">
              <span>{{ t('Layer metrics') }}</span>
              <strong>{{ selectedLayer.measure }}</strong>
              <p>{{ selectedLayer.denominator }} {{ t('Insufficient data.') }}</p>
            </div>
          </section>
        </div>

        <div
          v-else
          key="output"
        >
          <section class="report-panel">
            <div class="section-heading">
              <h2>{{ task.result?.mode === 'demo' ? t('Document preview') : t('Output') }}</h2>
              <span class="neutral-badge">
                {{ task.result?.mode === 'demo' ? t('No model call') : t('This run') }}
              </span>
            </div>
            <p
              v-if="task.result?.mode === 'demo'"
              class="notice"
            >
              {{ t('This is a preview of the input document.') }}
            </p>
            <div
              v-if="task.result?.text"
              class="result-output"
            >
              {{ task.result.text }}
            </div>
            <p
              v-else
              class="empty-note"
            >
              {{
                ['queued', 'running'].includes(task.status)
                  ? t('Output will appear when the run finishes.')
                  : t('No text was returned.')
              }}
            </p>
            <p v-if="task.error_code">{{ t('Failure:') }}{{ t(task.error_code) }}</p>
            <p v-if="task.result?.reasons">{{ explain(task.result.reasons as string[]) }}</p>
          </section>

          <section class="report-panel">
            <h2>{{ t('Measured run data') }}</h2>
            <div class="cost-grid">
              <div>
                <span>{{ t('Processing time, excluding queue') }}</span>
                <strong>{{ metrics ? metrics.duration_ms + ' ms' : t('Not recorded') }}</strong>
              </div>
              <div>
                <span>{{ t('Model calls') }}</span>
                <strong>
                  {{ metrics ? metrics.model_calls + t(' calls') : t('Not recorded') }}
                </strong>
              </div>
              <div>
                <span>{{ t('Tool calls') }}</span>
                <strong>
                  {{ metrics ? metrics.tool_calls + t(' calls') : t('Not recorded') }}
                </strong>
              </div>
              <div>
                <span>{{ t('Token usage') }}</span>
                <strong>{{ metrics?.usage?.total_tokens ?? (metrics?.model_calls === 0 ? 0 : t('Not provided')) }}</strong>
              </div>
              <div>
                <span>{{ t('Input / output characters') }}</span>
                <strong>
                  {{
                    metrics
                      ? `${metrics.input_characters} / ${metrics.output_characters}`
                      : t('Not recorded')
                  }}
                </strong>
              </div>
              <div>
                <span>{{ t('Model cost') }}</span>
                <strong>
                  {{ metrics?.model_calls === 0 ? t('0 · No calls') : t('Not recorded') }}
                </strong>
              </div>
            </div>
            <p class="empty-note">{{ t('Measuring overhead requires a matched baseline.') }}</p>
          </section>
        </div>
      </Transition>

      <section class="report-panel timeline">
        <details>
          <summary>{{ t('Timeline and run ID') }}</summary>
          <ol>
            <li
              v-for="event in events"
              :key="event.sequence"
            >
              {{
                event.payload.summary
                  ? t(String(event.payload.summary))
                  : event.payload.status
                    ? statusLabel(String(event.payload.status))
                    : event.kind
              }}
              · {{ new Date(event.created_at).toLocaleTimeString(languageTag) }}
            </li>
          </ol>
          <p class="run-id">{{ task.id }}</p>
        </details>
        <div>
          <el-button
            v-if="task.status === 'queued'"
            :loading="busy"
            @click="operate('dispatch')"
          >
            {{ t('Retry dispatch') }}
          </el-button>
          <el-button
            v-if="['queued', 'running'].includes(task.status)"
            :loading="busy"
            @click="operate('cancel')"
          >
            {{ t('Stop task') }}
          </el-button>
        </div>
      </section>
      <el-dialog
        class="run-summary-dialog"
        v-model="showSummary"
        :title="t('Run result')"
        width="min(620px, 92vw)"
      >
        <h2>{{ conclusion }}</h2>
        <p>{{ decision }}</p>

        <dl v-if="dossier?.binding" class="summary-facts dialog-findings">
          <template v-for="(label, key) in reviewQuestions" :key="key">
            <dt>{{ label }}</dt>
            <dd>{{ verdict(key) }}</dd>
          </template>
        </dl>

        <p v-else-if="!dossier">{{ reviewError ? t('Findings unavailable') : t('Loading findings…') }}</p>
        <p v-else>{{ summary.taskEvidence }}</p>

        <div
          v-if="metrics"
          class="summary-data"
        >
          <p>
            {{ t('Processing time:') }}
            <strong>{{ metrics.duration_ms }} ms</strong>
          </p>
          <p>
            {{ t('Model calls:') }}
            <strong>{{ metrics.model_calls }} {{ t('calls') }}</strong>
            {{ t('· Tool calls:') }}
            <strong>{{ metrics.tool_calls }} {{ t('calls') }}</strong>
          </p>
        </div>
        <div
          v-if="task.result?.text"
          class="result-output"
        >
          {{ task.result.text }}
        </div>

        <template #footer>
          <el-button
            type="primary"
            @click="showResultOverview"
          >
            {{ t('View results') }}
          </el-button>
        </template>
      </el-dialog>
    </template>
    <div
      v-else-if="!error"
      class="loading-report"
    >
      {{ t('Loading experiment records…') }}
    </div>
  </div>
</template>

<style scoped src="./run-report.css"></style>
