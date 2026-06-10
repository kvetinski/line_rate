pub fn split_chunks(data: &[u8], workers: usize) -> Vec<(usize, usize)> {
    if workers == 0 || data.is_empty() {
        return Vec::new();
    }
    if workers == 1 {
        return vec![(0, data.len())];
    }

    let mut ranges = Vec::with_capacity(workers);
    let mut start = 0usize;

    for worker in 1..workers {
        let target = data.len() * worker / workers;
        let end = align_chunk_boundary(data, target);
        if end <= start {
            continue;
        }
        if end >= data.len() {
            break;
        }

        ranges.push((start, end));
        start = end;
    }

    if start < data.len() {
        ranges.push((start, data.len()));
    }

    ranges
}

fn align_chunk_boundary(data: &[u8], mut boundary: usize) -> usize {
    if boundary == 0 {
        return 0;
    }
    if boundary >= data.len() {
        return data.len();
    }
    if data[boundary - 1] == b'\n' {
        return boundary;
    }

    while boundary < data.len() && data[boundary] != b'\n' {
        boundary += 1;
    }
    if boundary < data.len() {
        boundary += 1;
    }

    boundary
}

#[cfg(test)]
mod tests {
    use super::split_chunks;

    #[test]
    fn covers_data_without_gaps_or_duplicates() {
        let data = b"a\nbb\nccc\ndddd\neeeee\n";
        let ranges = split_chunks(data, 3);

        assert_contiguous_ranges(data, &ranges);
        assert_line_aligned_ranges(data, &ranges);

        let mut joined = Vec::new();
        for (start, end) in ranges {
            joined.extend_from_slice(&data[start..end]);
        }
        assert_eq!(joined, data);
    }

    #[test]
    fn handles_many_workers() {
        let data = b"10.0.0.1\n10.0.0.2\n";
        let ranges = split_chunks(data, 16);

        assert_contiguous_ranges(data, &ranges);
        assert_line_aligned_ranges(data, &ranges);
        assert!(ranges.len() <= 2);
    }

    #[test]
    fn handles_empty_input_and_zero_workers() {
        assert!(split_chunks(b"", 4).is_empty());
        assert!(split_chunks(b"1.1.1.1\n", 0).is_empty());
    }

    fn assert_contiguous_ranges(data: &[u8], ranges: &[(usize, usize)]) {
        assert!(!ranges.is_empty());
        assert_eq!(ranges[0].0, 0);
        for pair in ranges.windows(2) {
            assert_eq!(pair[0].1, pair[1].0);
        }
        assert_eq!(ranges[ranges.len() - 1].1, data.len());
    }

    fn assert_line_aligned_ranges(data: &[u8], ranges: &[(usize, usize)]) {
        for &(start, end) in ranges {
            assert!(start == 0 || data[start - 1] == b'\n');
            assert!(end == data.len() || data[end - 1] == b'\n');
        }
    }
}
