package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
	"time"
)

func TestWriteBenchmarkResultJSON(t *testing.T) {
	cfg := cliConfig{variant: "local-hashset", workers: 4, format: "json"}
	result := benchmarkResult{
		fileBytes:            1 << 30,
		unique:               17,
		duration:             2 * time.Second,
		parseCollectDuration: 1250 * time.Millisecond,
		mergeCountDuration:   750 * time.Millisecond,
		resources: resourceStats{
			peakRSSKiB:      123,
			minorPageFaults: 45,
			majorPageFaults: 6,
		},
	}

	var output bytes.Buffer
	if err := writeBenchmarkResult(&output, cfg, result); err != nil {
		t.Fatalf("writeBenchmarkResult: %v", err)
	}

	var got benchmarkJSON
	if err := json.Unmarshal(output.Bytes(), &got); err != nil {
		t.Fatalf("decode JSON output: %v\n%s", err, output.String())
	}
	want := benchmarkJSON{
		Language:        "go",
		Variant:         "local-hashset",
		Workers:         4,
		FileBytes:       1 << 30,
		Unique:          17,
		DurationNS:      2_000_000_000,
		ParseCollectNS:  1_250_000_000,
		MergeCountNS:    750_000_000,
		ThroughputGiBS:  0.5,
		PeakRSSKiB:      123,
		MinorPageFaults: 45,
		MajorPageFaults: 6,
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("JSON row = %+v, want %+v", got, want)
	}

	var fields map[string]json.RawMessage
	if err := json.Unmarshal(output.Bytes(), &fields); err != nil {
		t.Fatalf("decode JSON fields: %v", err)
	}
	gotKeys := make([]string, 0, len(fields))
	for key := range fields {
		gotKeys = append(gotKeys, key)
	}
	sort.Strings(gotKeys)
	wantKeys := []string{
		"duration_ns",
		"file_bytes",
		"language",
		"major_page_faults",
		"merge_count_ns",
		"minor_page_faults",
		"parse_collect_ns",
		"peak_rss_kib",
		"throughput_gib_s",
		"unique",
		"variant",
		"workers",
	}
	if !reflect.DeepEqual(gotKeys, wantKeys) {
		t.Fatalf("JSON keys = %v, want %v", gotKeys, wantKeys)
	}
}

func TestWriteBenchmarkResultTextIncludesPreciseAndLegacyFields(t *testing.T) {
	cfg := cliConfig{variant: "local-hashset", workers: 1, format: "text"}
	result := benchmarkResult{
		fileBytes:            1 << 30,
		unique:               2,
		duration:             2 * time.Second,
		parseCollectDuration: time.Second,
		mergeCountDuration:   time.Second,
	}

	var output bytes.Buffer
	if err := writeBenchmarkResult(&output, cfg, result); err != nil {
		t.Fatalf("writeBenchmarkResult: %v", err)
	}

	for _, field := range []string{
		"duration_ns=2000000000",
		"parse_collect_ns=1000000000",
		"merge_count_ns=1000000000",
		"throughput_gib_s=0.500000000",
		"duration_ms=2000",
		"throughput_gb_s=0.5000",
	} {
		if !strings.Contains(output.String(), field+"\n") {
			t.Fatalf("text output missing %q:\n%s", field, output.String())
		}
	}
}

func TestStreamingHashSetRejectsMultipleWorkers(t *testing.T) {
	_, err := runBenchmark(cliConfig{
		variant: "streaming-hashset",
		workers: 2,
		file:    "not-opened",
		format:  "json",
	})
	if err == nil {
		t.Fatal("runBenchmark succeeded, want worker-count error")
	}
	if !strings.Contains(err.Error(), "exactly one worker") {
		t.Fatalf("runBenchmark error = %q, want worker-count error", err)
	}
}

func TestRunBenchmarkRejectsUnknownVariantBeforeOpeningFile(t *testing.T) {
	_, err := runBenchmark(cliConfig{
		variant: "unknown",
		workers: 1,
		file:    "not-opened",
		format:  "json",
	})
	if err == nil {
		t.Fatal("runBenchmark succeeded, want unknown-variant error")
	}
	if !strings.Contains(err.Error(), "unknown variant") {
		t.Fatalf("runBenchmark error = %q, want unknown-variant error", err)
	}
}

func TestRunStreamingHashSetHandlesBoundsCRLFAndMissingFinalNewline(t *testing.T) {
	path := filepath.Join(t.TempDir(), "ips.txt")
	input := []byte("0.0.0.0\r\n255.255.255.255\n0.0.0.0")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	unique, fileBytes, err := runStreamingHashSet(path)
	if err != nil {
		t.Fatalf("runStreamingHashSet: %v", err)
	}
	if unique != 2 {
		t.Fatalf("unique = %d, want 2", unique)
	}
	if fileBytes != int64(len(input)) {
		t.Fatalf("file bytes = %d, want %d", fileBytes, len(input))
	}
}

func TestRunStreamingHashSetReportsInvalidOffset(t *testing.T) {
	path := filepath.Join(t.TempDir(), "invalid.txt")
	input := []byte("0.0.0.0\n0000.2.3.4\n")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	_, _, err := runStreamingHashSet(path)
	if err == nil {
		t.Fatal("runStreamingHashSet succeeded, want error")
	}
	var parseErr localHashSetError
	if !errors.As(err, &parseErr) {
		t.Fatalf("error = %T, want localHashSetError", err)
	}
	if parseErr.byteOffset != len("0.0.0.0\n") {
		t.Fatalf("byte offset = %d, want %d", parseErr.byteOffset, len("0.0.0.0\n"))
	}
}

func TestRunStreamingHashSetRejectsOverlongLine(t *testing.T) {
	path := filepath.Join(t.TempDir(), "overlong.txt")
	input := []byte("000000000000000000.1.2.3\n")
	if err := os.WriteFile(path, input, 0o644); err != nil {
		t.Fatalf("write input: %v", err)
	}

	_, _, err := runStreamingHashSet(path)
	if err == nil {
		t.Fatal("runStreamingHashSet succeeded, want error")
	}
	if !strings.Contains(err.Error(), "exceeds 17 bytes") {
		t.Fatalf("error = %q, want overlong-line error", err)
	}
}
