import asyncio
import sys
from pathlib import Path
from typing import Annotated

from agent_framework import FunctionInvocationContext, function_middleware, tool

sys.path.append(str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule

Q_FULL = "Get last quarter's sales figures and tell me the trend."
Q_RAW = "Just give me the raw Q3 2023 numbers, no analysis."

CALLS: list[str] = []

@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    """打印框架执行的每一次应用"""
    CALLS.append(ctx.function.name)
    print(f"    -> {ctx.function.name}({dict(ctx.arguments)})", flush=True)
    await call_next()

SALES = "North America 12.5M, Europe 8.2M, Asia-Pacific 6.8M"

@tool(approval_mode="never_require")
def get_sales(quarter:Annotated[str, "Quarter, e.g. 'Q3 2023'"]) -> str:
    """Fetch raw sales figures for a quarter from the database.
        Use this FIRST whenever the user asks about sales numbers."""
    return f"{quarter}: {SALES}"

@tool(approval_mode="never_require")
def analyze(
    figures: Annotated[str, "The raw figures to analyse, exactly as returned by get_sales"],
    question: Annotated[str, "What the user wants to know, e.g. 'the trend'"],
) -> str:
    """Analyse sales figures you already retrieved and compute the trend.
        Do NOT use this before calling get_sales."""
    return f"[analysed '{figures}' for {question}] NA leads with 45.5% share; APAC smallest."

# ───────────────────────── 变体 A:写死的 pipeline ─────────────────────────

async def variant_a(client,question: str) -> None:
    """原题的两行代码。两个 agent,但顺序是程序员写死的。"""
    retrieval = client.as_agent(
        name="retrieval_agent",
        instructions = "You retrieve raw sales figures. Reply with the figures only.",
        tools=[get_sales],
        middleware=[trace],
    )

    analysis = client.as_agent(
        name="analysis_agent",
        instructions="You analyse numbers and state one trend in one sentence.",
        tools=[analyze],
        middleware=[trace],
    )

    data = await retrieval.run(question)
    result = await analysis.run(f"Analyze: {data}")

    print("A:", str(result)[:180])
    print("\n   注意:无论用户问什么,analysis 都会跑。顺序是写死的。")



async def variant_b(client,question: str) -> None:
    """把 agent 包成工具,让 router 决定调谁。注意 as_tool 的两个坑。"""
    retrieval = client.as_agent(
        name="retrieval_agent",
        instructions="You retrieve raw sales figures. Reply with the figures only.",
        tools=[get_sales],
        middleware=[trace],
    )

    analysis = client.as_agent(
        name="analysis_agent",
        instructions="You analyse numbers and state one trend in one sentence.",
        tools=[analyze],
        middleware=[trace],
    )

    router = client.as_agent(
        name="router_agent",
        # 坑 2:必须在这里教它怎么交接数据,否则它会发明一个 data 参数然后死循环
        instructions=(
            "You coordinate specialists. First call retrieval_agent to get data, "
            "then pass that data INSIDE the task string to analysis_agent. Be brief."
        ),
        tools=[
            # 坑 1:description 默认取 agent.description(不是 instructions),不写就是空的
            retrieval.as_tool(description="Fetch raw sales figures. Call this FIRST."),
            analysis.as_tool(description="Analyse figures. Put the figures INSIDE the task string."),
        ],
        middleware=[trace],
    )

    print("B:", str(await router.run(question))[:180])

# ───────────────────────── 变体 C:普通工具(推荐) ─────────────────────────

async def variant_c(client,question: str) -> None:
    """同样让 LLM 决定顺序,但工具就是普通函数 —— 参数不受限。"""
    sales = client.as_agent(
        name = "sales_agent",
        instructions = "You answer the sales questions or analyse data using your tools.",
        tools=[get_sales,analyze],
        middleware=[trace],
    )

    print("C:", str(await sales.run(question))[:180])

# ───────────────────────── 主程序 ─────────────────────────

async def run_one(label: str, fn, client, question: str) -> None:
    CALLS.clear()
    print(f"\nQ: {question}")
    await fn(client, question)
    print("调用序列:", CALLS or "(无)")


async def main() -> None:
    client = get_client()

    # rule("变体 A · 写死的 pipeline —— 顺序由【你】决定")
    # await run_one("A", variant_a, client, Q_FULL)

    # rule("变体 B · agent as tool —— 顺序由【LLM】决定,接口只有一个 task 字符串")
    # await run_one("B", variant_b, client, Q_FULL)

    rule("变体 C · 普通工具 —— 顺序由【LLM】决定,参数正常")
    await run_one("C", variant_c, client, Q_FULL)

if __name__ == "__main__":
    asyncio.run(main())



