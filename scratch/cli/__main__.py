"""交互层:CLI REPL 入口。

用法(项目根目录):python -m scratch.cli [--verbose]
"""
import argparse

from scratch.core import Agent, AgentError, LLMClient

EXIT_WORDS = {"退出", "quit", "exit", "q"}
CLEAR_WORDS = {"清空", "clear"}


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="helloagent", description="HelloAgent:对话 Agent(DeepSeek)"
    )
    parser.add_argument("--verbose", action="store_true", help="打印工具调用过程")
    args = parser.parse_args()

    try:
        agent = Agent(LLMClient())
    except ValueError as exc:
        print(f"[配置错误] {exc}")
        return

    print("HelloAgent 对话助手。输入消息开始对话;")
    print("输入 退出/quit 结束,清空/clear 清空历史。")
    while True:
        try:
            text = input("\n你> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见!")
            break
        if not text:
            continue
        if text in EXIT_WORDS:
            print("再见!")
            break
        if text in CLEAR_WORDS:
            agent.reset()
            print("已清空对话历史。")
            continue

        try:
            response = agent.chat(text)
        except AgentError as exc:
            print(f"[Agent 错误] {exc}")
            continue

        if args.verbose:
            for step in response.steps:
                mark = "✓" if step.result.ok else "✗"
                outcome = step.result.data if step.result.ok else step.result.error
                print(f"  [{mark}] {step.name}{step.arguments} → {outcome} ({step.elapsed:.3f}s)")
        print(f"Agent> {response.text}")
        if response.result is not None:
            print(f"      [结果] {response.result}")


if __name__ == "__main__":
    main()
