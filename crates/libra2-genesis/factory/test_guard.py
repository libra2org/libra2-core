from guarded import *
from wire import SigningKey, sign
from sheet import FIXTURE
import copy

key = SigningKey.generate()


def member(i):
    return dict(
        root=i,
        work=key.verify_key.encode().hex(),
        generation=0,
        status="active",
        until=512,
        sales=0,
        spent=0,
        calls=0,
    )


def main():
    goal = dict(task=FIXTURE, budget=3, ttl_us=23_000_000, deadline_ms=30000, job=1)
    book = dict(
        members=[member(0), member(1)],
        rev=1,
        paid=[],
        consumed=[],
        active=None,
        deployment="lab",
        cash=[300, 0],
    )
    k = digest("task", FIXTURE)
    rid = digest("request", ["lab", 0, 1, k, 1])
    q = ["lab", SERVICE, rid, 0, 1, 0, k, 2, 1, 3, 100, 1]

    def check(q, b=book):
        return mandate(
            "lab",
            b,
            0,
            20,
            goal,
            [q, sign(key, "quote", q), FIXTURE, shelf(FIXTURE)],
            100,
        )

    assert check(q)
    for j, v in enumerate(
        ["foreign", "description: layout", k, 1, 0, 1, rid, 4, 2, 4, 101, 3]
    ):
        fake = q.copy()
        fake[j] = v
        assert not check(fake)
    for change in [
        dict(consumed=[rid]),
        dict(active=q),
        dict(cash=[0, 300]),
        dict(paid=[k]),
    ]:
        assert not check(q, dict(book, **change))
    for counts in [dict(calls=700), dict(spent=1799)]:
        b = copy.deepcopy(book)
        b["members"].append(dict(member(0), **counts))
        assert not check(q, b)
    ad = ["lab", SERVICE, 1, 1, 0, 1, 101]
    sig = sign(key, "ad", ad)
    assert eligible(ad, sig, "lab", 1, member(1), 100)
    for m, now in [
        (member(1), 101),
        (dict(member(1), status="revoked"), 99),
        (dict(member(1), generation=1), 99),
    ]:
        assert not eligible(ad, sig, "lab", 1, m, now)
    print(
        "PASS 12 re-signed quote mutations, four conflicting states, two split quotas, three stale or unauthorized announcements"
    )


if __name__ == "__main__":
    main()
