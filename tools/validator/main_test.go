package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
	"strconv"
	"strings"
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

func TestParseIPv4GoldenCases(t *testing.T) {
	for _, test := range readGoldenParserCases(t) {
		t.Run(test.name, func(t *testing.T) {
			got, ok := parseIPv4(test.input)
			if ok != test.ok {
				t.Fatalf("parseIPv4(%q) ok = %v, want %v", test.input, ok, test.ok)
			}
			if ok && got != test.want {
				t.Fatalf("parseIPv4(%q) = %#x, want %#x", test.input, got, test.want)
			}
		})
	}
}

func TestParseIPv4DeterministicRoundTrip(t *testing.T) {
	values := []uint32{0, 1, 0x01020304, 0xffffffff}
	state := uint32(0x6d2b79f5)
	for range 10_000 {
		state ^= state << 13
		state ^= state >> 17
		state ^= state << 5
		values = append(values, state)
	}

	for _, want := range values {
		input := appendIPv4ForTest(nil, want)
		got, ok := parseIPv4(input)
		if !ok || got != want {
			t.Fatalf("parseIPv4(%q) = %#08x, %v; want %#08x, true", input, got, ok, want)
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
	sum := sha256.Sum256(input)
	if want := hex.EncodeToString(sum[:]); result.SHA256 != want {
		t.Fatalf("sha256 = %s, want %s", result.SHA256, want)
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

func TestValidateFileReportsOverlongLine(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "overlong.txt")
	input := bytes.Repeat([]byte{'0'}, 4*1024*1024+1)
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	_, err := validateFile(path)
	if err == nil {
		t.Fatal("validateFile succeeded, want error")
	}
	if !strings.Contains(err.Error(), "line 1 is too long") {
		t.Fatalf("validateFile error = %q, want line 1 too long", err)
	}
}

func TestValidateFileReportsShortOverlongLine(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "overlong.txt")
	if err := os.WriteFile(path, []byte("000000000000000000.1.2.3\n"), 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	_, err := validateFile(path)
	if err == nil {
		t.Fatal("validateFile succeeded, want error")
	}
	if !strings.Contains(err.Error(), "line 1 is too long") {
		t.Fatalf("validateFile error = %q, want line 1 too long", err)
	}
}

type goldenParserCase struct {
	name  string
	input []byte
	ok    bool
	want  uint32
}

func readGoldenParserCases(t *testing.T) []goldenParserCase {
	t.Helper()

	data, err := os.ReadFile("../../tests/parser_golden.tsv")
	if err != nil {
		t.Fatalf("read golden parser cases: %v", err)
	}

	lines := strings.Split(strings.TrimRight(string(data), "\n"), "\n")
	if len(lines) < 2 {
		t.Fatal("golden parser cases file has no cases")
	}

	cases := make([]goldenParserCase, 0, len(lines)-1)
	for lineNo, line := range lines[1:] {
		fields := strings.Split(line, "\t")
		if len(fields) != 4 {
			t.Fatalf("golden parser cases line %d has %d fields, want 4", lineNo+2, len(fields))
		}

		ok, err := strconv.ParseBool(fields[2])
		if err != nil {
			t.Fatalf("golden parser cases line %d has invalid ok field: %v", lineNo+2, err)
		}
		wantBytes, err := hex.DecodeString(fields[3])
		if err != nil {
			t.Fatalf("golden parser cases line %d has invalid want_hex: %v", lineNo+2, err)
		}
		if len(wantBytes) != 4 {
			t.Fatalf("golden parser cases line %d want_hex decodes to %d bytes, want 4", lineNo+2, len(wantBytes))
		}

		cases = append(cases, goldenParserCase{
			name:  fields[0],
			input: unescapeGoldenInput(t, lineNo+2, fields[1]),
			ok:    ok,
			want:  uint32(wantBytes[0])<<24 | uint32(wantBytes[1])<<16 | uint32(wantBytes[2])<<8 | uint32(wantBytes[3]),
		})
	}

	return cases
}

func unescapeGoldenInput(t *testing.T, lineNo int, value string) []byte {
	t.Helper()

	var result []byte
	for i := 0; i < len(value); i++ {
		if value[i] != '\\' {
			result = append(result, value[i])
			continue
		}
		if i+1 >= len(value) {
			t.Fatalf("golden parser cases line %d has trailing escape", lineNo)
		}
		i++
		switch value[i] {
		case 'r':
			result = append(result, '\r')
		case 'n':
			result = append(result, '\n')
		case 't':
			result = append(result, '\t')
		case '0':
			result = append(result, 0)
		case '\\':
			result = append(result, '\\')
		case 'x':
			if i+2 >= len(value) {
				t.Fatalf("golden parser cases line %d has short hex escape", lineNo)
			}
			decoded, err := hex.DecodeString(value[i+1 : i+3])
			if err != nil {
				t.Fatalf("golden parser cases line %d has invalid hex escape: %v", lineNo, err)
			}
			result = append(result, decoded[0])
			i += 2
		default:
			t.Fatalf("golden parser cases line %d has unsupported escape \\%c", lineNo, value[i])
		}
	}
	return result
}

func appendIPv4ForTest(dst []byte, ip uint32) []byte {
	dst = strconv.AppendUint(dst, uint64(byte(ip>>24)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip>>16)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip>>8)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip)), 10)
	return dst
}
