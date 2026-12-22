# 第三课练习需求:`structured_travel.py`

**文件位置**:`03-design-patterns/structured_travel.py`
**跑法**:`./run 03-design-patterns/structured_travel.py`

开头照抄第二课的样子:

```python
import asyncio
from typing import Annotated, Literal
from pydantic import BaseModel
from agent_framework import tool, function_middleware, FunctionInvocationContext
from provider import get_client, rule

CALLS: list[str] = []
```

---

## 需求 ①:让模型吐出结构化对象

定义两个 Pydantic 模型:

```python
class Rec(BaseModel):
    destination: str
    available: bool
    best_season: str
    estimated_budget_usd: int

class Recs(BaseModel):
    recommendations: list[Rec]
    note: str
```

再定义一个工具 `get_details(destination)`,内部数据只放 **3 个城市**(自己选),
**没有数据时按第二课的做法返回一条说清楚的失败信息**(不要 `.get(k, 默认值)`,不要 `raise`)。

跑:

```python
r = await agent.run("Recommend 3 destinations for a culture lover, budget $2500.",
                    options={"response_format": Recs})
```

**验收标准**
- [ ] `type(r.value)` 是 `Recs`,不是 `str`
- [ ] 能用 `for x in r.value.recommendations:` 遍历,`x.estimated_budget_usd` 是 `int`
- [ ] 终端打印出每个推荐的字段

> 这一步会跑通。下一步才是重点。

---

## 需求 ②:⭐ 对照实验 —— `response_format` 会不会压掉工具调用

照第二课那个 session 对照实验的做法:**只改一个变量,跑两遍。**

| | 问题 | `options` |
|---|---|---|
| **A 组** | 同一句话 | `options={"response_format": Recs}` |
| **B 组** | **同一句话** | 不传 `options` |

两组都挂同一个 `@function_middleware`,每次调用往 `CALLS` 里记一笔,跑完各打印一次 `CALLS`。

**验收标准**
- [ ] 两组的 prompt **一个字都不能差**
- [ ] 终端能看到两行调用序列,形如 `A 组调用序列: [...]` / `B 组调用序列: [...]`
- [ ] **你能说出结果说明了什么** —— 如果 A 组是 `[]`,那 A 组推荐的城市是哪来的?

> 我这边已经跑过一次,A 组工具一次都没调,推荐的三个城市全部不在数据里。
> **但你要自己跑一遍。** 本地模型有随机性,你的结果可能不一样 —— 不一样本身就是结论。

---

## 需求 ③:⭐⭐ 给 schema 留一个「我不知道」的出口

把 `Rec` 改成:

```python
class Rec(BaseModel):
    destination: str
    data_found: bool
    source: Literal["tool", "model_guess"]
    available: bool | None = None
    best_season: str | None = None
    estimated_budget_usd: int | None = None
```

然后在 instructions 里说清楚这几个字段的规矩(大意:数据来自工具就填 `tool` 并补齐字段;
工具说没有就填 `data_found=False` / `source="model_guess"`,其余留空)。

再问一个**数据里肯定没有的城市**。

**验收标准**
- [ ] 至少有一条推荐的 `data_found` 是 `False`
- [ ] `source` 为 `"model_guess"` 的那条,`estimated_budget_usd` 是 `None` 而不是一个编出来的数
- [ ] 打印的时候把 `source` 显示出来 —— 让人一眼看出哪条是真数据

> 这是本课唯一一条**结构性**的本事。
> 必填字段 = 强迫模型回答。想让它能说「不知道」,schema 里就得有那扇门。

---

## 需求 ④:Pattern 3 —— 拆成两个单一职责 agent

两个 agent:

| agent | 职责 | 工具 |
|---|---|---|
| `destination_agent` | 只挑目的地、只查可用性 | `get_details` |
| `logistics_agent` | 只排行程、只给预算建议 | 无 |

用**写死顺序**跑(变体 A 的做法):先跑第一个,把结果塞进第二个的 prompt。

**验收标准**
- [ ] 两个 agent 的 instructions 里都有一句「另一件事不归我管」
- [ ] 第二个 agent 的输入里**真的包含**第一个的输出
- [ ] 你能说出这个结构**是 workflow 还是 agent**,以及为什么

---

## 全部做完之后

回 `lesson.md` 补一句你自己的结论 —— 实测到的,不是抄的。
