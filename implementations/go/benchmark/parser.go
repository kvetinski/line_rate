package main

const maxIPv4LineBytes = len("255.255.255.255\r\n")

func parseIPv4(line []byte) (uint32, bool) {
	if len(line) > maxIPv4LineBytes {
		return 0, false
	}
	if len(line) > 0 && line[len(line)-1] == '\n' {
		line = line[:len(line)-1]
		if len(line) > 0 && line[len(line)-1] == '\r' {
			line = line[:len(line)-1]
		}
	}
	if len(line) == 0 {
		return 0, false
	}

	var ip uint32
	pos := 0

	for octet := 0; octet < 4; octet++ {
		if pos >= len(line) {
			return 0, false
		}

		value := 0
		digits := 0
		for pos < len(line) && line[pos] >= '0' && line[pos] <= '9' {
			digits++
			if digits > 3 {
				return 0, false
			}
			value = value*10 + int(line[pos]-'0')
			if value > 255 {
				return 0, false
			}
			pos++
		}
		if digits == 0 {
			return 0, false
		}

		ip = (ip << 8) | uint32(value)

		if octet == 3 {
			return ip, pos == len(line)
		}
		if pos >= len(line) || line[pos] != '.' {
			return 0, false
		}
		pos++
	}

	return 0, false
}
