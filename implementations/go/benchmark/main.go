package main

import (
	"bufio"
	"encoding/json"
	"errors"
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
	format  string
}

func main() {
	cfg := parseCLI()

	result, err := runBenchmark(cfg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	if err := writeBenchmarkResult(os.Stdout, cfg, result); err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}
}

func parseCLI() cliConfig {
	cfg := cliConfig{}
	flag.StringVar(&cfg.variant, "variant", "", "variant: atomic-bitmap, local-bitmap, local-hashset, or streaming-hashset")
	flag.IntVar(&cfg.workers, "workers", 0, "worker count")
	flag.StringVar(&cfg.file, "file", "", "input file path")
	flag.StringVar(&cfg.format, "format", "text", "output format: text or json")
	flag.Parse()

	if cfg.variant == "" || cfg.workers <= 0 || cfg.file == "" {
		fmt.Fprintln(os.Stderr, "usage: ipdedup-go --variant atomic-bitmap|local-bitmap|local-hashset|streaming-hashset --workers <N> --file <path> [--format text|json]")
		os.Exit(2)
	}
	if cfg.format != "text" && cfg.format != "json" {
		fmt.Fprintln(os.Stderr, "--format must be text or json")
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

type benchmarkJSON struct {
	Language        string  `json:"language"`
	Variant         string  `json:"variant"`
	Workers         int     `json:"workers"`
	FileBytes       int64   `json:"file_bytes"`
	Unique          int     `json:"unique"`
	DurationNS      int64   `json:"duration_ns"`
	ParseCollectNS  int64   `json:"parse_collect_ns"`
	MergeCountNS    int64   `json:"merge_count_ns"`
	ThroughputGiBS  float64 `json:"throughput_gib_s"`
	PeakRSSKiB      int64   `json:"peak_rss_kib"`
	MinorPageFaults int64   `json:"minor_page_faults"`
	MajorPageFaults int64   `json:"major_page_faults"`
}

func writeBenchmarkResult(w io.Writer, cfg cliConfig, result benchmarkResult) error {
	if cfg.format == "json" {
		row := benchmarkJSON{
			Language:        "go",
			Variant:         cfg.variant,
			Workers:         cfg.workers,
			FileBytes:       result.fileBytes,
			Unique:          result.unique,
			DurationNS:      result.duration.Nanoseconds(),
			ParseCollectNS:  result.parseCollectDuration.Nanoseconds(),
			MergeCountNS:    result.mergeCountDuration.Nanoseconds(),
			ThroughputGiBS:  throughputGiBS(result.fileBytes, result.duration),
			PeakRSSKiB:      result.resources.peakRSSKiB,
			MinorPageFaults: result.resources.minorPageFaults,
			MajorPageFaults: result.resources.majorPageFaults,
		}
		encoder := json.NewEncoder(w)
		encoder.SetEscapeHTML(false)
		return encoder.Encode(row)
	}

	throughput := throughputGiBS(result.fileBytes, result.duration)
	_, err := fmt.Fprintf(
		w,
		"language=go\nvariant=%s\nworkers=%d\nfile_bytes=%d\nunique=%d\nduration_ns=%d\nparse_collect_ns=%d\nmerge_count_ns=%d\nduration_ms=%d\nparse_collect_ms=%d\nmerge_count_ms=%d\nthroughput_gib_s=%.9f\nthroughput_gb_s=%.4f\npeak_rss_kib=%d\nminor_page_faults=%d\nmajor_page_faults=%d\n",
		cfg.variant,
		cfg.workers,
		result.fileBytes,
		result.unique,
		result.duration.Nanoseconds(),
		result.parseCollectDuration.Nanoseconds(),
		result.mergeCountDuration.Nanoseconds(),
		result.duration.Milliseconds(),
		result.parseCollectDuration.Milliseconds(),
		result.mergeCountDuration.Milliseconds(),
		throughput,
		throughput,
		result.resources.peakRSSKiB,
		result.resources.minorPageFaults,
		result.resources.majorPageFaults,
	)
	return err
}

func runBenchmark(cfg cliConfig) (benchmarkResult, error) {
	switch cfg.variant {
	case "streaming-hashset":
		if cfg.workers != 1 {
			return benchmarkResult{}, fmt.Errorf("streaming-hashset requires exactly one worker")
		}
		return runStreamingBenchmark(cfg)
	case "atomic-bitmap", "local-bitmap", "local-hashset":
		// Continue with the mmap-backed variants below.
	default:
		return benchmarkResult{}, fmt.Errorf("unknown variant %q", cfg.variant)
	}

	mapped, err := mmapReadOnly(cfg.file)
	if err != nil {
		return benchmarkResult{}, err
	}

	start := time.Now()
	variantResult, err := runVariant(cfg.variant, mapped.Bytes(), cfg.workers)
	duration := time.Since(start)
	if err != nil {
		_ = mapped.Close()
		return benchmarkResult{}, err
	}

	result := benchmarkResult{
		fileBytes:            int64(len(mapped.Bytes())),
		unique:               variantResult.unique,
		duration:             duration,
		parseCollectDuration: variantResult.parseCollectDuration,
		mergeCountDuration:   variantResult.mergeCountDuration,
		resources:            readResourceStats(),
	}
	if err := mapped.Close(); err != nil {
		return benchmarkResult{}, fmt.Errorf("close mmap: %w", err)
	}
	return result, nil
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
		line, err := reader.ReadSlice('\n')
		if errors.Is(err, bufio.ErrBufferFull) {
			fileBytes += int64(len(line))
			return 0, fileBytes, fmt.Errorf(
				"IPv4 line at byte offset %d exceeds %d bytes",
				byteOffset,
				maxIPv4LineBytes,
			)
		}
		if len(line) > 0 {
			fileBytes += int64(len(line))
			if len(line) > maxIPv4LineBytes {
				return 0, fileBytes, fmt.Errorf(
					"IPv4 line at byte offset %d exceeds %d bytes",
					byteOffset,
					maxIPv4LineBytes,
				)
			}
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

func throughputGiBS(fileBytes int64, duration time.Duration) float64 {
	if duration <= 0 {
		return 0
	}
	return (float64(fileBytes) / (1024 * 1024 * 1024)) / duration.Seconds()
}
