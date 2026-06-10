# Byte Parsing

The parser turns an IPv4 line into a 32-bit integer without creating a string.

## Why Avoid Strings

String conversion can add allocation and copy cost. A general-purpose IP parser also handles many formats that this benchmark does not need, such as IPv6 or textual edge cases.

LineRate only accepts decimal IPv4 lines:

```text
192.168.1.1
10.0.0.5
8.8.8.8
```

## Parser Rules

The parser requires:

- four octets
- three dots
- only decimal digits inside octets
- each octet no larger than 255
- no extra trailing content except line endings

## In The Code

The parser lives in:

- [Go step04](../implementations/go/step04-byte-parser/main.go)
- [Go parser](../implementations/go/step04-byte-parser/parser.go)
- [Rust step04](../implementations/rust/step04-byte-parser/src/main.rs)
- [Rust parser](../implementations/rust/step04-byte-parser/src/parser.rs)

The output is `uint32` in Go and `u32` in Rust. That representation feeds directly into hash sets and bitmaps.

Next: [Atomic Bitmap](05-atomic-bitmap.md)
