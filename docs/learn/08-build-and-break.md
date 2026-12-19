# 08 动手:添加与破坏

> **你将学到**:亲手新增一个工具、观察权限与流式输出,并故意制造故障观察系统的防护行为。
> **前置知识**:读完 [06 工具与错误](06-tools-and-errors.md) 与 [07 护栏与可靠性](07-guardrails-and-reliability.md)。**预计时间**:25 分钟。

建议在动手前先确认单测全部通过:

```bash
python -m pytest tests/ -v
```

## 实验一:新增 `WordCount` 工具

### 1. 新建工具文件

在 `tools/word_count.py` 写入函数、元数据与自注册:

```python
"""WordCount 工具:统计文本中的单词数量。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="WordCount",
    description="统计一段文本中的单词数量。当用户要求统计词数时使用。",
    parameters={
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "要统计的文本"},
        },
        "required": ["text"],
    },
    read_only=True,
)


def word_count(text: str) -> ToolResult:
    """统计以空白分隔的单词数量。"""
    return ToolResult.success({"words": len(text.split())})


register(TOOL, word_count)
```

这是一个只读工具,所以 `read_only=True`,执行前不会询问权限。

### 2. 显式登记

在 `tools/__init__.py` 的导入行加入 `word_count`:

```python
from tools import bash, edit, glob, grep, read, word_count, write  # noqa: F401
```

导入即注册。到这里,网关已经认识新工具,编排层代码一行都不用改。

### 3. 验证

直接调用网关:

```bash
python -c "from tools import call; print(call('WordCount', {'text': 'hello world'}))"
```

预期得到成功结果(数据为 `{"words": 2}`)。再启动 CLI,问"hello world 有几个单词",
使用 `--verbose` 确认模型是否调用 `WordCount`。

### 4. 补测试并修正旧断言

现有测试会精确断言内置工具集合,因此新增工具后需要同步更新两处断言:

- `tests/test_tools.py`:`TestRegistry.test_builtin_tool_set` 中的工具名集合;
- `tests/test_agent.py`:`test_single_text_response_streams` 中传给 LLM 的工具名集合。

把 `"WordCount"` 加入预期集合,并在 `tests/test_tools.py` 中为 `word_count` 增加纯函数测试。

### 想一想

系统提示词里列出了推荐使用的工具,但并没有写 `WordCount`。
加入新工具后,模型能不能稳定地调用它?描述、Schema 和系统提示词分别起了什么作用?
试着把 `description` 改得含糊一些,再观察模型的选择。

## 实验二:观察权限与流式输出

启动 `python -m helloagent --verbose`,依次尝试:

1. 让 Agent 读取一个文件——`Read` 是只读工具,不会请求确认;
2. 让 Agent 创建或修改一个文件——`Write`/`Edit` 会先询问:
   - 输入 `n` 拒绝:观察模型如何解释失败;
   - 输入 `y` 允许一次:文件被修改;
   - 输入 `a` 总是允许:同一个工具后续不再询问;
3. 观察文本是否逐段流式出现,工具调用与结果如何穿插;
4. 在模型生成过程中按 `Ctrl+C`,观察是否显示"已中断当前请求。"并回到提示符。

## 实验三:故意弄坏它

以下实验用来观察防护机制,不会破坏仓库。每次实验后恢复正常配置。

### 1. 触发护栏

```bash
MAX_TOOL_ROUNDS=1 python -m helloagent --verbose
```

然后提出一个需要多步工具调用的问题,例如"先读 README.md,再修改 notes.txt"。
第一轮工具执行完后循环到达上限,CLI 打印 `错误: 达到最大工具调用轮数(1),已中止`,
进程不会退出,可以继续输入。

思考:为什么 1 轮不够完成"先 Read 后 Edit"?(提示:模型给出最终文本也需要一次 LLM 调用。)

### 2. 让工具收到坏参数

直接绕过模型,调用网关:

```bash
python -c "from tools import call; print(call('Read', {'file_path': 'missing.txt'}))"
python -c "from tools import call; print(call('Read', {}))"
python -c "from tools import call; print(call('NoSuchTool', {}))"
```

分别观察业务失败、参数缺失、未知工具如何统一变成失败结果,而不是让程序崩溃。

### 3. 模拟 LLM 调用失败与中断

阅读 `tests/test_agent.py` 中的 `FailingLLM` 用法,尝试自己写一个测试:

- 假 LLM 抛出 `LLMError` 或普通异常 → `agent.chat()` 抛 `LLMError`;
- 假 LLM 抛出 `KeyboardInterrupt` → `agent.chat()` 抛 `ChatAborted`;
- 断言 `agent.history()` 已回滚本轮消息,长度回到调用前。

### 4. 对比思考模式

```bash
DEEPSEEK_DISABLE_THINKING=0 python -m helloagent --verbose
```

观察开启思考模式后工具调用是否仍然稳定;再恢复默认(`1`)对比。

### 5. 体验会话与上下文

1. 和 Agent 聊几轮,输入 `/exit` 退出;
2. 用 `python -m helloagent --continue` 恢复,确认它能记得前文;
3. 输入 `/status` 查看历史消息数与估算 token;
4. 输入 `/compact` 压缩上下文,再继续提问;
5. 查看 `.helloagent/sessions/` 下的 JSONL 文件,找到会话 ID 后用 `--resume <id>` 恢复。

## 实验四:对着契约核对行为

做完以上实验,试着回答并到 `specs/` 中核对:

1. 编排层对外暴露哪些方法、事件与异常?→ [spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md)
2. 网关的注册、schema 汇总、元数据查询、调度语义是什么?→ [spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)
3. 内置工具的参数、结果与限制是什么?→ [spec_builtin_tools.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_builtin_tools.md)
4. 循环、权限、回滚、会话与压缩的规则是什么?→ [spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md)
5. CLI 的本地命令、参数、权限询问与输出格式是什么?→ [spec_cli.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_cli.md)
6. LLM 流式解析、错误分类与配置项是什么?→ [spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)

## 接下来

- 想理解设计取舍 → [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)
- 想参与后续版本 → [项目路线](../project/roadmap.md)
- 想查术语 → [术语表](../glossary.md)
