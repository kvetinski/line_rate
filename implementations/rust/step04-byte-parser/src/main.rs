mod mmap;
mod parser;

use mmap::MmapFile;
use parser::parse_ipv4;
use std::collections::HashSet;
use std::env;
use std::error::Error;
use std::time::{Duration, Instant};

fn main() {
    match parse_file_arg().and_then(run) {
        Ok(result) => result.print("step04-byte-parser"),
        Err(err) => {
            eprintln!("error={:?}", err.to_string());
            std::process::exit(1);
        }
    }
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

fn parse_file_arg() -> Result<String, Box<dyn Error>> {
    let mut args = env::args().skip(1);
    match (args.next().as_deref(), args.next()) {
        (Some("--file"), Some(path)) => Ok(path),
        _ => Err("usage: cargo run --release -- --file <path>".into()),
    }
}

fn run(path: String) -> Result<ResultRow, Box<dyn Error>> {
    // SAFETY: this tutorial treats its input as immutable for the mapping lifetime.
    let mapped = unsafe { MmapFile::open(path) }?;
    let data = mapped.as_bytes();
    let mut unique = HashSet::new();
    let mut line_start = 0usize;

    let started = Instant::now();
    for (idx, &byte) in data.iter().enumerate() {
        if byte == b'\n' {
            collect_line(&mut unique, &data[line_start..=idx], line_start)?;
            line_start = idx + 1;
        }
    }
    if line_start < data.len() {
        collect_line(&mut unique, &data[line_start..], line_start)?;
    }

    Ok(ResultRow {
        file_bytes: mapped.len(),
        unique: unique.len(),
        duration: started.elapsed(),
    })
}

fn collect_line(
    unique: &mut HashSet<u32>,
    line: &[u8],
    byte_offset: usize,
) -> Result<(), Box<dyn Error>> {
    let ip = parse_ipv4(line)
        .ok_or_else(|| format!("invalid IPv4 line at byte offset {byte_offset}"))?;
    unique.insert(ip);
    Ok(())
}

fn throughput_gbs(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }
    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
