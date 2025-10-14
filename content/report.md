# Lab 1 — HTTP File Server with TCP Sockets

**Author:** <Usurelu Cosmin>  
**Group:** <FAF-233>  
**Date:** <14/10/2025>

---

## 1) Overview

I implemented a minimal HTTP/1.1 file server over raw TCP sockets in Python. The server handles **one request at a time**, parses the HTTP request line and headers, maps the URL path to a file inside a specified content directory, and returns an HTTP response (status line + headers + body). It supports **HTML, PNG, and PDF**; any missing file or unsupported extension returns **404 Not Found**.  
Extras completed:

- ✅ Directory listing (nested folders) with hyperlinks
- ✅ Client script that fetches HTML to stdout and saves PNG/PDF
- ✅ Dockerized server (Dockerfile + docker-compose)
- ✅ LAN access from phone/another machine (optional +1)

---

## 2) Source Layout

```
lab1PR/
├─ server.py
├─ client.py
├─ Dockerfile
├─ docker-compose.yml
└─ content/
   ├─ index.html
   ├─ static/
   │  └─ cat.png
   ├─ gallery/
   │  └─ diagram.png
   └─ docs/
      ├─ sample.pdf
      └─ networks-notes.pdf
```

> Note: I served the `content/` directory. Directory listing is generated for any folder (e.g., `/`, `/docs/`).

---

## 3) How to Run

### 3.1 Run with Docker

**docker-compose.yml**

```yaml
services:
  http-fileserver:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: http-fileserver
    ports:
      - "8090:8080"          # host:container
    volumes:
      - ./content:/app/content:ro
      - ./server.py:/app/server.py:ro   # dev convenience: hot-reload server code without rebuild
```

**Dockerfile**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY server.py /app/server.py
COPY content /app/content
EXPOSE 8080
CMD ["python", "server.py", "/app/content", "0.0.0.0", "8080"]
```

**Build & start:**

```powershell
cd D:\lab1PR
docker compose up -d --build
docker compose ps
# PORTS should show 0.0.0.0:8090->8080/tcp
```

Open in a browser:

- http://localhost:8090/
- http://localhost:8090/index.html
- http://localhost:8090/static/cat.png
- http://localhost:8090/docs/sample.pdf
- http://localhost:8090/nope.pdf  (404 test)

### 3.2 Run locally (no Docker)

```powershell
python -V                 # 3.11+
python server.py content 0.0.0.0 8090
```

Open: `http://127.0.0.1:8090/`

---

## 4) Server Implementation (summary)

- **Request parsing**: `read_request()` reads bytes until `\r\n\r\n`, decodes headers, extracts method, path, and version.
- **Path mapping & security**: `safe_join()` normalizes and blocks path traversal (`..`). Only serves whitelisted types.
- **Response**: `build_headers()` creates minimal HTTP/1.1 headers: `Date`, `Server`, `Connection`, `Content-Type`, `Content-Length`.
- **Serving files**: `serve_file()` streams the file in 64 KiB chunks.
- **Directory listing**: `list_directory()` generates a simple HTML page with hyperlinks; includes a safe parent link (`../`).
- **Single-request**: `listen(1)` with a sequential accept loop.
- **Robustness** (optional quality): socket timeouts; minimal `500` page on unexpected exceptions.

---

## 5) Client Implementation

**Usage**
```
python client.py <server_host> <server_port> <url_path> <directory>
```

- If `Content-Type` is **text/html**, the body is printed to stdout.
- If `image/png` or `application/pdf`, it saves the file inside `<directory>`.

**Examples**

```powershell
# Print root directory listing HTML
python client.py 127.0.0.1 8090 / index-downloads

# Save PNG and PDF
python client.py 127.0.0.1 8090 /static/cat.png downloads
python client.py 127.0.0.1 8090 /docs/sample.pdf downloads
```

---

## 6) Evidence & Screenshots

Include the following screenshots in the submission:

1. **Server running** (`docker compose ps` and first log line “Serving … on http://0.0.0.0:8080” via `docker logs -f http-fileserver`).
2. **Served directory tree** (screenshot of `content/` or `tree` output).
3. **Browser requests**:
    - 404 on `/nope.pdf`
    - `/index.html` (shows `<img src="/static/cat.png">`)
    - `/docs/sample.pdf`
    - `/static/cat.png`
4. **Directory listing** for `/` and `/docs/`.
5. **Client runs** (console output and saved files in the target directory).
6. *(Optional +1)* **Friend’s server (LAN)**:
    - How I found their IP (`ipconfig` on their machine).
    - Screenshot of their listing `http://<friend-ip>:<port>/`.
    - Client download command saving their PDF into my `content/docs`, plus proof it appears on my server.

---

## 7) LAN Access (optional +1)

To access the server from another device on the same Wi‑Fi:

1. Find the PC’s LAN IP: `ipconfig` → `IPv4 Address` (e.g., `192.168.1.23`).
2. Ensure `docker ps` shows `0.0.0.0:8090->8080/tcp`.
3. On the phone: open `http://192.168.1.23:8090/`.
    - If blocked: check Windows Defender firewall (allow Docker Desktop), ensure router doesn’t have AP isolation.

---

## 8) Troubleshooting Notes

- **Port already in use**: change host mapping to `"8090:8080"` in compose.
- **Parent link bug (`../`)**: fixed by ensuring the parent path is `/` rather than `//`.
- **Connection refused**: make sure `bind/listen/accept` stay inside the `with socket.socket(...) as s:` block.
- **Hangs on large files**: streaming in chunks and adding socket timeouts helped.
- **Windows bind-mount slowness**: acceptable for the lab; alternatively bake files into the image or use WSL2 filesystem.

---

## 9) Discussion (tie‑in to Kurose & Ross, Ch. 2)

- Implemented an **application-layer protocol (HTTP/1.1)** over **TCP** using the socket API—request/response, stateless, no persistent connections.
- Correct HTTP message framing (headers, CRLF, body) and MIME types.
- Server is intentionally single-threaded to match lab scope.
- Security basics: restrict file types, prevent `..` traversal.

**Limitations**: no chunked-encoding, no Range requests, no persistent connections, no MIME sniffing, no concurrency.

---

## 10) Commands Reference (copy/paste)

```powershell
# Build & run
docker compose up -d --build
docker compose ps
docker logs -f http-fileserver

# Stop/remove
docker compose down

# Local run
python server.py content 0.0.0.0 8090

# Client samples
python client.py 127.0.0.1 8090 / index-downloads
python client.py 127.0.0.1 8090 /docs/sample.pdf downloads
python client.py 127.0.0.1 8090 /static/cat.png downloads
```

---

## 11) Conclusion

I built a working HTTP file server over raw TCP in Python, added directory listings and a client, containerized it with Docker, and verified requests for HTML/PNG/PDF plus a proper 404 for missing or unsupported files. The design matches the lab’s single-request scope and demonstrates the HTTP over TCP request/response cycle end‑to‑end.
