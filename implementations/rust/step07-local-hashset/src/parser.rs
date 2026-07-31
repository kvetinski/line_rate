pub const MAX_IPV4_LINE_BYTES: usize = "255.255.255.255\r\n".len();

#[inline(always)]
pub fn parse_ipv4(line: &[u8]) -> Option<u32> {
    if line.len() > MAX_IPV4_LINE_BYTES {
        return None;
    }
    let line = trim_line_end(line);
    if line.is_empty() {
        return None;
    }

    let mut ip = 0u32;
    let mut pos = 0usize;

    for octet in 0..4 {
        if pos >= line.len() {
            return None;
        }

        let mut value = 0u32;
        let mut digits = 0usize;

        while pos < line.len() {
            match line[pos] {
                b'0'..=b'9' => {
                    value = value * 10 + u32::from(line[pos] - b'0');
                    if value > 255 {
                        return None;
                    }
                    digits += 1;
                    if digits > 3 {
                        return None;
                    }
                    pos += 1;
                }
                _ => break,
            }
        }

        if digits == 0 {
            return None;
        }

        ip = (ip << 8) | value;

        if octet == 3 {
            return (pos == line.len()).then_some(ip);
        }
        if pos >= line.len() || line[pos] != b'.' {
            return None;
        }
        pos += 1;
    }

    None
}

#[inline(always)]
fn trim_line_end(mut line: &[u8]) -> &[u8] {
    if line.last() == Some(&b'\n') {
        line = &line[..line.len() - 1];
        if line.last() == Some(&b'\r') {
            line = &line[..line.len() - 1];
        }
    }
    line
}

#[cfg(test)]
mod tests {
    use super::parse_ipv4;

    #[test]
    fn parses_valid_ipv4() {
        assert_eq!(parse_ipv4(b"192.168.1.1\n"), Some(0xc0a80101));
        assert_eq!(parse_ipv4(b"10.0.0.5"), Some(0x0a000005));
        assert_eq!(parse_ipv4(b"255.255.255.255\r\n"), Some(0xffffffff));
    }

    #[test]
    fn rejects_invalid_ipv4() {
        for line in [
            b"".as_slice(),
            b"1.2.3",
            b"1.2.3.4.5",
            b"1.2.3.256",
            b"1.2..4",
            b"1.2.a.4",
        ] {
            assert_eq!(parse_ipv4(line), None, "line={line:?}");
        }
    }
}
