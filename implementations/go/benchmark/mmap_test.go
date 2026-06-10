package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestMmapReadOnly(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "ips.txt")
	input := []byte("192.168.1.1\n10.0.0.5\n")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	mapped, err := mmapReadOnly(path)
	if err != nil {
		t.Fatalf("mmapReadOnly: %v", err)
	}
	defer mapped.Close()

	if string(mapped.Bytes()) != string(input) {
		t.Fatalf("mapped bytes = %q, want %q", mapped.Bytes(), input)
	}
}

func TestMmapReadOnlyEmptyFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "empty.txt")
	if err := os.WriteFile(path, nil, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	mapped, err := mmapReadOnly(path)
	if err != nil {
		t.Fatalf("mmapReadOnly: %v", err)
	}
	defer mapped.Close()

	if len(mapped.Bytes()) != 0 {
		t.Fatalf("mapped len = %d, want 0", len(mapped.Bytes()))
	}
}
