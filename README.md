# Huffman File Compressor

Compresses a single file with a Huffman binary tree and restores it byte for byte.
Data Structures and Algorithms mini-project.

## Requirements
Python 3.8 or newer. No third-party packages. There is no build step.

## Run
    python huff.py compress notes.txt notes.huf
    python huff.py decompress notes.huf restored.txt

On Linux or macOS use `python3` if `python` is not available.
The exit code is 0 on success, 1 on an error and 2 on wrong usage.

## Test
    python run_tests.py

This creates the test files in `tests/`, runs each compression and decompression
in a separate process, compares the files byte for byte and checks the damaged
archive cases.

## Archive format
    HUF1\n
    k\n                      number of distinct bytes (0-256)
    <byte> <frequency>\n     k lines, ascending byte order
    <packed bits>            omitted when k is 0 or 1; final byte padded with zeros

## Files
- `huff.py`: compressor and decompressor
- `run_tests.py`: test file generator and test runner
