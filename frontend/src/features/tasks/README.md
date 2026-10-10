# 任务管理界面

`frontend/src/features/tasks/`

让用户提交任务、选择输入资料、查看任务列表并请求取消。

## 计划存放

任务创建表单、列表、详情摘要及输入校验。

## 职责边界

前端校验用于改善体验；任务资源权限和取消是否生效由后端确认。

## 协作关系

- [`backend/app/services/`](../../../../backend/app/services/README.md)：业务服务。
- [`frontend/src/features/runs/`](../runs/README.md)：运行详情与过程可视化。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
