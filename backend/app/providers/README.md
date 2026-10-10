# 外部服务适配器

`backend/app/providers/`

以统一接口接入模型、嵌入等服务，减少业务逻辑对供应商的依赖。

## 计划存放

供应商适配、超时、有界重试、使用量统计及确定性测试替身。

## 职责边界

密钥只在受信后端使用；不得默认上传完整审计轨迹；外部输出重新校验。

## 协作关系

- [`configs/app/`](../../../configs/app/README.md)：应用配置。
- [`backend/app/agents/`](../agents/README.md)：Agent 系统。
- [`tests/fixtures/`](../../../tests/fixtures/README.md)：固定测试样例与替身。

## 当前状态

已实现 deepseek.py 云端文本适配器、超时及脱敏错误处理。配置见 docs/development/deepseek.md。模拟响应测试不代表真实 API 连通验证。

[返回项目说明](../../../README.md)
