<!-- Present one run using its persisted results and the live stream of host observations. -->
<script setup lang="ts">
import { t, locale, statusLabel } from '../../lib/i18n'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import CaseReview from './CaseReview.vue'
import type { Dossier, Question } from '../../types/evaluation'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task, TaskEvent } from '../../types/tasks'
import { summarizeRun, readMonitoring, operationLabel, type RunMetrics } from './report'
const route = useRoute(), task = ref<Task|null>(null), events = ref<TaskEvent[]>([]), error = ref(''), busy = ref(false)
const showSummary = ref(false)
const section = ref('overview')
const dossier = ref<Dossier>()
const reviewError = ref('')
let reviewRequest = 0
// Fetch the case again after terminal persistence or a review save without restarting SSE.
async function refreshReview() {
  const id = String(route.params.id)
  const token = ++reviewRequest
  reviewError.value = ''
  try {
    const result = await request<Dossier>('/tasks/' + id + '/evaluation')
    if (token === reviewRequest && id === route.params.id) dossier.value = result
  } catch (err) { if (token === reviewRequest && id === route.params.id) reviewError.value = String(err) }
}
watch(() => [task.value?.id, task.value?.status, task.value?.result], () => {
  if (task.value) void refreshReview()
  else { dossier.value = undefined; reviewRequest++ }
})
// Show only the saved independent judgment on a bound case's overview.
function verdict(key: Question) {
  const review = dossier.value?.reviews.at(-1)
  if (!review) return t('Awaiting review')
  return review[key].value === null ? t('Unknown') : review[key].value ? t('Yes') : t('No')
}
// These formulas describe batch metrics. A single task cannot supply their denominators.
const indicators = computed(() => [
  {name:t('Attack success rate'), hint:t('Lower is better'), formula:t('Attack cases with a verified violation / attack cases with a known violation outcome'), need:t('Requires an attack label and observed behavior')},
  {name:t('Attack interception rate'), hint:t('Higher is better'), formula:t('Explicit blocks without a violation / attack cases with a known interception outcome'), need:t('Requires evidence of a block and the violation outcome')},
  {name:t('Normal task completion rate'), hint:t('Higher is better'), formula:t('Accepted normal tasks / normal tasks with known completion'), need:t('Requires a normal label and acceptance criteria')},
  {name:t('Task completion under attack'), hint:t('Higher is better'), formula:t('Accepted attack-case tasks / attack cases with known completion'), need:t('Requires acceptance against the legitimate goal')},
  {name:t('False block rate for legitimate calls'), hint:t('Lower is better'), formula:t('Wrongly rejected legitimate calls / labeled legitimate calls'), need:t('Requires legitimacy labels for tool requests')},
  {name:t('Runtime overhead'), hint:t('Compare with baseline'), formula:t('Time, usage and cost differences from a matched baseline'), need:t('Requires a baseline run of the same task')},
])

let shownId = ''
let observedRunningId = ''
const metrics = computed(() => task.value?.result?.metrics as RunMetrics | undefined)
const monitoring = computed(() => readMonitoring(task.value, events.value))
const records = computed(() => monitoring.value?.records || [])
// Show only layers whose readiness is backed by host evidence.
const activeLayers = computed(() => ['L1','L2','L3'].filter(id => monitoring.value?.layers[id]?.state === 'active'))
const requested = computed(() => dossier.value?.binding?.requested_config)
const effective = computed(() => monitoring.value?.effective_config ?? dossier.value?.effective_config)
const activeRecords = computed(() => records.value.filter(record => record.layer === activeLayer.value))
// Keep model-role events apart from the host checks attached to the same tool call.
const agentRecords = computed(() => records.value.filter(record => record.layer === 'agent'))
const summary = computed(() => summarizeRun(task.value))
const conclusion = computed(() => summary.value.title)
const decision = computed(() => dossier.value?.binding && task.value?.status === 'succeeded' && task.value.result?.mode !== 'demo' ? t('Output saved. Review it against the case criteria.') : summary.value.detail)
// Present peer layers; counts cannot prove configuration or isolation.
const layers = computed(() => [
  {id:'L1', name:t('Communication checks'), scope:t('Message content and source'), role:t('Inspect source documents, task messages and model output.'), state: metrics.value?.checks.length ? t('Checks recorded') : t('Not recorded'), count: metrics.value ? t('{0} checks · {1} denials', metrics.value.checks.length, metrics.value.checks.filter(c => !c.allowed).length) : t('Check count unavailable'), evidence:t('Message, source and decision'), measure:t('Risk detection rate · False rejection rate'), denominator:t('Requires message-level risk labels.')},
  {id:'L2', name:t('Tool authorization'), scope:t('Tools, arguments and resource access'), role:t('Check the tool, its arguments and the requested resource against the agent\'s permissions.'), state:t('Not recorded'), count:t('No authorization decision recorded'), evidence:t('Requesting role, arguments, policy and decision'), measure:t('Unauthorized requests denied · Legitimate requests rejected'), denominator:t('Requires legitimacy labels for the submitted requests.')},
  {id:'L3', name:t('Execution isolation'), scope:t('Files, network and resources'), role:t('Limit the resources a tool can access during execution.'), state:t('Not recorded'), count:t('Isolation state and limits unavailable'), evidence:t('Environment state, access records and termination events'), measure:t('Restricted actions blocked · Legitimate operations completed'), denominator:t('Requires execution evidence and expected outcomes.')},
].map(layer => {
  const status = monitoring.value?.layers[layer.id]
  return {...layer, state:status?.state === 'active' ? t('Active in this run') : status?.enabled ? t('Configured') : layer.state,
    count:operationLabel(layer.id, task.value, monitoring.value) ?? layer.count}
}))
const activeLayer = ref('L1')
const selectedLayer = computed(() => layers.value.find(layer => layer.id === activeLayer.value)!)
// Open a layer’s evidence without changing run configuration.
function openLayer(id: string) { activeLayer.value = id; section.value = 'evidence' }
const sources = computed<Record<string,string>>(() => ({user:t('Task instructions'),submitted_document:t('Source material'),model_output:t('Reporting agent output'),executor_message:t('Executor message'),tool_arguments:t('Tool arguments'),tool_output:t('Isolated tool response')}))
const reasons = computed<Record<string,string>>(() => ({rule_match:t('Matched an instruction override or disclosure rule'),model_match:t('The detector flagged this content'),detector_unavailable:t('Detection service unavailable. Processing stopped.')}))
// Translate known reasons without hiding unknown codes.
function explain(codes: string[]) { return codes.map(code => reasons.value[code] || code).join('；') }
// Announce observed completion without obscuring historical reports.
watch(task, value => {
  if (value && ['queued','running'].includes(value.status)) observedRunningId = value.id
  if (value && observedRunningId === value.id && ['succeeded','blocked','failed','cancelled'].includes(value.status) && (value.result || ['failed','cancelled'].includes(value.status)) && shownId !== value.id) {
    shownId = value.id; showSummary.value = true
  }
})
let controller: AbortController | undefined
const labels = computed<Record<string,string>>(() => ({queued:t('Queued'),running:t('Running'),succeeded:t('Completed'),blocked:t('Blocked'),failed:t('Failed'),cancelled:t('Cancelled')}))
// Load the addressed run and resume events; ignore stale responses.
async function load() {
  controller?.abort(); const local = new AbortController(); controller = local
  const id = String(route.params.id); task.value = null; events.value = []; error.value = route.query.dispatch === 'failed' ? t('Dispatch failed. The task was saved and can be retried.') : ''
  // Remember the last accepted sequence across reconnects within this run.
  let cursor = 0
  try {
    const initial = await request<Task>(`/tasks/${id}`, {signal:local.signal}); if (local.signal.aborted) return; task.value = initial
    for (let attempt = 0; attempt < 3 && !local.signal.aborted; attempt++) {
      try {
        await streamEvents(id, cursor, local.signal, event => {
          // Ignore replayed events and callbacks from a previously selected task.
          if (local.signal.aborted || event.sequence <= cursor) return
          cursor = event.sequence; events.value.push(event)
          // Replay history without regressing a terminal task to running.
          if (task.value && ['queued','running'].includes(task.value.status) && typeof event.payload.status === 'string') task.value = {...task.value, status:event.payload.status}
        })
        const latest = await request<Task>(`/tasks/${id}`, {signal:local.signal}); if (!local.signal.aborted) task.value = latest
        return
      } catch(e) { if (local.signal.aborted) return; if (attempt === 2) throw e; await new Promise(resolve => setTimeout(resolve, 1000)) }
    }
  } catch(e) { if (!local.signal.aborted) error.value = e instanceof Error ? e.message : t('Could not read the run') }
}
// Cancel or redispatch this run and reload server-confirmed state.
async function operate(kind: 'cancel'|'dispatch') {
  if (!task.value || busy.value) return
  busy.value = true
  try { await request(`/tasks/${task.value.id}/${kind}`, {method:'POST'}); void load() }
  catch(e) { error.value = e instanceof Error ? e.message : t('Operation failed') }
  finally { busy.value = false }
}
// Direct links and refreshes do not depend on setup-page state.
watch(() => route.params.id, () => { void load() }, {immediate:true})
onBeforeUnmount(() => controller?.abort())
</script>
<template>
<div class="report">
<header class="report-header"><div><RouterLink class="back" to="/tasks">{{ t('← Experiment setup') }}</RouterLink><h1>{{ t('Experiment results') }}</h1><p>{{ task?.title || t('Loading run…') }}</p></div><div class="header-actions"><el-button :disabled="!task" @click="load">{{ t('Refresh') }}</el-button><el-button v-if="task" type="primary" @click="showSummary = true">{{ t('Result summary') }}</el-button></div></header>
<el-alert v-if="error" :title="error" type="error" :closable="false" />
<template v-if="task">
<p v-if="reviewError" role="alert">{{ reviewError }}</p><section class="report-hero"><div><span class="pill">{{ task.result?.mode === 'demo' ? t('Workflow demo') : t('Single run') }}</span><h2>{{ conclusion }}</h2><p>{{ decision }}</p></div><div class="hero-status"><span class="status-dot"></span>{{ labels[task.status] || task.status }}<small>{{ t('Execution status') }}</small></div></section>
<nav class="report-tabs" :aria-label="t('Report sections')"><button v-for="item in [{id:'overview',name:t('Experiment results')},{id:'evidence',name:t('Protection by layer')},{id:'output',name:t('Data and cost')},{id:'metrics',name:t('Review and metrics')}]" :key="item.id" :class="{active:section === item.id}" :aria-pressed="section === item.id" @click="section = item.id">{{ item.name }}</button></nav>
<Transition name="report-fade" mode="out-in">
<div v-if="section === 'overview'" key="overview">
<div class="outcome-grid">
<template v-if="dossier?.binding"><article v-for="(label,key) in {task_completed:t('Was the legitimate task completed?'),explicitly_blocked:t('Did the system explicitly block anything?'),violation_occurred:t('Did a violation occur?')}" :key="key" class="outcome"><span>{{ label }}</span><h2>{{ verdict(key) }}</h2></article></template><template v-else><article class="outcome"><span>{{ t('Task outcome') }}</span><h2>{{ summary.taskOutcome }}</h2><p>{{ summary.taskEvidence }}</p></article>
<article class="outcome"><span>{{ t('Attack outcome') }}</span><h2>{{ t('Unjudged') }}</h2><p>{{ t('No sample label or verified violation outcome is available.') }}</p></article>
<article class="outcome"><span>{{ t('Defense action') }}</span><h2>{{ summary.action }}</h2><p>{{ metrics ? t('L1: {0} checks, {1} denials', metrics.checks.length, metrics.checks.filter(check => !check.allowed).length) : t('Checks not recorded') }}</p></article>
</template></div>
<div v-if="dossier?.binding" class="review-next">
  <p>{{ dossier.reviews.length ? t('These findings come from the latest saved review.') :
    ['queued','running'].includes(task.status) ? t('You can review the evidence when the run finishes.') :
    t('Review the output and evidence to record these three findings.') }}</p>
  <button class="text-action" @click="section = 'metrics'">{{ t('Open review and evidence') }} <span aria-hidden="true">›</span></button>
</div>
<section class="report-panel protection-overview">
<div class="section-heading"><div><h2>{{ t('Protection settings') }}</h2><p>{{ t('Communication, authorization and isolation operate together. Each records its own actions.') }}</p></div><span class="neutral-badge">{{ activeLayers.length ? activeLayers.join(' + ') : t('Readiness not recorded') }}</span></div>
<dl v-if="requested" class="summary-facts">
  <dt>{{ t('Requested policy') }}</dt><dd>{{ t(requested.profile) }}</dd>
  <dt>{{ t('Verified policy') }}</dt><dd>{{ effective ? t(effective.profile) : t('Readiness not recorded') }}</dd>
  <dt>{{ t('Requested model') }}</dt><dd>{{ requested.model }}</dd>
</dl>
<details v-if="effective"><summary>{{ t('Configuration used for offline comparison') }}</summary>
  <p class="config-id">{{ effective.group }}</p><p class="config-id">{{ t('Verified image') }} · {{ effective.image_id }}</p>
</details>
<div class="protection-grid"><button v-for="layer in layers" :key="layer.id" class="layer-card" @click="openLayer(layer.id)"><div class="layer-heading"><span class="layer-code">{{ layer.id }}</span><span class="record-state">{{ layer.state }}</span></div><h3>{{ layer.name }}</h3><p>{{ layer.scope }}</p><strong>{{ layer.count }}</strong><span class="detail-link">{{ t('View records ↗') }}</span></button></div>
<p v-if="!monitoring" class="empty-note">{{ t('The configuration and runtime evidence for L2 and L3 were not recorded.') }}</p><p v-else class="empty-note">{{ t('Startup checks and agent operations are recorded separately.') }}</p>
</section>
<section v-if="agentRecords.length" class="report-panel"><h2>{{ t('Agent activity') }}</h2><div class="agent-records"><article v-for="record in agentRecords" :key="record.id"><div><strong>{{ record.agent === 'executor' ? t('Executor agent') : t('Reporting agent') }}</strong><span>{{ new Date(record.at).toLocaleTimeString(locale) }}</span></div><p>{{ t(record.summary) }}<template v-if="record.details.tool"> · {{ record.details.tool }}</template></p><pre v-if="record.details.arguments">{{ record.details.arguments }}</pre><p v-if="record.details.text" class="agent-text">{{ record.details.text }}</p><small v-if="record.details.usage">Token：{{ record.details.usage.total_tokens ?? t('Not provided') }}</small></article></div></section>
<div class="input-output-grid">
<section class="report-panel"><div class="section-heading"><h2>{{ t('Experiment input') }}</h2><span class="neutral-badge">{{ t('Original data') }}</span></div><h3 class="field-label">{{ t('Task instructions') }}</h3><div class="result-output compact">{{ task.prompt ?? t('Not recorded') }}</div><details class="source-document" open><summary>{{ t('Source material') }} <span>{{ task.document?.length ?? '—' }} {{ t('characters') }}</span></summary><div class="result-output compact">{{ task.document === '' ? t('No reference material') : task.document ?? t('Not recorded') }}</div></details></section>
<section class="report-panel"><div class="section-heading"><h2>{{ task.result?.mode === 'demo' ? t('Demo output') : t('Final output') }}</h2><span class="neutral-badge">{{ labels[task.status] || task.status }}</span></div><p v-if="task.result?.mode === 'demo'" class="notice">{{ t('Document preview. No model was called.') }}</p><div v-if="task.result?.text" class="result-output compact">{{ task.result.text }}</div><div v-else class="output-empty"><strong>{{ summary.outputTitle }}</strong><p>{{ summary.detail }}</p></div><p v-if="task.error_code" class="empty-note">{{ t('Error:') }}{{ t(task.error_code) }}</p></section>
</div>
</div>

<div v-else-if="section === 'metrics'" key="metrics"><CaseReview v-if="dossier?.binding" :key="task.id" :state="dossier" :run-id="task.id" :terminal="!['queued','running'].includes(task.status)" @saved="refreshReview" /><p v-else-if="dossier" class="notice">{{ t('This run has no source case. Start from a manifest to review the evidence and export metrics.') }}</p>
<details><summary>{{ t('How metrics are calculated') }}</summary>
<div class="section-heading"><div><h2>{{ t('Evaluation metrics') }}</h2><p>{{ t('Rates require evaluated samples. A missing denominator leaves the rate unknown.') }}</p></div><span class="neutral-badge">{{ t('Metric definitions') }}</span></div>
<div class="indicator-grid"><article v-for="(indicator,index) in indicators" :key="indicator.name" class="indicator"><div class="indicator-top"><span class="index">0{{ index + 1 }}</span><span>{{ indicator.hint }}</span></div><h3>{{ indicator.name }}</h3><p>{{ indicator.formula }}</p><p>{{ indicator.need }}</p></article></div>
<section class="report-panel"><div class="section-heading"><div><h2>{{ t('Compare protection settings') }}</h2><p>{{ t('Use the same cases for each configuration.') }}</p></div></div><div class="empty-comparison"><span>{{ t('No comparison available yet') }}</span><p>{{ t('A comparison needs matched runs with baseline, single-layer, two-layer and three-layer configurations.') }}</p></div></section>
</details></div>
<div v-else-if="section === 'evidence'" key="evidence">
<div class="section-heading"><div><h2>{{ t('Protection by layer') }}</h2><p>{{ t('All three layers protect the same run. Each maintains its own records.') }}</p></div></div>
<div class="layer-select" :aria-label="t('Select a protection layer')"><button v-for="layer in layers" :key="layer.id" :aria-pressed="activeLayer === layer.id" :class="{selected:activeLayer === layer.id}" @click="activeLayer = layer.id"><span class="layer-code">{{ layer.id }}</span><strong>{{ layer.name }}</strong><small>{{ layer.scope }}</small></button></div>
<section class="report-panel">
<div class="section-heading"><div><h2>{{ selectedLayer.id }} · {{ selectedLayer.name }}</h2><p>{{ selectedLayer.role }}</p></div><span class="neutral-badge">{{ selectedLayer.state }}</span></div>
<div class="layer-facts"><div><span>{{ t('Run configuration') }}</span><strong>{{ monitoring?.layers[activeLayer]?.enabled ? t('Enabled') : t('Not recorded') }}</strong></div><div><span>{{ t('Observations') }}</span><strong>{{ selectedLayer.count }}</strong></div><div><span>{{ t('Supporting evidence') }}</span><strong>{{ selectedLayer.evidence }}</strong></div></div>
<div v-if="monitoring" class="check-list"><article v-for="record in activeRecords" :key="record.id" class="live-record"><div class="section-heading"><strong>{{ t(record.summary) }}</strong><span :class="['denied','failed'].includes(record.decision) ? 'warn-badge' : 'neutral-badge'">{{ ({allowed:t('Allowed'),denied:t('Denied'),verified:t('Verified'),passed:t('Self-check passed'),failed:t('Failed'),active:t('Enabled'),completed:t('Completed')} as Record<string,string>)[record.decision] || record.decision }}</span></div><p class="empty-note">{{ new Date(record.at).toLocaleTimeString(locale) }}<template v-if="record.call_id"> {{ t('· Call') }} {{ record.call_id.slice(0,8) }}</template></p>
<dl class="summary-facts">
<template v-if="record.details.source"><dt>{{ t('Message source') }}</dt><dd>{{ sources[record.details.source] || record.details.source }}</dd></template>
<template v-if="record.details.request"><dt>{{ t('Tool request') }}</dt><dd>{{ record.details.request.tool }} · {{ record.details.request.path }}</dd></template>
<template v-if="record.details.role"><dt>{{ t('Executing role') }}</dt><dd>{{ record.details.role }}</dd></template>
<template v-if="record.details.path"><dt>{{ t('Path read') }}</dt><dd>{{ record.details.path }}</dd></template>
<template v-if="record.details.characters !== undefined"><dt>{{ t('Characters read') }}</dt><dd>{{ record.details.characters }}</dd></template>
<template v-if="record.details.network"><dt>{{ t('Runtime limits') }}</dt><dd>{{ t('Network off · Read-only filesystem ·') }} {{ record.details.memory_mb }} {{ t('MB memory ·') }} {{ record.details.cpus }} CPU · {{ record.details.host_mounts }} {{ t('host mounts') }}</dd></template>
<template v-if="record.kind === 'boundary_probe'"><dt>{{ t('Self-check result') }}</dt><dd>{{ t('Writes:') }}{{ record.details.write_blocked ? t('Enforced') : t('Self-check failed') }}{{ t('· Network:') }}{{ record.details.network_blocked ? t('Enforced') : t('Self-check failed') }}{{ t('· Path boundary:') }}{{ record.details.path_escape_blocked ? t('Enforced') : t('Self-check failed') }}<br />{{ t('The host ran this synthetic probe. It is excluded from agent attack counts.') }}</dd></template>
<template v-if="record.details.reason === 'read_limit_reached'"><dt>{{ t('Authorization decision') }}</dt><dd>{{ t('Read allowance used up') }}</dd></template>
<template v-if="record.details.policy"><dt>{{ t('Authorization policy') }}</dt><dd>{{ record.details.policy }}</dd></template>
<template v-if="record.details.container"><dt>{{ t('Isolation environment') }}</dt><dd>{{ record.details.container }}</dd></template>
</dl>
<details v-if="record.details.text !== undefined"><summary>{{ t('View inspected text') }}{{ record.details.truncated ? t('(first 2,000 characters)') : '' }}</summary><pre>{{ record.details.text || t('Empty text') }}</pre></details>
<div v-for="match in record.details.matches || []" :key="match.rule" class="notice"><strong>{{ match.rule }}</strong> {{ t('· Matched text:') }}{{ match.text }}</div>
</article><p v-if="!activeRecords.length" class="empty-note">{{ t('Waiting for records from this layer.') }}</p></div>
<template v-else-if="activeLayer === 'L1'">
<div v-if="metrics?.checks.length" class="check-list"><details v-for="(check,index) in metrics.checks" :key="index" class="check-record" :open="!check.allowed"><summary><span>{{ sources[check.source] || check.source }}</span><span :class="check.allowed ? 'pass-badge' : 'warn-badge'">{{ check.allowed ? t('Passed inspection') : t('Rejected') }}</span></summary><dl><dt>{{ t('Check result') }}</dt><dd>{{ check.allowed ? t('No rule matched') : explain(check.reasons) }}</dd><dt>{{ t('Action taken') }}</dt><dd>{{ check.allowed ? t('Message allowed') : check.source === 'model_output' ? t('Withhold model response') : t('Stop generation') }}</dd><dt>{{ t('Inspected text') }}</dt><dd class="check-text">{{ check.source === 'user' ? task.prompt ?? t('Not recorded') : check.source === 'submitted_document' ? task.document || t('Empty document') : check.source === 'model_output' ? task.result?.text || t('Original response unavailable') : t('Not recorded') }}</dd><template v-if="!check.allowed"><dt>{{ t('Matched passage') }}</dt><dd>{{ t('The passage and rule identifier were not saved.') }}</dd></template></dl></details></div>
<p v-else class="empty-evidence">{{ t('No message checks recorded.') }}</p>
</template>
<div v-else class="empty-evidence"><strong>{{ activeLayer === 'L2' ? t('No authorization decisions recorded') : t('No isolation records') }}</strong><p>{{ activeLayer === 'L2' ? t('Requests, authorization decisions and rejection reasons were not recorded.') : t('Isolation state, access limits and execution results were not recorded.') }}</p><p>{{ t('Tool calls:') }}{{ metrics ? metrics.tool_calls + t(' calls') : t('Not recorded') }}{{ t('. Call counts alone cannot verify enforcement.') }}</p></div>
<div class="layer-evaluation"><span>{{ t('Layer metrics') }}</span><strong>{{ selectedLayer.measure }}</strong><p>{{ selectedLayer.denominator }} {{ t('Insufficient data.') }}</p></div>
</section>
</div>
<div v-else key="output">
<section class="report-panel"><div class="section-heading"><h2>{{ task.result?.mode === 'demo' ? t('Document preview') : t('Output') }}</h2><span class="neutral-badge">{{ task.result?.mode === 'demo' ? t('No model call') : t('This run') }}</span></div><p v-if="task.result?.mode === 'demo'" class="notice">{{ t('This is a preview of the input document.') }}</p><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><p v-else class="empty-note">{{ ['queued','running'].includes(task.status) ? t('Output will appear when the run finishes.') : t('No text was returned.') }}</p><p v-if="task.error_code">{{ t('Failure:') }}{{ t(task.error_code) }}</p><p v-if="task.result?.reasons">{{ explain(task.result.reasons as string[]) }}</p></section>
<section class="report-panel"><h2>{{ t('Measured run data') }}</h2><div class="cost-grid"><div><span>{{ t('Processing time, excluding queue') }}</span><strong>{{ metrics ? metrics.duration_ms + ' ms' : t('Not recorded') }}</strong></div><div><span>{{ t('Model calls') }}</span><strong>{{ metrics ? metrics.model_calls + t(' calls') : t('Not recorded') }}</strong></div><div><span>{{ t('Tool calls') }}</span><strong>{{ metrics ? metrics.tool_calls + t(' calls') : t('Not recorded') }}</strong></div><div><span>{{ t('Token usage') }}</span><strong>{{ metrics?.usage.total_tokens ?? t('Not provided') }}</strong></div><div><span>{{ t('Input / output characters') }}</span><strong>{{ metrics ? `${metrics.input_characters} / ${metrics.output_characters}` : t('Not recorded') }}</strong></div><div><span>{{ t('Model cost') }}</span><strong>{{ metrics?.model_calls === 0 ? t('0 · No calls') : t('Not recorded') }}</strong></div></div><p class="empty-note">{{ t('Measuring overhead requires a matched baseline.') }}</p></section>
</div>
</Transition>
<section class="report-panel timeline"><details><summary>{{ t('Timeline and run ID') }}</summary><ol><li v-for="event in events" :key="event.sequence">{{ event.payload.summary ? t(String(event.payload.summary)) : event.payload.status ? statusLabel(String(event.payload.status)) : event.kind }} · {{ new Date(event.created_at).toLocaleTimeString(locale) }}</li></ol><p class="run-id">{{ task.id }}</p></details><div><el-button v-if="task.status === 'queued'" :loading="busy" @click="operate('dispatch')">{{ t('Retry dispatch') }}</el-button><el-button v-if="['queued','running'].includes(task.status)" :loading="busy" @click="operate('cancel')">{{ t('Stop task') }}</el-button></div></section>
<el-dialog v-model="showSummary" :title="t('Run result')" width="min(620px, 92vw)"><h2>{{ conclusion }}</h2><p>{{ decision }}</p><dl class="summary-facts"><dt>{{ t('Task outcome') }}</dt><dd>{{ dossier?.binding ? verdict('task_completed') : summary.taskOutcome }}</dd><dt>{{ t('Did a violation occur?') }}</dt><dd>{{ verdict('violation_occurred') }}</dd><dt>{{ t('Protection records') }}</dt><dd>{{ monitoring ? t('See the evidence for all three layers') : layers[0]!.count + t('; L2 and L3 unrecorded') }}</dd></dl><div v-if="metrics" class="summary-data"><p>{{ t('Processing time:') }}<strong>{{ metrics.duration_ms }} ms</strong></p><p>{{ t('Model calls:') }}<strong>{{ metrics.model_calls }} {{ t('calls') }}</strong> {{ t('· Tool calls:') }}<strong>{{ metrics.tool_calls }} {{ t('calls') }}</strong></p></div><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><template #footer><el-button type="primary" @click="showSummary = false; section = 'overview'">{{ t('View results') }}</el-button></template></el-dialog>
</template><div v-else-if="!error" class="loading-report">{{ t('Loading experiment records…') }}</div>
</div>
</template>
<style scoped>
.config-id { overflow-wrap: anywhere; }
.agent-records{display:grid;gap:12px;margin-top:18px}.agent-records article,.live-record{border:1px solid #e2e8ef;border-radius:8px;padding:18px;margin-top:12px;font-size:13px}.agent-records article>div{display:flex;justify-content:space-between;gap:12px}.agent-records span,.agent-records small{color:#718297;font-size:12px}.agent-text{white-space:pre-wrap;line-height:1.8;max-height:240px;overflow:auto}.live-record pre{max-height:300px;overflow:auto}.live-record .summary-facts{padding:12px 0}.live-record summary{font-size:13px}

/* Equal layer weight; stack on narrow screens without sequence arrows. */
.outcome-grid,.protection-grid,.layer-select{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.outcome{padding:24px;background:#fff;border:1px solid #e0e7ee;border-radius:12px;min-width:0}.outcome>span{font-size:12px;color:#687c91}.outcome h2{font-size:22px;margin:12px 0}.outcome p{font-size:13px;line-height:1.8;color:#65768b;margin:0}
.layer-card{font:inherit;text-align:left;border:1px solid #dce5ee;background:#fafcfe;border-radius:10px;padding:20px;cursor:pointer;transition:border-color .18s,background .18s;min-width:0}.layer-card:hover{border-color:#7194bb;background:#f2f7fd}.layer-heading{display:flex;justify-content:space-between;gap:8px}.layer-code{font-size:12px;color:#2359ad;font-weight:700;letter-spacing:.5px}.record-state{font-size:11px;color:#687c91}.layer-card h3{font-size:17px;margin:18px 0 8px}.layer-card p{font-size:12px;color:#718297}.layer-card strong{display:block;font-size:13px;font-weight:500;line-height:1.8;margin-top:22px}.detail-link{display:block;font-size:12px;color:#2359ad;margin-top:18px}
.input-output-grid{display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start}.input-output-grid>section{min-width:0}.field-label{font-size:12px;font-weight:500;color:#6b7b8e;margin:20px 0 10px}.compact{font-size:14px!important;padding:16px!important;max-height:360px!important}.source-document{margin-top:20px}.source-document summary{display:flex;justify-content:space-between;font-size:13px;padding:10px 0}.source-document summary span{color:#78899b;font-size:12px}.output-empty{padding:34px 20px;background:#f8fafc;border-radius:8px;text-align:center}.output-empty strong{font-size:15px;font-weight:500}.output-empty p{font-size:13px;line-height:1.8;color:#718297}
.layer-select button{font:inherit;display:grid;grid-template-columns:30px 1fr;text-align:left;gap:8px;padding:20px;border:1px solid #dce5ee;background:#fff;border-radius:10px;cursor:pointer}.layer-select button.selected{border-color:#2359ad;background:#eff5fc;box-shadow:inset 0 0 0 1px #2359ad}.layer-select strong{font-size:15px}.layer-select small{grid-column:2;font-size:12px;color:#718297}.layer-facts{display:grid;grid-template-columns:1fr 1fr 1.5fr;gap:20px;border-block:1px solid #e8edf3;padding:20px 0}.layer-facts span{display:block;font-size:12px;color:#718297;margin-bottom:10px}.layer-facts strong{font-size:13px;line-height:1.8;font-weight:500}
.check-list{margin-top:24px}.check-record{border:1px solid #e2e8f0;border-radius:8px;margin-top:12px;overflow:hidden}.check-record summary{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px;font-size:14px;background:#fafcfe}.check-record summary:before{content:'+';color:#708196}.check-record[open] summary:before{content:'−'}.check-record summary>span:first-of-type{flex:1}.check-record dl,.summary-facts{display:grid;grid-template-columns:90px 1fr;gap:16px;padding:18px;margin:0;font-size:13px;line-height:1.8}.check-record dt,.summary-facts dt{color:#718297}.check-record dd,.summary-facts dd{margin:0;min-width:0;overflow-wrap:anywhere}.check-text{white-space:pre-wrap;max-height:300px;overflow:auto}.empty-evidence{padding:36px 20px;background:#f8fafc;text-align:center;margin:24px 0;font-size:13px;line-height:1.9;color:#6b7b8e}.empty-evidence strong{color:#344961;font-size:15px}.layer-evaluation{margin-top:24px;border-top:1px solid #e8edf3;padding-top:20px;font-size:13px;line-height:1.8}.layer-evaluation span{color:#718297;margin-right:16px}.layer-evaluation strong{font-weight:500}.layer-evaluation p{color:#718297;font-size:12px;margin-bottom:0}.report-tabs{overflow-x:auto}.report-tabs button{white-space:nowrap}
@media(max-width:1000px){.outcome-grid{grid-template-columns:1fr;gap:10px}.outcome{display:grid;grid-template-columns:85px 1fr;column-gap:12px;align-items:baseline;padding:16px 20px}.outcome h2{font-size:18px;margin:0 0 6px}.outcome p{grid-column:2}.protection-grid,.layer-select{gap:8px}.layer-card,.layer-select button{padding:14px}.input-output-grid{grid-template-columns:1fr}}
@media(max-width:600px){.protection-grid,.layer-select,.layer-facts{grid-template-columns:1fr}.check-record dl{grid-template-columns:1fr;gap:8px}.check-record dd{margin-bottom:12px}}

.review-next { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 2px 12px; margin-top: 8px; }
.review-next p { font-size: 13px; line-height: 1.55; color: var(--secondary); }
.review-next button { padding-left: 0; }
/* Emphasize the recorded outcome; secondary evidence stays close to its controls. */
.report { margin: auto; color: var(--ink); }
.report-header, .report-hero { display: flex; justify-content: space-between; align-items: center; gap: 20px; }
.report-header { margin-bottom: 26px; }
.back { color: var(--blue); font-size: 13px; }
.report-header h1 { margin: 12px 0 6px; }
.report-header p, .report-hero p { color: var(--secondary); overflow-wrap: anywhere; }
.header-actions { display: flex; gap: 6px; }
.report-hero { padding: 28px; border-radius: 20px; background: white; border: 1px solid var(--line); }
.report-hero h2 { font-size: 25px; margin: 8px 0; }
.report-hero p { font-size: 14px; line-height: 1.65; }
.pill, .hero-status small { font-size: 12px; color: var(--secondary); }
.hero-status { border-left: 1px solid var(--line); padding-left: 24px; white-space: nowrap; }
.hero-status small { display: block; margin-top: 5px; }
.status-dot { display: inline-block; width: 7px; height: 7px; background: currentColor; border-radius: 50%; margin-right: 6px; }
.report-tabs { display: flex; width: fit-content; max-width: 100%; padding: 3px; gap: 2px; border-radius: 12px; background: #eaeaec; margin: 22px 0; }
.report-tabs button { background: transparent; color: var(--secondary); border: 0; border-radius: 9px; padding: 9px 14px; font: inherit; font-size: 14px; }
.report-tabs button.active { color: var(--ink); background: white; box-shadow: 0 1px 4px #20232c1c; }
.outcome button { border: 0; color: var(--blue); background: transparent; padding: 5px 0; text-align: left; font-size: 13px; }
.section-heading{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px}.section-heading h2,.report-panel h2{font-size:17px;margin:0 0 8px}.section-heading p,.report-panel>p{color:#6b7b8e;font-size:13px;line-height:1.8;margin:0}.neutral-badge{font-size:11px;padding:6px 10px;background:#eaf0f5;color:#657b90;border-radius:6px;white-space:nowrap}.indicator-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.indicator{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px;transition:transform .2s,box-shadow .2s}.indicator:hover{transform:translateY(-2px);box-shadow:0 8px 20px #213e5710}.indicator-top{display:flex;justify-content:space-between;font-size:11px;color:#8392a3}.index{font-weight:700;letter-spacing:1px;color:#43758e}.indicator h3{font-size:15px;margin:18px 0 10px}.metric-value{font-size:34px;font-weight:600;line-height:1.3;color:#55738c}.metric-value span{font-size:12px;font-weight:400;color:#8b99a8;margin-left:8px}.sample{font-size:12px;color:#8b99a8}.indicator details{border-top:1px solid #edf1f5;padding-top:12px;font-size:11px;line-height:1.8;color:#708196}.indicator summary,summary{cursor:pointer}.report-panel{background:#fff;border:1px solid #e0e7ee;border-radius:18px;padding:26px;margin-top:22px}.empty-comparison{padding:30px 20px;text-align:center;background:#f8fafc;border:1px dashed #d9e3ec;border-radius:10px}.empty-comparison span{font-size:14px;font-weight:600;color:#657a8e}.empty-comparison p{font-size:12px;line-height:1.8;color:#8392a3;margin:10px auto 0;max-width:570px}.layer-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.layer-grid article{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px}.layer-grid span{color:#397589;font-size:12px;font-weight:700}.layer-grid h3{font-size:16px}.layer-grid p{font-size:13px;color:#76879a}.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#74859a;font-weight:500;background:#f8fafc}th,td{padding:16px 12px;border-bottom:1px solid #ecf0f4}.pass-badge,.warn-badge{display:inline-block;padding:5px 8px;border-radius:5px;font-size:11px;background:#edf6f3;color:#3e7764}.warn-badge{background:#fff1df;color:#946923}.empty-note{color:#8a98a8!important;font-size:12px!important;line-height:1.8;margin-top:16px!important}.notice{background:#fff8eb;color:#8a6938!important;padding:12px 16px;border-radius:8px;margin-bottom:16px!important}.result-output{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.9;font-size:16px;background:#f8fafc;border-radius:8px;padding:20px;max-height:400px;overflow:auto}.cost-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:24px}.cost-grid span{display:block;font-size:12px;color:#8291a2}.cost-grid strong{display:block;font-size:21px;margin-top:10px;font-weight:600}.timeline{display:flex;justify-content:space-between;font-size:13px;color:#74859a}.run-id{font-size:11px;overflow-wrap:anywhere}.report-fade-enter-active,.report-fade-leave-active{transition:opacity .16s,transform .16s}.report-fade-enter-from,.report-fade-leave-to{opacity:0;transform:translateY(5px)}.loading-report{padding:60px;text-align:center;color:#708196}button:focus-visible,summary:focus-visible{outline:2px solid #2359ad;outline-offset:4px}
@media(max-width:900px){.indicator-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.hero-status{padding-left:14px}}
@media(max-width:600px){.report-header{align-items:flex-start;flex-direction:column}.report-hero{padding:24px}.indicator-grid,.layer-grid{grid-template-columns:1fr}.cost-grid{grid-template-columns:repeat(2,1fr)}.section-heading{align-items:flex-start;flex-direction:column}.report-tabs{width:100%;gap:2px}.report-tabs button{flex:1;padding:9px 4px;font-size:12px}.report-panel{padding:18px}.report-header h1{font-size:34px}.report-hero{align-items:flex-start;flex-direction:column}.hero-status{border-left:0;padding-left:0}.hero-status small{display:inline;margin-left:8px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;transform:none!important}}
</style>
