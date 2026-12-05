"""AgriGrid AI streaming performance check (Part 3, feature/ai-forecast-explainer).

Measures, on Ameer's laptop, what the AI explainer does to the system:
  - login / crop list / yield latencies in each state
  - streaming explanation: time to first chunk, total time, done source
  - login + crop list WHILE a stream is generating (contention check)
  - free RAM in each state

Usage (app running on port 5000 in the state being measured):
  python agrigrid-ai-streaming-perf-test.py --label flag-off
  python agrigrid-ai-streaming-perf-test.py --label idle --stream
  python agrigrid-ai-streaming-perf-test.py --label generating --stream --during
  python agrigrid-ai-streaming-perf-test.py --label fallback --stream   (Ollama stopped)

Run with the same Python that launches the app (needs requests).
Creates one forecast row per --stream run (normal app use, seed listing 1).
"""
import argparse, json, math, threading, time, requests
from concurrent.futures import ThreadPoolExecutor

BASE = 'http://127.0.0.1:5000/api'
FARMER = {'username': 'tahir_farmer', 'password': 'FarmSecure1'}
LISTING_ID = 1  # seed Wheat listing

def pct(samples, q):
    s = sorted(samples)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)] * 1000

def free_ram():
    try:
        import ctypes
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = MS(); ms.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return ms.ullAvailPhys / (1024 ** 3), ms.dwMemoryLoad
    except Exception:
        return None, None

def login_token():
    return requests.post(f'{BASE}/auth/login', json=FARMER, timeout=30).json()['token']

def measure_login(n=5):
    samples, errors = [], 0
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            r = requests.post(f'{BASE}/auth/login', json=FARMER, timeout=30)
            samples.append(time.perf_counter() - t0)
            if r.status_code != 200: errors += 1
        except Exception:
            samples.append(time.perf_counter() - t0); errors += 1
    return samples, errors

def measure_crops(h, rounds=2, workers=50):
    samples, errors = [], 0
    for _ in range(rounds):
        barrier = threading.Barrier(workers)
        def task(i):
            barrier.wait()
            t0 = time.perf_counter()
            try:
                r = requests.get(f'{BASE}/crops?page=1&limit=20', headers=h, timeout=30)
                return time.perf_counter() - t0, r.status_code
            except Exception:
                return time.perf_counter() - t0, -1
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for dt, code in ex.map(task, range(workers)):
                samples.append(dt)
                if code < 200 or code >= 300: errors += 1
    return samples, errors

def measure_yield(h, n=5):
    samples, errors = [], 0
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            r = requests.post(f'{BASE}/yield/predict', json={'listing_id': LISTING_ID}, headers=h, timeout=30)
            samples.append(time.perf_counter() - t0)
            if r.status_code != 200: errors += 1
        except Exception:
            samples.append(time.perf_counter() - t0); errors += 1
    return samples, errors

def predict_forecast(h):
    r = requests.post(f'{BASE}/yield/predict', json={'listing_id': LISTING_ID}, headers=h, timeout=30)
    r.raise_for_status()
    return r.json()['data']['forecast_id']

def stream_explanation(h, forecast_id):
    t0 = time.perf_counter()
    first_chunk = None; done_at = None; done_source = None; chunks = 0; status = None
    r = requests.post(f'{BASE}/ai/explain-forecast', json={'forecast_id': forecast_id},
                      headers=h, stream=True, timeout=120)
    status = r.status_code
    for raw in r.iter_lines():
        if not raw: continue
        line = raw.decode('utf-8', 'replace')
        if not line.startswith('data:'): continue
        try: ev = json.loads(line[5:].strip())
        except Exception: continue
        if ev.get('type') == 'chunk':
            chunks += 1
            if first_chunk is None: first_chunk = time.perf_counter() - t0
        elif ev.get('type') == 'done':
            done_at = time.perf_counter() - t0; done_source = ev.get('source')
    return {'status': status, 'first_chunk_s': first_chunk, 'total_s': done_at, 'chunks': chunks, 'source': done_source}

def report(name, samples, errors, target=''):
    print(f"{name}: n={len(samples)} errors={errors} mean={sum(samples)/len(samples)*1000:.0f}ms "
          f"p50={pct(samples,50):.0f}ms p95={pct(samples,95):.0f}ms max={max(samples)*1000:.0f}ms {target}")

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', required=True)
    ap.add_argument('--stream', action='store_true')
    ap.add_argument('--during', action='store_true')
    args = ap.parse_args()

    print(f"=== AI streaming perf check [{args.label}] ===")
    gb, load = free_ram()
    print(f"free RAM: {gb:.2f} GB free, {load}% load" if gb else "free RAM: (check Task Manager)")
    tok = login_token()
    H = {'Authorization': f'Bearer {tok}'}

    if args.during:
        fid = predict_forecast(H)
        stream_result = {}
        t = threading.Thread(target=lambda: stream_result.update(stream_explanation(H, fid)))
        t.start()
        time.sleep(1.0)  # let generation start before measuring
        s, e = measure_login(5)
        report('login DURING generation', s, e)
        s2, e2 = [], 0
        for _ in range(10):
            t0 = time.perf_counter()
            try:
                r = requests.get(f'{BASE}/crops?page=1&limit=20', headers=H, timeout=30)
                s2.append(time.perf_counter() - t0)
                if r.status_code != 200: e2 += 1
            except Exception:
                s2.append(time.perf_counter() - t0); e2 += 1
        report('crops DURING generation (sequential x10)', s2, e2)
        t.join()
        res = stream_result
        print(f"stream: status={res.get('status')} first_chunk="
              f"{res.get('first_chunk_s') if res.get('first_chunk_s') is None else round(res['first_chunk_s'], 2)}s "
              f"total={res.get('total_s') if res.get('total_s') is None else round(res['total_s'], 2)}s "
              f"chunks={res.get('chunks')} source={res.get('source')}")
    else:
        s, e = measure_login(5)
        report('login single (x5)', s, e)
        s, e = measure_crops(H)
        report('GET /crops burst 50x2', s, e, '(PERF-002 target p95 < 1500ms)')
        s, e = measure_yield(H)
        report('yield predict (x5)', s, e)
        if args.stream:
            fid = predict_forecast(H)
            res = stream_explanation(H, fid)
            print(f"stream: forecast_id={fid} status={res['status']} first_chunk="
                  f"{res['first_chunk_s'] if res['first_chunk_s'] is None else round(res['first_chunk_s'], 2)}s "
                  f"total={res['total_s'] if res['total_s'] is None else round(res['total_s'], 2)}s "
                  f"chunks={res['chunks']} source={res['source']} (cached < 0.5s, warm total <= 35s, fallback ~2s)")
    print("=== done ===")
