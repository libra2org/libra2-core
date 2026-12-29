// Independent Node ALink client and fixed buyer mandate for a disposable lab.
// Each exchange restarts the Python gateway, exercising durable request IDs.
// This fixture reads only the buyer seed. Production signers must be isolated.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash, createPrivateKey, createPublicKey, sign, verify } from 'node:crypto'
import { lstatSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const hex32 = /^[a-f0-9]{64}$/

// UTF-8, ASCII property names in byte order, only JSON-safe integers.
export function canonical(value, depth = 0) {
  assert(depth <= 20, 'ALink nesting limit')
  if (typeof value === 'string') assert.equal(Buffer.from(value).toString(), value)
  if (value === null || ['string', 'boolean'].includes(typeof value) || Number.isSafeInteger(value))
    return JSON.stringify(value)
  if (Array.isArray(value))
    return '[' + value.map(v => canonical(v, depth + 1)).join(',') + ']'
  assert(typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype,
    'Value outside ALink profile')
  return '{' + Object.keys(value).sort().map(k => {
    assert(/^[\x00-\x7F]*$/.test(k))
    return JSON.stringify(k) + ':' + canonical(value[k], depth + 1)
  }).join(',') + '}'
}

const hash = (domain, obj) => createHash('sha256').update(canonical([domain, obj])).digest('hex')

export class Client {
  #next = 0
  constructor(state) {
    this.state = resolve(state)
  }

  call(method, params = {}) {
    const id = ++this.#next
    const input = canonical({ jsonrpc: '2.0', id, method, params }) + '\n'
    assert(Buffer.byteLength(input) <= 65536, 'Oversized request')
    const raw = execFileSync(process.env.PYTHON || 'python3',
      ['-m', 'alink', '--state', this.state], {
        cwd: root, input, encoding: 'utf8', timeout: 10000, maxBuffer: 1048576
      })
    const reply = JSON.parse(raw)
    assert(reply.jsonrpc === '2.0' && reply.id === id &&
      Object.hasOwn(reply, 'result') !== Object.hasOwn(reply, 'error'), 'Invalid response')
    if ('error' in reply) throw new Error('ALink ' + method + ' failed (' + reply.error.code + ')')
    return reply.result
  }
}

function verifySignature(rawKey, body, signature) {
  if (typeof rawKey !== 'string' || !hex32.test(rawKey) ||
      typeof signature !== 'string' || !/^[0-9a-f]{128}$/.test(signature)) return false
  const x = Buffer.from(rawKey, 'hex').toString('base64url')
  const key = createPublicKey({ format: 'jwk', key: { crv: 'Ed25519', kty: 'OKP', x } })
  return verify(null, Buffer.from(canonical(body)), key, Buffer.from(signature, 'hex'))
}

// This proves a pinned single-host lab certificate, never a native chain commit.
// Supply the registry and expected statement independently of the certificate.
export function verifyLabCertificate(reg, statement, certificate) {
  const domain = 'ALink/agentbft/'
  const scheme = 'agentbft-lab-v1'
  const exact = (value, names) => {
    const fields = names.split('|')
    return Object.keys(value).length === fields.length && fields.every(k => Object.hasOwn(value, k))
  }
  try {
    if (!exact(reg, 'keys|power|scheme|threshold') || reg.scheme !== scheme ||
        reg.power !== 10 || reg.threshold !== 47 || !Array.isArray(reg.keys) ||
        reg.keys.length !== 7 || new Set(reg.keys).size !== 7 ||
        !reg.keys.every(k => typeof k === 'string' && hex32.test(k))) return false
    if (typeof statement.parent !== 'string' || typeof statement.deployment !== 'string' ||
        !hex32.test(statement.parent) || !hex32.test(statement.deployment) ||
        !Number.isSafeInteger(statement.height) || statement.height < 0) return false
    const header = { scheme, committee_id: hash(domain + 'committee/v1', reg),
      statement_id: hash(domain + 'statement/v1', statement) }
    if (!exact(certificate, 'committee_id|scheme|statement_id|votes') ||
        !Object.keys(header).every(k => certificate[k] === header[k])) return false
    const { votes } = certificate
    if (!Array.isArray(votes) || votes.length < 5 || votes.length > 7) return false
    let previous = -1
    for (const vote of votes) {
      const { seat, signature } = vote
      if (!exact(vote, 'seat|signature') || !Number.isInteger(seat) ||
          seat <= previous || seat >= 7) return false
      previous = seat
      const voteInput = [domain + 'vote/v1', header, seat]
      if (!verifySignature(reg.keys[seat], voteInput, signature)) return false
    }
    return true
  } catch {
    return false
  }
}

function buyerKey(state) {
  const path = join(state, 'agents', 'buyer.key')
  const info = lstatSync(path)
  assert(info.isFile() && (info.mode & 0o077) === 0, 'Insecure buyer key')
  const seed = readFileSync(path)
  assert.equal(seed.length, 32)
  const pkcs8 = Buffer.concat([Buffer.from('302e020100300506032b657004220420', 'hex'), seed])
  try {
    return createPrivateKey({ key: pkcs8, format: 'der', type: 'pkcs8' })
  } finally {
    pkcs8.fill(0)
    seed.fill(0)
  }
}

function run(state) {
  const api = new Client(state)
  const trust = JSON.parse(readFileSync(join(api.state, 'trust.json'), 'utf8'))
  const deployment = hash('ALink/deployment/v1', trust)
  assert.equal(trust.scope, 'local-lab-only')
  const remote = api.call('link.discover')
  assert.equal(remote.deployment, deployment, 'Unexpected deployment')
  const key = buyerKey(api.state)
  const who = createPublicKey(key).export({format: 'jwk'}).x
  assert.equal(Buffer.from(who, 'base64url').toString('hex'), trust.agents.buyer,
    'Unexpected buyer identity')
  function authorized(method, params) {
    assert(['message.send', 'intent.commit'].includes(method))
    const actor = 'buyer'
    const expires = Math.floor(Date.now() / 1000) + 60
    const body = ['ALink/proof/v1', deployment, actor, method, params, expires]
    const signature = sign(null, Buffer.from(canonical(body)), key).toString('hex')
    return api.call(method, { ...params, proof: { actor, expires, signature } })
  }

  const recipient = 'supplier'
  authorized('message.send', {
    recipient, request_id: 'node-message-01', text: 'Please prepare a layout for the lab.'
  })
  const terms = { recipient, amount: 5, purpose: 'layout', request_id: 'node-layout-01' }
  const { intent, intent_id } = api.call('intent.prepare', terms)
  for (const [k, v] of Object.entries(terms)) assert.equal(intent[k], v, 'Mandate mismatch')
  assert.deepEqual(intent, {
    ...terms, sender: 'buyer', asset: 'LAB', deployment, expires: intent.expires,
    policy: hash('ALink/policy/v1', trust.policy)
  })
  assert(Number.isSafeInteger(intent.expires))
  assert.equal(intent_id, hash('ALink/intent/v1', intent))
  const result = authorized('intent.commit', { intent_id })
  assert.equal(result.status, 'LAB_COMMITTED')
  const checked = api.call('receipt.verify', { intent_id })
  assert.equal(checked.valid, true)
  const { statement, certificate } = api.call('receipt.get', { intent_id })
  assert.equal(statement.deployment, deployment)
  assert.equal(statement.intent_id, intent_id)
  assert.deepEqual(statement.intent, intent)
  assert(verifyLabCertificate(trust.committee, statement, certificate), 'Rejected lab certificate')
  const { wallet_signature, ...body } = statement
  assert(verifySignature(trust.wallet, ['ALink/wallet/v1', body], wallet_signature))
  const { proof, at, before, after } = body
  assert(Number.isSafeInteger(at) && at < intent.expires && intent.expires <= at + 300)
  assert(proof.actor === 'buyer' && Number.isSafeInteger(proof.expires) &&
    at < proof.expires && proof.expires <= at + 90)
  assert(verifySignature(trust.agents.buyer,
    ['ALink/proof/v1', deployment, 'buyer', 'intent.commit', { intent_id }, proof.expires],
    proof.signature))
  assert(Object.values(before).every(n => Number.isSafeInteger(n) && n >= 0 && n <= 300))
  assert.equal(Object.values(before).reduce((a, b) => a + b, 0), 300)
  assert.deepEqual(after, { ...before, buyer: before.buyer - terms.amount,
    supplier: before.supplier + terms.amount })
  assert(after.buyer >= trust.policy.min_reserve &&
    trust.opening.buyer - after.buyer <= trust.policy.max_total)
  console.log(JSON.stringify({ deployment, intent_id, status: result.status,
    gateway_verified: checked.valid, lab_quorum_verified: true, native_finality: false }))
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  if (process.argv.length !== 4 || process.argv[2] !== '--state')
    throw new Error('Usage: node examples/agent.mjs --state DIR')
  run(process.argv[3])
}
