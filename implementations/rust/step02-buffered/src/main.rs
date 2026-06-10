use std::collections::HashSet;
use std::env;
use std::error::Error;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::net::Ipv4Addr;
use std::time::{Duration, Instant};

fn main() {
    match parse_file_arg().and_then(run) {
        Ok(result) => result.print("step02-buffered"),
        Err(err) => {
            eprintln!("error={:?}", err.to_string());
            std::process::exit(1);
        }
    }
}

struct ResultRow {
    file_bytes: u64,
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

fn parse_file_arg() -> Result<String, Box<dyn Error>> {
    let mut args = env::args().skip(1);
    match (args.next().as_deref(), args.next()) {
        (Some("--file"), Some(path)) => Ok(path),
        _ => Err("usage: cargo run --release -- --file <path>".into()),
    }
}

fn run(path: String) -> Result<ResultRow, Box<dyn Error>> {
    let file = File::open(&path)?;
    let file_bytes = file.metadata()?.len();
    let reader = BufReader::with_capacity(1 << 20, file);
    let mut unique = HashSet::new();

    let started = Instant::now();
    for line in reader.lines() {
        let line = line?;
        line.parse::<Ipv4Addr>()?;
        unique.insert(line);
    }

    Ok(ResultRow {
        file_bytes,
        unique: unique.len(),
        duration: started.elapsed(),
    })
}

fn throughput_gbs(file_bytes: u64, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }
    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
