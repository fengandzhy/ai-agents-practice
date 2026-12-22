# 作业:带刹车的个人助理 `assistant_with_approval.py`

对应 ChatGPT 的 **L01-4 Personal Assistant**。
主题:`approval_mode="always_require"` —— 第三课 Agent (Core)「Humans are in control of
when the Agent is on/off」落到代码上的样子。

**文件**:`01-what-is-an-agent/assistant_with_approval.py`
**跑法**:`./run 01-what-is-an-agent/assistant_with_approval.py`

---

## 背景:你到现在所有的工具都没有刹车

```
grep -rn 'approval_mode' *.py  →  全部是 never_require
```

查天气、查报价无所谓。但只要有一个工具会**花钱 / 发邮件 / 改数据库**,
「agent 自己决定调不调」就从设计自由变成了事故责任。

---

## 已验证的 API(我实测过,照着写能跑)

```python
from agent_framework import tool, ToolApprovalMiddleware

@tool(approval_mode="always_require")          # ← 1. 标记需要审批
def transfer_money(to: ..., amount: ...) -> str:
    """Transfer money to someone."""
    ...

agent = client.as_agent(..., tools=[transfer_money],
                        middleware=[ToolApprovalMiddleware()])   # ← 2. agent 级中间件
session = agent.create_session()                                 # ← 3. 必须有 session

# --- 第 1 轮:模型提出请求,工具【没有】执行 ---
r = await agent.run("Transfer 50 dollars to Bob.", session=session)

reqs = [c for m in r.messages for c in m.contents
        if getattr(c, "type", None) == "function_approval_request"]

reqs[0].function_call.name        # 'transfer_money'
reqs[0].function_call.arguments   # '{"amount":50,"to":"Bob"}'

# --- 第 2 轮:做决定,把响应交回去 ---
resp = reqs[0].to_function_approval_response(approved=True)   # 或 False
r2 = await agent.run(resp, session=session)
```

**实测输出:**

```
第 1 轮  审批请求数量: 1
        要调的工具  : transfer_money {"amount":50,"to":"Bob"}
第 2 轮  approved=True  → !!! 钱真的转出去了 !!! → "Transferred NZD 50 to Bob."
        approved=False → 工具执行记录:(没执行) → "The transfer to Bob was unsuccessful."
```

---

## ⭐ 三个我实测到的坑

### 坑 1:第一轮的 `str(r)` 是**空字符串**

```python
print(r)        # 什么都没有
```

不是坏了。**审批请求不在文本里,在 `r.messages[*].contents` 里。**
只 `print(r)` 会以为程序挂了。

### 坑 2:不传 session → 直接抛异常

```
RuntimeError: ToolApprovalMiddleware requires an AgentSession.
```

审批规则存在 session state 里,所以**没 session 就没法记住谁批过什么**。

### 坑 3:⭐⭐ 刹车不在中间件里,在 `@tool` 里

我原本以为必须挂 `ToolApprovalMiddleware` 才有刹车。**实测不是:**

| 配置 | 工具执行了吗 | 产生审批请求吗 |
|---|---|---|
| `always_require` + 挂中间件 | ❌ 没执行 | ✅ 1 个 |
| `always_require` + **不挂中间件** | ❌ **也没执行** | ✅ **也有 1 个** |

**`@tool(approval_mode="always_require")` 自己就是刹车。**
`ToolApprovalMiddleware` 加的是别的东西:**常驻授权规则**(`ToolApprovalRule`:批准一次之后,
同名/同参数的后续调用自动放行)、请求排队、自动批准回调 —— 而且这些都存在 session 里。

需求 ③ 就是让你自己把这张表跑出来。

---

## 需求 ①:两档风险的工具

至少 4 个工具,分成两档:

| 档 | 示例 | `approval_mode` |
|---|---|---|
| 只读 | `get_calendar()` / `get_weather(city)` | `never_require` |
| **有副作用** | `send_email(to, subject, body)` / `book_meeting(...)` | **`always_require`** |

有副作用的工具里,**打印一行醒目的「我真的执行了」**(像 `!!! 邮件真的发出去了 !!!`),
并往一个全局 list 里记一笔 —— 后面验收要靠它。

**验收**
- [ ] 问一个只读问题 → 工具直接执行,没有审批环节
- [ ] 问一个有副作用的 → 第一轮工具**没执行**,`reqs` 长度为 1
- [ ] `reqs[0].function_call.name` / `.arguments` 打印出来,能看到它想干什么

---

## 需求 ②:批准 / 拒绝两条路都跑通

同一个请求跑两遍,一遍 `approved=True`,一遍 `approved=False`。

**验收**
- [ ] `True`:全局 list 里有记录,模型回复确认成功
- [ ] `False`:全局 list **是空的**,模型回复没成功
- [ ] 两次之间记得**换一个新 session**(不然第二次会受第一次的状态影响)

> 拒绝那条路才是重点。**能批准不叫刹车,能拒绝才叫。**

---

## 需求 ③:⭐ 对照实验 —— 中间件到底加了什么

跟第三课需求 ② 一样的做法,**只改一个变量**:

| | `middleware=` |
|---|---|
| A 组 | `[ToolApprovalMiddleware()]` |
| B 组 | `[]` |

两组问同一句话,各打印:工具执行记录、审批请求数量、`str(r)`。

**验收**
- [ ] 你跑出来的表和我上面那张一致(或者不一致 —— 那更要说清楚)
- [ ] **你能用一句话说出中间件加的是什么** —— 提示:看 `ToolApprovalRule` 的文档字符串

---

## 需求 ④:做成交互式,人真的来点头

把 `upgrade_travel_agent.py` 的 `chat()` 循环搬过来,加一段:检测到审批请求就问人:

```
Agent 想调用: send_email({'to': 'bob@x.com', 'subject': '...'})
批准? [y/N] >
```

回车默认 **N**(拒绝)。

**验收**
- [ ] 输 `y` → 工具执行
- [ ] 输 `n` 或直接回车 → 工具不执行,对话能继续
- [ ] **默认值是拒绝,不是批准**

> 为什么默认拒绝:误按回车的代价应该是「什么都没发生」,不是「邮件发出去了」。
> 这是安全设计的通用规矩 —— **fail closed,不是 fail open。**

---

## 加餐(可选):混合调用

MAF 源码 `_tools.py:1872` 写着:

> *"if the model returns multiple function calls, some that require approval and others that do not,
> it will ask approval for **all** of them."*

**自己验一下**:问一个会同时触发只读工具和副作用工具的问题
(例如「看看我今天的日程,然后把它邮件发给 Bob」),看审批请求有几个。

**验收**
- [ ] 说得出实测结果,以及这个行为**合理还是不合理**

---

## 做完之后

往 `01-what-is-an-agent/lesson.md` 补一句实测结论。
这道题做完,第三课 Agent (Core) 那句
**"Humans are in control of when the Agent is on/off"** 你才算真的会了。
