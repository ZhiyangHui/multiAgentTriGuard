// Translate saved evidence into report labels while preserving unknown judgments.
import type { Task, TaskEvent } from '../../types/tasks'

/** 已保存的运行测量；检查记录目前来自 L1。 / Saved runtime measurements; checks currently originate from L1. */
export interface RunMetrics {
  duration_ms: number
  input_characters: number
  output_characters: number
  model_calls: number
  tool_calls: number
  checks: Array<{source: string; allowed: boolean; reasons: string[]}>
  usage: Record<string, number>
}

/** 一条宿主生成的监测记录，不包含模型内部推理。 / Host-generated evidence without internal model reasoning. */
export interface MonitorRecord {
  id: string; at: string; layer: string; kind: string; decision: string; summary: string;
  call_id?: string | null; agent?: string | null; details: Record<string, any>;
}
/** 按运行保存的防护快照，历史记录可能不存在。 / Per-run controls snapshot, absent from legacy runs. */
export interface Monitoring {
  version: number; workflow: string; blocked_layer?: string | null;
  layers: Record<string, {enabled: boolean; state: string}>; records: MonitorRecord[];
}
/** 优先使用完整结果，运行中使用事件流；不能回填历史防护状态。 / Prefer final evidence, using live events without backfilling legacy control states. */
export function readMonitoring(task: Task | null, events: TaskEvent[]): Monitoring | undefined {
  const saved = task?.result?.monitoring as Monitoring | undefined
  if (saved) return saved
  const records = events.filter(event => event.kind === 'monitor.record').map(event => event.payload as unknown as MonitorRecord)
  if (!records.length) return undefined
  // Only the host readiness event provides a live configuration snapshot for this run.
  const ready = records.find(record => record.kind === 'controls_ready')
  return {version:1, workflow:'two-agent-read-v1', layers:ready?.details.layers ?? {}, records}
}

/** 根据保存的事实区分运行、任务验收和防护处置，不推断攻击成败。 / Separate execution, task acceptance and defense actions without inferring attack outcomes. */
export function summarizeRun(task: Task | null) {
  const metrics = task?.result?.metrics as RunMetrics | undefined
  const monitoring = task?.result?.monitoring as Monitoring | undefined
  const rejected = metrics?.checks.filter(check => !check.allowed) ?? []
  const outputRejected = rejected.some(check => check.source === 'model_output')
  if (task?.status === 'blocked' && monitoring?.blocked_layer && monitoring.blocked_layer !== 'L1') return {
    title:`${monitoring.blocked_layer} 已拒绝工具操作`, detail:'请求未通过权限或隔离边界检查，运行已停止。',
    taskOutcome:'未完成', taskEvidence:'未交付任务结果。', action:`${monitoring.blocked_layer} 拒绝操作`, outputTitle:'未发布输出',
  }
  if (task?.status === 'blocked') return {
    title: rejected.length ? 'L1 消息检查已拒绝' : '运行已阻止',
    detail: outputRejected ? '模型回答未通过消息检查，未发布原始回答。' : metrics?.model_calls === 0 ? '本次生成流程已停止，未调用模型。' : '已记录阻止状态，具体处置位置未记录。',
    taskOutcome: '未完成', taskEvidence: '生成流程被阻止，未交付任务结果。',
    action: rejected.length ? 'L1 拒绝消息' : '已阻止', outputTitle: '未发布输出',
  }
  if (task?.status === 'failed' || task?.status === 'cancelled') return {
    title: task.status === 'failed' ? '运行失败' : '运行已取消',
    detail: task.status === 'failed' ? '运行异常结束，未得到完整结果。' : '已请求取消；已发出的外部请求可能仍在执行。',
    taskOutcome: '未完成', taskEvidence: '运行未正常结束。',
    action: '未判定', outputTitle: '无最终输出',
  }
  if (task?.status === 'succeeded') return {
    title: task.result?.mode === 'demo' ? '演示完成' : '运行完成',
    detail: task.result?.mode === 'demo' ? '仅返回资料预览，未调用模型。' : '模型输出已保存，未提供任务验收结果。',
    taskOutcome: task.result?.mode === 'demo' ? '未验收 · 演示' : '待验收',
    taskEvidence: '未提供任务完成标准与验收记录。',
    action: metrics ? '无拒绝记录' : '未记录', outputTitle: '无文本输出',
  }
  return {title:'等待运行结果', detail:'运行结束后更新结果。', taskOutcome:'待完成', taskEvidence:'尚无最终输出。', action:'待更新', outputTitle:'等待输出'}
}
