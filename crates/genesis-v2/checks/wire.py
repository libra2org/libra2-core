"""Independent byte construction. The explicit domain adapter is fixture-only."""
import sys,hashlib,subprocess
from pathlib import Path
from libra2_sdk.account_address import AccountAddress
from libra2_sdk.transactions import RawTransaction,MultiAgentRawTransaction,FeePayerRawTransaction,EntryFunction,TransactionPayload
from libra2_sdk.bcs import Serializer

a=lambda n:AccountAddress.from_str(hex(n))
entry=EntryFunction.natural("0x1::libra2_account","transfer",[],[])
entry.args=[a(3).address,(9).to_bytes(8,"little")]
tx=RawTransaction(a(2),7,TransactionPayload(entry),2000,100,2000000000,4)
refs=Path(sys.argv[1]).read_text().splitlines()
ts=subprocess.check_output(["node",Path(__file__).with_suffix(".cjs"),sys.argv[2]],text=True).splitlines()
assert len(ts)==3 and len(refs)==4
for i,t in enumerate([tx,MultiAgentRawTransaction(tx,[a(4)]),FeePayerRawTransaction(tx,[a(4)],a(5))]):
    ser=Serializer()
    t.serialize(ser)
    b=ser.output()
    raw,expected=refs[i].split()
    jsraw,jsdefault,jsadapted=ts[i].split()
    assert b.hex()==raw==jsraw
    assert t.keyed().hex()==jsdefault!=expected
    name="RawTransactionWithData" if i else "RawTransaction"
    adapted=hashlib.sha3_256(("LIBRA::"+name).encode()).digest()+b
    assert adapted.hex()==jsadapted==expected
    print(["ordinary","multi_agent","fee_payer"][i],len(b),"BCS PASS, default signing domains DIFFER, explicit LIBRA fixture PASS")
print(refs[3])
