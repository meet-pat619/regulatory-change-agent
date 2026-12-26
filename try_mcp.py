"""A tiny MCP client: starts mcp_server.py, lists its tools and uses them. No model.

Needs P1 running. Run:  python try_mcp.py
"""

import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(
    command=sys.executable, args=[str(Path(__file__).resolve().parent / "mcp_server.py")])


async def main():
    async with Client(SERVER) as client:
        print("Tools the server offers:")
        for t in (await client.list_tools()).tools:
            print(f"  {t.name}({', '.join(t.input_schema['properties'])})")
            print(f"    {t.description}")

        print("\nCalling search_rules:")
        r = await client.call_tool("search_rules",
                                   {"query": "who does the chief compliance officer report to",
                                    "k": 3})
        if r.is_error:
            print(f"  {r.content[0].text}")
            return
        passages = r.structured_content["result"]
        for p in passages:
            print(f"  page {p['page']}: {' '.join(p['text'].split())[:90]}")

        print("\nCalling draft_ticket:")
        r = await client.call_tool("draft_ticket", {
            "amendment": "TEST ticket from try_mcp.py",
            "rule": f"{passages[0]['title']}, page {passages[0]['page']}",
            "quote": passages[0]["text"][:200],
            "reason": "Checking that a draft can be saved."})
        if r.is_error:
            print(f"  {r.content[0].text}")
            return
        t = r.structured_content
        print(f"  ticket {t['id']} saved with status '{t['status']}'")

        print("\nReading it back as a resource:")
        r = await client.read_resource(f"ticket://{t['id']}")
        print(f"  {r.contents[0].text[:120]}...")


if __name__ == "__main__":
    asyncio.run(main())