# HelloAgent

入门对话 Agent 工程:Agent 作为**任务编排层**,通过 Function Calling 调用**应用层**的工具。
当前工具为加减乘除占位,逐步扩展(时间/天气/联网搜索),最终接入 CV 算法(COCO 检测 / ImageNet 分类 / COCO 分割)。

路线:**CLI 先行(V0)→ Web 浏览器版(V1)→ 与 Pi Agent 框架双轨对照(V2)**。
阶段一(scratch/)全部从零手写、零框架依赖;阶段二(framework/)用成熟框架重写同样功能。

- 架构与设计:[docs/design.md](docs/design.md)
- 版本路线图:[docs/roadmap.md](docs/roadmap.md)
- 验收场景契约:[contracts/scenarios.md](contracts/scenarios.md)
- English: [README.md](README.md)

## 快速开始

```bash
pip install -r requirements.txt

# 1. 配置 API Key
cp .env.example .env
#    编辑 .env,填入 DEEPSEEK_API_KEY=sk-xxxx

# 2. 运行测试(用假 LLM 驱动,不调真实 API)
python -m pytest scratch/tests/ -v

# 3. 启动对话(项目根目录)
python -m scratch.cli            # 普通模式
python -m scratch.cli --verbose  # 显示工具调用过程
```

## 使用

```
你> 3加5等于多少
Agent> 3 + 5 = 8
      [结果] 8

你> 那再乘以2呢        ← 多轮:指代前文结果
你> 算一下 (3+5)×2     ← 单请求多步:先 add 后 multiply
你> 5除以0             ← 错误路径:模型友好解释"除数不能为零"
你> 今天天气怎么样      ← 拒答:模型说明自己只会计算
你> 清空               ← 清空对话历史
你> 退出               ← 结束
```

## 项目结构

```
HelloAgent/
├── CLAUDE.md           # AI 协作者必读:红线、命令、坑
├── docs/               # design.md(设计)+ roadmap.md(版本路线图)
├── specs/              # 契约权威定义(WHAT: interfaces/;HOW: modules/)
├── tools/              # 应用层 + 工具网关(共享、框架无关)
│   ├── spec.py         #   ToolSpec / ToolResult 契约定义
│   ├── registry.py     #   工具网关:register / get_schemas / call
│   └── add.py ...      #   加减乘除(每个算法一个文件,含契约自注册)
├── contracts/          # 验收场景契约:两阶段共跑
├── scratch/            # 阶段一:从零手写(零框架依赖)
│   ├── core/           #   Agent 核心库:llm.py + agent.py + config.py
│   ├── cli/            #   命令行前端:python -m scratch.cli
│   └── tests/          #   单测(假 LLM,不调真实 API)
├── web/                # Web 前端(V1.1 起)
└── framework/          # 阶段二:Pi Agent 重写(V2.0 起)
```

## 新增一个工具

1. 在 `tools/` 新建 `mytool.py`:实现函数 + `TOOL = ToolSpec(name, description, parameters)` + `register(TOOL, fn)`
2. 在 `tools/__init__.py` 中 import 该模块

将来接入 COCO 检测等 CV 算法,步骤完全相同。

## 当前进度

- ✅ V0.1 地基:三层结构、契约、网关、单测
- ✅ V0.2 对话闭环:FC、多轮、多步、错误兜底
- ⏳ V0.3 会话工程化:多会话、持久化、参数校验(见 roadmap.md)
