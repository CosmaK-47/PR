#!/usr/bin/env python3
import sys, time, urllib.request, urllib.error, concurrent.futures as cf
from collections import Counter
def one(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            r.read(); return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0
if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python rate_test.py <base_url> <num> [path]"); sys.exit(1)
    base = sys.argv[1].rstrip("/"); n = int(sys.argv[2])
    path = sys.argv[3] if len(sys.argv) > 3 else "/index.html"
    url = base + path; t0 = time.perf_counter()
    with cf.ThreadPoolExecutor(max_workers=n) as ex:
        statuses = list(ex.map(one, [url]*n))
    dt = time.perf_counter() - t0
    print(f"time={dt:.3f}s  requests={n}  breakdown={dict(Counter(statuses))}")
