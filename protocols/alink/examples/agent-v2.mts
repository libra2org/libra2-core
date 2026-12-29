// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
// Standalone TypeScript ALink v2 buyer. Node >=22.6 --experimental-strip-types.
import assert from 'node:assert/strict'
import {createHash, createPrivateKey, createPublicKey, randomBytes, sign, verify} from 'node:crypto'
import type {KeyObject} from 'node:crypto'
import {lstatSync, readFileSync} from 'node:fs'
import {request} from 'node:http'
import {join, resolve} from 'node:path'
import {setTimeout as delay} from 'node:timers/promises'
import {fileURLToPath} from 'node:url'
import {canonical, verifyLabCertificate} from './agent.mjs'

type Params = Record<string, unknown>
type Offer = {provider:string, price:number, offer_id:string}
type Order = {quote_id:string, status:string, verifier:string, artifact:unknown}
const hash = (name:string, body:unknown) => createHash('sha256').update(canonical([name, body])).digest('hex')
const expiry = () => Math.floor(Date.now()/1000) + 60

function verifySignature(hex:string, payload:unknown, signature:string):boolean {
  const key = createPublicKey({format:'jwk',key:{kty:'OKP',crv:'Ed25519',x:Buffer.from(hex,'hex').toString('base64url')}})
  return /^[0-9a-f]{128}$/.test(signature) && verify(null, Buffer.from(canonical(payload)), key, Buffer.from(signature,'hex'))
}

export class Agent {
  readonly #key:KeyObject
  readonly #deployment:string
  readonly #actor:string
  readonly #port:number

  constructor(actor:string, keyFile:string, deployment:string, port:number) {
    const meta=lstatSync(keyFile)
    assert(meta.isFile() && (meta.mode & 0o077) === 0 && meta.size === 32)
    const seed=readFileSync(keyFile)
    const bytes=Buffer.concat([Buffer.from('302e020100300506032b657004220420','hex'),seed])
    try {
      this.#key=createPrivateKey({key:bytes,format:'der',type:'pkcs8'})
    } finally {
      bytes.fill(0)
      seed.fill(0)
    }
    this.#actor=actor
    this.#deployment=deployment
    this.#port=port
  }
  publicKey():string {
    return Buffer.from(createPublicKey(this.#key).export({format:'jwk'}).x!, 'base64url').toString('hex')
  }
  #sign(body:unknown):string {
    return sign(null, Buffer.from(canonical(body)), this.#key).toString('hex')
  }
  async call<T=Params>(method:string, params:Params={}): Promise<T> {
    const id=randomBytes(16).toString('hex')
    const auth={actor:this.#actor, deployment:this.#deployment, version:'0.2.0', expires:expiry()}
    const frame={jsonrpc:'2.0', id, auth, method, params}
    const body=canonical({...frame,signature:this.#sign(['ALink/request/v2',frame])})
    assert(Buffer.byteLength(body) <= 65536)
    const raw=await new Promise<string>((ok,fail)=>{
      const req=request({hostname:'127.0.0.1',port:this.#port,path:'/alink',method:'POST',agent:false,
        headers:{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}}, res=>{
          const chunks:Buffer[]=[]
          let size=0
          res.on('error',fail)
          res.on('data',(data:Buffer)=>{
            size+=data.length
            if(size>262144) res.destroy(new Error('ALink reply limit'))
            else chunks.push(data)
          })
          res.on('end',()=>{
            if(res.statusCode!==200 || !res.complete) fail(new Error('ALink transport'))
            else ok(Buffer.concat(chunks).toString('utf8'))
          })
        })
      req.setTimeout(5000,()=>req.destroy(new Error('ALink timeout')))
      req.on('error',fail)
      req.end(body)
    })
    const response=JSON.parse(raw)
    assert.equal(raw,canonical(response))
    assert.equal(response.id,id)
    assert.equal(response.jsonrpc,'2.0')
    if ('error' in response) throw new Error('ALink error ' + response.error.code)
    assert.equal(typeof response.result,'object')
    return response.result as T
  }
  async authorizeLab(intent_id:string) {
    assert.equal(this.#actor,'buyer')
    assert.match(intent_id,/^[0-9a-f]{64}$/)
    const expires=expiry()
    const signature=this.#sign(['ALink/proof/v1',this.#deployment,this.#actor,'intent.commit',{intent_id},expires])
    return this.call('intent.authorize',{intent_id,proof:{actor:this.#actor,expires,signature}})
  }
}

async function run(root:string,port:number) {
  const trust=JSON.parse(readFileSync(join(root,'trust.json'),'utf8'))
  const deployment=hash('ALink/deployment/v1',trust)
  const api=new Agent('buyer',join(root,'agents','buyer.key'),deployment,port)
  assert.equal(api.publicKey(),trust.agents.buyer)
  const hello=await api.call('link.discover')
  assert.equal(hello.deployment,deployment)
  assert.equal(hello.version,'0.2.0')
  const {offers}=await api.call<{offers:Offer[]}>('service.discover',{category:'layout'})
  const offer=offers.find(o=>o.provider==='supplier' && o.price===3)
  assert(offer)
  const args={offer_id:offer.offer_id,request_id:'typescript-cut',job:{widths:[4,6,3,7]}}
  const quote_id=hash('ALink/quote/v2',[deployment,'buyer',args])
  assert.equal((await api.call('service.quote',args)).quote_id,quote_id)
  await api.call('service.accept',{quote_id})
  let result:Order|undefined
  for(let i=0;i<100;i++){
    const {orders}=await api.call<{orders:Order[]}>('service.list')
    result=orders.find(o=>o.quote_id===quote_id)
    if(result?.status==='VERIFIED')break
    await delay(50)
  }
  assert.equal(result?.status,'VERIFIED')
  assert.equal(result?.verifier,'auditor')
  assert.deepEqual(result?.artifact,{cuts:[[4,6],[3,7]]})
  const draft=await api.call<{intent:Params,intent_id:string}>('intent.prepare',{quote_id})
  assert(typeof draft.intent.expires==="number" && Number.isSafeInteger(draft.intent.expires))
  const expected={request_id:quote_id,recipient:'supplier',amount:3,purpose:'layout',asset:'LAB',sender:'buyer',
    expires:draft.intent.expires,deployment,policy:hash('ALink/policy/v1',trust.policy)}
  const intent_id=hash('ALink/intent/v1',expected)
  assert.deepEqual(draft,{intent_id,intent:expected})
  await api.authorizeLab(intent_id)
  const {status,statement,certificate}=await api.call<{status:string,statement:Record<string,any>,certificate:Params}>(
    'intent.commit',{intent_id})
  assert.equal(status,'LAB_COMMITTED')
  assert.equal(statement.deployment,deployment)
  assert.equal(statement.intent_id,intent_id)
  assert.deepEqual(statement.intent,expected)
  assert(verifyLabCertificate(trust.committee,statement,certificate))
  const {wallet_signature,...step}=statement
  assert(verifySignature(trust.wallet,['ALink/wallet/v1',step],wallet_signature))
  const {before,after,proof,at}=step
  assert.equal(proof.actor,'buyer')
  assert(proof.expires>at && proof.expires<=at+90 && at<statement.intent.expires && statement.intent.expires<=at+300)
  assert(verifySignature(trust.agents.buyer,['ALink/proof/v1',deployment,'buyer','intent.commit',{intent_id},proof.expires],
    proof.signature))
  assert.deepEqual(after,{...before,buyer:before.buyer-3,supplier:before.supplier+3})
  const balances:number[]=Object.values(before)
  assert(balances.every(n=>Number.isSafeInteger(n) && n>=0 && n<=300))
  assert.equal(balances.reduce((a,b)=>a+b,0),300)
  assert(after.buyer>=86)
  console.log(JSON.stringify({client:'typescript',status,verified:true,native_finality:false}))
}

if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  await run(process.argv[2],Number(process.argv[3]))
}
