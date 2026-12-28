"""Tests use a temporary database and a scripted model, so no Groq key is needed."""

import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.types import Command
from streamlit.testing.v1 import AppTest

import agent
import mcp_client
import mcp_server
import reviews_api
import setup_db
import store

APP = str(Path(__file__).parents[1] / "src" / "app.py")
CONFIG = {"configurable": {"thread_id": "t"}}


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name, id="1", **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": id}])


def scripted(*messages):
    return ScriptedModel(messages=iter(messages))


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "resources" / "store.db")
    monkeypatch.setattr(setup_db, "DB_PATH", path)
    monkeypatch.setattr(reviews_api, "DB_PATH", path)
    store.ensure_database()


@pytest.fixture(scope="session")
def server_url():
    """The real MCP server on a free port. It shares the temporary database."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(mcp_server.mcp.streamable_http_app(), port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started:
        assert time.time() < deadline, "MCP server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def tools(server_url, monkeypatch):
    monkeypatch.setattr(mcp_client, "URL", server_url)
    return {tool.name: tool for tool in mcp_client.get_store_tools()}


def names(**kwargs):
    return [p["name"] for p in store.search_products(**kwargs)]


def test_search_filters_and_sorting():
    found = store.search_products("honey", max_price=20, min_rating=4.5, organic_only=True)
    assert {p["id"] for p in found} == {1, 5, 7}
    assert names(query="honey", sort_by="price")[0] == "Clover Honey"
    assert names(query="honey", sort_by="rating")[0] == "Organic Manuka Honey"


def test_search_word_matching():
    assert set(names(query="oats")) == {"Rolled Oats", "Steel-Cut Oats", "Oat Milk"}
    assert "Coconut Oil" not in names(query="nuts")
    assert names(query="omega-3")
    assert names(query="laptop") == []
    assert names(query="'; DROP TABLE products; --") == []


def test_order_uses_database_price_and_one_row_per_unit():
    assert store.place_order(1, 2)["total"] == 29.98
    assert [o["price"] for o in store.list_orders()] == [14.99, 14.99]


@pytest.mark.parametrize("product_id,quantity", [(999, 1), (1, 0), (1, -1), (1, 11)])
def test_invalid_orders_are_refused(product_id, quantity):
    with pytest.raises(ValueError):
        store.place_order(product_id, quantity)
    assert store.list_orders() == []


def test_existing_orders_survive_restart():
    store.place_order(1)
    store.ensure_database()
    assert len(store.list_orders()) == 1


@pytest.mark.parametrize("decision,orders", [("approve", 1), ("reject", 0)])
def test_agent_orders_only_after_approval(tools, decision, orders):
    a = agent.build_agent(
        scripted(call("search_products", query="honey"), call("place_order", "2", product_id=1), AIMessage("Done")),
        tools.values(),
    )
    a.invoke({"messages": [("user", "buy raw honey")]}, CONFIG)
    assert a.get_state(CONFIG).interrupts
    assert store.list_orders() == []
    a.invoke(Command(resume={"decisions": [{"type": decision}]}), CONFIG)
    assert len(store.list_orders()) == orders


def test_groq_model_id():
    assert agent.build_model("test").model_name == "openai/gpt-oss-120b"


@pytest.mark.parametrize("button,orders", [("Place order", 2), ("Cancel", 0)])
def test_ui_order_flow(tools, monkeypatch, button, orders):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    model = scripted(
        AIMessage("", tool_calls=[
            {"name": "place_order", "args": {"product_id": 1}, "id": "1"},
            {"name": "place_order", "args": {"product_id": 9}, "id": "2"},
        ]),
        AIMessage("All done"),
    )
    monkeypatch.setattr(agent, "build_model", lambda key: model)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("buy honey and olive oil").run()
    assert not app.exception
    assert "Total: $31.98" in [t.value for t in app.text]
    assert app.chat_input[0].disabled
    assert store.list_orders() == []
    next(b for b in app.button if b.label == button).click().run()
    assert not app.exception
    assert len(store.list_orders()) == orders
    assert "All done" in [m.value for m in app.markdown]
    assert not app.chat_input[0].disabled


def test_mcp_tools(tools):
    assert set(tools) == {"search_products", "get_product_details", "place_order", "delete_order", "list_orders"}
    found = json.loads(tools["search_products"].invoke({"query": "honey", "max_price": 10}))
    assert [p["name"] for p in found] == ["Clover Honey"]
    assert json.loads(tools["get_product_details"].invoke({"product_id": 1}))["reviews"]
    assert tools["list_orders"].invoke({}) == "No orders yet."
    assert "Order not placed" in tools["place_order"].invoke({"product_id": 1, "quantity": 99})
    assert "rror" in tools["place_order"].invoke({"product_id": "honey"})
    assert store.list_orders() == []


def test_mcp_server_refuses_other_host_names(server_url):
    # Stops a web page from reaching the local server through its own domain name.
    reply = httpx.post(server_url, json={}, headers={"Host": "evil.example"})
    assert reply.status_code == 421


def test_server_stopping_mid_chat_gives_the_model_a_message(tools, monkeypatch):
    def fail(coroutine):
        coroutine.close()
        raise ConnectionError

    monkeypatch.setattr(mcp_client, "_run", fail)
    answer = tools["search_products"].invoke({"query": "honey"})
    assert "did not answer" in answer and answer.endswith("Recent orders.")


def test_ui_explains_when_server_is_down(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(mcp_client, "URL", "http://127.0.0.1:9/mcp")
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    assert "store server is not running" in app.error[0].value


def test_delete_order_removes_only_that_row(tools):
    store.place_order(1, 3)
    assert tools["delete_order"].invoke({"order_id": 2}).startswith("Deleted")
    assert [o["id"] for o in store.list_orders()] == [3, 1]
    assert "Nothing deleted" in tools["delete_order"].invoke({"order_id": 2})
    assert len(store.list_orders()) == 2


@pytest.mark.parametrize("button,left", [("Delete", [1]), ("Keep", [2, 1])])
def test_ui_delete_flow(tools, monkeypatch, button, left):
    store.place_order(1, 2)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    model = scripted(call("delete_order", order_id=2), AIMessage("All done"))
    monkeypatch.setattr(agent, "build_model", lambda key: model)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("delete order 2").run()
    assert not app.exception
    assert "Delete from your orders?" in [s.value for s in app.subheader]
    assert len(store.list_orders()) == 2
    next(b for b in app.button if b.label == button).click().run()
    assert not app.exception
    assert [o["id"] for o in store.list_orders()] == left


def test_ui_cannot_confirm_deleting_a_missing_order(tools, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    model = scripted(call("delete_order", order_id=99), AIMessage("All done"))
    monkeypatch.setattr(agent, "build_model", lambda key: model)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("delete order 99").run()
    assert next(b for b in app.button if b.label == "Delete").disabled
    assert "no order #99" in app.warning[0].value
