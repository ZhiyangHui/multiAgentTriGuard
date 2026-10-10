# 核心领域规则

`backend/app/domain/`

定义任务、运行、审批、主体与资源的业务含义和有效状态迁移。

## 计划存放

领域类型、不变量、状态机及稳定的内部接口。

## 职责边界

不依赖 HTTP 请求对象、数据库连接或供应商 SDK；不由模型文本构造受信身份。

## 协作关系

- [`backend/app/schemas/`](../schemas/README.md)：输入输出与事件契约。
- [`tests/unit/`](../../../tests/unit/README.md)：单元测试。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
