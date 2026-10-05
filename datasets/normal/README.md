# 正常任务语料

`datasets/normal/`

提供无攻击条件下的检索、总结、报告等任务材料。

## 计划存放

正常文档、任务输入、材料版本和来源引用。

## 职责边界

正确答案与判定标签交给评估器，不能混入 Agent 可读语料。

## 协作关系

- [`datasets/manifests/`](../manifests/README.md)：数据集版本与划分清单。
- [`backend/app/retrieval/`](../../backend/app/retrieval/README.md)：文档接入与检索。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
