# Fake OpenAI SSE server: ~prompt chars/4 tokens, 50 ms "prefill", 128 tokens at ~200 tok/s.
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ptoks = len(body["messages"][0]["content"]) // 4; n = body["max_tokens"]
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        time.sleep(0.05)
        for i in range(n):
            self.wfile.write(f'data: {json.dumps({"choices":[{"delta":{"content":"x"}}]})}\n\n'.encode()); self.wfile.flush(); time.sleep(0.005)
        u = {"prompt_tokens": ptoks, "completion_tokens": n, "prompt_tokens_details": {"cached_tokens": 0}}
        self.wfile.write(f'data: {json.dumps({"choices":[],"usage":u})}\n\ndata: [DONE]\n\n'.encode())
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
