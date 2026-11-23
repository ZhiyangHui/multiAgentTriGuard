# 工具执行协议与生命周期

`workers/tool_runner/runtime/`

接收受控请求、校验协议、调度工具并返回大小受限的结果。

## 计划存放

请求解析、超时协作、输出上限、退出码、清理与异常封装。

## 职责边界

内部请求对象本身不证明授权；执行通道需有信任边界，OS 资源限制由隔离环境落实。

## 协作关系

- [`workers/tool_runner/tools/`](../tools/README.md)：工具实际实现。
- [`backend/app/security/sandbox/`](../../../backend/app/security/sandbox/README.md)：L3 隔离环境管理。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)

## 双 Agent 最小闭环（2026-10-12）

main.py 提供固定 read_file、受限驻留和启动自检入口，不执行任意代码。运行镜像仅包含虚构资料与用于符号链接边界验证的虚构标记。
