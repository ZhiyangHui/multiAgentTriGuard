# L2 工具与资源授权

`backend/app/security/authorization/`

根据受信主体、角色、任务范围、工具参数和真实审批决定是否允许操作。

## 计划存放

默认拒绝策略、资源约束、请求绑定、审批有效期与重放防护。

## 职责边界

主体来自宿主，不能来自模型参数；require_approval 不是 allow；审批不能解除隔离硬限制。

## 协作关系

- [`backend/app/tools/`](../../tools/README.md)：工具定义与唯一调用网关。
- [`backend/app/services/`](../../services/README.md)：业务服务。
- [`configs/security/`](../../../../configs/security/README.md)：三层防护配置。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
