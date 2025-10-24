# Laboratory Work No. 2
## Topic: Concurrent HTTP Server (Multi-Threaded Server with Synchronization and Rate Limiting)

---

### 1. Objective

The goal of this laboratory work is to extend the basic HTTP server developed in Laboratory 1 by introducing **concurrency** using **threads**, to handle multiple client connections simultaneously.

Additional objectives include:
- Understanding the concept of **concurrency** vs **parallelism** in programming and operating systems.
- Implementing a **multi-threaded HTTP server** capable of concurrent request processing.
- Implementing synchronization mechanisms to handle **shared resources safely**.
- Implementing **rate limiting per client IP** (~5 requests/second) in a **thread-safe** manner.

---

### 2. Theoretical Background

#### 2.1. Concurrency vs Parallelism
There are two main schools of thought:

| View | Definition of Concurrency | Definition of Parallelism |
|------|----------------------------|----------------------------|
| **Low-level (OS)** | Tasks **overlap in time**, possibly by interleaving. | Tasks execute **simultaneously** on multiple processors. |
| **High-level (PLT)** | A **language-level structure** where a program is organized into independent parts that may run in any order or interleave. | A **hardware-level property** describing execution on multiple cores. |

✅ **Important distinction:**
> Concurrency is about *structure* (independent parts of a program).  
> Parallelism is about *execution* (simultaneous computation).

Therefore:
- All parallel programs are concurrent, but not all concurrent programs are parallel.
- Concurrency is a **design property**; parallelism is a **performance property**.

---

### 3. Implementation Details

#### 3.1. Technologies Used
- **Language:** Python 3
- **Libraries:** `socket`, `threading`, `time`, `datetime`, `os`, `argparse`, `concurrent.futures`
- **Testing tools:** `rate_test.py`, `load_test.py`, `curl`

#### 3.2. Server Logic
The server supports two execution models:
1. **Single-threaded:** handles one client at a time.
2. **Multi-threaded:** creates a new thread for each connection (or uses a thread pool).

Each client request is processed by `handle_client`, which:
- Parses the HTTP request,
- Serves files or directory listings,
- Optionally sleeps to simulate real work (`--sleep 1`),
- Uses synchronization (locks) for safe counter updates,
- Applies a per-IP rate limit before serving.

#### 3.3. Concurrency Implementation
Threads are created dynamically per client:

```python
conn, addr = s.accept()
threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
```

For thread pooling:
```python
with ThreadPoolExecutor(max_workers=10) as pool:
    pool.submit(handle_client, conn, addr, base_dir, counters, limiter)
```

---

### 4. Experimental Setup and Results

#### 4.1. Comparing Single-threaded vs Multi-threaded

**Commands:**
```bash
# Single-threaded
python server_st.py . 127.0.0.1 8000 --sleep 1
python load_test.py http://127.0.0.1:8000 10 /?sleep=1

# Multi-threaded
python server_mt.py . 127.0.0.1 8000 --sleep 1 --pool 10
python load_test.py http://127.0.0.1:8000 10 /?sleep=1
```

**Results:**

| Version | Requests | Duration | Avg time/request | Observation |
|----------|-----------|-----------|------------------|--------------|
| Single-threaded | 10 | ~10s | ~1.0s | Requests handled sequentially |
| Multi-threaded | 10 | ~1.1s | ~0.11s | All 10 handled concurrently |

**Screenshots:** 
Single Threaded
![Single-threaded command](/screen/1.png)  
![Single-threaded result](/screen/1.1.png)
Multi-Threaded
![Multi-threaded ](/screen/mt2.png)
![Multi-threaded result](/screen/mt2.1.png)

✅ **Conclusion:** Multi-threading allows requests to overlap in time — they are *concurrent*, not necessarily *parallel*, because Python’s GIL allows only one thread to execute bytecode at once, but I/O-bound operations (socket reads/writes) benefit significantly.

---

### 5. Counter Implementation (2 points)

#### 5.1. Naive Counter (Race Condition)
Each request increments a global dictionary without synchronization:

```python
self.hits[file] = self.hits.get(file, 0) + 1
```

When multiple threads update simultaneously, increments overlap → **race condition**.

**Test command:**
```bash
python server_mt.py . 127.0.0.1 8000 --unsafe-counter
python rate_test.py http://127.0.0.1:8000 /index.html --rps 50 --seconds 1
```

**Observed:** inconsistent hit counts and duplicate values.  
📸 **Screenshots:**  
![Naive counter result](/screen/counter naive.png)  
![Naive counter race condition](/screen/counter results naive.png)

---

#### 5.2. Fixed (Locked) Counter
Using `threading.Lock()` ensures atomic increments:
```python
with self.lock:
    self.hits[key] += 1
```

**Test command:**
```bash
python server_mt.py . 127.0.0.1 8000
python rate_test.py http://127.0.0.1:8000 /index.html --rps 50 --seconds 1
```

✅ All counters updated consistently.

📸 **Screenshots:**  
![Locked counter result](/screen/counter locked.png)  
![Counter stable result](/screen/counter_locked.png)

---

### 6. Rate Limiting (2 points)

#### 6.1. Objective
Implement **thread-safe per-IP rate limiting (~5 req/s)**.  
Each IP’s requests are tracked independently, with excess requests receiving `HTTP 429 Too Many Requests`.

#### 6.2. Implementation
A **token-bucket** limiter was used:
```python
tokens = min(capacity, tokens + rate * (now - last))
if tokens >= 1:
    tokens -= 1
    allow = True
```

#### 6.3. Testing

| Scenario | Command | Results |
|-----------|----------|----------|
| Below limit (normal client) | `--rps 4 --seconds 1` | 4×200 OK |
| Above limit (spammer, burst=5) | `--rps 200 --seconds 4` | 25 OK, 775×429 |
| Strict (no burst) | `--burst 0` | 20 OK, 780×429 |

**Commands:**
```bash
python server_mt.py . 127.0.0.1 8000 --limiter token --rate 5 --burst 5
python rate_test.py http://127.0.0.1:8000 /downloads/sample.pdf --rps 200 --seconds 4
```

📸 **Screenshots:**  
Friend
![Rate limit normal client](/screen/rate limite.png)  
Spammer
![Rate limit spam client](/screen/rate limiting spammer.png)

#### 6.4. Analysis
- Token bucket allows short bursts; with rate=5, burst=5 → ≈25 OK in 4s.
- Sliding-window (strict) limits exactly 5 OK/s.
- Thread-safe design ensures per-IP independence: two different IPs are limited separately.

---

### 7. Discussion

- Multi-threading introduced **true concurrency** (requests overlap).
- Shared counter required **synchronization** (`Lock`) to avoid races.
- Rate limiting enforced per-client fairness and prevented overload.
- Results show clear differences between **naive** and **synchronized** implementations.

---

### 8. Conclusions

- The multi-threaded HTTP server handles concurrent clients correctly.
- Synchronization via locks eliminates race conditions in shared state.
- The rate limiter enforces a **stable 5 requests/second per client** even under heavy load.
- This laboratory demonstrated **key concurrency concepts**:
    - overlapping vs simultaneous execution,
    - race conditions,
    - thread synchronization,
    - and thread-safe resource management.

---

### 9. References
- MIT 6.102 Concurrency Lecture: [https://web.mit.edu/6.102/www/sp25/classes/14-concurrency/](https://web.mit.edu/6.102/www/sp25/classes/14-concurrency/)
- *The Art of Multiprocessor Programming*
- Python `threading` module documentation
- RFC 2616: *Hypertext Transfer Protocol — HTTP/1.1*
