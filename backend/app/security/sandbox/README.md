# L3 隔离环境管理

`backend/app/security/sandbox/`

在可信控制面管理工具执行环境及文件、网络和资源限制。

## 计划存放

隔离后端接口、受控启动参数、挂载范围、配额、超时与回收。

## 职责边界

不能让模型决定任意挂载或运行参数；后端不可用时禁止回退宿主直接执行。

## 协作关系

- [`workers/tool_runner/`](../../../../workers/tool_runner/README.md)：隔离工具执行程序。
- [`deploy/sandbox/`](../../../../deploy/sandbox/README.md)：隔离执行部署。
- [`tests/security/`](../../../../tests/security/README.md)：安全测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
