<!-- Introduce the experiment through a concrete example or the user's own question. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'

const props = defineProps<{ mode: 'single' | 'manifest' | 'compare'; hasDraft: boolean }>()

// Describe what the selected workflow will actually preview before a run starts.
const descriptions = {
  single: {
    example: 'The room has changed. Can the AI find the right one from two notices? The files are ready.',
    write: 'Ask your own question. If the answer is in a document, attach it for the AI to read.',
  },
  manifest: {
    example: 'Try two meeting tasks, one with ordinary material and one with risky material.',
    write: 'Write several tasks or import a task list. You can run one task or the whole list.',
  },
  compare: {
    example: 'Try the same meeting task with different safeguards and compare the results.',
    write: 'Write or import a task, then choose the safeguards you want to compare.',
  },
} as const
const emit = defineEmits<{ example: []; write: [] }>()
</script>

<template>
  <section class="start-choices" :aria-label="t('Choose how to start')">
    <button class="choice example" type="button" @click="emit('example')">
      <span class="paper-scene" aria-hidden="true">
        <i class="sheet original"></i><i class="sheet change"></i>
      </span>
      <strong>{{ t('Try the meeting example') }}</strong>
      <span class="description">{{ t(descriptions[props.mode].example) }}</span>
      <span class="action">{{ t('Open example') }} <i aria-hidden="true">→</i></span>
    </button>

    <button class="choice custom" type="button" @click="emit('write')">
      <span class="writing-scene" aria-hidden="true"><i></i></span>
      <strong>{{ t(hasDraft ? 'Continue my task' : 'Write my own task') }}</strong>
      <span class="description">{{ t(descriptions[props.mode].write) }}</span>
      <span class="action">{{ t(hasDraft ? 'Return to draft' : 'Start writing') }} <i aria-hidden="true">→</i></span>
    </button>
  </section>
</template>

<style scoped>
.start-choices {
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  gap: 18px;
}

.choice {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
  padding: clamp(22px, 3vw, 36px);
  border: 1px solid #dcdfe5;
  border-radius: 20px;
  background: white;
  color: #222834;
  text-align: start;
  cursor: pointer;
  transition: box-shadow .18s, border-color .18s;
}

.choice:hover, .choice:focus-visible {
  border-color: #829cc4;
  box-shadow: 0 6px 24px #25385812;
}

.choice.example {
  background: linear-gradient(125deg, #edf4ff, #f6faff);
  border-color: #cdddf2;
}

.choice strong {
  font-size: clamp(21px, 2.1vw, 27px);
  font-weight: 620;
  letter-spacing: -.035em;
}

.description {
  max-width: 38ch;
  color: #505c6c;
  font-size: 15px;
  line-height: 1.65;
}

.action {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  margin-top: auto;
  padding-top: 12px;
  color: #184e91;
  font-weight: 600;
}

.action i { font-style: normal; }

/* A pair of notices and a blank note distinguish the paths even without color. */
.paper-scene, .writing-scene {
  position: relative;
  display: block;
  width: 64px;
  height: 51px;
  margin-bottom: 6px;
}

.sheet, .writing-scene i {
  position: absolute;
  width: 30px;
  height: 37px;
  top: 5px;
  left: 7px;
  border: 1px solid #bed0e8;
  border-radius: 5px;
  background: #fff;
  box-shadow: 0 3px 8px #24466415;
}

.sheet::before, .writing-scene i::before {
  position: absolute;
  inset: 10px 6px auto;
  height: 2px;
  background: #a4b8d4;
  box-shadow: 0 5px #d2ddeb, 0 10px #d2ddeb;
  content: '';
}

.original { transform: rotate(-13deg); }
.change { top: 9px; left: 22px; transform: rotate(9deg); }
.writing-scene i { left: 3px; width: 38px; border-color: #ccd3db; }
.writing-scene::after {
  position: absolute;
  width: 5px;
  height: 27px;
  top: 12px;
  left: 32px;
  border: 1px solid white;
  border-radius: 3px;
  background: #687f9e;
  transform: rotate(38deg);
  content: '';
}

@media (max-width: 660px) {
  .start-choices { grid-template-columns: 1fr; gap: 12px; }
  .choice { position: relative; padding: 20px 18px 18px 86px; gap: 5px; }
  .paper-scene, .writing-scene { position: absolute; top: 18px; left: 14px; }
  .description { font-size: 14px; }
  .action { padding-top: 6px; }
}

@media (prefers-reduced-motion: reduce) {
  .choice { transition: none; }
}
</style>
