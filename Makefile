.PHONY: help build build-rust build-go test bench clean

help:
	@echo "LineRate targets:"
	@echo "  make build      Build Go and Rust release binaries"
	@echo "  make test       Run Go and Rust tests"
	@echo "  make bench      Run the benchmark matrix against ./data/ips_1gb.txt"
	@echo "  make clean      Remove build outputs and generated benchmark CSVs"

build: build-rust build-go

build-rust:
	cd rust && RUSTFLAGS="-C target-cpu=native" cargo build --release
	mkdir -p bin
	cp rust/target/release/ipdedup-rust bin/ipdedup-rust

build-go:
	mkdir -p bin
	cd go && go build -o ../bin/ipdedup-go .

test:
	cd go && go test ./...
	cd rust && cargo test

bench: build
	./scripts/bench_matrix.sh ./data/ips_1gb.txt

clean:
	rm -rf bin rust/target results/*.csv
