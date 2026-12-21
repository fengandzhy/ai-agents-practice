# 第 02 课 · Explore Agentic Frameworks(探索 Agent 框架)

> 约定:标「评注」的段落是我的判断;不标的是课程原文的内容。
> 本课所有代码结论都在本地 `qwen3:8b` 上实测过,输出贴在正文里。

---

## 零、这一课其实是两门课

课程原文(32 KB)里,**能动手跑的部分很少,大部分是微软的产品选型手册**。先把这件事说清楚,免得你花错力气:

| | 内容 | 能不能本地跑 | 对你的价值 |
|---|---|---|---|
| **A. 框架机制** | Client / Agent / Tools / **Session** 四根支柱 | ✅ 能 | **这是真功夫** |
| **B. 产品选型** | MAF vs Foundry Agent Service、declarative vs custom engine、prompt vs hosted agent、Copilot harness | ❌ 全部要 Azure | **面试会问,但做不了** |

> **「评注」** B 部分你要**读懂并能复述**,但别试图动手 —— 它需要 Azure 订阅、Foundry 项目、Entra 身份。
> 找合同工作时,B 部分是"你知道微软的 agent 产品线长什么样"这个信号,**不是技能**。
> 真正的技能全在 A 部分,而 A 部分课程讲得很浅。所以本课件里 A 部分我会讲得比原文深得多。

---

# A 部分 · 框架机制

## 一、⭐ 先补第 01 课的缺口:框架到底替你干了什么

第 01 课的结营考里,你把 agent 答成了「LLM ↔ 工具」两方,漏了**框架**这一方。

这一课的正式入口就是这个。但光靠讲没用 —— **我们把框架那一层拆开给你看。**

### `await agent.run(...)` 这一行背后

```
你的代码                     框架                           LLM
───────────────────────────────────────────────────────────────
agent.run("几点了")  ──→  ① 把 tools 列表转成 JSON schema
                         ② 组装 messages + tools,发请求  ──→  读
                                                          ←──  "我要调 get_time"
                         ③ 解析 tool_calls
                         ④ 【中间件在这里】
                         ⑤ 找到 Python 函数,执行它
                         ⑥ 捕获异常 → 转成 error 文本
                         ⑦ 【中间件在这里】
                         ⑧ 把结果 append 进 messages
                         ⑨ 整个历史 + tools 重发           ──→  读
                                                          ←──  纯文本(无 tool_calls)
                         ⑩ 没有 tool_calls → 停,返回
      ←────────────────   AgentResponse
```

**①–⑩ 全是框架干的。你一行没写,LLM 也一行没执行。**

### 用 middleware 把这一层变成可见的

MAF 提供了 `function_middleware` —— 它在**每一次工具调用的前后**插进去:

```python
from agent_framework import function_middleware, FunctionInvocationContext

@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    print(f"→ {ctx.function.name}({dict(ctx.arguments)})")
    await call_next()                      # ← 真正执行工具的,是这一句
    print(f"← {ctx.function.name} = {ctx.result!r}")

agent = client.as_agent(..., tools=[...], middleware=[trace])
```

**实测输出:**

```
  [MW] → get_weather({'city': 'Bali'})
  [MW] ← get_weather = [<agent_framework._types.Content object ...>]  (0 ms)
A1: The current weather in Bali is 28°C with sunny conditions.
```

三件事值得记:

1. **`await call_next()` 不带参数。**(课程没讲;我第一次写成 `call_next(ctx)`,工具直接报异常挂掉,而且异常被框架吞了 —— 正好是第 01 课第 4 题那个坑的现场版。)
2. **`ctx.result` 不是你 `return` 的字符串**,是一个 `Content` 对象列表 —— 框架在你和模型之间做了一层封装。
3. **中间件站的位置,就是框架那一层。** 你上次写的手工 `calls.append(...)` 日志是山寨版;这才是正规入口。

> **「评注」** middleware 是你以后在生产里一定会用到的东西,用途至少四类:
> **① 可观测**(记录每次调用,上报 metrics)· **② 鉴权**(调用前检查这个用户能不能用这个工具)
> **③ 限流 / 熔断**(第 01 课那个"连调三次"问题)· **④ 改写**(脱敏参数、裁剪过大的返回值)
>
> 第 01 课第 4 题的四条防线里,第 1 条「工具内部 try/except + 自己上报 metrics」—— **更好的做法是写成 middleware**,因为它不用改每个工具。

---

## 二、四根支柱(课程的核心框架图)

课程把 MAF 归纳成四个积木:

```
Client  →  Agent  →  Tools
                  →  Session
```

| 支柱 | 是什么 | 我们本地对应的东西 |
|---|---|---|
| **Client** | 连到模型端点,管认证、请求格式、响应解析 | `OpenAIChatCompletionClient(base_url=localhost:11434/v1)` |
| **Agent** | `client.as_agent()`,把模型连接 + instructions + tools 捆在一起 | 你 `ex03` 里那个 TravelAgent |
| **Tools** | `@tool` 装饰的 Python 函数 | `get_destinations` / `get_weather` / `get_trip_cost` |
| **Session** | `agent.create_session()`,**跨多轮保存对话历史** | ⬅ **本课唯一的新概念** |

前三根你第 01 课已经全部动手做过了。**这一课实际上只新增了一样东西:Session。**

> **「评注」** 课程把 `Client` 单列成一根支柱,是有道理的 —— 它是**唯一一处锁定供应商的地方**。
> 你的 `provider.py` 里只要换掉这一行,整个 agent 代码一个字不用改:
> ```python
> OpenAIChatCompletionClient(base_url="http://localhost:11434/v1")   # 本地 Ollama
> FoundryChatClient(project_endpoint=..., credential=AzureCliCredential())  # Azure
> ```
> **这就是为什么我们能用本地模型学一门微软的课。** 面试里这也是个好答案:"框架的价值之一是把模型供应商收敛到一个可替换的接口后面。"

---

## 三、Session:唯一的新概念

### 问题:LLM 是无状态的

第 01 课结营考第 1 题讲过 —— **LLM 不记得上一轮**。每次请求都要把完整历史重发一遍。

那么"重发"这件事谁来做?**不传 session,就没人做。**

### 实测对照

```python
agent = client.as_agent(name="M", instructions="You are a helpful assistant.")

Q1 = "My name is Hongyuan and I live in Auckland."
Q2 = "What city did I say I live in?"
```

**不传 session:**

```
A1: Hello, Hongyuan! Welcome to Auckland. How can I assist you today?
A2: You haven't mentioned your city in our conversation.        ← 忘了
```

**传同一个 session:**

```python
s = agent.create_session()
await agent.run(Q1, session=s)
await agent.run(Q2, session=s)
```

```
A1: Hello, Hongyuan! Welcome to Auckland. How can I assist you today?
A2: You mentioned living in Auckland in your first message.     ← 记住了
```

**同一个 agent、同一个模型、同样两句话。差别只在有没有传 `session=`。**

### Session 做的事,其实就是一个 list

```python
# 没有 session —— 每次 run 都是全新的
run(Q1) → messages=[Q1]
run(Q2) → messages=[Q2]                     ← Q1 根本没发出去

# 有 session —— session 在攒历史
run(Q1, session=s) → messages=[Q1]
run(Q2, session=s) → messages=[Q1, A1, Q2]  ← 前两条是 session 补上的
```

**Session 不是"记忆力",是"框架替你维护了那个 list"。**

### 还有一个被忽略的效果:省工具调用

在 middleware 实测里:

```
第 1 轮 "What's the weather in Bali?"     → [MW] → get_weather({'city': 'Bali'})
第 2 轮 "Is that warmer than before?"      → (没有调用工具)
```

**第二轮模型没再查天气 —— 它从历史里读到了 28°C。**

> **「评注」** 这是把双刃剑,而且在生产里是个真实的 bug 来源:
>
> ```
> 用户早上问:"北京天气?"   → 工具返回 "5°C"
> 用户下午问:"还是那么冷吗?" → 模型从历史读 5°C,不再查   ← 数据过期了
> ```
>
> **历史里的工具结果,模型会当成仍然有效的事实。** 第 01 课讲的"工具在和模型的知识竞争",在有 session 之后多了一个竞争者:**对话历史**。
>
> 对策:时效性强的工具,在 docstring 里写 `Always call this tool fresh; do not reuse earlier results.`

### Session 的两个坑

```python
create_session(*, session_id: str | None = None) -> AgentSession
```

**① 它只在内存里。**进程重启就没了。要做"用户关掉网页明天回来还记得",得自己持久化(`session.to_dict()` / `from_dict()`)。

**② 它会无限增长。**每轮都往 list 里加,最后撑爆 context(你的 qwen3:8b 是 32768)。所以 `run()` 才有这两个参数:

```python
run(..., compaction_strategy=..., tokenizer=...)
```

`compaction_strategy` = **历史太长时怎么压缩**(丢旧的?摘要化?)。这是第 13 课 Agent Memory 的内容,这里只要知道这个闸门存在。

---

## 四、课程里其余的代码点

### 1. `Annotated` —— 给参数写描述

课程的 notebook 用了你 `ex03` 里没用过的写法:

```python
from typing import Annotated

@tool(approval_mode="never_require")
def check_destination_availability(
    destination: Annotated[str, "The destination to check availability for"]
) -> str:
    """Check if a vacation destination is currently available for booking."""
```

`Annotated[str, "..."]` 里那段字符串会**进 JSON schema 的参数描述**,模型看得到。

> **「评注」** 这正是第 01 课结营考第 5 题的正解落地:
> `days` 该填几 → 写在参数描述里,不是写在 instructions 里。
> `Annotated` 就是写参数描述的官方位置。**你 `ex03` 的两个工具该补上。**

### 2. 多 agent 协作(课程只给了最朴素的一种)

```python
planner  = provider.as_agent(name="planner",  instructions="Break down complex tasks into steps.")
executor = provider.as_agent(name="executor", instructions="Execute the planned steps.", tools=[...])

plan   = await planner.run("Plan a trip to Paris")
result = await executor.run(f"Execute this plan: {plan}")
```

> **「评注」** 这段代码**根本不是多 agent 框架,就是两次普通调用串起来**,编排逻辑是你手写的那个 f-string。
> 真正的多 agent(谁调谁、怎么交接、怎么终止)是第 08 课。
> 另外 MAF 1.26 其实有 `agent.as_tool()` —— **把一个 agent 包装成另一个 agent 的工具**,那才是框架级的做法。这里先知道有这个东西。

#### ⭐ `as_tool()` 的两个坑(实测)

**坑 1:`description` 不写就是空的。** `as_tool()` 默认取 `agent.description`,**不是** `instructions`。不传 `description` 的话,模型看到的是一个没有任何说明的工具,基本不会调。

**坑 2:顺序约束要写在工具的 `description` 里,不要写在 router 的 `instructions` 里。**

```python
# ❌ 错的:用英文把 pipeline 写死
instructions=("You coordinate specialists. First call retrieval_agent to get data, "
              "then pass that data INSIDE the task string to analysis_agent.")

# ✅ 对的:instructions 只说职责,约束进 description
instructions="You coordinate specialists. Answer the user's question. Be brief."
tools=[
    retrieval.as_tool(description="Fetch raw sales figures for a quarter from the database. "
                                  "Call this before any analysis."),
    analysis.as_tool(description="Analyse figures and state the trend. The task string "
                                 "MUST contain the actual figures."),
]
```

**为什么?** 回到第 01 课那条结论:**模型选工具看的是 `tools` schema(名字 + description + 参数),不是 `instructions`。** 约束写在工具自己的说明书上,模型在"挑工具"那一刻就看得到。

**写在 `instructions` 里是最差的一种:**

| | 顺序在哪 | 看得见吗 | 一定执行吗 |
|---|---|---|---|
| 变体 A(写死) | `await a.run()` / `await b.run()` | ✅ 代码里 | ✅ 100% |
| 变体 B 写进 instructions | 一段英文提示词 | ❌ 埋在字符串里 | ❌ 模型可以不听 |
| 变体 B 写进 description | 工具的说明书 | ✅ schema 里 | ❌(但这正是你要的) |

**确定性和可见性一起丢了,是最差的组合。**

> 📌 **`ex03` 的变体 C 本身就是这条规则的范例** —— 它的 `instructions` 只有一句 "You answer the sales questions or analyse data using your tools.",顺序全靠 `get_sales` / `analyze` 两个 docstring 里的 "Use this FIRST" / "Do NOT use this before calling get_sales"。

#### `as_tool()` 改不掉的那个代价

```python
# 变体 B:as_tool 包出来的工具,参数永远只有一个 task 字符串
analysis_agent({'task': 'Q3 2023 sales: NA 12.5M, EU 8.2M, APAC 6.8M. Analyze trend.'})

# 变体 C:普通函数,参数是结构化的
analyze({'figures': 'Q3 2023: NA 12.5M, EU 8.2M, APAC 6.8M', 'question': 'the trend'})
```

三个差别,都是 B 的净损失:

1. **数据要过一遍模型的嘴。** 实测里模型把 `Q3 2023:` 改写成了 `Q3 2023 sales:` —— 这次无害,但它确实动了数据。
2. **数据和意图挤在同一个字符串里**,下游要自己再拆。C 里 schema 替你分好了。
3. **多一整层 LLM。** B 里 `analysis_agent` 是个 agent,收到 task 后要自己再跑一轮才决定调 `analyze`。

**这个代价怎么写 description 都改不掉**,它是 `as_tool()` 签名决定的。

#### ⭐⭐ 翻车现场:把顺序从 instructions 里拿掉之后,B 开始编数据

改完上面那版 description 驱动的 router,实跑 `ex03`:

```
变体 B · agent as tool
Q: Get last quarter's sales figures and tell me the trend.
   → retrieval_agent({'task': 'Fetch raw sales figures for the last quarter from the database.'})
   → analysis_agent({'task': 'Analyse figures and state the trend. The actual figures are
                              [Q3 2023: $12.5M, Q2 2023: $11.2M, Q1 2023: $10.8M]'})
   → get_sales({'quarter': 'Q3 2023'})
   → analyze({'figures': 'Q3 2023: $12.5M, Q2 2023: $11.2M, Q1 2023: $10.8M', ...})
B: The sales trend shows consistent growth from Q1 ($10.8M) → Q2 ($11.2M) → Q3 ($12.5M).
调用序列: ['retrieval_agent', 'analysis_agent', 'get_sales', 'analyze']
```

**Q1 $10.8M、Q2 $11.2M 在数据里根本不存在。** `SALES` 只有一行 Q3 的三个区域数字,没有季度总额、没有历史季度。**全是模型编的**,然后用一个非常自信的句子讲了出来。退出码 0,无异常,无警告。

**怎么编出来的 —— 看调用顺序:**

```
→ retrieval_agent(...)   ┐ 这两行之间没有任何内层调用
→ analysis_agent(...)    ┘ 说明是【同一轮里并行发出的】
→ get_sales(...)         ← retrieval 内部这时才真正去拿数
→ analyze(...)
```

router **没等 `retrieval_agent` 返回**就把 `analysis_agent` 一起发了。可 `analysis_agent` 的接口只有一个 `task: str`,必须当场填满 —— 数据还没到,模型只能编。

另一个细节:它填进去的 `'Analyse figures and state the trend. ...'` 前半句**就是 description 原文**,被一字不差抄进了 task。**它把说明书当成了任务内容。**

#### 修正上面那条结论

「约束写 description」这条说窄了。更准确的说法是:

> **`as_tool()` 根本没有办法表达「工具 B 依赖工具 A 的输出」。**
> 写进 `instructions` 是在**劝**模型按顺序来;写进 `description` 同样只是建议 ——
> 而且少了"先……然后……"的顺序暗示,模型**更容易并行发**。

原版(顺序写在 `instructions`)靠一句英文把这个脆弱性压住了。压不住的时候照样炸,只是更难发现。**description 驱动没把它改坏,是把它暴露出来了。**

变体 C 为什么没事:`analyze` 的 schema 里有个**真实参数 `figures`**,docstring 写着 "exactly as returned by get_sales"。**数据依赖写在类型签名里,不是写在一段英文里。** 模型当然也能往 `figures` 里编,但一个名字明确、说明明确的参数,比一个万能的 `task: str` 难编得多。

#### ⭐ 并行工具调用在这里反咬一口

前面说过框架白送并行工具调用(一轮发多个 `tool_use`,框架并发执行,省一整轮)。变体 B 这里就是那个福利变成灾难的地方:

| 子任务之间 | 并行的效果 | agent-as-tool 合适吗 |
|---|---|---|
| 互相独立(查天气 + 查汇率) | ✅ 白赚一轮 | ✅ 合适 |
| 有数据依赖(A 的输出喂给 B) | ❌ B 拿不到数据,只能编 | ❌ **不要用** |

> **选型结论**
> 1. **有数据依赖就别用 agent-as-tool。** 用变体 C(依赖写进参数),或变体 A(代码写死,100% 可靠)。
> 2. agent-as-tool 留给**互相独立**的子任务 —— 那时并行是纯收益。
> 3. 除非下游 agent 确实需要自己的判断力(不同人格、不同模型、不同工具组、不同权限边界),否则一个 agent + 几个普通工具就够了。

#### 顺带一个发现:写死 pipeline 也没你想的那么"死"

同一次运行里,变体 A 的调用序列是 `['get_sales']` —— **`analyze` 一次都没跑**,答案是 "no trend analysis can be performed"。

可变体 A 明明写死了两行:

```python
data   = await retrieval.run(question)
result = await analysis.run(f"Analyze: {data}")
```

**写死的是「analysis 这个 agent 一定会跑」,不是「analyze 这个工具一定会跑」。** agent 跑起来之后,调不调自己的工具,仍然是模型说了算。

> 代码能保证的边界,到 `agent.run()` 为止。再往里一层,还是模型的地盘。

---

# B 部分 · 产品选型(读懂即可,做不了)

## 五、唯一要记的那个问题

> **谁拥有编排(orchestration)和运行时(runtime)—— 微软,还是你?**

- **编排** = 决定下一步做什么:调模型、用工具、还是把活交给别人。
- **运行时** = 真正执行这些步骤的环境。

课程特别提醒:**这个问题和第 01 课那七种 agent 类型(reflex / goal-based / learning...)是两个维度。**

```
第 01 课分类  = 这个 agent 【行为上】是哪一种       (它想干什么)
第 02 课分类  = 这个 agent 【谁来跑】               (你owns多少)
```

一个 goal-based 的旅行助手,可以跑在下面任何一种平台上。**目标没变,变的是谁拥有它。**

## 六、MAF vs Foundry Agent Service

| | Microsoft Agent Framework (MAF) | Microsoft Foundry Agent Service |
|---|---|---|
| **是什么** | 一个 **SDK**(你 pip 装的那个) | 一个**托管平台 / 部署服务** |
| **代码跑在哪** | **你的进程里** | Foundry 里 |
| **提供什么** | agent、tools、conversation 管理、Azure 身份 | 多模型、Azure AI Search、Bing、代码执行、身份、扩容、可观测 |
| **什么时候用** | 开发阶段、快速迭代 | 要企业级部署和扩容时 |

课程给的"别纠结了"答案:

> **先用 MAF 写 agent,需要上生产时再用 Foundry Agent Service 部署。**

> **「评注」** 翻译成人话:**MAF 是库,Foundry 是云。** 和 `FastAPI` vs `Azure App Service` 是同一种关系。
> 注意课程这句原文很关键:`FoundryChatClient` **只是连到 Foundry 里的一个模型部署,它不创建 Foundry 托管的 agent**。
> 也就是说,**你用 `FoundryChatClient` 时,编排仍然跑在你的进程里** —— 和我们用 Ollama 没有本质区别。

## 七、两条产品线的 agent 类型

### Microsoft 365 Copilot(用户在 Teams / Outlook 里)

| 类型 | 是什么 | 谁来跑 |
|---|---|---|
| **Declarative agent** | 往 Copilot **自己的**编排器和模型上加你的 instructions / 知识 / 动作 | **微软跑**,不用自己托管 |
| **Custom engine agent** | 你自己选模型、编排、知识、技能 | **你跑**,得托管在 M365 之外 |

> 课程特别警告:**别只看 agent 出现在哪个 App 里就下结论。**
> 出现在 Teams 里 ≠ declarative agent。如果背后要你自己的模型和编排,那就是 custom engine agent。
> 而且 custom engine 意味着**安全、合规、Responsible AI 全归你负责**。

### Foundry Agent Service(在 Azure 里)

| 类型 | 是什么 | 谁来跑 | 什么时候选 |
|---|---|---|---|
| **Prompt agent** | 一份版本化的配置(模型+instructions+tools),通过 Responses API 调 | **Foundry 跑编排和运行时** | 要最快上线、不想部署编排代码 |
| **+ Copilot harness**(预览) | **同一种 prompt agent**,换了个托管 runtime | Foundry 跑 harness 和沙箱 | 需要多步文件/工具/技能,且能接受预览限制 |
| **Voice-based prompt agent** | 实时语音 agent | Foundry 管语音编排 | 要语音交互 |
| **Hosted agent** | **你的代码和框架**(MAF / LangGraph)跑在容器里 | **你拥有 agent 逻辑**;Foundry 给端点、身份、扩容、可观测 | 要自己的框架、状态、中间件、多 agent 编排 |

**本课程的 MAF 代码,上生产的路径就是 hosted agent。**

### Copilot harness —— 是运行时,不是新的 agent 类型

课程单独用一节强调这件事,因为**这是最容易考的那个点**:

> harness 是**围绕模型跑 agent 循环的那个引擎**。Microsoft Copilot harness(预览)在运行时决定下一步、调工具、用技能、在沙箱里操作文件、把活派给子 agent。**微软跑这个循环和沙箱,你提供知识、技能和工具。**

```
选了 harness  →  你的资源【仍然是 prompt agent】
              →  仍然通过 Responses API 调
              →  【不会】变成 hosted agent
```

它自带文件系统、shell、web-fetch、子 agent 工具,支持 MCP 工具,以及打包成文件夹 + `SKILL.md` 的可复用技能。**每个对话有独立的沙箱工作区。**

限制(课程明确列出):
- Foundry 里**只能在创建时选**,已有的 agent 不能切换;**不支持 BYO 模型**
- Copilot Studio 里也是创建时选,但**可以从标准 harness 转过来,转不回去**
- **微软不建议 Foundry harness 预览版用于生产**

> **「评注」** 注意 `SKILL.md` 那个设计 —— **一个文件夹 + 一个 markdown 说明书 = 一个可复用技能**。
> 这个模式现在是行业共识(Claude 的 skills 就是这个结构)。值得单独记一笔,它比具体的 Azure 产品更长命。

### 一句话口诀(课程原文)

> **想让微软跑这个"大脑"? → declarative agent 或 prompt agent。**
> **要自己拥有这个"大脑"? → custom engine agent 或 hosted agent。**
>
> 这里的"大脑"指的是**编排,不只是选哪个模型**。

### Knowledge check(课程自带三题)

| 问题 | 答案 |
|---|---|
| Copilot harness 是一种新的 agent 类型吗? | **不是。** 它是运行时的选择;prompt agent 仍然是 prompt agent |
| 哪种 Foundry agent 类型用来部署 MAF 代码? | **Hosted agent** |
| 哪种 M365 agent 类型用的是 Copilot 自己的编排器? | **Declarative agent** |

> **「评注」** 这三题就是这一课 B 部分的全部考点。**能脱口而出就够了。**

---

## 八、课程文档的坑(实测发现)

课程 README 里这段代码,**在我们装的 `agent-framework-core 1.26.0` 上跑不了**:

```python
thread = agent.get_new_thread()          # ← AttributeError,这个方法不存在
response = await agent.run("Hello", thread=thread)
```

实测结果:

```
get_new_thread: MISSING
create_session: (*, session_id: 'str | None' = None) -> 'AgentSession'
run(messages, *, stream, session, middleware, tools, options, compaction_strategy, ...)
```

**正确的是 notebook 里的写法**(`create_session()` / `session=`)。README 用的是旧版 `thread` API,还没更新。

> **「评注」** 这件事本身就是一课:**官方文档和实际安装的版本会对不上。**
> 遇到报错先别怀疑自己 —— `dir(obj)` 和 `inspect.signature()` 两行就能问出真相:
> ```python
> print([n for n in dir(agent) if not n.startswith("_")])
> print(inspect.signature(agent.run))
> ```
> 这个习惯比记住任何 API 都值钱。

---

## 九、本课要掌握到什么程度

**必须会(动手):**
- [ ] 说得出 Client / Agent / Tools / Session 各自管什么
- [ ] 会用 `create_session()` 做多轮对话,**并能说出不传 session 会怎样**
- [ ] 会写一个 `function_middleware`,打印每次工具调用的名字、参数、结果
- [ ] 会用 `Annotated[str, "..."]` 给参数写描述
- [ ] 能说清 `await agent.run()` 背后框架做的那 10 步

**必须会(嘴上):**
- [ ] 一句话说出 MAF 和 Foundry Agent Service 的区别(**库 vs 云**)
- [ ] 回答那个核心问题:**谁拥有编排和运行时**
- [ ] 三道 knowledge check 脱口而出
- [ ] 说得出 Session 的两个坑(**只在内存、会无限增长**)

**不用管:**
- Azure 的具体操作、Foundry 门户、Copilot Studio、语音 agent、各种 Azure 角色名

---

## 十、练习

见同目录:

| 文件 | 练什么 | 状态 |
|---|---|---|
| `ex01_session.py` | Session 有无对照 —— 亲眼看见「忘了」和「记住了」 | ✅ 已给 |
| `ex02_middleware.py` | 用 middleware 把框架那一层打印出来 | ✅ 已给 |
| `ex03_who_decides.py` | 三种编排对照:写死 / agent as tool / 普通工具 | ✅ 已给,**待你手抄** |
| `ex04_upgrade_travel_agent.py` | **你自己写**:把第 01 课的 travel agent 升级 | ⬜ **待办** |

### ⬜ ex04 待办清单(第 01 课结营考的丢分项,逐条变成代码)

| 要做的 | 对应 |
|---|---|
| ① 加 `create_session()`,做多轮对话 | 本课新概念 |
| ② 加 `function_middleware` 打印调用 | 第 2 题「验证方法 0/4」 |
| ③ 用 `Annotated[int, "..."]` 给 `days` 写描述 | 第 5 题「该写在哪」 |
| ④ 干掉 `rate.get(city, 200)` 兜底值 | 第 4 题「静默降级」 |

顺手两件小事:
- 两个 `vocation` → `vacation`
- `instructions` 里那句 `Use the get_destinations tool to see available destinations.` 删掉

> **「评注」** 先自己写,跑,看结果,再来找我批 —— 老规矩。
> ④ 改完之后特别注意:当 `get_trip_cost` 返回「查不到」时,**模型会不会自己编一个价格**。
> 这是第 01 课第 4 题的下半场,也是 `ex04` 真正的看点。

### 可选加餐

抄完 `ex03` 之后,给三个变体各加一个 `@chat_middleware`:

```python
@chat_middleware
async def count_rounds(ctx, call_next):
    print(f"   [第 {len(ctx.messages)} 条消息] 发往 LLM")
    await call_next()
```

**变体 B 那 2 分钟花在哪,一打印就清楚了。**
