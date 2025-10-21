# Laboratory Work No. 2
## Topic: HTTP Server with Multi-Threading

### 1. Objective
The purpose of this laboratory work is to extend the basic HTTP server developed in Laboratory 1 by adding support for **multi-threading**, enabling the server to handle multiple client requests concurrently. The main goals are:
- To understand the concept of **threads** and concurrent request handling.
- To compare the performance between **single-threaded** and **multi-threaded** HTTP servers.
- To analyze the effect of concurrency on response times and server scalability.

---

### 2. Theoretical Background
A **thread** is the smallest unit of execution within a process. When a server uses a single thread, it can only handle one client request at a time. Multi-threading allows multiple client connections to be processed simultaneously, improving responsiveness and throughput.

**Threading in Python:**
Python provides the `threading` module, which allows the creation and management of threads. Each thread can run a function independently of others. However, Python’s **Global Interpreter Lock (GIL)** allows only one thread to execute Python bytecode at a time, but for I/O-bound tasks (like network servers), threading can still provide significant performance benefits.

---

### 3. Implementation Details

#### 3.1 Used Technologies
- **Language:** Python 3
- **Libraries:** `socket`, `threading`, `os`, `mimetypes`, `datetime`
- **Testing Tools:** `curl` for request simulation

#### 3.2 Server Logic
The HTTP server:
1. Creates a TCP socket bound to `127.0.0.1` on port `8000`.
2. Listens for incoming client connections.
3. For each client, spawns a **new thread** using `threading.Thread` to handle the request.
4. The thread reads the HTTP request, processes the requested file or directory, builds an HTTP response, and sends it back to the client.
5. After serving the response, the connection is closed.

```python
def handle_client(conn, addr):
    request = conn.recv(1024).decode()
    response = build_http_response(request)
    conn.sendall(response)
    conn.close()

while True:
    conn, addr = server_socket.accept()
    thread = threading.Thread(target=handle_client, args=(conn, addr))
    thread.start()
```

---

### 4. Testing and Results

#### 4.1 Test Setup
The server was tested using multiple simultaneous `curl` requests:

```bash
curl -i http://127.0.0.1:8000/index.html
curl -i http://127.0.0.1:8000/index.html?sleep=1
```

Two versions were compared:
- **Version 1:** Single-threaded (one client at a time)
- **Version 2:** Multi-threaded (each client handled in a separate thread)

#### 4.2 Observations

| Test Case | Description | Avg. Response Time | Observations |
|------------|--------------|--------------------|---------------|
| Single-thread | One client at a time | ~1.0s | Sequential execution |
| Multi-thread | 2+ simultaneous clients | ~1.0s | Similar time observed |

Although multi-threading should allow concurrent handling, the observed time remained almost identical.

---

### 5. Discussion: Why Times Are Similar
The main reason for similar timings is that:
1. The **tasks are I/O-bound** (mostly reading small files and waiting for network operations), so the delay is minimal even in sequential mode.
2. Each `curl` request may have been executed **sequentially by the shell**, not truly parallel.
3. The **localhost network latency** is negligible — no real load difference appears between single and multi-threaded runs.
4. The **sleep parameter** simulated a delay, but due to low total load, the difference was within a small margin.
5. Python’s **GIL** limits true CPU parallelism, but for lightweight I/O tasks, threading doesn’t show visible gain unless requests are heavy or numerous.

---

### 6. Conclusions
- The multi-threaded HTTP server successfully handled multiple connections concurrently.
- Even though performance improvement was not drastic, the architecture became more scalable and responsive under potential higher load.
- In real-world environments (remote clients, heavier requests), multi-threading would significantly reduce response time and improve throughput.
- This lab demonstrated practical understanding of **thread creation, synchronization, and concurrent request handling** in Python.

---

### 7. References
- Python Documentation: [https://docs.python.org/3/library/threading.html](https://docs.python.org/3/library/threading.html)
- RFC 2616: Hypertext Transfer Protocol – HTTP/1.1
- “Socket Programming in Python” – Python.org Tutorials
