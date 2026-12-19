# 06 工具与错误

> **你将学到**:工具契约为什么这样设计、网关解决什么问题、只读与权限如何配合,
> 以及为什么"错误也是正常返回值"。
> **前置知识**:读完 [05 消息与记忆](05-messages-and-memory.md)。**预计阅读**:12 分钟。

## 为什么需要工具契约

设想工具越来越多:读文件、写文件、改文件、执行命令、搜索……
如果编排层直接认识每个具体函数,每次新增工具都要改编排代码;
如果工具实现依赖模型的存在,工具也无法被普通程序复用。

所以本工程在两者之间划了一条边界:

- **应用层(工具)**:纯函数 + 一份元数据,对 LLM 完全无感知;
- **编排层**:只认识工具契约,不认识具体实现;
- **网关**:位于两者之间,负责注册、查询与调度,是唯一的耦合点。

契约包含三件事:

1. **元数据**:工具名、描述、参数 JSON Schema —— 给模型看的"说明书";
2. **只读标记**:`read_only` 告诉编排层是否需要执行前确认;
3. **结果类型**:统一的成功 / 失败表示 —— 给编排层处理的结果协议。

## 错误是数据,不是异常

普通程序里,读取不存在的文件通常抛异常。但在对话场景里,这未必是好设计:
异常会打断当前轮次,用户只能看到一条技术错误,模型也没有机会解释或换方案。

本工程的做法是:工具失败时返回一个**失败结果对象**,包含错误消息。
它会被当作工具返回结果回传给模型,模型据此调整下一步。整个过程不抛异常,循环可以正常继续。

概念示意:

```python
def read(file_path):
    path = Path(file_path)
    if not path.exists():
        return failure(f"文件不存在: {file_path}")
    return success({"content": path.read_text()})
```

需要区分两类失败:

| 类型 | 例子 | 处理 |
|---|---|---|
| 预期内的业务失败 | 文件不存在、Edit 匹配到多处、命令超时 | 工具自己返回失败结果,消息给模型处理 |
| 未预期的程序异常 | 代码 bug、依赖崩溃 | 网关兜底捕获,转成失败结果,不让程序崩溃 |

## 只读标记与权限

同样是"工具调用",风险不同:

- `Read`、`Glob`、`Grep` 是**只读工具**,不改动任何东西,执行前不需要确认;
- `Bash`、`Write`、`Edit` 有**副作用**,执行前由编排层调用权限处理器确认。

工具本身不实现权限询问,只在 `ToolSpec` 里声明 `read_only`。
是否允许执行由编排层/CLI 决定,工具保持纯函数、可独立测试。
如果用户拒绝,编排层生成一条失败结果回传给模型,模型会解释或换方案。

## 网关做什么

网关围绕四个动作工作:

| 动作 | 作用 |
|---|---|
| 注册 | 工具模块被导入时登记自己的契约,重名立即报错 |
| 汇总 Schema | 把全部工具契约转成 FC 协议格式发给模型 |
| 查询元数据 | 按工具名返回 `ToolSpec`,供编排层判断 `read_only` |
| 按名调度 | 根据模型给出的名字与参数找到并执行工具,统一兜底异常 |

网关的价值在于**收敛复杂度**:参数缺失、工具不存在、工具内部崩溃都在这一层被转换成统一结果。
这样编排层只需要处理"成功结果"和"失败结果"两种情况,不必关心边界上的各种异常形态。

## 设计工具时的几条经验

- **description 写使用场景**:模型靠它选择工具;只写函数功能往往不够;
- **参数说明要清楚**:类型、单位、取值范围越明确,模型填错的概率越低;
- **不要信任模型传入的参数**:运行时校验类型与取值,尤其是会产生副作用的工具;
- **只读工具优先**:无副作用意味着可以放心自动执行,也易于测试;
- **有副作用的工具要考虑边界与权限**:例如写文件、执行命令、访问网络。

## 在本工程中的对应

- 工具契约与网关协议:[specs/interfaces/spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)
- 内置工具行为约定:[specs/modules/spec_builtin_tools.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_builtin_tools.md)
- 契约类型定义:[tools/spec.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/spec.py)
- 注册、元数据查询与调度兜底:[tools/registry.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/registry.py)
- 工具示例:[tools/read.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/read.py)、[tools/edit.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/edit.py)、[tools/bash.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/bash.py)
- 工具层单测:[tests/test_tools.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_tools.py)

下一课的 [08 动手](08-build-and-break.md) 会带你亲手新增一个工具。

## 自测与练习

1. 为什么编排层不应该直接 import 具体的工具函数?
2. 工具返回失败结果和抛出异常,对对话体验有什么不同?
3. `read_only` 标记由谁声明、由谁使用?为什么权限询问不放在工具函数里?
4. **练习**:不看源码,写出 `Read` 读取不存在文件时应该返回什么。

下一课:[07 护栏与可靠性](07-guardrails-and-reliability.md)
