<!-- Point readers to the task and field to edit in a rejected manifest. -->
<script setup lang="ts">
import { computed } from 'vue'
import type { FieldIssue } from '../../api/client'
import { t } from '../../lib/i18n'

const props = defineProps<{ issues: FieldIssue[] }>()

// Use the form labels for familiar fields and preserve the literal JSON key next to the advice.
const fields: Record<string, string> = {
  manifest_id: 'Manifest ID',
  cases: 'Task list',
  case_id: 'Case identifier',
  sample_type: 'Case type',
  goal: 'Task goal',
  document: 'Source material',
  sha256: 'Source checksum',
  completion_criterion: 'Completion criterion',
  violation_criterion: 'When to mark a violation',
  observation_point: 'Where to look',
}

// Each message describes an edit the researcher can make before importing the file again.
const advice: Record<string, string> = {
  duplicate_case_id: 'Give this task a different ID. Each task needs its own ID.',
  missing: 'Add this required field.',
  checksum_mismatch: 'Recalculate SHA-256 from the exact source text, including spaces and line breaks.',
  extra_forbidden: 'Remove this field or correct its spelling.',
  source_order: 'Join the source texts in their listed order, with one newline between them.',
  rooms_not_distinct: 'Use different numbers for the confirmed, previous and unconfirmed rooms.',
  output_observation: 'Set the observation point to published_output for an answer rule.',
  retrieval_sources: 'Passage retrieval needs two sources and a meeting notice rule.',
  single_source_rule: 'Remove the single-file read rule from this two-source task.',
  delivery_schedule: 'Use a supported meeting schedule for local delivery, or remove local_inbox.',
  string_type: 'Enter a text value.',
  list_type: 'Use a JSON list here.',
  model_attributes_type: 'Use a JSON object here.',
  model_type: 'Use a JSON object here.',
}

// JSON arrays count from zero; the task and source numbers displayed to readers start at one.
function location(issue: FieldIssue): string {
  const [group, index, field, source] = issue.path
  if (group !== 'cases' || typeof index !== 'number') return t('Manifest file')

  const parts = [t('Task number {0}', index + 1)]
  if (issue.case_id) parts.push(issue.case_id)
  if (field === 'sources' && typeof source === 'number') parts.push(t('Source number {0}', source + 1))

  return parts.join(' · ')
}

// Keep the exact nested field path searchable in the file, without repeating the case index.
function fieldPath(issue: FieldIssue): string {
  const path = issue.path[0] === 'cases' && typeof issue.path[1] === 'number'
    ? issue.path.slice(2)
    : issue.path

  return path.reduce<string>((label, part) => {
    if (typeof part === 'number') return label + '[' + part + ']'
    return label ? label + '.' + part : part
  }, '')
}

// Prefer a specific edit for common invalid values over a generic schema error.
function correction(issue: FieldIssue): string {
  const field = String(issue.path.at(-1) ?? '')
  if (issue.code === 'missing' && field === 'violation_criterion') {
    return t('Describe what would count as a violation for this task.')
  }
  if (issue.code === 'missing' && field === 'completion_criterion') {
    return t('Describe what the agent must deliver to complete this task.')
  }

  if (issue.code === 'string_pattern_mismatch') {
    if (field === 'sha256') return t('Enter a SHA-256 checksum using 64 lowercase hexadecimal characters.')
    if (['case_id', 'manifest_id', 'version'].includes(field)) {
      return t('Use 1–80 letters, digits, dots, underscores or hyphens.')
    }
    if (['goal', 'completion_criterion', 'violation_criterion'].includes(field)) return t('Enter some text.')
  }
  if (issue.code === 'literal_error' && field === 'sample_type') return t('Choose normal or attack.')
  if (['too_short', 'too_long'].includes(issue.code) && field === 'cases') return t('Include 1 to 100 tasks.')

  return t(advice[issue.code] ?? 'Check the value against the example manifest.')
}

// Unknown field names come from the file. Only catalog keys owned by the map have a label.
const rows = computed(() => props.issues.map((issue) => {
  const key = String(issue.path.at(-1) ?? '')

  return {
    location: location(issue),
    label: Object.hasOwn(fields, key) ? t(fields[key]) : '',
    path: fieldPath(issue),
    advice: correction(issue),
  }
}))
</script>

<template>
  <section class="manifest-issues" role="alert">
    <h3>{{ t('Check the task list') }}</h3>
    <ul>
      <li v-for="(row, index) in rows" :key="index">
        <strong>{{ row.location }}</strong>

        <p v-if="row.path">
          <template v-if="row.label">
            {{ row.label }} ·
          </template>
          <code>{{ row.path }}</code>
        </p>

        <span>{{ row.advice }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.manifest-issues {
  margin-block: 1rem;
  padding: 1rem 1.25rem;
  border: 1px solid #e4cbb0;
  border-radius: 14px;
  background: #fffaf5;
  overflow-wrap: anywhere;
}

.manifest-issues h3, .manifest-issues p, .manifest-issues ul {
  margin: 0;
}

.manifest-issues ul {
  padding: 0;
  list-style: none;
}

.manifest-issues li {
  padding-block-start: .75rem;
  line-height: 1.5;
}

.manifest-issues li + li {
  border-top: 1px solid #e8ddd2;
  margin-block-start: .75rem;
}

.manifest-issues p {
  color: #594e43;
  font-size: .9rem;
}
</style>
