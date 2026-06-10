package main

import (
	"os"
	"syscall"
)

type mmapFile struct {
	data []byte
	file *os.File
}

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

	if info.Size() == 0 {
		return &mmapFile{file: file}, nil
	}

	data, err := syscall.Mmap(int(file.Fd()), 0, int(info.Size()), syscall.PROT_READ, syscall.MAP_PRIVATE)
	if err != nil {
		file.Close()
		return nil, err
	}

	return &mmapFile{data: data, file: file}, nil
}

func (m *mmapFile) Bytes() []byte {
	return m.data
}

func (m *mmapFile) Close() error {
	var err error
	if m.data != nil {
		err = syscall.Munmap(m.data)
	}
	if closeErr := m.file.Close(); err == nil {
		err = closeErr
	}
	return err
}
