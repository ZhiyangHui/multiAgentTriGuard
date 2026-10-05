# 项目与模型设置界面

`frontend/src/features/settings/`

管理项目级非敏感设置和后端允许调整的模型运行参数。

## 计划存放

配置表单、配置版本、可用模型与连接状态展示。

## 职责边界

密钥使用独立的安全输入与后端存储流程，不回显或存入浏览器长期状态。

## 协作关系

- [`backend/app/providers/`](../../../../backend/app/providers/README.md)：外部服务适配器。
- [`backend/app/core/`](../../../../backend/app/core/README.md)：应用公共基础设施。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
