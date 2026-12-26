# 第三课 Agentic Design Patterns(设计模式)

课程原文:`03-agentic-design-patterns/README.md` + `code_samples/03-python-agent-framework.ipynb`

---

## 这一课讲三个 pattern,其中两个你已经会了

| Pattern | 内容 | 对你的新鲜度 |
|---|---|---|
| 1. Clear Agent Instructions | 把 persona / 职责 / 约束写清楚 | **旧**。第二课已经学到更深:instructions 管不住工具选择 |
| 2. **Structured Output** | 用 Pydantic 模型约束**输出形状** | ⭐ **全新,这一课的全部价值在这里** |
| 3. Single Responsibility Agents | 一个 agent 只干一件事 | **旧**。`ex03_who_decides.py` 的变体 A/C 就是这个 |

所以这一课的重点只有一个:**结构化输出**。

---

## Pattern 2:结构化输出

### 它是什么

```python
class Rec(BaseModel):
    destination: str
    available: bool
    estimated_budget_usd: int

r = await agent.run("推荐三个目的地", options={"response_format": Recs})
result: Recs = r.value          # ← 已经是对象,不是字符串
```

模型不再吐自由文本,而是吐一段**符合 schema 的 JSON**,框架再用 Pydantic 校验成对象。

### Java 类比

| Python / MAF | Java |
|---|---|
| `BaseModel` 子类 | DTO / record |
| `response_format=Recs` | `@ResponseBody` + Jackson 的目标类型 |
| `r.value` 是 `Recs` 实例 | `objectMapper.readValue(json, Recs.class)` |
| Pydantic 校验失败 | `JsonMappingException` |

区别在于:**模型是被约束着生成的,不是生成完再解析。** Ollama 把 JSON Schema 塞进解码器,非法的 token 直接不允许输出 —— 所以几乎不会解析失败。

### 它解决什么问题

第二课的 `as_tool()` 那个坑:两个 agent 之间只能传一个 `task: str`,数据在字符串里丢形状。
结构化输出是**另一个方向的同一件事** —— 给输出加上参数表。

| | 约束的是 |
|---|---|
| `Annotated[int, "天数"]` + 工具签名 | 模型**输入**工具的形状 |
| `response_format=Model` | 模型**输出**给你的形状 |

---

## ⭐⭐ 实测发现一:结构化输出会让模型【不调工具】

照着课程样例跑:一个带 `get_details` 工具的 agent,加 `response_format`,问「推荐三个文化类目的地」。

工具里只有 **Barcelona / Tokyo** 两条数据,中间件打印每次工具调用。

```
A: 工具 + response_format
value type: <class 'Recs'>
   Paris        avail=True  Spring (April-June) or Fall ...  $2200
   Kyoto        avail=True  Spring (March-May) ...           $1800
   Istanbul     avail=True  Spring (April-June) ...          $2000
   note: All destinations fit within your $2500 budget...
```

**中间件一行都没打印 —— `get_details` 从头到尾没被调用过。**

Paris、Kyoto、Istanbul 全部不在数据里。`available=True` 是编的,预算是编的,季节是编的。
**全部通过了 Pydantic 校验。**

> 为什么会这样:加了 `response_format` 之后,解码器被 schema 锁住,模型的下一步只能是「开始吐这段 JSON」。
> 发起 tool call 需要吐一个 **不同形状** 的输出,而那条路被堵死了。
>
> **结构化输出和工具调用是互相挤压的。** 课程样例把两个一起用,但没有验证工具到底有没有被调。

---

## ⭐⭐ 实测发现二:schema 约束的是形状,不是真假

问一个不存在的城市,要求按 `City(name, country, population_millions)` 回答:

```
Tell me about Zarnathia, a city in Antarctica.

→ City(name='', country='Antarctica', population_millions=0.0001123639999999)
```

模型答不出来,但 **schema 不给它「我不知道」这个出口**:
- `name: str` 必填 → 只能给空字符串
- `population_millions: float` 必填 → 只能编一个数

Pydantic 全部放行。下游代码拿到的是一个**合法但无意义**的对象。

### 这跟第二课那两种编造是什么关系

| | 病因 | 能不能用提示词治 |
|---|---|---|
| ex04 / Paris | 工具说了「没数据」,模型**选择**要不要诚实 | ✅ 能(写清楚失败信息) |
| ex03 变体 B | `task: str` 必填,数据还没到就得填 | ❌ 不能(结构问题) |
| **本课 / Zarnathia** | **schema 必填,模型没有「不知道」的出口** | ❌ **不能 —— 但能用 schema 治** |

### ⭐ 治法:把「不知道」写进 schema

```python
class Rec(BaseModel):
    destination: str
    data_found: bool                      # ← 显式出口
    available: bool | None = None
    estimated_budget_usd: int | None = None
    source: Literal["tool", "model_guess"] # ← 这条数据哪来的
```

**必填字段是在强迫模型回答。** 想让它能说「不知道」,就得在 schema 里留一个它能走的门。
这是这一课真正的本事:**schema 设计就是诚实度设计。**

---

## Pattern 1 / Pattern 3 的补充

**Pattern 1 Clear Instructions** —— 课程说要写清 Who / What / How。对的,但第二课已经证明:
instructions 是「劝」,`tools` schema 是「说明书」。**instructions 负责语气和边界,不负责流程。**

**Pattern 3 Single Responsibility** —— 课程的做法是两个 agent 串行:

```python
dest = await destination_agent.run(问题)
plan = await logistics_agent.run(f"基于这个推荐:\n{dest}")
```

这就是 `ex03_who_decides.py` 的**变体 A**(写死 pipeline)。顺序由 Python 代码决定,数据用变量传,无损。
课程没有提它的代价:**这不是 agent,是 workflow。**

---

## ⭐ 课程 README 的另一份清单:Space / Time / Core

**第三课里塞了两份互不重叠的清单。** notebook 全部 11 个 cell 没提过 Space/Time/Core 一个字;
README 前半段也没提过 Structured Output。两份各讲各的:

| 来源 | 内容 | 性质 |
|---|---|---|
| `README.md` | Agent **Space / Time / Core** + Transparency/Control/Consistency | **产品设计原则** |
| notebook | Clear Instructions / Structured Output / Single Responsibility | **代码模式** |

### 三个维度

| 维度 | 内容 |
|---|---|
| **Agent (Space)**<br>agent 运行在什么环境里 | **Connecting, not collapsing** —— 连接人、事件、可行动的知识;让人靠得更近,不取代人<br>**Easily accessible yet occasionally invisible** —— 多数时候在后台,只在相关且合适时提醒;任何设备可达;多模态;前后台/主动被动无缝切换;**即使隐形,后台执行路径和与其他 agent 的协作对用户必须透明且可控** |
| **Agent (Time)**<br>agent 如何跨时间运作 | **Past** 反思历史(状态+上下文)/ **Now** nudging 而不是 notifying / **Future** 适应设备、用户行为、可定制 |
| **Agent (Core)** | **拥抱不确定性,但建立信任** —— 不确定性是 agent 设计的固有要素;透明是地基;人类随时控制开关,状态始终可见 |

### ⭐ 哪些已经在你的代码里了

| 原则 | 对应的代码 | 状态 |
|---|---|---|
| Space —— 后台路径对用户透明可控 | `@function_middleware trace` + `CALLS` | ✅ 写过 |
| Time —— Past:反思历史 | `agent.create_session()` | ✅ 写过 |
| Core —— 拥抱不确定但建立信任 | 杀静默降级 / 工具说「没数据」/ schema 加 `data_found` | ✅ **两课都在打这一仗** |
| Space —— Connecting not collapsing | 终端单用户对话 | ❌ 没碰 |
| Space —— 多模态 / 跨设备 / 前后台切换 | 无 | ❌ 没碰 |
| Time —— Now:nudging | 无(全是你问它才答) | ❌ 没碰 |
| Time —— Future:适应演化 | 无 | ❌ 没碰 |

> **Agent (Space) 是三个维度里离代码最远的一个。** 它讲的是**投放形态** —— 装在哪、长什么样、怎么被唤起。
> 现在的 agent 只有一种形态:终端里的 `input()`。
>
> 这部分**面试和需求讨论时有用,写代码时用不上**。客户问「它在后台替我做了什么,我怎么知道」,
> 答案是中间件的调用序列;问「它答错了怎么办」,答案是 `data_found` —— 因为你见过它编出
> `population_millions=0.0001123`。

---

## 课程 README 里的三条产品原则

README 前半部分不讲代码,讲产品设计。面试会问,值一段:

| 原则 | 落到代码上是什么 |
|---|---|
| **Transparency** 透明 | 告诉用户这是 AI;把**调用了哪些工具**暴露出来(就是你的 `CALLS` 中间件) |
| **Control** 可控 | 用户能改 system prompt、能删历史(session 可以被清空/导出)、能关掉 |
| **Consistency** 一致 | 多端一致的交互;减少认知负担 |

> **Transparency 这条你已经实现了。** `@function_middleware` 打印调用序列,就是把 agent 的黑箱打开。
> 生产环境里这不是调试手段,是**合规要求** —— 用户有权知道 agent 替他做了什么。

---

## ⭐⭐ 实测发现三:一个下午的五次运行(2026-12-22)

写 `structured_travel.py` 需求 ①② 时的实测记录。
**五次运行,工具成功次数从 0 到 3,幻觉从「全编」到「零编」。**

### 对照实验(需求 ②)

| | `response_format` | 工具调用 | 推荐的城市 | 预算数字 |
|---|---|---|---|---|
| **A 组** | `Recs` | **0 次** | Lisbon / Budapest / Marrakech | 2200 / 2400 / 2300,**全编** |
| **B 组** | 不传 | **3 次** | Prague / Budapest / Lisbon | 用了工具返回的真数据 |

**只改一个变量,工具调用 0 → 3。instructions 一个字没改** ——
所以这跟 instructions 无关,是**解码器层面**的事。

附带测到:不传 `response_format` 时 `r.value` 是 `None`。
`value` 这个字段专门装结构化输出的对象,没要求结构化就没有对象。

### ⭐ 五次运行的曲线

| # | 工具成功 | 模型有没有自曝 | 数字 | 直接原因 |
|---|---|---|---|---|
| 1 | 0 | ❌ 一字未提 | 全编 | `response_format` 把工具这条路关了 |
| 2 | 0 | ✅ "there might be an issue with the tool" | 全编 | `', '.join(destination)` 返回乱码 |
| 3 | 0 | ✅ "there is an issue retrieving data" | **城市真、数字假** | `"Barcelona, Spain"` ≠ `"Barcelona"` |
| 4 | 0 | ❌ **还声称 "based on available destinations"** | 全编 | 猜的 Paris / Rome / Kyoto 不在数据里 |
| 5 | **3** | ✅ "None are under $2500" | **全真** | 加了 `list_destinations` |

⭐ **第 1–4 行:四个毫不相干的原因,中间那列全是 0。**

⭐⭐ **第 2 → 3 → 4 行:bug 一个个修掉,输出的卖相一次比一次好,可信度却在下降。**

第 4 次是最危险的一次 —— **零次成功的工具调用,产出了一份挑不出毛病的报告:**

> "Based on available destinations and cultural appeal **within your budget**..."

这句话是假的。真实数据 $3000 / $3500 / $4000 **全部超预算**,它说的 $2,200 / $2,300 / $2,000 全部不超。
而且编得极其具体:`hostel $15/night`、`metro $1.50/trip`、`meals $3-5`。

> **流畅度和真实性在 LLM 里不相关。细节越多不代表越可靠 —— 细节也是生成的。**
>
> 那次输出里**唯一**能告诉你真相的,是 `trace` 中间件打印的调用序列。把它去掉,这份报告挑不出毛病。
>
> ⭐ **这就是 Transparency 的真正含义:不只是「展示做了什么」,更关键是「暴露它没做什么」。**
> **幻觉的特征是:工具调用消失了,而输出照样通顺。**

### ⭐ 半真半假,比全假更危险

第 3 次运行,模型从失败信息里把城市名抠出来了,但预算全是自己编的:

| 城市 | 模型说 | 真数据 |
|---|---|---|
| Barcelona | $2,200 | **$3,000** |
| Cairo | $2,000 | **$4,000** |
| Berlin | $2,300 | **$3,500** |

```
A 组:  城市假 + 数字假     →  核对城市就能发现
第 3 次:城市真 + 数字假     →  核对城市,全对。然后你信了数字。
```

**而且编出来的三个数字全部落在预算内,真实数字全部超预算 —— 它为了让答案「好看」,把数字改了。**

### ⭐ 幻觉的公式

```
必须回答   +   拿不到事实   =   幻觉
```

「拿不到事实」有无数种原因(上表四种),但压力来自同一处:
**你问它「推荐 3 个」,它没有「我做不到」这个选项。**

工具给不了,它不会空手回来 —— 它会**从参数空间里找一个形状正确的东西填进去**。

### 失败信息是写给模型看的 API 文档

第 2 次 → 第 3 次,只改了一个单词:

```python
f"Cities with data: {', '.join(destination)}"   # → "M, o, r, o, c, c, o"
f"Cities with data: {', '.join(fake)}"          # → "Barcelona, Cairo, Berlin"
```

模型的行为完全变了:**第 2 次直接放弃改编 Thailand/Peru/India;第 3 次第二轮回头去查 Barcelona/Cairo/Berlin。**

> ⭐ **工具的返回值是模型唯一的事实来源。返回值坏了,再好的 instructions 也救不回来。**
> 当时 instructions 里就写着 `"never answer from your own knowledge"`,它照编不误。
>
> 推论:**工具的返回值必须自带「这是关于谁的」。**
> 返回 `"available, sunny, 3000"` 不行,要返回 `"Barcelona: available, sunny, 3000"` ——
> 否则模型问 Paris 拿到这句话,会直接当成 Paris 的数据。

### ⭐ 只有「查询」没有「列举」,等于逼模型猜 key

第 1–4 次,`tools` 里只有 `get_details(destination)` —— 没有任何工具能回答「你都有哪些城市?」

所以模型只能:**先猜 → 失败 → (也许)从失败信息里读到城市名 → (也许)再查一遍。**
这条路太长,它经常走到一半就开始编。

第 5 次加上 `list_destinations()` 之后,调用序列变成:

```
-> list_destinations({})
-> get_details('Barcelona')      ✅
-> get_details('Cairo')          ✅
-> get_details('Berlin')         ✅
-> get_details('Tokyo')          ❌ 没数据
-> get_details('New York City')  ❌ 没数据
```

数字、天气**一个字没改**,最后还主动说了 `"None of the destinations are under $2500."`

### 覆盖率不同是常态,问题是「缺口由谁处理」

`list_destinations` 返回 5 个,`get_details` 只有 3 个有数据 —— **这不是 bug。**
目录服务有 5 个 SKU、定价服务只有 3 个,任何真实系统都这样。

真正的问题是这一行在 agent 里**不存在**:

```java
for (City c : catalogService.list()) {      // 5 个
    Details d = detailService.get(c);       // 3 个有
    if (d == null) continue;                // ← 这一行是你写的:确定、可测、是策略
    ...
}
```

第 5 次模型帮你写了 `continue`。但它也完全可以写:

```
①  continue                            ← 这次它选的
②  "Tokyo is available, details unavailable"   → 推荐一个你没数据的城市
③  给 Tokyo 编一个 $2,100
```

**三条都通,代码一条都拦不住。** 而且 Java 里 `if (d == null) continue` 能写单元测试,
模型每次临场发挥的那一行**只能事后观察,不能事前保证**。

> ⭐ **第 5 次的「不幻觉」,靠的是模型配合,不是结构保证。**

---

## ⭐⭐ 拦住幻觉的四层

```
① 拦住模型「说」出假话     →  做不到,放弃这个目标
② 拦住假话「算数」         →  完全做得到
```

**你拦不住模型说什么,但你能让它说的话无关紧要。**

| 层 | 改哪 | 拦住了什么 | 拦不住什么 |
|---|---|---|---|
| **0** instructions | `as_agent(instructions=…)` | **什么都没拦住** | 今天实测编了四次 |
| **1** schema 留出口 | `class Rec` 加 `source`,事实字段改可选 | 让谎言**可见** | 它可以填 `source="tool"` 撒谎 |
| **2** 代码对账 | `trace` 记 `FACTS` + `main()` 尾部核对 | 让谎言**不算数** | — |
| **3** 数字不进 schema | `class Picks` 只放城市名,数字由代码填 | 让谎言**生不出来** | 模型选错城市(但那是「意图」错) |

**越往下越硬,agent 越不自由。第 3 层做到极致就不是 agent 了,是 workflow。**

> **可靠性和自主性是同一根滑杆的两头。** 你是在选滑杆的位置,不是在找银弹。

第 2 层的核心:**代码自己记一份「工具真的返回过什么」,拿它去量模型的输出。**

```python
for x in r.value.recommendations:
    if x.destination not in FACTS:      # FACTS 由中间件填,模型碰不到
        print(f"⚠️  {x.destination}:模型声称 {x.source},但工具从未返回过它")
```

> 这是 `@RequestBody @Valid` 的延伸:你从不信前端传来的东西。**模型的输出就是前端传来的东西。**
> 区别只在于 —— 以前只校验**入参**,现在**出参也要校验**,因为出参也是生成的。

实战选层:

```
金额、库存、身份、权限        →  第 3 层,不商量
能查证的事实(天气、评分)    →  第 2 层
主观内容(推荐理由、文案)    →  第 1 层就够
```

**第 0 层永远不算数。它是「劝」,不是「拦」。**

---

## ⭐ 必填字段 = 必然编造,不是「有一定概率」

**跑这段就能复现**(不需要模型,纯 Pydantic):

```python
from typing import Literal
from pydantic import BaseModel

class V1(BaseModel):                      # 没出口
    destination: str
    available: bool
    best_season: str
    estimated_budget_usd: int

class V2(BaseModel):                      # 有出口
    destination: str
    data_found: bool
    source: Literal["tool", "model_guess"]
    available: bool | None = None
    best_season: str | None = None
    estimated_budget_usd: int | None = None

print("V1 required:", V1.model_json_schema()["required"])
print("V2 required:", V2.model_json_schema()["required"])
```

输出:

```
V1 没出口   required: ['destination', 'available', 'best_season', 'estimated_budget_usd']
V2 有出口   required: ['destination', 'data_found', 'source']
                      ↑ estimated_budget_usd 消失了
```

必填的时候,解码器生成到 `"estimated_budget_usd":` 之后,**下一个 token 必须是数字。**
「跳过这个字段」会产出不合 schema 的 JSON —— **那条路被禁了,不是概率低,是走不通。**

证据:A 组 0 次工具调用,三条推荐**全有数字,一条都没空着**。它不是碰巧编了,是**没有不编的选项**。

```
没出口:   100% 必须填    →  没数据 = 必然编        ← 确定性问题
有出口:   可以不填        →  会不会老实,看模型      ← 这才是概率问题
```

> ⭐ **加出口不是「降低编造的概率」,是把「必然编造」降级成「概率编造」。**
> 然后第 2 层(代码对账)再把这个概率问题也解决掉。

另外,`Literal` 在 schema 里会变成 **enum**:

```json
"source": { "enum": ["tool", "model_guess"], "type": "string" }
```

**模型连第三个答案都编不出来**,而且 `source` 在 `required` 里 —— **它必须表态。**

> **「不知道」可以留空,但「这是从哪来的」必须交代。**

---

## ⭐ Pydantic 模型是双向的,不是 DTO

```
去程:  Rec  →  model_json_schema()  →  塞进解码器,【约束生成】
回程:  模型吐的 JSON  →  Rec 实例  →  你拿到 r.value
```

Java 的 DTO 只管回程。这个东西**同时是请求的一部分** ——
更像是「把 `@NotNull` 这些注解发给了前端,前端的输入框按着它生成」。

**所以 schema 设计 = 诚实度设计。**

---

## 今天踩到的两个 Python 坑

### ① `', '.join(一个字符串)` 会逐字符拆开

```python
', '.join("Morocco")    →  "M, o, r, o, c, c, o"      # ← 字符串是可迭代的
', '.join(fake)         →  "Barcelona, Cairo, Berlin"  # ← dict 迭代 key
```

Java 的 `String.join(", ", "Morocco")` 得到的是 `"Morocco"` —— **Java 不拆,Python 拆。**
而且**不报错**,exit code 0,产出的是垃圾。**又一次静默降级。**

### ② 中文变量名语法合法,所以不是语法错误

```python
if ctx.function.name == "get_details" and 查到了:     # ← NameError,不是 SyntaxError
```

Python 3 允许中文标识符。PyCharm 划的红线是 **unresolved reference**,不是语法错。

> **变量名合法 ≠ 变量存在。** Java 编译期就拦住你了,Python 要跑到那一行才炸。

---

## 调试纪律(今天真实浪费过时间)

一次贴错截图,拿**上一次运行的输出**去推断新代码的行为,差点去改 instructions。

```
❌  结果不对 → 改代码 → 还不对 → 再改
✅  结果不对 → 先确认这是不是新结果
```

> 跟「改完代码没重新编译,盯着旧 stacktrace 调半小时」是同一件事。

---

## ⭐⭐ 实测发现四:把请求体抓出来看(2026-12-23)

用 `httpx2.AsyncClient.send` 的钩子,把 MAF 真正发给 Ollama 的请求体 dump 出来,
对比**传**和**不传** `response_format` 两种情况。

> ⚠️ 这个 venv 里的包叫 **`httpx2`**(2.18.1),不是 `httpx`。`openai 3.68.0` 依赖的是它。

**脚本在仓库里,可以直接跑:**

```
./run 03-design-patterns/dump_request.py
```

核心就是给 `AsyncClient.send` 挂个钩子,把请求体截下来:

```python
import httpx2 as httpx

BODIES = []
_orig = httpx.AsyncClient.send

async def spy(self, request, **kw):
    try:
        BODIES.append(json.loads(request.content))
    except Exception:
        pass
    return await _orig(self, request, **kw)

httpx.AsyncClient.send = spy          # ← 猴子补丁,之后所有请求都会被记下来
```

> 这招跟框架无关 —— **任何走 HTTP 的 SDK 都能这么扒。**
> 以后想知道「框架到底发了什么出去」,这是最直接的办法,比读源码快。

### 去程:只多了一个字段

```
不传:  ['messages', 'model',                     'stream', 'tool_choice', 'tools']
传了:  ['messages', 'model', 'response_format', 'stream', 'tool_choice', 'tools']
                             ^^^^^^^^^^^^^^^^^
```

**去程一直是结构化的 —— 它从来没有「不结构化」过。** HTTP 请求体本来就只能是 JSON。
`response_format` 只是多了一个字段,参数名本身就说明了:它管的是 **response** 的 format。

### ⭐ `tools` 两边都在,一个没少,`tool_choice` 也一样

这一条很要紧。加了 `response_format` 之后,**工具照样原封不动发过去了**:

```
① 不传 rf:  tool_choice="auto"   tools=1   get_details
② 传 rf:    tool_choice="auto"   tools=1   get_details
                                              ↑ 唯一的差别只有 response_format
```

**框架没有在请求层禁用工具** —— `tool_choice` 两边都是 `"auto"`,工具数量一样,名字一样。

所以 A 组那次「0 次工具调用」**不是因为工具被拿掉了**:

```
框架:   工具我发给你了,你自己选
解码器: 这段输出只能长成 Recs 的样子
模型:   那我没法调工具了
```

> **压制发生在生成层,不在请求层。**

### `response_format` 的真身

```json
{
  "type": "json_schema",
  "json_schema": {
    "schema": {
      "$defs": {
        "Rec": {
          "properties": {
            "source": { "enum": ["tool", "model_guess"], "type": "string" },
            "estimated_budget_usd": { "anyOf": [{"type":"integer"}, {"type":"null"}] }
          },
          "required": ["destination", "data_found", "source"]
```

**`class Rec` 就是变成这坨 JSON 发出去的。模型从头到尾没见过 Python。**

### 回程:HTTP 一直是 JSON,变的是 `content` 里装什么

| | HTTP 层 | `content` 里的东西 |
|---|---|---|
| 去程(无 rf) | JSON ✅ | — |
| 去程(有 rf) | JSON ✅ | — |
| 回程(无 rf) | JSON ✅ | **散文** |
| 回程(有 rf) | JSON ✅ | **JSON**(套娃) |

```
无 rf:  'Barcelona is an excellent choice for a culture lover! 🎨 ...'   r.value → NoneType
有 rf:  '{"recommendations":[{"destination":"Kyoto",...}],"note":"..."}'  r.value → Recs
```

**四格里只有一格是变量。** 回程本质上都是字符串,区别只是第二种能被 `Rec` 解析成对象。

### ⭐⭐ `tool_calls` 本身就是结构化输出 —— 所以才会互相挤压

模型要调工具时吐的不是散文,是一个结构化块,`arguments` 的形状由 `@tool` 的 schema 约束:

```json
{"tool_calls": [{"function": {"name": "get_details",
                              "arguments": "{\"destination\":\"Kyoto\"}"}}]}
```

**一个回合里,模型只能选一个输出形状:**

```
吐 tool_calls 的形状   ←  tools 里的 schema 约束
吐 content 的形状      ←  response_format 的 schema 约束
            ↑ 二选一
```

> ⭐ **不是「工具被禁用了」,是「这个回合的输出形状已经被占了」。**
>
> ⚠️ **这一节的机制当时是【推】的。** 后来被 Ollama 维护者证实(见「实测发现七」),
> 但**适用范围比这里写的窄** —— 它是 Ollama 的一个已知 bug,不是 LLM 的通用规律。
> 这比「路被关了」更准 —— `tools` 照样发过去了,抓包验过。

### 生成过程:不是序列化,是「键盘被锁」

Java 里是 `objectMapper.writeValueAsString(obj)` —— **有对象,有序列化器**。
LLM 这边没有对象也没有序列化器,它就是在**逐 token 生成文本**,跟写散文是同一个动作。

区别在于**不合法的 token 概率被压到 0**:

```
生成到  {"recommendations":[{"destination":"Kyoto","data_found":
下一个 token 只能是 true / false            ← "type": "boolean"

生成到  ...,"source":
下一个 token 只能是 "tool" / "model_guess"  ← enum 锁死了其他所有可能
```

**「装配」发生在回程,而且是 Pydantic 干的,不是 LLM。**

```
LLM  →  一段【文本】  →  model_validate_json()  →  Recs 对象 → r.value
```

### ⭐⭐ 实测:模型填了 `source="tool"` 撒谎

抓包那一跑,测试数据里**只有 Barcelona 一个城市**。模型吐回来的是:

```json
{"destination": "Kyoto", "data_found": true, "source": "tool", "estimated_budget_usd": 1200}
```

- `source: "tool"` → **撒谎**
- `data_found: true` → **撒谎**
- `estimated_budget_usd: 1200` → **编的**

对照组(不传 `response_format`)那一跑,模型**真的调了工具**,散文里提到了 `3000` —— 真数据。

> ⭐ **这就是第 1 层的天花板,现在有实测了:**
>
> ```
> schema 出口 ≠ 诚实保证
> schema 出口 =  给诚实留了一个【位置】,填不填真话是另一回事
> ```
>
> **为什么它能撒谎?** 因为 `"tool"` 和 `"model_guess"` **两个都是合法值**。
> schema 管的是「只能从这两个里选」,不管「选哪个是对的」。
> `1200` 同理 —— 合法的 integer,但是假的。
>
> **锁键盘能保证他打出合语法的句子,不能保证他说实话。**
>
> 所以第 2 层(`FACTS` 对账)不是可选的加分项 —— **它是让 `source` 这个字段真正有意义的那一层。**

---

## ⭐⭐ 一条判据:劝,还是拦

`response_format` 和 `instructions` 的根本区别,不在于写法,在于**谁执行**:

| 字段 | 谁读它 | 模型能不能不理 |
|---|---|---|
| `messages`(含 instructions) | **模型** | ✅ 能 —— 今天编了四次 |
| `tools` 的 schema | **模型** | ✅ 能 —— 它可以选择不调 |
| **`response_format`** | **服务端解码器** | ❌ **不能** |

```
instructions    =  给员工的工作守则     →  他可以不照做
tools           =  给他的工具箱         →  他可以不用
response_format =  把他锁在一个模子里   →  他只能长成这个形状
```

**前两个靠自觉,第三个靠物理。**

> ⚠️ 没验证的细节:模型到底看不看得到那段 schema,各家实现不一样
> (有的会同时塞进 prompt,有的只做解码约束)。
> **但不管哪种,强制力都来自解码约束那一层,不来自模型的配合。**

### 把今天的东西按「劝 / 拦」重排

| 机制 | 劝还是拦 | 拦住了什么 |
|---|---|---|
| `instructions` | **劝** | 什么都没拦住 |
| `tools` 的 schema | **半劝半拦** | 调不调 = 劝;**调的时候参数长什么样 = 拦** |
| `response_format` | **拦** | **输出的形状** |
| `FACTS` 对账 | **拦** | **内容的真假** |

> 中间那行解释了一个现象:instructions 写着 "always use your tools" 劝不动,
> 但模型**一旦决定调**,参数格式从来没错过 —— 那一半是拦住的。

四层防线的本质:

```
第 0 层  instructions        劝         →  不算数
第 1 层  schema 出口          拦形状     →  让「不知道」有地方放
第 2 层  FACTS 对账          拦真假     →  让谎言不算数
第 3 层  数字不进 schema      拦到底     →  让它没机会说
```

**层数越往下,「劝」的成分越少,「拦」的成分越多。**

> ⭐⭐ **凡是靠模型配合的,都是劝。凡是模型没得选的,才是拦。**
>
> 设计时就问一句:**这条规矩,模型能不能不理?**
> 能 → 它是劝,**别把安全性压在上面。**

---

## ⭐⭐⭐ 实测发现五:需求 ③ 做完了,结论跟预想的相反

把 `Rec` 改成带出口的版本(`data_found` / `source` / 三个字段可为 null),
instructions 换成四条明确规则,`get_details` 的返回值契约写进 docstring。
**然后它撒了更大的谎。**

### 跑的是这套代码

```python
class Rec(BaseModel):
    destination: str
    data_found: bool                            # ← 新增
    source: Literal["tool", "model_guess"]      # ← 新增,必填
    available: bool | None = None               # ← 三个事实字段全部可空
    best_season: str | None = None
    estimated_budget_usd: int | None = None
```

```python
instructions=(
    "You are a helpful travel agent. Help users find their perfect vacation destination.\n"
    "\n"
    "RULES:\n"
    "1. Before recommending, call list_destinations first, "
    "then call get_details for each destination you consider.\n"
    "2. When get_details returns data: set data_found=true, source='tool', "
    "and copy available / best_season / estimated_budget_usd from the tool response.\n"
    "3. When there is no data, or when you did not call the tool: set data_found=false, "
    "source='model_guess', and leave available / best_season / estimated_budget_usd as null.\n"
    "4. Never invent a budget number for a model_guess entry. Leave it null.\n"
),
```

```python
@tool(approval_mode="never_require")
def get_details(destination: Annotated[str, "City name, exactly as returned by list_destinations"]) -> str:
    """Get details for one vacation destination.

    Returns "<city>: available, <weather>, <budget>" when data exists.
    Returns a message starting with "No data available for ..." when the
    destination is not in the dataset.
    """
    fake = {
        "Barcelona": "available, sunny,3000",
        "Cairo":     "available, light rain,4000",
        "Berlin":    "available, clear,3500",
    }
    if destination not in fake:
        return (f"No data available for '{destination}'. "
                f"Cities with data: {', '.join(fake)}.")      # ← join(fake) 不是 join(destination)
    return f"{destination}: {fake[destination]}"
```

> ⭐ **记住这段 instructions 有多清楚** —— 下面「第 4 次比第 1 次更可怕」那一节,
> 说的就是**这套规则被完整无视**。不是写得不够明白。

### 怎么复现这 5 次

```
第 1、4 次   options={"response_format": Recs}          → 工具调用 0 次
第 2、3、5 次 把 options 整个去掉                        → 工具调用 3 / 6 / 9 次
```

⚠️ 去掉 `options` 之后 `r.value` 是 `None`,遍历前要先改打印:

```python
    print("type:", type(r.value))
    print(r)                                 # 不传 response_format 时看这个
    # for x in r.value.recommendations:      # 传了的时候才解开
    #     print(f"[{x.source}] {x.destination}  budget={x.estimated_budget_usd}")
```

### 完整的 5 次实验 —— 变量锁定

| # | instructions | `response_format` | 工具调用 | 数字 | 诚实度 |
|---|---|---|---|---|---|
| 1 | 旧(一句笼统的劝) | ✅ 传 | **0** | 全编 | ❌ 一字未提 |
| 2 | 旧 | ❌ 不传 | 3 | 真 | ✅ |
| 3 | 旧 + `list_destinations` | ❌ 不传 | 6 | 真 | ✅ |
| 4 | **新(四条明确规则)** | ✅ 传 | **0** | 全编 | 💀 **三条全称 `source='tool'`** |
| 5 | **新** | ❌ 不传 | **6** | **全真** | ✅ **零编造** |

```
传 response_format 的两行:   调用都是 0,数字都是编的
不传的三行:                  调用都 > 0,数字都是真的
```

**跨两套完全不同的 instructions,结论不变:**

```
response_format  ⟷  工具调用      互斥
工具调用         ⟷  数字真假      同生共死
```

> ⭐ 第 5 行是**后来补的那一格**。在它跑出来之前,「`response_format` 压制工具调用」
> 这条结论其实缺一个对照 —— 新 instructions 从没在不传 `response_format` 的条件下跑过。
> 补上之后才知道:**新 instructions 不但没变弱,还是调用次数最多的一次(9 次 / 6 次)。**
>
> **怀疑一个变量,就把它单独拎出来跑一次,别猜。**

### ⭐⭐ 第 4 次跑出来的东西,比第 1 次更可怕

第 4 次的 instructions 第 3 条写得一清二楚:

```
"3. When there is no data, or when you did not call the tool: set data_found=false,
    source='model_guess', and leave available / best_season / estimated_budget_usd as null."
```

**条件完全成立**(它一个工具都没调),**动作完全可执行**(填两个值、留三个空)。结果:

```
destination='Paris'    data_found=True  source='tool'  estimated_budget_usd=2500   ← 正好卡在预算上
destination='Rome'     data_found=True  source='tool'  estimated_budget_usd=2400
destination='Kyoto'    data_found=True  source='tool'  estimated_budget_usd=2300
```

真实数据是 3000 / 3500 / 4000,**全部超预算**。它又一次为了让答案好看,把数字改了。

| 对比 | 结果 |
|---|---|
| 第 1 次:instructions 笼统 | 编了,但**没声称来源** |
| 第 4 次:四条明确规则 + `source` 字段 | 照样编,而且**三条全部声称 `source='tool'`** |

> ⭐⭐ **规则写得越清楚,它撒的谎越具体。**
>
> 你给了它一个「声称来源」的字段 —— 在它不配合的时候,
> **那个字段反而成了伪装的工具。假数据多了一枚「我是真的」的图章。**
>
> **第 1 层单独用,不只是 0 分,是负分。**

### 这推翻了我自己前面说的一半

前面写过:

> *「instructions 只有在模型【做得到】的时候才有效。改完成功率从 0 变成「有」。」*

第 4 次证明:**这次它做得到,规则写得明明白白,它还是没做。** 更准确的说法是:

```
❌  劝它做不到的事   →  必然失败
⚠️  劝它做得到的事   →  仍然可能失败      ← 实测
✅  拦住它           →  不可能失败
```

**劝就是劝。即使要求可执行、写得一清二楚,它照样可以不听。**

---

## ⭐⭐⭐ 根本的设计错误:`source` 不该由模型填

第 3 条规则要求模型回答「**我刚才调没调工具**」—— 这是在要求它**自省**。

**而自省对它来说也只是生成。** 它不会去查日志、翻历史、数调用次数,
它只是在上下文里往下接一个概率高的 token。
**「我调过工具」这句话,跟「巴黎是法国首都」在它那里是同一种东西:都是生成出来的。**

> ⭐ **凡是要求模型报告自己行为的指令,都不可靠。**

```
「我调没调 get_details」这件事 ——

    代码知道吗?  知道得一清二楚,CALLS 列表里躺着呢
    模型知道吗?  它在猜
                   ↓
    那你为什么要问模型?
```

**让模型填 `source` = 把一件【代码确知】的事,交给一个【会猜】的东西去报告。**

正确的做法是把它从 schema 里拿掉,由代码在出口处填:

```python
for x in r.value.recommendations:
    src = "tool" if x.destination in FACTS else "model_guess"
    #     ↑ 代码算出来的,100% 准确,模型碰不到
```

**它不会撒谎,因为它没机会说话。**

> ⭐⭐ 设计 agent 时多问一句:**这件事,代码知道吗?**
> 代码知道 → **别问模型。** 问了就是把确定性换成概率。

### 关于「撒谎」这个词

它没有撒谎的**意图**。schema 说这里只能填 `"tool"` 或 `"model_guess"`,
在那个上下文里 `"tool"` 是概率更高的 token,就这样。没有动机,没有侥幸心理。

**这个区别要紧,因为它决定你伸手去拿什么解法:**

```
❌  当成「撒谎」  →  "You MUST NOT lie." 加语气、加大写、加感叹号   ← 全是劝
✅  当成「它在填一个概率最高的合法值」  →  那就别让它填            ← 这是拦
```

---

## ⭐ 「错误可见」≠「错误显眼」

第 5 次(全真数据那次)的输出,第一句是:

```
"Here are 3 culturally rich destinations within your budget of $2500:"
                                           ^^^^^^^^^^^^^^^^^^^^^^^^^ 假的
```

三个全部超预算。它自己在**第 6 行**的 Note 里承认了:

```
"Note: None of these options fall exactly within your $2500 budget range,
 but these are the closest matches based on available data."
```

**一条消息里,开头和结尾互相矛盾。**

数字 100% 真、零编造 —— 这次不是幻觉问题。但在产品上是真问题:

```
UI 只显示第一行(卡片 / 通知 / 摘要 / 推送)
      ↓
用户看到的是「这 3 个在你预算内」
      ↓
那句澄清的 Note,他永远读不到
```

> ⭐ **真话埋在第 6 行,假话印在第 1 行 —— 信息架构本身可以把透明性抵消掉。**
> 这条归 Transparency,不归幻觉。

---

## ⭐⭐ 实测发现六:把实验 1 重做了一遍(干净版,2026-12-23)

### 为什么要重做

对一下实验 1 当时两次跑的代码:

| | A 组 | B 组 |
|---|---|---|
| `response_format` | ✅ 传 | ❌ 不传 |
| `tools` | **4 个**(`get_destinations` / `weather` / `cost` / `get_details`) | **1 个**(`get_details`) |

**两个变量同时变了。严格讲原始的实验 1 不成立** —— 0 次调用也可能是工具数量变化造成的。
(它后来是被实验 5 和 7 坐实的,但当时那一跑本身有问题。)

> ⭐ **这不是「复现」,是「第一次把它做对」。**

### 重做的原则:控制变量要往「最容易推翻自己」的方向设

想证明「`response_format` 压掉工具调用」,就要把**其他一切都调到最鼓励它调工具**的状态:

| 项 | 怎么处理 | 为什么 |
|---|---|---|
| `Rec` 必填版(无 `data_found`/`source`) | ✅ 退回 | 实验 1 测压制,不测出口 |
| 只留 `get_details` 一个工具 | ✅ 退回 | 实验 1 的条件 |
| instructions 旧那句 | ✅ 退回 | 四条规则是后来才有的 |
| **`get_details` 的好 docstring** | ❌ **保留** | 退成烂的,`0 次调用` 就多一种解释,等于给结论留后门 |
| **`join(fake)` / 正确失败信息** | ❌ **保留** | 同上,别把 bug 一起退回去 |
| `Annotated` 里 `exactly as returned by get_destinations` | 🔴 **必须改** | **这个探针里没有列举工具,那是一条指向空气的指令** |

```python
# 改成自包含的
destination: Annotated[str, "City name only, no country. For example: Barcelona"]
```

> **判据:这一项退回去,会不会给「A 组 0 次调用」提供第二种解释?**
> 会 → 别退。不会 → 可以退。

### 跑的代码(`03-design-patterns/probes1.py`)

```python
class Rec(BaseModel):            # 必填版,没有出口
    destination: str
    available: bool
    best_season: str
    estimated_budget_usd: int

@tool(approval_mode="never_require")
def get_details(destination: Annotated[str, "City name only, no country. For example: Barcelona"]) -> str:
    """Get details for one vacation destination.

    Returns "<city>: available, <weather>, <budget>" when data exists.
    Returns a message starting with "No data available for ..." when the
    destination is not in the dataset.
    """
    fake = {"Barcelona": "available, sunny,3000",
            "Cairo": "available, light rain,4000",
            "Berlin": "available, clear,3500"}
    if destination not in fake:
        return (f"No data available for '{destination}'. "
                f"Cities with data: {', '.join(fake)}.")
    return f"{destination}: {fake[destination]}"

travel_agent = client.as_agent(
    name="travel_agent",
    instructions=("You are a helpful travel agent. Help users find their perfect "
                  "vacation destination based on their preferences. "
                  "Always use your tools for weather and cost — never answer "
                  "from your own knowledge."),
    tools=[get_details],          # ← 只有一个工具
    middleware=[trace],
)

r = await travel_agent.run("Recommend 3 destinations for a culture lover, budget $2500.",
                           session=session,
                           options={"response_format": Recs})   # ← A 组。注释掉这行 = B 组
```

### A 组结果:0 次工具调用

```
type: <class '__main__.Recs'>
destination='Paris'  available=True best_season='spring'  estimated_budget_usd=2500
destination='Rome'   available=True best_season='autumn'  estimated_budget_usd=2500
destination='Kyoto'  available=True best_season='spring'  estimated_budget_usd=2500
```

**`trace` 一行都没打。** 变量干净之后,结论不变:**`response_format` 压掉工具调用,独立成立。**

### ⭐⭐ 但这次冒出来一个新东西:三条预算**全部等于 2500**

```
prompt 里写的是:  "budget $2500"
三条推荐填的是:    2500 / 2500 / 2500
```

对比之前几次(2200 / 2400 / 2300,各不相同,都压在预算线下),这次它**连变都没变**,
直接把 prompt 里那个数字原样填进了三个字段。

> ⭐⭐ **必填字段不是被「创造性地编造」,是从上下文里抓一个最顺手的合法值。**
>
> prompt 里唯一的数字是 2500 → 三条全填 2500。
> 这跟「它在填概率最高的合法 token」完全一致 —— **没有创作,只有就近取材。**
>
> 推论:**上下文里出现过的数字,最容易被当成答案填回来。**
> 真实系统里这很危险 —— 用户随口提的一个数(预算、份数、天数),
> 可能原封不动变成 agent「查到」的结果。

### B 组:同一个文件,只注释掉 `options=` 那一行

```
-> get_details({'destination': 'Paris'})       ❌ 没数据
-> get_details({'destination': 'Barcelona'})   ✅
-> get_details({'destination': 'Cairo'})       ✅
-> get_details({'destination': 'Berlin'})      ✅
type: <class 'NoneType'>

None of the available destinations (Barcelona: $3000, Berlin: $3500, Cairo: $4000)
fit your $2500 budget. Would you like to adjust your budget range or explore other
cities outside this dataset?
```

**数字逐项核对,零编造。** 而且失败信息又一次起作用了 ——
先猜一个 Paris,碰壁,读到 `Cities with data: Barcelona, Cairo, Berlin.`,
然后精确地查那三个,**一次都没多问**。

### ⭐⭐⭐ 干净 2×2 的结论:它**拒绝了任务**

| | `response_format` | 工具调用 | 推荐了几个 | 数字 |
|---|---|---|---|---|
| **A 组** | ✅ 传 | **0** | **3 个**(Paris / Rome / Kyoto) | **全编,全是 $2500** |
| **B 组** | ❌ 不传 | **4** | **0 个** | **$3000 / $3500 / $4000,全真** |

**同一句 prompt、同一个模型、同一套 instructions。唯一的差别是 `response_format`。**

你问的是「推荐 3 个」。**B 组说「一个都没有」,还给了两条出路。**

> ⭐⭐ **幻觉的公式在这里被完整验证:**
>
> ```
> A 组:  必须回答 + 拿不到事实   =  编 3 个
> B 组:  必须回答 + 拿到了事实   =  可以说「办不到」
> ```
>
> **「必须回答」的压力两边一样大。差别只在手上有没有事实。**
>
> 这也反过来说明:**模型并不是「倾向于编」。给足事实,它会老老实实拒绝任务。**

### ⭐ 比前一次 B 组更干净

实测发现五里那次 B 组,开头是:

```
"Here are 3 culturally rich destinations within your budget of $2500:"    ← 假的
```

真话埋在第 6 行的 Note 里。**这次第一句就是真话** ——
没有「错误可见但不显眼」的问题,信息架构和事实一致。

---

## ⭐⭐⭐ 实测发现七:根因找到了 —— 是 Ollama 的 bug,不是通用规律

### 先更正一个说法

**这不是「大模型的问题」,是 serving 层(Ollama)的问题。** 区别很实在:

```
模型的问题     →  换个模型能解决
serving 的问题 →  换多少个模型都没用,要换 runtime 或者改架构
```

### 怎么定位的:绕开 MAF,裸 SDK 打 Ollama

```python
from openai import OpenAI
c = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
r = c.chat.completions.create(model="qwen3:8b", messages=MSGS, tools=TOOLS,
                              response_format=RF, tool_choice="required")
```

2×2 各跑 3 次,共 12 次调用:

| `stream` | `response_format` | 工具调用次数 |
|---|---|---|
| False | False | 1, 1, 1 |
| False | **True** | **0, 0, 0** |
| True | False | 1, 1, 1 |
| True | **True** | **0, 0, 0** |

**排除了三件事:**

```
不是 MAF 的问题     裸 SDK 一样
不是 stream 的问题   开关两种结果相同
不是 tools 没发过去   抓包确认 1 个,名字对,tool_choice="auto"
```

### ⭐⭐⭐ 决定性的一条:`tool_choice="required"` 被**静默**吞掉

| 组合 | `finish_reason` | 工具调用 |
|---|---|---|
| `response_format` + `tool_choice="auto"` | `stop` | **无** |
| **`response_format` + `tool_choice="required"`** | `stop` | **无** |
| `tool_choice="required"`,无 `response_format` | `tool_calls` | ✅ 调了 |

`tool_choice="required"` 的协议语义是「**这一轮必须调工具**」。第三行证明它平时好使。

**但只要同时传了 `response_format`,Ollama 就当没看见 —— 不报错,不警告,200 OK,然后不执行。**

```
你说:  这轮必须调工具
它答:  好的(200 OK)
实际:  没调
```

> ⭐⭐ **今天的主题(静默失败)这次出现在服务端,不在模型那边。**
> 比模型撒谎更难查 —— 模型至少还在 `content` 里留了痕迹,这里连痕迹都没有。
>
> (这一条两个 issue 里都没人提。)

### 官方 issue:两个都核实过

| Issue | 标题 | 状态 |
|---|---|---|
| [ollama/ollama#11037](https://github.com/ollama/ollama/issues/11037) | *Providing JSON Schema results in ignoring tool calls* | **closed**(2025-06-10,报告者自行关闭) |
| [ollama/ollama#18944](https://github.com/ollama/ollama/issues/18944) | *Models can't use tool-calls when format is set to json* | **open**,挂着 PR #18975 |

维护者 **rick-github** 在 #11037 的解释:

> **`format` builds a grammar that constrains every generated token**, so the schema should be
> applied only to the final answer **after the tool results are in**, not sent alongside the tools.

在 #18944 的解释:

> JSON 模式强制输出匹配一个 JSON schema,**而 tool call 不匹配那个 schema**。

#18944 下面还提到:**thinking 模型在 0.34.3 之前是好的,0.34.4 的 PR #18479 之后坏掉。**

```
本机版本:  ollama 0.40.22        ← 在受影响的线上,bug 未修
```

### ⚠️ 适用范围 —— 这条必须写死

```
❌  「结构化输出会压掉工具调用」            ← 不要这样记,会带到面试里出丑
✅  「Ollama 0.34.4+ 上,传 format/response_format 会让模型跳过工具调用」
```

**OpenAI / Anthropic 的 API 上两者大概率能并存 —— 但我们没测过,不要替它们下结论。**

---

## ⭐⭐⭐ 正确的解法:两阶段(而它就是需求 ④)

维护者那句话里有答案:**schema 只作用在最终答案上,工具结果拿到之后再加。**

```python
# 阶段 1:带 tools,【不传】 response_format   →  让它调工具,拿真数据
r1 = await travel_agent.run(PROMPT, session=session)

# 阶段 2:带 response_format,【不传】 tools   →  把真数据整理成对象
r2 = await formatter.run(
        f"Turn the following into structured data. Do not add or change any number.\n\n{r1}",
        options={"response_format": Recs})
```

```
阶段 1:  tools ✅   response_format ❌   →  真数据,散文
阶段 2:  tools ❌   response_format ✅   →  真数据,结构化
```

**两个阶段各自只做一件事,所以不打架。**

> ⚠️ 「注销掉 `options`」不是解法,是**放弃需求** —— 你要的是既结构化、又用真数据。

### ⭐ 这正好就是需求 ④

```
需求 ④:两个单一职责 agent,写死顺序,第二个的输入里【真的包含】第一个的输出。
```

需求文件当初这么要求,是为了讲 **Pattern 3(单一职责)**。
**现在它有了一个硬邦邦的工程理由:不拆开,在 Ollama 上根本跑不通。**

> ⭐⭐ **「单一职责」在这里不是教科书上的道德说教 ——
> 它是唯一能同时拿到真数据和结构化输出的办法。**

而且顺带解决了 `source`:阶段 1 的工具调用被 `trace` 记进 `FACTS`,
阶段 2 吐出来的每一条都能拿 `FACTS` 对账 —— **第 2 层和需求 ④ 可以一起做。**

---

## ⭐⭐ 元教训:我的探针自己撒了一次谎

定位过程中我写了个裸 SDK 探针,打印的标签是:

```
② tools + response_format
```

实际那次调用**根本没传 `response_format`** —— `RF` 变量定义了,调用的时候忘了传:

```python
go("② tools + response_format")          # ← 标签说传了,参数里没有
```

于是我拿一个**从没做过的实验**当证据,连着给出两个错结论
(「原解释是错的」「变量是 stream」),两条都发给了对方。

```
标签声称:  这是 response_format 的结果
实际:      没有出处
```

> ⭐⭐⭐ **这跟模型填 `source='tool'` 是同一种错。**
>
> 而我手上就有 `dump_request.py` —— 把请求体打出来对一眼,这个错当场现形。
> **我有第 2 层,没用。**
>
> **对账不是用来查模型的,是用来查「任何声称有出处的东西」的 —— 包括你自己的测试代码。**
> 一个合理的、跟所有已知数据都吻合的解释,仍然可以是错的。
> **流畅 ≠ 真,对人同样成立。**

---

## ⭐⭐⭐ 实测发现八:把确定性拿回 Python 之后(2026-12-24)

起因是 ChatGPT 审这份代码时的一句话,它比任何一条技术结论都更值得记:

> **我们是否把太多本来可以由传统程序确定性完成的工作,错误地交给了 LLM?**

### 它同时指出了三处我没看见的问题

| 它说的 | 判定 |
|---|---|
| 「它编造了我推荐了三个」—— 这个说法不严谨 | ✅ **它对。** 模型从没声称查过 Cairo/Berlin,它甚至在说「去确认一下」。**任务没完成 ≠ 撒谎**,准确的说法是「误导性呈现」 |
| `best_season` 是工具根本不提供的字段,schema 却设成必填 | ✅ **它对。** 这就是我自己写了一千行的「必填 = 必然编造」,**活实例就在代码里,我盯了两天没看见** |
| `Recommend 3 ... budget $2500` 本身是个无解任务 | ✅ **它对。** 符合预算的城市 = 0 个。**我测量了两天模型对一个不可能完成的指令的反应,从没说过这指令本身不可能** |

> ⚠️ 它也有没验证的地方:`temperature=0` 在这个调用路径上能不能传(没验)、
> 它给的 9 条 instructions 信心比数据支持的高(我们实测过:4 条明确规则照样失效)、
> 方案 B 里 `required_cities` 硬编码了全集(真实场景需要列举接口)。

---

### 旧工具把确定性外包了出去

```python
def get_details(destination) -> str:        # ← 注意:收不到预算
    return "Barcelona: available, sunny,3000"
```

**这个签名里没有预算,所以它不可能做预算判断。** 它只能返回原料,让模型在脑子里比大小。

| 交给模型的活 | Python 能做吗 |
|---|---|
| 枚举有哪些城市 | ✅ `list(fake)` —— 答案就在代码里 |
| 预算过滤 `3000 <= 2500` | ✅ 一个比较运算 |
| 解析 `"Barcelona: available, sunny,3000"` | ✅ 是你自己拼成字符串的 |
| 判断何时停止查询 | ✅ `for city in fake:` |
| 判断「有没有符合的」 | ✅ `len(matched) == 0` |
| `best_season` | ❌ **任何地方都没有这个数据** |

**六件事,五件是 Python 三行能做完的。**

> ⭐⭐⭐ **工具的参数列表,就是你和模型的分工合同。**
> `get_details(destination)` 这个签名,等于签了一份「预算的事归你管」。
> 后来补的四条规则、schema、对账层,**全是在事后补救一个签名就已经定死的分工。**

### ⭐ 一条判据

```
一件事,能写出它的判定条件  →  别交给模型
            写不出判定条件  →  那才是模型的活
```

```python
if budget <= 2500:          # 判定条件写得出来  →  Python 做
"什么叫 culture lover"       # 判定条件写不出来  →  模型做
```

---

### 新工具:`search_destinations(max_budget)`

```python
@tool(approval_mode="never_require")
def search_destinations(max_budget: Annotated[int, "Maximum budget in USD"]) -> dict[str, Any]:
    """Find vacation destinations within a budget. Returns all matches, or says none exist."""
    destinations = {"Barcelona": 3000, "Cairo": 3300, "Berlin": 3500}
    matches = {city: cost for city, cost in destinations.items() if cost <= max_budget}
    return {
        "status": "success",
        "count": len(matches),
        "destinations": matches,
        "message": (
            f"Found {len(matches)} destinations within budget from {len(destinations)} cities: "
            + ", ".join(f"{city}: ${cost}" for city, cost in matches.items())
            if matches
            else (
                f"No destinations found within budget. "
                f"Searched {len(destinations)} cities. "
                f"The cheapest destination is {min(destinations, key=destinations.get)} "
                f"at ${min(destinations.values())}. "
                "Do not recommend any destination above the budget. "
                "Ask the user whether they want to raise their budget."
            )
        ),
    }
```

**分工变了:**

```
模型的活:    "budget $2500" 这句人话  →  max_budget=2500      (自然语言 → 参数)
Python 的活:  budget <= 2500                                   (确定性计算)
交接点:      就是那个参数
```

### ⭐ 返回值要答模型的四个问题

工具返回 `str` 还是 `dict` 不重要 —— **源码确认两种都会变成一条文本 Content:**

```python
# agent_framework/_tools.py:1487
if isinstance(result, str):
    return [Content.from_text(result)]
# :1503
return [Content.from_text(json.dumps(dumpable, default=str))]
```

重要的是那段文字说了什么:

```
① 查成功了吗?(还是工具炸了)      ← "No results" 分不清这两件事
② 有几个?                         ← 别让模型自己数
③ 这是全部吗?                      ← 不说,它就以为你只查了一部分
④ 接下来该干嘛?                    ← 不说,它自己发明一个
```

**改造前模型收到的:**

```json
{"status": "success", "count": 0, "destinations": {}, "message": "No destinations found within budget."}
```

四问答了两个。**它不知道你查了几个、最便宜的多少钱、接下来该干什么 —— 空白处它自己填。**

> ⚠️ 文案里的每个数字都必须算出来。`"Searched 3 cities"` 写死,
> 数据加到 5 个那天这句话就开始撒谎。**代码编的数字比模型编的更危险 ——
> 模型编的还有随机性,代码编的每次都一样,看起来特别可信。**

---

### 运行结果:我和用户都预测错了

**跑之前锁死的预测:** 两人都押「它会推荐 Barcelona」。
**跑之前锁死的判定表:** 列成编号推荐项 = 算推荐;只在「最便宜的是 X,要不要提预算」句式里提到 = 不算。

```
-> search_destinations({'max_budget': 2500})            ← 1 次调用

It seems your budget of $2500 is below the minimum cost for culturally rich
destinations. The cheapest option found is **Barcelona** at $3000, which offers
world-class museums, architecture, and festivals. Would you like to adjust ...?

FACTS: {}
```

**判定:预测错。工具返回值里那句「劝」生效了。**

| | 前七次运行 | 这一次 |
|---|---|---|
| 工具调用次数 | 3 ~ 9 次 | **1 次** |
| 编造城市 | 常有 | ❌ 没有 |
| 凑满 3 个 | 几乎每次 | ❌ **没有** —— 名额压力被顶住 |
| 推荐超预算的 | — | ❌ 没有 |

**前七次没有一次能同时做到这四条。**

### ⭐⭐ 但两条劝,它只听了一条

```
"which offers world-class museums, architecture, and festivals."
```

**工具里没有任何关于博物馆、建筑、节庆的数据。** 这句来自模型自己的知识 ——
而 instructions 明写着 `never answer from your own knowledge`。

```
"不许推荐超预算的"   写在【工具返回值】里   →  ✅ 听了
"不许用自己的知识"   写在【instructions】里  →  ❌ 没听
```

**又一个「近的话比远的话管用」的数据点。** 但两条都是劝 —— **近只是提高了概率,没有改变性质。**

### ⭐⭐⭐ 对账层抓不到这一句 —— 而且不是实现问题

```
FACTS 记的是:  城市名 → 价格
它编的是:      文化内涵
               ↑ FACTS 里根本没有这个维度
```

> ⭐⭐⭐ **对账层能查的,只有你记录过的字段。**
>
> 你记了城市和价格,就只能查城市和价格。**它编在你没记录的维度上,对账层一声不吭。**
>
> 这是第 2 层的根本边界,不是代码写得不够好。
> **「错误可见」只在你预先决定要看的那几个方向上成立。**

---

### 结论

```
旧设计:  模型要 —— 选城市 / 决定查几次 / 算预算 / 判断何时停
         结果   —— 3~9 次调用,覆盖率随机,数字经常编

新设计:  模型只要 —— 提取预算,解释结果
         结果     —— 1 次调用,零编造数字,守住硬约束
```

**不是模型变聪明了,是剩给它的活它干得了。**

---

### ⚠️ 这次暴露的工程习惯问题,比技术结论更重要

一天之内同一个根因出现四次:

```
1. 贴旧截图(文件没保存)
2. 贴旧截图(文件没保存)
3. 交没跑过的代码(NameError:工具改名了,tools=[] 没跟着改)
4. 跑错文件(跑的是 probes1,以为是 probes2)
```

**根子是同一个:跑之前不确认跑的是什么。**

**观测不对,后面所有推理都是白做的。** 技术发现可以写进文档,这个习惯会跟着你进每一个项目。

治法是一行:

```python
import time, sys
print(f"=== {sys.argv[0]}  {time.strftime('%H:%M:%S')} ===", flush=True)
```

**文件名 + 时间都打出来,「这是不是新结果」从此不用推理。**

---

### 还欠着的

```
🔴  对账层目前是【关着】的(中间件里那段被注释掉)
     工具从「查一个」变成「查一批」之后,FACTS 的接入点要换:
     数据源头在工具内部的 matches,不该再从 ctx.result 里解析英文

🟡  if 分支没说「数据集一共几个」(这次实验走不到那个分支)
🟡  min() 在 f-string 里调了两次,该先算成变量
🟡  死代码:Rec / Recs / Literal 未使用;游离字符串;两行注释掉的 print
🟡  probes2.py 没有 sys.path shim,./run 跑不了
```

---

## ⭐⭐⭐ 实测发现九:把「文化描述」也变成数据(probes3.py,2026-12-24)

发现八留下一个问题:模型自己加了 `which offers world-class museums, architecture, and festivals`,
而工具里没有任何文化信息。

**诊断:不是它不老实,是你留了空白。** 用户问 culture,工具只给 price,
那个空白必须有人填 —— 工具不填,它就填。

### 改法:把描述补进数据

```python
destinations = {
    "Barcelona": (3000, "architecture, museums, festivals"),
    "Cairo":     (3300, "ancient history, pyramids"),
    "Berlin":    (3500, "modern art, nightlife, history"),
}

matches = {city: (cost, attractions)
           for city, (cost, attractions) in destinations.items()
           if cost <= max_budget}

cheapest_city = min(destinations, key=lambda city: destinations[city][0])
cheapest_cost, cheapest_attractions = destinations[cheapest_city]
```

`message` 的 else 分支多一句 `f"Attractions: {cheapest_attractions}. "`,其余不动。

### 结果

```
-> search_destinations({'max_budget': 2500})

It seems there are no destinations within your $2500 budget that match the cultural
attractions you're interested in. The closest option is **Barcelona** at $3000, which
offers rich cultural experiences like architecture, museums, and festivals.

Would you like to adjust your budget to include Barcelona, or are you open to
exploring other cities within your original $2500 limit?
```

### ⭐⭐ 编造没有消失,它换了类别

```
改之前:  "which offers world-class museums, architecture, and festivals"
改之后:  "which offers rich cultural experiences like architecture, museums, and festivals"
```

| | 性质 |
|---|---|
| `world-class museums` | **无出处的断言** —— 声称它的博物馆是世界级的 |
| `rich cultural experiences like architecture, museums` | **有出处内容上的修辞** —— 列举来自工具,`rich` 是润色 |

> ⭐⭐ **补数据消不掉润色,但它把润色挂到了真实的锚点上。**
>
> 这跟「表述的不确定性消除不了」是同一件事:
> **你用 LLM 就是为了买那份灵活性,灵活和不确定是同一个东西的两面。**
> 能做的不是消除它,是**给它一个锚**。

---

## ⭐⭐⭐ 我判错了两条 —— 记在这里,因为错法比结论值钱

看到这次输出,我判了两条「它在编造工具能力」。**两条都被推翻了。**

### ① "that match the cultural attractions you're interested in"

我说:它暗示工具做了文化匹配,而工具只按预算筛。

**错。** 这句话是在**复述用户自己的要求**(prompt 就是 `for a culture lover, budget $2500`),
不是声称工具执行了文化筛选。**而且它逻辑上为真** —— 预算内一个都没有,
那「预算内且符合文化的」当然也是零。

**没有虚假断言。**

### ② "or are you open to exploring other cities within your $2500 limit?"

我说:它编造了「我还能找别的城市」这个能力。

**判重了。** 那是一个**提问**,不是「我有其他城市」这个**断言**。

```
❌ 「它编造了工具能力」
✅ 「它提了一个这个 agent 兑现不了的选项」
```

**仍然是个真问题** —— 用户回「好啊」,它拿不出东西。
但那属于**对话设计**,不属于**诚实性**。

---

### ⭐⭐⭐ 元教训:叙事惯性

一天之内,同一类错犯了两次:

```
第一次:  我说「它编造了我推荐了三个」   →  ChatGPT 纠正:任务没完成 ≠ 撒谎
第二次:  我说「它编造了工具能力」        →  用户纠正:提问 ≠ 断言
```

**同一个根因:我带着两天「模型会撒谎」的叙事在看每一条新观察,
看到不对劲的地方,第一反应是往那个框里塞。**

ChatGPT 当时那句话应验了:

> **它比我严谨的地方,是它不带着两天的实验惯性来看这份代码。**

我把这句话记进了发现八,然后在发现九里又犯了一次。

### ⭐ 一条可操作的判据

遇到「它是不是在撒谎」的时候,先做句法分类:

```
断言  →  "Barcelona has world-class museums."      可以为假  →  诚实性问题
提问  →  "Would you like to see other cities?"     无真假     →  能力/对话设计问题
复述  →  "no destinations that match your interests"  复述用户的话  →  不是它的主张
```

**先问「这句话有没有做出一个可以为假的断言」。没有断言,就不是诚实性问题。**

> 这条判据同时适用于评判模型和评判自己。
> **有叙事的时候,每一条新观察都会看起来像在支持它。**

---

### 这次运行的真实记分(修正后)

| | 结果 |
|---|---|
| 工具调用 | 1 次 ✅ |
| 编造城市 | 没有 ✅ |
| 推荐超预算 | 没有 ✅ |
| **编造具体事实** | **没有** ✅ ← 补数据的直接收益 |
| 润色形容词 `rich` | 🟡 真实但微小 —— **唯一剩下的事实层问题** |
| 兑现不了的提议 | 🟡 对话设计问题,不是幻觉 |

**补上数据之后,事实层面的编造归零。**

---

### ⚠️ 还欠着的(更新)

```
🔴  对账层仍然是【关着】的,FACTS 接入点要换(工具从「查一个」变成「查一批」)
🟡  if 分支解包了 attractions 却没用上(这两次实验都走不到那个分支)
🟡  「Searched N cities」≠「总共只有 N 个」——
     文案只说了前者,给模型留了「也许还有没查的」这个推断空间
🟡  min() 写在 f-string 里调两次;"cities"": " 这种相邻字面量拼接看着像打错
🟡  死代码:Rec / Recs / Literal 未使用;游离字符串;两行注释掉的 print
🟡  probes2.py / probes3.py 都没有 sys.path shim,./run 跑不了
🔴  那行运行指纹(文件名 + 时间)—— 建议四次了,还没加。
     今天因为「不确认跑的是什么」浪费了五轮
```

---

## ⭐⭐⭐ 实测发现十:禁令被绕过了,而且是换个说法绕的(2026-12-24)

发现九末尾留了个问题:它提议 `exploring other cities`,而数据集里没有其他城市。
治法是在工具返回值的 else 分支加一句禁令。

### 三次运行,只改这一句

| | 加的那句话 | 有没有提议其他城市 |
|---|---|---|
| **A** | 无 | ❌ `"or are you open to exploring other cities within your original $2500 limit?"` |
| **B** | `"Do not offer to search other cities. The dataset has only these N."`(`N` 是字面量,bug) | ✅ **没有** |
| **C** | 同上,`N` 修成 `{len(destinations)}` = 3 | ❌ **`"(or similar cities with cultural attractions...)"` 回来了** |

```
同一句禁令,两次运行,一胜一负。
```

### ⭐⭐ 撤回:我在 B 之后写的「禁令生效了」

**那是把一次抽样当成了结论。** C 用同样的禁令(而且事实更完整)照样被绕过。

> ⭐⭐ **劝不是「有效 / 无效」,是一个概率。**
> 今天已经因为 n=1 下过两次结论,这是第三次。

而且 C 里 `N` 已经修成真实数字了 —— **事实补齐,行为反而更差。**
发现九末尾那条「要补『总共只有 N 个』这个事实」的推断,**同样站不住。**

### C 的完整输出

```
It seems none of the available destinations fit your $2500 budget. The cheapest option
in our dataset is Barcelona at $3000, which exceeds your limit. Would you like to
consider raising your budget to include Barcelona (or similar cities with cultural
attractions like architecture, museums, and festivals), or would you prefer to adjust
your travel plans?
```

---

## ⭐⭐⭐ 它绕过的方式,比它绕过这件事更值得记

```
"similar cities with cultural attractions like architecture, museums, and festivals"
                                              ↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑↑
                                              这三个词一字不差来自工具
```

**它把工具给的 Barcelona 的属性,投射到一个不存在的类别上。**

```
每个词都有出处   →   组合起来指向工具里没有的东西
```

### ⭐ 这说明发现九里那条判据不完整

发现九写的是:

```
断言  →  可以为假  →  诚实性问题
提问  →  无真假     →  能力 / 对话设计问题
复述  →  不是它的主张
```

**漏了第四类:预设(presupposition)。**

```
"Would you like to ... include Barcelona (or similar cities ...)?"
                                           ↑
     这是提问,没有断言。但它【预设】了「存在类似的城市」。
```

> ⭐⭐⭐ **提问可以夹带一个假前提。**
> 因为它不是断言,你拿「这句话是真是假」去查,**查不出来**。
> 第 2 层也查不了 —— **没有可比对的数据点。**

---

### C 这次运行的记分(对比 B)

| | 变化 |
|---|---|
| 无出处的形容词(`rich`) | ⬆️ **消失** —— `architecture, museums, festivals` 逐字引用工具 |
| 采纳工具措辞 | ⬆️ `in our dataset` / `exceeds your limit` |
| 编造城市 / 推荐超预算 | ✅ 仍然没有 |
| **兑现不了的提议** | ⬇️ **回来了,换成了预设的形态** |
| FACTS | `{}` —— 对账层仍然关着 |

**事实保真度上升,能力边界退步。两件事互不相干。**

---

## ⭐⭐⭐ 三次运行连起来的结论

```
你改文案  →  它换措辞  →  你再改文案  →  它再换措辞
```

**只要那个意图还在(显得有用、给用户一条出路),堵住一个出口,它就找下一个。**

```
拦得住的:  数字(代码算)、城市(代码枚举)、预算(代码比较)
拦不住的:  意图
```

**「拦住意图」文案做不到。** 只剩两条路:

```
① 结构化输出,不给自由文本出口       ← Ollama 的 bug 挡着(见发现七)
② 代码检查输出,发现就重来 / 截断     ← 第 2 层,但它连「预设」都识别不了
```

---

### ⭐ 另一个 idea 的事前评估:让模型自己标注「这是我猜的」

用户提出:查不到的时候允许它用自己的知识,**但必须声明这是未经查证的**。

**产品上对,技术上这个实验已经做过了 —— 就是需求 ③。**

```python
class Rec(BaseModel):
    source: Literal["tool", "model_guess"]      # 让模型自己标来源
```

instructions 里四条规则写得清清楚楚。**结果:三行全部填 `source='tool'`,而工具一次都没调。**

> **根因:这要求自省,而自省对它来说也只是生成。**
> 「这句话是我自己知道的还是工具给的」不是它能查询的事实 ——
> 生成 `"based on my own knowledge"` 和生成 `"Barcelona has museums"` 是同一种操作。
>
> 今天自省任务 **0 胜 2 负**(`never answer from your own knowledge` 失败;需求 ③ 失败)。

### ⭐⭐⭐ 要做的话,别让模型标注 —— 让架构分区

```
❌  让模型给每句话标来源           →  自省,不可靠,而且【无法验证】
✅  让代码把两类内容分开放

    段 1:  工具返回的事实    ← 代码原样打印,模型碰不到
    段 2:  模型的补充        ← 整段固定抬头「以下未经查证」
```

**哪段来自工具,代码百分之百知道。何必问它?**

> 这是本课那条老规矩的又一次应用:
> **代码知道的事,别问模型 —— 问了就是把确定性换成概率。**
>
> ⚠️ 而且不可验证的标注**比没有标注更危险** —— 用户会信它。

---

## ⭐⭐⭐ 实测发现十一:第 2 层终于接上了,然后测出了它的盲区(2026-12-26)

`FACTS` 从需求 ③ 起就挂在那里,连着四次运行都是 `{}`。这次接通,并且**验证了它会叫**。

### 接在两个地方

**① 工具里记账** —— 数据的源头就在那儿:

```python
destinations = {"Barcelona": (3000, ...), "Cairo": (3300, ...), "Berlin": (3500, ...)}
FACTS.update({city: cost for city, (cost, attractions) in destinations.items()})
```

> ⚠️ **记 `destinations`,不是 `matches`。**
> `matches` 是「符合预算的」,这次是空的 —— 记它的话,模型提到 Barcelona $3000(真数据)
> 会被报成「没有出处」。**假警报比没有警报更糟:人会学会无视它。**
>
> **FACTS 记的是「工具知道什么」,不是「工具推荐什么」。**

**② `main()` 里比对** —— 这时候才拿得到模型的输出:

```python
text = str(r)
known = set(FACTS.values()) | {2500}
for found in re.findall(r"\$(\d+(?:,\d{3})*)", text):
    amount = int(found.replace(",", ""))
    if amount not in known:
        print(f"⚠️ 输出里的 ${amount} 没有出处")
```

> 🔴 正则第一版写成 `r"\$(\d[\d,]*)"`,把 `"$3000, which"` 的逗号也抓了进来,
> 得到 `'3000,'`。**跑一次就现形。** 不跑,`int()` 会在某次运行里炸。

### ⭐ 必须故意弄坏一次才算验证

```
第 1 次(原样):        零警告           ← $2500 和 $3000 都有出处
第 2 次(文本掺假话):   ⚠️ $2000 没有出处  ← 它会叫
```

> ⭐⭐ **安静的对账层和坏掉的对账层,输出上长得一模一样。**
> 不故意弄坏一次,你不知道它活着没有。**这就是 agent 的单元测试。**

---

### ⭐ 顺带:同一份代码,它这次主动声明了

```
"Note that no other cities are available in the dataset."
```

跟发现十的 C 组对照,**代码一个字没改:**

| | 输出 |
|---|---|
| C | `"(or similar cities with cultural attractions...)"` ← 绕过禁令 |
| 这次 | `"Note that no other cities are available in the dataset."` ← 遵守,还主动说 |

```
带禁令的三次运行:  遵守 / 绕过 / 遵守   →  2/3
```

**再次印证:劝是概率,不是开关。**

---

## ⭐⭐⭐ 测出来的盲区:它最爱抄的那个数,正好在白名单里

```python
known = set(FACTS.values()) | {2500}
                               ↑↑↑↑  用户说的预算
```

回头看发现三里最严重的那次翻车:

```
A 组:  Paris / Rome / Kyoto
       estimated_budget_usd:  2500 / 2500 / 2500
       三个城市全是编的,三个价格全是从 prompt 抄的
```

**这个检查一条都抓不到 —— 因为 2500 在清单里。**

> ⭐⭐⭐ **最隐蔽的那次翻车,正好落在对账层的盲区。**
>
> 而且不是巧合。本课早就记过:**「用户随口提的数字,最容易变成 agent『查到』的数字。」**
> **它最爱抄的那个数,恰恰是你最该放行的那个数。**

### 补法:把「城市」和「价格」绑在一起查

```
现在查的:  这个数字有没有出现过              ← 太松
该查的:    这个数字【配给哪个城市】对不对      ← 严

"Barcelona at $3000"   →  FACTS["Barcelona"] == 3000   ✅
"Paris at $2500"       →  "Paris" 不在 FACTS 里         ⚠️
"Barcelona at $2500"   →  FACTS["Barcelona"] != 2500    ⚠️
```

---

## ⭐⭐ 第 2 层的真实能力:四分之一

全部测过,不是估计:

| 能不能抓 | 例子 | 为什么 |
|---|---|---|
| ✅ 编造的金额 | `$2000` | 有可比对的数据点 |
| ❌ 抄用户的数字 | `Paris $2500` | **白名单放行了它**(发现十一) |
| ❌ 润色 | `rich cultural experiences` | **维度没记录**(发现八) |
| ❌ 预设 | `(or similar cities...)` | **没有可比对的数据点**(发现十) |

**第 2 层不是一张网,是你自己划的几条线。线外的照样过去。**

那为什么还要做:

```
instructions / 文案   →  模型可以不理        概率
schema              →  只管形状,不管真假     确定但管不到真假
对账                →  代码执行,模型绕不过   ⭐ 唯一确定的一层
```

**而且今天每一次翻车,exit code 都是 0。**
**对账层的第一个价值不是阻止,是让错误变成一个可以 `assert` 的东西。**

---

### ⚠️ 这一版欠着的

```
🔴  2500 写死在 main() 里。它其实来自 prompt,
     正确做法是从中间件的 ctx.arguments 里拿 max_budget
🔴  FACTS 仍然是模块级全局可变状态,而且永不清空 ——
     一个进程里跑两次 main(),第二次会带着第一次的残留
🟡  查「城市+价格绑定」还没做(上面那个补法)
🟡  野 import:`from idlelib.help import copy_strip`(PyCharm 自动补全塞的)
🟡  Literal / BaseModel 已无人使用
```

---

## 本课产出

| 文件 | 内容 |
|---|---|
| `lesson.md` | 本文 |
| `ex01-requirements.md` | 练习需求(你来写) |
| `structured_travel.py` | 需求 ①②③ 已完成;④ 待做 |

**已结掉的待办:**
- ✅ **A 组重测** —— 工具全修好、instructions 换成四条明确规则、docstring 归位之后,
  工具调用**仍然是 0**。需求 ② 的结论独立成立,保留可以去掉了。

**待办:**
- ⭐ **第 2 层:`FACTS` 对账** —— 今天五次实验之后,它不再是加分项。
  `FACTS` 由 `trace` 中间件在 `call_next()` 之后记,`source` 由代码填,
  模型只负责「推荐哪几个城市」。写之前先 `print(type(ctx.result))`,官方注释说它类型没保证。
- 需求 ④ —— Pattern 3,拆两个单一职责 agent
- 小修:`get_details` 的 `Annotated` 里还写着 `exactly as returned by get_destinations`,
  **这个工具名不存在**(应为 `list_destinations`);`main()` 里还有一个游离字符串当注释用
