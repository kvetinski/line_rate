package main

import (
	"bytes"
	"os"
	"path/filepath"
	"testing"
)

func TestAppendIPv4Line(t *testing.T) {
	got := string(appendIPv4Line(nil, 0xc0a80101))
	want := "192.168.1.1\n"
	if got != want {
		t.Fatalf("appendIPv4Line() = %q, want %q", got, want)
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
