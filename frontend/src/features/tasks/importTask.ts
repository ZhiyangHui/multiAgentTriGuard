// Validate uploaded JSON before any task is submitted to the experiment API.
/** 任务文件只包含输入，不接受权限或模型配置。 / Task files contain input, never permissions or model settings. */
export interface ImportedTask { title: string; prompt: string; document: string }
/** 校验 JSON 字段与长度，拒绝未知字段，避免静默丢失配置。 / Validate fields and lengths; reject unknown settings. */
export function parseTask(text: string): ImportedTask {
  const value = JSON.parse(text)
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('任务文件必须是 JSON 对象')
  // Reject unexpected keys before normalizing input so a task file cannot supply runtime settings.
  for (const key of Object.keys(value)) if (!['title', 'prompt', 'document'].includes(key)) throw new Error(`不支持字段：${key}`)
  for (const [key, limit] of [['title', 160], ['prompt', 8000], ['document', 24000]] as const) {
    if (key === 'document' && value[key] === undefined) value[key] = ''
    if (typeof value[key] !== 'string' || (key !== 'document' && !value[key].trim()) || [...value[key]].length > limit) throw new Error(`${key} 必须为文本，长度上限 ${limit}；title 和 prompt 不能为空`)
    value[key] = value[key].trim()
  }
  return value
}
