use ipdedup_rust::parser::{parse_ipv4, MAX_IPV4_LINE_BYTES};
use ipdedup_rust::resource::{read_resource_stats, ResourceStats};
use ipdedup_rust::util::mmap::MmapFile;
use ipdedup_rust::variants::result::VariantResult;
use ipdedup_rust::variants::{atomic_bitmap, local_bitmap, local_hashset};
use serde::Serialize;
use std::collections::HashSet;
use std::env;
use std::error::Error;
use std::fmt;
use std::fs::File;
use std::io::{self, BufRead, BufReader, Read, Write};
use std::process;
use std::time::{Duration, Instant};

fn main() {
    if let Err(err) = run_cli() {
        eprintln!("error={:?}", err.to_string());
        process::exit(1);
    }
}

fn run_cli() -> Result<(), Box<dyn Error>> {
    let result = parse_args().and_then(run_benchmark)?;
    let stdout = io::stdout();
    result.write(&mut stdout.lock())?;
    Ok(())
}

#[derive(Debug, Clone)]
struct Config {
    variant: String,
    workers: usize,
    file: String,
    output_format: OutputFormat,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum OutputFormat {
    Text,
    Json,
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
    let mut output_format = OutputFormat::Text;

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
            "--format" => {
                let value = args
                    .next()
                    .ok_or_else(|| CliError("--format requires a value".to_string()))?;
                output_format = match value.as_str() {
                    "text" => OutputFormat::Text,
                    "json" => OutputFormat::Json,
                    _ => {
                        return Err(Box::new(CliError(
                            "--format must be text or json".to_string(),
                        )));
                    }
                };
            }
            "--help" | "-h" => {
                return Err(Box::new(CliError(
                    "usage: ipdedup-rust --variant atomic-bitmap|local-bitmap|local-hashset|streaming-hashset --workers <N> --file <path> [--format text|json]".to_string(),
                )));
            }
            _ => return Err(Box::new(CliError(format!("unknown argument {arg:?}")))),
        }
    }

    let config = Config {
        variant: variant.ok_or_else(|| CliError("--variant is required".to_string()))?,
        workers: workers.ok_or_else(|| CliError("--workers is required".to_string()))?,
        file: file.ok_or_else(|| CliError("--file is required".to_string()))?,
        output_format,
    };

    if config.workers == 0 {
        return Err(Box::new(CliError(
            "--workers must be greater than zero".to_string(),
        )));
    }

    Ok(config)
}

#[derive(Debug)]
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
    output_format: OutputFormat,
}

#[derive(Serialize)]
struct BenchmarkJson<'a> {
    language: &'a str,
    variant: &'a str,
    workers: usize,
    file_bytes: usize,
    unique: usize,
    duration_ns: u128,
    parse_collect_ns: u128,
    merge_count_ns: u128,
    throughput_gib_s: f64,
    peak_rss_kib: i64,
    minor_page_faults: i64,
    major_page_faults: i64,
}

impl BenchmarkResult {
    fn write(&self, writer: &mut impl Write) -> io::Result<()> {
        match self.output_format {
            OutputFormat::Text => self.write_text(writer),
            OutputFormat::Json => self.write_json(writer),
        }
    }

    fn write_text(&self, writer: &mut impl Write) -> io::Result<()> {
        let throughput = throughput_gib_s(self.file_bytes, self.duration);
        writeln!(writer, "language={}", self.language)?;
        writeln!(writer, "variant={}", self.variant)?;
        writeln!(writer, "workers={}", self.workers)?;
        writeln!(writer, "file_bytes={}", self.file_bytes)?;
        writeln!(writer, "unique={}", self.unique)?;
        writeln!(writer, "duration_ns={}", self.duration.as_nanos())?;
        writeln!(
            writer,
            "parse_collect_ns={}",
            self.parse_collect_duration.as_nanos()
        )?;
        writeln!(
            writer,
            "merge_count_ns={}",
            self.merge_count_duration.as_nanos()
        )?;
        writeln!(writer, "duration_ms={}", self.duration.as_millis())?;
        writeln!(
            writer,
            "parse_collect_ms={}",
            self.parse_collect_duration.as_millis()
        )?;
        writeln!(
            writer,
            "merge_count_ms={}",
            self.merge_count_duration.as_millis()
        )?;
        writeln!(writer, "throughput_gib_s={throughput:.9}")?;
        // Legacy compatibility: this value has always been GiB/s despite the old key.
        writeln!(writer, "throughput_gb_s={throughput:.4}")?;
        writeln!(writer, "peak_rss_kib={}", self.resources.peak_rss_kib)?;
        writeln!(
            writer,
            "minor_page_faults={}",
            self.resources.minor_page_faults
        )?;
        writeln!(
            writer,
            "major_page_faults={}",
            self.resources.major_page_faults
        )
    }

    fn write_json(&self, writer: &mut impl Write) -> io::Result<()> {
        let row = BenchmarkJson {
            language: self.language,
            variant: &self.variant,
            workers: self.workers,
            file_bytes: self.file_bytes,
            unique: self.unique,
            duration_ns: self.duration.as_nanos(),
            parse_collect_ns: self.parse_collect_duration.as_nanos(),
            merge_count_ns: self.merge_count_duration.as_nanos(),
            throughput_gib_s: throughput_gib_s(self.file_bytes, self.duration),
            peak_rss_kib: self.resources.peak_rss_kib,
            minor_page_faults: self.resources.minor_page_faults,
            major_page_faults: self.resources.major_page_faults,
        };
        serde_json::to_writer(&mut *writer, &row).map_err(io::Error::other)?;
        writeln!(writer)
    }
}

fn run_benchmark(config: Config) -> Result<BenchmarkResult, Box<dyn Error>> {
    match config.variant.as_str() {
        "streaming-hashset" => {
            if config.workers != 1 {
                return Err(Box::new(CliError(
                    "streaming-hashset requires exactly one worker".to_string(),
                )));
            }
            return run_streaming_benchmark(config);
        }
        "atomic-bitmap" | "local-bitmap" | "local-hashset" => {}
        variant => {
            return Err(Box::new(CliError(format!("unknown variant {variant:?}"))));
        }
    }

    // SAFETY: LineRate benchmark datasets are treated as immutable inputs.
    // The benchmark runner does not modify or truncate the file, and its
    // documented protocol requires exclusive control for the duration of a run.
    let mapped = unsafe { MmapFile::open(&config.file) }?;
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
        output_format: config.output_format,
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
        output_format: config.output_format,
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
        let read = (&mut reader)
            .take((MAX_IPV4_LINE_BYTES + 1) as u64)
            .read_until(b'\n', &mut buffer)?;
        if read == 0 {
            break;
        }

        file_bytes += read;
        if read > MAX_IPV4_LINE_BYTES {
            return Err(Box::new(CliError(format!(
                "IPv4 line at byte offset {byte_offset} exceeds {MAX_IPV4_LINE_BYTES} bytes"
            ))));
        }
        let ip = parse_ipv4(&buffer)
            .ok_or_else(|| CliError(format!("invalid IPv4 line at byte offset {byte_offset}")))?;
        set.insert(ip);
        byte_offset += read;
    }

    Ok((set.len(), file_bytes))
}

fn throughput_gib_s(file_bytes: usize, duration: Duration) -> f64 {
    if duration.is_zero() {
        return 0.0;
    }

    (file_bytes as f64 / 1024.0 / 1024.0 / 1024.0) / duration.as_secs_f64()
}

#[cfg(test)]
mod tests {
    use super::{
        run_benchmark, run_streaming_hashset, BenchmarkResult, Config, OutputFormat, ResourceStats,
    };
    use std::fs;
    use std::path::PathBuf;
    use std::time::Duration;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn json_output_has_typed_cross_language_fields() {
        let result = sample_result(OutputFormat::Json);
        let mut output = Vec::new();
        result.write(&mut output).expect("write JSON");

        assert_eq!(
            String::from_utf8(output).expect("JSON is UTF-8"),
            concat!(
                "{\"language\":\"rust\",\"variant\":\"local-hashset\",\"workers\":4,",
                "\"file_bytes\":1073741824,\"unique\":17,\"duration_ns\":2000000000,",
                "\"parse_collect_ns\":1250000000,\"merge_count_ns\":750000000,",
                "\"throughput_gib_s\":0.5,\"peak_rss_kib\":123,",
                "\"minor_page_faults\":45,\"major_page_faults\":6}\n"
            )
        );
    }

    #[test]
    fn text_output_includes_precise_and_legacy_fields() {
        let result = sample_result(OutputFormat::Text);
        let mut output = Vec::new();
        result.write(&mut output).expect("write text");
        let output = String::from_utf8(output).expect("text is UTF-8");

        for field in [
            "duration_ns=2000000000\n",
            "parse_collect_ns=1250000000\n",
            "merge_count_ns=750000000\n",
            "throughput_gib_s=0.500000000\n",
            "duration_ms=2000\n",
            "throughput_gb_s=0.5000\n",
        ] {
            assert!(output.contains(field), "missing {field:?} in:\n{output}");
        }
    }

    #[test]
    fn streaming_hashset_rejects_multiple_workers_before_opening_file() {
        let error = run_benchmark(Config {
            variant: "streaming-hashset".to_string(),
            workers: 2,
            file: "not-opened".to_string(),
            output_format: OutputFormat::Json,
        })
        .expect_err("multiple streaming workers must fail");

        assert!(error.to_string().contains("exactly one worker"));
    }

    #[test]
    fn rejects_unknown_variant_before_opening_file() {
        let error = run_benchmark(Config {
            variant: "unknown".to_string(),
            workers: 1,
            file: "not-opened".to_string(),
            output_format: OutputFormat::Json,
        })
        .expect_err("unknown variant must fail");

        assert!(error.to_string().contains("unknown variant"));
    }

    #[test]
    fn streaming_hashset_handles_bounds_crlf_and_missing_final_newline() {
        let path = temp_path("streaming-valid");
        let input = b"0.0.0.0\r\n255.255.255.255\n0.0.0.0";
        fs::write(&path, input).expect("write input");

        let (unique, file_bytes) =
            run_streaming_hashset(path.to_str().expect("UTF-8 path")).expect("streaming run");
        assert_eq!(unique, 2);
        assert_eq!(file_bytes, input.len());

        fs::remove_file(path).expect("remove input");
    }

    #[test]
    fn streaming_hashset_reports_invalid_offset() {
        let path = temp_path("streaming-invalid");
        fs::write(&path, b"0.0.0.0\n0000.2.3.4\n").expect("write input");

        let error = run_streaming_hashset(path.to_str().expect("UTF-8 path"))
            .expect_err("invalid input must fail");
        assert!(
            error
                .to_string()
                .contains("invalid IPv4 line at byte offset 8"),
            "error={error}"
        );

        fs::remove_file(path).expect("remove input");
    }

    #[test]
    fn streaming_hashset_rejects_overlong_line() {
        let path = temp_path("streaming-overlong");
        fs::write(&path, b"000000000000000000.1.2.3\n").expect("write input");

        let error = run_streaming_hashset(path.to_str().expect("UTF-8 path"))
            .expect_err("overlong input must fail");
        assert!(
            error.to_string().contains("exceeds 17 bytes"),
            "error={error}"
        );

        fs::remove_file(path).expect("remove input");
    }

    fn sample_result(output_format: OutputFormat) -> BenchmarkResult {
        BenchmarkResult {
            language: "rust",
            variant: "local-hashset".to_string(),
            workers: 4,
            file_bytes: 1 << 30,
            unique: 17,
            duration: Duration::from_secs(2),
            parse_collect_duration: Duration::from_millis(1_250),
            merge_count_duration: Duration::from_millis(750),
            resources: ResourceStats {
                peak_rss_kib: 123,
                minor_page_faults: 45,
                major_page_faults: 6,
            },
            output_format,
        }
    }

    fn temp_path(name: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("clock after epoch")
            .as_nanos();
        std::env::temp_dir().join(format!(
            "linerate-rust-main-{name}-{}-{nanos}",
            std::process::id()
        ))
    }
}
