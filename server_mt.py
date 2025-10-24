#!/usr/bin/env python3
import os, sys, socket, threading, time
from datetime import datetime, timezone
from urllib.parse import unquote, urlparse, parse_qs
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict, deque

ALLOWED_MIME = {
    ".html": "text/html; charset=utf-8",
    ".htm":  "text/html; charset=utf-8",
    ".png":  "image/png",
    ".pdf":  "application/pdf",
}

SERVER_NAME = "MiniHTTP/2.0 (threads)"

# ---------- small HTTP helpers ----------
def http_date():
    return datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

def build_headers(status, reason, *, content_length=None, content_type=None, extra_headers=None):
    lines = [
        f"HTTP/1.1 {status} {reason}",
        f"Date: {http_date()}",
        f"Server: {SERVER_NAME}",
        "Connection: close",
    ]
    if content_type:       lines.append(f"Content-Type: {content_type}")
    if content_length is not None: lines.append(f"Content-Length: {content_length}")
    if extra_headers:      lines.extend(extra_headers)
    return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")

def read_request(conn):
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 65536:
        chunk = conn.recv(4096)
        if not chunk: break
        data += chunk
    try:
        head = data.split(b"\r\n\r\n", 1)[0].decode("iso-8859-1")
    except UnicodeDecodeError:
        return None, {}
    lines = head.split("\r\n")
    if not lines: return None, {}
    parts = lines[0].split()
    if len(parts) != 3: return None, {}
    method, raw_path, version = parts
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return (method, raw_path, version), headers

def safe_join(base, url_path):
    path = unquote(url_path.split("?", 1)[0].split("#", 1)[0])
    joined = os.path.normpath(os.path.join(base, path.lstrip("/")))
    base_abs = os.path.abspath(base); joined_abs = os.path.abspath(joined)
    if not (joined_abs == base_abs or joined_abs.startswith(base_abs + os.sep)):
        return None
    return joined_abs

# ---------- request counters (with optional lock) ----------
class Counter:
    def __init__(self, use_lock=True):
        self.hits = defaultdict(int)
        self.use_lock = use_lock
        self.lock = threading.Lock()

    def inc(self, key):
        if self.use_lock:
            with self.lock:
                self.hits[key] += 1
        else:
            # intentionally unsafe for race demo
            current = self.hits[key]
            time.sleep(0)
            self.hits[key] = current + 1

    def snapshot(self):
        if self.use_lock:
            with self.lock:
                return dict(self.hits)
        return dict(self.hits)

# ---------- RATE LIMITERS ----------
# Thread-safe token-bucket (your original, kept as "token")
class RateLimiter:
    """
    Thread-safe token bucket limiter that gracefully handles burst=0.
    """
    def __init__(self, rate_per_sec=5, burst=5):
        self.rate = float(rate_per_sec)
        # if burst==0, still allow at least 1 token capacity
        self.capacity = max(1, int(burst))
        self.state = {}  # ip -> (tokens, last_time)
        self.lock = threading.Lock()

    def allow(self, ip):
        now = time.monotonic()
        with self.lock:
            # Initialize new IP with 0 tokens (so no free burst if burst=0)
            tokens, last = self.state.get(ip, (0.0, now))
            # refill
            tokens = min(self.capacity, tokens + self.rate * (now - last))
            # decision
            if tokens >= 1:
                tokens -= 1
                self.state[ip] = (tokens, now)
                return True
            self.state[ip] = (tokens, now)
            return False

    def retry_after(self, ip: str) -> int:
        with self.lock:
            tokens, last = self.state.get(ip, (0.0, time.monotonic()))
            if tokens >= 1:
                return 0
            missing = 1.0 - tokens
            wait = missing / self.rate if self.rate > 0 else 1.0
            return max(1, int(wait + 0.999))


# NAIVE (non-thread-safe) fixed-window (for lab "naive method")
class NaiveFixedWindowLimiter:
    """
    Very simple limiter: counts requests inside 1-second windows.
    NOT thread-safe by design (demonstrates race conditions).
    """
    def __init__(self, rate_per_sec=5):
        self.rate = float(rate_per_sec)
        self.state = {}  # ip -> (window_start_second, count_in_window)

    def allow(self, ip: str) -> bool:
        now = int(time.monotonic())
        start, cnt = self.state.get(ip, (now, 0))
        if now != start:
            start, cnt = now, 0
        # racy increment:
        if cnt < self.rate:
            self.state[ip] = (start, cnt + 1)
            return True
        else:
            self.state[ip] = (start, cnt)
            return False

    def retry_after(self, ip: str) -> int:
        start, _ = self.state.get(ip, (int(time.monotonic()), 0))
        now = int(time.monotonic())
        return max(1, 1 - (now - start))

# Thread-safe sliding window over 1s (alternative correct method)
class SlidingWindowLimiter:
    def __init__(self, rate_per_sec=5):
        self.rate = int(rate_per_sec)
        self.lock = threading.Lock()
        self.events = defaultdict(deque)  # ip -> deque[timestamps]

    def allow(self, ip: str) -> bool:
        now = time.monotonic()
        with self.lock:
            dq = self.events[ip]
            thr = now - 1.0
            while dq and dq[0] < thr:
                dq.popleft()
            if len(dq) < self.rate:
                dq.append(now)
                return True
            return False

    def retry_after(self, ip: str) -> int:
        with self.lock:
            dq = self.events.get(ip)
            if not dq:
                return 1
            wait = max(0.0, (dq[0] + 1.0) - time.monotonic())
            return max(1, int(wait + 0.999))

# ---------- directory listing with counters ----------
def list_directory(abs_dir, url_prefix, counters: Counter):
    try:
        entries = sorted(os.listdir(abs_dir))
    except OSError as e:
        body = f"<h1>Cannot list directory</h1><pre>{e}</pre>"
        return "Error", body

    hits = counters.snapshot()
    rows = []
    if url_prefix != "/":
        parent = os.path.dirname(url_prefix.rstrip("/")) or "/"
        if not parent.endswith("/"): parent += "/"
        rows.append(f'<tr><td colspan="2"><a href="{parent}">../</a></td></tr>')

    for name in entries:
        if name.startswith("."): continue
        full = os.path.join(abs_dir, name)
        href = (url_prefix.rstrip("/") + "/" + name).replace("//", "/")
        if os.path.isdir(full): href += "/"
        count = hits.get(href, 0)
        disp = name + ("/" if os.path.isdir(full) else "")
        rows.append(f'<tr><td><a href="{href}">{disp}</a></td><td style="text-align:right">{count}</td></tr>')

    title = f"Directory listing for {url_prefix}"
    body = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font-family:system-ui;margin:1.5rem}} table{{border-collapse:collapse}}
td,th{{border:1px solid #888;padding:.35rem .5rem}}</style></head>
<body><h1>{title}</h1>
<table><tr><th>File / Directory</th><th>Hits</th></tr>
{''.join(rows)}
</table>
<hr><small>{SERVER_NAME}</small></body></html>"""
    return title, body

# ---------- file serving ----------
def serve_file(conn, abs_path, url_path, counters: Counter):
    ext = os.path.splitext(abs_path)[1].lower()
    ctype = ALLOWED_MIME.get(ext)
    if ctype is None or not os.path.isfile(abs_path):
        body = b"<h1>404 Not Found</h1>"
        conn.sendall(build_headers(404, "Not Found", content_length=len(body), content_type="text/html; charset=utf-8"))
        conn.sendall(body); return

    size = os.path.getsize(abs_path)
    counters.inc(url_path)  # count only successful files
    conn.sendall(build_headers(200, "OK", content_length=size, content_type=ctype))
    with open(abs_path, "rb") as f:
        while True:
            chunk = f.read(64 * 1024)
            if not chunk: break
            conn.sendall(chunk)

# ---------- per-connection handler ----------
def handle_client(conn, addr, base_dir, counters: Counter, limiter, sleep_sec=0.0, honor_xff=False):
    with conn:
        req, headers = read_request(conn)
        if req is None:
            conn.sendall(build_headers(400, "Bad Request", content_type="text/plain; charset=utf-8"))
            conn.sendall(b"Bad Request"); return

        method, raw_path, version = req
        if method != "GET":
            body = b"<h1>405 Method Not Allowed</h1>"
            conn.sendall(build_headers(405, "Method Not Allowed",
                                       content_length=len(body),
                                       content_type="text/html; charset=utf-8",
                                       extra_headers=["Allow: GET"]))
            conn.sendall(body); return

        # Determine client IP (optional: honor X-Forwarded-For for lab testing)
        ip = addr[0]
        if honor_xff:
            xff = headers.get("x-forwarded-for")
            if xff:
                ip = xff.split(",")[0].strip()

        # Rate limiting (enabled)
        if limiter is not None and not limiter.allow(ip):
            ra = getattr(limiter, "retry_after", lambda _: 1)(ip)
            body = b"<h1>429 Too Many Requests</h1>"
            conn.sendall(build_headers(429, "Too Many Requests",
                                       content_length=len(body),
                                       content_type="text/html; charset=utf-8",
                                       extra_headers=[f"Retry-After: {ra}"]))
            conn.sendall(body); return

        # optional simulated work
        if sleep_sec > 0:
            time.sleep(sleep_sec)

        # also allow ?sleep= on the URL for tests
        qs = parse_qs(urlparse(raw_path).query)
        try:
            extra = float(qs.get("sleep", [0])[0])
            if 0 <= extra <= 5: time.sleep(extra)
        except Exception:
            pass

        abs_path = safe_join(base_dir, raw_path)
        if abs_path is None:
            body = b"<h1>403 Forbidden</h1>"
            conn.sendall(build_headers(403, "Forbidden", content_length=len(body), content_type="text/html; charset=utf-8"))
            conn.sendall(body); return

        if os.path.isdir(abs_path):
            url_prefix = unquote(raw_path)
            if not url_prefix.endswith('/'):
                conn.sendall(build_headers(301, "Moved Permanently", extra_headers=[f"Location: {url_prefix}/"]))
                return
            title, body_html = list_directory(abs_path, url_prefix, counters)
            body = body_html.encode("utf-8")
            conn.sendall(build_headers(200, "OK", content_length=len(body), content_type="text/html; charset=utf-8"))
            conn.sendall(body); return

        # serve file
        serve_file(conn, abs_path, unquote(raw_path.split("?",1)[0]), counters)

# ---------- accept loop (thread-per-conn or pool) ----------
def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("serve_dir")
    ap.add_argument("host", nargs="?", default="0.0.0.0")
    ap.add_argument("port", nargs="?", type=int, default=8080)
    ap.add_argument("--pool", type=int, default=0, help="size of thread pool; 0 = thread-per-connection")
    ap.add_argument("--sleep", type=float, default=0.0, help="simulate work inside handler (seconds)")
    ap.add_argument("--unsafe-counter", action="store_true", help="use a counter without a lock to show race")
    ap.add_argument("--rate", type=float, default=5.0, help="rate limit per IP (req/s)")
    ap.add_argument("--burst", type=int, default=5, help="burst size for token bucket")
    ap.add_argument("--limiter", choices=["token", "naive", "sliding"], default="token",
                    help="rate limiting algorithm")
    ap.add_argument("--honor-xff", action="store_true",
                    help="(lab only) trust X-Forwarded-For to simulate different client IPs")
    args = ap.parse_args()

    base_dir = os.path.abspath(args.serve_dir)
    if not os.path.isdir(base_dir):
        print(f"Error: directory not found: {base_dir}", file=sys.stderr); sys.exit(2)

    counters = Counter(use_lock=not args.unsafe_counter)

    if args.limiter == "naive":
        limiter = NaiveFixedWindowLimiter(rate_per_sec=args.rate)
    elif args.limiter == "sliding":
        limiter = SlidingWindowLimiter(rate_per_sec=args.rate)
    else:
        limiter = RateLimiter(rate_per_sec=args.rate, burst=args.burst)

    print(f"Rate limit: {args.rate} req/sec, "
          f"burst: {args.burst if args.limiter=='token' else '-'} "
          f"[{args.limiter}]")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((args.host, args.port))
        s.listen(50)
        print(f"Serving {base_dir} on http://{args.host}:{args.port}  (threads; pool={args.pool or 'off'})")

        if args.pool and args.pool > 0:
            with ThreadPoolExecutor(max_workers=args.pool) as pool:
                while True:
                    conn, addr = s.accept()
                    pool.submit(handle_client, conn, addr, base_dir, counters, limiter, args.sleep, args.honor_xff)
        else:
            # thread-per-connection
            while True:
                conn, addr = s.accept()
                t = threading.Thread(target=handle_client,
                                     args=(conn, addr, base_dir, counters, limiter, args.sleep, args.honor_xff),
                                     daemon=True)
                t.start()

if __name__ == "__main__":
    main()
