"""Model router with a token ceiling and one retry. The default provider is local and free."""

from __future__ import annotations

from collections.abc import Callable


class TokenCeiling(Exception):
    pass


class ProviderDown(Exception):
    pass


class LocalProvider:
    name = "local"
    price_per_token = 0.0

    def complete(self, prompt: str) -> str:
        return prompt


def estimate_tokens(prompt: str) -> int:
    return max(1, len(prompt.split()))


class Router:
    def __init__(
        self,
        providers: list[object],
        *,
        max_tokens: int = 4000,
        retries: int = 1,
        sleep: Callable[[float], None] = lambda _seconds: None,
    ) -> None:
        if not providers:
            raise ValueError("router needs a provider")
        self.providers = providers
        self.max_tokens = max_tokens
        self.retries = retries
        self._sleep = sleep

    @property
    def model_name(self) -> str:
        return str(getattr(self.providers[0], "name", "local"))

    def complete(self, prompt: str) -> str:
        tokens = estimate_tokens(prompt)
        if tokens > self.max_tokens:
            raise TokenCeiling(f"{tokens} tokens exceeds {self.max_tokens}")
        attempts = self.retries + 1
        last: Exception | None = None
        for attempt in range(attempts):
            provider = self.providers[min(attempt, len(self.providers) - 1)]
            try:
                return str(provider.complete(prompt))
            except ProviderDown as exc:
                last = exc
                if attempt + 1 < attempts:
                    self._sleep(0.0)
        if last is None:
            raise ProviderDown("no attempt ran")
        raise last


def default_router() -> Router:
    return Router([LocalProvider()])
