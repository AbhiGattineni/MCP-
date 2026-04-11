import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
from mcp.client.stdio import get_default_environment
import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()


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

            query="NVDA"
            res = await session.call_tool(
                "get_stock_details",
                arguments={"ticker": query}
            )
            user_prompt = f"Query: {query}, Context {res.content}"
            SYSTEM_PROMPT=""" You are an expert in stocks, answer just the today's stock price"""
            answer = get_response_from_llm(user_prompt=user_prompt, system_prompt=SYSTEM_PROMPT, model="openai/gpt-oss-20b")
            print("Answer", answer)

if __name__ == "__main__":
    asyncio.run(main())