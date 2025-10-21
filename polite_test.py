import time, urllib.request as u
for i in range(20):
    with u.urlopen("http://127.0.0.1:8000/index.html", timeout=5) as r:
        print(i, r.status)
    time.sleep(0.25)   # 4 req/s  < 5 req/s
