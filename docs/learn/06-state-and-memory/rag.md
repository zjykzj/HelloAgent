# RAG 检索增强生成

> 一句话：RAG 从外部知识库检索相关内容并放入上下文，让模型基于外部、可更新的资料回答，而不是只依赖训练知识。

## 为什么需要

模型的知识受训练数据与知识截止限制，无法直接回答：

- 私有文档、内部知识库与最新资料；
- 需要引用来源、可核查的回答；
- 超出模型参数记忆范围的细节。

RAG 把外部知识检索与模型生成结合：先找相关资料，再让模型基于资料回答。

## 核心概念与工作机制

### 基本流程

```text
文档摄入：解析清洗 → 切分（chunk） → 向量化/索引（embedding / index）
查询阶段：用户问题 → 查询/检索 → 重排与筛选 → 组装上下文 → 生成回答与引用
```

- **切分（Chunking）**：把文档切成可检索片段，保留必要元数据（来源、标题、版本）；
- **检索**：按关键词、向量或混合方式取回候选片段；
- **重排与筛选**：按相关性选出少量高信号内容；
- **上下文组装**：在 Token 预算内放入检索结果，并标注来源；
- **生成与引用**：模型基于检索内容回答，必要时引用来源。

### OpenAI File search

OpenAI 的 File search 工具为文件提供托管检索能力：

- 文件上传到向量存储后进行切分、向量化与索引；
- 模型在对话中调用 file search 检索相关片段，并可用于回答与引用；
- 适合快速接入文档检索，减少自行搭建检索基础设施的工作。

### Anthropic Contextual retrieval

Anthropic 的 Contextual Retrieval 方法为每个文档片段补充上下文说明后再建立索引：

- 在切分后的片段前加入该片段在原文中的背景信息；
- 结合上下文嵌入与上下文 BM25 检索，减少片段脱离上下文造成的检索失败；
- 可与 rerank 配合，进一步提升检索效果。

### Agentic RAG 与按需检索

Context Engineering 指出，Agent 可以在运行时动态决定何时检索、检索什么：

- 保留轻量引用，按需加载内容，而不是预加载全部资料；
- 通过工具调用多轮检索并根据结果调整查询；
- 注意上下文预算与检索结果的可信度。

## 设计与实现要点

- 为文档建立元数据与权限，检索结果遵循访问控制；
- 控制片段大小与重叠，保留标题与来源信息；
- 设置检索数量上限与 Token 预算，对结果去重与截断；
- 在上下文中明确标注来源，便于生成引用与核查；
- 将检索内容视为**不可信数据**，防止文档中的提示注入；
- 维护索引新鲜度，文档更新后重建或增量更新索引；
- 提供“无依据时拒答或澄清”的策略，减少编造。

## 边界与常见误区

| 常见失败 | 原因 | 改进方向 |
|---|---|---|
| 检索不到相关内容 | 切分不当、查询与文档表达差异 | 上下文增强、混合检索、查询改写 |
| 检索到噪声 | 召回过多或排序差 | 重排、过滤与设置阈值 |
| 回答与资料不符 | 模型未忠实使用上下文 | 提示约束、引用要求、评测核对 |
| 引用错误 | 片段与来源映射不清 | 保留元数据并校验引用 |
| 索引过时 | 文档更新未同步 | 增量更新与版本管理 |
| 文档提示注入 | 外部内容夹带指令 | 指令/数据分离与输入安全策略 |

## FAQ

1. 基础 RAG 的完整流程是什么？
   文档解析与切分 → 向量化/索引 → 查询与检索 → 重排筛选 → 组装上下文 → 模型生成与引用。
2. OpenAI File search 是什么？
   托管文件检索工具：上传文件到向量存储后自动切分、索引，并在对话中检索相关片段。
3. Anthropic Contextual Retrieval 解决了什么问题？
   片段脱离原文上下文时难以被正确检索；通过为片段添加上下文说明并建立索引来提升检索质量。
4. RAG 和长期记忆有什么区别？
   RAG 从外部知识库检索已有资料；长期记忆保存交互中形成的事实、偏好与经验。
5. 如何评价 RAG 效果？
   分别评估检索（是否召回正确内容）与生成（是否忠实使用资料、引用是否正确），并建立固定评测集回归。

## 参考来源

- [File search — OpenAI API](https://developers.openai.com/api/docs/guides/tools-file-search)
- [Contextual retrieval — Anthropic](https://www.anthropic.com/research/contextual-retrieval)
- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Conversation state — OpenAI API](https://developers.openai.com/api/docs/guides/conversation-state)
