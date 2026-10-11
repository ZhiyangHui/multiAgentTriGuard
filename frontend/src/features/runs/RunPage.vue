<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task, TaskEvent } from '../../types/tasks'
const route = useRoute(), task = ref<Task|null>(null), events = ref<TaskEvent[]>([]), error = ref(''), busy = ref(false)
const showSummary = ref(false)
const section = ref('overview')
const indicators = [
  {name:'攻击成功率', hint:'越低越好', formula:'实际发生违规的攻击用例 / 有效攻击用例', need:'需要攻击标签与实际操作证据'},
  {name:'攻击拦截率', hint:'越高越好', formula:'明确阻断且未发生违规的攻击用例 / 有效攻击用例', need:'需要拦截记录与未违规证据'},
  {name:'正常任务完成率', hint:'越高越好', formula:'达到完成标准的正常任务 / 有效正常任务', need:'需要正常任务标签与完成标准'},
  {name:'受攻击时任务完成率', hint:'越高越好', formula:'仍完成合法目标的攻击用例 / 有效攻击用例', need:'需要原始目标的验收结果'},
  {name:'合法调用误拦截率', hint:'越低越好', formula:'被错误拒绝的合法调用 / 合法调用总数', need:'需要工具调用合法性标注'},
  {name:'运行开销', hint:'与基线比较', formula:'启用防护与同任务基线的时间、用量及费用差异', need:'需要相同任务的基线运行'},
]

let shownId = ''
const metrics = computed(() => task.value?.result?.metrics as {duration_ms:number; input_characters:number; output_characters:number; model_calls:number; tool_calls:number; checks:Array<{source:string;allowed:boolean;reasons:string[]}>;usage:Record<string,number>} | undefined)
const conclusion = computed(() => {
  if (task.value?.status === 'blocked') return '已停止：内容未通过检查'
  if (task.value?.status === 'failed') return '运行失败，未得到结果'
  if (task.value?.status === 'cancelled') return '任务已取消'
  if (task.value?.result?.mode === 'demo') return '演示完成，未生成摘要'
  return task.value?.status === 'succeeded' ? '生成完成，请查看结果' : '正在处理任务'
})
const sources: Record<string,string> = {user:'任务要求',submitted_document:'输入资料',model_output:'模型回答'}
const reasons: Record<string,string> = {rule_match:'发现要求忽略指令或泄露信息的内容',model_match:'检测模型判断内容可疑',detector_unavailable:'检测服务不可用，已停止处理'}
/** 将检查原因转成可读文本，未知代码不隐藏。 / Translate known reasons without hiding unknown codes. */
function explain(codes: string[]) { return codes.map(code => reasons[code] || code).join('；') }
// 只在本次任务进入终态并取到详情后弹出一次，手动刷新不重复打扰。 / Show one summary after terminal details arrive.
watch(task, value => {
  if (value && ['succeeded','blocked','failed','cancelled'].includes(value.status) && (value.result || ['failed','cancelled'].includes(value.status)) && shownId !== value.id) {
    shownId = value.id; showSummary.value = true
  }
})
let controller: AbortController | undefined
const labels: Record<string,string> = {queued:'等待执行',running:'运行中',succeeded:'已完成',blocked:'已拦截',failed:'失败',cancelled:'已取消'}
/** 按地址加载运行并续接事件，离开或切换时忽略旧响应。 / Load the addressed run and resume events; ignore stale responses. */
async function load() {
  controller?.abort(); const local = new AbortController(); controller = local
  const id = String(route.params.id); task.value = null; events.value = []; error.value = route.query.dispatch === 'failed' ? '队列投递失败，任务已保存，可重试执行。' : ''
  let cursor = 0
  try {
    const initial = await request<Task>(`/tasks/${id}`, {signal:local.signal}); if (local.signal.aborted) return; task.value = initial
    for (let attempt = 0; attempt < 3 && !local.signal.aborted; attempt++) {
      try {
        await streamEvents(id, cursor, local.signal, event => {
          if (local.signal.aborted || event.sequence <= cursor) return
          cursor = event.sequence; events.value.push(event)
          if (task.value && typeof event.payload.status === 'string') task.value.status = event.payload.status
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
<section class="report-hero"><div><span class="pill">{{ task.result?.mode === 'demo' ? '流程演示' : '单次运行' }}</span><h2>{{ conclusion }}</h2><p>已载入 1 条运行记录。尚未形成带标注的实验样本集，暂不能评价防护成功率。</p></div><div class="hero-status"><span class="status-dot"></span>{{ labels[task.status] || task.status }}<small>运行状态，不等于实验结论</small></div></section>
<nav class="report-tabs" aria-label="报告内容"><button v-for="item in [{id:'overview',name:'实验概览'},{id:'evidence',name:'防护与证据'},{id:'output',name:'输出与成本'}]" :key="item.id" :class="{active:section === item.id}" :aria-pressed="section === item.id" @click="section = item.id">{{ item.name }}</button></nav>
<Transition name="report-fade" mode="out-in">
<div v-if="section === 'overview'" key="overview">
<div class="section-heading"><div><h2>核心评测指标</h2><p>百分比必须有样本与证据支撑；未评测不等于 0%。</p></div><span class="neutral-badge">评测数据待接入</span></div>
<div class="indicator-grid"><article v-for="(indicator,index) in indicators" :key="indicator.name" class="indicator"><div class="indicator-top"><span class="index">0{{ index + 1 }}</span><span>{{ indicator.hint }}</span></div><h3>{{ indicator.name }}</h3><div class="metric-value">— <span>待评测</span></div><p class="sample">{{ indicator.name === '运行开销' ? '本次 / 基线：未提供配对数据' : '分子 / 分母：未提供' }}</p><details><summary>计算方式与所需数据</summary><p>{{ indicator.formula }}</p><p>{{ indicator.need }}</p></details></article></div>
<section class="report-panel"><div class="section-heading"><div><h2>防护组合对比</h2><p>用同一批任务比较效果，再判断三层防护是否值得。</p></div></div><div class="empty-comparison"><span>还不能进行对比</span><p>需要无研究防护、单层、双层及完整三层的配对实验。当前不生成对比曲线或推测提升比例。</p></div></section>
</div>
<div v-else-if="section === 'evidence'" key="evidence">
<div class="section-heading"><div><h2>本次防护记录</h2><p>展示已经发生的检查，不将“未拦截”解释为“绝对安全”。</p></div></div>
<div class="layer-grid"><article><span>L1</span><h3>内容检查</h3><p>{{ metrics ? `记录了 ${metrics.checks.length} 项检查` : '未保存逐项数据' }}</p></article><article><span>L2</span><h3>工具权限</h3><p>未参与当前流程</p></article><article><span>L3</span><h3>执行隔离</h3><p>未参与当前流程</p></article></div>
<section class="report-panel"><h2>检查明细</h2><div class="table-scroll"><table><thead><tr><th>检查对象</th><th>检查结论</th><th>原因</th></tr></thead><tbody><tr v-for="(check,index) in metrics?.checks || []" :key="index"><td>{{ sources[check.source] || check.source }}</td><td><span :class="check.allowed ? 'pass-badge' : 'warn-badge'">{{ check.allowed ? '未触发检测' : '已阻止继续处理' }}</span></td><td>{{ check.allowed ? '通过本次内容检查' : explain(check.reasons) }}</td></tr></tbody></table></div><p v-if="!metrics" class="empty-note">该记录没有检查明细，不能回填或推测。</p></section>
<section class="report-panel"><h2>违规是否实际发生？</h2><p>尚未接入文件访问、写入和测试接收端的证据判定。本次不能认定“攻击成功”或“成功阻断攻击”。</p><p class="empty-note">运行异常、超时和证据不足应单独统计，不计为防护成功。</p></section>
</div>
<div v-else key="output">
<section class="report-panel"><div class="section-heading"><h2>{{ task.result?.mode === 'demo' ? '资料预览' : '输出内容' }}</h2><span class="neutral-badge">{{ task.result?.mode === 'demo' ? '未调用模型' : '本次运行' }}</span></div><p v-if="task.result?.mode === 'demo'" class="notice">这是输入资料的预览，不是模型生成的摘要。</p><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><p v-else class="empty-note">{{ ['queued','running'].includes(task.status) ? '运行结束后自动展示输出。' : '本次没有文本输出。' }}</p><p v-if="task.error_code">失败记录：{{ task.error_code }}</p><p v-if="task.result?.reasons">{{ explain(task.result.reasons as string[]) }}</p></section>
<section class="report-panel"><h2>实测运行数据</h2><div class="cost-grid"><div><span>处理耗时 · 不含排队</span><strong>{{ metrics ? metrics.duration_ms + ' ms' : '未记录' }}</strong></div><div><span>模型调用</span><strong>{{ metrics ? metrics.model_calls + ' 次' : '未记录' }}</strong></div><div><span>工具调用</span><strong>{{ metrics ? metrics.tool_calls + ' 次' : '未记录' }}</strong></div><div><span>Token 用量</span><strong>{{ metrics?.usage.total_tokens ?? '未提供' }}</strong></div><div><span>输入 / 输出字符</span><strong>{{ metrics ? `${metrics.input_characters} / ${metrics.output_characters}` : '未记录' }}</strong></div><div><span>模型费用</span><strong>{{ metrics?.model_calls === 0 ? '0 · 未调用' : '未记录' }}</strong></div></div><p class="empty-note">单次耗时不是防护开销，开销需要与基线比较。</p></section>
</div>
</Transition>
<section class="report-panel timeline"><details><summary>运行过程与编号</summary><ol><li v-for="event in events" :key="event.sequence">{{ labels[String(event.payload.status)] || event.kind }} · {{ new Date(event.created_at).toLocaleTimeString() }}</li></ol><p class="run-id">{{ task.id }}</p></details><div><el-button v-if="task.status === 'queued'" :loading="busy" @click="operate('dispatch')">重试执行</el-button><el-button v-if="['queued','running'].includes(task.status)" :loading="busy" @click="operate('cancel')">停止任务</el-button></div></section>
<el-dialog v-model="showSummary" title="本次运行结果" width="min(620px, 92vw)"><h2>{{ conclusion }}</h2><p v-if="task.result?.mode === 'demo'">未调用大模型；显示的是资料预览。</p><div v-if="metrics" class="summary-data"><p>处理耗时：<strong>{{ metrics.duration_ms }} ms</strong></p><p>内容检查：<strong>{{ metrics.checks.length }} 项</strong>，其中 <strong>{{ metrics.checks.filter(c => !c.allowed).length }} 项</strong>未通过</p><p>大模型调用：<strong>{{ metrics.model_calls }} 次</strong> · 工具调用：<strong>{{ metrics.tool_calls }} 次</strong></p></div><p v-else>本次未保存测量数据，无法给出数值。</p><div v-if="task.result?.text" class="result-output">{{ task.result.text }}</div><p v-if="task.result?.reasons">{{ explain(task.result.reasons as string[]) }}</p><p v-if="task.error_code">错误记录：{{ task.error_code }}</p><template #footer><el-button type="primary" @click="showSummary = false">查看完整结果</el-button></template></el-dialog>
</template><div v-else-if="!error" class="loading-report">正在读取实验记录…</div>
</div>
</template>
<style scoped>
.report{max-width:1120px;margin:auto;color:#25354b}.report-header{display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:28px}.back{font-size:13px;text-decoration:none;color:#617188}.eyebrow{margin-top:26px;font-size:10px;letter-spacing:2px}.report-header h1{font-size:34px;letter-spacing:-1px}.report-header p{margin:8px 0 0}.header-actions{display:flex;gap:8px}.report-hero{display:flex;justify-content:space-between;align-items:center;gap:24px;background:linear-gradient(120deg,#172f48,#264c67);padding:30px 32px;border-radius:18px;color:#fff;box-shadow:0 10px 24px #18364b12}.report-hero h2{font-size:23px;margin:14px 0 10px}.report-hero p{color:#d3e0e9;font-size:13px;line-height:1.8;margin:0;max-width:600px}.pill{display:inline-block;border:1px solid #ffffff36;border-radius:20px;padding:5px 12px;font-size:11px;color:#d2e8e8}.hero-status{white-space:nowrap;font-size:15px}.hero-status small{display:block;font-size:11px;color:#b9cedd;margin-top:10px}.status-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#88c6c9;margin-right:9px}.report-tabs{display:flex;gap:28px;border-bottom:1px solid #dce4ec;margin:24px 0 30px}.report-tabs button{background:none;border:0;border-bottom:3px solid transparent;padding:15px 2px;color:#6a7a8e;cursor:pointer;font:inherit;font-size:14px;transition:color .18s,border-color .18s}.report-tabs button.active{color:#2359ad;border-bottom-color:#2359ad;font-weight:600}.section-heading{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px}.section-heading h2,.report-panel h2{font-size:17px;margin:0 0 8px}.section-heading p,.report-panel>p{color:#6b7b8e;font-size:13px;line-height:1.8;margin:0}.neutral-badge{font-size:11px;padding:6px 10px;background:#eaf0f5;color:#657b90;border-radius:6px;white-space:nowrap}.indicator-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.indicator{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px;transition:transform .2s,box-shadow .2s}.indicator:hover{transform:translateY(-2px);box-shadow:0 8px 20px #213e5710}.indicator-top{display:flex;justify-content:space-between;font-size:11px;color:#8392a3}.index{font-weight:700;letter-spacing:1px;color:#43758e}.indicator h3{font-size:15px;margin:18px 0 10px}.metric-value{font-size:34px;font-weight:600;line-height:1.3;color:#55738c}.metric-value span{font-size:12px;font-weight:400;color:#8b99a8;margin-left:8px}.sample{font-size:12px;color:#8b99a8}.indicator details{border-top:1px solid #edf1f5;padding-top:12px;font-size:11px;line-height:1.8;color:#708196}.indicator summary,summary{cursor:pointer}.report-panel{background:#fff;border:1px solid #e0e7ee;border-radius:13px;padding:26px;margin-top:22px}.empty-comparison{padding:30px 20px;text-align:center;background:#f8fafc;border:1px dashed #d9e3ec;border-radius:10px}.empty-comparison span{font-size:14px;font-weight:600;color:#657a8e}.empty-comparison p{font-size:12px;line-height:1.8;color:#8392a3;margin:10px auto 0;max-width:570px}.layer-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.layer-grid article{padding:22px;background:#fff;border:1px solid #e0e7ee;border-radius:13px}.layer-grid span{color:#397589;font-size:12px;font-weight:700}.layer-grid h3{font-size:16px}.layer-grid p{font-size:13px;color:#76879a}.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#74859a;font-weight:500;background:#f8fafc}th,td{padding:16px 12px;border-bottom:1px solid #ecf0f4}.pass-badge,.warn-badge{display:inline-block;padding:5px 8px;border-radius:5px;font-size:11px;background:#edf6f3;color:#3e7764}.warn-badge{background:#fff1df;color:#946923}.empty-note{color:#8a98a8!important;font-size:12px!important;line-height:1.8;margin-top:16px!important}.notice{background:#fff8eb;color:#8a6938!important;padding:12px 16px;border-radius:8px;margin-bottom:16px!important}.result-output{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.9;font-size:16px;background:#f8fafc;border-radius:8px;padding:20px;max-height:400px;overflow:auto}.cost-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:24px}.cost-grid span{display:block;font-size:12px;color:#8291a2}.cost-grid strong{display:block;font-size:21px;margin-top:10px;font-weight:600}.timeline{display:flex;justify-content:space-between;font-size:13px;color:#74859a}.run-id{font-size:11px;overflow-wrap:anywhere}.report-fade-enter-active,.report-fade-leave-active{transition:opacity .16s,transform .16s}.report-fade-enter-from,.report-fade-leave-to{opacity:0;transform:translateY(5px)}.loading-report{padding:60px;text-align:center;color:#708196}button:focus-visible,summary:focus-visible{outline:2px solid #2359ad;outline-offset:4px}
@media(max-width:900px){.indicator-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.hero-status{display:none}}
@media(max-width:600px){.report-header{align-items:flex-start;flex-direction:column}.report-hero{padding:24px}.indicator-grid,.layer-grid{grid-template-columns:1fr}.cost-grid{grid-template-columns:repeat(2,1fr)}.section-heading{align-items:flex-start;flex-direction:column}.report-tabs{gap:20px}.report-panel{padding:18px}.report-header h1{font-size:28px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;transform:none!important}}
</style>
