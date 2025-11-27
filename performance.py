import httpx
import asyncio
import time
import statistics

async def do_write(client, key, value):
    start = time.time()
    res = await client.post("http://localhost:8000/write", json={"key": key, "value": value})
    return time.time() - start


async def run_test(quorum):
    latencies = []
    async with httpx.AsyncClient() as client:
        for i in range(100):
            task = do_write(client, f"k{i%10}", i)
            lat = await task
            latencies.append(lat)
    return statistics.mean(latencies)
