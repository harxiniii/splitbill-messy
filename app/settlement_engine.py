from app.currency_utils import as_money, parse_amount, round_rupees


def whole_shares(rupees, participants):
    base, leftover = divmod(rupees, len(participants))
    return [base + (1 if index < leftover else 0) for index in range(len(participants))]


def balances_for(expenses, members):
    balances = {member: 0 for member in members}
    for expense in expenses:
        try:
            _, rupees = parse_amount(expense["amount"])
        except ValueError:
            rupees = int(round_rupees(expense["amount"]))
        participants = expense["participants"] or list(members)
        shares = whole_shares(rupees, participants)
        balances[expense["payer"]] = balances.get(expense["payer"], 0) + rupees
        for person, share in zip(participants, shares, strict=True):
            balances[person] = balances.get(person, 0) - share
    return balances


def settle(expenses, members):
    balances = balances_for(expenses, members)
    debtors = [(-balances[name], name) for name in members if balances.get(name, 0) < 0]
    creditors = [(balances[name], name) for name in members if balances.get(name, 0) > 0]
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        owed, debtor = debtors[i]
        due, creditor = creditors[j]
        paid = min(owed, due)
        transfers.append({"from": debtor, "to": creditor, "amount": as_money(paid)})
        owed -= paid
        due -= paid
        debtors[i] = (owed, debtor)
        creditors[j] = (due, creditor)
        if owed == 0:
            i += 1
        if due == 0:
            j += 1
    return transfers
