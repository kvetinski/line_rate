package main

import (
	"errors"
	"testing"
)

func TestRunLocalHashSetCountsUniqueValues(t *testing.T) {
	data := []byte("192.168.1.1\r\n10.0.0.5\n192.168.1.1\n8.8.8.8\n")

	for _, workers := range []int{1, 2, 16} {
		got, err := runLocalHashSet(data, workers)
		if err != nil {
			t.Fatalf("runLocalHashSet workers=%d: %v", workers, err)
		}
		if got.unique != 3 {
			t.Fatalf("runLocalHashSet workers=%d unique = %d, want 3", workers, got.unique)
		}
	}
}

func TestRunLocalHashSetHandlesFinalLineWithoutNewline(t *testing.T) {
	got, err := runLocalHashSet([]byte("192.168.1.1\n10.0.0.5"), 4)
	if err != nil {
		t.Fatalf("runLocalHashSet: %v", err)
	}
	if got.unique != 2 {
		t.Fatalf("unique = %d, want 2", got.unique)
	}
}

func TestRunLocalHashSetHandlesIPv4BoundsAndMoreWorkersThanRecords(t *testing.T) {
	data := []byte("0.0.0.0\n255.255.255.255\n0.0.0.0")

	got, err := runLocalHashSet(data, 64)
	if err != nil {
		t.Fatalf("runLocalHashSet: %v", err)
	}
	if got.unique != 2 {
		t.Fatalf("unique = %d, want 2", got.unique)
	}
}

func TestRunLocalHashSetRejectsInvalidWorkerCount(t *testing.T) {
	if _, err := runLocalHashSet([]byte("192.168.1.1\n"), 0); err == nil {
		t.Fatal("runLocalHashSet succeeded, want error")
	}
}

func TestRunLocalHashSetReportsInvalidIPv4Offset(t *testing.T) {
	data := []byte("192.168.1.1\n999.0.0.1\n10.0.0.5\n888.0.0.1\n")

	_, err := runLocalHashSet(data, 4)
	if err == nil {
		t.Fatal("runLocalHashSet succeeded, want error")
	}

	var hashSetErr localHashSetError
	if !errors.As(err, &hashSetErr) {
		t.Fatalf("error = %T, want localHashSetError", err)
	}
	if hashSetErr.byteOffset != len("192.168.1.1\n") {
		t.Fatalf("byte offset = %d, want %d", hashSetErr.byteOffset, len("192.168.1.1\n"))
	}
}

func TestRunLocalHashSetEmptyInput(t *testing.T) {
	got, err := runLocalHashSet(nil, 8)
	if err != nil {
		t.Fatalf("runLocalHashSet: %v", err)
	}
	if got.unique != 0 {
		t.Fatalf("unique = %d, want 0", got.unique)
	}
}
