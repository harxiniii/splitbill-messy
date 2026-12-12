from app.ledger import net_balances
from app.models import transfer_payload


def _money(paise: int) -> str:
    whole, cents = divmod(paise, 100)
    return f"{whole}.{cents:02d}"


def _walk(balances: dict[str, int], group: list[str], owing: bool) -> list[tuple[int, str]]:
    rows = []
    for name in group:
        amount = balances.get(name, 0)
        if owing and amount < 0:
            rows.append((-amount, name))
        if not owing and amount > 0:
            rows.append((amount, name))
    return rows


def settle(expenses, members):
    balances = net_balances(expenses)
    debtors = _walk(balances, members, owing=True)
    creditors = _walk(balances, members, owing=False)
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        owed, debtor = debtors[i]
        due, creditor = creditors[j]
        paid = min(owed, due)
        if paid == 0:
            break
        transfers.append(transfer_payload(debtor, creditor, _money(paid)))
        owed -= paid
        due -= paid
        debtors[i] = (owed, debtor)
        creditors[j] = (due, creditor)
        if owed == 0:
            i += 1
        if due == 0:
            j += 1
    return transfers
