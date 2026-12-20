"""Cache read-only CLI probes, with one refresh in flight per key."""
import threading
import time

_lock = threading.Lock()
_inflight = {}


def get(cache, key, probe, ttl=60):
    slot = (id(cache), key)
    with _lock:
        entry = cache.get(key)
        if entry is not None and time.monotonic() - entry[0] < ttl:
            return entry[1]
        event = _inflight.get(slot)
        first = event is None
        if first:
            event = _inflight[slot] = threading.Event()

    def update():
        try:
            value = probe()
            with _lock:
                cache[key] = (time.monotonic(), value)
            return value
        finally:
            with _lock:
                del _inflight[slot]
                event.set()

    if entry is not None:
        if first:
            threading.Thread(target=update, name='cli-probe-refresh', daemon=True).start()
        return entry[1]
    if first:
        return update()
    event.wait()
    return get(cache, key, probe, ttl)
