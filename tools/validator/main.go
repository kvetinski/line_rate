package main

import (
	"bufio"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
)

type validationResult struct {
	File   string
	Lines  int64
	Unique int
}

func main() {
	filePath := flag.String("file", "", "input file path")
	flag.Parse()

	result, err := validateFile(*filePath)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	fmt.Printf("file=%s\n", result.File)
	fmt.Printf("unique=%d\n", result.Unique)
	fmt.Println("status=ok")
}

func validateFile(path string) (validationResult, error) {
	if path == "" {
		return validationResult{}, errors.New("--file is required")
	}

	file, err := os.Open(path)
	if err != nil {
		return validationResult{}, err
	}
	defer file.Close()

	reader := bufio.NewReaderSize(file, 4*1024*1024)
	seen := make(map[uint32]struct{})
	result := validationResult{File: path}

	for {
		line, err := reader.ReadSlice('\n')
		if len(line) > 0 {
			result.Lines++
			ip, ok := parseIPv4(line)
			if !ok {
				return validationResult{}, fmt.Errorf("invalid IPv4 at line %d", result.Lines)
			}
			seen[ip] = struct{}{}
		}

		if err == nil {
			continue
		}
		if errors.Is(err, io.EOF) {
			break
		}
		if errors.Is(err, bufio.ErrBufferFull) {
			return validationResult{}, fmt.Errorf("line %d is too long", result.Lines+1)
		}
		return validationResult{}, err
	}

	result.Unique = len(seen)
	return result, nil
}

func parseIPv4(line []byte) (uint32, bool) {
	if len(line) > 0 && line[len(line)-1] == '\n' {
		line = line[:len(line)-1]
	}
	if len(line) > 0 && line[len(line)-1] == '\r' {
		line = line[:len(line)-1]
	}
	if len(line) == 0 {
		return 0, false
	}

	var ip uint32
	pos := 0

	for octet := 0; octet < 4; octet++ {
		if pos >= len(line) {
			return 0, false
		}

		value := 0
		digits := 0
		for pos < len(line) && line[pos] >= '0' && line[pos] <= '9' {
			value = value*10 + int(line[pos]-'0')
			if value > 255 {
				return 0, false
			}
			digits++
			pos++
		}
		if digits == 0 {
			return 0, false
		}

		ip = (ip << 8) | uint32(value)

		if octet == 3 {
			return ip, pos == len(line)
		}
		if pos >= len(line) || line[pos] != '.' {
			return 0, false
		}
		pos++
	}

	return 0, false
}
