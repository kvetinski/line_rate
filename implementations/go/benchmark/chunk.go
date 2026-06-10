package main

func splitChunks(data []byte, workers int) [][2]int {
	if workers <= 0 || len(data) == 0 {
		return nil
	}
	if workers == 1 {
		return [][2]int{{0, len(data)}}
	}

	ranges := make([][2]int, 0, workers)
	start := 0

	for worker := 1; worker < workers; worker++ {
		target := len(data) * worker / workers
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
