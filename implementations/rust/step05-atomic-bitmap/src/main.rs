mod parser;
mod util;
mod variants;

use std::env;
use std::error::Error;
use std::time::{Duration, Instant};
use util::mmap::MmapFile;
use variants::atomic_bitmap;

fn main() {
    match parse_args().and_then(run) {
        Ok(result) => result.print("step05-atomic-bitmap"),
        Err(err) => {
            eprintln!("error={:?}", err.to_string());
            std::process::exit(1);
        }
    }
}

struct Config {
    file: String,
    workers: usize,
}

struct ResultRow {
    file_bytes: usize,
    unique: usize,
    duration: Duration,
}

impl ResultRow {
    fn print(&self, step: &str) {
        println!("language=rust");
        println!("step={step}");
        println!("file_bytes={}", self.file_bytes);
        println!("unique={}", self.unique);
        println!("duration_ms={}", self.duration.as_millis());
        println!(
            "throughput_gb_s={:.4}",
            throughput_gbs(self.file_bytes, self.duration)
        );
    }
}

fn parse_args() -> Result<Config, Box<dyn Error>> {
    let mut args = env::args().skip(1);
    let mut file = None;
    let mut workers = std::thread::available_parallelism()?.get();

    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--file" => file = args.next(),
            "--workers" => workers = args.next().ok_or("--workers requires a value")?.parse()?,
            _ => return Err(format!("unknown argument {arg:?}").into()),
        }
    }

    if workers == 0 {
        return Err("--workers must be greater than zero".into());
    }

    Ok(Config {
        file: file.ok_or("--file is required")?,
        workers,
    })
}

fn run(config: Config) -> Result<ResultRow, Box<dyn Error>> {
    // SAFETY: this tutorial treats its input as immutable for the mapping lifetime.
    let mapped = unsafe { MmapFile::open(config.file) }?;
    let started = Instant::now();
    let unique = atomic_bitmap::run(mapped.as_bytes(), config.workers)?;

    Ok(ResultRow {
        file_bytes: mapped.len(),
        unique,
        duration: started.elapsed(),
    })
}

fn throughput_gbs(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }
    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
