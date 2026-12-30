"""Bounded observation of late orders. No participant state or keys required."""


class SettlementWindow:
    def __init__(self):
        self.last = None
        self.since = None
        self.complete = False

    def ready(self, jobs, ledger_us):
        book = tuple((job["id"], int(job["state"])) for job in jobs)
        self.complete = False
        if any(state not in (3, 4) for _, state in book):
            self.since = None
        elif book != self.last or self.since is None or ledger_us < self.since:
            self.since = ledger_us
        else:
            self.complete = ledger_us - self.since >= 30_000_000
        self.last = book
        return self.complete
