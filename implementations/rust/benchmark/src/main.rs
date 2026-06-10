use ipdedup_rust::util::mmap::MmapFile;
use ipdedup_rust::variants::{atomic_bitmap, local_bitmap, local_hashset};
use std::env;
use std::error::Error;
use std::fmt;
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
                    "usage: ipdedup-rust --variant atomic-bitmap|local-bitmap|local-hashset --workers <N> --file <path>".to_string(),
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
            "throughput_gb_s={:.4}",
            throughput_gbs(self.file_bytes, self.duration)
        );
    }
}

fn run_benchmark(config: Config) -> Result<BenchmarkResult, Box<dyn Error>> {
    let mapped = MmapFile::open(&config.file)?;
    let started = Instant::now();
    let unique = run_variant(&config.variant, mapped.as_bytes(), config.workers)?;
    let duration = started.elapsed();

    Ok(BenchmarkResult {
        language: "rust",
        variant: config.variant,
        workers: config.workers,
        file_bytes: mapped.len(),
        unique,
        duration,
    })
}

fn run_variant(variant: &str, data: &[u8], workers: usize) -> Result<usize, Box<dyn Error>> {
    match variant {
        "atomic-bitmap" => Ok(atomic_bitmap::run(data, workers)?),
        "local-bitmap" => Ok(local_bitmap::run(data, workers)?),
        "local-hashset" => Ok(local_hashset::run(data, workers)?),
        _ => Err(Box::new(CliError(format!("unknown variant {variant:?}")))),
    }
}

fn throughput_gbs(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }

    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
