"""Station energy estimate shared by D-rule and its future learned ranker."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ServiceForecast:
    energy_to_move: float
    energy_to_wait: float
    margin: float
    service_ticks: int


def forecast_service(battery, steps, wait_ticks, *, move_drain, wait_drain, reserve):
    """Estimate pin and elapsed ticks at first service using local inputs."""
    movement = move_drain * steps
    waiting = wait_drain * wait_ticks
    margin = round(battery - movement - waiting - reserve, 4)
    return ServiceForecast(movement, waiting, margin, steps + wait_ticks)
