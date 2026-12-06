"""RunContext bundles what every stage needs: settings, snapshot, adapter, env, runner, db, events."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

from devfactory.adapters.base import RepoAdapter, TestEnv
from devfactory.config import Settings
from devfactory.core.exceptions import RunCancelled
from devfactory.database.db import Database
from devfactory.models.contracts import RepoSnapshot, RunResult
from devfactory.sandbox.runner import NativeRunner, ResourceLimits, Runner


@dataclass
class RunContext:
    run_id: str
    settings: Settings
    db: Database
    run_dir: Path
    snapshot: RepoSnapshot | None = None
    adapter: RepoAdapter | None = None
    env: TestEnv | None = None
    runner: Runner | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    pause_event: threading.Event = field(default_factory=threading.Event)
    _base_suite: RunResult | None = None
    stage: str | None = None

    # ---------------------------------------------------------- events / logging
    def emit(self, kind: str, message: str, level: str = "info", data: dict | None = None) -> None:
        self.db.add_event(self.run_id, level, kind, message, stage=self.stage, data=data)
        log_path = self.run_dir / "run.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{level}] [{self.stage or '-'}] {kind}: {message}\n")

    def log(self, message: str) -> None:
        self.emit("log", message)

    def check_cancel(self) -> None:
        while self.pause_event.is_set() and not self.cancel_event.is_set():
            self.cancel_event.wait(0.5)
        if self.cancel_event.is_set():
            raise RunCancelled("run cancelled by user")

    # ---------------------------------------------------------- paths
    @property
    def work_dir(self) -> Path:
        return self.settings.workspace_dir / "runs" / self.run_id

    def artefact(self, *parts: str) -> Path:
        p = self.run_dir.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def write_json(self, rel: str, obj) -> Path:
        p = self.artefact(*rel.split("/"))
        data = obj.model_dump(mode="json") if hasattr(obj, "model_dump") else obj
        p.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")
        return p

    def read_json(self, rel: str):
        p = self.run_dir.joinpath(*rel.split("/"))
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    # ---------------------------------------------------------- execution
    def get_runner(self) -> Runner:
        if self.runner is None:
            self.runner = NativeRunner(
                [self.settings.root], ResourceLimits(timeout_sec=self.settings.exec_timeout_sec)
            )
        return self.runner

    @property
    def pristine(self) -> Path:
        assert self.snapshot
        return Path(self.snapshot.checkout_path)
