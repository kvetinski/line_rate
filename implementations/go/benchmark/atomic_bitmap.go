package main

import (
	"fmt"
	"sync"
	"sync/atomic"
	"time"
)

func runAtomicBitmap(data []byte, workers int) (variantResult, error) {
	return runAtomicBitmapWithWordCount(data, workers, ipv4BitmapWords)
}

func runAtomicBitmapWithWordCount(data []byte, workers, wordCount int) (variantResult, error) {
	if workers <= 0 {
		return variantResult{}, fmt.Errorf("workers must be greater than zero")
	}
	if wordCount <= 0 {
		return variantResult{}, fmt.Errorf("bitmap word count must be greater than zero")
	}
	if len(data) == 0 {
		return variantResult{}, nil
	}

	bitmap := make([]uint64, wordCount)
	ranges := splitChunks(data, workers)
	// Preserve range order so malformed input reports the earliest bad record
	// rather than whichever worker happens to finish first.
	chunkErrors := make([]error, len(ranges))

	collectStarted := time.Now()
	var wg sync.WaitGroup
	for i, r := range ranges {
		i, r := i, r
		wg.Add(1)
		go func() {
			defer wg.Done()

			if err := collectAtomicBitmapChunk(data, r[0], r[1], bitmap); err != nil {
				chunkErrors[i] = err
			}
		}()
	}

	wg.Wait()

	for _, err := range chunkErrors {
		if err != nil {
			return variantResult{}, err
		}
	}
	parseCollectDuration := time.Since(collectStarted)

	countStarted := time.Now()
	unique := countBitmapBits(bitmap)
	return variantResult{
		unique:               unique,
		parseCollectDuration: parseCollectDuration,
		mergeCountDuration:   time.Since(countStarted),
	}, nil
}

func collectAtomicBitmapChunk(data []byte, start, end int, bitmap []uint64) error {
	chunk := data[start:end]
	lineStart := 0

	for i, b := range chunk {
		if b == '\n' {
			if err := setAtomicBitmapLine(bitmap, chunk[lineStart:i+1], start+lineStart); err != nil {
				return err
			}
			lineStart = i + 1
		}
	}

	if lineStart < len(chunk) {
		if err := setAtomicBitmapLine(bitmap, chunk[lineStart:], start+lineStart); err != nil {
			return err
		}
	}

	return nil
}

func setAtomicBitmapLine(bitmap []uint64, line []byte, byteOffset int) error {
	ip, ok := parseIPv4(line)
	if !ok {
		return bitmapVariantError{byteOffset: byteOffset}
	}

	wordIndex := int(ip >> 6)
	if wordIndex >= len(bitmap) {
		return fmt.Errorf("IPv4 value at byte offset %d exceeds bitmap word count", byteOffset)
	}

	atomic.OrUint64(&bitmap[wordIndex], uint64(1)<<(ip&63))
	return nil
}
