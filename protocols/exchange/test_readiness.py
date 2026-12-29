import unittest
from urllib.error import HTTPError, URLError

from readiness import caught_up


class Readiness(unittest.TestCase):
    def setUp(self):
        self.seats = [dict(chain_id=4, epoch="4", ledger_version="107") for _ in range(7)]
        self.read = self.seats.__getitem__

    def test_reconnect_rechecks_every_seat(self):
        def unavailable(i):
            if i == 6:
                raise URLError(ConnectionRefusedError())
            return self.read(i)

        self.assertFalse(caught_up(unavailable, 100))
        self.seats[0]["ledger_version"] = "106"
        self.assertFalse(caught_up(self.read, 100))
        self.seats[0]["ledger_version"] = "107"
        self.assertTrue(caught_up(self.read, 100))

    def test_late_epoch(self):
        self.seats[-1]["epoch"] = "3"
        self.assertFalse(caught_up(self.read, 100))

    def test_wrong_network_or_invalid_view(self):
        self.seats[-1]["chain_id"] = 1
        with self.assertRaises(ValueError):
            caught_up(self.read, 100)
        self.seats[-1] = {}
        with self.assertRaises(KeyError):
            caught_up(self.read, 100)

    def test_terminal_error(self):
        forbidden = HTTPError("local", 403, "denied", {}, None)
        self.addCleanup(forbidden.close)
        for error in (forbidden, RuntimeError("exit")):

            def failure(i):
                raise error

            with self.assertRaises(type(error)):
                caught_up(failure, 100)


if __name__ == "__main__":
    unittest.main()
