"""练习 1：LLM 和 Agent 的分界线在哪里

第 01 课的核心论点是这一句：

    "AI Agents are systems that let LLMs actually *do things* —
     by giving them tools and knowledge to act on the world,
     not just respond to prompts."

这个练习用同一个模型、同一个问题，跑两遍：
    A. 裸 LLM         —— 只能生成文本
    B. 给它一个工具   —— 能去读真实世界的状态

对比两边的输出，分界线会非常明显。
"""

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from agent_framework import tool

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule          # noqa: E402

QUESTION = "What is the exact current time in Auckland, New Zealand? Give the time."

# 记录工具是否被调用 —— 这是判断「agent 有没有真的在工作」最简单的办法
tool_calls: list[str] = []


# ─── 这就是一个「Sensor」：让 agent 能读取环境状态 ───────────────────
@tool(approval_mode="never_require")
def get_current_time(
    timezone: str = "Pacific/Auckland",
) -> str:
    """Get the current date and time for a given IANA timezone."""
    now = datetime.now(ZoneInfo(timezone))
    tool_calls.append(f"get_current_time(timezone={timezone!r})")
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


async def main() -> None:
    client = get_client()

    # ───────────────────────────────────────────────────────────────
    rule("A. 裸 LLM —— 没有任何工具")
    # ───────────────────────────────────────────────────────────────
    plain = client.as_agent(
        name="PlainLLM",
        instructions="You are a helpful assistant. Answer in one short sentence.",
        # 注意：没有 tools 参数
    )
    answer_a = str(await plain.run(QUESTION)).strip()
    print(answer_a[:500])
    print()
    print(f"→ 工具调用次数: {len(tool_calls)}")

    tool_calls.clear()

    # ───────────────────────────────────────────────────────────────
    rule("B. 同一个模型，给它一个工具")
    # ───────────────────────────────────────────────────────────────
    agent = client.as_agent(
        name="TimeAgent",
        instructions=(
            "You are a helpful assistant. "
            "Use the get_current_time tool when asked about the current time. "
            "Answer in one short sentence."
        ),
        tools=[get_current_time],          # ← 唯一的区别
    )
    answer_b = str(await agent.run(QUESTION)).strip()
    print(answer_b[:500])
    print()
    print(f"→ 工具调用次数: {len(tool_calls)}")
    for c in tool_calls:
        print(f"   {c}")

    # ───────────────────────────────────────────────────────────────
    rule("真实答案（Python 直接读系统时钟）")
    # ───────────────────────────────────────────────────────────────
    truth = datetime.now(ZoneInfo("Pacific/Auckland")).strftime("%Y-%m-%d %H:%M:%S %Z")
    print(truth)

    rule("结论")
    print("A 和 B 用的是同一个模型、同一个问题。")
    print("唯一的区别是 B 多了一行 tools=[...]。")
    print()
    print("这就是第 01 课说的那条线：")
    print("  LLM   = 生成文本")
    print("  Agent = LLM + 工具 + 一个让它反复调用工具的循环")


if __name__ == "__main__":
    asyncio.run(main())
