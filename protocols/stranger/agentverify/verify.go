// SPDX-License-Identifier: Apache-2.0

// Package agentverify checks a successful RC.2 workshop payment offline.
// The caller must pin a proof-of-possession roster via the initial waypoint.
package agentverify

/*
#include "../check_bls.c"
*/
import "C"

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"crypto/sha3"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"math/bits"
	"strconv"
	"unsafe"
)

const MaxProof = 4 << 20

type Expect struct {
	Pin, Waypoint, Charter, Publisher, Hash, ID, Payer, Seller, Terms string
	MinVersion, Net, Service, A, B                                    uint64
}
type Receipt struct {
	Hash, Job, Earner            string
	PaidVersion, Epoch, Net, Gas uint64
}

// All parsing is bounded by the input and fixed profile maxima. A rejected
// field unwinds only the parser. Unexpected runtime errors are never swallowed.
type reject string

func check(b bool, s string) {
	if !b {
		panic(reject(s))
	}
}

type reader struct {
	data []byte
	at   int
}

func (r *reader) get(n int) []byte {
	check(n >= 0 && n <= len(r.data)-r.at, "truncated input")
	r.at += n
	return r.data[r.at-n : r.at]
}
func (r *reader) block(i int) []byte { return r.data[i:r.at] }
func (r *reader) u() uint64          { return binary.LittleEndian.Uint64(r.get(8)) }
func (r *reader) num(limit int) int {
	n, k := binary.Uvarint(r.data[r.at:])
	check(k > 0 && k <= 5 && n <= uint64(limit) && len(binary.AppendUvarint(nil, n)) == k, "invalid length")
	r.at += k
	return int(n)
}
func (r *reader) vec() []byte           { return r.get(r.num(MaxProof)) }
func (r *reader) opt() bool             { return r.num(1) == 1 }
func (r *reader) match(v []byte)        { check(bytes.Equal(r.get(len(v)), v), "wrong value") }
func (r *reader) done()                 { check(r.at == len(r.data), "unexpected suffix") }
func join(v ...[]byte) []byte           { return bytes.Join(v, nil) }
func sha(v ...[]byte) []byte            { h := sha3.Sum256(join(v...)); return h[:] }
func domain(n string) []byte            { return sha([]byte("LIBRA::" + n)) }
func hash(n string, v ...[]byte) []byte { return sha(domain(n), join(v...)) }
func word(s string) []byte {
	v, e := hex.DecodeString(s)
	check(e == nil && len(v) == 32 && hex.EncodeToString(v) == s, "invalid expected id")
	return v
}
func arg(v []byte) []byte { return join([]byte{32}, v) }
func le(n uint64) []byte  { return binary.LittleEndian.AppendUint64(nil, n) }

type cert struct {
	epoch, version                               uint64
	root, roster, waypoint, bitmap, sig, message []byte
	keys                                         [7][]byte
}

func (r *reader) certificate() (c cert) {
	r.match([]byte{0})
	start := r.at
	c.epoch = r.u()
	r.get(40)
	c.root = r.get(32)
	c.version = r.u()
	stamp := r.u()
	state := r.at
	if r.opt() {
		check(r.u() == c.epoch+1 && r.num(7) == 7, "invalid roster")
		ids, keys := map[string]bool{}, map[string]bool{}
		begin := r.at
		for i := range c.keys {
			id, k := string(r.get(32)), r.vec()
			check(!ids[id] && len(k) == 48 && !keys[string(k)] && r.u() == 10, "committee")
			ids[id] = true
			keys[string(k)] = true
			c.keys[i] = k
		}
		c.roster = r.block(begin)
	}
	c.waypoint = hash("Ledger2WaypointConverter", le(c.epoch), c.root, le(c.version), le(stamp), r.block(state))
	r.get(32)
	c.message = join(domain("LedgerInfo"), r.block(start))
	c.bitmap = r.vec()
	if r.opt() {
		c.sig = r.vec()
	}
	return
}
func ptr(v []byte) *C.uchar { return (*C.uchar)(unsafe.Pointer(&v[0])) }
func (c cert) validate(trust cert, previous uint64, epoch int, head bool) {
	check(c.epoch == uint64(epoch) && c.version > previous, "discontinuous history")
	check((head && len(c.roster) == 0) || bytes.Equal(c.roster, trust.roster), "roster mismatch")
	check(len(c.sig) == 96 && len(c.bitmap) == 1 && c.bitmap[0]&1 == 0, "invalid certificate")
	var set []byte
	for i, k := range trust.keys {
		if c.bitmap[0]&(128>>i) != 0 {
			set = append(set, k...)
		}
	}
	check(len(set) >= 5*48, "insufficient signatures")
	check(C.check_committee(ptr(set), C.size_t(len(set)/48), ptr(c.sig), ptr(c.message), C.size_t(len(c.message))) == 1, "certificate verification")
}
func (r *reader) ledger(waypoint string, version uint64, root []byte, depth int) uint64 {
	h := r.certificate()
	check(version <= h.version && depth == bits.Len64(h.version) && bytes.Equal(root, h.root), "inclusion")
	n := r.num(512)
	check(n > 0, "missing genesis")
	genesisAt := r.at
	first := r.certificate()
	// The checkpoint omits these unused genesis fields. Require the canonical
	// zero round, block ID, consensus hash, empty bitmap and absent signature.
	check(bytes.Equal(r.data[genesisAt+9:genesisAt+49], make([]byte, 40)) &&
		bytes.Equal(r.data[r.at-34:r.at], make([]byte, 34)), "noncanonical genesis")
	check(first.version == 0 && first.epoch == 0 && len(first.roster) > 0 && waypoint == "0:"+hex.EncodeToString(first.waypoint), "wrong trust anchor")
	last := first.version
	for i := 1; i < n; i++ {
		item := r.certificate()
		item.validate(first, last, i, false)
		last = item.version
	}
	h.validate(first, last, n, true)
	r.done()
	return h.epoch
}

func (r *reader) tag(depth int) {
	check(depth < 12, "type depth")
	switch r.num(10) {
	case 6:
		r.tag(depth + 1)
	case 7:
		r.get(32)
		r.vec()
		r.vec()
		for n := r.num(256); n > 0; n-- {
			r.tag(depth + 1)
		}
	}
}
func (r *reader) events(expected []byte, gas uint64) uint64 {
	n := r.num(4096)
	check(n > 0, "empty events")
	leaves := make([][]byte, n)
	feeTag := join([]byte{7}, make([]byte, 31), []byte("\x01\x0ftransaction_fee\x0cFeeStatement\x00"))
	var charged uint64
	seen := false
	for i := range leaves {
		start := r.at
		if !r.opt() {
			r.get(48)
		}
		mark := r.at
		r.tag(0)
		kind := r.block(mark)
		data := r.vec()
		if bytes.Equal(kind, feeTag) {
			check(!seen && len(data) == 40 && binary.LittleEndian.Uint64(data) == gas, "fee event")
			refund := binary.LittleEndian.Uint64(data[32:])
			check(refund <= gas*100, "fee refund")
			seen = true
			charged = gas*100 - refund
		}
		leaves[i] = hash("ContractEvent", r.block(start))
	}
	var empty [32]byte
	copy(empty[:], "ACCUMULATOR_PLACEHOLDER_HASH")
	for len(leaves) > 1 {
		if len(leaves)%2 != 0 {
			leaves = append(leaves, empty[:])
		}
		for j := 0; j < len(leaves); j += 2 {
			leaves[j/2] = hash("EventAccumulator", leaves[j], leaves[j+1])
		}
		leaves = leaves[:len(leaves)/2]
	}
	check(seen && bytes.Equal(leaves[0], expected), "event root")
	return charged
}
func (r *reader) writes(expected, pub []byte) []byte {
	r.get(32) // REST assertion is deliberately not the trust anchor.
	start := r.at
	r.match([]byte{0})
	path := join([]byte{1}, pub, []byte("\x03lot\x06Market\x00"))
	var market []byte
	for n := r.num(4096); n > 0; n-- {
		table := r.opt()
		owner, key := r.get(32), r.vec()
		op := r.num(5)
		var data []byte
		if op%3 != 2 {
			data = r.vec()
		}
		if op >= 3 {
			r.get(16 + 8*r.num(1))
		}
		if !table && bytes.Equal(owner, pub) && bytes.Equal(path, key) {
			check(market == nil && len(data) > 0, "market write")
			market = data
		}
	}
	check(len(market) > 0 && bytes.Equal(hash("WriteSet", r.block(start)), expected), "write hash")
	return market
}
func (r *reader) market(e Expect, code uint64) {
	r.match(arg(word(e.Pin)))
	r.match(arg(word(e.Charter)))
	r.get(64)
	members := map[string]bool{}
	for n := r.num(20); n > 0; n-- {
		k := hex.EncodeToString(r.get(32))
		check(!members[k], "duplicate member")
		members[k] = true
		r.match([]byte{32})
		r.get(32 + 16)
		r.opt()
		r.opt()
		r.get(24)
	}
	check(members[e.Seller] && members[e.Payer] && e.Seller != e.Payer, "counterparties")
	seen := map[string]bool{}
	for n := r.num(64); n > 0; n-- {
		r.match([]byte{32})
		id := hex.EncodeToString(r.get(32))
		check(!seen[id], "duplicate job")
		seen[id] = true
		if id != e.ID {
			r.get(32 + 32 + 33 + 9*8)
			continue
		}
		r.match(word(e.Payer))
		r.match(word(e.Seller))
		r.match(arg(word(e.Terms)))
		check(r.u() == e.Service && r.u() == e.A && r.u() == e.B && r.u() == e.Net+10000, "different agreement")
		r.u()
		check(r.u() == code && r.u() == 3, "not paid")
		r.get(16)
	}
	check(seen[e.ID], "missing job")
	r.get(56)
	r.done()
}
func dec(v uint64) string { return strconv.FormatUint(v, 10) }

// Verify requires the specific authenticated transaction hash plus terms from
// the local contract. A receipt certifies a payment, never a current balance.
func Verify(b []byte, e Expect) (out Receipt, err error) {
	defer func() {
		if p := recover(); p != nil {
			if msg, ok := p.(reject); ok {
				out = Receipt{}
				err = errors.New(string(msg))
				return
			}
			panic(p)
		}
	}()
	check(len(b) > 0 && len(b) <= MaxProof, "size")
	check(e.Net >= 110000 && e.Net <= 640000 && e.Service >= 1 && e.Service <= 2 && e.A >= 10 && e.A <= 89 && e.B >= 10 && e.B <= 89, "invalid terms")
	fields := []string{"offer", e.Pin, e.ID, e.Payer, e.Seller, dec(e.Service), dec(e.A), dec(e.B), dec(e.Net + 10000)}
	encoded, _ := json.Marshal(fields)
	terms := sha256.Sum256(encoded)
	check(fmt.Sprintf("%x", terms) == e.Terms, "offer digest")
	code := uint64(1)
	if e.A+e.B+2 > 100 {
		code = 2
	}
	r := reader{data: b}
	version := r.u()
	check(version >= e.MinVersion, "stale")
	start := r.at
	r.match([]byte{0})
	raw := r.at
	sender := word(e.Payer)
	pub := word(e.Publisher)
	r.match(sender)
	r.u()
	r.match([]byte{2})
	r.match(pub)
	r.match([]byte("\x03lot\x07consume\x00\x04"))
	for _, id := range []string{e.Pin, e.ID, e.Terms} {
		r.match([]byte{33})
		r.match(arg(word(id)))
	}
	r.match([]byte{8})
	r.match(le(code))
	check(r.u() == 10000 && r.u() == 100, "gas domain")
	r.u()
	r.match([]byte{4})
	msg := join(domain("RawTransaction"), r.block(raw))
	r.match([]byte{0})
	key, sig := r.vec(), r.vec()
	check(len(key) == 32 && len(sig) == 64 && bytes.Equal(sha(key, []byte{0}), sender) && ed25519.Verify(key, msg, sig), "transaction signature")
	tx := word(e.Hash)
	check(bytes.Equal(hash("Transaction", r.block(start)), tx), "transaction id")
	infoAt := r.at
	r.match([]byte{0})
	gas := r.u()
	check(gas <= 10000, "gas")
	r.match([]byte{0})
	r.match(tx)
	events, writes := r.get(32), r.get(32)
	for i := 0; i < 2; i++ {
		if r.opt() {
			r.get(32)
		}
	}
	info := r.block(infoAt)
	charged := r.events(events, gas)
	market := reader{data: r.writes(writes, pub)}
	root := hash("TransactionInfo", info)
	depth := r.num(63)
	for i := 0; i < depth; i++ {
		sibling := r.get(32)
		if version>>i&1 == 0 {
			root = hash("TransactionAccumulator", root, sibling)
		} else {
			root = hash("TransactionAccumulator", sibling, root)
		}
	}
	r.match(info)
	epoch := r.ledger(e.Waypoint, version, root, depth)
	market.market(e, code)
	return Receipt{e.Hash, e.ID, e.Seller, version, epoch, e.Net, charged}, nil
}

// Balance parses the native REST body losslessly. ALink string amounts
// and native JSON number responses have distinct wire representations.
func Balance(body []byte) (uint64, error) {
	s := string(bytes.Trim(body, " \r\n\t"))
	n, err := strconv.ParseUint(s, 10, 64)
	if err != nil || dec(n) != s {
		return 0, errors.New("invalid native balance")
	}
	return n, nil
}
