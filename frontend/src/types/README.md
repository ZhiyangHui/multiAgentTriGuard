# 前端专用类型

`frontend/src/types/`

描述界面状态和视图模型等仅在前端使用的数据。

## 计划存放

表格行视图、页面筛选条件、组件属性等类型。

## 职责边界

不手工复制后端 API 类型；共享契约从 contracts/generated 引用。

## 协作关系

- [`contracts/generated/`](../../../contracts/generated/README.md)：生成的接口描述。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
