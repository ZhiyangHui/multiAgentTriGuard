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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)

## File notes

- [example.txt](example.txt) — Verbatim UTF-8 tool fixture copied into the sandbox image. Editing it changes the observed content and digest.
