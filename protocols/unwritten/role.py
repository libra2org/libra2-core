"""One durable role per sandbox. No inbound RPC, shared signer or trading supervisor."""

from evidence import *
import secrets, urllib.request, urllib.error, sqlite3
from http.client import HTTPException

sys.path.insert(0, str(HERE.parent / "institution"))
from signer import (
    PrivateKey,
    SigningKey,
    AccountAddress,
    TransactionPayload,
    EntryFunction,
    ModuleId,
    RawTransaction,
    sign_institution_transaction,
    encode,
)

suppliers = ROLES[10:13]
reviewers = ROLES[13:16]
clients = ROLES[7:10]
d = Path(sys.argv[1])
who = sys.argv[2]
c = load(d / "config.json")
charter = c["charter"]
require(
    charter == digest(c["rules"])
    and c["keys"] == c["rules"]["keys"]
    and c["addresses"] == c["rules"]["addresses"]
)
box = d / "archive" / who
seat = 3 if who == "west" else 1 if who == "store" else 0
endpoint = c["apis"][seat]
require(endpoint.startswith("127.0.0.1:"))
url = "http://" + endpoint + "/v1"


def read(path=""):
    with urllib.request.urlopen(url + path, timeout=3) as f:
        return json.load(f)


def clock():
    return int(read()["ledger_timestamp"]) // 1000000


def send(tag, op, *args, expected=True, lost=False):
    final = box / ("done-" + tag + ".json")
    if final.exists():
        return
    wallet = "founder" if who == "returning" else who
    addr = c["addresses"][wallet]
    journal = Path(tag + ".intent")
    if not journal.exists():
        head = read()
        require(head["chain_id"] == 4 and c["pin"] == load(d / "pin.json"))
        seq = int(read("/accounts/" + addr)["sequence_number"])
        sk = PrivateKey(SigningKey(Path("secret").read_bytes()))
        sender = AccountAddress.from_key(sk.public_key())
        require(str(sender) == addr)
        call = EntryFunction(
            ModuleId.from_str(c["target"]),
            op,
            [],
            [encode(t, a) for t, a in zip(ABI[op], args, strict=True)],
        )
        tx = RawTransaction(
            sender,
            seq,
            TransactionPayload(call),
            200000,
            100,
            int(head["ledger_timestamp"]) // 1000000 + 240,
            4,
        )
        raw = sign_institution_transaction(tx, sk)
        save(
            journal,
            dict(
                raw=raw.hex(),
                sequence=seq,
                checkpoint=int(head["ledger_version"]),
                start=time.time_ns(),
                sender=addr,
                operation=op,
            ),
        )
    ticket = load(journal)
    raw = bytes.fromhex(ticket.pop("raw"))
    require(ticket["operation"] == op and ticket["sender"] == addr)
    txid = (
        "0x"
        + hashlib.sha3_256(
            hashlib.sha3_256(b"LIBRA::Transaction").digest() + b"\x00" + raw
        ).hexdigest()
    )
    save(box / ("pending-" + tag + ".json"), ticket)
    last = 0
    while time.time_ns() - ticket["start"] < 235000000000:
        if time.monotonic() - last > 3:
            last = time.monotonic()
            req = urllib.request.Request(
                url + "/transactions",
                data=raw,
                headers={"Content-Type": "application/x.libra2.signed_transaction+bcs"},
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as f:
                    if lost:
                        os._exit(0)
                    require(json.load(f)["hash"] == txid)
            except urllib.error.HTTPError as err:
                print(err.code, err.read()[:300])
            except (OSError, HTTPException):
                pass
        try:
            row = read("/transactions/by_hash/" + txid)
        except (OSError, HTTPException):
            row = {}
        if "success" in row:
            r = remember(
                d, c, who, txid, (time.time_ns() - ticket["start"]) // 1000000, seat
            )
            print(tag, r["version"], row["vm_status"])
            require(
                expected == None or r["success"] == expected, (tag, row["vm_status"])
            )
            save(final, dict(tx=txid, ok=r["success"]))
            return
        time.sleep(0.24)
    raise TimeoutError(tag)


def message(n, tag, method, args, ctx):
    return dict(
        actor=n,
        method=method,
        profile=VERSION,
        pin=c["pin"],
        id=tag,
        reference=digest(ctx),
        args=args,
    )


def emit(tag, method, args, ctx):
    p = box / ("m-" + tag + ".json")
    msg = message(who, tag, method, args, ctx)
    schema(msg)
    if not p.exists():
        packet, us = invoke(c["lang"][who], msg)
        verify(c, who, msg, packet)
        save(p, dict(packet=packet, context=ctx, us=us, at=time.time_ns()))
    return verify(c, who, msg, load(p)["packet"])


def get(n, tag, method, args, ctx):
    p = box.parent / n / ("m-" + tag + ".json")
    if not p.exists():
        return None
    return verify(c, n, message(n, tag, method, args, ctx), load(p)["packet"])


def bulletin(n, tag, value, ctx):
    return get(n, tag, "publish", [value], ctx)


def publish(tag, value, ctx):
    return emit(tag, "publish", [value], ctx)


def scan(ticket):
    cursor = ticket["checkpoint"] + 1
    while cursor <= int(read()["ledger_version"]):
        rows = read("/transactions?start=" + str(cursor) + "&limit=50")
        if not rows:
            break
        for row in rows:
            cursor = int(row["version"]) + 1
            if (
                row["type"] == "user_transaction"
                and row["sender"][2:].zfill(64) == ticket["sender"][2:]
                and int(row["sequence_number"]) == ticket["sequence"]
            ):
                r = remember(
                    d,
                    c,
                    who,
                    row["hash"],
                    (time.time_ns() - ticket["start"]) // 1000000,
                    seat,
                )
                require(
                    r["success"] and r["function"] == "settle" and r["role"] == "relay"
                )
                save(
                    box / "found.json",
                    dict(ticket=ticket, result=r["hash"], version=r["version"]),
                )
                return


def produce(j):
    x = j["solution"]
    if j["durations"]:
        tasks = [x // 10000, x // 100 % 100, x % 100]
        times = [sum(tasks[: k + 1]) for k in range(3)]
    else:
        tasks = [20] * j["pieces"]
        times = [20 * i for i in range(1, len(tasks) + 1)]
    with sqlite3.connect("work.sqlite") as db:
        db.execute(
            "create table if not exists work (request text,task integer,finish integer,primary key(request,task))"
        )
        for i, t in enumerate(times):
            db.execute("insert or ignore into work values(?,?,?)", (j["request"], i, t))
        total = db.execute(
            "select sum(finish) from work where request=?", (j["request"],)
        ).fetchone()[0]
        require(total == sum(times))
    publish("used", total, [j["request"], tasks, times])


def sales(m, i, j, free):
    tag = str(i)
    ctx = j["request"]
    offers = [
        [
            j["pieces"],
            s["remaining"],
            s["rate"],
            int(bool(j["durations"])),
            s["digital"],
        ]
        for s in m["stock"]
    ]
    if who in suppliers:
        return emit("bid" + tag, "bid", offers[suppliers.index(who)], ctx)
    if (
        who not in (clients[i], "coordinator")
        and c["addresses"].get(who, "")[2:] != m["manager"]
    ):
        return
    bids = [get(n, "bid" + tag, "bid", a, ctx) for n, a in zip(suppliers, offers)]
    if None in bids:
        return
    if who == clients[i]:
        return emit("buy", "buy", bids, ctx)
    choice = get(clients[i], "buy", "buy", bids, ctx)
    if not choice:
        return
    if who == "coordinator":
        return publish("source" + tag, choice, [ctx, bids])
    if m["generation"] == 1 and not bulletin(
        "coordinator", "source" + tag, choice, [ctx, bids]
    ):
        return
    fees = m["reviews"][:]
    if m["generation"] > 1:
        fees[0] = 0
    reviewer = emit("reviewer" + tag, "reviewer", fees, ctx) - 1
    if reviewer < 0:
        return
    cost = bids[choice - 1] + fees[reviewer]
    price = emit("quote" + tag, "quote", [cost, j["max_price"], free], ctx)
    if price:
        send(
            "accept" + tag,
            "accept",
            m["generation"],
            i,
            choice - 1,
            m["stock"][choice - 1]["revision"],
            reviewer,
            price,
            ctx,
        )


def demand(i, revision):
    p = Path("rfp")
    if not p.exists():
        rng = secrets.SystemRandom()
        count = [2, 1, rng.randint(5, 6)][i]
        durations = 0
        if i == 2:
            a, b, z = rng.sample(range(1, 99), 3)
            durations = max(a, b) * 10000 + min(a, b) * 100 + z
        budget = [1100000, 1200000, rng.randint(2300000, 3000000)][i]
        save(
            p,
            [
                i,
                count,
                durations,
                budget,
                clock() + 520,
                secrets.token_hex(16),
                revision,
            ],
        )
    terms = load(p)
    publish("rfp", terms[3], terms)
    if i < 2 and not bulletin("driver", "open" + str(i), terms[3], terms):
        return
    send("request", "demand", i, digest(terms), *terms[1:5])


def observe():
    out = box / "observed.json"
    if out.exists():
        return
    timeline = []
    for p in records(d):
        r, v = replay(d, c, p)
        if v.get("state"):
            timeline.append([v["version"], digest(v["state"])])
    save(out, timeline)


def step(m, revision):
    gen = m["generation"]
    mode = m["mode"]
    js = m["jobs"]
    k = len(js)
    free = m["cash"] - m["reserve"]
    idle = not k or js[-1]["stage"] == 7
    if who == "gateway":
        if len(m["stock"]) == len(m["reviews"]) == 3:
            publish("list", 3, charter)
        return
    if who == "driver":
        if k < 2 and idle and bulletin("gateway", "list", 3, charter):
            p = box.parent / clients[k] / "m-rfp.json"
            if p.exists():
                terms = load(p)["context"]
                if bulletin(clients[k], "rfp", terms[3], terms):
                    publish("open" + str(k), terms[3], terms)
        return
    if who in suppliers and suppliers.index(who) == len(m["stock"]):
        a = suppliers.index(who)
        return send(
            "supply",
            "list",
            a,
            [100, 210, 235][a],
            [80000, 160000, 180000][a],
            int(a > 0),
        )
    if who in reviewers and reviewers.index(who) == len(m["reviews"]):
        a = reviewers.index(who)
        return send("service", "offer", a, 60000 + 5000 * a)
    if who == "founder":
        if not m["standby"]:
            return send("standby", "retain", 1)
        if m["revenue"] and not m["damaged"]:
            send("capital", "quarantine", 1, 1500000, expected=False)
            return send("incident", "quarantine", 1, 240000)
    if who == "store" and mode == 3 and gen == 1:
        return publish("checkpoint", revision, [charter, digest(m)])
    if who == "store" and mode == 5 and gen == 2 and not m["service"]:
        return send(
            "attest", "attest", digest(load(box / "m-checkpoint.json")["packet"])
        )
    if who in ("council0", "council1"):
        seat_no = ROLES.index(who)
        if mode == 7 and seat_no == 1:
            return send("blocked", "dissolve", expected=False)
        if (
            mode in (1, 2, 5)
            and not m["votes"] & seat_no
            and (
                gen == 1
                and k == 2
                and js[-1]["stage"] == 2
                and m["uncertain"]
                or gen in (2, 3)
                and k == 3
                and idle
                or gen == 4
                and m["decision"]
                and c["index"] == 2
            )
        ):
            return send("authorize" + str(gen), "authorize", gen, seat_no)
        return
    if who == "returning":
        if gen >= 2:
            send("stale", "retain", 1, expected=False)
        return
    if who == "observer":
        if (
            (box.parent / "council0/done-blocked.json").exists()
            or (box.parent / "fourth/done-vacancy.json").exists()
            or (mode == 5 and m["decision"] and c["index"] == 1)
        ):
            observe()
        return
    if (
        mode == 3
        and gen <= 3
        and who in {1: ["east", "west"], 2: ["third"], 3: ["fourth"]}[gen]
    ):
        if gen == 1 and not bulletin(
            "store", "checkpoint", revision, [charter, digest(m)]
        ):
            return
        save(
            box / "reconstructed.json",
            dict(
                revision=revision,
                state=digest(m),
                liquid=free,
                liability=m["uncertain"],
                generation=gen,
            ),
        )
        if emit("take", "recover", [1, free, m["uncertain"]], digest(m)):
            return send("claim", "claim", gen, ROLES.index(who), charter, expected=None)
    if c["addresses"].get(who, "")[2:] == m["manager"]:
        if mode == 4:
            return send("resume", "recover", gen, charter)
        if (
            gen == 2
            and mode == 5
            and k == 2
            and js[-1]["stage"] in (2, 3)
            and js[-1]["reviewer"] == 0
        ):
            fees = m["reviews"][:]
            fees[0] = 0
            other = emit("substitute", "reviewer", fees, js[-1]["request"]) - 1
            if other > 0:
                return send("substitute", "substitute", gen, 1, other)
        if gen == 2 and mode == 5 and not m["continuity_paid"] and m["service"]:
            packet = load(box.parent / "store/m-checkpoint.json")["packet"]
            require(m["service"] == digest(packet))
            return send("storage", "record", gen, m["service"])
        if gen == 4:
            if mode == 3:
                return send("vacancy", "claim", 4, 6, charter, expected=False)
            if mode == 6 and m["decision"] == 4:
                return send("closure", "wind", 4)
            if mode == 5 and not m["decision"]:
                terms = [(180000, 950000), (2300000, 900000), (1170000, 1000000)][
                    c["index"]
                ]
                if bulletin("client2", "future", terms[0], terms):
                    choice = emit(
                        "decision", "operate", list(terms) + [free], digest(m)
                    )
                    return send("decision", "decide", gen, choice)
    if idle:
        if who == "client2" and gen == 4:
            terms = [(180000, 950000), (2300000, 900000), (1170000, 1000000)][
                c["index"]
            ]
            return publish("future", terms[0], terms)
        if (
            k < 3
            and who == clients[k]
            and len(m["stock"]) == len(m["reviews"]) == 3
            and (
                k == 0
                and m["standby"]
                or k == 1
                and m["uncertain"]
                or k == 2
                and m["continuity_paid"]
            )
        ):
            return demand(k, revision)
        if k >= 2 and who == "store":
            return send("duplicate", "settle", 1, expected=False)
        return
    i = k - 1
    j = js[i]
    stage = j["stage"]
    tag = str(i)
    if stage == 0:
        return sales(m, i, j, free)
    if who == suppliers[j["source"]]:
        if stage == 1:
            return send("begin" + tag, "begin", i)
        if stage == 2 and (i != 1 or m["continuity_paid"]):
            x = emit(
                "make" + tag, "produce", [j["pieces"], j["durations"], 0], j["request"]
            )
            return send("finish" + tag, "deliver", i, x, digest([j["request"], x]))
    if stage in (3, 4, 6):
        args = [j["pieces"], j["durations"], j["solution"]]
        ctx = j["evidence"]
        require(digest([j["request"], j["solution"]]) == ctx)
        if stage == 3 and who == reviewers[j["reviewer"]]:
            valid = emit("review" + tag, "inspect", args, ctx)
            return send("opinion" + tag, "review", i, valid ^ int(i == 2), ctx)
        if stage == 4 and who == "challenger":
            check = emit("challenge" + tag, "inspect", args, ctx)
            if check != j["opinion"]:
                return send("challenge", "challenge", i, 2, check, ctx)
        if stage == 6 and not j["used"] and who == clients[i]:
            if emit("validate", "inspect", args, ctx):
                produce(j)
                return send("use", "consume", i, j["solution"])
        if stage == 6 and i == 2 and who == "challenger":
            return send("late", "challenge", i, 2, 1, ctx, expected=False)
    if who == "store" and i == 1 and stage == 6:
        f = box.parent / "relay/pending-pay1.json"
        if f.exists() and not (box / "found.json").exists():
            return scan(load(f))
    if who == ("relay" if i < 2 else "store"):
        if stage in (4, 5) and clock() > j["until"]:
            return send("resolve" + tag, "resolve", i)
        if stage == 6 and j["used"]:
            return send("pay" + tag, "settle", i, lost=i == 1)


def main():
    prev = None
    if who == "publisher":
        return send(
            "found", "form", c["pin"], charter, [c["addresses"][r] for r in ROLES]
        )
    while True:
        time.sleep(0.28)
        try:
            ps = records(d)
            p = next((x for x in reversed(ps) if load(x)["state"]), None)
            if p is None:
                continue
            if p != prev:
                r, v = replay(d, c, p)
                m = v["state"]
                revision = r["version"]
                prev = p
            step(m, revision)
        except (
            ConnectionError,
            TimeoutError,
            urllib.error.URLError,
            HTTPException,
        ) as err:
            print(type(err).__name__)


if __name__ == "__main__":
    main()
