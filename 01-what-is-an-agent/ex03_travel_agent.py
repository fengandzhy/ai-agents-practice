import asyncio
import sys
from pathlib import Path
from agent_framework import tool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule

@tool(approval_mode="never_require")
def get_destinations() -> list[str]:
    """Get a list of popular vacation destinations"""
    return [
        "Barcelona", "Paris", "Berlin", "Tokyo", "Sydney",
        "New York City", "Cairo", "Cape Town", "Rio de Janeiro", "Bali",
    ]

@tool(approval_mode="never_require")
def get_weather(city: str) -> str:
    """Get weather for vocation destinations"""
    fake = {"Bali": "31°C, sunny", "Tokyo": "8°C, light rain",
            "Sydney": "26°C, clear", "Rio de Janeiro": "33°C, humid"}
    return f"{city}: {fake.get(city, '22°C, partly cloudy')}"


@tool(approval_mode="never_require")
def get_trip_cost(city: str, days: int) -> str:
    """Get trip costs for vocation destinations"""
    rate = {"Bali": 120, "Tokyo": 280, "Sydney": 240, "Rio de Janeiro": 150}
    return f"{city}, {days} days: about NZD {rate.get(city, 200) * days}"


async def test() -> None:
    client = get_client()

    agent = client.as_agent(
        name="TravelAgent",
        instructions=("You are a helpful travel agent. Help users find their perfect "
                      "vacation destination based on their preferences. "
                      "Always use your tools for weather and cost — never answer "
                      "from your own knowledge."),
        tools=[get_destinations,get_weather, get_trip_cost]
    )
    rule("普通调用")
    response = await agent.run(
        "I'm looking for a warm beach destination. What do you recommend?"
    )
    print(response)
    rule("流式输出")
    async for chunk in agent.run(
            "I would like a sunny destination, could you please tell me which city is the best one", stream=True
    ):
        print(chunk,end="", flush=True)

    rule("流式输出")
    async for chunk in agent.run(
            "I would like a cheap destination, could you please tell me which city is the best one", stream=True
    ):
        print(chunk, end="", flush=True)
    print()

if __name__ == "__main__":
    asyncio.run(test())




