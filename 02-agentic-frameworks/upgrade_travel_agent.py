import asyncio
import sys
from pathlib import Path
from agent_framework import tool, function_middleware, FunctionInvocationContext
from typing import Annotated

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule

CALLS: list[str] = []

@tool(approval_mode="never_require")
def get_destinations() -> list[str]:
    """Get a list of popular vacation destinations"""
    return [
        "Barcelona", "Paris", "Berlin", "Tokyo", "Sydney",
        "New York City", "Cairo", "Cape Town", "Rio de Janeiro", "Bali",
    ]

@tool(approval_mode="never_require")
def get_destination_weather(city:Annotated[str, "Destination city name, exactly as returned by get_destinations"]) -> str:
    """Get the weather of vacation destinations when the user asks the weather of the vacation destinations"""
    fake = {
        "Barcelona": "31°C, sunny", "Paris": "8°C, light rain",
        "Berlin": "26°C, clear", "Tokyo": "33°C, humid",
        "Sydney": "21°C, clear", "New York City": "30°C, cloudy",
        "Cairo": "22°C, rainy", "Cape Town": "35°C, windy",
        "Rio de Janeiro": "22°C, rainy", "Bali": "35°C, windy",
    }
    if city not in fake:
        return (f"No weather report available for '{city}'. "  
                f"Cities with weather report: {', '.join(fake)}.")
    return f"{city}:{fake[city]}"

@tool(approval_mode="never_require")
def get_destination_cost(city:Annotated[str, "Destination city name, exactly as returned by get_destinations"],
                         days:Annotated[int, "Number of days of the trip, e.g. 5"]) -> str:
    """Get the TOTAL cost of a stay at a vacation destination."""
    rate = {"Bali": 220, "Tokyo": 280, "Sydney": 240, "Rio de Janeiro": 150,
            "Berlin":230,"New York City":250
            }
    if city not in rate:
        return (f"No cost data available for '{city}'. "  
                f"Cities with cost data: {', '.join(rate)}.")
    return f"{city},{days} days: about NZD {rate[city] * days}"

@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    """打印框架执行的每一次应用"""
    CALLS.append(ctx.function.name)
    print(f"    -> {ctx.function.name}({dict(ctx.arguments)})", flush=True)
    await call_next()


async def agent_run(travel_agent,session,prompt:str) -> None:
    print("C:", str(await travel_agent.run(prompt, session = session))[:180])


async def run_agent(label: str, fn, agent, session,prompt: str) -> None:
    CALLS.clear()
    print(f"\nQ: {prompt}")
    await fn(agent, session,prompt)
    print("调用序列:", CALLS or "(无)")

async def chat(agent, session) -> None:
    """一直问,直到用户说退出。"""
    print("输入问题开始对话,直接回车或输入 exit 退出。\n")
    while True:
        try:
            q = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):     # ← 坑 2
            print()
            break

        if q.lower() in ("", "exit", "quit"):
            break

        CALLS.clear()
        reply = await agent.run(q, session=session)
        print(f"\nAgent > {reply}")               # ← 坑 3:不截断
        print("调用序列:", CALLS or "(无)", "\n")

async def main() -> None:
    client = get_client()

    """这就是一个创建agent, 然后执行agent 的步骤"""
    travel_agent = client.as_agent(
        name="travel_agent",
        instructions=("You are a helpful travel agent. Help users find their perfect "
                      "vacation destination based on their preferences. "
                      "Always use your tools for weather and cost — never answer "
                      "from your own knowledge."),
        tools=[get_destinations, get_destination_weather, get_destination_cost],
        middleware=[trace],
    )

    session = travel_agent.create_session()
    rule("这是一个升级版的调用")
    await chat(travel_agent, session)


if __name__ == "__main__":
    asyncio.run(main())


