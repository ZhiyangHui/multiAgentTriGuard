# 检测器提示词模板

`prompts/detectors/`

在使用模型检测时定义检测任务及结构化输出。

## 计划存放

检测模板、输入分隔、输出模式及版本说明。

## 职责边界

检测器读取的样本不具有指令权限；检测错误、超时及不确定性应由程序处理。

## 协作关系

- [`backend/app/security/communication/`](../../backend/app/security/communication/README.md)：L1 通信检查与来源追踪。
- [`tests/security/`](../../tests/security/README.md)：安全测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
