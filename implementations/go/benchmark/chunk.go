package main

func splitChunks(data []byte, workers int) [][2]int {
	if workers <= 0 || len(data) == 0 {
		return nil
	}
	if workers == 1 {
		return [][2]int{{0, len(data)}}
	}

	rangeCapacity := workers
	if rangeCapacity > len(data) {
		rangeCapacity = len(data)
	}
	if rangeCapacity > 1024 {
		rangeCapacity = 1024
	}
	ranges := make([][2]int, 0, rangeCapacity)
	start := 0
	// Distribute remainder bytes across the first nominal chunks. This computes
	// balanced targets without the overflow-prone len(data)*worker expression.
	baseSize := len(data) / workers
	remainder := len(data) % workers

	for worker := 1; worker < workers; worker++ {
		extra := worker
		if extra > remainder {
			extra = remainder
		}
		target := baseSize*worker + extra
		end := alignChunkBoundary(data, target)
		if end <= start {
			continue
		}
		if end >= len(data) {
			break
		}

		ranges = append(ranges, [2]int{start, end})
		start = end
	}

	if start < len(data) {
		ranges = append(ranges, [2]int{start, len(data)})
	}

	return ranges
}

func alignChunkBoundary(data []byte, boundary int) int {
	if boundary <= 0 {
		return 0
	}
	if boundary >= len(data) {
		return len(data)
	}
	if data[boundary-1] == '\n' {
		return boundary
	}

	for boundary < len(data) && data[boundary] != '\n' {
		boundary++
	}
	if boundary < len(data) {
		boundary++
	}

	return boundary
}
