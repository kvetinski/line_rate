use crate::parser::parse_ipv4;
use crate::util::chunk::split_chunks;
use crate::variants::result::VariantResult;
use std::collections::HashSet;
use std::fmt;
use std::time::Instant;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LocalHashSetError {
    InvalidWorkerCount,
    InvalidIpv4 { byte_offset: usize },
}

impl fmt::Display for LocalHashSetError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidWorkerCount => write!(f, "workers must be greater than zero"),
            Self::InvalidIpv4 { byte_offset } => {
                write!(f, "invalid IPv4 line at byte offset {byte_offset}")
            }
        }
    }
}

impl std::error::Error for LocalHashSetError {}

pub fn run(data: &[u8], workers: usize) -> Result<VariantResult, LocalHashSetError> {
    if workers == 0 {
        return Err(LocalHashSetError::InvalidWorkerCount);
    }
    if data.is_empty() {
        return Ok(VariantResult::empty());
    }

    let ranges = split_chunks(data, workers);
    let mut local_sets = Vec::with_capacity(ranges.len());

    let collect_started = Instant::now();
    std::thread::scope(|scope| {
        let mut handles = Vec::with_capacity(ranges.len());

        for (start, end) in ranges {
            handles.push(scope.spawn(move || collect_chunk(data, start, end)));
        }

        for handle in handles {
            local_sets.push(handle.join().expect("local-hashset worker panicked")?);
        }

        Ok::<(), LocalHashSetError>(())
    })?;
    let parse_collect_duration = collect_started.elapsed();

    let merge_started = Instant::now();
    let mut merged = HashSet::new();
    for local in local_sets {
        merged.extend(local);
    }

    Ok(VariantResult {
        unique: merged.len(),
        parse_collect_duration,
        merge_count_duration: merge_started.elapsed(),
    })
}

fn collect_chunk(data: &[u8], start: usize, end: usize) -> Result<HashSet<u32>, LocalHashSetError> {
    let mut set = HashSet::new();
    let chunk = &data[start..end];
    let mut line_start = 0usize;

    for (idx, &byte) in chunk.iter().enumerate() {
        if byte == b'\n' {
            collect_line(&mut set, &chunk[line_start..=idx], start + line_start)?;
            line_start = idx + 1;
        }
    }

    if line_start < chunk.len() {
        collect_line(&mut set, &chunk[line_start..], start + line_start)?;
    }

    Ok(set)
}

#[inline(always)]
fn collect_line(
    set: &mut HashSet<u32>,
    line: &[u8],
    byte_offset: usize,
) -> Result<(), LocalHashSetError> {
    let ip = parse_ipv4(line).ok_or(LocalHashSetError::InvalidIpv4 { byte_offset })?;
    set.insert(ip);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{run, LocalHashSetError};

    fn unique(
        result: Result<crate::variants::result::VariantResult, LocalHashSetError>,
    ) -> Result<usize, LocalHashSetError> {
        result.map(|value| value.unique)
    }

    #[test]
    fn counts_unique_ipv4_values() {
        let data = b"192.168.1.1\r\n10.0.0.5\n192.168.1.1\n8.8.8.8\n";

        assert_eq!(unique(run(data, 1)), Ok(3));
        assert_eq!(unique(run(data, 2)), Ok(3));
        assert_eq!(unique(run(data, 16)), Ok(3));
    }

    #[test]
    fn handles_final_line_without_newline() {
        let data = b"192.168.1.1\n10.0.0.5";

        assert_eq!(unique(run(data, 4)), Ok(2));
    }

    #[test]
    fn handles_ipv4_bounds_and_more_workers_than_records() {
        let data = b"0.0.0.0\n255.255.255.255\n0.0.0.0";

        assert_eq!(unique(run(data, 64)), Ok(2));
    }

    #[test]
    fn reports_invalid_worker_count() {
        assert_eq!(
            run(b"192.168.1.1\n", 0),
            Err(LocalHashSetError::InvalidWorkerCount)
        );
    }

    #[test]
    fn reports_invalid_ipv4_offset() {
        let data = b"192.168.1.1\n999.0.0.1\n10.0.0.5\n888.0.0.1\n";

        assert_eq!(
            run(data, 4),
            Err(LocalHashSetError::InvalidIpv4 {
                byte_offset: "192.168.1.1\n".len()
            })
        );
    }

    #[test]
    fn empty_input_has_zero_unique_values() {
        assert_eq!(unique(run(b"", 8)), Ok(0));
    }
}
