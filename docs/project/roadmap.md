# 项目路线与进度

> 本页是版本规划与当前进度的唯一来源。验收场景清单见
> [contracts/scenarios.md](https://github.com/zjykzj/HelloAgent/blob/main/contracts/scenarios.md);
> 架构与契约见 [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)。

- 定位:入门对话 Agent 工程 —— CLI 先行(V0)→ Web 浏览器版(V1)→ 与 Pi Agent 框架双轨对照(V2)
- 原则:阶段一(`scratch/`)全程从零手写、零框架依赖;每个版本 = 可运行 + 可演示 + 一个验收节点

## 1. 总体路线

| 时代 | 版本 | 主线 | 里程碑 |
|---|---|---|---|
| CLI 时代 | V0.x | 从零手写核心 + 命令行对话 | 核心成熟、契约齐备,再开 Web |
| Web 时代 | V1.x | 浏览器版(DeepSeek / 豆包 / ChatGPT 形态) | core 零改动换前端 |
| 双轨时代 | V2.x | Pi Agent 重写核心,契约双跑对照 | 验证"架构对了,框架可换" |

## 2. 版本总览

| 版本 | 主题 | 一句话验收 | 状态 |
|---|---|---|---|
| V0.1 | 地基 | pytest 全绿(不调 LLM) | ✅ 2026-12-16 |
| V0.2 | 对话闭环 | "3+5"、多轮指代、多步调用、除零友好解释 | ✅ 2026-12-16 |
| V0.3 | 会话工程化 | 重启后恢复会话继续聊;坏参数被 Schema 校验友好拒绝 | ⏳ 当前 |
| V0.4 | 流式与中断 | 逐字打字机输出;双工具并行耗时 ≈ max;Ctrl+C 秒停 | |
| V0.5 | 上下文管理 | 连续 200 轮长对话不超限、不丢近期上下文 | |
| V0.6 | 工具扩展 | "现在几点 / 北京天气 / 今天新闻"全走工具 | |
| V0.7 | 体验与观测 | `--cost` 查账单;contracts 一键回归全绿 | |
| V1.0 | Web 后端 | curl 收到流式响应,core 零改动 | |
| V1.1 | Web 前端 | 浏览器完整对话:ChatGPT 式布局、流式渲染、会话列表 | |
| V1.2 | Web 增强 | 工具调用过程可折叠可视化;停止生成按钮 | |
| V2.0 | Pi 重写核心 | `framework/` 实现同批契约 | |
| V2.1 | 对照报告 | 契约双跑全绿 + 功能矩阵 / 代码量 / token 成本对比表 | |

## 3. 版本明细

### V0.1 地基 ✅(2026-12-16)

- [x] 分层结构 + `ToolSpec` / `ToolResult` 契约 + 工具网关(自注册)
- [x] 加减乘除四个工具,各占一个文件
- [x] 配置分离(`.env` / 环境变量)
- [x] tools 纯函数单测

### V0.2 对话闭环 ✅(2026-12-16)

- [x] LLM 客户端封装(OpenAI 兼容协议,SDK 重试)
- [x] Agent 循环:FC 多步 + 多轮历史 + `MAX_TOOL_ROUNDS` 护栏
- [x] 错误路径:除零回传、LLM 失败回滚、坏参数兜底
- [x] CLI REPL:退出 / 清空 / `--verbose`
- [x] 假 LLM 单测覆盖验收场景 1～4 与护栏、回滚

### V0.3 会话工程化 ⏳(当前)

目标:

- [x] core / cli 分离重构(2026-12-17)
- [ ] 多会话:新建 / 切换 / 列表 / 删除
- [ ] 会话持久化:JSONL(`data/sessions/<id>.jsonl`)
- [ ] 历史恢复与续聊
- [ ] 参数 Schema 校验:注册时校验函数签名与 spec 一致;调用前按 JSON Schema 校验(替代 TypeError 兜底)
- [ ] CLI 会话命令:`/new` `/list` `/load`

开发步骤:

1. [ ] Session 类(历史、id、保存 / 加载)
2. [ ] JSONL 读写 + `data/sessions/` 目录管理
3. [ ] CLI 会话命令
4. [ ] Schema 校验器 + 网关接入
5. [ ] 单测 + contracts 场景固化

验收:重启进程后 `/load` 恢复会话继续对话;错误参数被友好拒绝(不再靠 TypeError 兜底)。

### V0.4 流式与中断

功能:

- [ ] LLM 流式接口(`stream=True`)
- [ ] 逐 token 打印(打字机效果)
- [ ] 流中解析 `tool_calls` 增量
- [ ] 并行工具调用(耗时 ≈ max)
- [ ] Ctrl+C 中断(保留已生成内容与历史)

开发步骤:

1. [ ] `llm.py` 增加流式生成器
2. [ ] core 适配流式
3. [ ] 并行执行器(ThreadPoolExecutor)
4. [ ] 键盘中断处理
5. [ ] 单测 + 契约固化

验收:输出逐字出现;双工具并行耗时 ≈ max;Ctrl+C 秒停。

### V0.5 上下文管理

功能:

- [ ] token 估算(先字符估算,后续可换计数 API)
- [ ] 滑窗裁剪(保留 system + 最近 N 轮)
- [ ] 超阈值 LLM 摘要压缩旧历史

开发步骤:

1. [ ] token 估算函数
2. [ ] 请求前裁剪拦截器
3. [ ] 摘要器
4. [ ] 长对话压测(200 轮)
5. [ ] 单测

验收:连续 200 轮不超限、近期上下文不丢、成本稳定。

### V0.6 工具扩展

功能:

- [ ] 时间 / 日期工具(自定义)
- [ ] 天气工具(Open-Meteo 封装)
- [ ] 联网搜索工具(duckduckgo_search)
- [ ] (可选)MCP 客户端(可后置 V0.7)

开发步骤:

1. [ ] 时间工具(练 `ToolSpec` 契约)
2. [ ] 天气工具(练 HTTP 封装)
3. [ ] 搜索工具(练第三方库封装)
4. [ ] 注册 + 单测
5. [ ] 演示验收

验收:"现在几点 / 北京天气 / 今天新闻"全走工具,`--verbose` 可见调用链。

### V0.7 体验与可观测性

功能:

- [ ] rich 彩色输出 + markdown 渲染
- [ ] 结构化日志落盘(每轮 trace:token / 耗时 / 工具)
- [ ] 会话成本账单(`--cost`)
- [ ] (可选)多 provider 配置化
- [ ] facade 契约测试:与 `specs/interfaces/spec_agent_facade.md` 对齐(V2 双轨验收基线)
- [ ] contracts 契约测试补齐 + 文档收官

开发步骤:

1. [ ] rich 集成
2. [ ] logging 结构化 + trace
3. [ ] 成本账本
4. [ ] provider 配置化
5. [ ] facade 契约测试 + 文档收官

验收:`--cost` 查账单;V0 全部验收场景一键回归全绿。

### V1.0 Web 后端

功能:

- [ ] FastAPI + SSE 流式 `/chat`
- [ ] 会话 CRUD API(列表 / 新建 / 加载 / 删除)
- [ ] 复用 `scratch/core`(核心零改动)
- [ ] CORS

开发步骤:

1. [ ] FastAPI + sse-starlette
2. [ ] 会话存储(JSONL 或 SQLite)
3. [ ] 流式接口
4. [ ] API 测试
5. [ ] 本地启动脚本

验收:curl 收到流式响应;core 零改动。

### V1.1 Web 前端

功能:

- [ ] ChatGPT 式布局:会话列表 + 对话区 + 输入框
- [ ] 流式渲染
- [ ] markdown / 代码高亮
- [ ] 会话管理 UI

开发步骤:

1. [ ] 选型(Vite + Vue3,或原生 JS + marked + highlight.js)
2. [ ] 布局
3. [ ] SSE 对接
4. [ ] 渲染组件
5. [ ] 会话管理

验收:浏览器完整对话体验。

### V1.2 Web 增强

功能:

- [ ] 工具调用过程折叠面板(复用 `ToolCallRecord`)
- [ ] 停止生成按钮
- [ ] 错误友好提示
- [ ] (可选)思考过程展示

开发步骤:

1. [ ] SSE 增加 step 事件
2. [ ] 前端过程面板
3. [ ] 停止接口
4. [ ] 打磨

验收:点开步骤看每次工具调用参数 / 结果 / 耗时。

### V2.0 Pi 重写核心

功能:

- [ ] 编排层整层替换:Pi 即编排层
- [ ] 网关桥:`get_schemas` + `call` 包装成 Pi 的工具协议(网关级适配一次,`tools/` 零改动)
- [ ] facade 适配器:Pi 包成与 `specs/interfaces/spec_agent_facade.md` 一致的 Agent 形状(CLI 零改动)

开发步骤:

1. [ ] 选 Pi 的 Python 移植(维护活跃者,推荐 pi-agent-core 层)
2. [ ] 按 V0 清单逐项映射
3. [ ] 网关桥 + facade 适配器
4. [ ] contracts 试跑

验收(三条客观标准,同时成立):

- [ ] `tools/` 零改动
- [ ] `scratch/cli/` 零改动
- [ ] contracts 同批场景双跑全绿

### V2.1 对照报告

功能:

- [ ] contracts 双跑全绿
- [ ] 对照表:功能矩阵 / 代码量 / token 成本

开发步骤:

1. [ ] 契约双跑
2. [ ] 报告写进文档

验收:同一批契约测试两实现全绿 + 对照报告。

## 4. 工具策略:自定义 vs 开源

原则:**薄封装自己写(练契约),重能力借开源(别造轮子)。**

| 工具 | 来源 | 说明 |
|---|---|---|
| 四则运算 | 自定义 ✅ | 保留为"契约教学样例" |
| 时间 / 日期 | 自定义 | 10 行薄封装,练手最佳素材 |
| 天气 | 自定义封装 Open-Meteo | 免费、无需 key,HTTP 封装练习 |
| 联网搜索 | duckduckgo_search / Tavily | 先 DDGS(零成本),再视情况 Tavily |
| 文件读写 / 目录 | 自定义 | Web 阶段加目录白名单;或接 MCP filesystem server |
| 代码执行 | 开源沙箱 E2B / Pyodide | **安全红线,不自研沙箱**;Web 阶段再上 |
| 工具生态 | MCP 客户端协议(官方 SDK) | 接入社区工具;可后置 V0.7 |

## 5. 推进原则

1. **顺序严格串行**:V0 全部收敛(契约测试全绿)再开 V1,避免 Web 跟着变动的核心返工。
2. **一个功能一个 commit**:每版的开发步骤即 commit 顺序,验收节点即里程碑。
3. **core / cli 分离是全局关键**(已完成):它决定 V1.0 能否做到"core 零改动"。
4. **安全红线**:代码执行工具必须借开源沙箱(E2B / Pyodide),不自研。
5. **阶段二选 pi-agent-core**:通用 Agent 循环、不带领域工具,与 `scratch/core` 同构,对照才有意义。
6. **换框架只改编排层**:编排层整层替换,工具适配在网关级做一次;V2 客观验收见
   [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md) §6。
7. **契约变更走 SDD**:凡改动 `specs/` 记录的契约,先更新 spec 再实现,实现后做一致性核对。
