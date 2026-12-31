// Independent post-settlement product consumer. Expects authenticated records
// from the proof reader. No network, signer, or authority to settle.
package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
)

type job struct {
	ID, Parent, Owner, Worker, Supplier, Root                                  string
	A, B, Stage, Lot, State, Price, Result, Right, Generation, Expires, Review int
}
type artifact struct {
	Product, Owner, Raster           string
	Lot, Useful, Offcut, Kerf, Scrap int
}
type batch struct {
	Jobs         []job
	Products     []artifact
	OperatorFees int
}

func valid(s string) bool {
	v, err := hex.DecodeString(s)
	return err == nil && len(v) == 32 && hex.EncodeToString(v) == s && !bytes.Equal(v, make([]byte, 32))
}
func accept(b batch) bool {
	if len(b.Jobs) > 96 || len(b.Products) > 6*12 {
		return false
	}
	seen := map[string]job{}
	used := map[string]bool{}
	products := map[string]artifact{}
	fees := 0
	for _, j := range b.Jobs {
		if _, found := seen[j.ID]; found {
			return false
		}
		if !valid(j.ID) || !valid(j.Owner) || !valid(j.Root) || !valid(j.Supplier) || !valid(j.Worker) || j.Root == j.Supplier || j.A < 10 || j.B < 10 || j.A > 82 || j.B > 82 || j.A+j.B > 92 || j.Lot < 0 || j.Lot >= 6 || j.Price < 120000 || j.Price > 450000 || j.Generation < 1 || j.Generation > 2 {
			return false
		}
		parent, found := seen[j.Parent]
		key := j.Parent
		if j.Stage == 1 {
			if j.Parent != hex.EncodeToString(make([]byte, 32)) || j.Owner != j.Root {
				return false
			}
			key = fmt.Sprintf("%s/%d", j.Owner, j.Lot)
		} else {
			if !found || parent.State != 4 || parent.Stage+1 != j.Stage || parent.Lot != j.Lot || parent.Owner != j.Owner || parent.A != j.A || parent.B != j.B {
				return false
			}
			if j.Stage == 2 {
				if j.Root != parent.Supplier {
					return false
				}
			} else if j.Stage != 3 || j.Root != j.Owner || parent.Root != j.Supplier {
				return false
			}
		}
		if used[key] || j.Expires <= 0 {
			return false
		}
		seen[j.ID] = j
		if j.State == 5 && j.Review == 0 {
			if j.Result != 0 || j.Right != 0 {
				return false
			}
			continue
		}
		used[key] = true
		if j.Review < j.Expires-22 || j.Review > j.Expires+18 {
			return false
		}
		want := [3][2]int{{j.A + 2, j.B + 4}, {j.A, j.B}, {j.A, j.A + j.B}}
		correct := want[j.Stage-1] == [2]int{j.Result, j.Right}
		if j.State == 5 && !correct {
			continue
		}
		if j.State != 4 || !correct {
			return false
		}
		fees += 40000
		if j.Stage == 3 {
			pieces := append(bytes.Repeat([]byte{1}, j.A), bytes.Repeat([]byte{2}, j.B)...)
			products[j.ID] = artifact{j.ID, j.Owner, hex.EncodeToString(pieces), j.Lot, len(pieces), 92 - len(pieces), 2, 6}
		}
	}
	for _, p := range b.Products {
		if x, found := products[p.Product]; !found || x != p {
			return false
		}
		delete(products, p.Product)
	}
	return len(products) == 0 && fees == b.OperatorFees
}
func main() {
	reader := json.NewDecoder(io.LimitReader(os.Stdin, 16<<20))
	reader.DisallowUnknownFields()
	var rows []batch
	if reader.Decode(&rows) != nil || reader.Decode(new(any)) != io.EOF || len(rows) == 0 || len(rows) > 128 {
		os.Exit(2)
	}
	for _, row := range rows {
		fmt.Println(accept(row))
	}
}
