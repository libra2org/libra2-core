"""F10 launch. Nine independent homes on an otherwise healthy deployment."""

from lab22 import Industry, cmds, load, save, check, R
import hashlib, secrets, signal
import shutil
from pathlib import Path
import time, json

windows = dict(
    zip(
        ("east", "west", "forge", "mill", "finish", "trim", "keeper", "relief", "heir"),
        (
            (sdk, phase)
            for phase in ("signed", "submitted", "final")
            for sdk in ("typescript", "python", "rust")
        ),
        strict=True,
    )
)


class Drill(Industry):
    def start_firm(self, name, verb):
        chosen = name in windows and verb in ("admit", "bid")
        self.participant = "interruption.py" if chosen else "worker.py"
        if chosen:
            p = self.dirs[name] / "firm.json"
            cfg = load(p)
            language, phase = windows[name]
            check(
                name not in ("east", "west", "forge", "mill", "finish", "trim")
                or cfg["language"] == language
            )
            cfg.update(language=language, sdk=cmds()[language], window=phase)
            save(p, cfg)
        super().start_firm(name, verb)

    def wait_firm(self, n, timeout=150):
        p = self.actors[n]
        if p.wait(timeout) == -signal.SIGKILL and n in windows:
            check((self.dirs[n] / "interrupted.json").exists())
            self.start_firm(n, "bid" if n in ("keeper", "relief") else "admit")
        super().wait_firm(n, timeout)


if __name__ == "__main__":
    seed = secrets.token_hex(32)
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), file=f)
    save(R / "windows.json", windows)
    Drill("healthy", 0).run(seed)
