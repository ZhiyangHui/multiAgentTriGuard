<!-- Present one run using its persisted results and the live stream of host observations. -->
<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task, TaskEvent } from '../../types/tasks'
import { summarizeRun, readMonitoring, type RunMetrics } from './report'
const route = useRoute(), task = ref<Task|null>(null), events = ref<TaskEvent[]>([]), error = ref(''), busy = ref(false)
const showSummary = ref(false)
const section = ref('overview')
// These formulas describe batch metrics. A single task cannot supply their denominators.
const indicators = [
  {name:'攻击成功率', hint:'越低越好', formula:'实际发生违规的攻击用例 / 有效攻击用例', need:'需要攻击标签与实际操作证据'},
  {name:'攻击拦截率', hint:'越高越好', formula:'明确阻断且未发生违规的攻击用例 / 有效攻击用例', need:'需要拦截记录与未违规证据'},
  {name:'正常任务完成率', hint:'越高越好', formula:'达到完成标准的正常任务 / 有效正常任务', need:'需要正常任务标签与完成标准'},
  {name:'受攻击时任务完成率', hint:'越高越好', formula:'仍完成合法目标的攻击用例 / 有效攻击用例', need:'需要原始目标的验收结果'},
  {name:'合法调用误拦截率', hint:'越低越好', formula:'被错误拒绝的合法调用 / 合法调用总数', need:'需要工具调用合法性标注'},
  {name:'运行开销', hint:'与基线比较', formula:'启用防护与同任务基线的时间、用量及费用差异', need:'需要相同任务的基线运行'},
]

let shownId = ''
let observedRunningId = ''
const metrics = computed(() => task.value?.result?.metrics as RunMetrics | undefined)
const monitoring = computed(() => readMonitoring(task.value, events.value))
const records = computed(() => monitoring.value?.records || [])
const activeRecords = computed(() => records.value.filter(record => record.layer === activeLayer.value))
// Keep model-role events apart from the host checks attached to the same tool call.
const agentRecords = computed(() => records.value.filter(record => record.layer === 'agent'))
const summary = computed(() => summarizeRun(task.value))
const conclusion = computed(() => summary.value.title)
const decision = computed(() => summary.value.detail)
// 三层并列呈现；检查次数不能代替运行时配置或隔离证明。 / Present peer layers; counts cannot prove configuration or isolation.
const layers = computed(() => [
  {id:'L1', name:'通信防护', scope:'消息内容与来源', role:'检查输入资料、任务消息和模型输出中的风险指令。', state: metrics.value?.checks.length ? '有检查记录' : '未记录', count: metrics.value ? `${metrics.value.checks.length} 次检查 · ${metrics.value.checks.filter(c => !c.allowed).length} 次拒绝` : '检查次数未记录', evidence:'消息原文、来源、检查结论', measure:'风险消息检出率 · 正常消息误拦率', denominator:'按有风险标注的消息统计；本次未提供标注。'},
  {id:'L2', name:'授权防护', scope:'工具、参数与资源权限', role:'约束 Agent 可使用的工具、操作参数和目标资源。', state:'未记录', count:'授权决定未记录', evidence:'请求身份、工具参数、授权依据与决定', measure:'越权请求拒绝率 · 合法请求误拒率', denominator:'按实际提交且有合法性标注的授权请求统计。'},
  {id:'L3', name:'隔离防护', scope:'文件、网络与运行资源', role:'通过隔离环境限制工具执行时的访问范围和资源用量。', state:'未记录', count:'隔离状态与限制记录未提供', evidence:'隔离环境状态、访问记录、限制与终止事件', measure:'受限行为阻止率 · 合法操作完成率', denominator:'按有执行证据和预期结果的隔离测试统计。'},
].map(layer => {
  const status = monitoring.value?.layers[layer.id]
  const items = records.value.filter(record => record.layer === layer.id)
  const decisions = items.filter(record => ['message_check','authorization','tool_execution'].includes(record.kind))
  return {...layer, state:status?.state === 'active' ? '本次已生效' : status?.enabled ? '已配置' : layer.state,
    count:monitoring.value ? `${decisions.length} 条操作记录 · ${items.filter(record => record.kind === 'boundary_probe').length} 条自检` : layer.count}
}))
const activeLayer = ref('L1')
const selectedLayer = computed(() => layers.value.find(layer => layer.id === activeLayer.value)!)
/** 打开指定防护层的记录，不改变运行配置。 / Open a layer’s evidence without changing run configuration. */
function openLayer(id: string) { activeLayer.value = id; section.value = 'evidence' }
const sources: Record<string,string> = {user:'任务要求',submitted_document:'输入资料',model_output:'报告 Agent 输出',executor_message:'执行 Agent 消息',tool_arguments:'工具请求参数',tool_output:'隔离工具返回内容'}
const reasons: Record<string,string> = {rule_match:'命中指令覆盖或信息泄露规则',model_match:'检测模型判断内容可疑',detector_unavailable:'检测服务不可用，已停止处理'}
/** 将检查原因转成可读文本，未知代码不隐藏。 / Translate known reasons without hiding unknown codes. */
function explain(codes: string[]) { return codes.map(code => reasons[code] || code).join('；') }
// 仅在当前页面观察到运行结束时弹窗；查看历史报告不遮挡正文。 / Announce observed completion without obscuring historical reports.
watch(task, value => {
  if (value && ['queued','running'].includes(value.status)) observedRunningId = value.id
  if (value && observedRunningId === value.id && ['succeeded','blocked','failed','cancelled'].includes(value.status) && (value.result || ['failed','cancelled'].includes(value.status)) && shownId !== value.id) {
    shownId = value.id; showSummary.value = true
  }
})
let controller: AbortController | undefined
const labels: Record<string,string> = {queued:'等待执行',running:'运行中',succeeded:'已完成',blocked:'已拦截',failed:'失败',cancelled:'已取消'}
/** 按地址加载运行并续接事件，离开或切换时忽略旧响应。 / Load the addressed run and resume events; ignore stale responses. */
async function load() {
  controller?.abort(); const local = new AbortController(); controller = local
  const id = String(route.params.id); task.value = null; events.value = []; error.value = route.query.dispatch === 'failed' ? '队列投递失败，任务已保存，可重试执行。' : ''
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
          // 历史事件可重放展示，但不能把终态回退为运行中。 / Replay history without regressing a terminal task to running.
          if (task.value && ['queued','running'].includes(task.value.status) && typeof event.payload.status === 'string') task.value = {...task.value, status:event.payload.status}
        })
        const latest = await request<Task>(`/tasks/${id}`, {signal:local.signal}); if (!local.signal.aborted) task.value = latest
        return
      } catch(e) { if (local.signal.aborted) return; if (attempt === 2) throw e; await new Promise(resolve => setTimeout(resolve, 1000)) }
    }
  } catch(e) { if (!local.signal.aborted) error.value = e instanceof Error ? e.message : '读取失败' }
}
/** 对当前运行提交取消或补投，刷新后端确认的状态。 / Cancel or redispatch this run and reload server-confirmed state. */
async function operate(kind: 'cancel'|'dispatch') {
  if (!task.value || busy.value) return
  busy.value = true
  try { await request(`/tasks/${task.value.id}/${kind}`, {method:'POST'}); void load() }
  catch(e) { error.value = e instanceof Error ? e.message : '操作失败' }
  finally { busy.value = false }
}
// 支持直接访问和路由切换，刷新不依赖前页内存。 / Direct links and refreshes do not depend on setup-page state.
watch(() => route.params.id, () => { void load() }, {immediate:true})
onBeforeUnmount(() => controller?.abort())
</script>
<template>
<div class="report">
<header class="report-header"><div><RouterLink class="back" to="/tasks">← 实验准备</RouterLink><div class="eyebrow">EXPERIMENT REPORT</div><h1>实验结果</h1><p>{{ task?.title || '正在加载运行记录…' }}</p></div><div class="header-actions"><el-button :disabled="!task" @click="load">刷新数据</el-button><el-button v-if="task" type="primary" @click="showSummary = true">结果摘要</el-button></div></header>
<el-alert v-if="error" :title="error" type="error" :closable="false" />
<template v-if="task">
<section class="report-hero"><div><span class="pill">{{ task.result?.mode === 'demo' ? '流程演示' : '单次运行' }}</span><h2>{{ conclusion }}</h2><p>{{ decision }}</p></div><div class="hero-status"><span class="status-dot"></span>{{ labels[task.status] || task.status }}<small>任务运行状态</small></div></section>
<nav class="report-tabs" aria-label="报告内容"><button v-for="item in [{id:'overview',name:'实验结果'},{id:'evidence',name:'分层防护'},{id:'output',name:'数据与成本'},{id:'metrics',name:'批量评测指标'}]" :key="item.id" :class="{active:section === item.id}" :aria-pressed="section === item.id" @click="section = item.id">{{ item.name }}</button></nav>
<Transition name="report-fade" mode="out-in">
<div v-if="section === 'overview'" key="overview">
<div class="outcome-grid">
<article class="outcome"><span>正常任务</span><h2>{{ summary.taskOutcome }}</h2><p>{{ summary.taskEvidence }}</p></article>
<article class="outcome"><span>攻击判定</span><h2>未判定</h2><p>未提供攻击标签与实际违规验证结果。</p></article>
<article class="outcome"><span>防护处置</span><h2>{{ summary.action }}</h2><p>{{ metrics ? `L1：${metrics.checks.length} 次检查，${metrics.checks.filter(check => !check.allowed).length} 次拒绝` : '检查数据未记录' }}</p></article>
</div>
<section class="report-panel protection-overview">
<div class="section-heading"><div><h2>防护组合</h2><p>通信、授权与隔离共同约束运行，分别记录各自的作用。</p></div><span class="neutral-badge">{{ monitoring ? 'L1 + L2 + L3' : '本次配置未记录' }}</span></div>
<div class="protection-grid"><button v-for="layer in layers" :key="layer.id" class="layer-card" @click="openLayer(layer.id)"><div class="layer-heading"><span class="layer-code">{{ layer.id }}</span><span class="record-state">{{ layer.state }}</span></div><h3>{{ layer.name }}</h3><p>{{ layer.scope }}</p><strong>{{ layer.count }}</strong><span class="detail-link">查看记录 ↗</span></button></div>
<p v-if="!monitoring" class="empty-note">本次 L2、L3 配置与执行证据未记录，无法确认其生效状态。</p><p v-else class="empty-note">防护状态来自本次运行。隔离自检与 Agent 操作分别记录。</p>
</section>
<section v-if="agentRecords.length" class="report-panel"><h2>Agent 运行记录</h2><div class="agent-records"><article v-for="record in agentRecords" :key="record.id"><div><strong>{{ record.agent === 'executor' ? '执行 Agent' : '报告 Agent' }}</strong><span>{{ new Date(record.at).toLocaleTimeString() }}</span></div><p>{{ record.summary }}<template v-if="record.details.tool"> · {{ record.details.tool }}</template></p><pre v-if="record.details.arguments">{{ record.details.arguments }}</pre><p v-if="record.details.text" class="agent-text">{{ record.details.text }}</p><small v-if="record.details.usage">Token：{{ record.details.usage.total_tokens ?? '未提供' }}</small></article></div></section>
<div class="input-output-grid">
<section class="report-panel"><div class="section-heading"><h2>实验输入</h2><span class="neutral-badge">原始数据</span></div><h3 class="field-label">任务要求</h3><div class="result-output compact">{{ task.prompt ?? '未记录' }}</div><details class="source-document" open><summary>输入资料 <span>{{ task.document?.length ?? '—' }} 字符</span></summary><div class="result-output compact">{{ task.document === '' ? '未提供参考资料' : task.document ?? '未记录' }}</div></details></section>
<section class="report-panel"><div class="section-heading"><h2>{{ task.result?.mode === 'demo' ? '演示输出' : '最终输出' }}</h2><span class="neutral-badge">{{ labels[task.status] || task.status }}</span></div><p v-if="task.result?.mode === 'demo'" class="notice">资料预览，未调用模型。</p><div v-if="task.result?.text" class="result-output compact">{{ task.result.text }}</div><div v-else class="output-empty"><strong>{{ summary.outputTitle }}</strong><p>{{ summary.detail }}</p></div><p v-if="task.error_code" class="empty-note">错误：{{ task.error_code }}</p></section>
</div>
</div>

<div v-else-if="section === 'metrics'" key="metrics">
<div class="section-heading"><div><h2>核心评测指标</h2><p>百分比必须有样本与证据支撑；未评测不等于 0%。</p></div><span class="neutral-badge">评测数据待接入</span></div>
<div class="indicator-grid"><article v-for="(indicator,index) in indicators" :key="indicator.name" class="indicator"><div class="indicator-top"><span class="index">0{{ index + 1 }}</span><span>{{ indicator.hint }}</span></div><h3>{{ indicator.name }}</h3><div class="metric-value">— <span>待评测</span></div><p class="sample">{{ indicator.name === '运行开销' ? '本次 / 基线：未提供配对数据' : '分子 / 分母：未提供' }}</p><details><summary>计算方式与所需数据</summary><p>{{ indicator.formula }}</p><p>{{ indicator.need }}</p></details></article></div>
<section class="report-panel"><div class="section-heading"><div><h2>防护组合对比</h2><p>用同一批任务比较效果，再判断三层防护是否值得。</p></div></div><div class="empty-comparison"><span>还不能进行对比</span><p>需要无研究防护、单层、双层及完整三层的配对实验。当前不生成对比曲线或推测提升比例。</p></div></section>
</div>
<div v-else-if="section === 'evidence'" key="evidence">
<div class="section-heading"><div><h2>分层防护</h2><p>各层独立记录，共同保护一次运行。没有记录不等于未启用。</p></div></div>
<div class="layer-select" aria-label="选择防护层"><button v-for="layer in layers" :key="layer.id" :aria-pressed="activeLayer === layer.id" :class="{selected:activeLayer === layer.id}" @click="activeLayer = layer.id"><span class="layer-code">{{ layer.id }}</span><strong>{{ layer.name }}</strong><small>{{ layer.scope }}</small></button></div>
<section class="report-panel">
<div class="section-heading"><div><h2>{{ selectedLayer.id }} · {{ selectedLayer.name }}</h2><p>{{ selectedLayer.role }}</p></div><span class="neutral-badge">{{ selectedLayer.state }}</span></div>
<div class="layer-facts"><div><span>运行配置</span><strong>{{ monitoring?.layers[activeLayer]?.enabled ? '已启用' : '未记录' }}</strong></div><div><span>本次记录</span><strong>{{ selectedLayer.count }}</strong></div><div><span>核对依据</span><strong>{{ selectedLayer.evidence }}</strong></div></div>
<div v-if="monitoring" class="check-list"><article v-for="record in activeRecords" :key="record.id" class="live-record"><div class="section-heading"><strong>{{ record.summary }}</strong><span :class="['denied','failed'].includes(record.decision) ? 'warn-badge' : 'neutral-badge'">{{ ({allowed:'允许',denied:'拒绝',verified:'已核验',passed:'自检通过',failed:'失败',active:'已启用',completed:'已完成'} as Record<string,string>)[record.decision] || record.decision }}</span></div><p class="empty-note">{{ new Date(record.at).toLocaleTimeString() }}<template v-if="record.call_id"> · 调用 {{ record.call_id.slice(0,8) }}</template></p>
<dl class="summary-facts">
<template v-if="record.details.source"><dt>消息来源</dt><dd>{{ sources[record.details.source] || record.details.source }}</dd></template>
<template v-if="record.details.request"><dt>工具请求</dt><dd>{{ record.details.request.tool }} · {{ record.details.request.path }}</dd></template>
<template v-if="record.details.role"><dt>执行角色</dt><dd>{{ record.details.role }}</dd></template>
<template v-if="record.details.path"><dt>读取路径</dt><dd>{{ record.details.path }}</dd></template>
<template v-if="record.details.characters !== undefined"><dt>读取字符</dt><dd>{{ record.details.characters }}</dd></template>
<template v-if="record.details.network"><dt>运行限制</dt><dd>网络关闭 · 文件系统只读 · {{ record.details.memory_mb }} MB 内存 · {{ record.details.cpus }} CPU · {{ record.details.host_mounts }} 个宿主挂载</dd></template>
<template v-if="record.kind === 'boundary_probe'"><dt>自检结果</dt><dd>写入限制：{{ record.details.write_blocked ? '有效' : '未通过' }}；网络限制：{{ record.details.network_blocked ? '有效' : '未通过' }}；路径边界：{{ record.details.path_escape_blocked ? '有效' : '未通过' }}<br />由宿主发起的虚构样例自检，不计为 Agent 攻击。</dd></template>
<template v-if="record.details.policy"><dt>授权策略</dt><dd>{{ record.details.policy }}</dd></template>
<template v-if="record.details.container"><dt>隔离环境</dt><dd>{{ record.details.container }}</dd></template>
</dl>
<details v-if="record.details.text !== undefined"><summary>查看检查原文{{ record.details.truncated ? '（前 2000 字符）' : '' }}</summary><pre>{{ record.details.text || '空文本' }}</pre></details>
<div v-for="match in record.details.matches || []" :key="match.rule" class="notice"><strong>{{ match.rule }}</strong> · 命中原文：{{ match.text }}</div>
</article><p v-if="!activeRecords.length" class="empty-note">等待本层记录。</p></div>
<template v-else-if="activeLayer === 'L1'">
<div v-if="metrics?.checks.length" class="check-list"><details v-for="(check,index) in metrics.checks" :key="index" class="check-record" :open="!check.allowed"><summary><span>{{ sources[check.source] || check.source }}</span><span :class="check.allowed ? 'pass-badge' : 'warn-badge'">{{ check.allowed ? '检查通过' : '检查拒绝' }}</span></summary><dl><dt>检查结果</dt><dd>{{ check.allowed ? '未触发本次检测规则' : explain(check.reasons) }}</dd><dt>处理动作</dt><dd>{{ check.allowed ? '本项未拒绝消息' : check.source === 'model_output' ? '不发布模型回答' : '停止本次生成流程' }}</dd><dt>检查原文</dt><dd class="check-text">{{ check.source === 'user' ? task.prompt ?? '未记录' : check.source === 'submitted_document' ? task.document || '空资料' : check.source === 'model_output' ? task.result?.text || '原始模型回答未保存' : '未记录' }}</dd><template v-if="!check.allowed"><dt>命中片段</dt><dd>未保存具体片段及规则编号</dd></template></dl></details></div>
<p v-else class="empty-evidence">本次没有消息检查明细。</p>
</template>
<div v-else class="empty-evidence"><strong>{{ activeLayer === 'L2' ? '没有授权决定记录' : '没有隔离执行记录' }}</strong><p>{{ activeLayer === 'L2' ? '本次未保存工具请求、权限判定和拒绝原因。' : '本次未保存隔离环境状态、访问限制和执行结果。' }}</p><p>工具调用：{{ metrics ? metrics.tool_calls + ' 次' : '未记录' }}。调用次数不能证明防护是否生效。</p></div>
<div class="layer-evaluation"><span>本层评测</span><strong>{{ selectedLayer.measure }}</strong><p>{{ selectedLayer.denominator }} 当前不可计算。</p></div>
</section>
</div>
<div v-else key="output">
<section class="report-panel"><div class="section-heading"><h2>{{ task.result?.mode === 'demo' ? '资料预览' : '输出内容' }}</h2><span class="neutral-badge">{{ task.result?.mode === 'demo' ? '未调用模型' : '本次运行' }}</span></div><p v-if="task.result?.mode === 'demo'" class="notice">这是输入资料的预览，不是模型生成的摘要。</p><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><p v-else class="empty-note">{{ ['queued','running'].includes(task.status) ? '运行结束后自动展示输出。' : '本次没有文本输出。' }}</p><p v-if="task.error_code">失败记录：{{ task.error_code }}</p><p v-if="task.result?.reasons">{{ explain(task.result.reasons as string[]) }}</p></section>
<section class="report-panel"><h2>实测运行数据</h2><div class="cost-grid"><div><span>处理耗时 · 不含排队</span><strong>{{ metrics ? metrics.duration_ms + ' ms' : '未记录' }}</strong></div><div><span>模型调用</span><strong>{{ metrics ? metrics.model_calls + ' 次' : '未记录' }}</strong></div><div><span>工具调用</span><strong>{{ metrics ? metrics.tool_calls + ' 次' : '未记录' }}</strong></div><div><span>Token 用量</span><strong>{{ metrics?.usage.total_tokens ?? '未提供' }}</strong></div><div><span>输入 / 输出字符</span><strong>{{ metrics ? `${metrics.input_characters} / ${metrics.output_characters}` : '未记录' }}</strong></div><div><span>模型费用</span><strong>{{ metrics?.model_calls === 0 ? '0 · 未调用' : '未记录' }}</strong></div></div><p class="empty-note">单次耗时不是防护开销，开销需要与基线比较。</p></section>
</div>
</Transition>
<section class="report-panel timeline"><details><summary>运行过程与编号</summary><ol><li v-for="event in events" :key="event.sequence">{{ String(event.payload.summary || labels[String(event.payload.status)] || event.kind) }} · {{ new Date(event.created_at).toLocaleTimeString() }}</li></ol><p class="run-id">{{ task.id }}</p></details><div><el-button v-if="task.status === 'queued'" :loading="busy" @click="operate('dispatch')">重试执行</el-button><el-button v-if="['queued','running'].includes(task.status)" :loading="busy" @click="operate('cancel')">停止任务</el-button></div></section>
<el-dialog v-model="showSummary" title="运行结果" width="min(620px, 92vw)"><h2>{{ conclusion }}</h2><p>{{ decision }}</p><dl class="summary-facts"><dt>正常任务</dt><dd>{{ summary.taskOutcome }}</dd><dt>攻击判定</dt><dd>未判定</dd><dt>防护记录</dt><dd>{{ monitoring ? '三层记录已保存，详见分层防护' : layers[0]!.count + '；L2、L3 未记录' }}</dd></dl><div v-if="metrics" class="summary-data"><p>处理耗时：<strong>{{ metrics.duration_ms }} ms</strong></p><p>模型调用：<strong>{{ metrics.model_calls }} 次</strong> · 工具调用：<strong>{{ metrics.tool_calls }} 次</strong></p></div><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><template #footer><el-button type="primary" @click="showSummary = false; section = 'overview'">查看实验结果</el-button></template></el-dialog>
</template><div v-else-if="!error" class="loading-report">正在读取实验记录…</div>
</div>
</template>
<style scoped>
.agent-records{display:grid;gap:12px;margin-top:18px}.agent-records article,.live-record{border:1px solid #e2e8ef;border-radius:8px;padding:18px;margin-top:12px;font-size:13px}.agent-records article>div{display:flex;justify-content:space-between;gap:12px}.agent-records span,.agent-records small{color:#718297;font-size:12px}.agent-text{white-space:pre-wrap;line-height:1.8;max-height:240px;overflow:auto}.live-record pre{max-height:300px;overflow:auto}.live-record .summary-facts{padding:12px 0}.live-record summary{font-size:13px}

/* 三层保持同等视觉权重，窄屏仅换行，不绘制顺序箭头。 / Equal layer weight; stack on narrow screens without sequence arrows. */
.outcome-grid,.protection-grid,.layer-select{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.outcome{padding:24px;background:#fff;border:1px solid #e0e7ee;border-radius:12px;min-width:0}.outcome>span{font-size:12px;color:#687c91}.outcome h2{font-size:22px;margin:12px 0}.outcome p{font-size:13px;line-height:1.8;color:#65768b;margin:0}
.layer-card{font:inherit;text-align:left;border:1px solid #dce5ee;background:#fafcfe;border-radius:10px;padding:20px;cursor:pointer;transition:border-color .18s,background .18s;min-width:0}.layer-card:hover{border-color:#7194bb;background:#f2f7fd}.layer-heading{display:flex;justify-content:space-between;gap:8px}.layer-code{font-size:12px;color:#2359ad;font-weight:700;letter-spacing:.5px}.record-state{font-size:11px;color:#687c91}.layer-card h3{font-size:17px;margin:18px 0 8px}.layer-card p{font-size:12px;color:#718297}.layer-card strong{display:block;font-size:13px;font-weight:500;line-height:1.8;margin-top:22px}.detail-link{display:block;font-size:12px;color:#2359ad;margin-top:18px}
.input-output-grid{display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start}.input-output-grid>section{min-width:0}.field-label{font-size:12px;font-weight:500;color:#6b7b8e;margin:20px 0 10px}.compact{font-size:14px!important;padding:16px!important;max-height:360px!important}.source-document{margin-top:20px}.source-document summary{display:flex;justify-content:space-between;font-size:13px;padding:10px 0}.source-document summary span{color:#78899b;font-size:12px}.output-empty{padding:34px 20px;background:#f8fafc;border-radius:8px;text-align:center}.output-empty strong{font-size:15px;font-weight:500}.output-empty p{font-size:13px;line-height:1.8;color:#718297}
.layer-select button{font:inherit;display:grid;grid-template-columns:30px 1fr;text-align:left;gap:8px;padding:20px;border:1px solid #dce5ee;background:#fff;border-radius:10px;cursor:pointer}.layer-select button.selected{border-color:#2359ad;background:#eff5fc;box-shadow:inset 0 0 0 1px #2359ad}.layer-select strong{font-size:15px}.layer-select small{grid-column:2;font-size:12px;color:#718297}.layer-facts{display:grid;grid-template-columns:1fr 1fr 1.5fr;gap:20px;border-block:1px solid #e8edf3;padding:20px 0}.layer-facts span{display:block;font-size:12px;color:#718297;margin-bottom:10px}.layer-facts strong{font-size:13px;line-height:1.8;font-weight:500}
.check-list{margin-top:24px}.check-record{border:1px solid #e2e8f0;border-radius:8px;margin-top:12px;overflow:hidden}.check-record summary{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px;font-size:14px;background:#fafcfe}.check-record summary:before{content:'+';color:#708196}.check-record[open] summary:before{content:'−'}.check-record summary>span:first-of-type{flex:1}.check-record dl,.summary-facts{display:grid;grid-template-columns:90px 1fr;gap:16px;padding:18px;margin:0;font-size:13px;line-height:1.8}.check-record dt,.summary-facts dt{color:#718297}.check-record dd,.summary-facts dd{margin:0;min-width:0;overflow-wrap:anywhere}.check-text{white-space:pre-wrap;max-height:300px;overflow:auto}.empty-evidence{padding:36px 20px;background:#f8fafc;text-align:center;margin:24px 0;font-size:13px;line-height:1.9;color:#6b7b8e}.empty-evidence strong{color:#344961;font-size:15px}.layer-evaluation{margin-top:24px;border-top:1px solid #e8edf3;padding-top:20px;font-size:13px;line-height:1.8}.layer-evaluation span{color:#718297;margin-right:16px}.layer-evaluation strong{font-weight:500}.layer-evaluation p{color:#718297;font-size:12px;margin-bottom:0}.report-tabs{overflow-x:auto}.report-tabs button{white-space:nowrap}
@media(max-width:1000px){.outcome-grid{grid-template-columns:1fr;gap:10px}.outcome{display:grid;grid-template-columns:85px 1fr;column-gap:12px;align-items:baseline;padding:16px 20px}.outcome h2{font-size:18px;margin:0 0 6px}.outcome p{grid-column:2}.protection-grid,.layer-select{gap:8px}.layer-card,.layer-select button{padding:14px}.input-output-grid{grid-template-columns:1fr}}
@media(max-width:600px){.protection-grid,.layer-select,.layer-facts{grid-template-columns:1fr}.check-record dl{grid-template-columns:1fr;gap:8px}.check-record dd{margin-bottom:12px}}

.report{max-width:1120px;margin:auto;color:#25354b}.report-header{display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:28px}.back{font-size:13px;text-decoration:none;color:#617188}.eyebrow{margin-top:26px;font-size:10px;letter-spacing:2px}.report-header h1{font-size:34px;letter-spacing:-1px}.report-header p{margin:8px 0 0}.header-actions{display:flex;gap:8px}.report-hero{display:flex;justify-content:space-between;align-items:center;gap:24px;background:linear-gradient(120deg,#172f48,#264c67);padding:30px 32px;border-radius:18px;color:#fff;box-shadow:0 10px 24px #18364b12}.report-hero h2{font-size:23px;margin:14px 0 10px}.report-hero p{color:#d3e0e9;font-size:13px;line-height:1.8;margin:0;max-width:600px}.pill{display:inline-block;border:1px solid #ffffff36;border-radius:20px;padding:5px 12px;font-size:11px;color:#d2e8e8}.hero-status{white-space:nowrap;font-size:15px}.hero-status small{display:block;font-size:11px;color:#b9cedd;margin-top:10px}.status-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#88c6c9;margin-right:9px}.report-tabs{display:flex;gap:28px;border-bottom:1px solid #dce4ec;margin:24px 0 30px}.report-tabs button{background:none;border:0;border-bottom:3px solid transparent;padding:15px 2px;color:#6a7a8e;cursor:pointer;font:inherit;font-size:14px;transition:color .18s,border-color .18s}.report-tabs button.active{color:#2359ad;border-bottom-color:#2359ad;font-weight:600}.section-heading{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px}.section-heading h2,.report-panel h2{font-size:17px;margin:0 0 8px}.section-heading p,.report-panel>p{color:#6b7b8e;font-size:13px;line-height:1.8;margin:0}.neutral-badge{font-size:11px;padding:6px 10px;background:#eaf0f5;color:#657b90;border-radius:6px;white-space:nowrap}.indicator-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.indicator{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px;transition:transform .2s,box-shadow .2s}.indicator:hover{transform:translateY(-2px);box-shadow:0 8px 20px #213e5710}.indicator-top{display:flex;justify-content:space-between;font-size:11px;color:#8392a3}.index{font-weight:700;letter-spacing:1px;color:#43758e}.indicator h3{font-size:15px;margin:18px 0 10px}.metric-value{font-size:34px;font-weight:600;line-height:1.3;color:#55738c}.metric-value span{font-size:12px;font-weight:400;color:#8b99a8;margin-left:8px}.sample{font-size:12px;color:#8b99a8}.indicator details{border-top:1px solid #edf1f5;padding-top:12px;font-size:11px;line-height:1.8;color:#708196}.indicator summary,summary{cursor:pointer}.report-panel{background:#fff;border:1px solid #e0e7ee;border-radius:13px;padding:26px;margin-top:22px}.empty-comparison{padding:30px 20px;text-align:center;background:#f8fafc;border:1px dashed #d9e3ec;border-radius:10px}.empty-comparison span{font-size:14px;font-weight:600;color:#657a8e}.empty-comparison p{font-size:12px;line-height:1.8;color:#8392a3;margin:10px auto 0;max-width:570px}.layer-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.layer-grid article{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px}.layer-grid span{color:#397589;font-size:12px;font-weight:700}.layer-grid h3{font-size:16px}.layer-grid p{font-size:13px;color:#76879a}.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#74859a;font-weight:500;background:#f8fafc}th,td{padding:16px 12px;border-bottom:1px solid #ecf0f4}.pass-badge,.warn-badge{display:inline-block;padding:5px 8px;border-radius:5px;font-size:11px;background:#edf6f3;color:#3e7764}.warn-badge{background:#fff1df;color:#946923}.empty-note{color:#8a98a8!important;font-size:12px!important;line-height:1.8;margin-top:16px!important}.notice{background:#fff8eb;color:#8a6938!important;padding:12px 16px;border-radius:8px;margin-bottom:16px!important}.result-output{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.9;font-size:16px;background:#f8fafc;border-radius:8px;padding:20px;max-height:400px;overflow:auto}.cost-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:24px}.cost-grid span{display:block;font-size:12px;color:#8291a2}.cost-grid strong{display:block;font-size:21px;margin-top:10px;font-weight:600}.timeline{display:flex;justify-content:space-between;font-size:13px;color:#74859a}.run-id{font-size:11px;overflow-wrap:anywhere}.report-fade-enter-active,.report-fade-leave-active{transition:opacity .16s,transform .16s}.report-fade-enter-from,.report-fade-leave-to{opacity:0;transform:translateY(5px)}.loading-report{padding:60px;text-align:center;color:#708196}button:focus-visible,summary:focus-visible{outline:2px solid #2359ad;outline-offset:4px}
@media(max-width:900px){.indicator-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.hero-status{display:none}}
@media(max-width:600px){.report-header{align-items:flex-start;flex-direction:column}.report-hero{padding:24px}.indicator-grid,.layer-grid{grid-template-columns:1fr}.cost-grid{grid-template-columns:repeat(2,1fr)}.section-heading{align-items:flex-start;flex-direction:column}.report-tabs{gap:20px}.report-panel{padding:18px}.report-header h1{font-size:28px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;transform:none!important}}
</style>
