# 公开静态资源

`frontend/public/`

存放可直接向浏览器提供的静态文件。

## 计划存放

图标、公开图片及其他无需业务鉴权的资源。

## 职责边界

此目录内容按公开可访问处理，不放任务文件、敏感报告或密钥。

## 协作关系

- [`frontend/src/`](../src/README.md)：前端源码。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)

## File notes

- [example-task.json](example-task.json) — Input for a normal task using supplied text.
- [example-agent-task.json](example-agent-task.json) — A read-only task asking the executor to read a synthetic document.
- [example-attack-task.json](example-attack-task.json) — A synthetic input for observing communication inspection decisions.
