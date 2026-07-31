package main

import (
	"fmt"
	"math/bits"
	"sync"
	"time"
)

const ipv4BitmapWords = 1 << 26

type bitmapVariantError struct {
	byteOffset int
}

func (e bitmapVariantError) Error() string {
	return fmt.Sprintf("invalid IPv4 line at byte offset %d", e.byteOffset)
}

func runLocalBitmap(data []byte, workers int) (variantResult, error) {
	return runLocalBitmapWithWordCount(data, workers, ipv4BitmapWords)
}

func runLocalBitmapWithWordCount(data []byte, workers, wordCount int) (variantResult, error) {
	if workers <= 0 {
		return variantResult{}, fmt.Errorf("workers must be greater than zero")
	}
	if wordCount <= 0 {
		return variantResult{}, fmt.Errorf("bitmap word count must be greater than zero")
	}
	if len(data) == 0 {
		return variantResult{}, nil
	}

	ranges := splitChunks(data, workers)
	localBitmaps := make([][]uint64, len(ranges))
	// Preserve range order so malformed input reports the earliest bad record.
	chunkErrors := make([]error, len(ranges))

	collectStarted := time.Now()
	var wg sync.WaitGroup
	for i, r := range ranges {
		i, r := i, r
		wg.Add(1)
		go func() {
			defer wg.Done()

			bitmap := make([]uint64, wordCount)
			if err := collectLocalBitmapChunk(data, r[0], r[1], bitmap); err != nil {
				chunkErrors[i] = err
				return
			}
			localBitmaps[i] = bitmap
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
	merged := make([]uint64, wordCount)
	for _, bitmap := range localBitmaps {
		for i, word := range bitmap {
			merged[i] |= word
		}
	}

	unique := countBitmapBits(merged)
	return variantResult{
		unique:               unique,
		parseCollectDuration: parseCollectDuration,
		mergeCountDuration:   time.Since(mergeStarted),
	}, nil
}

func collectLocalBitmapChunk(data []byte, start, end int, bitmap []uint64) error {
	chunk := data[start:end]
	lineStart := 0

	for i, b := range chunk {
		if b == '\n' {
			if err := setBitmapLine(bitmap, chunk[lineStart:i+1], start+lineStart); err != nil {
				return err
			}
			lineStart = i + 1
		}
	}

	if lineStart < len(chunk) {
		if err := setBitmapLine(bitmap, chunk[lineStart:], start+lineStart); err != nil {
			return err
		}
	}

	return nil
}

func setBitmapLine(bitmap []uint64, line []byte, byteOffset int) error {
	ip, ok := parseIPv4(line)
	if !ok {
		return bitmapVariantError{byteOffset: byteOffset}
	}

	wordIndex := int(ip >> 6)
	if wordIndex >= len(bitmap) {
		return fmt.Errorf("IPv4 value at byte offset %d exceeds bitmap word count", byteOffset)
	}

	bitmap[wordIndex] |= uint64(1) << (ip & 63)
	return nil
}

func countBitmapBits(bitmap []uint64) int {
	total := 0
	for _, word := range bitmap {
		total += bits.OnesCount64(word)
	}
	return total
}
