use std::time::Duration;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct VariantResult {
    pub unique: usize,
    pub parse_collect_duration: Duration,
    pub merge_count_duration: Duration,
}

impl VariantResult {
    pub fn empty() -> Self {
        Self {
            unique: 0,
            parse_collect_duration: Duration::ZERO,
            merge_count_duration: Duration::ZERO,
        }
    }
}
