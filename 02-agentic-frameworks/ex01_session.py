"""练习 1 —— Session 到底做了什么。

跑: ./run 02-agentic-frameworks/ex01_session.py

看点:同一个 agent、同一个模型、同样两句话,
      唯一差别是有没有传 session= ,结果完全不同。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider import get_client, rule

Q1 = "My name is Hongyuan and I live in Auckland."
Q2 = "What city did I say I live in?"


async def main() -> None:
    agent = get_client().as_agent(
        name="MemoryDemo",
        instructions="You are a helpful assistant. Answer in one short sentence.",
    )

    rule("① 不传 session —— 每次 run 都是全新的对话")
    print("Q1:", Q1)
    print("A1:", await agent.run(Q1))
    print("\nQ2:", Q2)
    print("A2:", await agent.run(Q2))

    rule("② 传同一个 session —— 框架替你把历史重发过去")
    session = agent.create_session()
    print("session_id:", session.session_id)
    print("\nQ1:", Q1)
    print("A1:", await agent.run(Q1, session=session))
    print("\nQ2:", Q2)
    print("A2:", await agent.run(Q2, session=session))

    rule("结论")
    print("Session 不是'记忆力',是框架替你维护的那个 messages 列表。")
    print("LLM 本身永远是无状态的 —— 它只是收到了更长的输入。")


if __name__ == "__main__":
    asyncio.run(main())
