# 版本化提示词

`prompts/`

将提示词模板与业务代码分开管理，支持复现和对比。

## 计划存放

Agent 与检测器模板、输入字段及版本说明。

## 职责边界

提示词不承担最终授权或 OS 隔离；外部数据不作为模板指令拼接执行。

## 子目录

- [`prompts/agents/`](agents/README.md)：Agent 提示词模板。
- [`prompts/detectors/`](detectors/README.md)：检测器提示词模板。

## 协作关系

- [`configs/agents/`](../configs/agents/README.md)：Agent 角色配置。
- [`backend/app/security/communication/`](../backend/app/security/communication/README.md)：L1 通信检查与来源追踪。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
