from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_group, insert_group
from app.exceptions import swallow
from app.models import group_payload

router = APIRouter()


def _blank(value):
    return not isinstance(value, str) or not value.strip()


def _clean_people(people):
    if not isinstance(people, list) or len(people) == 0:
        raise ValueError("participants")
    cleaned = []
    for person in people:
        if _blank(person):
            raise ValueError("participant")
        if person in cleaned:
            raise ValueError("duplicate")
        cleaned.append(person)
    return cleaned


def _require_name(payload):
    if not isinstance(payload, dict):
        raise ValueError("body")
    name = payload.get("name")
    if _blank(name):
        raise ValueError("name")
    return name, _clean_people(payload.get("participants"))


@router.post("/groups")
@swallow
def post_group(payload: dict):
    name, participants = _require_name(payload)
    group_id = insert_group(name, participants)
    return JSONResponse(status_code=201, content=group_payload(group_id, name, participants))


@router.get("/groups/{group_id}")
@swallow
def read_group(group_id: int):
    group = get_group(group_id)
    if group is None:
        raise LookupError("missing")
    return JSONResponse(content=group)
