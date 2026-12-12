from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.currency_utils import parse_amount
from app.db import get_group, insert_expense, list_expenses
from app.exceptions import swallow
from app.models import expense_payload
from app.notifications import format_summary
from app.settlement_engine import settle

router = APIRouter()


def _blank(value):
    return not isinstance(value, str) or not value.strip()


def _payer_of(payload, members):
    payer = payload.get("payer")
    if _blank(payer):
        raise ValueError("payer")
    if payer not in members:
        raise ValueError("payer")
    return payer


def _participants_of(payload, members):
    chosen = payload.get("participants")
    if chosen is None or chosen == []:
        return list(members)
    if not isinstance(chosen, list):
        raise ValueError("participants")
    cleaned = []
    for person in chosen:
        if _blank(person) or person not in members:
            raise ValueError("participant")
        if person in cleaned:
            raise ValueError("duplicate")
        cleaned.append(person)
    return cleaned


def _check_expense(payload, members):
    if not isinstance(payload, dict):
        raise ValueError("body")
    payer = _payer_of(payload, members)
    amount, _rupees = parse_amount(payload.get("amount"))
    description = payload.get("description") or ""
    if not isinstance(description, str):
        raise ValueError("description")
    return payer, amount, description, _participants_of(payload, members)


def _load_group(group_id):
    group = get_group(group_id)
    if group is None:
        raise LookupError("missing")
    return group


@router.post("/groups/{group_id}/expenses")
@swallow
def post_expense(group_id: int, payload: dict):
    group = _load_group(group_id)
    payer, amount, description, participants = _check_expense(payload, group["participants"])
    expense_id = insert_expense(group_id, payer, amount, description, participants)
    body = expense_payload(expense_id, payer, amount, description, participants)
    return JSONResponse(status_code=201, content=body)


@router.get("/groups/{group_id}/settlement")
@swallow
def read_settlement(group_id: int):
    group = _load_group(group_id)
    expenses = list_expenses(group_id)
    return JSONResponse(content={"transfers": settle(expenses, group["participants"])})


@router.get("/groups/{group_id}/summary")
@swallow
def read_summary(group_id: int):
    group = _load_group(group_id)
    transfers = settle(list_expenses(group_id), group["participants"])
    return JSONResponse(content={"summary": format_summary(group["name"], transfers)})
