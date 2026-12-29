"""Independent, disjoint-postings check for a single VIII service reservation.

No native client bindings. A..G and participant-owned treasury are the liquid
accounts. Pending customer, compensation and collateral legs comprise escrow.
"""

INITIAL = (180, 40, 15, 15, 10, 20, 20)
OPEN = (180, 32, 15, 15, 10, 16, 16, 16)


def trace(actions, price=12, fee=6):
    if type(price) is not int or type(fee) is not int:
        raise TypeError("whole synthetic units only")
    if not (10 <= price <= 18 and 6 <= fee <= 10):
        raise ValueError("outside the charter")

    unreserved = list(OPEN)
    customer, pay, bond = 8, 9, 10
    journal = unreserved + [0, 0, 0]
    result = []
    provider = 2
    phase = "open"

    def post(src, dst, amount):
        if journal[src] < amount:
            raise ValueError("overdraft")
        journal[src] -= amount
        journal[dst] += amount

    for action in actions:
        if action == "reserve" and phase == "open":
            if journal[7] - fee - 3 < 4:
                raise ValueError("reserve floor")
            post(0, customer, price)
            post(7, 4, 1)  # E earns the *original* premium immediately
            post(7, pay, fee + 2)
            post(provider, bond, 2)
            phase = "reserved"
        elif action == "transfer" and phase == "reserved" and provider == 2:
            post(bond, provider, 2)
            provider = 3
            post(provider, bond, 2)
        elif action in ("cancel", "expire") and phase == "reserved":
            post(customer, 0, price)
            post(pay, 7, fee + 2)
            post(bond, provider, 2)
            phase = "closed"
        elif action == "deliver" and phase == "reserved":
            phase = "delivered"
        elif action == "settle" and phase == "delivered":
            post(customer, 7, price)
            post(pay, provider, fee)
            post(pay, 5, 1)
            post(pay, 6, 1)
            post(bond, provider, 2)
            phase = "closed"
        elif action not in ("refuse", "late", "interrupt", "failed"):
            raise ValueError(f"inapplicable {action} during {phase}")
        if sum(journal) != 300 or min(journal) < 0:
            raise ValueError("supply")
        result.append([journal[:8], sum(journal[8:])])
    return result
