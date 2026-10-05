# 开发与维护脚本

`scripts/`

为常见开发、数据管理、质量检查、实验和维护操作提供统一入口。

## 计划存放

参数明确、错误可见的辅助脚本及使用说明。

## 职责边界

调用已有模块，避免复制业务、安全或指标逻辑；长期任务运行逻辑归 workers。

## 子目录

- [`scripts/dev/`](dev/README.md)：开发辅助脚本。
- [`scripts/db/`](db/README.md)：数据库操作脚本。
- [`scripts/quality/`](quality/README.md)：质量检查入口。
- [`scripts/experiments/`](experiments/README.md)：实验启动与结果处理脚本。
- [`scripts/maintenance/`](maintenance/README.md)：维护与诊断脚本。

## 协作关系

- [`workers/`](../workers/README.md)：后台与隔离执行程序。
- [`docs/development/`](../docs/development/README.md)：开发指南。
- [`docs/operations/`](../docs/operations/README.md)：部署与运维指南。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
