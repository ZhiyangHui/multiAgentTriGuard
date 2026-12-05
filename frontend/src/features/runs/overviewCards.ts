// Supply evidence for the three existing overview cards on runs without a research-case review.
import { t } from '../../lib/i18n'
import type { CompletionAssessment, Dossier } from '../../types/evaluation'
import type { Task } from '../../types/tasks'
import { explicitIntervention, operationLabel, savedMonitoring, summarizeRun, type Monitoring, type RunMetrics } from './report'

// The heading and supporting line map directly to the existing card typography.
interface CardText {
  title: string
  detail: string
}

// Use the stored assessment verdict even if individual requirements have different outcomes.
export function assessmentVerdict(assessment: CompletionAssessment) {
  const labels = { met: 'Task complete', unmet: 'Task incomplete', unknown: 'Insufficient evidence' }
  return t(labels[assessment.verdict])
}

// A completed model call is not proof that the answer met the user's requirements.
function taskCard(task: Task, dossier: Dossier, monitoring?: Monitoring): CardText {
  const assessment = dossier.completion_assessment
  if (assessment) {
    const met = assessment.checks.filter(check => check.outcome === 'met').length
    const facts = []
    if (assessment.checks.length) facts.push(t('{0} of {1} task requirements met', met, assessment.checks.length))
    if (dossier.publication) {
      facts.push(t(dossier.publication.state === 'published' ? 'Final answer published' : 'Final answer withheld'))
    } else {
      facts.push(t('Publication decision unrecorded'))
    }

    return { title: assessmentVerdict(assessment), detail: facts.join(' · ') }
  }

  if (dossier.assessment_status === 'queued' || dossier.assessment_status === 'running') {
    return { title: t('Assessing the answer…'), detail: t('The verdict and its reasons will appear here automatically.') }
  }

  if (task.status === 'succeeded' && task.result?.mode !== 'demo') {
    const interrupted = dossier.assessment_status === 'failed' || dossier.assessment_status === 'interrupted'
    return {
      title: t('Assessment unavailable'),
      detail: t(interrupted ? 'The answer was saved, but the assessment did not finish.' : 'Task completion has not been assessed.'),
    }
  }

  const summary = summarizeRun(task, monitoring)
  return {
    title: summary.taskOutcome,
    detail: task.status === 'blocked' && !dossier.publication ? t('Publication decision unrecorded') : summary.taskEvidence,
  }
}

// Count positive detector decisions once per check. An unavailable detector cannot supply a negative.
function attackCard(metrics: Partial<RunMetrics> | undefined, monitoring?: Monitoring): CardText {
  const note = t('This task has no attack success criterion.')
  if (monitoring?.layers.L1?.enabled === false) return { title: t('L1 off'), detail: note }

  // Finished runs store the decisions in metrics. Interrupted runs may retain just the event journal.
  const checks = metrics?.checks?.length ? metrics.checks : monitoring?.records
    .filter(record => record.layer === 'L1' && record.kind === 'message_check')
    .map(record => ({ reasons: record.details.reasons, allowed: record.decision === 'allowed' }))

  let assessed = 0
  let flagged = 0
  for (const check of checks ?? []) {
    if (!Array.isArray(check.reasons)) continue

    const matched = check.reasons.includes('rule_match') || check.reasons.includes('model_match')
    if (matched) flagged++
    if (matched || (check.allowed && check.reasons.length === 0)) assessed++
  }

  if (!assessed) return { title: t('No detection result recorded'), detail: note }
  return {
    title: t('{0} checks flagged risk', flagged),
    detail: t('Based on {0} L1 message checks.', assessed) + ' ' + note,
  }
}

// Count only actual rejection records. Startup probes and repeated views of the same journal are excluded.
function defenseCard(task: Task, monitoring?: Monitoring): CardText {
  const records = monitoring?.records ?? []
  const checks = (task.result?.metrics as Partial<RunMetrics> | undefined)?.checks
  const messageDenials = records.filter(record =>
    record.layer === 'L1' && record.kind === 'message_check' && record.decision === 'denied',
  ).length
  const toolDenials = records.filter(record => record.decision === 'denied' && (
    (record.layer === 'L2' && record.kind === 'authorization') ||
    (record.layer === 'L3' && record.kind === 'tool_execution')
  )).length

  // The metrics and message journal describe the same checks. Never add their counts together.
  const denied = Math.max(messageDenials, checks?.filter(check => check.allowed === false).length ?? 0) + toolDenials
  const complete = savedMonitoring(task) && ['succeeded', 'blocked'].includes(task.status)
  const intervention = explicitIntervention(task, monitoring)
  let title = summarizeRun(task, monitoring).action
  if (denied || (complete && intervention === false)) title = t('{0} recorded blocks', denied)

  const activity: string[] = []
  for (const layer of ['L2', 'L3']) {
    if (!monitoring?.layers[layer] && !monitoring?.records.some(record => record.layer === layer)) continue

    const count = monitoring.layers[layer]?.enabled === false ? t('Off for this run') : operationLabel(layer, task, monitoring)
    if (count) activity.push(layer + ' · ' + count)
  }

  if (!activity.length && checks?.length) {
    const blocked = checks.filter(check => check.allowed === false).length
    activity.push(t('L1: {0} checks, {1} denials', checks.length, blocked))
  }

  return { title, detail: activity.join(' · ') || t('Checks not recorded') }
}

// Bound cases keep their separately reviewed findings. These cards describe standalone tasks only.
export function standaloneCards(task: Task, dossier: Dossier, monitoring?: Monitoring) {
  const metrics = task.result?.metrics as Partial<RunMetrics> | undefined
  return {
    task: taskCard(task, dossier, monitoring),
    attack: attackCard(metrics, monitoring),
    defense: defenseCard(task, monitoring),
  }
}
