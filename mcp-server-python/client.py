import asyncio
import json
import re
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
from mcp.client.stdio import get_default_environment
import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

TICKER_PARSER_SYSTEM = """You extract a single US stock ticker symbol from the user message.
Output ONLY valid JSON (no markdown fences): {"ticker": "TSLA", "reason": null} when you are confident.
Use Yahoo Finance style symbols (e.g. TSLA, NVDA, BRK.B, ^GSPC).
If you cannot determine ONE clear ticker from the message: {"ticker": null, "reason": "brief explanation for the user"}."""


def parse_ticker_from_prompt(user_text: str) -> tuple[str | None, str | None]:
    """Map natural language to one ticker via LLM. Returns (ticker, None) or (None, user-facing reason)."""
    if not (user_text or "").strip():
        return None, "Empty prompt."
    if not os.getenv("GROQ_API_KEY"):
        return None, "GROQ_API_KEY is not set."
    try:
        raw = get_response_from_llm(
            user_prompt=user_text.strip(),
            system_prompt=TICKER_PARSER_SYSTEM,
            model="openai/gpt-oss-20b",
        )
    except Exception as exc:
        return None, f"Ticker parser request failed: {exc}"
    raw = (raw or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```\s*$", "", raw).strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{[^{}]*\}", raw, re.DOTALL)
        if not m:
            return None, f"Could not parse ticker JSON from model: {raw[:200]!r}"
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None, f"Could not parse ticker JSON from model: {raw[:200]!r}"
    ticker = data.get("ticker")
    reason = data.get("reason")
    if ticker is None or (isinstance(ticker, str) and not ticker.strip()):
        msg = reason if isinstance(reason, str) else None
        return None, msg or "Could not infer a ticker from your message."
    return str(ticker).strip().upper(), None


def get_response_from_llm(user_prompt, system_prompt,model):
    api_key = os.getenv("GROQ_API_KEY")
    groq_client = Groq(api_key = api_key)
    chat_completion = groq_client.chat.completions.create(
        messages=[
            {"role":"system", "content":system_prompt},
            {"role":"user", "content":user_prompt},
        ],
        model=model,
    )
    return chat_completion.choices[0].message.content


_PROJECT_ROOT = Path(__file__).resolve().parent
_server_env = dict(get_default_environment())
_server_env["FASTMCP_SHOW_SERVER_BANNER"] = "false"
_server_env.setdefault("FASTMCP_LOG_LEVEL", "WARNING")

server_params = StdioServerParameters(
    command="uv",
    args=["run", "mcp_server.py"],
    env=_server_env,
    cwd=str(_PROJECT_ROOT),
)

async def main():
    async with stdio_client(server_params) as (read_stream,write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            tools_response = await session.list_tools()
            names = [t.name for t in tools_response.tools]
            print("Available tools:", names)

            query = "stock price of tesla"
            ticker, ticker_err = parse_ticker_from_prompt(query)
            if ticker_err:
                print(ticker_err)
                return
            res = await session.call_tool(
                "get_stock_details",
                arguments={"ticker": ticker}
            )
            user_prompt = f"Query: {query}, Context {res.content}"
            SYSTEM_PROMPT=""" You are an expert in stocks, answer just the today's stock price"""
            answer = get_response_from_llm(user_prompt=user_prompt, system_prompt=SYSTEM_PROMPT, model="openai/gpt-oss-20b")
            print("Answer", answer)

if __name__ == "__main__":
    asyncio.run(main())