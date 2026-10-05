# 安全设计与验证文档

`docs/security/`

明确资产、攻击者能力、信任边界及三层防护的验证方法。

## 计划存放

威胁模型、授权规则、隔离约束、攻击分类、失败模式和已知限制。

## 职责边界

不以设计目标代替测试证据，不承诺绝对安全；攻击样本始终作为数据处理。

## 协作关系

- [`backend/app/security/`](../../backend/app/security/README.md)：三层防护控制。
- [`tests/security/`](../../tests/security/README.md)：安全测试。
- [`deploy/sandbox/`](../../deploy/sandbox/README.md)：隔离执行部署。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
