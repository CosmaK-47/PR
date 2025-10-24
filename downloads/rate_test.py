#!/usr/bin/env python3
import argparse, time, urllib.request, urllib.error, concurrent.futures as cf
from collections import Counter

def fetch(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            r.read()
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base_url")
    ap.add_argument("path", nargs="?", default="/index.html")
    ap.add_argument("--rps", "-r", type=float, default=10.0)
    ap.add_argument("--seconds", "-s", type=float, default=3.0)
    ap.add_argument("--max-workers", type=int, default=200)
    args = ap.parse_args()

    url = args.base_url.rstrip("/") + args.path
    dt = 1.0 / args.rps if args.rps > 0 else 0.0

    print(f"Load testing: {url}")
    print(f"Target: {args.rps} requests/sec for {args.seconds} seconds\n")

    t0 = time.perf_counter()
    futures = []
    with cf.ThreadPoolExecutor(max_workers=args.max_workers) as ex:
        i = 0
        while (time.perf_counter() - t0) < args.seconds:
            futures.append(ex.submit(fetch, url))
            i += 1
            if dt > 0:
                target = t0 + i * dt
                now = time.perf_counter()
                if target > now:
                    time.sleep(target - now)
        send_done = time.perf_counter()

        statuses = [f.result() for f in futures]

    total_done = time.perf_counter()
    c = Counter(statuses)
    sent = sum(c.values())

    print("=" * 60)
    print("RESULTS:")
    print("=" * 60)
    print(f"Time to send all requests:     {send_done - t0:.3f} seconds")
    print(f"Time until all completed:      {total_done - t0:.3f} seconds")
    print(f"Total requests sent:           {sent}")
    print(f"Actual send rate:              {sent / (send_done - t0):.1f} requests/sec")
    print(f"\nHTTP Status Code Breakdown:")
    for status, count in sorted(c.items()):
        status_desc = {
            200: "OK",
            0: "Failed/Timeout",
            429: "Too Many Requests",
            500: "Internal Server Error",
            502: "Bad Gateway",
            503: "Service Unavailable",
            504: "Gateway Timeout"
        }.get(status, "")
        pct = (count / sent) * 100
        print(f"  {status} {status_desc:20s} {count:5d} ({pct:5.1f}%)")

if __name__ == "__main__":
    main()