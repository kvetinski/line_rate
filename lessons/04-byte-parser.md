# Byte Parsing

## Concept

The parser turns an IPv4 line into a 32-bit integer without creating a string.

LineRate only accepts decimal IPv4 lines:

```text
192.168.1.1
10.0.0.5
8.8.8.8
```

## Mental Model

The input contract is narrow: ASCII decimal IPv4, one address per line. Because the format is narrow, parsing can be a small byte-state machine instead of a general address parser.

The goal is not clever parsing for its own sake. The goal is to remove repeated work that the dataset does not require.

## What Changed

Compared with lesson 03, the input path is still mmap, but parsing no longer creates strings or calls a general-purpose IP parser. The hot path now consumes bytes and produces a `u32`-style address value directly.

## What Did Not Change

This step is still single-threaded. It removes parser overhead, but it does not yet expose multiple cores or change the dedup data structure.

## Annotated Hot Path

The parser consumes ASCII digits directly from the input bytes:

```rust
let mut value = 0u32;

while pos < line.len() {
    match line[pos] {
        b'0'..=b'9' => {
            value = value * 10 + u32::from(line[pos] - b'0');
            if value > 255 {
                return None;
            }
            pos += 1;
        }
        _ => break,
    }
}

ip = (ip << 8) | value;
```

The important part is not clever syntax. The important part is avoiding `String` allocation and avoiding a parser that accepts formats this benchmark does not need.

## Run It

```bash
make run DATASET_GB=0.000001 APPROACH=step-04-byte-parser
```

## Expected Output

Look for the final `Results` table:

```text
Lang   Approach                     Workers Runs Median ms  Median GiB/s Best GiB/s   Unique
------ ---------------------------- ------- ---- --------- ------------- ---------- --------
go     step04-byte-parser                 1    1         0        varies     varies        5
rust   step04-byte-parser                 1    1         0        varies     varies        5
```

## Bottleneck

The parser avoids string allocation, but this step is still single-threaded. It can become CPU-bound on branch-heavy byte scanning before it reaches memory bandwidth.

## Observed Result

This lesson is about removing avoidable per-line work, not claiming a universal speedup from custom parsing. The parser is intentionally narrow and validated by shared Go/Rust golden cases in [tests/parser_golden.tsv](../tests/parser_golden.tsv).

## How To Confirm The Bottleneck

Useful evidence for this step:

- fewer allocations than string-based parsing
- lower parser CPU time in profiles
- similar unique counts across Go, Rust, and the validator
- golden tests catching invalid octets, whitespace, CRLF, and final-line edge cases

## Common Wrong Conclusion

"Custom parsers are always better" is too broad. A custom parser is justified here because the input contract is tiny and tested; a general input format would need a more general parser.

## Parser Contract

The shared golden parser tests cover:

- CRLF endings
- final line without newline
- blank lines
- leading and trailing whitespace
- leading zeros
- invalid octets
- too few or too many octets

The fixture lives at [tests/parser_golden.tsv](../tests/parser_golden.tsv).

## Result Caveat

This parser is intentionally narrow. It is right for a benchmark whose input contract is one IPv4 address per line. It is not a replacement for a general network address parser.

## Why This Matters

Once a file is already in memory, unnecessary allocation and overly general parsing can dominate. Specialized parsing is one of the cleanest wins in this project.

## Takeaway

Use the simplest parser that exactly matches the data contract, then test that contract hard.

Code:

- [Go parser](../implementations/go/step04-byte-parser/parser.go)
- [Rust parser](../implementations/rust/step04-byte-parser/src/parser.rs)

Next: [Atomic Bitmap](05-atomic-bitmap.md)
