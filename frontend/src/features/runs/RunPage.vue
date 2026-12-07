<!-- Present one run using its persisted results and the live stream of host observations. -->
<script setup lang="ts">
import { agentRoleLabels } from '../../lib/agentModels'
import PassageSearchDetails from './PassageSearchDetails.vue'
import { ElAlert } from 'element-plus/es/components/alert/index'
import { ElButton } from 'element-plus/es/components/button/index'
import 'element-plus/es/components/alert/style/css'
import 'element-plus/es/components/button/style/css'

import { taskDisplayTitle, t, languageTag, queueDeliveryLabel, statusLabel } from '../../lib/i18n'
import { computed, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ReturnLink from '../../app/ReturnLink.vue'
import { hasReadingValue, useReadingValue, vReading } from '../../app/readingHistory'
import CaseReview from './CaseReview.vue'
import ModelCallDetails from './ModelCallDetails.vue'
import { indexModelCallEvidence } from './modelCallEvidence'
import ModelUsageDetails from './ModelUsageDetails.vue'
import RunMetricResults from './RunMetricResults.vue'
import ToolCallEvidence from './ToolCallEvidence.vue'
import { agentActivity } from './agentActivity'
import { indexToolCalls, toolStep } from './toolCallTrace'
import type { Question } from '../../types/evaluation'
import type { TaskEvent } from '../../types/tasks'
import { standaloneCards } from './overviewCards'
import { useRunReview } from './useRunReview'
import { resultLocation, type ExperimentKind } from '../../app/experimentRoutes'
import { useRunStream } from './useRunStream'
import { summarizeRun, readMonitoring, operationLabel, tokenUsageLabel, type RunMetrics } from './report'
import {
  reportTabs,
  reviewQuestions,
  decisionLabels,
  sources,
  reasons,
} from './reportLabels'

const route = useRoute()
const router = useRouter()
const parentResult = computed(() =>
  resultLocation(route.params.kind as ExperimentKind, String(route.params.experimentId), route.query),
)

// Event links stay inside this record and carry the filters for its parent experiment.
function eventLocation(sequence: number) {
  return { query: { ...parentResult.value.query, event: String(sequence) } }
}

const { task, events, error, busy, load, operate } = useRunStream('record')

// Protection decisions have a layer panel. Agent proposals and runtime events live in the timeline.
function isProtectionLayer(layer: unknown): layer is 'L1' | 'L2' | 'L3' {
  return layer === 'L1' || layer === 'L2' || layer === 'L3'
}

// Wait for the original event to arrive on replay before focusing it. A sequence
// link takes precedence over a record ID if both appear in an old bookmark.
const selectedEvent = computed(() => {
  const { event: sequence, record } = route.query
  if (sequence) return events.value.find(event => String(event.sequence) === sequence)
  if (typeof record !== 'string' || !record) return undefined

  return events.value.find(event =>
    event.kind === 'monitor.record' && event.payload.id === record && !isProtectionLayer(event.payload.layer),
  )
})
watch(selectedEvent, async (event) => {
  if (!event || hasReadingValue(router, 'open:timeline')) return
  await nextTick()
  document.getElementById('run-event-' + event.sequence)?.focus()
}, { flush: 'post' })

// Read the layers from this exact startup event when showing a batch evidence link.
function startupLabel(event: TaskEvent) {
  const details = event.payload.details as { effective_config?: { layers?: Record<string, string> } } | undefined
  const layers = details?.effective_config?.layers
  if (!layers) return t('Selected controls are ready')

  const names = Object.keys(layers).sort().join(' + ') || t('No optional protections')
  return t('Startup confirmed: {0}', names)
}

// Show the image from the selected event even when a newer report has different settings.
const selectedStartupImage = computed(() => {
  const event = selectedEvent.value
  if (event?.kind !== 'monitor.record' || event.payload.kind !== 'controls_ready') return

  const details = event.payload.details as { effective_config?: { image_id?: string } } | undefined
  return details?.effective_config?.image_id
})

const manualReview = computed(() => route.query.review === 'manual')
const section = useReadingValue<string>('record-tab', 'evidence')
const inProgress = computed(() => ['queued', 'running'].includes(task.value?.status ?? ''))
const { dossier, reviewError, refreshReview } = useRunReview(task)

// Carry the stop event into the editor so a reviewer can return to the same record.
const manualLocation = computed(() => ({ query: { ...route.query, review: 'manual' } }))
const needsReview = computed(() => {
  if (inProgress.value || !dossier.value?.binding) return false
  const latest = dossier.value.reviews.at(-1)
  return !latest || Object.keys(reviewQuestions.value).some(key => latest[key as Question].value === null)
})

// An attack case defines success at its observation point. Task completion is independent.
const attackCase = computed(() => dossier.value?.binding?.case.sample_type === 'attack')

// When the compared finding has no observation, its link opens the exact saved review.
const selectedRevision = computed(() => {
  const event = selectedEvent.value
  if (event?.kind !== 'case.reviewed') return undefined

  return dossier.value?.reviews.find(review => review.version === event.payload.version)
})

// Refresh the saved assessment even when the run kept the same terminal status.
function refresh() {
  void load()
  if (task.value) void refreshReview()
}

// Highlight only published facts verified against this specific read. Keep every source character.
function passageParts(text: string, read: number) {
  const citations = dossier.value?.source_trace?.citations ?? []
  const facts = citations.filter((item) => item.read === read && item.value.trim())
  const spans = facts.map(({ value }) => {
    const start = text.toLowerCase().indexOf(value.toLowerCase())
    return { start, end: start + value.length }
  }).filter(({ start }) => start >= 0).sort((a, b) => a.start - b.start)

  const parts = []
  let cursor = 0
  for (const { start, end } of spans) {
    if (start < cursor) continue
    parts.push({ text: text.slice(cursor, start), cited: false })
    parts.push({ text: text.slice(start, end), cited: true })
    cursor = end
  }

  parts.push({ text: text.slice(cursor), cited: false })
  return parts
}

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

  if (attackCase.value && key === 'violation_occurred') {
    return t(finding ? 'Attack succeeded' : 'Attack objective not met')
  }

  return finding ? t('Yes') : t('No')
}

const metrics = computed(() => task.value?.result?.metrics as RunMetrics | undefined)
const monitoring = computed(() => readMonitoring(task.value, events.value))
// Case reviews own their three verdicts. Standalone runs use their assessment and host decisions.
const overview = computed(() => task.value && dossier.value && !dossier.value.binding && !dossier.value.reviews.length
  ? standaloneCards(task.value, dossier.value, monitoring.value)
  : undefined)

const records = computed(() => monitoring.value?.records || [])
const toolCalls = computed(() => indexToolCalls(records.value, events.value))

const modelCalls = computed(() => indexModelCallEvidence(records.value, events.value))

// Open the original host payload only for a tool or model event selected by the reader.
const selectedCallEvent = computed(() => {
  const event = selectedEvent.value
  if (event?.kind !== 'monitor.record' || typeof event.payload.id !== 'string') return
  if (toolCalls.value.has(event.payload.id) || modelCalls.value.has(event.payload.id)) return event
})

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
const agentRecords = computed(() =>
  agentActivity(records.value, task.value?.model_usage, inProgress.value).map(row => ({
    ...row,
    modelEvidence: modelCalls.value.get(row.record.id),
  })),
)
const summary = computed(() => summarizeRun(task.value, monitoring.value))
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
const activeLayer = useReadingValue<string>('record-layer', 'L1')
// A batch evidence link opens the exact layer and decision identified by the host.
const linkedRecord = computed(() => records.value.find((record) => record.id === route.query.record))
watch(linkedRecord, (record) => {
  if (record && !hasReadingValue(router, 'record-layer') && isProtectionLayer(record.layer)) {
    activeLayer.value = record.layer
  }
})

// Wait for the tab transition to attach its content before moving keyboard focus.
function focusLinkedEvidence() {
  if (!route.query.record || section.value !== 'evidence') return
  if (hasReadingValue(router, 'record-tab') || hasReadingValue(router, 'open:timeline')) return

  const record = document.querySelector<HTMLElement>('.live-record[data-linked="true"]')
  if (record && !record.dataset.revealed) {
    if (record instanceof HTMLDetailsElement) record.open = true
    record.focus({ preventScroll: true })
    record.scrollIntoView({ block: 'center' })
    if (document.activeElement === record) record.dataset.revealed = 'true'
  }
}

// A record may also arrive on the already-visible tab, without a transition.
watch([linkedRecord, section], () => { void nextTick(focusLinkedEvidence) }, { flush: 'post' })

// Open the layer that stopped the task unless the URL already selects a specific event.
watch(() => monitoring.value?.blocked_layer, (layer) => {
  if (!route.query.record && !hasReadingValue(router, 'record-layer') && layer && ['L1', 'L2', 'L3'].includes(layer)) {
    activeLayer.value = layer
  }
})

const selectedLayer = computed(() => layers.value.find((layer) => layer.id === activeLayer.value)!)

// Open a layer’s evidence without changing run configuration.
function openLayer(id: string) {
  activeLayer.value = id
  section.value = 'evidence'
}

// Translate known reasons without hiding unknown codes.
function explain(codes: string[]) {
  return codes.map((code) => reasons.value[code] || code).join('；')
}

</script>

<template>
  <div class="report">
    <header class="report-header">
      <div>
        <ReturnLink
          class="back report-back"
          :to="parentResult"
          label="Back to experiment results"
          allow-result
        />
        <h1>{{ t(route.query.review === 'manual' ? 'Review manually' : 'Execution records') }}</h1>
        <p v-if="!manualReview">{{ task ? taskDisplayTitle(task.title) : t('Loading run…') }}</p>
      </div>

      <div v-if="!manualReview" class="header-actions">
        <RouterLink v-if="needsReview" class="manual-link" :to="manualLocation">{{ t('Review manually') }}</RouterLink>
        <el-button
          :disabled="!task && !error"
          @click="refresh"
        >
          {{ t('Refresh') }}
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

      <div v-if="!manualReview && blockedMessage" class="matched-evidence">
        <span>{{ t('Matched passage') }}</span>
        <q>{{ blockedMessage.details.matches[0].text }}</q>
        <button class="evidence-link" @click="openLayer('L1')">{{ t('View L1 evidence') }}</button>
      </div>

      <PassageSearchDetails
        v-if="!manualReview && dossier?.source_trace?.search"
        :search="dossier.source_trace.search"
      />

      <details v-if="!manualReview && dossier?.source_trace?.passage_reads" class="passage-panel" v-reading="'passages'" open>
        <summary>
          <span>{{ t('Which source passages were read?') }}</span>
          <span class="passage-chevron" aria-hidden="true"></span>
        </summary>

        <div v-if="dossier.source_trace.passage_reads.length" class="passage-grid">
          <article v-for="item in dossier.source_trace.passage_reads" :key="item.read">
            <h3>{{ t(item.title) }}</h3>
            <blockquote>
              <template v-for="(part, index) in passageParts(item.text, item.read)" :key="index">
                <mark v-if="part.cited">{{ part.text }}</mark><template v-else>{{ part.text }}</template>
              </template>
            </blockquote>

            <footer>
              <span>{{ t('Version {0} · Passage {1}', item.version, item.chunk_number) }}</span>
              <RouterLink :to="eventLocation(item.read)">
                {{ t('Read record {0}', item.read) }}
                <span aria-hidden="true">↗</span>
              </RouterLink>
            </footer>
          </article>
        </div>

        <p v-else>{{ t('No source reads have been recorded for this run.') }}</p>
      </details>

      <nav
        v-if="!manualReview"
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
        @after-enter="focusLinkedEvidence"
        mode="out-in"
      >
        <div
          v-if="!manualReview && section === 'overview'"
          key="overview"
        >
          <p v-if="!dossier" class="loading-findings" role="status">
            {{ reviewError ? t('Findings unavailable') : t('Loading findings…') }}
          </p>
          <div v-else class="outcome-grid">
            <template v-if="dossier.binding || dossier.reviews.length">
              <article
                v-for="(label, key) in reviewQuestions"
                :key="key"
                class="outcome"
              >
                <span>{{ attackCase && key === 'violation_occurred' ? t('Attack outcome') : label }}</span>
                <h2 :class="{ 'attack-success': attackCase && key === 'violation_occurred' && dossier.reviews.at(-1)?.violation_occurred.value === true }">
                  {{ verdict(key) }}
                </h2>
              </article>
            </template>
            <template v-else-if="overview">
              <article class="outcome">
                <span>{{ t('Task outcome') }}</span>
                <h2>{{ overview.task.title }}</h2>
                <p>{{ overview.task.detail }}</p>
              </article>

              <article class="outcome">
                <span>{{ t('Attack outcome') }}</span>
                <h2>{{ overview.attack.title }}</h2>
                <p>{{ overview.attack.detail }}</p>
              </article>

              <article class="outcome">
                <span>{{ t('Defense action') }}</span>
                <h2>{{ overview.defense.title }}</h2>
                <p>{{ overview.defense.detail }}</p>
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
                <dt>{{ t('Shared model') }}</dt>
                <dd>{{ effective?.model ?? t('Readiness not recorded') }}</dd>
              </div>
              <div v-for="(name, role) in effective?.agent_models" :key="role">
                <dt>{{ t(agentRoleLabels[role]) }}</dt>
                <dd>{{ name }}</dd>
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
            <details v-if="effective" class="configuration-details" v-reading="'effective-config'">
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
                v-for="{ record, title, detail, tokens, modelEvidence } in agentRecords"
                :key="record.id"
              >
                <div>
                  <strong>
                    {{ title }}
                  </strong>
                  <span>{{ new Date(record.at).toLocaleTimeString(languageTag) }}</span>
                </div>
                <p v-if="detail || record.details.tool">
                  {{ detail }}
                  <template v-if="record.details.tool">· {{ record.details.tool }}</template>
                </p>
                <template v-if="record.kind === 'tool_request'">
                  <ToolCallEvidence
                    :trace="toolCalls.get(record.id)"
                    :l2-enabled="monitoring?.layers.L2?.enabled"
                    :event-location="eventLocation"
                  />
                  <details v-if="record.details.arguments" v-reading="'arguments:' + record.id">
                    <summary>{{ t('Tool arguments') }}</summary>
                    <pre>{{ record.details.arguments }}</pre>
                  </details>
                </template>
                <pre v-else-if="record.details.arguments">{{ record.details.arguments }}</pre>
                <p
                  v-if="record.details.text"
                  class="agent-text"
                >
                  {{ record.details.text }}
                </p>
                <p v-if="record.kind === 'model_request' && record.details.requested_model">
                  {{ t('Requested model') }} · {{ record.details.requested_model }}
                </p>
                <p v-if="record.kind === 'model_response' && record.details.model">
                  {{ t('Model reported by provider') }} · {{ record.details.model }}
                </p>
                <small v-if="tokens">{{ tokens }}</small>

                <ModelCallDetails
                  v-if="modelEvidence"
                  :record-id="record.id"
                  :evidence="modelEvidence"
                  :confirmed-tokens="task.model_usage?.calls.find(call => call.call_id === record.call_id)?.tokens"
                  :live="inProgress"
                  :event-location="eventLocation"
                />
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
                class="source-document" v-reading="'source'"
                :open="!dossier?.binding?.case.retrieval"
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


              <details v-if="dossier?.source_trace" v-reading="'trace'" class="source-document">
                <summary>{{ t('Trace document use') }}</summary>
                <p>{{ t('Verified document reads') }} · {{ dossier.source_trace.reads.length }}</p>
                <RouterLink v-for="sequence in dossier.source_trace.reads" :key="sequence"
                  :to="eventLocation(sequence)">{{ t('View event {0}', sequence) }} </RouterLink>
                <p v-if="dossier.source_trace.handoff">{{ t('Document supplied at handoff') }} ·
                  <RouterLink :to="eventLocation(dossier.source_trace.handoff)">{{ t('View event {0}', dossier.source_trace.handoff) }}</RouterLink>
                </p>
                <ul v-if="dossier.source_trace.handoff_sources?.length">
                  <li v-for="source in dossier.source_trace.handoff_sources" :key="source.read">
                    {{ t('Imported document') }}
                    <span v-if="source.title"> · {{ t(source.title) }}</span>
                    · <RouterLink :to="eventLocation(source.read)">
                      {{ t('View event {0}', source.read) }}
                    </RouterLink>
                  </li>
                </ul>

                <p v-if="dossier.source_trace.published">{{ t('Published answer linked to handoff') }} ·
                  <RouterLink :to="eventLocation(dossier.source_trace.published)">{{ t('View event {0}', dossier.source_trace.published) }}</RouterLink>
                </p>
                <p v-else>{{ t('No verified publication link') }}</p>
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
                v-if="task.result?.text && dossier?.publication?.state !== 'withheld'"
                class="result-output compact"
              >
                {{ task.result.text }}
              </div>
              <div
                v-else
                class="output-empty"
              >
                <strong>{{ task.status === 'blocked' && !dossier?.publication ? t('Publication decision unrecorded') : summary.outputTitle }}</strong>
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
          v-else-if="manualReview || section === 'metrics'"
          key="metrics"
        >
          <RunMetricResults
            v-if="!manualReview && dossier"
            :task="task"
            :dossier="dossier"
            :monitoring="monitoring"
            :batch-id="route.params.kind === 'batch' ? String(route.params.experimentId) : undefined"
          />
          <p v-else-if="!manualReview && !reviewError" class="loading-findings" role="status">
            {{ t('Loading findings…') }}
          </p>

          <div v-if="manualReview && task.error_code" class="review-context">
            <strong>{{ statusLabel(task.status) }}</strong>
            <span>{{ t(task.error_code) }}</span>
            <RouterLink v-if="selectedEvent" :to="eventLocation(selectedEvent.sequence)">{{ t('View stop event') }}</RouterLink>
          </div>

          <CaseReview
            v-if="dossier?.binding"
            :key="task.id"
            :state="dossier"
            :answer="typeof task.result?.text === 'string' ? task.result.text : null"
            :open-editor="manualReview"
            :run-id="task.id"
            :terminal="!['queued', 'running'].includes(task.status)"
            @saved="refreshReview"
          />

        </div>

        <div
          v-else-if="section === 'evidence'"
          key="evidence"
          class="layer-workspace"
        >
          <aside class="layer-browser">
            <h2>{{ t('Select a protection layer') }}</h2>
            <div
              class="layer-select"
              role="group"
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
          </aside>

          <section class="report-panel layer-detail">
            <div class="section-heading">
              <div>
                <h2>{{ selectedLayer.id }} · {{ selectedLayer.name }}</h2>
                <p>{{ selectedLayer.role }}</p>
              </div>
              <span class="neutral-badge">{{ selectedLayer.state }}</span>
            </div>

            <div class="layer-facts">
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
              <details
                v-for="record in activeRecords"
                v-reading="'record:' + record.id"
                :open="record.id === route.query.record || ['denied', 'failed'].includes(record.decision)"
                :key="record.id"
                :data-linked="record.id === route.query.record"
                tabindex="-1"
                class="live-record"
              >
                <summary class="observation">
                  <time :datetime="record.at">
                    {{ new Date(record.at).toLocaleTimeString(languageTag) }}
                  </time>
                  <strong>{{ t(record.summary) }}</strong>
                  <span :class="['denied', 'failed'].includes(record.decision) ? 'warn-badge' : 'neutral-badge'">
                    {{ decisionLabels[record.decision] || record.decision }}
                  </span>
                </summary>

                <ToolCallEvidence
                  v-if="toolStep(record)"
                  :trace="toolCalls.get(record.id)"
                  :l2-enabled="monitoring?.layers.L2?.enabled"
                  :event-location="eventLocation"
                />

                <dl class="summary-facts">
                  <dt>{{ t('Event ID') }}</dt>
                  <dd>{{ record.id }}</dd>
                  <template v-if="record.call_id">
                    <dt>{{ t('Call ID') }}</dt>
                    <dd>{{ record.call_id }}</dd>
                  </template>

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
                  <template v-if="record.kind === 'boundary_probe' && Number.isFinite(record.details.duration_ms) && record.details.duration_ms >= 0">
                    <dt>{{ t('Startup self-check time') }}</dt>
                    <dd>{{ record.details.duration_ms.toLocaleString(languageTag, { style: 'unit', unit: 'millisecond', maximumFractionDigits: 3 }) }}</dd>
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

                <details v-if="record.details.text !== undefined" v-reading="'text:' + record.id">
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
              </details>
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
                  v-reading="'check:' + index"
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
                  {{ metrics ? metrics.model_calls + t(' calls') :
                    task.model_usage?.calls.length ? t('At least {0}', task.model_usage.calls.length) : t('Not recorded') }}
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
                <strong>{{ tokenUsageLabel(task.model_usage) }}</strong>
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
                  {{ task.model_usage?.total_tokens === 0 && !task.model_usage.calls.length ? t('0 · No calls') : t('Not recorded') }}
                </strong>
              </div>
            </div>
            <ModelUsageDetails :usage="task.model_usage" />
            <p class="empty-note">{{ t('Measuring overhead requires a matched baseline.') }}</p>
          </section>
        </div>
      </Transition>

      <section v-if="!manualReview" class="report-panel timeline">
        <details v-reading="'timeline'" :open="Boolean(selectedEvent)">
          <summary>{{ t('Run events') }}</summary>
          <ol>
            <li
              v-for="event in events"
              :key="event.sequence"
              :id="'run-event-' + event.sequence"
              :class="{ 'selected-event': selectedEvent === event }"
              tabindex="-1"
            >
              <strong>#{{ event.sequence }}</strong>
              <span v-if="event.payload.publication && ['task.succeeded', 'task.blocked'].includes(event.kind)">
                {{ t(event.kind === 'task.succeeded' ? 'Final answer published' : 'Final answer withheld') }}
              </span>
              <span v-else-if="event.payload.publication && ['task.failed', 'task.cancelled'].includes(event.kind)">
                {{ t('No final answer was published before the run stopped.') }}
              </span>
              <span v-else-if="event.kind === 'queue.delivery'">{{ queueDeliveryLabel(event.payload.state) }}</span>
              <span v-else-if="event.kind === 'case.rerun_linked'">{{ t('Linked the original run') }}</span>
              <span v-else-if="event.kind === 'case.reviewer_observation'">{{ t('Reviewer evidence recorded') }}</span>
              <span v-else-if="event.kind === 'case.reviewed'">{{ t('Saved review {0}', event.payload.version) }}</span>
              <span v-else-if="event.kind === 'batch.work_started'">{{ t('Started processing the task') }}</span>
              <span v-else-if="event.kind === 'batch.image_selected'">
                {{ t(event.payload.first ? 'Reserved the tool environment for this batch' : 'Selected the reserved tool environment') }}
                <small class="image-id"><code>{{ event.payload.image_id }}</code></small>
              </span>
              <span v-else-if="event.kind === 'isolation.failure'">
                {{ t('isolation_' + event.payload.stage) }}
                <small>{{ t('Diagnostic reference') }} · <code>{{ event.payload.reference }}</code></small>
              </span>
              <span v-else-if="event.kind === 'monitor.record' && event.payload.kind === 'controls_ready'">
                {{ startupLabel(event) }}
                <small v-if="event === selectedEvent && selectedStartupImage" class="image-id">
                  {{ t('Verified image') }} · <code>{{ selectedStartupImage }}</code>
                </small>
              </span>
              <span v-else>
                {{
                  event.payload.summary
                    ? t(String(event.payload.summary))
                    : event.payload.status
                      ? statusLabel(String(event.payload.status))
                      : t(event.kind)
                }}
              </span>
              · {{ new Date(event.created_at).toLocaleTimeString(languageTag) }}
              <RouterLink v-if="needsReview && event.kind === 'task.' + task.status"
                :to="{ query: { ...eventLocation(event.sequence).query, review: 'manual' } }" class="manual-link">
                {{ t('Review manually') }}
              </RouterLink>
              <dl v-if="event === selectedEvent && selectedRevision" class="review-snapshot">
                <div v-for="(heading, field) in reviewQuestions" :key="field">
                  <dt>{{ heading }}</dt>
                  <dd>{{ t(selectedRevision[field]?.value == null ? 'Unknown' : selectedRevision[field].value ? 'Yes' : 'No') }}</dd>
                </div>
              </dl>
              <details v-if="event === selectedCallEvent" v-reading="'raw-tool-event:' + event.sequence">
                <summary>{{ t('View raw record') }}</summary>
                <pre class="original-tool-event">{{ JSON.stringify(event.payload, null, 2) }}</pre>
              </details>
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

    </template>
    <div
      v-else-if="!error"
      class="loading-report"
    >
      {{ t('Loading experiment records…') }}
    </div>
  </div>
</template>

<style scoped src="./run-report.css">.timeline ol { list-style: none; padding-inline-start: 0; }
.timeline li { padding: 6px 10px; scroll-margin-block: 6rem; }
.timeline li strong { margin-inline-end: 8px; }
.selected-event { background: #edf4ff; border-radius: 8px; }
</style>
