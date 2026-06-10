package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestParseIPv4(t *testing.T) {
	tests := []struct {
		line string
		want uint32
		ok   bool
	}{
		{line: "192.168.1.1\n", want: 0xc0a80101, ok: true},
		{line: "10.0.0.5", want: 0x0a000005, ok: true},
		{line: "255.255.255.255\r\n", want: 0xffffffff, ok: true},
		{line: "", ok: false},
		{line: "1.2.3", ok: false},
		{line: "1.2.3.4.5", ok: false},
		{line: "1.2.3.256", ok: false},
		{line: "1.2..4", ok: false},
		{line: "1.2.a.4", ok: false},
	}

	for _, test := range tests {
		got, ok := parseIPv4([]byte(test.line))
		if ok != test.ok {
			t.Fatalf("parseIPv4(%q) ok = %v, want %v", test.line, ok, test.ok)
		}
		if ok && got != test.want {
			t.Fatalf("parseIPv4(%q) = %#x, want %#x", test.line, got, test.want)
		}
	}
}

func TestValidateFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "ips.txt")
	input := []byte("192.168.1.1\n10.0.0.5\n192.168.1.1\n")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	result, err := validateFile(path)
	if err != nil {
		t.Fatalf("validateFile: %v", err)
	}
	if result.Unique != 2 {
		t.Fatalf("unique = %d, want 2", result.Unique)
	}
	if result.Lines != 3 {
		t.Fatalf("lines = %d, want 3", result.Lines)
	}
}

func TestValidateFileRejectsInvalidLine(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "bad.txt")
	input := []byte("192.168.1.1\n999.0.0.1\n")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	if _, err := validateFile(path); err == nil {
		t.Fatal("validateFile succeeded, want error")
	}
}
