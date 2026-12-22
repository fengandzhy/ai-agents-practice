import asyncio
from typing import Annotated, Literal
from pydantic import BaseModel
from agent_framework import tool, function_middleware, FunctionInvocationContext
from provider import get_client, rule

CALLS: list[str] = []


class Rec(BaseModel):
    destination: str
    available: bool
    best_season: str
    estimated_budget_usd: int | None = None

class Recs(BaseModel):
    recommendations: list[Rec]
    note: str


@tool(approval_mode="never_require")
def get_details(destination:Annotated[str,"Destination city name, exactly as returned by get_destinations"]) -> str:
    """Get details of vacation destination"""
    fake = {
        "Barcelona": "available, sunny,3000", "Cairo": "available, light rain,4000",
        "Berlin": "available, clear,3500",
    }
    if destination not in fake:
        return (f"No data available for '{destination}'. "
                f"Cities with data: {', '.join(fake)}.")
    return f"{destination}: {fake[destination]}"

@tool(approval_mode="never_require")
def list_destinations() -> list[str]:
    """List available vacation destinations here """
    return ["Barcelona", "Cairo", "Berlin","Tokyo","New York City"]


@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    """打印框架执行的每一次应用"""
    CALLS.append(ctx.function.name)
    print(f"    -> {ctx.function.name}({dict(ctx.arguments)})", flush=True)
    await call_next()


async def main() -> None:
    client = get_client()

    """这就是一个创建agent, 然后执行agent 的步骤"""
    travel_agent = client.as_agent(
        name="travel_agent",
        instructions=("You are a helpful travel agent. Help users find their perfect "
                      "vacation destination based on their preferences. "
                      "Always use your tools for weather and cost — never answer "
                      "from your own knowledge."),
        tools=[get_details,list_destinations],
        middleware=[trace],
    )

    session = travel_agent.create_session()
    rule("这是另外一层调用")
    r = await travel_agent.run("Recommend 3 destinations for a culture lover, budget $2500.",
                    session=session,
                    options={"response_format": Recs})
    print("type:",type(r.value))

    for x in r.value.recommendations:
        print(x)

if __name__ == "__main__":
    asyncio.run(main())