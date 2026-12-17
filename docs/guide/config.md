# 配置参考

配置从**项目根目录的 `.env` 文件**(存在则加载)和**环境变量**读取;同名时环境变量优先。

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | *(空,必填)* | DeepSeek API Key;未配置时启动报配置错误 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容端点 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 使用的 DeepSeek 模型名 |
| `DEEPSEEK_DISABLE_THINKING` | `1` | `1`=关闭思考模式(保证工具调用结构化输出);`0`=打开 |
| `DEEPSEEK_TEMPERATURE` | `0.7` | 采样温度 |
| `DEEPSEEK_MAX_TOKENS` | `2048` | 单次模型回复的最大 token 数 |
| `MAX_TOOL_ROUNDS` | `10` | 单个请求内工具调用的最大轮数(护栏) |

## 配置示例

`.env` 示例(与仓库中的 `.env.example` 一致):

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx

# 以下均有默认值,按需覆盖
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-flash
# DEEPSEEK_DISABLE_THINKING=1
# DEEPSEEK_TEMPERATURE=0.7
# DEEPSEEK_MAX_TOKENS=2048
# MAX_TOOL_ROUNDS=10
```

## 注意事项

- `.env` 不入库,请勿把真实 Key 提交到 Git;
- 配置在程序启动时读取,修改后需要重启 CLI;
- 打开思考模式(`DEEPSEEK_DISABLE_THINKING=0`)可以看到推理过程,但可能影响工具调用的结构化输出;
- 配置文件的位置与解析逻辑在 `scratch/core/config.py`,契约定义见 `specs/modules/spec_llm.md`。
