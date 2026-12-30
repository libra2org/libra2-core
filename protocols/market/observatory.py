"""Create a self-contained observatory from public receipts in a private run."""

from views import *

keys = "economics intelligence trust replication".split()
payload = {k: load(R / (k + ".json")) for k in keys}
payload["runs"] = []
for d in runs():
    audit = load(d / "audit.json")
    audit["calendar"] = getview("treasury", audit)
    audit["directory"] = d.name
    payload["runs"].append(audit)
data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).replace(
    "<", "\\u003c"
)
out = R / "observatory.html"
with out.open("x") as f:
    f.write((HERE / "index.html").read_text().replace("__EVIDENCE__", data))
print(out)
