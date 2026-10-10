# 隔离工具执行程序

`workers/tool_runner/`

在受限环境中执行经受信控制面提交的具体工具操作。

## 计划存放

受控工具实现与请求/响应运行协议。

## 职责边界

不携带宿主模型密钥、数据库管理凭据或容器控制接口；目录本身不提供隔离。

## 子目录

- [`workers/tool_runner/tools/`](tools/README.md)：工具实际实现。
- [`workers/tool_runner/runtime/`](runtime/README.md)：工具执行协议与生命周期。

## 协作关系

- [`backend/app/security/sandbox/`](../../backend/app/security/sandbox/README.md)：L3 隔离环境管理。
- [`backend/app/tools/`](../../backend/app/tools/README.md)：工具定义与唯一调用网关。
- [`deploy/sandbox/`](../../deploy/sandbox/README.md)：隔离执行部署。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
