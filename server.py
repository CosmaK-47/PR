#!/usr/bin/env python3
import os
import socket
import sys
from datetime import datetime, timezone
from urllib.parse import unquote

# Only allow these types (others => 404)
ALLOWED_MIME = {
    ".html": "text/html; charset=utf-8",
    ".htm":  "text/html; charset=utf-8",
    ".png":  "image/png",
    ".pdf":  "application/pdf",
}

SERVER_NAME = "MiniHTTP/1.0 (sockets)"

def http_date():
    return datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

def build_headers(status, reason, extra_headers=None, content_length=None, content_type=None):
    lines = [
        f"HTTP/1.1 {status} {reason}",
        f"Date: {http_date()}",
        f"Server: {SERVER_NAME}",
        "Connection: close",
    ]
    if content_type:
        lines.append(f"Content-Type: {content_type}")
    if content_length is not None:
        lines.append(f"Content-Length: {content_length}")
    if extra_headers:
        lines.extend(extra_headers)
    return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")

def read_request(conn):
    # Read until end of headers. Limit to avoid abuse.
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 65536:
        chunk = conn.recv(4096)
        if not chunk:
            break
        data += chunk
    try:
        head = data.split(b"\r\n\r\n", 1)[0].decode("iso-8859-1")
    except UnicodeDecodeError:
        head = ""
    lines = head.split("\r\n")
    if not lines:
        return None, {}
    request_line = lines[0]
    parts = request_line.split()
    if len(parts) != 3:
        return None, {}
    method, raw_path, version = parts
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return (method, raw_path, version), headers

def safe_join(base, url_path):
    # Percent-decode, strip query/fragment, normalize and prevent traversal
    path = unquote(url_path.split("?", 1)[0].split("#", 1)[0])
    joined = os.path.normpath(os.path.join(base, path.lstrip("/")))
    base_abs = os.path.abspath(base)
    joined_abs = os.path.abspath(joined)
    if not joined_abs.startswith(base_abs + os.sep) and joined_abs != base_abs:
        return None  # attempted traversal
    return joined_abs

def list_directory(abs_dir, url_prefix):
    try:
        entries = sorted(os.listdir(abs_dir))
    except OSError as e:
        title = "Error"
        body = f"<h1>Cannot list directory</h1><pre>{e}</pre>"
        return title, body
    title = f"Index of {url_prefix}"
    rows = []
    if url_prefix != "/":
        parent = os.path.dirname(url_prefix.rstrip("/")) or "/"
        rows.append(f"<li><a href=\"{parent}/\">../</a></li>")
    for name in entries:
        if name.startswith("."):
            continue
        full = os.path.join(abs_dir, name)
        display = name + ("/" if os.path.isdir(full) else "")
        href = (url_prefix.rstrip("/") + "/" + name).replace("//", "/")
        if os.path.isdir(full):
            href += "/"
        rows.append(f"<li><a href=\"{href}\">{display}</a></li>")
    body = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>{title}</title>
<style>body{{font-family:system-ui;margin:2rem}} li{{margin:.25rem 0}}</style>
</head><body>
<h1>{title}</h1>
<ul>
{''.join(rows)}
</ul>
<hr><small>{SERVER_NAME}</small>
</body></html>
"""
    return title, body

def serve_file(conn, abs_path):
    ext = os.path.splitext(abs_path)[1].lower()
    ctype = ALLOWED_MIME.get(ext)
    if ctype is None:
        body = b"<h1>404 Not Found</h1>"
        conn.sendall(build_headers(404, "Not Found", content_length=len(body), content_type="text/html; charset=utf-8"))
        conn.sendall(body)
        return
    try:
        with open(abs_path, "rb") as f:
            data = f.read()
    except OSError:
        body = b"<h1>404 Not Found</h1>"
        conn.sendall(build_headers(404, "Not Found", content_length=len(body), content_type="text/html; charset=utf-8"))
        conn.sendall(body)
        return
    conn.sendall(build_headers(200, "OK", content_length=len(data), content_type=ctype))
    conn.sendall(data)

def handle_client(conn, addr, base_dir):
    req, headers = read_request(conn)
    if req is None:
        conn.sendall(build_headers(400, "Bad Request", content_type="text/plain; charset=utf-8"))
        conn.sendall(b"Bad Request")
        return
    method, raw_path, version = req
    if method != "GET":
        body = b"<h1>405 Method Not Allowed</h1>"
        conn.sendall(build_headers(405, "Method Not Allowed",
                                   content_length=len(body),
                                   content_type="text/html; charset=utf-8",
                                   extra_headers=["Allow: GET"]))
        conn.sendall(body)
        return
    abs_path = safe_join(base_dir, raw_path)
    if abs_path is None:
        body = b"<h1>403 Forbidden</h1>"
        conn.sendall(build_headers(403, "Forbidden", content_length=len(body), content_type="text/html; charset=utf-8"))
        conn.sendall(body)
        return
    if os.path.isdir(abs_path):
        url_prefix = unquote(raw_path)
        if not url_prefix.endswith('/'):
            # Redirect to add trailing slash
            headers = build_headers(301, "Moved Permanently", extra_headers=[f"Location: {url_prefix}/"])
            conn.sendall(headers)
            return
        title, body_html = list_directory(abs_path, url_prefix)
        body = body_html.encode("utf-8")
        conn.sendall(build_headers(200, "OK", content_length=len(body), content_type="text/html; charset=utf-8"))
        conn.sendall(body)
        return
    serve_file(conn, abs_path)

def main():
    if len(sys.argv) < 2 or len(sys.argv) > 4:
        print("Usage: python server.py <serve_directory> [host] [port]", file=sys.stderr)
        sys.exit(1)
    base_dir = os.path.abspath(sys.argv[1])
    host = sys.argv[2] if len(sys.argv) >= 3 else "127.0.0.1"
    port = int(sys.argv[3]) if len(sys.argv) == 4 else 8080
    if not os.path.isdir(base_dir):
        print(f"Error: directory not found: {base_dir}", file=sys.stderr)
        sys.exit(2)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        s.listen(1)  # one connection at a time
        print(f"Serving {base_dir} on http://{host}:{port}  (Ctrl+C to stop)")
        while True:
            conn, addr = s.accept()
            with conn:
                handle_client(conn, addr, base_dir)

if __name__ == "__main__":
    main()
