import asyncio
import re
from typing import Annotated, Literal, Any
from pydantic import BaseModel
from agent_framework import tool, function_middleware, FunctionInvocationContext
from provider import get_client, rule

CALLS: list[str] = []
FACTS: dict[str, int] = {}

class Rec(BaseModel):
    destination: str
    available: bool
    estimated_budget_usd: int

class Recs(BaseModel):
    recommendations: list[Rec]
    note: str

@tool(approval_mode="never_require")
def search_destinations(max_budget: Annotated[int, "Maximum budget in USD"]) -> dict[str,Any]:
    """Find vacation destinations within a budget. Returns all matches, or says none exist."""
    destinations = {
        "Barcelona": (3000, "architecture, museums, festivals"),
        "Cairo": (3300, "ancient history, pyramids"),
        "Berlin": (3500, "modern art, nightlife, history"),
    }
    FACTS.update({
        city:cost
        for city,(cost,attractions) in destinations.items()
    })

    matches = {
        city: (cost,attractions)
        for city, (cost,attractions) in destinations.items()
        if cost <= max_budget
    }

    cheapest_city = min(
        destinations,
        key=lambda city: destinations[city][0]
    )

    cheapest_cost, cheapest_attractions = destinations[cheapest_city]

    return {
        "status": "success",
        "count": len(matches),
        "destinations": matches,
        "message": (
        f"Found {len(matches)} destinations within budget from {len(destinations)} cities"": "
        + ", ".join (
            f"{city}: ${cost}"
            for city, (cost,attractions) in matches.items()
        )
        if matches
        else (
                f"No destinations found within budget. "
                f"Searched {len(destinations)} cities. "
                f"The cheapest destination is {cheapest_city} "
                f"at ${cheapest_cost}. "
                f"Attractions: {cheapest_attractions}. "
                "Do not recommend any destination above the budget. "
                "Ask the user whether they want to raise their budget."
                f"Do not offer to search other cities. The dataset has only these {len(destinations)}."
            )
        )
    }

@function_middleware
async def trace(ctx: FunctionInvocationContext, call_next):
    """打印框架执行的每一次应用"""
    CALLS.append(ctx.function.name)
    print(f"    -> {ctx.function.name}({dict(ctx.arguments)})", flush=True)
    await call_next()
    # print(f"       <- {type(ctx.result).__name__}: {ctx.result!r}"[:200], flush=True)
    # print(f"       <- {[(c.type, c.text, c.result) for c in ctx.result]}"[:300], flush=True)
    # if ctx.result and ctx.function.name == "get_details":
    #     txt = ctx.result[0].text
    #     if not txt.startswith("No data"):
    #         FACTS[ctx.arguments["destination"]] = txt

async def main() -> None:
    client = get_client()

    """这就是一个创建agent, 然后执行agent 的步骤"""
    travel_agent = client.as_agent(
        name="travel_agent",
        instructions=("You are a helpful travel agent. Help users find their perfect "
                      "vacation destination based on their preferences. "
                      "Always use your tools for weather and cost — never answer "
                      "from your own knowledge."),
        tools=[search_destinations],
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
    text =  text = str(r) + " Also Lisbon at $2000."
    known = set(FACTS.values()) | {2500}
    for found in re.findall(r"\$(\d+(?:,\d{3})*)", text):
        amount = int(found.replace(",", ""))
        if amount not in known:
            print(f"⚠️ 输出里的 ${amount} 没有出处")

if __name__ == "__main__":
    asyncio.run(main())


