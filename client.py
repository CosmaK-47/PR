#!/usr/bin/env python3
import os
import socket
import sys

BUF = 4096

def recv_until(sock, marker=b"\r\n\r\n", cap=1 << 20):
    data = b""
    while marker not in data and len(data) < cap:
        chunk = sock.recv(BUF)
        if not chunk:
            break
        data += chunk
    return data

def parse_headers(raw):
    head = raw.decode("iso-8859-1")
    lines = head.split("\r\n")
    status = lines[0]
    parts = status.split(" ", 2)
    code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return code, headers

def main():
    if len(sys.argv) != 5:
        print("Usage: python client.py <server_host> <server_port> <url_path> <directory>")
        sys.exit(1)

    host = sys.argv[1]
    port = int(sys.argv[2])
    path = sys.argv[3]
    outdir = sys.argv[4]

    os.makedirs(outdir, exist_ok=True)

    req = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode("utf-8")
    with socket.create_connection((host, port)) as sock:
        sock.sendall(req)
        head = recv_until(sock)
        if b"\r\n\r\n" not in head:
            print("Bad/short response")
            return
        headers_raw, body = head.split(b"\r\n\r\n", 1)
        code, headers = parse_headers(headers_raw)
        ctype = headers.get("content-type", "")
        clen = headers.get("content-length")
        expected = int(clen) if clen and clen.isdigit() else None

        # Read remaining body
        if expected is not None:
            remaining = expected - len(body)
            chunks = [body]
            while remaining > 0:
                chunk = sock.recv(BUF)
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            body = b"".join(chunks)
        else:
            chunks = [body]
            while True:
                chunk = sock.recv(BUF)
                if not chunk:
                    break
                chunks.append(chunk)
            body = b"".join(chunks)

    if code != 200:
        print(f"HTTP error: {code}")
        print(body.decode("utf-8", errors="replace"))
        return

    if ctype.startswith("text/html"):
        print(body.decode("utf-8", errors="replace"))
        return

    # Save PNG/PDF
    if ctype == "image/png":
        fname = os.path.basename(path.rstrip("/")) or "download.png"
        if not fname.lower().endswith(".png"):
            fname += ".png"
    elif ctype == "application/pdf":
        fname = os.path.basename(path.rstrip("/")) or "download.pdf"
        if not fname.lower().endswith(".pdf"):
            fname += ".pdf"
    else:
        print(f"Unsupported content-type for saving: {ctype}")
        return

    out_path = os.path.join(outdir, fname)
    with open(out_path, "wb") as f:
        f.write(body)
    print(f"Saved {ctype} to {out_path}")

if __name__ == "__main__":
    main()
