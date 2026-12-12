import re

AMOUNT_PATTERN = re.compile(r"^\d+\.\d{2}$")


def to_float(value):
    if isinstance(value, str):
        value = value.strip().replace("Rs", "").replace("₹", "")
    return float(value)


def round_rupees(value):
    return round(to_float(value), 2)


def parse_amount(value):
    if not isinstance(value, str) or not AMOUNT_PATTERN.fullmatch(value):
        raise ValueError("amount")
    rupees = int(value.split(".")[0])
    paise = int(value.split(".")[1])
    if rupees == 0 and paise == 0:
        raise ValueError("amount")
    return value, rupees


def as_money(value):
    return f"{int(value):.2f}"
