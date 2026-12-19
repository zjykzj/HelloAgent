# 07 动手:添加与破坏

> **你将学到**:亲手新增一个工具、用假 LLM 写测试,并故意制造故障观察系统的防护行为。
> **前置知识**:读完 [05 工具与错误](05-tools-and-errors.md) 与 [06 护栏与可靠性](06-guardrails-and-reliability.md)。**预计时间**:25 分钟。

建议在动手前先确认单测全部通过:

```bash
python -m pytest scratch/tests/ -v
```

## 实验一:新增 `power` 工具

### 1. 新建工具文件

在 `tools/power.py` 写入函数、元数据与自注册:

```python
"""幂运算工具:实现函数 + 工具契约,import 时自注册。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="power",
    description="计算 a 的 b 次方。当用户要求幂运算时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "底数"},
            "b": {"type": "number", "description": "指数"},
        },
        "required": ["a", "b"],
    },
)


def power(a: float, b: float) -> ToolResult:
    """计算 a 的 b 次方。"""
    return ToolResult.success(a**b)


register(TOOL, power)
```

### 2. 显式登记

在 `tools/__init__.py` 的导入行加入 `power`:

```python
from tools import add, divide, multiply, power, subtract  # noqa: F401
```

导入即注册。到这里,网关已经认识新工具,编排层代码一行都不用改。

### 3. 验证

直接调用网关:

```bash
python -c "from tools import call; print(call('power', {'a': 2, 'b': 3}))"
```

预期得到成功结果(数据为 `8`)。再启动 CLI,问"2 的 3 次方等于多少",看模型是否调用 `power`;
使用 `--verbose` 可以确认调用名与参数。

### 4. 补测试并修正旧断言

现有测试会精确断言内置工具集合,因此新增工具后需要同步更新两处断言:

- `scratch/tests/test_agent.py`:传给 LLM 的工具名集合;
- `scratch/tests/test_tools.py`:网关 schema 的工具名集合。

把 `"power"` 加入预期集合,并在 `test_tools.py` 中为 `power` 增加纯函数测试。

### 想一想

系统提示词里写的是"只会使用提供的工具(加、减、乘、除)"。
加入 `power` 后,模型能不能稳定地调用它?描述、Schema 和系统提示词分别起了什么作用?
试着把 `description` 改得含糊一些,再观察模型的选择。

## 实验二:用假 LLM 写一次测试

翻看 [scratch/tests/test_agent.py](https://github.com/zjykzj/HelloAgent/blob/main/scratch/tests/test_agent.py):

- `ScriptedLLM` 按脚本依次返回回复,并记录每次收到的消息和 schema;
- `tool_reply([...])` 构造"模型请求工具调用"的回复;
- `final_reply(text)` 构造"模型给出最终答复"的回复。

任务:仿照现有测试,写一个使用 `power` 的多步测试——让假 LLM 先请求 `power(2, 3)`,
再返回最终文本,断言工具记录与结果数据正确。全程不调用真实 API。

## 实验三:故意弄坏它

以下实验用来观察防护机制,不会破坏仓库。每次实验后恢复正常配置。

### 1. 触发护栏

```bash
MAX_TOOL_ROUNDS=1 python -m scratch.cli --verbose
```

然后输入 `算一下 (3+5)×2`。第一轮工具执行完后循环到达上限,
CLI 打印 `[Agent 错误] 达到最大工具调用轮数(1),已中止`,进程不会退出,可以继续输入。

思考:为什么 1 轮不够完成 `(3+5)×2`?(提示:模型给出最终文本也需要一次 LLM 调用。)

### 2. 让工具收到坏参数

直接绕过模型,调用网关:

```bash
python -c "from tools import call; print(call('add', {'a': 1}))"
python -c "from tools import call; print(call('nope', {}))"
python -c "from tools import call; print(call('divide', {'a': 1, 'b': 0}))"
```

分别观察参数缺失、未知工具、业务失败如何统一变成失败结果,而不是让程序崩溃。

### 3. 模拟 LLM 调用失败

在测试里写一个 `complete()` 直接抛异常的假 LLM,调用 `agent.chat(...)` 后检查:

- 返回的是错误文本而不是异常;
- `agent.history()` 已回滚本轮消息,长度回到调用前。

参考 `scratch/tests/test_agent.py` 中已有的回滚测试。

### 4. 对比思考模式

```bash
DEEPSEEK_DISABLE_THINKING=0 python -m scratch.cli --verbose
```

观察开启思考模式后工具调用是否仍然稳定;再恢复默认(`1`)对比。

## 实验四:对着契约核对行为

做完以上实验,试着回答并到 `specs/` 中核对:

1. 编排层对外暴露哪些方法?返回结构包含什么?→ [spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md)
2. 网关的注册、schema 汇总、调度语义是什么?失败前缀有哪些?→ [spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)
3. 循环的轮数上限、回滚、结果序列化规则是什么?→ [spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md)
4. LLM 客户端的重试、非法 JSON 降级与配置项是什么?→ [spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)

## 接下来

- 想理解设计取舍 → [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)
- 想参与后续版本 → [项目路线](../project/roadmap.md)
- 想查术语 → [术语表](../glossary.md)
