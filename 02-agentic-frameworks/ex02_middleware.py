"""练习 2 —— 用 middleware 把"框架那一层"变成看得见的。

跑: ./run 02-agentic-frameworks/ex02_middleware.py

第 01 课结营考第 1 题你漏掉了框架这一方。
middleware 站的位置,就是框架在"解析 tool_call"和"执行函数"之间的那一格。
"""
import asyncio
import sys
import time
from pathlib import Path

from agent_framework import FunctionInvocationContext, function_middleware, tool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule

CALLS: list[str] = []


@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next) -> None:
    """每一次工具调用的前后都会经过这里。"""
    name = ctx.function.name
    args = dict(ctx.arguments)
    CALLS.append(name)
    print(f"   [框架] → 准备执行 {name}({args})", flush=True)

    t0 = time.perf_counter()
    await call_next()           # ← 注意:不带参数。真正执行工具的就是这一句
    ms = (time.perf_counter() - t0) * 1000

    print(f"   [框架] ← {name} 返回 {ctx.result}  ({ms:.1f} ms)", flush=True)


@tool(approval_mode="never_require")
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    fake = {"Bali": "31°C, sunny", "Tokyo": "8°C, light rain", "Auckland": "19°C, windy"}
    return fake.get(city, "22°C, partly cloudy")


async def main() -> None:
    agent = get_client().as_agent(
        name="TracedAgent",
        instructions="You are a weather assistant. Be brief.",
        tools=[get_weather],
        middleware=[trace],
    )
    session = agent.create_session()

    rule("第 1 轮 —— 会调用工具")
    print("Q: What's the weather in Bali?")
    print("A:", await agent.run("What's the weather in Bali?", session=session))

    rule("第 2 轮 —— 注意它还会不会调工具")
    q2 = "Is that warmer than Tokyo?"
    print("Q:", q2)
    print("A:", await agent.run(q2, session=session))

    rule("本次运行的全部工具调用")
    print(CALLS or "(一次都没调用)")
    print()
    print("注意第 2 轮:它查了 Tokyo,但【没有再查一次 Bali】——")
    print("Bali 的 31°C 是从对话历史里读走的,不是重新查的。")
    print()
    print("历史里的工具结果,模型会当成仍然有效的事实。")
    print("第 01 课说'工具在和模型的训练知识竞争';有了 session,又多了一个竞争者:对话历史。")
    print("时效性强的工具,docstring 里要写明: Always call this tool fresh.")


if __name__ == "__main__":
    asyncio.run(main())
