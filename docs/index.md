# HelloAgent 文档

> 两套并列文档：先用《构建 Agent》学习原理，再通过《HelloAgent 实践手册》了解能力全景与最新版本用法。

| 文档 | 定位 | 主要内容 | 更新节奏 |
|---|---|---|---|
| **[构建 Agent](build-agent/index.md)** | 原理课程 | Agent 能力、架构、单元原理、组装、测试与验收 | 按主题逐步增加能力，每个主题对应一次版本演进 |
| **[HelloAgent 实践手册](handbook/index.md)** | 能力与使用 | 能力地图、逐版本实现路线、最新发布版本使用说明 | 能力地图随版本路线更新；使用说明始终跟随最新 release |

## 一、构建 Agent

面向学习者的 Agent 入门课程：从最小 Agent 开始，每个主题交付一个完整可运行的实现，并沿主题逐步增加能力。

- [课程总览](build-agent/index.md)
- [01 最小 Agent 实现](build-agent/01-minimal-agent/index.md)
- [02 工作区 Agent 实现](build-agent/02-workspace-agent/index.md)
- [03 有记忆的 Agent 实现](build-agent/03-memory-agent/index.md)

## 二、HelloAgent 实践手册

与课程并列的使用与能力文档，不要求先了解工程实现细节。

- [手册导读](handbook/index.md)
- [能力地图](handbook/capabilities.md)：能力全景、当前状态与逐版本实现路线
- [使用说明](handbook/usage.md)：始终对应最新发布版本的使用方式

## 推荐阅读路径

- **学习原理** → 读《构建 Agent》课程；
- **了解能力全景与版本规划** → 读《能力地图》；
- **实际运行最新版本** → 读《使用说明》；
- **进一步了解契约与实现细节** → 自行查看代码仓库中的 `specs/` 与源码。
