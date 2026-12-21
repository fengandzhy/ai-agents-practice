"""本地模型连接 —— 练习用，自包含。

前置：
    ollama serve
    ollama pull qwen3:8b

运行练习：
    ./run 01-what-is-an-agent/ex01_llm_vs_agent.py

或者直接用 venv 里的解释器：
    ./.venv/bin/python <脚本>
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request

BASE_URL = os.environ.get("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("LOCAL_LLM_MODEL", "qwen3:8b")


def _check() -> None:
    url = BASE_URL.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:  # noqa: S310
            body = r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as exc:
        raise RuntimeError(f"连不上 {url}\n  {exc}\n  启动: ollama serve") from None
    if f'"{MODEL}"' not in body:
        raise RuntimeError(f"没有模型 {MODEL}\n  拉取: ollama pull {MODEL}")


def get_client(check: bool = True):
    """返回 Agent Framework 的 chat client，指向本地 Ollama。"""
    from agent_framework.openai import OpenAIChatCompletionClient

    if check:
        _check()
    return OpenAIChatCompletionClient(
        model=MODEL,
        base_url=BASE_URL,
        api_key="not-required",
    )


def rule(title: str = "") -> None:
    """打印一条分隔线，让练习输出好读。"""
    print()
    print("─" * 68)
    if title:
        print(title)
        print("─" * 68)
