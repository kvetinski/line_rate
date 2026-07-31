package main

import (
	"errors"
	"testing"
)

func TestRunLocalBitmapCountsUniqueValues(t *testing.T) {
	data := []byte("0.0.0.1\r\n0.0.0.2\n0.0.0.1\n0.0.0.63\n0.0.0.64\n")

	for _, workers := range []int{1, 2, 16} {
		got, err := runLocalBitmapWithWordCount(data, workers, 2)
		if err != nil {
			t.Fatalf("runLocalBitmapWithWordCount workers=%d: %v", workers, err)
		}
		if got.unique != 4 {
			t.Fatalf("runLocalBitmapWithWordCount workers=%d unique = %d, want 4", workers, got.unique)
		}
	}
}

func TestRunLocalBitmapHandlesFinalLineWithoutNewline(t *testing.T) {
	got, err := runLocalBitmapWithWordCount([]byte("0.0.0.1\n0.0.0.2"), 4, 1)
	if err != nil {
		t.Fatalf("runLocalBitmapWithWordCount: %v", err)
	}
	if got.unique != 2 {
		t.Fatalf("unique = %d, want 2", got.unique)
	}
}

func TestRunLocalBitmapRejectsInvalidWorkerCount(t *testing.T) {
	if _, err := runLocalBitmapWithWordCount([]byte("0.0.0.1\n"), 0, 1); err == nil {
		t.Fatal("runLocalBitmapWithWordCount succeeded, want error")
	}
}

func TestRunLocalBitmapReportsInvalidIPv4Offset(t *testing.T) {
	data := []byte("0.0.0.1\n999.0.0.1\n0.0.0.2\n888.0.0.1\n")

	_, err := runLocalBitmapWithWordCount(data, 4, 1)
	if err == nil {
		t.Fatal("runLocalBitmapWithWordCount succeeded, want error")
	}

	var bitmapErr bitmapVariantError
	if !errors.As(err, &bitmapErr) {
		t.Fatalf("error = %T, want bitmapVariantError", err)
	}
	if bitmapErr.byteOffset != len("0.0.0.1\n") {
		t.Fatalf("byte offset = %d, want %d", bitmapErr.byteOffset, len("0.0.0.1\n"))
	}
}

func TestRunLocalBitmapEmptyInput(t *testing.T) {
	got, err := runLocalBitmapWithWordCount(nil, 8, 1)
	if err != nil {
		t.Fatalf("runLocalBitmapWithWordCount: %v", err)
	}
	if got.unique != 0 {
		t.Fatalf("unique = %d, want 0", got.unique)
	}
}
