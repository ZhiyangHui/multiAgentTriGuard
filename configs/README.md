# 非敏感配置

`configs/`

按应用、Agent、防护和实验组织可版本化配置。

## 计划存放

默认值、环境示例、配置结构及版本说明。

## 职责边界

不提交密钥；所有配置须校验；合并优先级和来源应可追踪。

## 子目录

- [`configs/app/`](app/README.md)：应用配置。
- [`configs/agents/`](agents/README.md)：Agent 角色配置。
- [`configs/security/`](security/README.md)：三层防护配置。
- [`configs/experiments/`](experiments/README.md)：可复现实验配置。

## 协作关系

- [`backend/app/core/`](../backend/app/core/README.md)：应用公共基础设施。
- [`docs/development/`](../docs/development/README.md)：开发指南。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
