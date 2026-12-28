"""Streamlit chat UI. Start src/mcp_server.py first, then: uv run streamlit run src/app.py"""

import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # Before the store modules, which read DB_PATH on import.

from langgraph.types import Command

import agent as shopping
import mcp_client
import store

CONFIG = {"configurable": {"thread_id": "chat"}, "recursion_limit": 25}

st.set_page_config(page_title="Shopping agent", page_icon="🛒")
store.ensure_database()


def run(payload) -> None:
    """Run the agent until it answers or pauses for an order confirmation."""
    try:
        with st.spinner("Thinking..."):
            st.session_state.agent.invoke(payload, CONFIG)
    except Exception as e:
        status = getattr(e, "status_code", None)
        if status == 401:
            message = "Groq rejected the API key. Check GROQ_API_KEY."
        elif status in (413, 429):
            message = "Groq rate limit reached. Wait a minute and try again, or start a new chat."
        else:
            message = f"Something went wrong: {e}"
        st.session_state.error = f"{message} Your recent orders are in the sidebar."
    st.rerun()


with st.sidebar:
    api_key = os.getenv("GROQ_API_KEY") or st.text_input(
        "Groq API key",
        type="password",
        help="Free key from console.groq.com/keys. Kept only for this browser session.",
    )
    if st.button("New chat", width="stretch"):
        st.session_state.pop("agent", None)
        st.session_state.pop("error", None)
    st.subheader("Recent orders")
    orders = store.list_orders()
    if not orders:
        st.caption("No orders yet.")
    for order in orders:
        st.text(f"#{order['id']}  {order['product_name']}  ${order['price']:.2f}")

st.title("🛒 Shopping agent")

if not api_key:
    st.info("Add your Groq API key in the sidebar, or set GROQ_API_KEY in a .env file.")
    st.stop()

if "agent" not in st.session_state or st.session_state.get("key") != api_key:
    try:
        tools = mcp_client.get_store_tools()
    except mcp_client.StoreServerError:
        st.error("The store server is not running. Start it in another terminal, then reload this page:")
        st.code("uv run python src/mcp_server.py", language="powershell")
        st.stop()
    st.session_state.agent = shopping.build_agent(shopping.build_model(api_key), tools)
    st.session_state.key = api_key

state = st.session_state.agent.get_state(CONFIG)
messages = state.values.get("messages", [])

if not messages:
    st.caption('Try: "Find an organic honey under $20 with great reviews"')

for message in messages:
    # Tool calls and tool results stay hidden.
    if message.type in ("human", "ai") and message.text:
        with st.chat_message("user" if message.type == "human" else "assistant"):
            st.markdown(message.text.replace("$", r"\$"))  # "$" would start LaTeX.

if error := st.session_state.pop("error", None):
    st.error(error)

if state.interrupts:
    requests = state.interrupts[0].value["action_requests"]
    deleting = [r["args"].get("order_id") for r in requests if r["name"] == "delete_order"]
    placing = [r["args"] for r in requests if r["name"] == "place_order"]
    total, valid = 0.0, True
    with st.container(border=True):
        if placing:
            st.subheader("Confirm your order")
            for args in placing:
                quantity = args.get("quantity", 1)
                product = store.get_product(args.get("product_id"))
                if product is None or not 1 <= quantity <= store.MAX_QUANTITY:
                    valid = False
                    st.warning("The agent asked for an invalid product or quantity.")
                    continue
                total += product["price"] * quantity
                st.text(f"{quantity} x {product['name']} at ${product['price']:.2f}")
            st.text(f"Total: ${total:.2f}")
        if deleting:
            st.subheader("Delete from your orders?")
            for order_id in deleting:
                order = store.get_order(order_id)
                if order is None:
                    valid = False
                    st.warning(f"There is no order #{order_id}.")
                    continue
                st.text(f"#{order['id']}  {order['product_name']}  ${order['price']:.2f}")
            st.caption("This cannot be undone.")
        if placing and deleting:
            yes, no = "Confirm all", "Cancel"
        elif deleting:
            yes, no = "Delete", "Keep"
        else:
            yes, no = "Place order", "Cancel"
        confirm, cancel = st.columns(2)
        decision = None
        if confirm.button(yes, type="primary", disabled=not valid, width="stretch"):
            decision = {"type": "approve"}
        if cancel.button(no, width="stretch"):
            decision = {"type": "reject"}
    if decision:
        run(Command(resume={"decisions": [decision] * len(requests)}))

if prompt := st.chat_input("What are you looking for?", disabled=bool(state.interrupts)):
    with st.chat_message("user"):
        st.markdown(prompt.replace("$", r"\$"))
    run({"messages": [{"role": "user", "content": prompt}]})