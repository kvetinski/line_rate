pub fn split_chunks(data: &[u8], workers: usize) -> Vec<(usize, usize)> {
    if workers == 0 || data.is_empty() {
        return Vec::new();
    }
    if workers == 1 {
        return vec![(0, data.len())];
    }

    let mut ranges = Vec::with_capacity(workers.min(data.len()).min(1024));
    let mut start = 0usize;
    // Distribute remainder bytes across the first nominal chunks. This avoids
    // the overflow-prone `data.len() * worker` expression.
    let base_size = data.len() / workers;
    let remainder = data.len() % workers;

    for worker in 1..workers {
        let target = base_size * worker + worker.min(remainder);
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
    fn handles_maximum_worker_count() {
        let data = b"10.0.0.1\n10.0.0.2\n";
        let ranges = split_chunks(data, usize::MAX);

        assert_contiguous_ranges(data, &ranges);
        assert_line_aligned_ranges(data, &ranges);
        assert!(ranges.len() <= 2);
    }

    #[test]
    fn handles_empty_input_and_zero_workers() {
        assert!(split_chunks(b"", 4).is_empty());
        assert!(split_chunks(b"1.1.1.1\n", 0).is_empty());
    }

    #[test]
    fn deterministic_varied_records() {
        let mut data = Vec::new();
        let mut state = 0xa341_316cu32;
        for record in 0..257 {
            state ^= state << 13;
            state ^= state >> 17;
            state ^= state << 5;
            let line_length = (state % 31 + 1) as usize;
            data.resize(data.len() + line_length, b'a' + (record % 26) as u8);
            if record % 5 == 0 {
                data.push(b'\r');
            }
            data.push(b'\n');
        }

        let mut without_final_newline = data.clone();
        without_final_newline.pop();
        for input in [&data, &without_final_newline] {
            for workers in [1, 2, 3, 7, 64, 512] {
                let ranges = split_chunks(input, workers);
                assert_contiguous_ranges(input, &ranges);
                assert_line_aligned_ranges(input, &ranges);

                let joined = ranges
                    .iter()
                    .flat_map(|&(start, end)| &input[start..end])
                    .copied()
                    .collect::<Vec<_>>();
                assert_eq!(joined.as_slice(), input.as_slice(), "workers={workers}");
            }
        }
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
