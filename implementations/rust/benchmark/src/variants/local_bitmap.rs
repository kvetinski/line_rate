use crate::parser::parse_ipv4;
use crate::util::chunk::split_chunks;
use crate::variants::bitmap::{bit_position, count_bits, BitmapError, IPV4_BITMAP_WORDS};
use crate::variants::result::VariantResult;
use std::time::Instant;

pub fn run(data: &[u8], workers: usize) -> Result<VariantResult, BitmapError> {
    run_with_word_count(data, workers, IPV4_BITMAP_WORDS)
}

fn run_with_word_count(
    data: &[u8],
    workers: usize,
    word_count: usize,
) -> Result<VariantResult, BitmapError> {
    if workers == 0 {
        return Err(BitmapError::InvalidWorkerCount);
    }
    if word_count == 0 {
        return Err(BitmapError::InvalidBitmapWordCount);
    }
    if data.is_empty() {
        return Ok(VariantResult::empty());
    }

    let ranges = split_chunks(data, workers);
    let mut local_bitmaps = Vec::with_capacity(ranges.len());

    let collect_started = Instant::now();
    std::thread::scope(|scope| {
        let mut handles = Vec::with_capacity(ranges.len());

        for (start, end) in ranges {
            handles.push(scope.spawn(move || collect_chunk(data, start, end, word_count)));
        }

        for handle in handles {
            local_bitmaps.push(handle.join().expect("local-bitmap worker panicked")?);
        }

        Ok::<(), BitmapError>(())
    })?;
    let parse_collect_duration = collect_started.elapsed();

    let merge_started = Instant::now();
    let mut merged = vec![0u64; word_count];
    for bitmap in local_bitmaps {
        for (idx, word) in bitmap.into_iter().enumerate() {
            merged[idx] |= word;
        }
    }

    let unique = count_bits(&merged);
    Ok(VariantResult {
        unique,
        parse_collect_duration,
        merge_count_duration: merge_started.elapsed(),
    })
}

fn collect_chunk(
    data: &[u8],
    start: usize,
    end: usize,
    word_count: usize,
) -> Result<Vec<u64>, BitmapError> {
    let mut bitmap = vec![0u64; word_count];
    let chunk = &data[start..end];
    let mut line_start = 0usize;

    for (idx, &byte) in chunk.iter().enumerate() {
        if byte == b'\n' {
            set_bitmap_line(&mut bitmap, &chunk[line_start..=idx], start + line_start)?;
            line_start = idx + 1;
        }
    }

    if line_start < chunk.len() {
        set_bitmap_line(&mut bitmap, &chunk[line_start..], start + line_start)?;
    }

    Ok(bitmap)
}

#[inline(always)]
fn set_bitmap_line(bitmap: &mut [u64], line: &[u8], byte_offset: usize) -> Result<(), BitmapError> {
    let ip = parse_ipv4(line).ok_or(BitmapError::InvalidIpv4 { byte_offset })?;
    let (word_index, mask) = bit_position(ip, bitmap.len(), byte_offset)?;
    bitmap[word_index] |= mask;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::run_with_word_count;
    use crate::variants::bitmap::BitmapError;

    fn unique(
        result: Result<crate::variants::result::VariantResult, BitmapError>,
    ) -> Result<usize, BitmapError> {
        result.map(|value| value.unique)
    }

    #[test]
    fn counts_unique_ipv4_values() {
        let data = b"0.0.0.1\r\n0.0.0.2\n0.0.0.1\n0.0.0.63\n0.0.0.64\n";

        assert_eq!(unique(run_with_word_count(data, 1, 2)), Ok(4));
        assert_eq!(unique(run_with_word_count(data, 2, 2)), Ok(4));
        assert_eq!(unique(run_with_word_count(data, 16, 2)), Ok(4));
    }

    #[test]
    fn handles_final_line_without_newline() {
        assert_eq!(
            unique(run_with_word_count(b"0.0.0.1\n0.0.0.2", 4, 1)),
            Ok(2)
        );
    }

    #[test]
    fn reports_invalid_worker_count() {
        assert_eq!(
            run_with_word_count(b"0.0.0.1\n", 0, 1),
            Err(BitmapError::InvalidWorkerCount)
        );
    }

    #[test]
    fn reports_invalid_ipv4_offset() {
        let data = b"0.0.0.1\n999.0.0.1\n0.0.0.2\n888.0.0.1\n";

        assert_eq!(
            run_with_word_count(data, 4, 1),
            Err(BitmapError::InvalidIpv4 {
                byte_offset: "0.0.0.1\n".len()
            })
        );
    }

    #[test]
    fn empty_input_has_zero_unique_values() {
        assert_eq!(unique(run_with_word_count(b"", 8, 1)), Ok(0));
    }
}
