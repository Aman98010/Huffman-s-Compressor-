"""Huffman file compressor.

Usage:
    python huff.py compress   <input> <archive.huf>
    python huff.py decompress <archive.huf> <output>
"""
import heapq
import os
import sys
from collections import Counter

SIGNATURE = b"HUF1\n"
CHUNK = 65536
TRUNCATED = "truncated payload: ended before all bytes were decoded"


class HuffError(Exception):
    """An error that is reported to the user."""


# Tree: a leaf is a byte value (int), an internal node is a (left, right) pair

def build_tree(counts):
    """Build the Huffman tree from {byte: frequency}. None for empty input.

    Heap entries are (frequency, smallest byte, node). The smallest byte is
    unique in the heap, so ties are always resolved before comparing nodes.
    """
    heap = [(freq, byte, byte) for byte, freq in counts.items()]
    heapq.heapify(heap)
    while len(heap) > 1:
        freq1, min1, left = heapq.heappop(heap)
        freq2, min2, right = heapq.heappop(heap)
        heapq.heappush(heap, (freq1 + freq2, min(min1, min2), (left, right)))
    return heap[0][2] if heap else None


def generate_codes(node, code=0, length=0):
    """Return {byte: (code_bits, code_length)}. Left is 0, right is 1."""
    if isinstance(node, int):
        return {node: (code, length)}
    left, right = node
    return {**generate_codes(left, code << 1, length + 1),
            **generate_codes(right, (code << 1) | 1, length + 1)}


# Encoding

def pack_bits(data, codes):
    """Pack the codes of data into bytes, most significant bit first."""
    out = bytearray()
    buffer = pending = 0  # bits not yet written, and how many there are
    for value in data:
        code, length = codes[value]
        buffer = (buffer << length) | code
        pending += length
        while pending >= 8:
            pending -= 8
            out.append(buffer >> pending)
            buffer &= (1 << pending) - 1
    if pending:
        out.append(buffer << (8 - pending))  # pad low bits with zeros
    return bytes(out)


def compress_bytes(data):
    counts = Counter(data)
    lines = [f"{len(counts)}\n"] + [f"{b} {f}\n" for b, f in sorted(counts.items())]
    header = SIGNATURE + "".join(lines).encode("ascii")
    if len(counts) < 2:  # no payload needed
        return header
    return header + pack_bits(data, generate_codes(build_tree(counts)))


# Decoding

def read_line(archive, pos, what):
    end = archive.find(b"\n", pos)
    if end == -1:
        raise HuffError(f"invalid archive: missing {what}")
    return archive[pos:end], end + 1


def parse_number(text, what):
    """Parse a decimal integer with no sign, spaces or leading zeros."""
    if (not text.isdigit() or len(text) > 20
            or (len(text) > 1 and text.startswith(b"0"))):
        raise HuffError(f"invalid archive: bad or missing {what}")
    return int(text)


def parse_header(archive):
    """Return ({byte: frequency}, offset at which the payload starts)."""
    if not archive.startswith(SIGNATURE):
        raise HuffError("invalid signature: not a HUF1 archive")
    line, pos = read_line(archive, len(SIGNATURE), "distinct byte count")
    k = parse_number(line, "distinct byte count")
    if k > 256:
        raise HuffError("invalid archive: distinct byte count exceeds 256")

    counts = {}
    previous = -1
    for i in range(1, k + 1):
        what = f"frequency table entry {i} of {k}"
        line, pos = read_line(archive, pos, what)
        fields = line.split(b" ")
        if len(fields) != 2:
            raise HuffError(f"invalid archive: bad or missing {what}")
        byte, freq = (parse_number(field, what) for field in fields)
        if byte > 255 or byte <= previous or freq == 0:
            raise HuffError(f"invalid archive: bad {what}")
        counts[byte] = freq
        previous = byte
    return counts, pos


def decode_payload(payload, root, total):
    """Follow one edge per bit until exactly total bytes are decoded."""
    out = bytearray()
    node = root
    for packed in payload:
        for shift in range(7, -1, -1):
            node = node[(packed >> shift) & 1]
            if isinstance(node, int):
                out.append(node)
                if len(out) == total:
                    return out
                node = root
    raise HuffError(TRUNCATED)


def decompress_chunks(archive):
    """Check the whole archive, then return the restored data as chunks."""
    counts, pos = parse_header(archive)
    payload = archive[pos:]
    total = sum(counts.values())

    if len(counts) < 2:
        if payload:
            raise HuffError("invalid archive: unexpected data after header")
        # A generator, so a long run is never held in memory at once.
        # For empty input, total is 0 and it yields nothing.
        return (bytes(counts) * min(CHUNK, total - start)
                for start in range(0, total, CHUNK))

    # The table fixes the exact payload length, so check it before decoding.
    root = build_tree(counts)
    codes = generate_codes(root)
    bits = sum(counts[b] * length for b, (_, length) in codes.items())
    expected = (bits + 7) // 8
    if len(payload) < expected:
        raise HuffError(TRUNCATED)
    if len(payload) > expected:
        raise HuffError("invalid archive: extra data after payload")
    if bits % 8 and payload[-1] & ((1 << (8 - bits % 8)) - 1):
        raise HuffError("invalid archive: padding bits are not zero")
    return [decode_payload(payload, root, total)]


# Files and command line

def read_file(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise HuffError(f"cannot read '{path}': {e.strerror}")


def write_file(path, chunks):
    """Write to a temporary file first so a failure leaves no partial output."""
    temp = path + ".part"
    try:
        f = open(temp, "xb")  # fails without touching an existing .part file
        try:
            with f:
                f.writelines(chunks)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)
    except OSError as e:
        raise HuffError(f"cannot write '{path}': {e.strerror}")


def check_paths(source, target):
    if (os.path.exists(source) and os.path.exists(target)
            and os.path.samefile(source, target)):
        raise HuffError("input and output must be different files")


def compress(source, target):
    check_paths(source, target)
    data = read_file(source)
    archive = compress_bytes(data)
    write_file(target, [archive])
    saved = f"{100 * (1 - len(archive) / len(data)):.2f}%" if data else "N/A"
    print(f"Original size: {len(data)} bytes")
    print(f"Archive size:  {len(archive)} bytes")
    print(f"Saved:         {saved}")


def decompress(source, target):
    check_paths(source, target)
    write_file(target, decompress_chunks(read_file(source)))
    print(f"Restored '{target}' successfully.")


def main(argv):
    commands = {"compress": compress, "decompress": decompress}
    if len(argv) != 4 or argv[1] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        commands[argv[1]](argv[2], argv[3])
    except HuffError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except MemoryError:
        print("Error: not enough memory", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv)) 