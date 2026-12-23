import asyncio
from typing import Annotated, Literal
from pydantic import BaseModel
from agent_framework import tool, function_middleware, FunctionInvocationContext
from provider import get_client, rule

CALLS: list[str] = []


class Rec(BaseModel):
    destination: str
    data_found: bool
    source: Literal["tool", "model_guess"]
    available: bool | None = None
    best_season: str | None = None
    estimated_budget_usd: int | None = None

class Recs(BaseModel):
    recommendations: list[Rec]
    note: str


@tool(approval_mode="never_require")
def get_details(destination:Annotated[str,"Destination city name, exactly as returned by get_destinations"]) -> str:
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
        tools=[get_details,list_destinations],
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
    # for x in r.value.recommendations:
    #     print(x)

if __name__ == "__main__":
    asyncio.run(main())