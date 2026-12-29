"""Generate the test files and run every required test.

Each compression and decompression runs in its own Python process.
Run with:  python run_tests.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUFF = HERE / "huff.py"
DIR = HERE / "tests"

VALID = {
    "empty": b"",
    "repeated_A": b"A" * 1000,
    "banana": b"BANANA",
    "abcd": b"ABCD",
    "binary": bytes(range(256)),
    "banana_x1000": b"BANANA" * 1000,
}

# Exact archives for the inputs where the output is fully specified
EXPECTED = {
    "empty": b"HUF1\n0\n",
    "repeated_A": b"HUF1\n1\n65 1000\n",
    "banana": b"HUF1\n3\n65 3\n66 1\n78 2\n\x9b\x00",
    "abcd": b"HUF1\n4\n65 1\n66 1\n67 1\n68 1\n\x1b",
}

failed = []


def huff(command, source, target):
    return subprocess.run(
        [sys.executable, HUFF, command, DIR / source, DIR / target],
        capture_output=True, text=True)


def check(label, condition):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        failed.append(label)


def test_round_trip(name, data):
    source, packed, restored = (DIR / f"{name}.{ext}" for ext in ("bin", "huf", "out"))
    source.write_bytes(data)
    first = huff("compress", source, packed)
    second = huff("decompress", packed, restored)
    print(f"{name}:\n    " + first.stdout.strip().replace("\n", "\n    "))

    ok = first.returncode == 0 and second.returncode == 0
    check("both runs succeed", ok)
    check("restored file is identical byte for byte",
          ok and restored.read_bytes() == data)
    check("input file is unchanged", source.read_bytes() == data)

    if ok and name in EXPECTED:
        check("archive matches the expected bytes", packed.read_bytes() == EXPECTED[name])
    if ok and name == "banana_x1000":
        check("archive is below 6000 bytes", packed.stat().st_size < 6000)


def test_damaged(name, data):
    packed, restored = DIR / f"{name}.huf", DIR / f"{name}.out"
    packed.write_bytes(data)
    restored.unlink(missing_ok=True)
    result = huff("decompress", packed, restored)
    print(f"{name}:\n    {result.stderr.strip()}")
    check("error is reported",
          result.returncode == 1 and result.stderr.startswith("Error:"))
    check("no output file is created", not restored.exists())


def main():
    DIR.mkdir(exist_ok=True)

    for name, data in VALID.items():
        test_round_trip(name, data)

    good = (DIR / "banana.huf").read_bytes()
    test_damaged("bad_signature", b"XUF1" + good[4:])
    test_damaged("missing_table_line", good.replace(b"66 1\n", b""))
    test_damaged("truncated_payload", good[:-1])

    result = huff("compress", "does_not_exist", "x.huf")
    print(f"unreadable_input:\n    {result.stderr.strip()}")
    check("error is reported", result.returncode == 1)

    print(f"\n{f'{len(failed)} check(s) failed.' if failed else 'All tests passed.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main()) 
