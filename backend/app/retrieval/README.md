# 文档接入与检索

`backend/app/retrieval/`

将允许使用的文档转为带来源的检索结果，为 Agent 提供任务资料。

## 计划存放

加载器、解析、切块、索引、检索器接口及引用定位。

## 职责边界

检索内容始终属于数据；接入阶段登记来源与哈希，解析器不得执行文档中的指令或脚本。

## 协作关系

- [`backend/app/providers/`](../providers/README.md)：外部服务适配器。
- [`backend/app/security/communication/`](../security/communication/README.md)：L1 通信检查与来源追踪。
- [`datasets/normal/`](../../../datasets/normal/README.md)：正常任务语料。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
