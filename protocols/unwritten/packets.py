"""ALink 0.7 signed, durable store-and-forward lab profile."""

import hashlib, json, os, sys, time, subprocess as sp
from pathlib import Path
from nacl.signing import VerifyKey

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ROLES = "founder council0 council1 east west third fourth client0 client1 client2 mill fab forge primary backup challenger relay store".split()
EXTRA = ["driver", "coordinator", "gateway", "returning", "observer"]
LANG = ["python", "rust", "typescript"]
ABI = dict(
    form="bbl",
    list="uuuu",
    offer="uu",
    retain="u",
    attest="b",
    record="ub",
    quarantine="uu",
    demand="ubuuuu",
    accept="uuuuuub",
    expire="u",
    begin="u",
    deliver="uub",
    substitute="uuu",
    review="uub",
    challenge="uuub",
    resolve="u",
    consume="uu",
    settle="u",
    authorize="uu",
    claim="uub",
    recover="ub",
    decide="uu",
    wind="u",
    dissolve="",
    finalize="",
)
PARAMS = dict(
    publish="value",
    bid="pieces remaining rate needs_schedule capable",
    buy="mill fab forge",
    reviewer="primary backup challenger",
    quote="cost ceiling available",
    produce="count durations unused",
    inspect="count durations solution",
    operate="revenue cost available",
    recover="eligible available liability",
)
VERSION = "0.7.0"


def require(b, msg="invalid record"):
    if not b:
        raise ValueError(str(msg)[:320])


def dump(x):
    return json.dumps(x, separators=(",", ":"), sort_keys=True).encode()


def digest(x):
    return hashlib.sha256(dump(x)).hexdigest()


def load(p):
    return json.loads(Path(p).read_bytes())


def save(p, x):
    p = Path(p)
    tmp = p.with_suffix(".tmp")
    with tmp.open("wb") as f:
        f.write(dump(x))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def schema(msg):
    require(set(msg) == set("actor method profile pin id reference args".split()))
    require(
        msg["profile"] == VERSION
        and msg["method"] in PARAMS
        and msg["actor"] in ROLES + EXTRA
    )
    require(
        all(
            type(msg[k]) is str
            and 0 < len(msg[k]) <= 96
            and msg[k].isascii()
            and msg[k].isprintable()
            for k in msg
            if k != "args"
        )
    )
    require(
        all(
            len(msg[k]) == 64 and set(msg[k]) <= set("0123456789abcdef")
            for k in ("pin", "reference")
        )
    )
    x = msg["args"]
    require(
        type(x) == list
        and len(x) == len(PARAMS[msg["method"]].split())
        and all(type(n) is int and 0 <= n <= 100000000 for n in x)
    )


def verify(c, who, msg, packet):
    schema(msg)
    require(who == msg["actor"] and msg["pin"] == c["pin"])
    require(set(packet) == {"body", "signature"} and len(dump(packet)) < 65536)
    b = dict(packet["body"])
    amount = b.pop("value")
    require(dump(b) == dump(msg) and type(amount) is int and 0 <= amount < 2**53)
    VerifyKey(bytes.fromhex(c["keys"][who])).verify(
        dump(packet["body"]), bytes.fromhex(packet["signature"])
    )
    return amount


def invoke(language, msg):
    cmd = {
        "python": [
            sys.executable,
            "-B",
            ROOT / "libra2-python-sdk/examples/institution.py",
        ],
        "typescript": [
            os.environ["NODE"],
            "--experimental-strip-types",
            ROOT / "libra2-ts-sdk/examples/institution.mts",
        ],
        "rust": [Path(os.environ["V"]) / "fed/debug/institution"],
    }[language]
    t = time.monotonic_ns()
    r = sp.run(cmd, input=dump(msg), capture_output=True, timeout=30)
    require(r.returncode == 0, r.stderr[-290:])
    return json.loads(r.stdout), (time.monotonic_ns() - t) // 1000


def spec():
    return dict(
        version=VERSION,
        profile="Private durable mailbox v1. UTF-8 compact key-sorted JSON with printable ASCII strings. Unsigned integer arguments through 100000000. Reply value through 2^53-1. No implicit fallback.",
        envelope="Ed25519 signature hex over body with actor, args, id, method, pin, profile, reference and value. The SHA256 reference binds typed context. Deduplicate by actor, deployment and id. Immutable messages. Native expiry and generation are authoritative.",
        methods={k: v.split() for k, v in PARAMS.items()},
        assetLink=ABI,
        types=dict(u="u64le", b="BCS byte vector", l="BCS vector of addresses"),
        lifecycle=[
            "forming",
            "active",
            "restricted",
            "pending",
            "recovering",
            "successor",
            "suspended",
            "winding_down",
            "dissolution_pending",
            "dissolved",
        ],
        jobs=[
            "funded",
            "reserved",
            "irreversible",
            "delivered",
            "reviewed",
            "challenged",
            "resolved",
            "settled",
            "returned",
        ],
        errors=dict(
            timeout="Unknown. Scan by checkpoint, sender and sequence before retrying identical bytes.",
            mismatch="Reject conflicting identifier, profile, generation, reference or proof.",
            missing="Withhold further purchasing while essential evidence is missing. Preserve liabilities.",
        ),
        negotiation=dict(
            offer=["0.7.0"],
            require=["pin", "charter", "channel", "assetLink"],
            fallback=False,
            legacy="Use the 0.5/0.6 exchanges separately. Never downgrade a mandate.",
        ),
        discovery=dict(
            directory="config.json",
            anchor="deployment.json",
            card="rules",
            binding="verify digest of rules against the certified form",
            mailbox="archive/{actor}/m-{id}.json",
            receipts="archive/{actor}/t-{version:012d}.json",
            certificate="archive/{actor}/{hash}.bcs",
        ),
        capabilities=dict(
            mandates=[
                "form",
                "authorize",
                "claim",
                "recover",
                "decide",
                "wind",
                "dissolve",
                "finalize",
            ],
            supply=["list", "offer", "demand", "accept", "expire", "begin", "deliver"],
            resolution=[
                "review",
                "challenge",
                "substitute",
                "resolve",
                "consume",
                "settle",
            ],
            continuity=["retain", "attest", "record", "quarantine"],
            inspection=["verified-users.json", "balances.json", "reconstruction.json"],
        ),
        rfp=dict(
            context=[
                "id",
                "pieces",
                "durations",
                "budget",
                "startBefore",
                "randomSaltHex",
                "publishedAfterVersion",
            ],
            cut="21 per unit, 20 finished",
            schedule="0 or three base-100 durations sorted ascending",
            substitution="Any listed qualified source before reservation. Publish replacement reviewer after succession only for the stranded primary.",
            payment="Objective verification then customer consumption then exact settlement.",
        ),
        conversation=[
            dict(actor="client2", method="publish", id="rfp", args=[2500000]),
            dict(
                actor="fab",
                method="bid",
                id="bid2",
                args=[5, 210, 160000, 1, 1],
                value=800000,
            ),
            dict(
                actor="client2",
                method="buy",
                id="buy",
                args=[0, 800000, 900000],
                value=2,
            ),
        ],
        example=dict(
            actor="fab", method="bid", args=[4, 210, 150000, 1, 1], value=600000
        ),
    )


if __name__ == "__main__":
    print(json.dumps(spec(), indent=2))
