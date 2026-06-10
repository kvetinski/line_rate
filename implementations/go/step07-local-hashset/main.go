package main

import (
	"flag"
	"fmt"
	"os"
	"runtime"
	"time"
)

func main() {
	file := flag.String("file", "", "input file path")
	workers := flag.Int("workers", runtime.NumCPU(), "worker count")
	flag.Parse()
	if *file == "" || *workers <= 0 {
		fmt.Fprintln(os.Stderr, "usage: go run . --file <path> --workers <N>")
		os.Exit(2)
	}

	fileBytes, unique, duration, err := run(*file, *workers)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	printResult("step07-local-hashset", fileBytes, unique, duration)
}

func run(path string, workers int) (int64, int, time.Duration, error) {
	mapped, err := mmapReadOnly(path)
	if err != nil {
		return 0, 0, 0, err
	}
	defer mapped.Close()

	data := mapped.Bytes()
	started := time.Now()
	unique, err := runLocalHashSet(data, workers)
	if err != nil {
		return 0, 0, 0, err
	}

	return int64(len(data)), unique, time.Since(started), nil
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
