import asyncio
from typing import Annotated, Literal
from pydantic import BaseModel
from agent_framework import tool, function_middleware, FunctionInvocationContext
from provider import get_client, rule

CALLS: list[str] = []
FACTS: dict[str, str] = {}

class Rec(BaseModel):
    destination: str
    available: bool
    best_season: str
    estimated_budget_usd: int

class Recs(BaseModel):
    recommendations: list[Rec]
    note: str

@tool(approval_mode="never_require")
def get_details(destination:Annotated[str,"City name only, no country. For example: Barcelona"]) -> str:
    """Get details for one vacation destination.

    Returns "<city>: available, <weather>, <budget>" when data exists.
    Returns a message starting with "No data available for ..." when the
    destination is not in the dataset.
    """
    fake = {
        "Barcelona": "available, sunny,3000", "Cairo": "available, light rain,4000",
        "Berlin": "available, clear,3500",
    }
    if destination not in fake:
        return (f"No data available for '{destination}'. "
                f"Cities with data: {', '.join(fake)}.")
    return f"{destination}: {fake[destination]}"

@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    """打印框架执行的每一次应用"""
    CALLS.append(ctx.function.name)
    print(f"    -> {ctx.function.name}({dict(ctx.arguments)})", flush=True)
    await call_next()
    # print(f"       <- {type(ctx.result).__name__}: {ctx.result!r}"[:200], flush=True)
    # print(f"       <- {[(c.type, c.text, c.result) for c in ctx.result]}"[:300], flush=True)
    if ctx.result and ctx.function.name == "get_details":
        txt = ctx.result[0].text
        if not txt.startswith("No data"):
            FACTS[ctx.arguments["destination"]] = txt

async def main() -> None:
    client = get_client()

    """这就是一个创建agent, 然后执行agent 的步骤"""
    travel_agent = client.as_agent(
        name="travel_agent",
        instructions=("You are a helpful travel agent. Help users find their perfect "
                      "vacation destination based on their preferences. "
                      "Always use your tools for weather and cost — never answer "
                      "from your own knowledge."),
        tools=[get_details],
        middleware=[trace],
    )

    session = travel_agent.create_session()
    rule("这是另外一层调用")
    r = await travel_agent.run("Recommend 3 destinations for a culture lover, budget $2500.",
                    session=session,
                    # options={"response_format": Recs}
                               )
    print("type:",type(r.value))
    print(r)
    print("FACTS:", FACTS)
    # for x in r.value.recommendations:
    #     print(x)

if __name__ == "__main__":
    asyncio.run(main())


