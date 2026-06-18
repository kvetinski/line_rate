use std::fs;

#[derive(Debug, Clone, Copy)]
pub struct ResourceStats {
    pub peak_rss_kib: i64,
    pub minor_page_faults: i64,
    pub major_page_faults: i64,
}

pub fn read_resource_stats() -> ResourceStats {
    let mut stats = ResourceStats {
        peak_rss_kib: -1,
        minor_page_faults: -1,
        major_page_faults: -1,
    };

    if let Ok(status) = fs::read_to_string("/proc/self/status") {
        for line in status.lines() {
            if !line.starts_with("VmHWM:") {
                continue;
            }
            if let Some(value) = line.split_whitespace().nth(1) {
                if let Ok(parsed) = value.parse::<i64>() {
                    stats.peak_rss_kib = parsed;
                }
            }
            break;
        }
    }

    if let Ok(stat) = fs::read_to_string("/proc/self/stat") {
        if let Some((minor, major)) = parse_proc_stat_faults(&stat) {
            stats.minor_page_faults = minor;
            stats.major_page_faults = major;
        }
    }

    stats
}

fn parse_proc_stat_faults(stat: &str) -> Option<(i64, i64)> {
    let end = stat.rfind(')')?;
    let fields = stat.get(end + 2..)?.split_whitespace().collect::<Vec<_>>();
    if fields.len() <= 9 {
        return None;
    }

    let minor = fields[7].parse::<i64>().ok()?;
    let major = fields[9].parse::<i64>().ok()?;
    Some((minor, major))
}
