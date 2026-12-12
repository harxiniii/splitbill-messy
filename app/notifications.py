import os


def format_summary(group_name, transfers):
    currency = os.getenv("CURRENCY", "Rs")
    if not transfers:
        return group_name + " is settled"
    bits = [group_name]
    for transfer in transfers:
        line = transfer["from"] + " pays " + transfer["to"]
        bits.append(line + " " + currency + " " + transfer["amount"])
    return " | ".join(bits)
