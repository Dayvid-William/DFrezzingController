import time
from contextlib import contextmanager
from contextvars import ContextVar, Token


class StepTimer:
    def __init__(self) -> None:
        self._start = time.perf_counter()
        self.steps: list[tuple[str, float]] = []

    def add(self, name: str, duration_ms: float) -> None:
        self.steps.append((name, duration_ms))

    def total_ms(self) -> float:
        return (time.perf_counter() - self._start) * 1000

    def header_value(self) -> str:
        entries = [*self.steps, ("total", self.total_ms())]
        return ", ".join(f"{name};dur={dur:.1f}" for name, dur in entries)

    def log_summary(self) -> str:
        entries = [*self.steps, ("total", self.total_ms())]
        return " | ".join(f"{name}={dur:.1f}ms" for name, dur in entries)


_current_timer: ContextVar[StepTimer | None] = ContextVar("current_timer", default=None)


def start_request_timer() -> tuple[StepTimer, Token[StepTimer | None]]:
    timer = StepTimer()
    token = _current_timer.set(timer)
    return timer, token


def reset_request_timer(token: Token[StepTimer | None]) -> None:
    _current_timer.reset(token)


@contextmanager
def measure_step(name: str):
    """Mede uma sub-etapa dentro da requisição atual (no-op fora de requests HTTP)."""
    timer = _current_timer.get()
    if timer is None:
        yield
        return

    t0 = time.perf_counter()
    try:
        yield
    finally:
        timer.add(name, (time.perf_counter() - t0) * 1000)