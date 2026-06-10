package main

import (
	"flag"
	"fmt"
	"os"
	"time"
)

type cliConfig struct {
	variant string
	workers int
	file    string
}

func main() {
	cfg := parseCLI()

	result, err := runBenchmark(cfg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	fmt.Printf("language=go\n")
	fmt.Printf("variant=%s\n", cfg.variant)
	fmt.Printf("workers=%d\n", cfg.workers)
	fmt.Printf("file_bytes=%d\n", result.fileBytes)
	fmt.Printf("unique=%d\n", result.unique)
	fmt.Printf("duration_ms=%d\n", result.duration.Milliseconds())
	fmt.Printf("throughput_gb_s=%.4f\n", throughputGBS(result.fileBytes, result.duration))
}

func parseCLI() cliConfig {
	cfg := cliConfig{}
	flag.StringVar(&cfg.variant, "variant", "", "variant: atomic-bitmap, local-bitmap, or local-hashset")
	flag.IntVar(&cfg.workers, "workers", 0, "worker count")
	flag.StringVar(&cfg.file, "file", "", "input file path")
	flag.Parse()

	if cfg.variant == "" || cfg.workers <= 0 || cfg.file == "" {
		fmt.Fprintln(os.Stderr, "usage: ipdedup-go --variant atomic-bitmap|local-bitmap|local-hashset --workers <N> --file <path>")
		os.Exit(2)
	}

	return cfg
}

type benchmarkResult struct {
	fileBytes int64
	unique    int
	duration  time.Duration
}

func runBenchmark(cfg cliConfig) (benchmarkResult, error) {
	mapped, err := mmapReadOnly(cfg.file)
	if err != nil {
		return benchmarkResult{}, err
	}
	defer mapped.Close()

	start := time.Now()
	unique, err := runVariant(cfg.variant, mapped.Bytes(), cfg.workers)
	duration := time.Since(start)
	if err != nil {
		return benchmarkResult{}, err
	}

	return benchmarkResult{
		fileBytes: int64(len(mapped.Bytes())),
		unique:    unique,
		duration:  duration,
	}, nil
}

func runVariant(variant string, data []byte, workers int) (int, error) {
	switch variant {
	case "atomic-bitmap":
		return runAtomicBitmap(data, workers)
	case "local-bitmap":
		return runLocalBitmap(data, workers)
	case "local-hashset":
		return runLocalHashSet(data, workers)
	default:
		return 0, fmt.Errorf("unknown variant %q", variant)
	}
}

func throughputGBS(fileBytes int64, duration time.Duration) float64 {
	if duration <= 0 {
		return 0
	}
	return (float64(fileBytes) / (1024 * 1024 * 1024)) / duration.Seconds()
}
