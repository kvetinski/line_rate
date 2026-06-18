#[inline(always)]
pub fn parse_ipv4(line: &[u8]) -> Option<u32> {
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
    }
    if line.last() == Some(&b'\r') {
        line = &line[..line.len() - 1];
    }
    line
}

#[cfg(test)]
mod tests {
    use super::parse_ipv4;
    use std::fs;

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

    #[test]
    fn golden_parser_cases() {
        let cases = read_golden_parser_cases();

        for case in cases {
            let got = parse_ipv4(case.input.as_bytes());
            assert_eq!(got.is_some(), case.ok, "case={}", case.name);
            if case.ok {
                assert_eq!(got, Some(case.want), "case={}", case.name);
            }
        }
    }

    struct GoldenParserCase {
        name: String,
        input: String,
        ok: bool,
        want: u32,
    }

    fn read_golden_parser_cases() -> Vec<GoldenParserCase> {
        let data = fs::read_to_string("../../../tests/parser_golden.tsv")
            .expect("read golden parser cases");
        let mut cases = Vec::new();

        for (index, line) in data.lines().enumerate().skip(1) {
            let fields = line.split('\t').collect::<Vec<_>>();
            assert_eq!(fields.len(), 4, "line {} field count", index + 1);

            cases.push(GoldenParserCase {
                name: fields[0].to_string(),
                input: unescape_golden_input(fields[1], index + 1),
                ok: fields[2].parse::<bool>().expect("parse ok field"),
                want: u32::from_str_radix(fields[3], 16).expect("parse want_hex"),
            });
        }

        assert!(!cases.is_empty(), "golden parser cases file has no cases");
        cases
    }

    fn unescape_golden_input(value: &str, line_no: usize) -> String {
        let mut result = String::new();
        let mut chars = value.chars();

        while let Some(ch) = chars.next() {
            if ch != '\\' {
                result.push(ch);
                continue;
            }

            match chars.next() {
                Some('r') => result.push('\r'),
                Some('n') => result.push('\n'),
                Some('\\') => result.push('\\'),
                Some(other) => panic!("line {line_no} has unsupported escape \\{other}"),
                None => panic!("line {line_no} has trailing escape"),
            }
        }

        result
    }
}
