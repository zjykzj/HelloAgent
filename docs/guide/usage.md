# 使用与配置

本页说明 CLI 的交互方式、输出含义、配置项与常见问题的处理。

## 启动

在**项目根目录**运行:

```bash
python -m scratch.cli            # 普通模式
python -m scratch.cli --verbose  # 显示每次工具调用的参数、结果与耗时
```

## 交互命令

在 `你>` 提示符下输入:

| 输入 | 作用 |
|---|---|
| 任意文本 | 发送给 Agent,等待回复 |
| `清空` / `clear` | 清空当前会话历史(保留系统提示词),重新开始 |
| `退出` / `quit` / `exit` / `q` | 结束程序 |
| 空行 | 忽略,不发送 |
| `Ctrl+C` / `Ctrl+D` | 结束程序 |

## 看懂输出

```text
Agent> 3 + 5 = 8
      [结果] 8
```

- `Agent>` 后是**自然语言答复**,由大模型生成;
- `[结果]` 是本轮最后一次工具调用**成功**时返回的结构化数据;没有成功结果时不显示;
- `--verbose` 会在答复前额外打印每一步工具调用:

```text
  [✓] add{'a': 3, 'b': 5} → 8 (0.001s)
  [✗] divide{'a': 5, 'b': 0} → 除数不能为零 (0.000s)
```

`✓` 表示工具执行成功,`✗` 表示工具返回了错误。错误信息会交给模型,由它向用户解释。

<a id="config"></a>
## 配置

配置从**项目根目录的 `.env` 文件**(存在则加载)和**环境变量**读取;同名时环境变量优先。
配置在启动时读取一次,修改后需要重启 CLI 才会生效。

`.env` 示例(与仓库中的 `.env.example` 一致):

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx

# 以下均有默认值,按需覆盖
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-flash
# 关闭思考模式(1=关闭,0=打开):保证工具调用以结构化形式输出
# DEEPSEEK_DISABLE_THINKING=1
# DEEPSEEK_TEMPERATURE=0.7
# DEEPSEEK_MAX_TOKENS=2048
# MAX_TOOL_ROUNDS=10
```

各配置项的类型、默认值与契约语义以
[specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)
为准。

常见用途:

| 想做什么 | 改什么 |
|---|---|
| 换模型 | `DEEPSEEK_MODEL` |
| 观察模型推理过程 | `DEEPSEEK_DISABLE_THINKING=0`(可能影响工具调用的结构化输出) |
| 调整单次回复长度上限 | `DEEPSEEK_MAX_TOKENS` |
| 调整单请求工具调用上限 | `MAX_TOOL_ROUNDS` |

> `.env` 不要提交到 Git;真实 Key 只放在本地或环境变量中。

## 错误与排查

| 现象 | 原因与处理 |
|---|---|
| `[配置错误] 未配置 DEEPSEEK_API_KEY...` | `.env` 不存在或 Key 为空。按 [快速开始](quickstart.md#api-key) 配置后重启。 |
| `ModuleNotFoundError: No module named 'scratch'` | 没在项目根目录运行。`cd` 到仓库根目录再执行 `python -m scratch.cli`。 |
| `抱歉,模型服务调用失败:...` | 重试后仍失败的 LLM 请求(网络、Key、额度或端点配置)。本轮历史已回滚,可直接重新提问;检查 `.env` 中的 Key 与 `DEEPSEEK_BASE_URL`。 |
| `[Agent 错误] 达到最大工具调用轮数(10),已中止` | 单个请求内工具调用轮数超过上限。程序不会退出,可继续输入或换个说法;必要时调大 `MAX_TOOL_ROUNDS`。 |
| 没有显示 `[结果]` | 本轮没有工具调用,或最后一次工具调用失败。用 `--verbose` 查看每一步。 |
| 开启思考模式后工具调用异常 | 思考内容可能干扰结构化输出。恢复 `DEEPSEEK_DISABLE_THINKING=1`。 |

## 已知限制

- 会话历史只保存在内存中,退出后丢失;多会话与持久化在 V0.3 中;
- 仅支持 CLI 交互,不支持流式输出;
- 只内置加减乘除四个工具,非计算类问题会被礼貌拒绝;
- `.env` 修改后需要重启 CLI 才会生效。

版本计划见 [项目路线](../project/roadmap.md)。
