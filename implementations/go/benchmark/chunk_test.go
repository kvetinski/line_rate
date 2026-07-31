package main

import (
	"bytes"
	"testing"
)

func TestSplitChunksCoversData(t *testing.T) {
	data := []byte("a\nbb\nccc\ndddd\neeeee\n")
	ranges := splitChunks(data, 3)

	assertContiguousRanges(t, data, ranges)
	assertLineAlignedRanges(t, data, ranges)

	var joined []byte
	for _, r := range ranges {
		joined = append(joined, data[r[0]:r[1]]...)
	}
	if !bytes.Equal(joined, data) {
		t.Fatal("chunk ranges skipped or duplicated bytes")
	}
}

func TestSplitChunksHandlesManyWorkers(t *testing.T) {
	data := []byte("10.0.0.1\n10.0.0.2\n")
	ranges := splitChunks(data, 16)

	assertContiguousRanges(t, data, ranges)
	assertLineAlignedRanges(t, data, ranges)
	if len(ranges) > 2 {
		t.Fatalf("ranges = %d, want at most 2 for two input lines", len(ranges))
	}
}

func TestSplitChunksHandlesMaximumWorkerCount(t *testing.T) {
	data := []byte("10.0.0.1\n10.0.0.2\n")
	workers := int(^uint(0) >> 1)
	ranges := splitChunks(data, workers)

	assertContiguousRanges(t, data, ranges)
	assertLineAlignedRanges(t, data, ranges)
	if len(ranges) > 2 {
		t.Fatalf("ranges = %d, want at most 2 for two input lines", len(ranges))
	}
}

func TestSplitChunksHandlesEmptyInputAndZeroWorkers(t *testing.T) {
	if ranges := splitChunks(nil, 4); len(ranges) != 0 {
		t.Fatalf("empty input produced %d ranges, want 0", len(ranges))
	}
	if ranges := splitChunks([]byte("1.1.1.1\n"), 0); len(ranges) != 0 {
		t.Fatalf("zero workers produced %d ranges, want 0", len(ranges))
	}
}

func TestSplitChunksDeterministicVariedRecords(t *testing.T) {
	var data []byte
	state := uint32(0xa341316c)
	for record := range 257 {
		state ^= state << 13
		state ^= state >> 17
		state ^= state << 5
		lineLength := int(state%31) + 1
		for range lineLength {
			data = append(data, byte('a'+record%26))
		}
		if record%5 == 0 {
			data = append(data, '\r')
		}
		data = append(data, '\n')
	}

	withoutFinalNewline := append([]byte(nil), data[:len(data)-1]...)
	for name, input := range map[string][]byte{
		"final-newline":    data,
		"no-final-newline": withoutFinalNewline,
	} {
		t.Run(name, func(t *testing.T) {
			for _, workers := range []int{1, 2, 3, 7, 64, 512} {
				ranges := splitChunks(input, workers)
				assertContiguousRanges(t, input, ranges)
				assertLineAlignedRanges(t, input, ranges)

				var joined []byte
				for _, r := range ranges {
					joined = append(joined, input[r[0]:r[1]]...)
				}
				if !bytes.Equal(joined, input) {
					t.Fatalf("workers=%d ranges skipped or duplicated bytes", workers)
				}
			}
		})
	}
}

func assertContiguousRanges(t *testing.T, data []byte, ranges [][2]int) {
	t.Helper()

	if len(ranges) == 0 {
		t.Fatal("no ranges")
	}
	if ranges[0][0] != 0 {
		t.Fatalf("first range starts at %d, want 0", ranges[0][0])
	}
	for i := 1; i < len(ranges); i++ {
		if ranges[i-1][1] != ranges[i][0] {
			t.Fatalf("ranges %d and %d are not contiguous: %v then %v", i-1, i, ranges[i-1], ranges[i])
		}
	}
	if ranges[len(ranges)-1][1] != len(data) {
		t.Fatalf("last range ends at %d, want %d", ranges[len(ranges)-1][1], len(data))
	}
}

func assertLineAlignedRanges(t *testing.T, data []byte, ranges [][2]int) {
	t.Helper()

	for i, r := range ranges {
		if r[0] != 0 && data[r[0]-1] != '\n' {
			t.Fatalf("range %d starts in the middle of a line: %v", i, r)
		}
		if r[1] != len(data) && data[r[1]-1] != '\n' {
			t.Fatalf("range %d ends in the middle of a line: %v", i, r)
		}
	}
}
