# AI Agents — hands-on practice

Working through Microsoft's [`ai-agents-for-beginners`](https://github.com/microsoft/ai-agents-for-beginners)
course with **Microsoft Agent Framework**, running against a **local model** instead of
Azure AI Foundry.

Every claim in the notes is backed by a run on this machine — the observed output is
pasted next to the conclusion, including the runs that went wrong.

> Lesson notes (`lesson.md`) and the quizzes are written in Chinese. Code and commit
> messages are in English.

---

## Why a local model

The course targets Azure AI Foundry / GitHub Models. This repo swaps in **Ollama +
`qwen3:8b`** through its OpenAI-compatible endpoint.

- **No cost, no quota, works offline.**
- **It forces you to understand the framework rather than the hosted service.** With a
  smaller model, failure modes that a frontier model papers over show up immediately —
  which turned out to be the most useful part of the exercise.
- `provider.py` is the only file that knows which model is behind the client, so
  switching back to a hosted provider is a one-file change.

## Running it

```bash
ollama serve
ollama pull qwen3:8b

uv venv --python 3.12
uv pip install -r requirements.txt

./run 01-what-is-an-agent/ex01_llm_vs_agent.py
```

`./run` is a small wrapper that invokes `./.venv/bin/python` from the repo root, so
exercises can be launched from anywhere.
Override the model with `LOCAL_LLM_MODEL` / `LOCAL_LLM_BASE_URL`.

---

## Layout

| File | What it demonstrates |
|---|---|
| `provider.py` | The only place the model/endpoint is configured |
| **01 — What Is an AI Agent** | |
| `ex01_llm_vs_agent.py` | A bare LLM call vs. LLM + tools + loop, side by side |
| `ex02_three_variants.py` | The same task written three ways |
| `ex03_travel_agent.py` | Three tools, model picks which to call |
| **02 — Explore Agentic Frameworks** | |
| `ex01_session.py` | The same two questions with and without a session |
| `ex02_middleware.py` | `@function_middleware` makes the framework's loop visible |
| `ex03_who_decides.py` | Three ways to orchestrate — see below |
| `upgrade_travel_agent.py` | Session + middleware + `Annotated` + no silent fallbacks + interactive loop |
| `lesson.md` (per lesson) | Full notes with the measured output behind every claim |
| `lesson-0N-quiz-and-answers.pdf` | Quiz with worked answers |

---

## Three ways to orchestrate (`ex03_who_decides.py`)

The same two-step task — fetch sales figures, then analyse them — written three ways,
with a `function_middleware` printing every tool call.

| Variant | Who decides the order | Interface between steps |
|---|---|---|
| **A** hard-coded pipeline | your code | Python variables — lossless |
| **B** agent-as-tool | the model | a single `task: str` |
| **C** plain tools | the model | real parameters with names and descriptions |

Run it and the difference shows up in the call trace, not in the prose.

---

## What I measured

### 1. Tool selection is driven by the `tools` schema, not by `instructions`

The course's own sample registers `check_destination_availability(destination: str)` and
then asks *"Which destinations do you have available?"* — a question that wants a **list**.

**The tool is never called.** The model reads the parameter shape, sees it can only check
one city at a time, and doesn't even try. No amount of `instructions` recovers that.

The practical consequence: constraints about *when* a tool applies and *where its input
comes from* belong in the tool's `description` and parameter descriptions — not in the
agent's `instructions`.

### 2. agent-as-tool + parallel tool calls = fabricated data

`as_tool()` collapses an agent into a tool with a single `task: str` parameter. When two
such tools have a data dependency, the model issues both **in the same turn** — so the
downstream one must fill its required `task` before the upstream one has returned:

```
→ retrieval_agent({'task': 'Fetch raw sales figures for the last quarter.'})
→ analysis_agent({'task': '...The actual figures are [Q3 $12.5M, Q2 $11.2M, Q1 $10.8M]'})
→ get_sales({'quarter': 'Q3 2023'})        ← retrieval only now goes to fetch
→ analyze(...)
```

`Q1 $10.8M` and `Q2 $11.2M` do not exist in the data. The model invented them, then
reported a confident trend. Exit code 0, no warning.

**`as_tool()` has no way to express "tool B depends on tool A's output."** Moving the
ordering hint from `instructions` into `description` did not fix it — it made it *more*
likely, by removing the "first… then…" cue. The fix is structural: real parameters
(variant C) or a hard-coded sequence (variant A).

### 3. A default value is worse than an error

```python
return f"NZD {rate.get(city, 200) * days}"   # unknown city → a plausible, invented price
```

Three stages, measured:

| Implementation | What the model told the user |
|---|---|
| `rate.get(city, 200)` | a confident **fake price** |
| `rate.get(city)` → `TypeError` | *"there was an issue… **try again later**"* — a data gap reported as an outage |
| guard clause returning the reason **and the available cities** | *"No cost data for Paris. However, I can provide estimates for Bali, Tokyo, Sydney…"* |

The framework **swallows exceptions** raised inside tools — the model only sees
`Function 'x' raised an exception`, never your message, and three in a row trip
`Function invocation limit reached`. So inside an agent's tools, an expected "not found"
is a `return`, not a `raise`.

### 4. `async def` without `await` is a no-op, not a background task

Dropping the `await` from `await call_next()` in a middleware does not run the tool
"in the background" — **it does not run it at all**. Calling an `async def` function only
builds a coroutine object; the only observable difference is a `RuntimeWarning` that is
easy to miss in a log. The middleware still prints its entry and exit, so everything looks
normal while the model receives an empty tool result.

### 5. State lives in the session, not in the agent

A brand-new `Agent` object handed a previously created session still remembers the
conversation. The agent is a stateless bundle of client + instructions + tools; the
session is the history. Which is why the session must outlive a single turn — and the
agent may as well.

Sessions are also in-memory only and grow without bound: every request resends the whole
history, so cost rises linearly until the context window is exceeded.

### 6. Three failures that Python and the framework both accept silently

| Written | Effect |
|---|---|
| `approval_mode="never required"` (space, not underscore) | accepted; the literal string is stored |
| `rate.get(city)` with no default | returns `None`; blows up later, in a message that names neither the key nor the dict |
| `Annotated[int, 0]` | metadata dropped — only a **string** becomes the parameter description |

None of them raise. The only reliable check is to print what the framework actually sends:

```python
print(json.dumps(my_tool.to_json_schema_spec(), ensure_ascii=False, indent=2))
```

---

## Stack

- `agent-framework-core` 1.26.0, `agent-framework-openai` 1.18.2
- Python 3.12
- Ollama, `qwen3:8b`

## License and attribution

This repo is MIT licensed — see [LICENSE](LICENSE).

The exercises and notes are my own, written against the course rather than copied from
it, **with one exception**: `get_destinations()` and its list of ten destinations, used by
the travel-agent exercises in both lessons, is taken verbatim from the course samples.

> Microsoft, [*AI Agents for Beginners*](https://github.com/microsoft/ai-agents-for-beginners)
> — MIT License, Copyright (c) Microsoft Corporation.

The notebook under `02-explore-agentic-frameworks` in the course that defines
`check_destination_availability()` is discussed in the notes above but not reproduced here.
