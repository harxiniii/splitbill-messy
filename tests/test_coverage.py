import os
import runpy

import pytest
from fastapi.testclient import TestClient

from app.currency_utils import as_money, parse_amount, round_rupees, to_float
from app.exceptions import swallow
from app.main import create_app
from app.models import group_payload
from app.routes_expenses import _check_expense, _participants_of, _payer_of
from app.routes_groups import _clean_people, _require_name
from app.ledger import net_balances
from app.settlement_engine import settle


def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    return TestClient(create_app())


def test_helpers_and_empty_participants(tmp_path, monkeypatch):
    assert to_float("Rs 10.00") == 10.0
    assert round_rupees("10.00") == 10.0
    assert parse_amount("10.00") == ("10.00", 10)
    assert as_money(7) == "7.00"
    numeric = net_balances(
        [{"payer": "Asha", "amount": "100.00", "participants": ["Dev", "Rhea", "Asha"]}]
    )
    assert numeric["Dev"] == -3400
    assert group_payload(1, "Trip", ["Asha"])["id"] == 1
    client = make_client(tmp_path, monkeypatch)
    created = client.post(
        "/groups",
        json={"name": "Friday dinner", "participants": ["Dev", "Rhea", "Asha"]},
    )
    group_id = created.json()["id"]
    empty = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "Asha",
            "amount": "100.00",
            "description": "cab",
            "participants": [],
        },
    )
    assert empty.status_code == 201
    assert empty.json()["participants"] == ["Dev", "Rhea", "Asha"]
    settlement = client.get(f"/groups/{group_id}/settlement")
    assert settlement.json()["transfers"][0]["amount"] == "34.00"


def test_validation_branches():
    with pytest.raises(ValueError):
        _require_name("nope")
    with pytest.raises(ValueError):
        _clean_people([])
    with pytest.raises(ValueError):
        _clean_people(["Asha", "Asha"])
    with pytest.raises(ValueError):
        _check_expense("nope", ["Asha"])
    with pytest.raises(ValueError):
        _payer_of({"payer": "Asha"}, ["Dev"])
    with pytest.raises(ValueError):
        _participants_of({"participants": "Asha"}, ["Asha"])
    with pytest.raises(ValueError):
        _participants_of({"participants": ["Asha", "Asha"]}, ["Asha"])
    with pytest.raises(ValueError):
        parse_amount("0.00")


def test_error_paths(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    created = client.post("/groups", json={"name": "Trip", "participants": ["Asha", "Dev"]})
    group_id = created.json()["id"]
    bad_description = client.post(
        f"/groups/{group_id}/expenses",
        json={"payer": "Asha", "amount": "10.00", "description": 3, "participants": ["Asha"]},
    )
    blank_payer = client.post(
        f"/groups/{group_id}/expenses",
        json={"payer": "  ", "amount": "10.00", "description": "tea"},
    )
    missing_summary = client.get("/groups/999/summary")
    assert bad_description.status_code in (400, 422)
    assert blank_payer.status_code in (400, 422)
    assert missing_summary.status_code == 404

    @swallow
    def boom():
        raise RuntimeError("boom")

    crashed = boom()
    assert crashed.status_code == 500


def test_demo_module_main(monkeypatch, tmp_path):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "demo.db"))
    runpy.run_module("app.demo", run_name="__main__")
    assert settle([], ["Asha"]) == []


def test_ledger_and_zero_transfer_guards(monkeypatch):
    monkeypatch.setattr("app.ledger._shares", lambda *args, **kwargs: [0])
    with pytest.raises(RuntimeError):
        net_balances([{"payer": "Asha", "amount": "10.00", "participants": ["Asha"]}])
    monkeypatch.setattr(
        "app.settlement_engine.net_balances",
        lambda expenses: {"Dev": 0, "Asha": 0},
    )
    monkeypatch.setattr(
        "app.settlement_engine._walk",
        lambda balances, group, owing: [(0, "Dev")] if owing else [(0, "Asha")],
    )
    assert settle([], ["Dev", "Asha"]) == []
