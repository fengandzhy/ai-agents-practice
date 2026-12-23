"""把框架真正发给模型的 HTTP 请求体打出来。

    ./run 03-design-patterns/dump_request.py

对照两种情况:不传 response_format / 传 response_format。
用来回答「框架到底发了什么出去」——比读源码快。

原理:给 httpx2.AsyncClient.send 挂一个猴子补丁,把每个请求的 body 截下来。
这招跟 MAF 无关,任何走 HTTP 的 SDK 都能这么扒。
"""
import asyncio
import json
import sys
from pathlib import Path
from typing import Annotated, Literal

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx2 as httpx          # ⚠️ 这个 venv 里是 httpx2,不是 httpx
from pydantic import BaseModel
from agent_framework import tool

from provider import get_client, rule


class Rec(BaseModel):
    destination: str
    data_found: bool
    source: Literal["tool", "model_guess"]
    estimated_budget_usd: int | None = None


class Recs(BaseModel):
    recommendations: list[Rec]
    note: str


@tool(approval_mode="never_require")
def get_details(destination: Annotated[str, "City name only"]) -> str:
    """Get details for one vacation destination.

    Returns "<city>: available, <weather>, <budget>" when data exists.
    Returns a message starting with "No data available for ..." otherwise.
    """
    fake = {"Barcelona": "available, sunny, 3000"}
    if destination not in fake:
        return f"No data available for '{destination}'. Cities with data: {', '.join(fake)}."
    return f"{destination}: {fake[destination]}"


# ---- 猴子补丁:截下每一个请求体 ----
BODIES: list[dict] = []
_orig_send = httpx.AsyncClient.send


async def spy(self, request, **kwargs):
    try:
        BODIES.append(json.loads(request.content))
    except Exception:
        pass                      # 不是 JSON 的请求(比如健康检查)直接跳过
    return await _orig_send(self, request, **kwargs)


httpx.AsyncClient.send = spy


async def probe(label: str, run_kwargs: dict) -> None:
    BODIES.clear()
    agent = get_client(check=False).as_agent(
        name="probe",
        instructions="You are a travel agent.",
        tools=[get_details],
    )
    r = await agent.run("Recommend 1 destination for a culture lover.", **run_kwargs)

    body = BODIES[0]
    rule(label)
    print("请求体的顶层字段:", sorted(body))
    print("tools 里有几个工具:", len(body.get("tools", [])))
    print("tool_choice:", json.dumps(body.get("tool_choice")))
    print("response_format:", "✅ 在" if "response_format" in body else "❌ 不在")
    if "response_format" in body:
        print(json.dumps(body["response_format"], ensure_ascii=False, indent=2))

    print("\n--- 发出去的 messages ---")
    for m in body["messages"]:
        print(f"  role={m['role']:10} content={str(m.get('content'))[:90]!r}")

    print("\n--- 回程 ---")
    print("  模型吐的文本:", repr(str(r))[:300])
    print("  r.value 的类型:", type(r.value).__name__)


async def main() -> None:
    await probe("① 不传 response_format", {})
    await probe("② 传 response_format=Recs", {"options": {"response_format": Recs}})


if __name__ == "__main__":
    asyncio.run(main())
