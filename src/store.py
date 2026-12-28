"""Product search and orders on top of the tables created by setup_db.py."""

import re
import sqlite3
from contextlib import closing

import setup_db
from reviews_api import get_product_rating, get_ratings_for_products

MAX_QUANTITY = 10
STOPWORDS = {"a", "an", "the", "for", "and", "or", "with", "of", "in", "some", "product", "products"}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(setup_db.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_database() -> None:
    """Create and seed the database on first run."""
    try:
        with closing(_connect()) as conn:
            if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
                return
    except sqlite3.OperationalError:
        pass  # No file, folder or table yet.
    setup_db.create_database()


def _terms(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", query.lower())
    # Drop a plural "s" so "oats" also finds "oat".
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOPWORDS]


def _hits(terms: list[str], text: str) -> int:
    # Match at word starts, so "nut" does not find "coconut".
    return sum(bool(re.search(rf"\b{t}", text.lower())) for t in terms)


def _match(products: list[dict], query: str) -> list[dict]:
    """Best tier of matches: name/category, then description, then any single word."""
    terms = _terms(query)
    if not terms:
        return products
    title = lambda p: f"{p['name']} {p['category']}"
    full = lambda p: f"{title(p)} {p['description']}"
    for text in (title, full):
        found = [p for p in products if _hits(terms, text(p)) == len(terms)]
        if found:
            return found
    found = [p for p in products if _hits(terms, full(p))]
    return sorted(found, key=lambda p: -_hits(terms, full(p)))


def search_products(
    query: str = "",
    max_price: float | None = None,
    min_rating: float | None = None,
    organic_only: bool = False,
    sort_by: str = "relevance",
    limit: int = 8,
) -> list[dict]:
    with closing(_connect()) as conn:
        products = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id")]

    if organic_only:
        products = [p for p in products if p["is_organic"]]
    if max_price is not None:
        products = [p for p in products if p["price"] <= max_price]

    ratings = {r["product_id"]: r for r in get_ratings_for_products([p["id"] for p in products])}
    for p in products:
        p["is_organic"] = bool(p["is_organic"])
        p["average_rating"] = ratings[p["id"]]["average_rating"]
        p["review_count"] = ratings[p["id"]]["review_count"]
    if min_rating is not None:
        products = [p for p in products if p["average_rating"] >= min_rating]

    products = _match(products, query)
    if sort_by == "price":
        products.sort(key=lambda p: p["price"])
    elif sort_by == "rating":
        products.sort(key=lambda p: -p["average_rating"])
    return products[:limit]


def get_product(product_id: int) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            return None
        reviews = conn.execute(
            "SELECT rating, reviewer_name, review_text FROM reviews WHERE product_id = ?",
            (product_id,),
        ).fetchall()
    product = dict(row) | get_product_rating(product_id)
    del product["product_id"]
    product["is_organic"] = bool(product["is_organic"])
    product["reviews"] = [dict(r) for r in reviews]
    return product


def place_order(product_id: int, quantity: int = 1) -> dict:
    """Save an order. Name and price always come from the database, never the LLM.

    The orders table has no quantity column, so each unit is one row.
    """
    if not 1 <= quantity <= MAX_QUANTITY:
        raise ValueError(f"Quantity must be between 1 and {MAX_QUANTITY}.")
    product = get_product(product_id)
    if product is None:
        raise ValueError(f"No product with id {product_id}.")
    with closing(_connect()) as conn, conn:
        order_ids = [
            conn.execute(
                "INSERT INTO orders (product_id, product_name, price) VALUES (?, ?, ?)",
                (product_id, product["name"], product["price"]),
            ).lastrowid
            for _ in range(quantity)
        ]
    return {
        "order_ids": order_ids,
        "product_name": product["name"],
        "quantity": quantity,
        "total": round(product["price"] * quantity, 2),
    }


def get_order(order_id: int) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT id, product_name, price, ordered_at FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
    return dict(row) if row else None


def delete_order(order_id: int) -> dict:
    """Permanently delete one order row and return what it held."""
    order = get_order(order_id)
    if order is None:
        raise ValueError(f"No order with id {order_id}.")
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
    return order


def list_orders(limit: int = 20) -> list[dict]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, product_name, price, ordered_at FROM orders ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]