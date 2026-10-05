# 操作授权与审批界面

`frontend/src/features/approvals/`

展示待审批操作的主体、参数、资源和影响，并提交用户决定。

## 计划存放

审批列表、具体操作确认界面、有效期与处理状态。

## 职责边界

浏览器传来的 approved 标志不是授权凭证；后端验证身份、请求绑定和审批状态。

## 协作关系

- [`backend/app/security/authorization/`](../../../../backend/app/security/authorization/README.md)：L2 工具与资源授权。
- [`backend/app/services/`](../../../../backend/app/services/README.md)：业务服务。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
