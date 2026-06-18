use ipdedup_rust::parser::parse_ipv4;
use ipdedup_rust::resource::{read_resource_stats, ResourceStats};
use ipdedup_rust::util::mmap::MmapFile;
use ipdedup_rust::variants::result::VariantResult;
use ipdedup_rust::variants::{atomic_bitmap, local_bitmap, local_hashset};
use std::collections::HashSet;
use std::env;
use std::error::Error;
use std::fmt;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::process;
use std::time::{Duration, Instant};

fn main() {
    match parse_args().and_then(run_benchmark) {
        Ok(result) => result.print(),
        Err(err) => {
            eprintln!("error={:?}", err.to_string());
            process::exit(1);
        }
    }
}

#[derive(Debug, Clone)]
struct Config {
    variant: String,
    workers: usize,
    file: String,
}

#[derive(Debug)]
struct CliError(String);

impl fmt::Display for CliError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl Error for CliError {}

fn parse_args() -> Result<Config, Box<dyn Error>> {
    let mut args = env::args().skip(1);
    let mut variant = None;
    let mut workers = None;
    let mut file = None;

    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--variant" => variant = args.next(),
            "--workers" => {
                let value = args
                    .next()
                    .ok_or_else(|| CliError("--workers requires a value".to_string()))?;
                workers = Some(value.parse::<usize>()?);
            }
            "--file" => file = args.next(),
            "--help" | "-h" => {
                return Err(Box::new(CliError(
                    "usage: ipdedup-rust --variant atomic-bitmap|local-bitmap|local-hashset|streaming-hashset --workers <N> --file <path>".to_string(),
                )));
            }
            _ => return Err(Box::new(CliError(format!("unknown argument {arg:?}")))),
        }
    }

    let config = Config {
        variant: variant.ok_or_else(|| CliError("--variant is required".to_string()))?,
        workers: workers.ok_or_else(|| CliError("--workers is required".to_string()))?,
        file: file.ok_or_else(|| CliError("--file is required".to_string()))?,
    };

    if config.workers == 0 {
        return Err(Box::new(CliError(
            "--workers must be greater than zero".to_string(),
        )));
    }

    Ok(config)
}

struct BenchmarkResult {
    language: &'static str,
    variant: String,
    workers: usize,
    file_bytes: usize,
    unique: usize,
    duration: Duration,
    parse_collect_duration: Duration,
    merge_count_duration: Duration,
    resources: ResourceStats,
}

impl BenchmarkResult {
    fn print(&self) {
        println!("language={}", self.language);
        println!("variant={}", self.variant);
        println!("workers={}", self.workers);
        println!("file_bytes={}", self.file_bytes);
        println!("unique={}", self.unique);
        println!("duration_ms={}", self.duration.as_millis());
        println!(
            "parse_collect_ms={}",
            self.parse_collect_duration.as_millis()
        );
        println!("merge_count_ms={}", self.merge_count_duration.as_millis());
        println!(
            "throughput_gb_s={:.4}",
            throughput_gbs(self.file_bytes, self.duration)
        );
        println!("peak_rss_kib={}", self.resources.peak_rss_kib);
        println!("minor_page_faults={}", self.resources.minor_page_faults);
        println!("major_page_faults={}", self.resources.major_page_faults);
    }
}

fn run_benchmark(config: Config) -> Result<BenchmarkResult, Box<dyn Error>> {
    if config.variant == "streaming-hashset" {
        return run_streaming_benchmark(config);
    }

    let mapped = MmapFile::open(&config.file)?;
    let started = Instant::now();
    let variant_result = run_variant(&config.variant, mapped.as_bytes(), config.workers)?;
    let duration = started.elapsed();

    Ok(BenchmarkResult {
        language: "rust",
        variant: config.variant,
        workers: config.workers,
        file_bytes: mapped.len(),
        unique: variant_result.unique,
        duration,
        parse_collect_duration: variant_result.parse_collect_duration,
        merge_count_duration: variant_result.merge_count_duration,
        resources: read_resource_stats(),
    })
}

fn run_variant(
    variant: &str,
    data: &[u8],
    workers: usize,
) -> Result<VariantResult, Box<dyn Error>> {
    match variant {
        "atomic-bitmap" => Ok(atomic_bitmap::run(data, workers)?),
        "local-bitmap" => Ok(local_bitmap::run(data, workers)?),
        "local-hashset" => Ok(local_hashset::run(data, workers)?),
        _ => Err(Box::new(CliError(format!("unknown variant {variant:?}")))),
    }
}

fn run_streaming_benchmark(config: Config) -> Result<BenchmarkResult, Box<dyn Error>> {
    let started = Instant::now();
    let (unique, file_bytes) = run_streaming_hashset(&config.file)?;
    let duration = started.elapsed();

    Ok(BenchmarkResult {
        language: "rust",
        variant: config.variant,
        workers: config.workers,
        file_bytes,
        unique,
        duration,
        parse_collect_duration: duration,
        merge_count_duration: Duration::ZERO,
        resources: read_resource_stats(),
    })
}

fn run_streaming_hashset(path: &str) -> Result<(usize, usize), Box<dyn Error>> {
    let file = File::open(path)?;
    let mut reader = BufReader::with_capacity(4 * 1024 * 1024, file);
    let mut set = HashSet::new();
    let mut buffer = Vec::new();
    let mut file_bytes = 0usize;
    let mut byte_offset = 0usize;

    loop {
        buffer.clear();
        let read = reader.read_until(b'\n', &mut buffer)?;
        if read == 0 {
            break;
        }

        file_bytes += read;
        let ip = parse_ipv4(&buffer)
            .ok_or_else(|| CliError(format!("invalid IPv4 line at byte offset {byte_offset}")))?;
        set.insert(ip);
        byte_offset += read;
    }

    Ok((set.len(), file_bytes))
}

fn throughput_gbs(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }

    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
