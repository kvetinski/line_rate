mod mmap;

use mmap::MmapFile;
use std::collections::HashSet;
use std::env;
use std::error::Error;
use std::net::Ipv4Addr;
use std::str;
use std::time::{Duration, Instant};

fn main() {
    match parse_file_arg().and_then(run) {
        Ok(result) => result.print("step03-mmap"),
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
            collect_line(&mut unique, &data[line_start..=idx])?;
            line_start = idx + 1;
        }
    }
    if line_start < data.len() {
        collect_line(&mut unique, &data[line_start..])?;
    }

    Ok(ResultRow {
        file_bytes: mapped.len(),
        unique: unique.len(),
        duration: started.elapsed(),
    })
}

fn collect_line(unique: &mut HashSet<String>, line: &[u8]) -> Result<(), Box<dyn Error>> {
    let text = str::from_utf8(trim_line_end(line))?;
    text.parse::<Ipv4Addr>()?;
    unique.insert(text.to_string());
    Ok(())
}

fn trim_line_end(mut line: &[u8]) -> &[u8] {
    if line.last() == Some(&b'\n') {
        line = &line[..line.len() - 1];
    }
    if line.last() == Some(&b'\r') {
        line = &line[..line.len() - 1];
    }
    line
}

fn throughput_gbs(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }
    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}
