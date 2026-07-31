use crate::parser::parse_ipv4;
use crate::util::chunk::split_chunks;
use crate::variants::bitmap::{bit_position, BitmapError, IPV4_BITMAP_WORDS};
use crate::variants::result::VariantResult;
use std::sync::atomic::{AtomicU64, Ordering};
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

    let mut bitmap = Vec::with_capacity(word_count);
    bitmap.resize_with(word_count, || AtomicU64::new(0));

    let ranges = split_chunks(data, workers);
    let collect_started = Instant::now();
    std::thread::scope(|scope| {
        let mut handles = Vec::with_capacity(ranges.len());

        for (start, end) in ranges {
            let bitmap = &bitmap;
            handles.push(scope.spawn(move || collect_chunk(data, start, end, bitmap)));
        }

        for handle in handles {
            handle.join().expect("atomic-bitmap worker panicked")?;
        }

        Ok::<(), BitmapError>(())
    })?;
    let parse_collect_duration = collect_started.elapsed();

    let count_started = Instant::now();
    let unique = count_atomic_bits(&bitmap);
    Ok(VariantResult {
        unique,
        parse_collect_duration,
        merge_count_duration: count_started.elapsed(),
    })
}

fn collect_chunk(
    data: &[u8],
    start: usize,
    end: usize,
    bitmap: &[AtomicU64],
) -> Result<(), BitmapError> {
    let chunk = &data[start..end];
    let mut line_start = 0usize;

    for (idx, &byte) in chunk.iter().enumerate() {
        if byte == b'\n' {
            set_bitmap_line(bitmap, &chunk[line_start..=idx], start + line_start)?;
            line_start = idx + 1;
        }
    }

    if line_start < chunk.len() {
        set_bitmap_line(bitmap, &chunk[line_start..], start + line_start)?;
    }

    Ok(())
}

#[inline(always)]
fn set_bitmap_line(
    bitmap: &[AtomicU64],
    line: &[u8],
    byte_offset: usize,
) -> Result<(), BitmapError> {
    let ip = parse_ipv4(line).ok_or(BitmapError::InvalidIpv4 { byte_offset })?;
    let (word_index, mask) = bit_position(ip, bitmap.len(), byte_offset)?;
    bitmap[word_index].fetch_or(mask, Ordering::Relaxed);
    Ok(())
}

fn count_atomic_bits(bitmap: &[AtomicU64]) -> usize {
    bitmap
        .iter()
        .map(|word| word.load(Ordering::Relaxed).count_ones() as usize)
        .sum()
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
