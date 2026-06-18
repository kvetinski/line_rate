package main

import (
	"os"
	"strconv"
	"strings"
)

type resourceStats struct {
	peakRSSKiB      int64
	minorPageFaults int64
	majorPageFaults int64
}

func readResourceStats() resourceStats {
	stats := resourceStats{
		peakRSSKiB:      -1,
		minorPageFaults: -1,
		majorPageFaults: -1,
	}

	if data, err := os.ReadFile("/proc/self/status"); err == nil {
		for _, line := range strings.Split(string(data), "\n") {
			if !strings.HasPrefix(line, "VmHWM:") {
				continue
			}
			fields := strings.Fields(line)
			if len(fields) >= 2 {
				if value, err := strconv.ParseInt(fields[1], 10, 64); err == nil {
					stats.peakRSSKiB = value
				}
			}
			break
		}
	}

	if data, err := os.ReadFile("/proc/self/stat"); err == nil {
		if minflt, majflt, ok := parseProcStatFaults(string(data)); ok {
			stats.minorPageFaults = minflt
			stats.majorPageFaults = majflt
		}
	}

	return stats
}

func parseProcStatFaults(stat string) (int64, int64, bool) {
	end := strings.LastIndex(stat, ")")
	if end < 0 || end+2 >= len(stat) {
		return 0, 0, false
	}

	fields := strings.Fields(stat[end+2:])
	if len(fields) <= 9 {
		return 0, 0, false
	}

	minflt, err := strconv.ParseInt(fields[7], 10, 64)
	if err != nil {
		return 0, 0, false
	}
	majflt, err := strconv.ParseInt(fields[9], 10, 64)
	if err != nil {
		return 0, 0, false
	}

	return minflt, majflt, true
}
