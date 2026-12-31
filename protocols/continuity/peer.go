// SPDX-License-Identifier: Apache-2.0
// Disposable ALink/22 bilateral participant. No arbitrary signature endpoint.
package main

import (
	"bufio"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"
)

func require(b bool) {
	if !b {
		panic("refused")
	}
}
func number(s string, l, h int) int {
	v, e := strconv.Atoi(s)
	require(e == nil && strconv.Itoa(v) == s && v >= l && v <= h)
	return v
}
func bytes(v any) []byte { b, e := json.Marshal(v); require(e == nil); return b }
func main() {
	require(len(os.Args) == 4)
	role, domain, tariff := os.Args[1], os.Args[2], os.Args[3]
	d, e := hex.DecodeString(domain)
	require(e == nil && len(d) == 32 && hex.EncodeToString(d) == domain)
	buyer := role == "east" || role == "west"
	require(buyer || role == "forge" || role == "mill" || role == "entrant")
	pk, sk, e := ed25519.GenerateKey(rand.Reader)
	require(e == nil)
	log, e := os.OpenFile(role+".journal", os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	require(e == nil)
	defer log.Close()
	fmt.Println(hex.EncodeToString(pk))
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 4096), 4096)
	seen := map[string]string{}
	used := 0
	for scanner.Scan() {
		var m []string
		require(json.Unmarshal(scanner.Bytes(), &m) == nil && len(m) == 11 && string(bytes(m)) == scanner.Text())
		require(m[0] == "AL22" && m[2] == domain && (m[3] == "direct" || m[3] == "central" || m[3] == "replicated"))
		require((m[4] == "east" || m[4] == "west") && (m[5] == "forge" || m[5] == "mill" || m[5] == "entrant"))
		lot := number(m[6], 0, 5)
		require(m[5] != "entrant" || lot > 0)
		a := number(m[7], 10, 82)
		b := number(m[8], 10, 82)
		require(a+b <= 92)
		price := number(m[9], 240000, 900000)
		slot := m[4] + "." + m[6]
		terms := string(bytes(m[2:10]))
		require(m[10] == "")
		if buyer {
			require(m[4] == role)
			if m[1] == "reserve" {
				if seen[slot] == "" {
					used += price
					require(used <= 1000000)
					seen[slot] = terms
				}
			} else {
				require(m[1] == "accept")
			}
			require(seen[slot] == terms)
		} else {
			require(m[5] == role && m[9] == tariff)
			if m[1] == "quote" {
				seen[slot+m[3]] = terms
			} else {
				require(m[1] == "deliver" && seen[slot+m[3]] == terms)
			}
		}
		if m[1] == "deliver" || m[1] == "accept" {
			left, right := a+2, b+4
			require(left+right+2 <= 100)
			m[10] = strings.Repeat("01", left-2) + strings.Repeat("02", right-4)
		}
		msg := bytes(m)
		sig := hex.EncodeToString(ed25519.Sign(sk, msg))
		_, e = fmt.Fprintf(log, "%s %s\n", msg, sig)
		require(e == nil && log.Sync() == nil)
		fmt.Printf("%s %s\n", msg, sig)
	}
	require(scanner.Err() == nil)
}
