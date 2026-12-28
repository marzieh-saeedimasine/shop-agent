"""MCP server with the store's tools. Run with: uv run python src/mcp_server.py"""

import json
import os
from typing import Literal

from dotenv import load_dotenv

load_dotenv()  # Before the store modules, which read DB_PATH on import.

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

import store

READ_ONLY = ToolAnnotations(readOnlyHint=True)

# Host names clients may use. compose.yaml adds the container's name.
ALLOWED_HOSTS = ["127.0.0.1:*", "localhost:*"] + os.getenv("MCP_ALLOWED_HOSTS", "").split()

# 127.0.0.1 means only programs on this computer can connect. In Docker it is 0.0.0.0,
# and the container network keeps others out.
mcp = FastMCP(
    "store",
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8765")),
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=ALLOWED_HOSTS,
        allowed_origins=[f"http://{host}" for host in ALLOWED_HOSTS],
    ),
)


@mcp.tool(annotations=READ_ONLY)
def search_products(
    query: str = "",
    max_price: float | None = None,
    min_rating: float | None = None,
    organic_only: bool = False,
    sort_by: Literal["relevance", "price", "rating"] = "relevance",
) -> str:
    """Search the catalog. Returns up to 8 products with id, price and average rating.

    Args:
        query: Short keywords such as "honey" or "green tea". Empty means all products.
        max_price: Highest price in dollars.
        min_rating: Lowest average rating, 0 to 5.
        organic_only: Only return organic products.
        sort_by: "price" is cheapest first, "rating" is best rated first.
    """
    found = store.search_products(query, max_price, min_rating, organic_only, sort_by)
    return json.dumps(found) if found else "No products matched."


@mcp.tool(annotations=READ_ONLY)
def get_product_details(product_id: int) -> str:
    """Get one product with its description, rating and customer reviews."""
    product = store.get_product(product_id)
    return json.dumps(product) if product else f"No product with id {product_id}."


# The server saves or deletes an order at once. Asking the user first is the client's job: agent.py
# does it for our app, and destructiveHint tells other MCP clients that they should too.
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
def place_order(product_id: int, quantity: int = 1) -> str:
    """Order a product by id. Quantity is 1 to 10. The user must confirm before it runs."""
    try:
        return json.dumps(store.place_order(product_id, quantity))
    except ValueError as e:
        return f"Order not placed: {e}"


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
def delete_order(order_id: int) -> str:
    """Permanently delete one order row (one unit) by id. The user must confirm before it runs."""
    try:
        return "Deleted: " + json.dumps(store.delete_order(order_id))
    except ValueError as e:
        return f"Nothing deleted: {e}"


@mcp.tool(annotations=READ_ONLY)
def list_orders() -> str:
    """List the most recent orders, newest first. Each row is one unit."""
    orders = store.list_orders()
    return json.dumps(orders) if orders else "No orders yet."


if __name__ == "__main__":
    store.ensure_database()
    mcp.run(transport="streamable-http")
