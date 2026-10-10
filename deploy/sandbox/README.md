# 隔离执行部署

`deploy/sandbox/`

定义 tool_runner 的受限运行环境与可重复构建方式。

## 计划存放

镜像构建、非特权运行、只读输入、限定输出、断网和资源限制配置。

## 职责边界

不挂载宿主主目录或容器控制接口；实际限制须通过安全测试验证，消融仍保留外层隔离。

## 协作关系

- [`workers/tool_runner/`](../../workers/tool_runner/README.md)：隔离工具执行程序。
- [`backend/app/security/sandbox/`](../../backend/app/security/sandbox/README.md)：L3 隔离环境管理。
- [`tests/security/`](../../tests/security/README.md)：安全测试。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
