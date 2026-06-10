use std::fmt;

pub const IPV4_BITMAP_WORDS: usize = 1 << 26;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum BitmapError {
    InvalidWorkerCount,
    InvalidBitmapWordCount,
    InvalidIpv4 { byte_offset: usize },
    BitmapTooSmall { byte_offset: usize },
}

impl fmt::Display for BitmapError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidWorkerCount => write!(f, "workers must be greater than zero"),
            Self::InvalidBitmapWordCount => {
                write!(f, "bitmap word count must be greater than zero")
            }
            Self::InvalidIpv4 { byte_offset } => {
                write!(f, "invalid IPv4 line at byte offset {byte_offset}")
            }
            Self::BitmapTooSmall { byte_offset } => {
                write!(
                    f,
                    "IPv4 value at byte offset {byte_offset} exceeds bitmap word count"
                )
            }
        }
    }
}

impl std::error::Error for BitmapError {}

#[inline(always)]
pub fn bit_position(
    ip: u32,
    word_count: usize,
    byte_offset: usize,
) -> Result<(usize, u64), BitmapError> {
    let word_index = (ip >> 6) as usize;
    if word_index >= word_count {
        return Err(BitmapError::BitmapTooSmall { byte_offset });
    }

    Ok((word_index, 1u64 << (ip & 63)))
}

#[allow(dead_code)]
pub fn count_bits(bitmap: &[u64]) -> usize {
    bitmap.iter().map(|word| word.count_ones() as usize).sum()
}
