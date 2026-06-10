package main

import (
	"flag"
	"fmt"
	"os"
	"time"
)

func main() {
	file := flag.String("file", "", "input file path")
	flag.Parse()
	if *file == "" {
		fmt.Fprintln(os.Stderr, "usage: go run . --file <path>")
		os.Exit(2)
	}

	fileBytes, unique, duration, err := run(*file)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	printResult("step04-byte-parser", fileBytes, unique, duration)
}

func run(path string) (int64, int, time.Duration, error) {
	mapped, err := mmapReadOnly(path)
	if err != nil {
		return 0, 0, 0, err
	}
	defer mapped.Close()

	data := mapped.Bytes()
	unique := make(map[uint32]struct{})
	lineStart := 0

	started := time.Now()
	for i, b := range data {
		if b == '\n' {
			if err := collectLine(unique, data[lineStart:i+1], lineStart); err != nil {
				return 0, 0, 0, err
			}
			lineStart = i + 1
		}
	}
	if lineStart < len(data) {
		if err := collectLine(unique, data[lineStart:], lineStart); err != nil {
			return 0, 0, 0, err
		}
	}

	return int64(len(data)), len(unique), time.Since(started), nil
}

func collectLine(unique map[uint32]struct{}, line []byte, byteOffset int) error {
	ip, ok := parseIPv4(line)
	if !ok {
		return fmt.Errorf("invalid IPv4 line at byte offset %d", byteOffset)
	}
	unique[ip] = struct{}{}
	return nil
}

func printResult(step string, fileBytes int64, unique int, duration time.Duration) {
	fmt.Printf("language=go\n")
	fmt.Printf("step=%s\n", step)
	fmt.Printf("file_bytes=%d\n", fileBytes)
	fmt.Printf("unique=%d\n", unique)
	fmt.Printf("duration_ms=%d\n", duration.Milliseconds())
	fmt.Printf("throughput_gb_s=%.4f\n", throughputGBS(fileBytes, duration))
}

func throughputGBS(fileBytes int64, duration time.Duration) float64 {
	if duration <= 0 {
		return 0
	}
	return (float64(fileBytes) / (1024 * 1024 * 1024)) / duration.Seconds()
}
