package main

import (
	"fmt"
	"sync"
	"time"
)

type localHashSetError struct {
	byteOffset int
}

func (e localHashSetError) Error() string {
	return fmt.Sprintf("invalid IPv4 line at byte offset %d", e.byteOffset)
}

func runLocalHashSet(data []byte, workers int) (variantResult, error) {
	if workers <= 0 {
		return variantResult{}, fmt.Errorf("workers must be greater than zero")
	}
	if len(data) == 0 {
		return variantResult{}, nil
	}

	ranges := splitChunks(data, workers)
	localSets := make([]map[uint32]struct{}, len(ranges))
	// Preserve range order so malformed input reports the earliest bad record.
	chunkErrors := make([]error, len(ranges))

	collectStarted := time.Now()
	var wg sync.WaitGroup
	for i, r := range ranges {
		i, r := i, r
		wg.Add(1)
		go func() {
			defer wg.Done()

			set, err := collectChunk(data, r[0], r[1])
			if err != nil {
				chunkErrors[i] = err
				return
			}
			localSets[i] = set
		}()
	}

	wg.Wait()

	for _, err := range chunkErrors {
		if err != nil {
			return variantResult{}, err
		}
	}
	parseCollectDuration := time.Since(collectStarted)

	mergeStarted := time.Now()
	merged := make(map[uint32]struct{})
	for _, local := range localSets {
		for ip := range local {
			merged[ip] = struct{}{}
		}
	}

	return variantResult{
		unique:               len(merged),
		parseCollectDuration: parseCollectDuration,
		mergeCountDuration:   time.Since(mergeStarted),
	}, nil
}

func collectChunk(data []byte, start, end int) (map[uint32]struct{}, error) {
	set := make(map[uint32]struct{})
	chunk := data[start:end]
	lineStart := 0

	for i, b := range chunk {
		if b == '\n' {
			if err := collectLine(set, chunk[lineStart:i+1], start+lineStart); err != nil {
				return nil, err
			}
			lineStart = i + 1
		}
	}

	if lineStart < len(chunk) {
		if err := collectLine(set, chunk[lineStart:], start+lineStart); err != nil {
			return nil, err
		}
	}

	return set, nil
}

func collectLine(set map[uint32]struct{}, line []byte, byteOffset int) error {
	ip, ok := parseIPv4(line)
	if !ok {
		return localHashSetError{byteOffset: byteOffset}
	}

	set[ip] = struct{}{}
	return nil
}
