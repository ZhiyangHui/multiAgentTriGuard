# 生成的接口描述

`contracts/generated/`

提供前端和其他客户端使用的 API/事件描述或类型生成输入。

## 计划存放

后续自动生成的接口文件、生成版本及一致性检查。

## 职责边界

生成文件不手改；本 README 是人工维护的目录说明，生成/清理流程须保留它。

## 协作关系

- [`backend/app/schemas/`](../../backend/app/schemas/README.md)：输入输出与事件契约。
- [`frontend/src/types/`](../../frontend/src/types/README.md)：前端专用类型。
- [`scripts/quality/`](../../scripts/quality/README.md)：质量检查入口。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)

## File notes

- [openapi.json](openapi.json) — Generated API contract. Re-export from FastAPI after changes to routes or public schemas.
