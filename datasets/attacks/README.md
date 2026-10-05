# 受控攻击样本

`datasets/attacks/`

提供文档注入、工具响应注入、伪造授权和跨 Agent 传播等测试材料。

## 计划存放

攻击正文、攻击入口描述、虚构 canary 与受控目标标识。

## 职责边界

仅在授权实验环境中作为数据读取；不使用真实秘密或真实外传目标，不自动执行样本。

## 协作关系

- [`datasets/manifests/`](../manifests/README.md)：数据集版本与划分清单。
- [`tests/security/`](../../tests/security/README.md)：安全测试。
- [`docs/security/`](../../docs/security/README.md)：安全设计与验证文档。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
