# 阶段二:Pi Agent 重写(V2.0 起)

用成熟 Agent 框架(Pi Agent 的 Python 移植,推荐 pi-agent-core 层)重写 scratch/core 的同样功能,
挂载共享的 tools/,通过 contracts/ 的同一批验收场景,产出双轨对照报告。

规划见 [docs/project/roadmap.md](../docs/project/roadmap.md) 的 V2.0–V2.1。

选型要点:Pi 的三层架构(pi-ai → pi-agent-core → pi-coding-agent)与 scratch/core 同构;
优先选择维护活跃、文档齐全的 Python 移植。
