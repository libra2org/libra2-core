const sdk=require(process.argv[2]+"/dist/common/index.js");
const crypto=require("node:crypto");
const a=n=>sdk.AccountAddress.fromString("0x"+n);
const payload=new sdk.TransactionPayloadEntryFunction(sdk.EntryFunction.build("0x1::libra2_account","transfer",[],[a(3),new sdk.U64(9)]));
const tx=new sdk.RawTransaction(a(2),7n,payload,2000n,100n,2000000000n,new sdk.ChainId(4));
for(const [i,obj] of [tx,new sdk.MultiAgentRawTransaction(tx,[a(4)]),new sdk.FeePayerRawTransaction(tx,[a(4)],a(5))].entries()){
  const name=i?"RawTransactionWithData":"RawTransaction";
  const b=Buffer.from(obj.bcsToBytes());
  const m=Buffer.from(sdk.generateSigningMessage(b,"APTOS::"+name));
  const h=crypto.createHash("sha3-256").update("LIBRA::"+name).digest();
  console.log(b.toString("hex"),m.toString("hex"),Buffer.concat([h,b]).toString("hex"));
}
