package main

import (
	"fmt"
	"os"
	"syscall"
)

// mmapFile owns a Linux read-only file mapping. The backing file must not be
// modified or truncated until Close returns.
type mmapFile struct {
	data []byte
	file *os.File
}

// mmapReadOnly maps a regular file. Callers must treat the returned bytes as
// immutable and ensure no process modifies or truncates the backing file while
// the mapping is live.
func mmapReadOnly(path string) (*mmapFile, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}

	info, err := file.Stat()
	if err != nil {
		file.Close()
		return nil, err
	}

	if !info.Mode().IsRegular() {
		file.Close()
		return nil, fmt.Errorf("mmap input must be a regular file")
	}
	length, err := checkedMmapSize(info.Size())
	if err != nil {
		file.Close()
		return nil, err
	}
	if length == 0 {
		return &mmapFile{file: file}, nil
	}

	data, err := syscall.Mmap(int(file.Fd()), 0, length, syscall.PROT_READ, syscall.MAP_PRIVATE)
	if err != nil {
		file.Close()
		return nil, err
	}

	return &mmapFile{data: data, file: file}, nil
}

// Bytes returns a read-only-by-contract view valid until Close. Mutating the
// slice is invalid because the underlying mapping has PROT_READ protection.
func (m *mmapFile) Bytes() []byte {
	return m.data
}

func (m *mmapFile) Close() error {
	if m == nil {
		return nil
	}

	var err error
	if m.data != nil {
		if unmapErr := syscall.Munmap(m.data); unmapErr != nil {
			err = unmapErr
		} else {
			m.data = nil
		}
	}
	if m.file != nil {
		if closeErr := m.file.Close(); err == nil {
			err = closeErr
		}
		m.file = nil
	}
	return err
}

func checkedMmapSize(fileSize int64) (int, error) {
	if fileSize < 0 || uint64(fileSize) > uint64(^uint(0)>>1) {
		return 0, fmt.Errorf("file is too large to map on this architecture")
	}
	return int(fileSize), nil
}
