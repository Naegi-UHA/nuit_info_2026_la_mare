from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from itertools import repeat
from pkgutil import iter_modules
from typing import Iterable

from backend.tools.base import Sensor, Signal


class ToolRegistry:
    def __init__(self, sensors: Iterable[Sensor]) -> None:
        self._sensors = tuple(sensors)

    @classmethod
    def discover_sensors(cls) -> "ToolRegistry":
        package = import_module("backend.tools.sensors")
        package_path = getattr(package, "__path__", None)
        if package_path is None:
            raise RuntimeError("Le dossier des capteurs n'est pas un package Python.")

        sensors: list[Sensor] = []
        for module_info in sorted(iter_modules(package_path), key=lambda item: item.name):
            module = import_module(f"{package.__name__}.{module_info.name}")
            factory = getattr(module, "build_tool", None)
            if factory is None:
                continue
            sensor = factory()
            if not isinstance(sensor, Sensor):
                raise TypeError(
                    f"Le capteur {module_info.name} ne respecte pas le contrat Sensor."
                )
            sensors.append(sensor)
        return cls(sensors)

    def analyze(self, text: str) -> list[Signal]:
        with ThreadPoolExecutor(max_workers=max(1, len(self._sensors))) as executor:
            signals = list(executor.map(_analyze_sensor, self._sensors, repeat(text)))

        for sensor, signal in zip(self._sensors, signals):
            if signal.name != sensor.name:
                raise ValueError(
                    f"Le capteur {sensor.name} a renvoyé un signal nommé {signal.name}."
                )
        return signals


def _analyze_sensor(sensor: Sensor, text: str) -> Signal:
    return sensor.analyze(text)