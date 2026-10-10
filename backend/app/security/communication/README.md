# L1 通信检查与来源追踪

`backend/app/security/communication/`

检查外部文档、工具响应及 Agent 间消息中的可疑指令，保留传播来源。

## 计划存放

检测器接口、规则/模型适配、决策聚合、来源与父消息关联。

## 职责边界

检测结果不授予工具权限；摘要和改写应保留所有相关来源，检测失效必须记录。

## 协作关系

- [`backend/app/agents/context/`](../../agents/context/README.md)：Agent 上下文管理。
- [`prompts/detectors/`](../../../../prompts/detectors/README.md)：检测器提示词模板。
- [`datasets/attacks/`](../../../../datasets/attacks/README.md)：受控攻击样本。

## 当前状态

已实现规则检测和本地 PyTorch/Transformers 分类器适配器；没有提供已训练检测模型。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
