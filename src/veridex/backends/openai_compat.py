"""One HTTP backend for any OpenAI-compatible /chat/completions endpoint (stdlib only)."""

import json
import os
import time
import urllib.error
import urllib.request

from .base import BackendError, JudgeBackend


class OpenAICompatBackend(JudgeBackend):
    name = "openai_compat"

    def __init__(self, base_url, model, api_key_env="JUDGE_API_KEY", timeout=60.0, max_retries=3,
                 min_seconds_between_calls=0.0, sleep=time.sleep):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key_env = api_key_env
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_gap = min_seconds_between_calls
        self._sleep = sleep
        self._last = 0.0
        self.calls = 0

    def _headers(self):
        h = {"Content-Type": "application/json"}
        key = os.environ.get(self.api_key_env, "")
        if key:
            h["Authorization"] = f"Bearer {key}"
        return h

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        body = json.dumps({
            "model": self.model,
            "temperature": temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }).encode("utf-8")
        url = f"{self.base_url}/chat/completions"
        last_problem = ""
        for attempt in range(self.max_retries + 1):
            gap = self.min_gap - (time.monotonic() - self._last)
            if gap > 0:
                self._sleep(gap)
            self._last = time.monotonic()
            self.calls += 1
            req = urllib.request.Request(url, data=body, headers=self._headers(), method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                return payload["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                code = e.code
                retry_after = e.headers.get("Retry-After") if e.headers else None
                e.close()
                if code in (401, 403):
                    raise BackendError(f"authentication failed (HTTP {code}); check {self.api_key_env}") from None
                if code == 404:
                    raise BackendError(f"endpoint or model not found (HTTP 404) at {url}") from None
                if code == 429 or code >= 500:
                    last_problem = f"HTTP {code}"
                    delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() \
                        else min(2 ** attempt, 30)
                    if attempt < self.max_retries:
                        self._sleep(delay)
                        continue
                    raise BackendError(f"gave up after {self.max_retries + 1} attempts ({last_problem})") from None
                raise BackendError(f"unexpected HTTP {code}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last_problem = f"cannot reach {url}: {getattr(e, 'reason', e)}"
                if attempt < self.max_retries:
                    self._sleep(min(2 ** attempt, 30))
                    continue
                raise BackendError(last_problem) from None
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                raise BackendError("unexpected response format from the endpoint") from None
        raise BackendError(last_problem or "request failed")
