// SPDX-License-Identifier: Apache-2.0
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"libra2.local/agentverify"
	"os"
)

func run() error {
	if len(os.Args) != 3 {
		return fmt.Errorf("usage: receipt PROOF.bcs EXPECTED.json")
	}
	f, err := os.Open(os.Args[2])
	if err != nil {
		return err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > 8192 {
		return fmt.Errorf("expected terms file")
	}
	var e agentverify.Expect
	d := json.NewDecoder(f)
	d.DisallowUnknownFields()
	if err = d.Decode(&e); err != nil || d.Decode(&struct{}{}) != io.EOF {
		return fmt.Errorf("invalid expected terms")
	}
	p, err := os.Open(os.Args[1])
	if err != nil {
		return err
	}
	defer p.Close()
	raw, err := io.ReadAll(io.LimitReader(p, agentverify.MaxProof+1))
	if err != nil {
		return err
	}
	result, err := agentverify.Verify(raw, e)
	if err != nil {
		return err
	}
	return json.NewEncoder(os.Stdout).Encode(result)
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
