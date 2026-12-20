import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

import server


def _serve(body):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(body.encode())
        def log_message(self, *a): pass
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_busy_port_held_by_kinda_interesting_says_open_it():
    srv = _serve('<!doctype html><title>有点意思</title>')
    try:
        msg = server.port_busy_message(srv.server_port)
        assert '已经在运行' in msg and f'127.0.0.1:{srv.server_port}' in msg
    finally:
        srv.shutdown(); srv.server_close()


def test_busy_port_held_by_other_program_says_change_port():
    srv = _serve('<title>Something else</title>')
    try:
        msg = server.port_busy_message(srv.server_port)
        assert f'端口 {srv.server_port} 已被其他程序占用' in msg and 'PORT=8080 ./start.sh' in msg
    finally:
        srv.shutdown(); srv.server_close()


def test_non_http_listener_says_change_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(1)
    try:
        msg = server.port_busy_message(s.getsockname()[1], timeout=0.5)
        assert '已被其他程序占用' in msg
    finally:
        s.close()
