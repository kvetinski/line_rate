package main

import (
	"errors"
	"testing"
)

func TestRunAtomicBitmapCountsUniqueValues(t *testing.T) {
	data := []byte("0.0.0.1\r\n0.0.0.2\n0.0.0.1\n0.0.0.63\n0.0.0.64\n")

	for _, workers := range []int{1, 2, 16} {
		got, err := runAtomicBitmapWithWordCount(data, workers, 2)
		if err != nil {
			t.Fatalf("runAtomicBitmapWithWordCount workers=%d: %v", workers, err)
		}
		if got.unique != 4 {
			t.Fatalf("runAtomicBitmapWithWordCount workers=%d unique = %d, want 4", workers, got.unique)
		}
	}
}

func TestRunAtomicBitmapHandlesFinalLineWithoutNewline(t *testing.T) {
	got, err := runAtomicBitmapWithWordCount([]byte("0.0.0.1\n0.0.0.2"), 4, 1)
	if err != nil {
		t.Fatalf("runAtomicBitmapWithWordCount: %v", err)
	}
	if got.unique != 2 {
		t.Fatalf("unique = %d, want 2", got.unique)
	}
}

func TestRunAtomicBitmapRejectsInvalidWorkerCount(t *testing.T) {
	if _, err := runAtomicBitmapWithWordCount([]byte("0.0.0.1\n"), 0, 1); err == nil {
		t.Fatal("runAtomicBitmapWithWordCount succeeded, want error")
	}
}

func TestRunAtomicBitmapReportsInvalidIPv4Offset(t *testing.T) {
	data := []byte("0.0.0.1\n999.0.0.1\n0.0.0.2\n888.0.0.1\n")

	_, err := runAtomicBitmapWithWordCount(data, 4, 1)
	if err == nil {
		t.Fatal("runAtomicBitmapWithWordCount succeeded, want error")
	}

	var bitmapErr bitmapVariantError
	if !errors.As(err, &bitmapErr) {
		t.Fatalf("error = %T, want bitmapVariantError", err)
	}
	if bitmapErr.byteOffset != len("0.0.0.1\n") {
		t.Fatalf("byte offset = %d, want %d", bitmapErr.byteOffset, len("0.0.0.1\n"))
	}
}

func TestRunAtomicBitmapEmptyInput(t *testing.T) {
	got, err := runAtomicBitmapWithWordCount(nil, 8, 1)
	if err != nil {
		t.Fatalf("runAtomicBitmapWithWordCount: %v", err)
	}
	if got.unique != 0 {
		t.Fatalf("unique = %d, want 0", got.unique)
	}
}
