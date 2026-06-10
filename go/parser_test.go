package main

import "testing"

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
