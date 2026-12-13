"""Bounded in-process Cloud caches and aggregate transport metrics.

No persistence, polling, background threads, device identifiers or secrets in
metrics. Each process owns its own cache; not a distributed Lambda cache.
"""
from collections import OrderedDict, Counter
from copy import deepcopy
from threading import RLock
import time


class CloudRuntime:
    def __init__(self, *, clock=time.monotonic, spec_ttl=60, max_specs=32, max_tokens=4):
        self.clock = clock
        self.spec_ttl = spec_ttl
        self.max_specs = max_specs
        self.max_tokens = max_tokens
        self._lock = RLock()
        self._tokens = OrderedDict()
        self._specs = OrderedDict()
        self._counts = Counter()
        self._elapsed_ms = 0.0
        self._max_ms = 0.0

    @staticmethod
    def _put(cache, key, value, limit):
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > limit:
            cache.popitem(last=False)

    def token(self, key, fetch):
        # Serialize token renewal to prevent duplicate refreshes.
        with self._lock:
            record = self._tokens.get(key)
            if record and self.clock() < record[1]:
                self._counts["token_hits"] += 1
                self._tokens.move_to_end(key)
                return record[0]
            self._tokens.pop(key, None)
            self._counts["token_misses"] += 1
            started = self.clock()
            token, lifetime = fetch()
            self._put(self._tokens, key, (token, started + max(0, lifetime - 60)), self.max_tokens)
            return token

    def invalidate_token(self, key, token):
        with self._lock:
            record = self._tokens.get(key)
            if record and record[0] == token:
                self._tokens.pop(key, None)
            # Do not keep specifications following an authentication failure.
            for k in list(self._specs):
                if k[0] == key:
                    self._specs.pop(k, None)

    def specification(self, key, device_id, fetch):
        cache_key = (key, device_id)
        with self._lock:
            record = self._specs.get(cache_key)
            if record and self.clock() < record[1]:
                self._counts["specification_hits"] += 1
                self._specs.move_to_end(cache_key)
                return deepcopy(record[0])
            self._specs.pop(cache_key, None)
            self._counts["specification_misses"] += 1
            value = fetch()
            if isinstance(value, dict) and isinstance(value.get("functions"), list) and isinstance(value.get("status"), list):
                self._put(self._specs, cache_key,
                          (deepcopy(value), self.clock() + self.spec_ttl), self.max_specs)
            return value

    def clear(self, *, tokens=True):
        with self._lock:
            self._specs.clear()
            if tokens:
                self._tokens.clear()

    def measure(self, kind, call):
        started = self.clock()
        failed = True
        try:
            result = call()
            failed = False
            return result
        finally:
            elapsed = max(0, (self.clock() - started) * 1000)
            with self._lock:
                self._counts["requests"] += 1
                self._counts[kind + "_requests"] += 1
                if failed:
                    self._counts["failed_requests"] += 1
                self._elapsed_ms += elapsed
                self._max_ms = max(self._max_ms, elapsed)

    def snapshot(self):
        with self._lock:
            counts = {key: self._counts[key] for key in
                      ("requests", "get_requests", "post_requests", "token_requests",
                       "failed_requests", "token_hits", "token_misses",
                       "specification_hits", "specification_misses")}
            return {**counts, "token_entries": sum(self.clock() < v[1] for v in self._tokens.values()),
                    "specification_entries": sum(self.clock() < v[1] for v in self._specs.values()),
                    "mean_request_ms": round(self._elapsed_ms / max(1, counts["requests"]), 2),
                    "max_request_ms": round(self._max_ms, 2)}
