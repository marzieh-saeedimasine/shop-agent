"""Gets the store tools from the MCP server as LangChain tools."""

import asyncio
import os
import threading

from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient

URL = os.getenv("MCP_URL") or f"http://127.0.0.1:{os.getenv('MCP_PORT', '8765')}/mcp"

# MCP is async and Streamlit is not, so MCP calls run on their own background loop.
_loop = asyncio.new_event_loop()
threading.Thread(target=_loop.run_forever, daemon=True).start()


def _run(coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, _loop).result()


class StoreServerError(Exception):
    """The MCP server could not be reached."""


def _sync_tool(tool: BaseTool) -> StructuredTool:
    def call(**kwargs) -> str:
        try:
            content = _run(tool.ainvoke(kwargs))
        except Exception as e:
            # Answer the model instead of raising, so the chat can continue.
            return (
                f"The store server did not answer ({type(e).__name__}). Tell the user. If this "
                "was an order or a deletion, it may or may not have happened: ask them to check "
                "Recent orders."
            )
        if isinstance(content, str):
            return content
        return "\n".join(block["text"] for block in content if block.get("type") == "text")

    return StructuredTool.from_function(
        func=call, name=tool.name, description=tool.description, args_schema=tool.args_schema
    )


def get_store_tools() -> list[StructuredTool]:
    client = MultiServerMCPClient({"store": {"transport": "streamable_http", "url": URL}})
    try:
        tools = _run(client.get_tools())
    except Exception as e:
        raise StoreServerError(f"No MCP server at {URL}") from e
    return [_sync_tool(tool) for tool in tools]
