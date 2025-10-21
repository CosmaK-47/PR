#!/usr/bin/env python3
import sys, time, urllib.request
import concurrent.futures as cf

def one(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, len(r.read())

def main():
    if len(sys.argv) < 3:
        print("Usage: python load_test.py <base_url> <num_requests> [path]\n"
              "Example: python load_test.py http://127.0.0.1:8080 10 /?sleep=1")
        raise SystemExit(1)

    base = sys.argv[1].rstrip("/")
    n    = int(sys.argv[2])
    path = sys.argv[3] if len(sys.argv) > 3 else "/?sleep=1"

    url = base + path
    t0 = time.perf_counter()
    with cf.ThreadPoolExecutor(max_workers=n) as ex:
        results = list(ex.map(one, [url]*n))
    dt = time.perf_counter() - t0
    ok = sum(1 for s,_ in results if s == 200)
    print(f"Requests: {n}, OK: {ok}, time: {dt:.3f}s, avg: {dt/n:.3f}s/req")

if __name__ == "__main__":
    main()
