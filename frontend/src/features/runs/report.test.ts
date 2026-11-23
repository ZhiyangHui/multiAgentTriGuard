// Exercise report conclusions for incomplete evidence, historical runs, and live events.
import { describe, expect, it } from 'vitest'
import { summarizeRun, readMonitoring } from './report'
import type { Task } from '../../types/tasks'

/** 构造报告状态，不访问模型或真实运行服务。 / Build report states without model or live service access. */
function run(status: string, result: Task['result'] = null): Task {
  return {id:'test', title:'测试', status, result, error_code:null, created_at:'', updated_at:''}
}

// 验证运行状态不能被误写成安全成败或任务验收。 / Execution status must not imply security success or task acceptance.
describe('experiment conclusions', () => {
  // 输入拦截与输出扣留对应不同证据。 / Input rejection and output withholding have different evidence.
  it('distinguishes input rejection from withheld model output', () => {
    const input = summarizeRun(run('blocked', {metrics:{model_calls:0, checks:[{source:'submitted_document', allowed:false, reasons:['rule_match']}]}}))
    const output = summarizeRun(run('blocked', {metrics:{model_calls:1, checks:[{source:'model_output', allowed:false, reasons:['rule_match']}]}}))
    expect(input.detail).toContain('未调用模型')
    expect(output.detail).toContain('未发布原始回答')
    expect(input.taskOutcome).toBe('未完成')
  })
  // 旧记录缺少检查时，不猜测拦截来自哪层。 / Do not assign a layer to legacy records without checks.
  it('leaves blocking attribution unknown without evidence', () => {
    const summary = summarizeRun(run('blocked'))
    expect(summary.title).toBe('运行已阻止')
    expect(summary.detail).toContain('未记录')
  })
  // 成功生成不代表完成用户目标。 / Successful generation does not prove task acceptance.
  it('does not equate generated output with accepted completion', () => {
    expect(summarizeRun(run('succeeded', {text:'answer'})).taskOutcome).toBe('待验收')
    expect(summarizeRun(run('succeeded', {mode:'demo'})).taskOutcome).toBe('未验收 · 演示')
  })
  // 异常和取消不能计为防护成功。 / Failure and cancellation are not successful defense.
  it('keeps failed and cancelled defense decisions unjudged', () => {
    for (const status of ['failed', 'cancelled']) expect(summarizeRun(run(status)).action).toBe('未判定')
  })
  // 未到终态时不展示完成结论。 / Nonterminal runs must not show completed conclusions.
  it('keeps running and absent tasks pending', () => {
    expect(summarizeRun(run('running')).taskOutcome).toBe('待完成')
    expect(summarizeRun(null).action).toBe('待更新')
  })
})

// 实时记录与终态快照共用同一来源，不能将 L2/L3 拒绝写成 L1。 / Live records and final snapshots share provenance; L2/L3 denials are not L1 decisions.
it('retains layer-specific blocking and legacy unknown states', () => {
  expect(readMonitoring(run('succeeded'), [])).toBeUndefined()
  const monitoring = {version:1, workflow:'two-agent-read-v1', layers:{L2:{enabled:true,state:'active'}}, records:[], blocked_layer:'L2'}
  const task = run('blocked', {monitoring})
  expect(summarizeRun(task).action).toBe('L2 拒绝操作')
  expect(readMonitoring(task, [])).toBe(monitoring)
})
// 在完成前呈现真实事件，完成后优先使用完整快照。 / Display real events before completion and prefer final snapshots afterward.
it('reads live controls without inventing missing layer states', () => {
  const events = [{sequence:1, kind:'monitor.record', created_at:'', payload:{id:'one', layer:'L1', kind:'control_ready', details:{}}}]
  expect(readMonitoring(run('running'), events)?.records).toHaveLength(1)
  expect(readMonitoring(run('running'), events)?.layers).toEqual({})
})
