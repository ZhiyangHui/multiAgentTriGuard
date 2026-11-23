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

已实现 Docker 只读工具执行适配器；容器隔离尚未在本机实测。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)

## 双 Agent 最小闭环（2026-10-12）

session.py 为整次任务创建一个无网络、只读、非特权、资源受限容器。启动核对 Docker 实际配置并探测写入、网络与路径边界；结束回收，最长驻留 600 秒。docker.py 保留早期一次性适配器。
