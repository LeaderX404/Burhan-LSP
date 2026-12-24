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


def diagnostics():
    # Python is only the test client. The child is the native ELF, which invokes
    # the explicitly selected real compiler through its structured buffer API.
    seed = sys.argv[2]
    with subprocess.Popen([sys.argv[1], "--stdio", "--compiler", seed],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        def send(method, identifier=None, params=None):
            child.stdin.write(request(method, identifier, params))
            child.stdin.flush()
        def receive():
            body = read_frame(child.stdout)
            assert body is not None
            return json.loads(body)
        send("initialize", 1, {})
        assert receive()["result"]["capabilities"] == {
            "positionEncoding":"utf-16","textDocumentSync":{"change":1,"openClose":True}
        }
        uri = "file:///ملف.برهان"
        send("textDocument/didOpen", params={"textDocument":{
            "uri":uri,"version":1,"languageId":"burhan","text":'اطبع "ع🙂"، )\n'}})
        reply = receive()
        assert reply["method"] == "textDocument/publishDiagnostics", reply
        p = reply["params"]
        assert (p["uri"],p["version"]) == (uri,1)
        d, = p["diagnostics"]
        assert d["source"] == "burhan"
        assert d["range"] == {"start":{"line":0,"character":12},"end":{"line":0,"character":13}},d
        # This is checked but not executed; rejecting at runtime would kill a
        # misimplemented analyzer instead of publishing an empty diagnostic.
        send("textDocument/didChange", params={"textDocument":{"uri":uri,"version":2},
            "contentChanges":[{"text":'ارفض("لا تشغّل المصدر")\n'}]})
        assert receive()["params"] == {"uri":uri,"version":2,"diagnostics":[]}
        send("textDocument/didChange", params={"textDocument":{"uri":uri,"version":1},
            "contentChanges":[{"text":'اطبع )'}]})
        send("textDocument/didClose",params={"textDocument":{"uri":uri}})
        assert receive()["params"] == {"uri":uri,"version":2,"diagnostics":[]}
        send("shutdown",2)
        assert receive() == {"jsonrpc":"2.0","id":2,"result":None}
        send("exit")
        assert child.wait(timeout=5) == 0
    print("PASS: native structured compiler diagnostics, no execution, UTF-16 and version handling")


if __name__ == "__main__":
    exchange()
    print("PASS: native stdio, fragmented UTF-8 frames, pipelining, framing errors, shutdown")
    if len(sys.argv) > 2:
        diagnostics()

