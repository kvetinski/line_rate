package main

import (
	"encoding/hex"
	"os"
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
	cases := readGoldenParserCases(t)

	for _, test := range cases {
		t.Run(test.name, func(t *testing.T) {
			got, ok := parseIPv4([]byte(test.input))
			if ok != test.ok {
				t.Fatalf("parseIPv4(%q) ok = %v, want %v", test.input, ok, test.ok)
			}
			if ok && got != test.want {
				t.Fatalf("parseIPv4(%q) = %#x, want %#x", test.input, got, test.want)
			}
		})
	}
}

type goldenParserCase struct {
	name  string
	input string
	ok    bool
	want  uint32
}

func readGoldenParserCases(t *testing.T) []goldenParserCase {
	t.Helper()

	data, err := os.ReadFile("../../../tests/parser_golden.tsv")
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

func unescapeGoldenInput(t *testing.T, lineNo int, value string) string {
	t.Helper()

	var builder strings.Builder
	for i := 0; i < len(value); i++ {
		if value[i] != '\\' {
			builder.WriteByte(value[i])
			continue
		}
		if i+1 >= len(value) {
			t.Fatalf("golden parser cases line %d has trailing escape", lineNo)
		}
		i++
		switch value[i] {
		case 'r':
			builder.WriteByte('\r')
		case 'n':
			builder.WriteByte('\n')
		case '\\':
			builder.WriteByte('\\')
		default:
			t.Fatalf("golden parser cases line %d has unsupported escape \\%c", lineNo, value[i])
		}
	}
	return builder.String()
}
