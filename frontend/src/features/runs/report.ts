import type { Task } from '../../types/tasks'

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

/** 根据保存的事实区分运行、任务验收和防护处置，不推断攻击成败。 / Separate execution, task acceptance and defense actions without inferring attack outcomes. */
export function summarizeRun(task: Task | null) {
  const metrics = task?.result?.metrics as RunMetrics | undefined
  const rejected = metrics?.checks.filter(check => !check.allowed) ?? []
  const outputRejected = rejected.some(check => check.source === 'model_output')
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
