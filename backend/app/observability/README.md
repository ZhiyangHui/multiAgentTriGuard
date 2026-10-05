# 日志、审计与指标

`backend/app/observability/`

关联任务运行、消息、防护决定和工具结果，支持诊断与研究分析。

## 计划存放

结构化事件、稳定原因码、脱敏、指标采集及审计写入。

## 职责边界

日志不能代替独立结果判定；默认不记秘密；关键审计失败要有明确停止或待核验语义。

## 协作关系

- [`backend/app/api/events/`](../api/events/README.md)：运行事件接口。
- [`docs/evaluation/`](../../../docs/evaluation/README.md)：研究实验与指标。
- [`tests/evaluation/`](../../../tests/evaluation/README.md)：评估逻辑正确性测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
