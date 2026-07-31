package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func TestAppendIPv4Line(t *testing.T) {
	got := string(appendIPv4Line(nil, 0xc0a80101))
	want := "192.168.1.1\n"
	if got != want {
		t.Fatalf("appendIPv4Line() = %q, want %q", got, want)
	}
}

func TestAppendIPv4LineCoversSharedGoldenValues(t *testing.T) {
	data, err := os.ReadFile("../../tests/parser_golden.tsv")
	if err != nil {
		t.Fatalf("read shared golden cases: %v", err)
	}
	lines := strings.Split(strings.TrimSpace(string(data)), "\n")
	for lineNo, line := range lines[1:] {
		fields := strings.Split(line, "\t")
		if len(fields) != 4 {
			t.Fatalf("golden line %d has %d fields", lineNo+2, len(fields))
		}
		ok, err := strconv.ParseBool(fields[2])
		if err != nil {
			t.Fatalf("golden line %d ok: %v", lineNo+2, err)
		}
		if !ok {
			continue
		}
		value, err := strconv.ParseUint(fields[3], 16, 32)
		if err != nil {
			t.Fatalf("golden line %d value: %v", lineNo+2, err)
		}
		ip := uint32(value)
		want := fmt.Sprintf(
			"%d.%d.%d.%d\n",
			byte(ip>>24),
			byte(ip>>16),
			byte(ip>>8),
			byte(ip),
		)
		if got := string(appendIPv4Line(nil, ip)); got != want {
			t.Fatalf("golden %s generated %q, want %q", fields[0], got, want)
		}
	}
}

func TestGenerateUniformDeterministic(t *testing.T) {
	dir := t.TempDir()
	sizeGB := float64(2048) / bytesPerGB

	cfgA := generatorConfig{
		Output:       filepath.Join(dir, "a.txt"),
		SizeGB:       sizeGB,
		Unique:       8,
		Seed:         42,
		Distribution: "uniform",
	}
	cfgB := cfgA
	cfgB.Output = filepath.Join(dir, "b.txt")

	statsA, err := generate(cfgA)
	if err != nil {
		t.Fatalf("generate A: %v", err)
	}
	statsB, err := generate(cfgB)
	if err != nil {
		t.Fatalf("generate B: %v", err)
	}
	if statsA.WrittenBytes < statsA.TargetBytes {
		t.Fatalf("written bytes %d < target bytes %d", statsA.WrittenBytes, statsA.TargetBytes)
	}
	if statsB.WrittenBytes < statsB.TargetBytes {
		t.Fatalf("written bytes %d < target bytes %d", statsB.WrittenBytes, statsB.TargetBytes)
	}

	dataA, err := os.ReadFile(cfgA.Output)
	if err != nil {
		t.Fatalf("read A: %v", err)
	}
	dataB, err := os.ReadFile(cfgB.Output)
	if err != nil {
		t.Fatalf("read B: %v", err)
	}
	if !bytes.Equal(dataA, dataB) {
		t.Fatal("same seed and config produced different files")
	}
}

func TestGenerateSkewed(t *testing.T) {
	dir := t.TempDir()
	cfg := generatorConfig{
		Output:       filepath.Join(dir, "skewed.txt"),
		SizeGB:       float64(1024) / bytesPerGB,
		Unique:       32,
		Seed:         99,
		Distribution: "skewed",
	}

	stats, err := generate(cfg)
	if err != nil {
		t.Fatalf("generate: %v", err)
	}
	if stats.WrittenBytes < stats.TargetBytes {
		t.Fatalf("written bytes %d < target bytes %d", stats.WrittenBytes, stats.TargetBytes)
	}
}

func TestGenerateWritesEveryRequestedUniqueIP(t *testing.T) {
	dir := t.TempDir()
	cfg := generatorConfig{
		Output:       filepath.Join(dir, "exact.txt"),
		SizeGB:       float64(4096) / bytesPerGB,
		Unique:       17,
		Seed:         123,
		Distribution: "uniform",
	}

	stats, err := generate(cfg)
	if err != nil {
		t.Fatalf("generate: %v", err)
	}
	if stats.ActualUnique != cfg.Unique {
		t.Fatalf("actual unique = %d, want %d", stats.ActualUnique, cfg.Unique)
	}

	data, err := os.ReadFile(cfg.Output)
	if err != nil {
		t.Fatalf("read output: %v", err)
	}
	lines := strings.Fields(string(data))
	unique := map[string]struct{}{}
	for _, line := range lines {
		unique[line] = struct{}{}
	}
	if len(unique) != cfg.Unique {
		t.Fatalf("file unique count = %d, want %d", len(unique), cfg.Unique)
	}
}

func TestGenerateRejectsTargetTooSmallForUniqueSet(t *testing.T) {
	dir := t.TempDir()
	cfg := generatorConfig{
		Output:       filepath.Join(dir, "too-small.txt"),
		SizeGB:       float64(1) / bytesPerGB,
		Unique:       2,
		Seed:         42,
		Distribution: "uniform",
	}

	if _, err := generate(cfg); err == nil {
		t.Fatal("generate succeeded, want target-too-small error")
	}
	if _, err := os.Stat(cfg.Output); !os.IsNotExist(err) {
		t.Fatalf("output file exists after rejected config: err=%v", err)
	}
}

func TestGenerateWritesMetadataSidecar(t *testing.T) {
	dir := t.TempDir()
	cfg := generatorConfig{
		Output:       filepath.Join(dir, "with-metadata.txt"),
		SizeGB:       float64(1024) / bytesPerGB,
		Unique:       8,
		Seed:         7,
		Distribution: "uniform",
	}

	stats, err := generate(cfg)
	if err != nil {
		t.Fatalf("generate: %v", err)
	}
	if stats.MetadataPath != metadataPath(cfg.Output) {
		t.Fatalf("metadata path = %q, want %q", stats.MetadataPath, metadataPath(cfg.Output))
	}

	metadata, err := os.ReadFile(stats.MetadataPath)
	if err != nil {
		t.Fatalf("read metadata: %v", err)
	}
	text := string(metadata)
	data, err := os.ReadFile(cfg.Output)
	if err != nil {
		t.Fatalf("read generated dataset: %v", err)
	}
	digest := sha256.Sum256(data)
	for _, want := range []string{
		"schema_version=linerate.dataset/v1",
		"output=" + cfg.Output,
		fmt.Sprintf("sha256=%x", digest),
		"requested_unique=8",
		"actual_unique=8",
		"seed=7",
		"distribution=uniform",
		"status=ok",
	} {
		if !strings.Contains(text, want) {
			t.Fatalf("metadata missing %q:\n%s", want, text)
		}
	}

	incomplete, err := filepath.Glob(filepath.Join(dir, ".*.incomplete-*"))
	if err != nil {
		t.Fatalf("glob incomplete files: %v", err)
	}
	if len(incomplete) != 0 {
		t.Fatalf("successful generation left incomplete files: %v", incomplete)
	}
}

func TestValidateConfig(t *testing.T) {
	tests := []generatorConfig{
		{Output: "", SizeGB: 1, Unique: 1, Distribution: "uniform"},
		{Output: "out.txt", SizeGB: 0, Unique: 1, Distribution: "uniform"},
		{Output: "out.txt", SizeGB: 1, Unique: 0, Distribution: "uniform"},
		{Output: "out.txt", SizeGB: 1, Unique: 1, Distribution: "random"},
	}

	for _, test := range tests {
		if _, err := validateConfig(test); err == nil {
			t.Fatalf("validateConfig(%+v) succeeded, want error", test)
		}
	}
}
