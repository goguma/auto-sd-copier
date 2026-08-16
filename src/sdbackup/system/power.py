from __future__ import annotations

import subprocess
from typing import Callable, Sequence


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def run_command(arguments: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(arguments), check=True, capture_output=True, text=True)


class PowerController:
    def __init__(self, runner: Runner = run_command) -> None:
        self.runner = runner

    def power_off(self) -> None:
        self.runner(("sync",))
        self.runner(("systemctl", "poweroff"))
