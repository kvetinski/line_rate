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

func TestMmapReadOnlyReportsMissingFile(t *testing.T) {
	path := filepath.Join(t.TempDir(), "missing.txt")

	if _, err := mmapReadOnly(path); !os.IsNotExist(err) {
		t.Fatalf("mmapReadOnly error = %v, want not-exist error", err)
	}
}

func TestMmapReadOnlyRejectsNonRegularFile(t *testing.T) {
	if _, err := mmapReadOnly(t.TempDir()); err == nil {
		t.Fatal("mmapReadOnly directory succeeded, want error")
	}
}

func TestMmapCloseIsIdempotentAndInvalidatesView(t *testing.T) {
	path := filepath.Join(t.TempDir(), "ips.txt")
	if err := os.WriteFile(path, []byte("0.0.0.0\n"), 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	mapped, err := mmapReadOnly(path)
	if err != nil {
		t.Fatalf("mmapReadOnly: %v", err)
	}
	if err := mapped.Close(); err != nil {
		t.Fatalf("first Close: %v", err)
	}
	if len(mapped.Bytes()) != 0 {
		t.Fatalf("mapped bytes remain visible after Close: %q", mapped.Bytes())
	}
	if err := mapped.Close(); err != nil {
		t.Fatalf("second Close: %v", err)
	}
}

func TestCheckedMmapSizeRejectsNegativeSize(t *testing.T) {
	if _, err := checkedMmapSize(-1); err == nil {
		t.Fatal("checkedMmapSize(-1) succeeded, want error")
	}
}
