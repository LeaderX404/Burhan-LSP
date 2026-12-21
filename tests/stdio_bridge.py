"""Development-only stdio bridge; not the native Burhan-LSP executable."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_BODY = 48 * 1024
MAX_RECORD = 60 * 1024
MAX_HEADER = 4096
ERROR = re.compile(r"السطر ([0-9]+)، العمود ([0-9]+) — (.+)")


def read_frame(stream):
    headers = {}
    remaining = MAX_HEADER
    while remaining:
        line = stream.readline(remaining + 1)
        if not line and remaining == MAX_HEADER:
            return None
        remaining -= len(line)
        if remaining < 0 or not line.endswith(b"\r\n"):
            raise ValueError("invalid LSP header")
        if line == b"\r\n":
            break
        name, sep, value = line[:-2].partition(b":")
        name = name.lower()
        if not sep or not name or name in headers:
            raise ValueError("invalid or duplicate LSP header")
        headers[name] = value.strip()
    else:
        raise ValueError("unterminated LSP header")
    size = headers.get(b"content-length", b"")
    if not size.isdigit() or len(size) > 5 or not 0 < int(size) <= MAX_BODY:
        raise ValueError("invalid or oversized Content-Length")
    body = stream.read(int(size))
    if len(body) != int(size):
        raise ValueError("truncated LSP body")
    return body


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def send(stream, message):
    data = encode(message)
    stream.write(f"Content-Length: {len(data)}\r\n\r\n".encode("ascii") + data)
    stream.flush()


def analyze(seed, source):
    # Never execute input, and never read from the client's URI. Project imports
    # are deliberately out of scope in this isolated, one-buffer experiment.
    with tempfile.TemporaryDirectory(prefix="burhan-lsp-") as directory:
        file = Path(directory, "buffer.burhan")
        file.write_bytes(source.encode())
        result = subprocess.run(
            [seed, "--check", str(file)], cwd=directory, capture_output=True, timeout=5
        )
    if result.returncode == 0:
        return []
    match = ERROR.search(result.stderr.decode("utf-8", errors="replace"))
    if not match:
        raise ValueError("compiler did not report a supported source location")
    row, column = (int(match[i]) - 1 for i in (1, 2))
    lines = source.replace("\r\n", "\n").split("\n")
    row = min(max(row, 0), len(lines) - 1)
    line = lines[row]
    column = min(max(column, 0), len(line))
    start = len(line[:column].encode("utf-16-le")) // 2
    end = len(line[:column + 1].encode("utf-16-le")) // 2
    return [{
        "range": {"start": {"line": row, "character": start},
                  "end": {"line": row, "character": end}},
        "severity": 1, "source": "burhan", "message": match[3],
    }]


def exchange(process, record):
    data = encode(record)
    if len(data) > MAX_RECORD:
        raise ValueError("internal record too large")
    process.stdin.write(data + b"\n")
    process.stdin.flush()
    result = process.stdout.readline(MAX_RECORD + 2)
    if not result.endswith(b"\n") or len(result) > MAX_RECORD + 1:
        raise ValueError("native core ended or exceeded its record limit")
    return json.loads(result)


def serve(core, seed, incoming, outgoing):
    with subprocess.Popen([core], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as worker:
        try:
            while (body := read_frame(incoming)) is not None:
                try:
                    request = {"message": json.loads(body.decode("utf-8"))}
                    encode(request)  # reject nonstandard numbers and lone surrogates
                except (ValueError, RecursionError):
                    request = {}
                result = exchange(worker, request)
                if "check" in result:
                    check = result["check"]
                    try:
                        diagnostics = analyze(seed, check["text"])
                    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                        send(outgoing, {"jsonrpc": "2.0", "method": "window/logMessage",
                                        "params": {"type": 1, "message": str(error)}})
                        continue
                    result = exchange(worker, {"checked": {
                        "uri": check["uri"], "version": check["version"], "diagnostics": diagnostics,
                    }})
                if "send" in result:
                    send(outgoing, result["send"])
                if "exit" in result:
                    return result["exit"]
            return 0
        finally:
            worker.stdin.close()
            try:
                worker.wait(timeout=2)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", required=True)
    parser.add_argument("--seed", required=True)
    args = parser.parse_args()
    try:
        sys.exit(serve(str(Path(args.core).resolve()), str(Path(args.seed).resolve()),
                       sys.stdin.buffer, sys.stdout.buffer))
    except (OSError, ValueError) as error:
        print(f"Burhan-LSP bridge: {error}", file=sys.stderr)
        sys.exit(1)
