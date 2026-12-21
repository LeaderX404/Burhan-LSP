"""Exercise native Burhan session and real compiler over a stdio LSP client."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from stdio_bridge import encode, read_frame


def frame(message):
    data = encode(message)
    return f"Content-Length: {len(data)}\r\n\r\n".encode() + data


def run(core, seed):
    bridge = Path(__file__).with_name("stdio_bridge.py")
    command = [sys.executable, str(bridge), "--core", core, "--seed", seed]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as server:
        def transmit(method, params=None, request_id=None, fragment=False):
            value = {"jsonrpc": "2.0", "method": method}
            if request_id is not None:
                value["id"] = request_id
            if params is not None:
                value["params"] = params
            data = frame(value)
            for part in ([data[:7], data[7:-2], data[-2:]] if fragment else [data]):
                server.stdin.write(part)
                server.stdin.flush()

        def receive():
            packet = read_frame(server.stdout)
            assert packet is not None, "server closed before replying"
            return json.loads(packet)

        transmit("example/pre-init", request_id="early")
        assert receive()["error"]["code"] == -32002
        transmit("initialize", {"capabilities": {}}, request_id="hello", fragment=True)
        response = receive()
        assert response["id"] == "hello"
        assert response["result"]["capabilities"] == {
            "positionEncoding": "utf-16", "textDocumentSync": {"change": 1, "openClose": True}
        }
        transmit("initialized", {})
        server.stdin.write(b"Content-Length: 1\r\n\r\n{")
        server.stdin.flush()
        assert receive()["error"]["code"] == -32700
        uri = "file:///ملف.burhan"
        doc = {"uri": uri, "languageId": "burhan", "version": 1, "text": 'اطبع "ع🙂"، )\n'}
        transmit("textDocument/didOpen", {"textDocument": doc}, fragment=True)
        response = receive()
        assert response["method"] == "textDocument/publishDiagnostics"
        params = response["params"]
        assert (params["uri"], params["version"]) == (uri, 1)
        diagnostic, = params["diagnostics"]
        assert diagnostic["source"] == "burhan"
        assert diagnostic["range"] == {
            "start": {"line": 0, "character": 12}, "end": {"line": 0, "character": 13}
        }, diagnostic
        change = {"textDocument": {"uri": uri, "version": 2},
                  "contentChanges": [{"text": 'اطبع "ع🙂"\n'}]}
        transmit("textDocument/didChange", change)
        assert receive()["params"] == {"uri": uri, "version": 2, "diagnostics": []}
        change["textDocument"]["version"] = 1
        transmit("textDocument/didChange", change)
        transmit("textDocument/didClose", {"textDocument": {"uri": uri}})
        assert receive()["params"] == {"uri": uri, "version": 2, "diagnostics": []}
        transmit("unknown/request", request_id=2)
        assert receive()["error"]["code"] == -32601
        transmit("shutdown", request_id=0)
        assert receive() == {"jsonrpc": "2.0", "id": 0, "result": None}
        transmit("exit")
        assert server.wait(timeout=5) == 0
    early = subprocess.run(command, input=frame({"jsonrpc": "2.0", "method": "exit"}),
                           stdout=subprocess.PIPE, timeout=5)
    assert early.returncode == 1 and not early.stdout
    oversized = subprocess.run(command, input=b"Content-Length: 999999\r\n\r\n",
                               capture_output=True, timeout=5)
    assert oversized.returncode == 1 and not oversized.stdout
    print("PASS: live initialization, framing, compiler diagnostics, UTF-16, versions, shutdown")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("core")
    parser.add_argument("seed")
    args = parser.parse_args()
    run(args.core, args.seed)
