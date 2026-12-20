"""Per-request Server-Timing for local read paths; no user data or shared state."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import perf_counter
_current=ContextVar('read_metrics',default=None)
@contextmanager
def capture():
    metrics={};token=_current.set(metrics)
    try:yield metrics
    finally:_current.reset(token)
@contextmanager
def stage(name):
    metrics=_current.get()
    if metrics is None:yield;return
    start=perf_counter()
    try:yield
    finally:metrics[name]=metrics.get(name,0)+(perf_counter()-start)*1000

def timed(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args,**kw):
            with stage(name):return fn(*args,**kw)
        return run
    return decorate

def header(metrics):return ', '.join(f'{name};dur={ms:.2f}' for name,ms in metrics.items())
