package main

import (
	"bufio"
	"crypto/sha256"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"strconv"
	"syscall"
	"time"
)

const bytesPerGB = 1024 * 1024 * 1024
const diskSafetyMarginBytes = 64 * 1024 * 1024

type generatorConfig struct {
	Output       string
	SizeGB       float64
	Unique       int
	Seed         int64
	Distribution string
}

type generatorStats struct {
	Output       string
	MetadataPath string
	TargetBytes  int64
	WrittenBytes int64
	Unique       int
	ActualUnique int
	Seed         int64
	Distribution string
	SHA256       string
}

func main() {
	cfg := parseFlags()

	stats, err := generate(cfg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "error=%q\n", err.Error())
		os.Exit(1)
	}

	fmt.Printf("output=%s\n", stats.Output)
	fmt.Printf("metadata=%s\n", stats.MetadataPath)
	fmt.Printf("target_bytes=%d\n", stats.TargetBytes)
	fmt.Printf("written_bytes=%d\n", stats.WrittenBytes)
	fmt.Printf("unique=%d\n", stats.Unique)
	fmt.Printf("actual_unique=%d\n", stats.ActualUnique)
	fmt.Printf("seed=%d\n", stats.Seed)
	fmt.Printf("distribution=%s\n", stats.Distribution)
	fmt.Println("status=ok")
}

func parseFlags() generatorConfig {
	cfg := generatorConfig{}

	flag.StringVar(&cfg.Output, "output", "", "output file path")
	flag.Float64Var(&cfg.SizeGB, "size-gb", 0, "target output size in GiB")
	flag.IntVar(&cfg.Unique, "unique", 0, "number of unique IPv4 addresses to use")
	flag.Int64Var(&cfg.Seed, "seed", 42, "deterministic seed")
	flag.StringVar(&cfg.Distribution, "distribution", "uniform", "distribution: uniform or skewed")
	flag.Parse()

	return cfg
}

func generate(cfg generatorConfig) (generatorStats, error) {
	targetBytes, err := validateConfig(cfg)
	if err != nil {
		return generatorStats{}, err
	}

	if err := ensureParentDir(cfg.Output); err != nil {
		return generatorStats{}, err
	}
	if err := ensureFreeSpace(cfg.Output, uint64(targetBytes)); err != nil {
		return generatorStats{}, err
	}

	outputDir := filepath.Dir(cfg.Output)
	if outputDir == "" {
		outputDir = "."
	}
	file, err := os.CreateTemp(outputDir, "."+filepath.Base(cfg.Output)+".incomplete-*")
	if err != nil {
		return generatorStats{}, err
	}
	tempOutput := file.Name()
	outputPublished := false
	defer func() {
		_ = file.Close()
		if !outputPublished {
			_ = os.Remove(tempOutput)
		}
	}()

	writer := bufio.NewWriterSize(file, 4*1024*1024)
	digest := sha256.New()
	stats := generatorStats{
		Output:       cfg.Output,
		MetadataPath: metadataPath(cfg.Output),
		TargetBytes:  targetBytes,
		Unique:       cfg.Unique,
		ActualUnique: cfg.Unique,
		Seed:         cfg.Seed,
		Distribution: cfg.Distribution,
	}

	line := make([]byte, 0, 16)
	writeIP := func(index int) error {
		line = appendIPv4Line(line[:0], ipForIndex(index, cfg.Seed))
		n, err := writer.Write(line)
		stats.WrittenBytes += int64(n)
		if err != nil {
			return err
		}
		if n != len(line) {
			return io.ErrShortWrite
		}
		_, _ = digest.Write(line)
		return nil
	}

	for index := 0; index < cfg.Unique && stats.WrittenBytes < targetBytes; index++ {
		if err := writeIP(index); err != nil {
			return generatorStats{}, err
		}
	}

	chooser := newIndexChooser(cfg.Unique, cfg.Seed, cfg.Distribution)
	for stats.WrittenBytes < targetBytes {
		if err := writeIP(chooser.next()); err != nil {
			return generatorStats{}, err
		}
	}

	if err := writer.Flush(); err != nil {
		return generatorStats{}, err
	}
	if err := file.Sync(); err != nil {
		return generatorStats{}, err
	}
	if err := file.Close(); err != nil {
		return generatorStats{}, err
	}
	if err := os.Chmod(tempOutput, 0o644); err != nil {
		return generatorStats{}, err
	}
	stats.SHA256 = fmt.Sprintf("%x", digest.Sum(nil))

	tempMetadata, err := writeMetadataTemp(cfg, stats)
	if err != nil {
		return generatorStats{}, err
	}
	metadataPublished := false
	defer func() {
		if !metadataPublished {
			_ = os.Remove(tempMetadata)
		}
	}()

	if err := os.Rename(tempOutput, cfg.Output); err != nil {
		return generatorStats{}, err
	}
	outputPublished = true
	if err := os.Rename(tempMetadata, stats.MetadataPath); err != nil {
		return generatorStats{}, err
	}
	metadataPublished = true

	return stats, nil
}

func validateConfig(cfg generatorConfig) (int64, error) {
	if cfg.Output == "" {
		return 0, errors.New("--output is required")
	}
	if cfg.SizeGB <= 0 || math.IsNaN(cfg.SizeGB) || math.IsInf(cfg.SizeGB, 0) {
		return 0, errors.New("--size-gb must be a positive finite number")
	}
	if cfg.Unique <= 0 {
		return 0, errors.New("--unique must be greater than zero")
	}
	if uint64(cfg.Unique) > uint64(math.MaxUint32)+1 {
		return 0, errors.New("--unique cannot exceed the IPv4 address space")
	}
	if cfg.Distribution != "uniform" && cfg.Distribution != "skewed" {
		return 0, errors.New("--distribution must be uniform or skewed")
	}

	targetBytes := math.Ceil(cfg.SizeGB * bytesPerGB)
	if targetBytes > float64(math.MaxInt64) {
		return 0, errors.New("--size-gb is too large")
	}
	if targetBytes < 1 {
		targetBytes = 1
	}
	minBytes := minimumBytesForUniqueSet(cfg.Unique, cfg.Seed)
	if minBytes > int64(targetBytes) {
		return 0, fmt.Errorf(
			"--size-gb is too small for --unique=%d: need at least %d bytes to write every requested unique IP once, target is %.0f bytes",
			cfg.Unique,
			minBytes,
			targetBytes,
		)
	}

	return int64(targetBytes), nil
}

func minimumBytesForUniqueSet(unique int, seed int64) int64 {
	var total int64
	line := make([]byte, 0, 16)
	for index := 0; index < unique; index++ {
		line = appendIPv4Line(line[:0], ipForIndex(index, seed))
		total += int64(len(line))
	}
	return total
}

func ensureParentDir(path string) error {
	dir := filepath.Dir(path)
	if dir == "." || dir == "" {
		return nil
	}
	return os.MkdirAll(dir, 0o755)
}

func ensureFreeSpace(path string, targetBytes uint64) error {
	dir := filepath.Dir(path)
	if dir == "" {
		dir = "."
	}

	var stat syscall.Statfs_t
	if err := syscall.Statfs(dir, &stat); err != nil {
		return fmt.Errorf("check free disk space for %s: %w", dir, err)
	}

	availableBytes := stat.Bavail * uint64(stat.Bsize)
	if existing, err := os.Stat(path); err == nil && !existing.IsDir() {
		availableBytes += uint64(existing.Size())
	}

	requiredBytes := targetBytes + diskSafetyMarginBytes
	if availableBytes < requiredBytes {
		return fmt.Errorf(
			"not enough free disk space for %s: need %s plus %s safety margin, available %s; reduce --size-gb or choose another --output filesystem",
			path,
			formatBytes(targetBytes),
			formatBytes(diskSafetyMarginBytes),
			formatBytes(availableBytes),
		)
	}

	return nil
}

func formatBytes(bytes uint64) string {
	return fmt.Sprintf("%.2f GiB", float64(bytes)/bytesPerGB)
}

func metadataPath(output string) string {
	return output + ".metadata.txt"
}

func writeMetadataTemp(cfg generatorConfig, stats generatorStats) (string, error) {
	contents := fmt.Sprintf(
		"schema_version=linerate.dataset/v1\ncreated_at_utc=%s\noutput=%s\ntarget_bytes=%d\nwritten_bytes=%d\nsha256=%s\nrequested_unique=%d\nactual_unique=%d\nseed=%d\ndistribution=%s\nsize_gb=%g\nstatus=ok\n",
		time.Now().UTC().Format(time.RFC3339),
		stats.Output,
		stats.TargetBytes,
		stats.WrittenBytes,
		stats.SHA256,
		stats.Unique,
		stats.ActualUnique,
		stats.Seed,
		stats.Distribution,
		cfg.SizeGB,
	)
	dir := filepath.Dir(stats.MetadataPath)
	if dir == "" {
		dir = "."
	}
	file, err := os.CreateTemp(dir, "."+filepath.Base(stats.MetadataPath)+".incomplete-*")
	if err != nil {
		return "", err
	}
	path := file.Name()
	cleanup := true
	defer func() {
		_ = file.Close()
		if cleanup {
			_ = os.Remove(path)
		}
	}()
	if _, err := file.WriteString(contents); err != nil {
		return "", err
	}
	if err := file.Sync(); err != nil {
		return "", err
	}
	if err := file.Close(); err != nil {
		return "", err
	}
	if err := os.Chmod(path, 0o644); err != nil {
		return "", err
	}
	cleanup = false
	return path, nil
}

type indexChooser struct {
	unique       int
	distribution string
	rng          *rand.Rand
	offset       int
	sequence     uint64
	heavyCount   int
}

func newIndexChooser(unique int, seed int64, distribution string) *indexChooser {
	rng := rand.New(rand.NewSource(seed))
	offset := 0
	if unique > 1 {
		offset = rng.Intn(unique)
	}

	heavyCount := unique / 100
	if heavyCount < 1 {
		heavyCount = 1
	}
	if heavyCount > 1024 {
		heavyCount = 1024
	}
	if heavyCount > unique {
		heavyCount = unique
	}

	return &indexChooser{
		unique:       unique,
		distribution: distribution,
		rng:          rng,
		offset:       offset,
		heavyCount:   heavyCount,
	}
}

func (c *indexChooser) next() int {
	if c.unique == 1 {
		return 0
	}

	if c.distribution == "uniform" {
		index := int((uint64(c.offset) + c.sequence) % uint64(c.unique))
		c.sequence++
		return index
	}

	if c.heavyCount == c.unique || c.rng.Intn(100) < 80 {
		return c.rng.Intn(c.heavyCount)
	}

	return c.heavyCount + c.rng.Intn(c.unique-c.heavyCount)
}

func ipForIndex(index int, seed int64) uint32 {
	x := uint32(index) + uint32(seed)
	x ^= x >> 16
	x *= 0x7feb352d
	x ^= x >> 15
	x *= 0x846ca68b
	x ^= x >> 16
	return x
}

func appendIPv4Line(dst []byte, ip uint32) []byte {
	dst = strconv.AppendUint(dst, uint64(byte(ip>>24)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip>>16)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip>>8)), 10)
	dst = append(dst, '.')
	dst = strconv.AppendUint(dst, uint64(byte(ip)), 10)
	dst = append(dst, '\n')
	return dst
}
