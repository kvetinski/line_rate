package main

import (
	"bufio"
	"flag"
	"fmt"
	"io"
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
	fmt.Printf("parse_collect_ms=%d\n", result.parseCollectDuration.Milliseconds())
	fmt.Printf("merge_count_ms=%d\n", result.mergeCountDuration.Milliseconds())
	fmt.Printf("throughput_gb_s=%.4f\n", throughputGBS(result.fileBytes, result.duration))
	fmt.Printf("peak_rss_kib=%d\n", result.resources.peakRSSKiB)
	fmt.Printf("minor_page_faults=%d\n", result.resources.minorPageFaults)
	fmt.Printf("major_page_faults=%d\n", result.resources.majorPageFaults)
}

func parseCLI() cliConfig {
	cfg := cliConfig{}
	flag.StringVar(&cfg.variant, "variant", "", "variant: atomic-bitmap, local-bitmap, local-hashset, or streaming-hashset")
	flag.IntVar(&cfg.workers, "workers", 0, "worker count")
	flag.StringVar(&cfg.file, "file", "", "input file path")
	flag.Parse()

	if cfg.variant == "" || cfg.workers <= 0 || cfg.file == "" {
		fmt.Fprintln(os.Stderr, "usage: ipdedup-go --variant atomic-bitmap|local-bitmap|local-hashset|streaming-hashset --workers <N> --file <path>")
		os.Exit(2)
	}

	return cfg
}

type benchmarkResult struct {
	fileBytes            int64
	unique               int
	duration             time.Duration
	parseCollectDuration time.Duration
	mergeCountDuration   time.Duration
	resources            resourceStats
}

func runBenchmark(cfg cliConfig) (benchmarkResult, error) {
	if cfg.variant == "streaming-hashset" {
		return runStreamingBenchmark(cfg)
	}

	mapped, err := mmapReadOnly(cfg.file)
	if err != nil {
		return benchmarkResult{}, err
	}
	defer mapped.Close()

	start := time.Now()
	variantResult, err := runVariant(cfg.variant, mapped.Bytes(), cfg.workers)
	duration := time.Since(start)
	if err != nil {
		return benchmarkResult{}, err
	}

	return benchmarkResult{
		fileBytes:            int64(len(mapped.Bytes())),
		unique:               variantResult.unique,
		duration:             duration,
		parseCollectDuration: variantResult.parseCollectDuration,
		mergeCountDuration:   variantResult.mergeCountDuration,
		resources:            readResourceStats(),
	}, nil
}

type variantResult struct {
	unique               int
	parseCollectDuration time.Duration
	mergeCountDuration   time.Duration
}

func runVariant(variant string, data []byte, workers int) (variantResult, error) {
	switch variant {
	case "atomic-bitmap":
		return runAtomicBitmap(data, workers)
	case "local-bitmap":
		return runLocalBitmap(data, workers)
	case "local-hashset":
		return runLocalHashSet(data, workers)
	default:
		return variantResult{}, fmt.Errorf("unknown variant %q", variant)
	}
}

func runStreamingBenchmark(cfg cliConfig) (benchmarkResult, error) {
	start := time.Now()
	unique, fileBytes, err := runStreamingHashSet(cfg.file)
	duration := time.Since(start)
	if err != nil {
		return benchmarkResult{}, err
	}

	return benchmarkResult{
		fileBytes:            fileBytes,
		unique:               unique,
		duration:             duration,
		parseCollectDuration: duration,
		mergeCountDuration:   0,
		resources:            readResourceStats(),
	}, nil
}

func runStreamingHashSet(path string) (int, int64, error) {
	file, err := os.Open(path)
	if err != nil {
		return 0, 0, err
	}
	defer file.Close()

	set := make(map[uint32]struct{})
	reader := bufio.NewReaderSize(file, 4*1024*1024)
	var fileBytes int64
	var byteOffset int

	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			fileBytes += int64(len(line))
			ip, ok := parseIPv4(line)
			if !ok {
				return 0, fileBytes, localHashSetError{byteOffset: byteOffset}
			}
			set[ip] = struct{}{}
			byteOffset += len(line)
		}
		if err != nil {
			if err == io.EOF {
				break
			}
			return 0, fileBytes, err
		}
	}

	return len(set), fileBytes, nil
}

func throughputGBS(fileBytes int64, duration time.Duration) float64 {
	if duration <= 0 {
		return 0
	}
	return (float64(fileBytes) / (1024 * 1024 * 1024)) / duration.Seconds()
}
