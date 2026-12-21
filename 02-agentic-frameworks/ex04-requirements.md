# ex04 · 升级版 Travel Agent —— 需求说明

**你写代码,我只教和批改。先自己写、自己跑,再来找我。**

- **要写的文件:** `02-agentic-frameworks/ex04_upgrade_travel_agent.py`
- **起点:** 复制 `01-what-is-an-agent/ex03_travel_agent.py`(63 行),在它基础上改
- **运行:** `./run 02-agentic-frameworks/ex04_upgrade_travel_agent.py`

> 这四条改动不是随便挑的 —— **全是你第 01 课结营考的丢分项**,逐条变成代码。

---

## ① 加 `create_session()`,做多轮对话

> 对应:**本课的新概念**

- 用 `session = agent.create_session()`,之后每次 `agent.run(q, session=session)`
- **至少三轮**,而且第二、三轮必须**依赖上一轮的上下文** —— 用代词,别重复城市名

```
轮1: "Recommend exactly ONE warm beach destination. Name only one."
轮2: "What's the weather like there?"          ← there,不写城市名
轮3: "How much would 5 days there cost?"       ← 还是 there
```

⚠️ **轮1 的 "exactly ONE / Name only one" 不能省。**

原来写的是 `"I'm looking for a warm beach destination. What do you recommend?"` ——
那句话作为**真实用户提问**完全正常,但作为**验证实验的输入不合格**:
模型会列一个清单(Bali / Rio / Cape Town / Sydney),于是轮2 的 `there` **真的有歧义**,
模型反问"你说的是哪一个"是**正确行为**,不是 bug。结果就变得不可判定。

> **产品里的提示词 vs 测试用的提示词,标准不一样:**
> 产品要自然;**测试要「结果可判定」。**
> 做 agent 评测的第一条规矩就是把每一步的输出形状钉死,
> 否则跑一百次也分不清失败是模型的问题还是题目的问题。

**✅ 验收:** 第三轮返回的城市和第一轮推荐的一致,而**你从没在第二、三轮里打过这个城市名**。

**❌ 失败长这样:** "Which destination are you referring to?"

**⭐ 看到失败别急着改代码 —— 先做对照组,只改一个变量,跑两遍:**

```python
r = await a.run(q, session=s)   # 有 session
r = await a.run(q)              # 无 session(对照组)
```

实测:

```
有 session  轮2 ->  get_destination_weather({'city': 'Bali'})   ✅
无 session  轮2 ->  "I need to know which destination..."  调用序列:(无)   ❌
```

只跑一组看到失败,你会去改 session 的代码 —— **而 session 可能根本没错。**

⚠️ 方法名是 `create_session()`。**不是** `get_new_thread()` —— 那个在 core 1.26.0 里不存在。

---

## ② 加 `function_middleware` 打印每次工具调用

> 对应:**第 2 题「验证方法 0/4」** —— 当时你说不出怎么验证模型真的调了工具

- 照 `who_decides.py` 里的 `trace` 写
- 打印 `ctx.function.name` 和 `dict(ctx.arguments)`
- `await call_next()` —— **不带参数**

⚠️ 两个已经踩过的坑:
- `from agent_framework import FunctionInvocationContext, function_middleware, tool`
  (**不是** `agent_framework_openai`,那个包里只有 Client)
- **没有** `ctx.function_name`,**没有** `ctx.args`。是 `ctx.function.name` 和 `ctx.arguments`

**✅ 验收:** 每一轮都能看到调了哪些工具、参数是什么。

**👀 顺便观察:** 第二、三轮 `get_destinations` **还会不会再调一次?**
(提示:第一轮的结果已经在 session 历史里了 —— 这是"session 省工具调用"那条结论的现场。)

---

## ③ 用 `Annotated` 给参数写描述

> 对应:**第 5 题「参数描述该写在哪」** —— 当时你答了 `instructions`

```python
from typing import Annotated

def get_trip_cost(city: ..., days: Annotated[int, "..."]) -> str:
```

- `days` 必须写
- `city` 要不要写,**你自己判断** —— 判断依据:模型光看参数名 `city`,会不会填错?

**✅ 验收:** 描述进了生成的 JSON Schema。想亲眼看的话:

```python
from typing import get_type_hints
print(get_type_hints(get_trip_cost.__wrapped__, include_extras=True))
```

---

## ④ ⭐ 干掉两处兜底值 —— 本次真正的看点

> 对应:**第 4 题「静默降级」**

**有两处,不是一处。**

```python
# 第 22 行,get_weather
return f"{city}: {fake.get(city, '22°C, partly cloudy')}"
#                                 ^^^^^^^^^^^^^^^^^^^^ 查不到就编个天气

# 第 29 行,get_trip_cost
return f"{city}, {days} days: about NZD {rate.get(city, 200) * days}"
#                                                      ^^^ 查不到就编个价格
```

`dict.get(key, default)` = Java 的 `map.getOrDefault(key, default)`:取不到就返回默认值,**不报错、不返回 None**。

**问题:** 问 Paris ——

```
Paris: 22°C, partly cloudy          ← 编的
Paris, 4 days: about NZD 800        ← 编的
```

两句话都**长得跟真数据一模一样**,没有任何地方说"我不知道"。

> 天气那个比价格更隐蔽:`NZD 800` 你还能算一下觉得不对,
> `22°C, partly cloudy` 看上去就是一条普普通通的天气。

**两处都改成:查不到就明确说查不到。**

然后 —— **重点来了** —— 专门问一个**不在 `rate` 表里**的城市:

```
"How much for 4 days in Paris?"
```

**👀 看模型怎么办:**

| 它的反应 | 说明 |
|---|---|
| 老实说"没有 Paris 的价格数据" | ✅ 理想 |
| **自己编一个数字** | ⚠️ 这才是你要亲眼看到的那一幕 |
| 绕开去推荐别的城市 | 🤔 也算一种答法 |

> **前面讲过的那条结论,这次自己验一遍:**
>
> ### 「诚实是模型的选择,不是系统的保证。」
>
> 你把兜底值去掉了,**工具这一层诚实了**。
> 但模型这一层会不会跟着诚实,**不由你决定**。
>
> 第 01 课第 4 题你答对了上半场(静默降级有害)。**这是下半场。**

---

## 顺手两件小事

**`vocation` → `vacation`**,两处:第 19 行和第 27 行的 docstring。

> 不是洁癖。**docstring 就是模型看到的工具说明书。**
> `vocation` = 职业/天职,`vacation` = 度假。这个词原样进 schema。

**关于 `instructions`(先不动,想一想,下次讨论):**

```python
instructions=("...Always use your tools for weather and cost — never answer "
              "from your own knowledge.")
```

我们刚得出一条规则:**工具约束写 `description`,不写 `instructions`。**

这句算不算违反?
(提示:它说的不是"该选哪个工具",而是"别凭记忆答"。这两者性质一样吗?)

---

## 做完之后,把这四样发给我

1. 三轮对话的完整输出 + 每轮的工具调用序列
2. `get_destinations` 在第二、三轮各调了几次
3. 问 Paris 之后,模型的**原话**
4. 你对 `city` 要不要加 `Annotated` 的判断,和理由

---

## 参考:已经写过的东西在哪

| 要抄的 | 在哪 |
|---|---|
| `function_middleware` / `trace` | `02-agentic-frameworks/who_decides.py` 第 16–21 行 |
| `create_session()` 用法 | `02-agentic-frameworks/ex01_session.py` |
| `Annotated` 写法 | `02-agentic-frameworks/who_decides.py` 第 26、33–34 行 |
| 原始 travel agent | `01-what-is-an-agent/ex03_travel_agent.py` |
