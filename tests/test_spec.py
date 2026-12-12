import os

from fastapi.testclient import TestClient

from app.config import currency_label, database_path
from app.demo import main as demo_main
from app.main import create_app
from app.models import transfer_payload
from app.notifications import format_summary
from app.settlement_engine import settle


def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    return TestClient(create_app())


def create_dinner_group(client):
    created = client.post(
        "/groups",
        json={"name": "Friday dinner", "participants": ["Dev", "Rhea", "Asha"]},
    )
    assert created.status_code == 201
    return created.json()["id"]


def test_dinner_settlement_uses_whole_rupees(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    group_id = create_dinner_group(client)
    expense = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "Asha",
            "amount": "100.00",
            "description": "dinner",
            "participants": ["Dev", "Rhea", "Asha"],
        },
    )
    assert expense.status_code == 201
    settlement = client.get(f"/groups/{group_id}/settlement")
    assert settlement.status_code == 200
    assert settlement.json() == {
        "transfers": [
            {"from": "Dev", "to": "Asha", "amount": "34.00"},
            {"from": "Rhea", "to": "Asha", "amount": "33.00"},
        ]
    }


def test_omitted_participants_split_the_whole_group(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    group_id = create_dinner_group(client)
    expense = client.post(
        f"/groups/{group_id}/expenses",
        json={"payer": "Asha", "amount": "100.00", "description": "cab"},
    )
    assert expense.status_code == 201
    assert expense.json()["participants"] == ["Dev", "Rhea", "Asha"]
    settlement = client.get(f"/groups/{group_id}/settlement")
    assert settlement.json()["transfers"] == [
        {"from": "Dev", "to": "Asha", "amount": "34.00"},
        {"from": "Rhea", "to": "Asha", "amount": "33.00"},
    ]


def test_unknown_person_is_rejected(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    group_id = create_dinner_group(client)
    unknown_payer = client.post(
        f"/groups/{group_id}/expenses",
        json={"payer": "Zed", "amount": "10.00", "description": "tea"},
    )
    unknown_participant = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "Asha",
            "amount": "10.00",
            "description": "tea",
            "participants": ["Zed"],
        },
    )
    assert unknown_payer.status_code in (400, 422)
    assert unknown_participant.status_code in (400, 422)


def test_blank_names_are_rejected(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    blank_group = client.post("/groups", json={"name": "   ", "participants": ["Asha"]})
    blank_participant = client.post("/groups", json={"name": "Ok", "participants": [""]})
    assert blank_group.status_code in (400, 422)
    assert blank_participant.status_code in (400, 422)


def test_missing_group_is_404(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    missing_get = client.get("/groups/999")
    missing_settlement = client.get("/groups/999/settlement")
    missing_expense = client.post(
        "/groups/999/expenses",
        json={"payer": "Asha", "amount": "10.00", "description": "tea"},
    )
    assert missing_get.status_code == 404
    assert missing_settlement.status_code == 404
    assert missing_expense.status_code == 404


def test_apostrophe_name_is_stored(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    created = client.post(
        "/groups",
        json={"name": "O'Brien dinner", "participants": ["O'Brien", "Asha"]},
    )
    assert created.status_code == 201
    assert created.json()["participants"] == ["O'Brien", "Asha"]
    group_id = created.json()["id"]
    fetched = client.get(f"/groups/{group_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "O'Brien dinner"
    assert fetched.json()["participants"] == ["O'Brien", "Asha"]
    expense = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "O'Brien",
            "amount": "20.00",
            "description": "tea",
            "participants": ["O'Brien", "Asha"],
        },
    )
    assert expense.status_code == 201
    assert expense.json()["payer"] == "O'Brien"


def test_self_pay_creates_no_transfer(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    created = client.post("/groups", json={"name": "Solo", "participants": ["Asha", "Dev"]})
    group_id = created.json()["id"]
    expense = client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "Asha",
            "amount": "40.00",
            "description": "coffee",
            "participants": ["Asha"],
        },
    )
    assert expense.status_code == 201
    settlement = client.get(f"/groups/{group_id}/settlement")
    assert settlement.status_code == 200
    assert settlement.json() == {"transfers": []}


def test_bad_amount_is_refused(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    group_id = create_dinner_group(client)
    for amount in ("nope", "", "10.999", 100, "0.00"):
        response = client.post(
            f"/groups/{group_id}/expenses",
            json={"payer": "Asha", "amount": amount, "description": "x", "participants": ["Asha"]},
        )
        assert response.status_code in (400, 422)
        assert response.status_code != 500


def test_summary_and_helpers(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    group_id = create_dinner_group(client)
    client.post(
        f"/groups/{group_id}/expenses",
        json={
            "payer": "Asha",
            "amount": "100.00",
            "description": "dinner",
            "participants": ["Dev", "Rhea", "Asha"],
        },
    )
    summary = client.get(f"/groups/{group_id}/summary")
    assert summary.status_code == 200
    assert "Dev pays Asha" in summary.json()["summary"]
    assert transfer_payload("Dev", "Asha", "34.00")["amount"] == "34.00"
    assert format_summary("Friday dinner", []) == "Friday dinner is settled"
    assert database_path()
    assert currency_label()
    demo_main()
    assert settle([], ["Asha"]) == []
