package main

import (
	"bufio"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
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

	printResult("step02-buffered", fileBytes, unique, duration)
}

func run(path string) (int64, int, time.Duration, error) {
	file, err := os.Open(path)
	if err != nil {
		return 0, 0, 0, err
	}
	defer file.Close()

	info, err := file.Stat()
	if err != nil {
		return 0, 0, 0, err
	}

	reader := bufio.NewReaderSize(file, 1<<20)
	unique := make(map[string]struct{})

	started := time.Now()
	for {
		line, err := reader.ReadString('\n')
		if len(line) > 0 {
			line = strings.TrimRight(line, "\r\n")
			ip := net.ParseIP(line).To4()
			if ip == nil {
				return 0, 0, 0, fmt.Errorf("invalid IPv4 line %q", line)
			}
			unique[line] = struct{}{}
		}
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return 0, 0, 0, err
		}
	}

	return info.Size(), len(unique), time.Since(started), nil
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
