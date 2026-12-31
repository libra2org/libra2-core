package agentverify

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestBalance(t *testing.T) {
	for _, n := range []string{"0", "9007199254740993", "18446744073709551615"} {
		if v, e := Balance([]byte(" \n" + n)); e != nil || dec(v) != n {
			t.Fatal(n)
		}
	}
	for _, n := range []string{"", "00", "01", "-0", "-1", "1.0", "1e3", "18446744073709551616", "true", "null", "\"1\""} {
		if _, e := Balance([]byte(n)); e == nil {
			t.Fatal(n)
		}
	}
}
func TestCanonicalLength(t *testing.T) {
	for _, b := range [][]byte{{128, 0}, {129, 128, 0}, {255, 255, 255, 255, 16}, {0x80}} {
		func() {
			defer func() {
				if _, ok := recover().(reject); !ok {
					t.Fatal("accepted invalid length")
				}
			}()
			(&reader{data: b}).num(0xffffffff)
		}()
	}
}
func TestProofInputs(t *testing.T) {
	if _, err := Verify(make([]byte, MaxProof+1), Expect{}); err == nil {
		t.Fatal("oversize")
	}
	if _, err := Verify(nil, Expect{}); err == nil {
		t.Fatal("missing proof")
	}
}

// Fixtures are private, independently retained payment expectations and receipts.
func TestExports(t *testing.T) {
	d := os.Getenv("ALINK_RECEIPTS")
	if d == "" {
		t.Skip("set ALINK_RECEIPTS to a private directory of paired files")
	}
	files, err := filepath.Glob(filepath.Join(d, "*.bcs"))
	if err != nil || len(files) == 0 {
		t.Fatal("no receipts")
	}
	for _, file := range files {
		raw, err := os.ReadFile(file)
		if err != nil {
			t.Fatal(err)
		}
		expected, err := os.ReadFile(file[:len(file)-4] + ".json")
		if err != nil {
			t.Fatal(err)
		}
		var e Expect
		if json.Unmarshal(expected, &e) != nil {
			t.Fatal("expected terms")
		}
		v, err := Verify(raw, e)
		if err != nil || v.Net != e.Net || v.Earner != e.Seller || v.PaidVersion != e.MinVersion {
			t.Fatal(file, err)
		}
		kind := ""
		fail := func(blob []byte, ex Expect) {
			if _, err := Verify(blob, ex); err == nil {
				t.Fatal("invalid proof accepted", kind, file)
			}
		}
		for _, field := range []string{"pin", "waypoint", "charter", "publisher", "hash", "id", "payer", "seller", "terms", "minVersion", "net", "service", "a", "b"} {
			var m map[string]json.RawMessage
			if json.Unmarshal(expected, &m) != nil {
				t.Fatal("fixture")
			}
			if field == "minVersion" {
				m[field] = json.RawMessage(dec(e.MinVersion + 1))
			} else if m[field][0] == '"' {
				s := m[field]
				i := len(s) - 2
				if s[i] == '0' {
					s[i] = '1'
				} else {
					s[i] = '0'
				}
			} else {
				m[field] = json.RawMessage("0")
			}
			b, _ := json.Marshal(m)
			var ex Expect
			if json.Unmarshal(b, &ex) != nil {
				t.Fatal(field)
			}
			kind = field
			fail(raw, ex)
		}
		for _, i := range []int{8, 41, len(raw) / 2, len(raw) - 1} {
			x := append([]byte(nil), raw...)
			x[i] ^= 1
			kind = dec(uint64(i))
			fail(x, e)
		}
		fail(raw[:len(raw)-1], e)
		fail(append(raw, 1), e)
	}
	t.Logf("%d valid and %d invalid cases", len(files), 20*len(files))
}
