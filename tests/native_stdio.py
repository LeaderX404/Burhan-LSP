"""Direct Linux ELF stdio test. Python acts only as the LSP client."""

import json
import subprocess
import sys

from stdio_bridge import read_frame


def packet(value):
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    # A valid optional header contains a colon in its value.
    return b"Content-Type: application/vscode-jsonrpc; note=a:b\r\n" + (
        f"cOnTent-LenGth: {len(body)}\r\n\r\n".encode() + body
    )


def request(method, identifier=None, params=None):
    value = {"jsonrpc": "2.0", "method": method}
    if identifier is not None:
        value["id"] = identifier
    if params is not None:
        value["params"] = params
    return packet(value)


def exchange():
    with subprocess.Popen([sys.argv[1], "--stdio"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        def receive():
            payload = read_frame(child.stdout)
            assert payload is not None
            return json.loads(payload)

        initial = request("initialize", "جلسة🙂", {})
        for piece in (initial[:8], initial[8:-1], initial[-1:]):
            child.stdin.write(piece)
            child.stdin.flush()
        reply = receive()
        assert reply["id"] == "جلسة🙂", reply
        assert reply["result"]["capabilities"] == {"positionEncoding": "utf-16"}, reply
        child.stdin.write(b"Content-Length: 1\r\n\r\n{" + request("unknown", 7))
        child.stdin.flush()
        assert receive()["error"]["code"] == -32700
        assert receive()["error"]["code"] == -32601
        child.stdin.write(request("shutdown", 0) + request("exit"))
        child.stdin.flush()
        assert receive() == {"jsonrpc": "2.0", "id": 0, "result": None}
        assert child.wait(timeout=5) == 0
    for payload in (
        b"Content-Length: 99\r\n\r\n{}",          # incomplete body
        b"Content-Length: 2\r\ncontent-length: 2\r\n\r\n{}",
        b"Content-Length: 49153\r\n\r\n",       # over the explicit cap
        b"X:" + b"a" * 4096,                    # unbounded header is rejected
        b"Content-Length: 2\n\n{}",             # missing CRLF
        request("exit"),                        # no shutdown
    ):
        result = subprocess.run([sys.argv[1], "--stdio"], input=payload,
                                capture_output=True, timeout=5)
        assert result.returncode == 1 and not result.stdout, (payload[:80], result)


if __name__ == "__main__":
    exchange()
    print("PASS: native stdio, fragmented UTF-8 frames, pipelining, framing errors, shutdown")
