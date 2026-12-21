# 第 01 课：AI Agent 是什么

> 对应课程：`ai-agents-for-beginners/01-intro-to-ai-agents/`
> 本文 = 课程原文要点 + 我们实测验证的结论 + 我的评注（标了「评注」的是我的判断，不是课程说的）

---

## 这一课要回答三个问题

1. Agent 和普通的 LLM 调用，区别到底在哪？
2. Agent 有哪些类型？
3. 什么时候该用 Agent，什么时候不该？

---

## 一、定义

课程给的原话：

> **AI Agents are systems that let Large Language Models (LLMs) actually *do things* —
> by giving them tools and knowledge to act on the world, not just respond to prompts.**

拆开看，这是个经典结构（来自传统 AI 教科书，不是 LLM 时代的发明）：

| 部件 | 作用 | 旅行 agent 的例子 |
|---|---|---|
| **Environment** 环境 | agent 工作的空间 | 订票平台本身 |
| **Sensors** 传感器 | 读取环境当前状态 | 查酒店余量、机票价格 |
| **Actuators** 执行器 | 对环境施加动作 | 订房、发确认、取消预订 |

课程还强调了另外三点：

- **LLM 的角色** —— agent 在 LLM 之前就存在。LLM 带来的是：能理解自然语言、能推理上下文、能把模糊请求变成具体计划。
- **工具由你决定** —— agent 能做什么，取决于你给了它什么工具。旅行 agent 可以查航班但不能改客户记录，**边界是你划的**。
- **记忆分两种** —— 短期（当前对话）和长期（客户数据库、历史交互）。

### 评注：这个框架对写代码没用，对谈方案有用

你从 LangChain 过来是**自下而上**学的：先会写 tool schema，再拼出 agent。
这套 Environment/Sensors/Actuators 是**自上而下**的。

写代码时你不会想起它。但客户说"我想要个 AI"的时候，你能用它把模糊需求逼成具体问题：

- 环境是什么？（哪个系统、哪些数据）
- 传感器有哪些？（它能看到什么）
- 执行器有哪些？（它被允许改什么）—— **这一条最关键，是责任边界**

---

## 二、我们实测验证的分界线

练习 `ex01_llm_vs_agent.py` 用**同一个模型、同一个问题**跑了两遍，
代码唯一的区别是一行 `tools=[get_current_time]`：

```
A（裸 LLM）  "I can't provide the exact current time, but Auckland
              is currently on New Zealand Daylight Time (UTC+13)."
              工具调用: 0

B（有工具）  "The current time in Auckland is 16:17:17 on
              December 14, 2026 (NZDT)."
              工具调用: 1  →  get_current_time(timezone='Pacific/Auckland')
```

### A 失败不是因为"不够聪明"，是结构上做不到

模型权重在训练时就冻结了，里面没有"现在几点"，也**没有任何通道去取**。
它能说出奥克兰的时区（训练数据里的常识），但取不到当前时刻。

### 一个值得注意的细节

```
工具返回的    16:17:17
真实时钟      16:17:24     ← 脚本最后才读的
差            7 秒
```

这 7 秒不是误差，是**模型拿到工具结果之后、写出最终回答所花的时间**。
它证明执行顺序是真实的：

```
1. 模型收到问题，判断需要工具
2. 模型发出 get_current_time 请求        ──┐
3. 你的 Python 函数真的执行了              │  16:17:17
4. 结果回传给模型                        ──┘
5. 模型据此写出自然语言回答                   ← 这几步花了 7 秒
```

**工具不是模型"知道"的东西，是它在运行时请求、由你的代码执行、再喂回去的。**
这个来回就是 agent 的本质。

### 我们那个 agent 只有传感器，没有执行器

| 课程术语 | 练习里对应什么 |
|---|---|
| Environment | 这台机器的系统时钟 |
| Sensors | `get_current_time()` —— **只读** |
| Actuators | **没有** —— 它能看，不能动 |

真正危险也真正有用的是执行器：能发邮件、改数据库、花钱的那种。

这也是为什么 `@tool` 有 `approval_mode`：

```python
@tool(approval_mode="never_require")   # 读时间，不用审批
```

但如果是 `delete_customer()` 呢？第 06 课（Trustworthy Agents）细讲。
**现在只要记住这个参数存在，而且默认不该是 `never_require`。**

---

## 三、七种 Agent 类型

课程按**行为方式**分类（旅行 agent 作为统一例子）：

| 类型 | 特征 | 例子 |
|---|---|---|
| **Simple Reflex** | 硬编码规则，无记忆无规划 | 看到投诉邮件 → 转给客服。没了 |
| **Model-Based Reflex** | 维护内部世界模型并随变化更新 | 跟踪历史机票价，标记突然变贵的航线 |
| **Goal-Based** | 有目标，自己拆步骤 | 从你所在地到目的地，订全套机票+车+酒店 |
| **Utility-Based** | 不只找可行解，**权衡取舍找最优** | 平衡成本与便利，找综合评分最高的行程 |
| **Learning** | 从反馈中改进 | 根据行后问卷调整未来推荐 |
| **Hierarchical** | 高层拆任务，委派给下层 agent | "取消行程" → 拆成退机票/退酒店/退租车，各自有 sub-agent |
| **Multi-Agent (MAS)** | 多个独立 agent 协作或竞争 | 协作：酒店/机票/娱乐各一个<br>竞争：多个 agent 抢订房源 |

### 评注：这张表写代码时用不到

这是 Russell & Norvig 那本 AI 经典教材的分类，几十年前就有了。
**实践中你写的几乎都是 Goal-Based 或 Hierarchical**，其余五种要么太简单（不需要 LLM），要么是研究课题。

它的价值在沟通：客户说"我要个 AI 助手"，你可以用这张表问清楚
"你要的是反射式的（看到 X 就做 Y）还是目标驱动的（给个目标自己想办法）"。
这两种的工期差十倍。

---

## 四、容易被滑过去的一句话 ⭐

课程里还有一句，位置不显眼但分量很重：

> "Microsoft platforms also classify agents by **who runs the orchestration** —
> the logic that decides which step happens next."

**编排逻辑跑在谁那里。** 这不是分类学，是架构决策：

| 方案 | 谁跑循环 | 代价 |
|---|---|---|
| **平台托管**<br>（Foundry Agent Service） | 微软。你只提供工具和指令 | 省事，但可观测性和调试受限，厂商锁定 |
| **自己的代码**<br>（直接用 MAF） | 你。完全控制每一步 | 自由，但监控、重试、成本控制都得自己做 |

这个选择直接影响：**成本、可观测性、调试难度、锁定程度**。

> **跟考试的关系**：AI-103 考纲 ① "Plan and manage an Azure AI solution" 里的
> "Choose appropriate deployment options" 考的就是这个。
> （这是我的对照，课程本身从不提认证。）

第 02 课会展开。

---

## 五、什么时候用 Agent

课程给了三个场景：

- **开放式问题** —— 步骤没法预先编排，需要 LLM 动态决定路径
- **多步流程** —— 跨多轮使用工具，不是一次查询或生成
- **需要随时间改进** —— 根据用户反馈或环境信号变好

### 评注：反过来的情况更要记住

**能用一次 API 调用解决的，别上 agent。**

agent 的代价是：每多转一圈，延迟和 token 都翻倍。一个"总结这段文字"的任务
套上 agent 框架，只是让它变慢变贵。

课程说"什么时候**不该**用"会在第 06 课（Building Trustworthy AI Agents）细讲。

---

## 六、构建 Agent 的三块

课程把 agentic solution 拆成三部分：

### 1. Agent Development —— 定义它能做什么

先定义工具、动作、行为边界。课程用 **Microsoft Foundry Agent Service** 作为主平台，它支持：

- OpenAI / Mistral / Meta (Llama) 等多家模型
- Tripadvisor 等供应商的授权数据
- 标准 **OpenAPI 3.0** 工具定义

### 2. Agentic Patterns —— 可复用的编排策略

你通过 prompt 和 LLM 沟通。但 agent 要跨很多步行动，**没法每个 prompt 都手写**。
Agentic Patterns 就是那些可复用的提示和编排策略。

**整门课就是围绕这些模式组织的** —— 后面每一课基本对应一个模式。

### 3. Agentic Frameworks —— 现成的脚手架

框架提供模板、工具、基础设施，让你更容易：

- 接入工具和能力
- **观察 agent 在干什么**（以及出错时能调试）
- 多 agent 协作

课程用 **Microsoft Agent Framework (MAF)**。

---

## 七、代码对照

课程的 API 长这样（我们练习里验证过）：

```python
from agent_framework import tool

# 1. 工具就是普通函数
@tool(approval_mode="never_require")
def get_current_time(timezone: str = "Pacific/Auckland") -> str:
    """Get the current date and time for a given IANA timezone."""   # ← docstring 就是给模型看的工具描述
    return datetime.now(ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M:%S %Z")

# 2. client → agent
agent = client.as_agent(
    name="TimeAgent",
    instructions="...",      # 系统提示
    tools=[get_current_time],
)

# 3. 跑（async）
result = await agent.run("What time is it in Auckland?")
```

三个要点：

- **docstring 不是注释，是功能的一部分** —— 它作为工具描述发给模型，模型据此决定调不调用
- `as_agent()` 全是关键字参数，没有位置参数
- `agent.run()` 是 async；notebook 里直接 `await`，脚本里用 `asyncio.run()`

### 评注：换 provider 不影响上层

我们是在 Ollama 上跑的，课程原本用 Azure Foundry。
**`@tool`、`as_agent`、`agent.run` 一个字都没改。**

这意味着：**你现在本地写的东西，将来上 Azure 时基本不用动。**
这一条课程没说，是我们实证出来的。

---

## 八、练习

### ✅ ex01_llm_vs_agent.py —— 裸 LLM vs 有工具的 agent

同一模型、同一问题，只差一行 `tools=[...]`：无工具时答不出当前时间，有工具时调用一次并答对。
工具返回时刻与真实时钟差 7 秒 = 模型拿到结果后写回答的耗时。

### ✅ ex02_three_variants.py —— 三个边界实验

| 变体 | 条件 | qwen3:8b 的结果 |
|---|---|---|
| 1 | instructions 里不提工具 | **仍然调用** ✅ |
| 2 | 问 `2+2`（不需要工具） | **0 次调用**，没滥用 ✅ |
| 3 ⭐ | 工具抛 `RuntimeError` | **如实报错**，没编时间 ✅ |

**变体 1 的含义**：工具选择由 **docstring** 驱动，不是 instructions。
docstring 写烂了，agent 就选不对工具 —— 这比调 prompt 重要得多。

**变体 3 的含义（最重要）**：框架**接住**了异常，把「出错了」当作工具结果喂回模型，
由模型自己决定怎么说。所以：

```
诚实是【模型的选择】，不是【系统的保证】
```

换个模型、换个问法，它完全可能编一个时间，而你的代码一个字没改。

更隐蔽的是：**你的程序全程没感知到这次失败** —— 异常被框架吞了，只在 stdout 打了一行。
服务跑在线上没人看 stdout，传感器挂三天监控都是绿的。

生产环境必须自己在工具内部 try/except + 上报 metrics，不能指望模型转述错误。

> `include_detailed_errors=True` 能把完整错误发给模型 —— **生产别开**，
> 堆栈里的连接串、内部路径、表名会进 prompt，也可能进答案。

### ⏸ 五问设计练习（暂缓）

用「SharePoint PDF 知识库」走了一遍 Environment/Sensors/Actuators/审批/是否需要 agent。
**结论：这个练习排错了顺序** —— 没建过 RAG 就没法真正界定它的范围。
等第 05 课亲手搭过最小 RAG 之后再回来做，收获完全不同。

不过有几条已经拿到了：

- **入库和查询是两条独立流水线**，PDF 提取/OCR 属于入库，不是传感器；入库占 70% 工期
- **只读 ≠ 零风险** —— 只读系统的风险是信息泄露，防线在 ACL 预过滤，不在 `approval_mode`
- **`approval_mode` ≠ 审批** —— 它只是工具级钩子；只读系统的审批点在**输出**，框架管不到
- 先用一次检索（A）打底，测出失败率再决定要不要多轮检索（B）；别用昂贵的 agent 掩盖廉价的切块问题

## 九、这一课真正要带走的三条

1. **Agent = LLM + 工具 + 循环。** 分界线不在模型多聪明，在它有没有通道去触碰真实世界。
2. **执行器（能改变世界的工具）才是风险所在**，`approval_mode` 存在是有原因的。
3. **编排逻辑跑在谁那里**，是比"用哪个框架"更重要的架构决策。

---

## 下一课

**02 - Explore Agentic Frameworks**
会展开第 01 课埋的伏笔："Microsoft agent types at a glance" —— 也就是上面第四节那个编排归属问题。
