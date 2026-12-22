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

实测两份 schema 的 `required` 数组:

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

## 本课产出

| 文件 | 内容 |
|---|---|
| `lesson.md` | 本文 |
| `ex01-requirements.md` | 练习需求(你来写) |
| `structured_travel.py` | 需求 ①② 已完成;③④ 待做 |

**待办:**
- 需求 ③ —— 给 schema 留「我不知道」的出口(上面「四层」的第 1 层)
- 需求 ③ 加分项 —— `FACTS` 对账(第 2 层,代码量最小、收益最大)
- 需求 ④ —— Pattern 3 拆两个单一职责 agent
- ⚠️ **A 组值得重测**:需求 ② 的结论是在工具还有 bug 时测的(join 乱码 + key 不匹配 + 没有
  `list_destinations`)。工具修好之后再跑一次 A 组,结论可能需要改写。
