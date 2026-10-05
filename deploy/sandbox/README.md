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

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
