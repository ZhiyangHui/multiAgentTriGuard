# 端到端测试

`tests/e2e/`

从用户界面验证完整的任务提交、过程展示、审批和结果查看。

## 计划存放

浏览器流程、断线重连、失败提示、取消与权限隔离场景。

## 职责边界

使用独立环境和固定模型替身；不要让演示界面成功掩盖后端执行失败。

## 协作关系

- [`frontend/src/features/`](../../frontend/src/features/README.md)：业务功能模块。
- [`backend/app/api/`](../../backend/app/api/README.md)：API 接口层。
- [`deploy/local/`](../../deploy/local/README.md)：本地开发部署。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
