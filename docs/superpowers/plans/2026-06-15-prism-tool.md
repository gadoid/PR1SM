# Prism Tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the prism capture/build/configure toolchain: a local mitmproxy capture proxy, a CLI for building GIMBAL Scenarios from captures and ModelRegistry specs from OpenAPI, and a FastAPI-backed 4-tab "notebook-style" configurator UI for human-in-the-loop editing.

**Architecture:** Two console-script entry points (`prism` CLI + `prism-configure` web) sharing a `prism_core` library. CLI is Typer-based; web is FastAPI with a vanilla-JS SPA implementing the design doc's 4-tab notebook UI. Sessions live in `.prism/<session_id>/` under cwd. The capture layer is dumb (raw NDJSON), all intelligence is in `prism_core/scenario_builder.py` and `prism_core/spec_builder.py`.

**Tech Stack:** Python 3.14, Typer, FastAPI, uvicorn, Pydantic v2, mitmproxy, jsonschema, PyYAML, pytest.

**Reference spec:** `docs/superpowers/specs/2026-06-15-prism-tool-design.md`

---

## File Structure

### Created

```
D:\PR1SM\PR1SM\
├── prism_core/
│   ├── __init__.py
│   ├── cli.py                 # Typer app: capture/build-scenario/build-spec/run/sessions
│   ├── capture.py             # mitmproxy addon (moved from prism/)
│   ├── convert.py             # NDJSON → step fragments (moved from prism/)
│   ├── paths.py               # .prism/<session_id>/ resolution
│   ├── draft.py               # ScenarioDraft load/save/atomic-write/strip-ui
│   ├── scenario_builder.py    # NDJSON + draft → schema.scenario.Scenario
│   ├── spec_builder.py        # OpenAPI 3.0.x → ModelRegistry Pydantic + EndpointSpec
│   └── web/
│       ├── __init__.py
│       ├── app.py             # FastAPI factory
│       └── static/
│           ├── index.html     # 4-tab notebook SPA
│           ├── app.js         # vanilla-JS state + fetch
│           └── styles.css     # design-doc CSS variables + classes
├── prism/
│   ├── __init__.py
│   └── __main__.py            # entrypoint, defers to prism_core.cli:app
├── prism_configure/
│   ├── __init__.py
│   └── __main__.py            # entrypoint, runs uvicorn
├── prism_core/tests/
│   ├── __init__.py
│   ├── test_paths.py
│   ├── test_draft.py
│   ├── test_scenario_builder.py
│   ├── test_spec_builder.py
│   ├── test_convert.py
│   └── integration/
│       ├── __init__.py
│       └── test_configure_endpoints.py
├── tests/
│   ├── e2e/
│   │   └── test_capture_build_run.py
│   └── fixtures/
│       └── openapi_sample.json
└── docs/
    └── prism.md               # usage README
```

### Modified

- `pyproject.toml` — add entry points `prism` and `prism-configure`, add deps
- `.gitignore` — add `.prism/`

---

## Phase 1: Foundation

### Task 1: Update pyproject.toml and add entry points

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: Add the missing dependencies and entry points**

Append/edit `pyproject.toml` so its `[project]` table lists these dependencies (preserve whatever is already there):

```toml
[project]
name = "prism"
version = "0.2.0"
requires-python = ">=3.14"
dependencies = [
    "typer>=0.12",
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "pydantic>=2.6",
    "mitmproxy>=10.0",
    "pyyaml>=6.0",
    "jsonschema>=4.21",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
prism = "prism.__main__:main"
prism-configure = "prism_configure.__main__:main"
```

If a `[project.scripts]` already exists, add the two new entries to it; if a `[project]` table already exists, merge (do not clobber existing fields).

- [ ] **Step 2: Add `.prism/` to .gitignore**

Append to `.gitignore` (create if missing):

```
.prism/
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 3: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add pyproject.toml .gitignore
git commit -m "build: add prism/prism-configure entry points and deps"
```

---

### Task 2: Scaffold the new package layout

**Files:**
- Create: `prism_core/__init__.py`, `prism_core/web/__init__.py`, `prism/__init__.py`, `prism_configure/__init__.py`, `prism_core/tests/__init__.py`, `prism_core/tests/integration/__init__.py`, `tests/e2e/__init__.py`

- [ ] **Step 1: Create empty `__init__.py` files**

```bash
cd "D:\PR1SM\PR1SM"
touch prism_core/__init__.py
touch prism_core/web/__init__.py
touch prism/__init__.py
touch prism_configure/__init__.py
touch prism_core/tests/__init__.py
touch prism_core/tests/integration/__init__.py
mkdir -p tests/e2e tests/fixtures
touch tests/e2e/__init__.py
```

Each `__init__.py` is empty. (Windows: use `type nul > path\file.py` if `touch` is unavailable.)

- [ ] **Step 2: Verify package import works**

```bash
cd "D:\PR1SM\PR1SM"
python -c "import prism_core, prism, prism_configure; print('ok')"
```

Expected: `ok`

- [ ] **Step 3: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/__init__.py prism_core/web/__init__.py prism/__init__.py prism_configure/__init__.py prism_core/tests/__init__.py prism_core/tests/integration/__init__.py tests/e2e/__init__.py
git commit -m "build: scaffold prism_core/prism/prism_configure packages"
```

---

### Task 3: Move `capture.py` and `convert.py` from `prism/` to `prism_core/`

**Files:**
- Move: `prism/capture.py` → `prism_core/capture.py`
- Move: `prism/convert.py` → `prism_core/convert.py`
- Modify: `prism/cli.py` → update import path (and rename the file's `capture_module` reference accordingly)

- [ ] **Step 1: Move the files via git**

```bash
cd "D:\PR1SM\PR1SM"
git mv prism/capture.py prism_core/capture.py
git mv prism/convert.py prism_core/convert.py
```

- [ ] **Step 2: Update the import in `prism/cli.py`**

Open `prism/cli.py`. Change:

```python
from prism import capture as capture_module
from prism.convert import convert_file, load_rules
```

to:

```python
from prism_core import capture as capture_module
from prism_core.convert import convert_file, load_rules
```

- [ ] **Step 3: Verify CLI still loads**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism.cli --help
```

Expected: typer-rendered help for the `prism` app (capture/convert subcommands).

- [ ] **Step 4: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/capture.py prism_core/convert.py prism/cli.py
git commit -m "refactor: move capture.py and convert.py to prism_core"
```

---

### Task 4: Implement `prism_core/paths.py`

**Files:**
- Create: `prism_core/paths.py`
- Test: `prism_core/tests/test_paths.py`

- [ ] **Step 1: Write the failing tests**

Create `prism_core/tests/test_paths.py`:

```python
"""Tests for prism_core.paths."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from prism_core import paths


@pytest.fixture
def prism_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Override PRISM_ROOT to a tmp dir for the duration of one test."""
    monkeypatch.setattr(paths, "PRISM_ROOT", tmp_path)
    return tmp_path


def test_session_dir_creates_directory(prism_root: Path) -> None:
    s = paths.session_dir("s1")
    assert s == prism_root / "s1"
    assert s.exists()
    assert s.is_dir()


def test_list_sessions_empty(prism_root: Path) -> None:
    assert paths.list_sessions() == []


def test_list_sessions_returns_sorted(prism_root: Path) -> None:
    (prism_root / "b").mkdir()
    (prism_root / "a").mkdir()
    (prism_root / "a" / "captures.ndjson").write_text("", encoding="utf-8")
    info = paths.list_sessions()
    assert [s.session_id for s in info] == ["a", "b"]
    assert info[0].count == 0


def test_list_sessions_count_ndjson_lines(prism_root: Path) -> None:
    s = prism_root / "x"
    s.mkdir()
    (s / "captures.ndjson").write_text("{}\n{}\n", encoding="utf-8")
    info = paths.list_sessions()
    assert info[0].count == 2


def test_prune_older_than(prism_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    (prism_root / "old").mkdir()
    # backdate by 10 days
    old_mtime = time.time() - 10 * 86400
    import os
    os.utime(prism_root / "old", (old_mtime, old_mtime))
    (prism_root / "fresh").mkdir()
    removed = paths.prune_older_than(days=7)
    assert removed == 1
    assert (prism_root / "old").exists() is False
    assert (prism_root / "fresh").exists() is True
```

- [ ] **Step 2: Run the tests; verify they fail**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_paths.py -v
```

Expected: `ModuleNotFoundError: No module named 'prism_core.paths'`.

- [ ] **Step 3: Implement `prism_core/paths.py`**

```python
"""Session-path resolution for the prism tool.

`PRISM_ROOT` defaults to `<cwd>/.prism/` and is overridable via the
`PRISM_ROOT` env var (handy for tests). All session I/O in prism_core
goes through `session_dir()` so the on-disk layout stays in one place.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path


def _default_root() -> Path:
    env = os.environ.get("PRISM_ROOT")
    if env:
        return Path(env)
    return Path.cwd() / ".prism"


PRISM_ROOT: Path = _default_root()


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    path: Path
    count: int


def session_dir(session_id: str) -> Path:
    """Return (and create) the per-session directory."""
    d = PRISM_ROOT / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_sessions() -> list[SessionInfo]:
    """Snapshot all session dirs under PRISM_ROOT, sorted by id."""
    if not PRISM_ROOT.exists():
        return []
    out: list[SessionInfo] = []
    for child in PRISM_ROOT.iterdir():
        if not child.is_dir():
            continue
        nd = child / "captures.ndjson"
        count = 0
        if nd.exists():
            count = sum(1 for _ in nd.open(encoding="utf-8") if _.strip())
        out.append(SessionInfo(session_id=child.name, path=child, count=count))
    out.sort(key=lambda s: s.session_id)
    return out


def prune_older_than(days: int) -> int:
    """Remove session dirs whose mtime is older than `days`. Returns count removed."""
    if not PRISM_ROOT.exists():
        return 0
    threshold = time.time() - days * 86400
    removed = 0
    for child in PRISM_ROOT.iterdir():
        if not child.is_dir():
            continue
        if child.stat().st_mtime < threshold:
            import shutil
            shutil.rmtree(child)
            removed += 1
    return removed
```

- [ ] **Step 4: Run the tests; verify they pass**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_paths.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/paths.py prism_core/tests/test_paths.py
git commit -m "feat(paths): add .prism/<session>/ resolution + tests"
```

---

### Task 5: Implement `prism_core/draft.py`

**Files:**
- Create: `prism_core/draft.py`
- Test: `prism_core/tests/test_draft.py`

- [ ] **Step 1: Write the failing tests**

Create `prism_core/tests/test_draft.py`:

```python
"""Tests for prism_core.draft."""
from __future__ import annotations

from pathlib import Path

import pytest

from prism_core import draft
from prism_core.paths import session_dir


def test_empty_draft_has_minimal_valid_scenario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(draft, "PRISM_ROOT", tmp_path)
    d = draft.empty_draft()
    assert d["kind"] == "scenario"
    assert d["meta"]["name"] == ""
    assert d["steps"] == []
    assert d["_ui"]["activeTab"] == 0


def test_load_or_default_missing_returns_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(draft, "PRISM_ROOT", tmp_path)
    d = draft.load_or_default("missing_session")
    assert d["kind"] == "scenario"


def test_save_and_load_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(draft, "PRISM_ROOT", tmp_path)
    s = session_dir("s1")
    d = draft.empty_draft()
    d["meta"]["name"] = "test"
    d["steps"].append({"kind": "step", "api": {"kind": "api", "service": "x", "method": "GET", "path": "/", "headers": {}, "timeout": 30}, "request": {"kind": "request", "body": {}}, "strategy": []})
    draft.save_atomic(s, d)
    loaded = draft.load_or_default("s1")
    assert loaded["meta"]["name"] == "test"
    assert len(loaded["steps"]) == 1


def test_strip_ui_removes_namespace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(draft, "PRISM_ROOT", tmp_path)
    d = draft.empty_draft()
    payload = draft.strip_ui(d)
    assert "_ui" not in payload
    assert "kind" in payload  # the Scenario fields remain


def test_save_atomic_does_not_leave_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(draft, "PRISM_ROOT", tmp_path)
    s = session_dir("s2")
    draft.save_atomic(s, draft.empty_draft())
    assert list(s.iterdir())  # draft.json present
    # No .tmp left behind
    assert not list(s.glob("*.tmp"))
```

- [ ] **Step 2: Run the tests; verify they fail**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_draft.py -v
```

Expected: `ModuleNotFoundError: No module named 'prism_core.draft'`.

- [ ] **Step 3: Implement `prism_core/draft.py`**

```python
"""ScenarioDraft load/save.

A ScenarioDraft is a 1:1 superset of `schema.scenario.Scenario` with
one UI-only addition (`_ui`). The `strip_ui()` helper produces a
Pydantic-loadable dict suitable for export.

We do NOT use a Pydantic model for the draft: UI fields are loose
and we don't want the SPA to fight validators while typing.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, TypedDict

from .paths import PRISM_ROOT, session_dir

# ScenarioDraft = TypedDict("ScenarioDraft", {"_ui": dict, ...})  # informal


def _default_scenario() -> dict[str, Any]:
    return {
        "kind": "scenario",
        "scenarioId": "",
        "meta": {
            "name": "",
            "description": "",
            "module": "",
            "priority": 1,
            "author": "",
            "owner": "",
            "tags": [],
            "version": "1.0.0",
            "createTime": datetime.utcnow().isoformat(),
            "expire": False,
            "requirementRef": [],
        },
        "config": {
            "setup": [],
            "teardown": [],
            "services": {},
            "users": {},
            "timePolicy": {"kind": "record"},
            "retry": None,
        },
        "resource": {},
        "steps": [],
    }


def _default_ui() -> dict[str, Any]:
    return {"activeTab": 0, "expandedSteps": [], "activeSubTabs": {}}


def empty_draft() -> dict[str, Any]:
    """Return a fresh empty ScenarioDraft (Python dict, not yet persisted)."""
    d = _default_scenario()
    d["_ui"] = _default_ui()
    return d


def load_or_default(session_id: str) -> dict[str, Any]:
    """Load draft.json from .prism/<session_id>/, or return empty_draft()."""
    p = session_dir(session_id) / "draft.json"
    if not p.exists():
        return empty_draft()
    return json.loads(p.read_text(encoding="utf-8"))


def save_atomic(s: Path, draft_obj: dict[str, Any]) -> None:
    """Persist draft to <s>/draft.json atomically (.tmp + rename)."""
    target = s / "draft.json"
    fd, tmp_path = tempfile.mkstemp(prefix=".draft-", suffix=".tmp", dir=str(s))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(draft_obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, target)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def strip_ui(draft_obj: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the draft with the `_ui` namespace removed."""
    return {k: v for k, v in draft_obj.items() if k != "_ui"}
```

- [ ] **Step 4: Run the tests; verify they pass**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_draft.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/draft.py prism_core/tests/test_draft.py
git commit -m "feat(draft): ScenarioDraft load/save/strip-ui + tests"
```

---

## Phase 2: Scenario Builder

### Task 6: Implement `prism_core/scenario_builder.py` (pure builder)

**Files:**
- Create: `prism_core/scenario_builder.py`
- Test: `prism_core/tests/test_scenario_builder.py`

- [ ] **Step 1: Write the failing tests**

Create `prism_core/tests/test_scenario_builder.py`:

```python
"""Tests for prism_core.scenario_builder."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from prism_core import scenario_builder as sb
from prism_core.draft import empty_draft, save_atomic, session_dir  # noqa: F401


@pytest.fixture
def rules() -> dict[str, Any]:
    return {"services": {}, "headers": {"keep": ["Authorization"]}, "defaults": {"timeout": 30}}


def _write_ndjson(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _capture(method: str, host: str, path: str, headers: dict, body: str, status: int = 200) -> dict:
    return {
        "ts": 1.0,
        "method": method,
        "scheme": "http",
        "host": host,
        "port": 80,
        "path": path,
        "query": {},
        "headers": headers,
        "body": body,
        "response": {"status": status, "headers": {}, "body": "{}"},
    }


def test_build_from_empty_captures_returns_minimal_scenario(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s1"
    s.mkdir()
    (s / "captures.ndjson").write_text("", encoding="utf-8")
    save_atomic(s, empty_draft())
    scenario, draft_obj = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True)
    assert scenario.kind == "scenario"
    assert scenario.steps == []
    assert draft_obj["_ui"]["activeTab"] == 0


def test_build_preserves_existing_draft_meta(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s2"
    s.mkdir()
    d = empty_draft()
    d["meta"]["name"] = "my test"
    d["meta"]["author"] = "alice"
    save_atomic(s, d)
    (s / "captures.ndjson").write_text("", encoding="utf-8")
    scenario, _ = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True)
    assert scenario.meta.name == "my test"
    assert scenario.meta.author == "alice"


def test_build_injects_assert_status_200_for_2xx(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s3"
    s.mkdir()
    _write_ndjson(s / "captures.ndjson", [_capture("GET", "api.example.com", "/a", {}, "")])
    save_atomic(s, empty_draft())
    scenario, _ = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True)
    assert len(scenario.steps) == 1
    assert scenario.steps[0].strategy[0].kind == "assertion"
    assert scenario.steps[0].strategy[0].expected == 200  # type: ignore[attr-defined]


def test_build_skips_assertion_for_5xx_but_keeps_step(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s4"
    s.mkdir()
    _write_ndjson(s / "captures.ndjson", [_capture("GET", "api.example.com", "/a", {}, "", status=500)])
    save_atomic(s, empty_draft())
    scenario, _ = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True)
    assert len(scenario.steps) == 1
    assert scenario.steps[0].strategy == []  # no auto-assertion for 5xx


def test_build_extracts_unique_auth_token(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s5"
    s.mkdir()
    _write_ndjson(
        s / "captures.ndjson",
        [
            _capture("GET", "api.example.com", "/a", {"Authorization": "Bearer TOKEN-X"}, ""),
            _capture("GET", "api.example.com", "/b", {"Authorization": "Bearer TOKEN-X"}, ""),
        ],
    )
    save_atomic(s, empty_draft())
    monkey_user = "tester"
    scenario, _ = sb.build_scenario(
        s, rules, prompt=lambda _: True, no_prompt=False,
        _user=monkey_user,
    )
    assert monkey_user in scenario.config.users
    auth = scenario.config.users[monkey_user]
    assert auth.token == "TOKEN-X"  # type: ignore[attr-defined]
    for step in scenario.steps:
        assert step.api.headers["Authorization"] == f"${{auth.{monkey_user}.token}}"


def test_build_handles_no_auth_header(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s6"
    s.mkdir()
    _write_ndjson(s / "captures.ndjson", [_capture("GET", "api.example.com", "/a", {}, "")])
    save_atomic(s, empty_draft())
    scenario, _ = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True)
    assert scenario.config.users == {}
    assert "Authorization" not in scenario.steps[0].api.headers


def test_build_populates_services_from_unique_hosts(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s7"
    s.mkdir()
    _write_ndjson(
        s / "captures.ndjson",
        [
            _capture("GET", "a.example.com", "/", {}, ""),
            _capture("GET", "b.example.com", "/", {}, ""),
        ],
    )
    save_atomic(s, empty_draft())
    scenario, _ = sb.build_scenario(s, rules, prompt=lambda _: True, no_prompt=True, _tls=False)
    assert set(scenario.config.services.keys()) == {"a.example.com", "b.example.com"}


def test_build_atomic_write_preserves_original_on_failure(tmp_path: Path, rules: dict) -> None:
    s = tmp_path / "s8"
    s.mkdir()
    _write_ndjson(s / "captures.ndjson", [_capture("GET", "x", "/a", {}, "")])
    d = empty_draft()
    d["meta"]["name"] = "do-not-overwrite"
    save_atomic(s, d)
    # Simulate a failure mid-build by passing an unreadable rules dict
    bad_rules: dict[str, Any] = {"services": None, "headers": None, "defaults": None}  # type: ignore[dict-item]
    with pytest.raises(Exception):
        sb.build_scenario(s, bad_rules, prompt=lambda _: True, no_prompt=True)
    # Original draft is intact
    from prism_core.draft import load_or_default
    loaded = load_or_default("s8")
    assert loaded["meta"]["name"] == "do-not-overwrite"
```

- [ ] **Step 2: Run the tests; verify they fail**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_scenario_builder.py -v
```

Expected: `ModuleNotFoundError: No module named 'prism_core.scenario_builder'`.

- [ ] **Step 3: Implement `prism_core/scenario_builder.py`**

```python
"""NDJSON captures + draft -> schema.scenario.Scenario.

The builder is intentionally testable: `prompt` is injected (default
is a stdin reader) and `_user` is injected so tests don't read $USER.

All file IO is performed by the caller; this module is pure (given
a session directory it reads, computes, returns).
"""
from __future__ import annotations

import getpass
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

from schema.scenario import Meta, Config, Scenario
from schema.step import Step
from schema.api import Api
from schema.request import Request
from schema.strategy import Assertion, AssertOperator, StrategyPhase

from .convert import convert_file


def _resolve_user(explicit: str | None) -> str:
    if explicit:
        return explicit
    name = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    return name.lower() or "default"


def _default_meta() -> dict[str, Any]:
    return {
        "name": "",
        "description": "",
        "module": "",
        "priority": 1,
        "author": os.environ.get("USER") or os.environ.get("USERNAME") or "",
        "owner": os.environ.get("USER") or os.environ.get("USERNAME") or "",
        "tags": [],
        "version": "1.0.0",
        "createTime": "1970-01-01T00:00:00",
        "expire": False,
        "requirementRef": [],
    }


def _ensure_assertion(step_dict: dict[str, Any]) -> None:
    """Prepend an assert_status_200 if status was 2xx and no assertion exists."""
    status = step_dict.get("_captured_response", {}).get("status")
    has_assert = any(s.get("kind") == "assertion" for s in step_dict.get("strategy", []))
    if has_assert or not (isinstance(status, int) and 200 <= status < 300):
        return
    step_dict["strategy"].insert(0, {
        "kind": "assertion",
        "name": f"assert_status_{status}",
        "phase": "verifying",
        "order": 0,
        "enabled": True,
        "onFailure": "abort",
        "target": "response_status",
        "operator": "eq",
        "expected": status,
        "message": f"{step_dict['api']['path']} 应返回{status}",
        "soft": False,
    })


def _maybe_extract_auth(
    steps: list[dict[str, Any]],
    user: str,
    prompt: Callable[[str], bool] | None,
    no_prompt: bool,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Return (users_entry, header_rewrite_map) or ({}, {})."""
    auth_values: set[str] = set()
    for s in steps:
        for k, v in (s.get("api", {}).get("headers") or {}).items():
            if k.lower() == "authorization":
                auth_values.add(v)
    if len(auth_values) != 1:
        return {}, {}
    token = next(iter(auth_values))
    if not no_prompt and prompt is not None:
        if not prompt(f"检测到唯一 token 值({token[:8]}...),是否为认证用户 {user}?  [y/N]"):
            return {}, {}
    users_entry = {
        "url": "",
        "username": "",
        "password": "",
        "expires_in": None,
        "token": token,
        "token_type": "Authorization",
    }
    placeholder = f"${{auth.{user}.token}}"
    return users_entry, {"Authorization": placeholder}


def _apply_header_rewrite(steps: list[dict[str, Any]], rewrite: dict[str, str]) -> None:
    if not rewrite:
        return
    for s in steps:
        hdrs = s.get("api", {}).get("headers") or {}
        for orig_key, new_val in rewrite.items():
            if orig_key in hdrs:
                hdrs[orig_key] = new_val


def _collect_hosts(steps: list[dict[str, Any]], tls: bool) -> dict[str, str]:
    hosts: dict[str, str] = {}
    proto = "https" if tls else "http"
    for s in steps:
        # We don't have host on the step fragment (it lives on the original record).
        # Reconstruct from api.service (we keep the original host in api.service for
        # the builder to use; convert_file writes host as service).
        svc = s.get("api", {}).get("service", "")
        if svc and "." in svc and not svc.startswith("/"):
            hosts[svc] = f"{proto}://{svc}/"
    return hosts


def build_scenario(
    session_path: Path,
    rules: dict[str, Any],
    *,
    prompt: Callable[[str], bool] | None = None,
    no_prompt: bool = False,
    _user: str | None = None,
    _tls: bool = False,
) -> tuple[Scenario, dict[str, Any]]:
    """Build a Scenario from the captures + existing draft in session_path.

    Returns (validated_scenario, draft_dict). The draft_dict has _ui fields.
    """
    # 1. Read captures via existing converter
    ndjson = session_path / "captures.ndjson"
    steps_raw = convert_file(ndjson, rules) if ndjson.exists() else []

    # 2. Read or initialize draft
    from .draft import load_or_default, empty_draft
    draft_obj = load_or_default(session_path.name)

    # 3. Auto-assertion
    for s in steps_raw:
        _ensure_assertion(s)

    # 4. Auth token detection
    user = _resolve_user(_user)
    users_entry, rewrite = _maybe_extract_auth(steps_raw, user, prompt, no_prompt)
    _apply_header_rewrite(steps_raw, rewrite)

    # 5. Hosts → services
    services = _collect_hosts(steps_raw, tls=_tls)

    # 6. Merge into existing draft (preserve meta, services, users)
    meta = {**_default_meta(), **draft_obj.get("meta", {})}
    config = {
        "setup": [],
        "teardown": [],
        "services": {**services, **(draft_obj.get("config", {}) or {}).get("services", {})},
        "users": (
            {**{user: users_entry}, **(draft_obj.get("config", {}) or {}).get("users", {})}
            if users_entry
            else (draft_obj.get("config", {}) or {}).get("users", {})
        ),
        "timePolicy": (draft_obj.get("config", {}) or {}).get("timePolicy", {"kind": "record"}),
        "retry": (draft_obj.get("config", {}) or {}).get("retry", None),
    }
    payload = {
        "kind": "scenario",
        "scenarioId": draft_obj.get("scenarioId") or f"sc_{session_path.name}",
        "meta": meta,
        "config": config,
        "resource": draft_obj.get("resource", {}),
        "steps": steps_raw,
    }

    # 7. Validate via Pydantic; Pydantic error surfaces here
    scenario = Scenario(**payload)

    # 8. Build the draft (Scenario + _ui defaults)
    draft_obj.update(payload)
    if "_ui" not in draft_obj:
        draft_obj["_ui"] = {"activeTab": 0, "expandedSteps": [True] * len(steps_raw), "activeSubTabs": {}}

    return scenario, draft_obj
```

- [ ] **Step 4: Run the tests; verify they pass**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_scenario_builder.py -v
```

Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/scenario_builder.py prism_core/tests/test_scenario_builder.py
git commit -m "feat(scenario_builder): NDJSON+draft -> Scenario + tests"
```

---

### Task 7: Add `prism build-scenario` and `prism sessions` to CLI

**Files:**
- Modify: `prism_core/cli.py` — split out of the existing `prism/cli.py`; new subcommands added.

- [ ] **Step 1: Move CLI to prism_core**

```bash
cd "D:\PR1SM\PR1SM"
git mv prism/cli.py prism_core/cli.py
```

Update the moved `prism_core/cli.py` to import from the new locations:

```python
"""prism CLI — capture / convert / build-scenario / build-spec / run / sessions subcommands.

CLI only orchestrates IO; business logic lives in prism_core modules.
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer
import yaml

from prism_core import capture as capture_module
from prism_core.convert import convert_file, load_rules
from prism_core import paths
from prism_core import draft as draft_module
from prism_core import scenario_builder as builder
from prism_core import spec_builder

app = typer.Typer(
    name="prism",
    help="代理捕获 API 流量并转换为 GIMBAL step 片段。",
    no_args_is_help=True,
)


sessions_app = typer.Typer(help="管理 .prism/ 下的 session 目录。")
app.add_typer(sessions_app, name="sessions")


@app.command()
def capture(
    filter: str = typer.Option("/api/", "--filter", "-f", help="path 前缀过滤,逗号分隔"),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="NDJSON 输出文件(默认 .prism/<session>/captures.ndjson)"),
    port: int = typer.Option(8080, "--port", "-p"),
    session: Optional[str] = typer.Option(None, "--session", "-s", help="session id(默认时间戳)"),
    mitmdump: str = typer.Option("mitmdump", help="mitmdump 可执行文件路径"),
):
    """启动捕获代理(包装 mitmdump),Ctrl+C 停止。"""
    sid = session or datetime.now().strftime("%Y%m%d-%H%M%S")
    sdir = paths.session_dir(sid)
    out_path = out or (sdir / "captures.ndjson")
    manifest = sdir / "manifest.json"
    manifest.write_text(
        json.dumps(
            {"session_id": sid, "created_at": datetime.utcnow().isoformat(), "filter": filter, "port": port, "count": 0},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    addon_path = Path(capture_module.__file__)
    cmd = [mitmdump, "-s", str(addon_path), "-p", str(port), "--set", f"prism_filter={filter}", "--set", f"prism_out={out_path}", "-q"]
    typer.echo(f"[prism] session={sid}  proxy on :{port}  filter={filter}  out={out_path}")
    typer.echo("[prism] 浏览器代理指向此端口,并信任 mitmproxy CA(http://mitm.it)")
    try:
        raise SystemExit(subprocess.call(cmd))
    except KeyboardInterrupt:
        typer.echo("\n[prism] stopped")
    except FileNotFoundError:
        typer.secho(f"[prism] 找不到 {mitmdump},请先 pip install mitmproxy", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)


@app.command()
def convert(
    source: Path = typer.Argument(...),
    out: Optional[Path] = typer.Option(None, "--out", "-o"),
    rules: Optional[Path] = typer.Option(None, "--rules", "-r"),
):
    """将捕获记录转换为 GIMBAL step 片段数组(JSON)。"""
    if not source.exists():
        typer.secho(f"[prism] 文件不存在: {source}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    steps = convert_file(source, load_rules(rules))
    payload = json.dumps(steps, ensure_ascii=False, indent=2)
    if out:
        out.write_text(payload + "\n", encoding="utf-8")
        typer.echo(f"[prism] {len(steps)} steps -> {out}", err=True)
    else:
        sys.stdout.write(payload + "\n")
        typer.echo(f"[prism] {len(steps)} steps", err=True)


@app.command()
def build_scenario(
    session: str = typer.Option(..., "--session", "-s", help="session id"),
    rules: Optional[Path] = typer.Option(None, "--rules", "-r"),
    output: Optional[Path] = typer.Option(None, "--output", "-o"),
    no_prompt: bool = typer.Option(False, "--no-prompt"),
):
    """从 captures.ndjson 构造 GIMBAL Scenario,写入 draft.json 或 --output。"""
    sdir = paths.session_dir(session)
    if not (sdir / "captures.ndjson").exists() and not (sdir / "draft.json").exists():
        typer.secho(f"[prism] Session {session} 不存在,请先 prism capture -s {session}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    try:
        scenario, draft_obj = builder.build_scenario(
            sdir, load_rules(rules),
            prompt=lambda msg: typer.confirm(msg, default=False) if not no_prompt else False,
            no_prompt=no_prompt,
        )
    except Exception as e:
        typer.secho(f"[prism] 字段校验失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=3)
    if output:
        output.write_text(json.dumps(scenario.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=2), encoding="utf-8")
        typer.echo(f"[prism] {len(scenario.steps)} steps -> {output}")
    else:
        draft_module.save_atomic(sdir, draft_obj)
        typer.echo(f"[prism] {len(scenario.steps)} steps -> {sdir / 'draft.json'}")


@app.command()
def build_spec(
    input_: Path = typer.Option(..., "--input", "-i", help="OpenAPI 3.0.x JSON"),
    service: str = typer.Option(..., "--service", "-s"),
    output_dir: Path = typer.Option(Path("ModelRegistry"), "--output-dir"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """从 OpenAPI JSON 生成 ModelRegistry endpoint 契约。"""
    if not input_.exists():
        typer.secho(f"[prism] 文件不存在: {input_}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    try:
        written = spec_builder.build_spec(input_, service, output_dir, dry_run=dry_run)
    except ValueError as e:
        # OpenAPI parse / unsupported version
        typer.secho(f"[prism] OpenAPI 解析失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    except RuntimeError as e:
        # Generated model failed _assert_safe_model
        typer.secho(f"[prism] 契约校验失败: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=3)
    for p in written:
        typer.echo(f"[prism] {p}")


@app.command()
def run(
    session: str = typer.Option(..., "--session", "-s"),
    gimbal_args: str = typer.Option("", "--gimbal-args"),
):
    """将导出的 scenario.yaml 交给 GIMBAL 执行。"""
    yaml_path = paths.session_dir(session) / "scenario.yaml"
    if not yaml_path.exists():
        typer.secho(f"[prism] {yaml_path} 不存在,请先 prism build-scenario -s {session} (或 UI 导出)", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    cmd = ["python", "-m", "gimbal"] + (gimbal_args.split() if gimbal_args else []) + [str(yaml_path)]
    typer.echo(f"[prism] running: {' '.join(cmd)}")
    raise SystemExit(subprocess.call(cmd))


@sessions_app.command("list")
def sessions_list():
    """列出所有 session 目录。"""
    for info in paths.list_sessions():
        typer.echo(f"{info.session_id}\t{info.count}")


@sessions_app.command("rm")
def sessions_rm(session_id: str = typer.Argument(...)):
    """删除一个 session 目录。"""
    import shutil
    sdir = paths.PRISM_ROOT / session_id
    if not sdir.exists():
        typer.secho(f"[prism] session {session_id} 不存在", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    shutil.rmtree(sdir)
    typer.echo(f"[prism] removed {session_id}")


@sessions_app.command("clean")
def sessions_clean(days: int = typer.Option(7, "--days")):
    """删除超过 N 天的 session 目录。"""
    n = paths.prune_older_than(days)
    typer.echo(f"[prism] removed {n} session(s) older than {days} days")


if __name__ == "__main__":
    app()
```

- [ ] **Step 2: Add the CLI entrypoint at `prism/__main__.py`**

Create `prism/__main__.py`:

```python
"""prism CLI entrypoint."""
from prism_core.cli import app


def main() -> None:
    app()


if __name__ == "__main__":
    main()
```

Delete the old `prism/cli.py` (the moved one):

```bash
cd "D:\PR1SM\PR1SM"
rm prism/cli.py
```

- [ ] **Step 3: Verify CLI loads**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism --help
```

Expected: help text listing `capture`, `convert`, `build-scenario`, `build-spec`, `run`, `sessions`.

- [ ] **Step 4: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/cli.py prism/__main__.py
git rm prism/cli.py
git commit -m "feat(cli): split CLI into prism_core; add build-scenario/build-spec/run/sessions"
```

---

## Phase 3: Spec Builder

### Task 8: Implement `prism_core/spec_builder.py`

**Files:**
- Create: `prism_core/spec_builder.py`
- Test: `prism_core/tests/test_spec_builder.py`
- Create: `tests/fixtures/openapi_sample.json`

- [ ] **Step 1: Create the OpenAPI fixture**

Create `tests/fixtures/openapi_sample.json`:

```json
{
  "openapi": "3.0.3",
  "info": {"title": "Sample API", "version": "1.0.0"},
  "paths": {
    "/users/{id}": {
      "get": {
        "operationId": "get_user",
        "summary": "Get a user",
        "tags": ["user"],
        "parameters": [
          {"name": "id", "in": "path", "required": true, "schema": {"type": "integer"}},
          {"name": "X-Trace", "in": "header", "required": false, "schema": {"type": "string"}}
        ],
        "responses": {
          "200": {
            "description": "OK",
            "content": {
              "application/json": {
                "schema": {"$ref": "#/components/schemas/User"}
              }
            }
          },
          "404": {
            "description": "Not Found",
            "content": {
              "application/json": {
                "schema": {"$ref": "#/components/schemas/Error"}
              }
            }
          }
        }
      }
    },
    "/users": {
      "post": {
        "operationId": "create_user",
        "summary": "Create a user",
        "tags": ["user"],
        "requestBody": {
          "required": true,
          "content": {
            "application/json": {
              "schema": {"$ref": "#/components/schemas/NewUser"}
            }
          }
        },
        "responses": {
          "201": {
            "description": "Created",
            "content": {
              "application/json": {
                "schema": {"$ref": "#/components/schemas/User"}
              }
            }
          }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "User": {
        "type": "object",
        "required": ["id", "name"],
        "properties": {
          "id": {"type": "integer"},
          "name": {"type": "string"},
          "email": {"type": "string", "format": "email"}
        }
      },
      "NewUser": {
        "type": "object",
        "required": ["name"],
        "properties": {
          "name": {"type": "string"},
          "email": {"type": "string", "format": "email"}
        }
      },
      "Error": {
        "type": "object",
        "required": ["code", "message"],
        "properties": {
          "code": {"type": "integer"},
          "message": {"type": "string"}
        }
      }
    }
  }
}
```

- [ ] **Step 2: Write the failing tests**

Create `prism_core/tests/test_spec_builder.py`:

```python
"""Tests for prism_core.spec_builder."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from prism_core import spec_builder


@pytest.fixture
def openapi_path() -> Path:
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "openapi_sample.json"


def test_simple_post_writes_one_file(openapi_path: Path, tmp_path: Path) -> None:
    written = spec_builder.build_spec(openapi_path, "user_service", tmp_path)
    assert any(p.name == "create_user.py" for p in written)


def test_generated_files_pass_assert_safe_model(openapi_path: Path, tmp_path: Path) -> None:
    written = spec_builder.build_spec(openapi_path, "user_service", tmp_path)
    # Each generated .py must compile and its BaseModels must pass the contract guard
    for p in written:
        result = subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path.insert(0, '{tmp_path.as_posix()}'); import importlib.util; "
             f"spec = importlib.util.spec_from_file_location('m', r'{p.as_posix()}'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
             f"from ModelRegistry.spec import _assert_safe_model; "
             f"[_assert_safe_model(getattr(m, n), n) for n in dir(m) if isinstance(getattr(m, n), type) and issubclass(getattr(m, n), __import__('pydantic').BaseModel)]"],
            capture_output=True, text=True, env={**__import__('os').environ, "PYTHONPATH": str(tmp_path)},
        )
        assert result.returncode == 0, f"model in {p} failed _assert_safe_model: {result.stderr}"


def test_dry_run_writes_nothing(openapi_path: Path, tmp_path: Path) -> None:
    pre = set(tmp_path.rglob("*"))
    spec_builder.build_spec(openapi_path, "user_service", tmp_path, dry_run=True)
    post = set(tmp_path.rglob("*"))
    assert pre == post


def test_resolve_dir_name_for_hyphenated_service(openapi_path: Path, tmp_path: Path) -> None:
    """Hyphenated service names should land in underscored directories."""
    written = spec_builder.build_spec(openapi_path, "user-service", tmp_path)
    assert any("user_service" in p.parts for p in written)


def test_oneof_request_body_warns_and_uses_first(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "X", "version": "1.0.0"},
        "paths": {
            "/x": {
                "post": {
                    "operationId": "post_x",
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "oneOf": [
                                        {"$ref": "#/components/schemas/A"},
                                        {"$ref": "#/components/schemas/B"},
                                    ]
                                }
                            }
                        }
                    },
                    "responses": {"200": {"description": "ok"}},
                }
            }
        },
        "components": {
            "schemas": {
                "A": {"type": "object", "properties": {"a": {"type": "string"}}},
                "B": {"type": "object", "properties": {"b": {"type": "integer"}}},
            }
        },
    }
    p = tmp_path / "oneof.json"
    p.write_text(json.dumps(spec), encoding="utf-8")
    spec_builder.build_spec(p, "x_svc", tmp_path)
    captured = capsys.readouterr()
    assert "oneOf" in captured.out or "oneOf" in captured.err
```

- [ ] **Step 3: Run the tests; verify they fail**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_spec_builder.py -v
```

Expected: `ModuleNotFoundError: No module named 'prism_core.spec_builder'`.

- [ ] **Step 4: Implement `prism_core/spec_builder.py`**

```python
"""OpenAPI 3.0.x -> ModelRegistry endpoint files.

For each operation, we write one .py file containing:
  - Pydantic BaseModels (request body, params, each response schema)
  - An `EndpointSpec` instance registered at module level

After writing each file, we import it in a subprocess and run
`ModelRegistry.spec._assert_safe_model` on every BaseModel. Failure
deletes the file (so we never leave a half-broken spec on disk).

OpenAPI 3.1 is not supported in this iteration.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# OpenAPI JSON Schema type -> Python typing
_TYPE_MAP = {
    "string": "str",
    "integer": "int",
    "number": "float",
    "boolean": "bool",
    "array": "list",
    "object": "dict",
}


def _resolve_ref(spec: dict, ref: str) -> dict:
    """Resolve a $ref pointer of the form '#/components/schemas/User'."""
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    parts = ref[2:].split("/")
    cur: Any = spec
    for p in parts:
        cur = cur[p]
    return cur


def _resolve_schema(spec: dict, schema: dict) -> dict:
    if "$ref" in schema:
        return _resolve_ref(spec, schema["$ref"])
    return schema


def _field_lines(spec: dict, schema: dict, indent: str = "    ") -> list[str]:
    """Render a single OpenAPI object schema as Pydantic Field() lines."""
    schema = _resolve_schema(spec, schema)
    typ = schema.get("type", "string")
    py_type = _TYPE_MAP.get(typ, "Any")
    if "enum" in schema:
        enum_vals = ", ".join(repr(v) for v in schema["enum"])
        return [f"{indent}{schema.get('title', 'value')}: {py_type} = Field(description=...)"]
    required = schema.get("required", [])
    props = schema.get("properties", {})
    lines = []
    for name, prop in props.items():
        prop_resolved = _resolve_schema(spec, prop)
        ptype = _TYPE_MAP.get(prop_resolved.get("type", "string"), "Any")
        if prop_resolved.get("type") == "array":
            items = _resolve_schema(spec, prop_resolved.get("items", {}))
            ptype = f"list[{_TYPE_MAP.get(items.get('type', 'string'), 'Any')}]"
        req = "..." if name in required else f"= Field(default=None, description=...)"
        lines.append(f"{indent}{name}: {ptype} {req}")
    return lines


def _model_from_schema(
    spec: dict, schema_name: str, schema: dict, *, response: bool = False
) -> str:
    """Return a Python class definition string for the given schema."""
    schema = _resolve_schema(spec, schema)
    base = "BaseModel"
    body = "\n".join(_field_lines(spec, schema, indent="    "))
    if not body:
        body = "    pass"
    return (
        f"class {schema_name}({base}):\n"
        f"    model_config = ConfigDict(extra='forbid')\n"
        f"{body}\n"
    )


def _render_endpoint_file(
    spec: dict, path: str, method: str, op: dict, components: dict
) -> str:
    op_id = op.get("operationId") or f"{method}_{re.sub(r'[^A-Za-z0-9]+', '_', path).strip('_')}"
    cls = "".join(p.capitalize() for p in op_id.split("_"))

    sections: list[str] = []
    sections.append(
        "from __future__ import annotations\n\n"
        "from typing import Optional, Any, List\n"
        "from pydantic import BaseModel, ConfigDict, Field\n"
        "from ModelRegistry.spec import EndpointSpec\n"
    )

    has_request = "requestBody" in op
    if has_request:
        rb = op["requestBody"]["content"]["application/json"]["schema"]
        rb = _resolve_schema(spec, rb)
        sections.append(f"# --- request: {cls}Request ---\n")
        sections.append(_model_from_schema(spec, f"{cls}Request", rb))

    if op.get("parameters"):
        sections.append(f"# --- params: {cls}Params ---\n")
        for p in op["parameters"]:
            pass
        # Build a single Params model
        param_props: dict[str, Any] = {}
        required: list[str] = []
        for p in op["parameters"]:
            name = p["name"]
            ps = _resolve_schema(spec, p["schema"])
            param_props[name] = ps
            if p.get("required"):
                required.append(name)
        sections.append(_model_from_schema(spec, f"{cls}Params", {"type": "object", "properties": param_props, "required": required}))

    responses = op.get("responses", {})
    resp_models: dict[str, str] = {}
    for code, resp in responses.items():
        try:
            icode = int(code)
        except ValueError:
            continue
        if "content" not in resp:
            continue
        try:
            rs = resp["content"]["application/json"]["schema"]
        except KeyError:
            continue
        rs = _resolve_schema(spec, rs)
        name = f"{cls}Response{icode}"
        sections.append(f"# --- response: {name} ---\n")
        sections.append(_model_from_schema(spec, name, rs))
        resp_models[str(icode)] = name

    request_expr = f"{cls}Request" if has_request else "None"
    responses_expr = ", ".join(f"{c}: {n}" for c, n in resp_models.items()) or ""
    responses_dict = "{" + responses_expr + "}" if responses_expr else "{}"
    auth_required = bool(op.get("security"))

    spec_lines = [
        f"endpoint = EndpointSpec(",
        f"    method={json.dumps(method.upper())},",
        f"    path={json.dumps(path)},",
        f"    request={request_expr},",
        f"    responses={responses_dict},",
        f"    summary={json.dumps(op.get('summary', ''))},",
        f"    description={json.dumps(op.get('description', ''))},",
        f"    tags={json.dumps(op.get('tags', []))},",
        f"    auth_required={auth_required},",
        f")",
    ]
    sections.append("\n# --- EndpointSpec ---\n" + "\n".join(spec_lines) + "\n")
    return "\n".join(sections)


def _snake(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_").lower() or "endpoint"


def _validate_generated_file(path: Path) -> None:
    """Import the file in a fresh subprocess and run _assert_safe_model on every BaseModel."""
    check = (
        "import sys, importlib.util; "
        f"sys.path.insert(0, r'{path.parent.parent.parent.parent.as_posix()}'); "
        f"sys.path.insert(0, r'{path.parent.parent.as_posix()}'); "
        f"spec = importlib.util.spec_from_file_location('m', r'{path.as_posix()}'); "
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
        "from ModelRegistry.spec import _assert_safe_model; "
        "from pydantic import BaseModel; "
        "errors = []; "
        "[(_assert_safe_model(getattr(m, n), n) if isinstance(getattr(m, n), type) and issubclass(getattr(m, n), BaseModel) else None) "
        "for n in dir(m)]; "
    )
    res = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True)
    if res.returncode != 0:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"generated spec at {path} failed contract check: {res.stderr or res.stdout}")


def build_spec(
    openapi_path: Path,
    service: str,
    output_dir: Path,
    *,
    dry_run: bool = False,
) -> list[Path]:
    """Convert OpenAPI 3.0.x JSON to ModelRegistry Pydantic + EndpointSpec files.

    Returns the list of files written (or that would be written under dry_run).
    """
    raw = json.loads(openapi_path.read_text(encoding="utf-8"))
    if not raw.get("openapi", "").startswith("3.0"):
        raise ValueError(f"unsupported OpenAPI version: {raw.get('openapi')!r} (only 3.0.x supported)")

    # Resolve service -> dir name (mirror ModelRegistry/_aliases.py rules)
    import keyword
    if service.isidentifier() and not keyword.iskeyword(service):
        dir_name = service
    else:
        # Reuse _aliases if present
        try:
            from ModelRegistry._aliases import resolve_dir_name
            dir_name = resolve_dir_name(service)
        except Exception:
            dir_name = service.replace("-", "_")

    out_dir = output_dir / dir_name
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for path, methods in raw.get("paths", {}).items():
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put", "delete", "patch"}:
                continue
            op_id = op.get("operationId") or f"{method}_{path}"
            fname = _snake(op_id) + ".py"
            target = out_dir / fname
            content = _render_endpoint_file(raw, path, method, op, raw.get("components", {}))
            if dry_run:
                sys.stderr.write(f"[prism] would write {target}  ({len(content.splitlines())} lines)\n")
                written.append(target)
                continue
            target.write_text(content, encoding="utf-8")
            try:
                _validate_generated_file(target)
            except RuntimeError:
                raise
            written.append(target)

    if not dry_run and not written:
        raise ValueError(f"OpenAPI 文件 {openapi_path} 未发现任何 operation")

    return written
```

- [ ] **Step 5: Run the tests; verify they pass**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/test_spec_builder.py -v
```

Expected: 5 passed.

- [ ] **Step 6: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/spec_builder.py prism_core/tests/test_spec_builder.py tests/fixtures/openapi_sample.json
git commit -m "feat(spec_builder): OpenAPI 3.0.x -> ModelRegistry endpoint files + tests"
```

---

## Phase 4: Web App Skeleton

### Task 9: Implement `prism_core/web/app.py` (FastAPI factory)

**Files:**
- Create: `prism_core/web/app.py`
- Test: `prism_core/tests/integration/test_configure_endpoints.py`

- [ ] **Step 1: Write the failing integration test**

Create `prism_core/tests/integration/test_configure_endpoints.py`:

```python
"""Integration tests for the configurator FastAPI app."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from prism_core.web.app import create_app
from prism_core import paths


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    monkeypatch.setattr(paths, "PRISM_ROOT", tmp_path)
    app = create_app(root=tmp_path)
    return TestClient(app)


def test_get_configure_returns_html(client: TestClient) -> None:
    r = client.get("/configure")
    assert r.status_code == 200
    assert "<html" in r.text.lower()


def test_get_draft_missing_session_returns_empty(client: TestClient) -> None:
    r = client.get("/api/draft/s1")
    assert r.status_code == 200
    assert r.json()["kind"] == "scenario"


def test_put_draft_persists(client: TestClient) -> None:
    draft = {
        "kind": "scenario",
        "scenarioId": "sc_x",
        "meta": {"name": "x", "description": "d", "module": "m", "priority": 1, "author": "a", "owner": "o", "tags": [], "version": "1.0.0", "createTime": "2026-01-01T00:00:00", "expire": False, "requirementRef": []},
        "config": {"setup": [], "teardown": [], "services": {}, "users": {}, "timePolicy": {"kind": "record"}, "retry": None},
        "resource": {},
        "steps": [],
        "_ui": {"activeTab": 0, "expandedSteps": [], "activeSubTabs": {}},
    }
    r = client.put("/api/draft/s2", json=draft)
    assert r.status_code == 200
    # Re-fetch
    r2 = client.get("/api/draft/s2")
    assert r2.json()["meta"]["name"] == "x"


def test_put_invalid_draft_returns_422(client: TestClient) -> None:
    bad = {"kind": "scenario", "meta": {}, "config": {}, "resource": {}, "steps": []}  # missing required fields
    r = client.put("/api/draft/s3", json=bad)
    assert r.status_code == 422


def test_export_draft_writes_yaml(client: TestClient) -> None:
    draft = {
        "kind": "scenario",
        "scenarioId": "sc_exp",
        "meta": {"name": "x", "description": "d", "module": "m", "priority": 1, "author": "a", "owner": "o", "tags": [], "version": "1.0.0", "createTime": "2026-01-01T00:00:00", "expire": False, "requirementRef": []},
        "config": {"setup": [], "teardown": [], "services": {}, "users": {}, "timePolicy": {"kind": "record"}, "retry": None},
        "resource": {},
        "steps": [],
    }
    client.put("/api/draft/s4", json=draft)
    r = client.post("/api/draft/s4/export")
    assert r.status_code == 200
    body = r.json()
    assert body["path"].endswith("scenario.yaml")
    yaml_path = Path(body["path"])
    assert yaml_path.exists()


def test_list_sessions_empty(client: TestClient) -> None:
    r = client.get("/api/sessions")
    assert r.status_code == 200
    assert r.json() == []


def test_strategy_schema_returns_json_schema(client: TestClient) -> None:
    r = client.get("/api/strategy-schema/extract")
    assert r.status_code == 200
    body = r.json()
    assert "properties" in body


def test_strategy_schema_invalid_kind_returns_400(client: TestClient) -> None:
    r = client.get("/api/strategy-schema/banana")
    assert r.status_code == 400
```

- [ ] **Step 2: Run the tests; verify they fail**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/integration/test_configure_endpoints.py -v
```

Expected: `ModuleNotFoundError: No module named 'prism_core.web.app'`.

- [ ] **Step 3: Implement `prism_core/web/app.py`**

```python
"""FastAPI app factory for the GIMBAL Scenario Configurator.

Endpoints:
  GET  /configure                       -> SPA index.html
  GET  /api/draft/{session_id}          -> current draft (auto-creates empty)
  PUT  /api/draft/{session_id}          -> persist draft (validates Scenario)
  POST /api/draft/{session_id}/export   -> strip _ui, write YAML, return path
  POST /api/draft/{session_id}/import-capture -> re-run build_scenario, merge|replace
  GET  /api/sessions                    -> list all sessions
  GET  /api/strategy-schema/{kind}      -> model_json_schema() for Extract/Assign/Assertion
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from schema.scenario import Scenario
from schema.strategy import Extract, Assign, Assertion

from .. import draft as draft_module
from .. import paths
from .. import scenario_builder as builder
from ..convert import load_rules

STATIC_DIR = Path(__file__).parent / "static"

_STRATEGY_MAP: dict[str, type] = {"extract": Extract, "assign": Assign, "assertion": Assertion}


def _redact_passwords(payload: dict[str, Any]) -> dict[str, Any]:
    """Replace users.<u>.password with '<REDACTED>' unless caller opted in."""
    users = (payload.get("config") or {}).get("users") or {}
    for u, sess in users.items():
        if isinstance(sess, dict) and sess.get("password"):
            sess["password"] = "<REDACTED>"
    return payload


def create_app(root: Path | None = None) -> FastAPI:
    if root is not None:
        paths.PRISM_ROOT = root

    app = FastAPI(title="GIMBAL Scenario Configurator")
    app.state.root = paths.PRISM_ROOT

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/configure")
    async def configure_page() -> FileResponse:
        idx = STATIC_DIR / "index.html"
        if not idx.exists():
            return JSONResponse({"error": "SPA not built yet"}, status_code=500)
        return FileResponse(idx)

    @app.get("/api/draft/{session_id}")
    async def get_draft(session_id: str) -> dict:
        return draft_module.load_or_default(session_id)

    @app.put("/api/draft/{session_id}")
    async def put_draft(session_id: str, request: Request) -> JSONResponse:
        body = await request.json()
        # Strip _ui before validation
        payload = draft_module.strip_ui(body)
        try:
            Scenario(**payload)
        except ValidationError as e:
            return JSONResponse(
                {"errors": [{"field": ".".join(str(x) for x in err["loc"]), "msg": err["msg"]} for err in e.errors()]},
                status_code=422,
            )
        sdir = paths.session_dir(session_id)
        # Preserve _ui from incoming body
        body["_ui"] = body.get("_ui", {"activeTab": 0, "expandedSteps": [], "activeSubTabs": {}})
        draft_module.save_atomic(sdir, body)
        return JSONResponse({"ok": True})

    @app.post("/api/draft/{session_id}/export")
    async def export_draft(session_id: str, request: Request) -> dict:
        body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
        include_passwords = bool(body.get("include_passwords", False))
        draft_obj = draft_module.load_or_default(session_id)
        payload = draft_module.strip_ui(draft_obj)
        if not include_passwords:
            payload = _redact_passwords(payload)
        scenario = Scenario(**payload)
        sdir = paths.session_dir(session_id)
        out = sdir / "scenario.yaml"
        out.write_text(
            yaml.safe_dump(scenario.model_dump(mode="json", exclude_none=True), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        return {"path": str(out)}

    @app.post("/api/draft/{session_id}/import-capture")
    async def import_capture(session_id: str, request: Request) -> dict:
        body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
        mode = body.get("mode", "merge")
        sdir = paths.session_dir(session_id)
        existing = draft_module.load_or_default(session_id)
        try:
            scenario, draft_obj = builder.build_scenario(
                sdir, load_rules(None), prompt=lambda _: False, no_prompt=True,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"build_scenario failed: {e}")
        if mode == "replace":
            merged = draft_obj
        else:
            # Merge: keep existing meta; replace steps; union services/users
            merged = existing
            merged["steps"] = draft_obj["steps"]
            merged.setdefault("config", {})
            merged["config"].setdefault("services", {})
            merged["config"].setdefault("users", {})
            merged["config"]["services"].update(draft_obj["config"]["services"])
            merged["config"]["users"].update(draft_obj["config"]["users"])
        draft_module.save_atomic(sdir, merged)
        return {"ok": True, "steps": len(merged["steps"])}

    @app.get("/api/sessions")
    async def list_sessions() -> list[dict]:
        return [
            {"session_id": s.session_id, "count": s.count, "path": str(s.path)}
            for s in paths.list_sessions()
        ]

    @app.get("/api/strategy-schema/{kind}")
    async def strategy_schema(kind: str) -> dict:
        cls = _STRATEGY_MAP.get(kind)
        if cls is None:
            raise HTTPException(status_code=400, detail=f"unknown strategy kind: {kind}")
        return cls.model_json_schema()

    return app
```

- [ ] **Step 4: Run the tests; verify they pass**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/integration/test_configure_endpoints.py -v
```

Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/web/app.py prism_core/tests/integration/test_configure_endpoints.py
git commit -m "feat(web): FastAPI factory with all endpoints + integration tests"
```

---

### Task 10: Implement `prism_configure/__main__.py`

**Files:**
- Create: `prism_configure/__main__.py`

- [ ] **Step 1: Implement the web server entrypoint**

```python
"""prism-configure web server entrypoint.

Usage:
    prism-configure --session my_session --port 7890
    prism-configure --capture  # also spawns mitmdump
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser(prog="prism-configure", description="GIMBAL Scenario Configurator web server")
    p.add_argument("--session", "-s", default=None, help="Open directly to this session")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7890)
    p.add_argument("--root", default=os.getcwd(), help="cwd containing .prism/")
    p.add_argument("--capture", action="store_true", help="Also spawn mitmdump in the same process")
    args = p.parse_args()

    # Adopt the root
    root = Path(args.root).resolve()
    os.environ["PRISM_ROOT"] = str(root / ".prism")

    # Optionally launch capture
    capture_proc: subprocess.Popen | None = None
    if args.capture:
        if not args.session:
            p.error("--capture requires --session")
        from prism_core import paths
        sdir = paths.session_dir(args.session)
        out = sdir / "captures.ndjson"
        capture_proc = subprocess.Popen(
            ["mitmdump", "-s", str(Path(__file__).resolve().parents[1] / "prism_core" / "capture.py"),
             "-p", "8080", "--set", f"prism_filter=/api/", "--set", f"prism_out={out}", "-q"]
        )

    # Start uvicorn
    try:
        import uvicorn
        from prism_core.web.app import create_app
        app = create_app(root=root)
        url = f"http://{args.host}:{args.port}/configure"
        if args.session:
            url += f"?session={args.session}"
        print(f"[prism-configure] open: {url}", flush=True)
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    finally:
        if capture_proc is not None:
            capture_proc.terminate()
            try:
                capture_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                capture_proc.kill()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify the entrypoint loads**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism_configure --help
```

Expected: argparse help text.

- [ ] **Step 3: Smoke-test the server (manual)**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism_configure --port 7890 &
SERVER_PID=$!
sleep 2
curl -s http://127.0.0.1:7890/api/sessions
kill $SERVER_PID 2>/dev/null
```

Expected: `[]` (empty list, since `.prism/` is empty).

- [ ] **Step 4: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_configure/__main__.py
git commit -m "feat(web): prism-configure entrypoint with --capture opt-in"
```

---

## Phase 5: Configurator UI

### Task 11: Build the SPA skeleton (HTML + CSS variables)

**Files:**
- Create: `prism_core/web/static/index.html`
- Create: `prism_core/web/static/styles.css`

- [ ] **Step 1: Create the index.html shell**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>GIMBAL Scenario Configurator</title>
<link rel="stylesheet" href="/static/styles.css">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/3.0.0/tabler-icons.min.css">
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="status">
      <span class="dot" id="status-dot"></span>
      <span class="label" id="status-label">prism: idle</span>
    </div>
    <div class="session-picker">
      <label>Session</label>
      <select id="session-select"></select>
      <button id="new-session" class="btn">+ new</button>
    </div>
    <div class="actions">
      <button id="export-btn" class="btn primary">导出 YAML</button>
    </div>
  </header>
  <nav class="tabrow" id="tabrow">
    <button class="tab active" data-idx="0"><span class="ti ti-info-circle"></span>01 元信息</button>
    <button class="tab" data-idx="1"><span class="ti ti-settings-2"></span>02 配置</button>
    <button class="tab" data-idx="2"><span class="ti ti-box"></span>03 资源</button>
    <button class="tab" data-idx="3"><span class="ti ti-list-check"></span>04 Steps</button>
  </nav>
  <main class="cardstack" id="cardstack">
    <section class="page active" data-idx="0">
      <header class="cardhead"><span class="eyebrow">01 / meta</span><span class="cicon"><i class="ti ti-info-circle"></i></span><h2>元信息</h2></header>
      <div class="cardbody" id="page-meta"></div>
    </section>
    <section class="page behind-1" data-idx="1">
      <header class="cardhead"><span class="eyebrow">02 / config</span><span class="cicon"><i class="ti ti-settings-2"></i></span><h2>配置</h2></header>
      <div class="cardbody" id="page-config"></div>
    </section>
    <section class="page behind-2" data-idx="2">
      <header class="cardhead"><span class="eyebrow">03 / resource</span><span class="cicon"><i class="ti ti-box"></i></span><h2>资源</h2></header>
      <div class="cardbody" id="page-resource"></div>
    </section>
    <section class="page behind-3" data-idx="3">
      <header class="cardhead"><span class="eyebrow">04 / steps</span><span class="cicon"><i class="ti ti-list-check"></i></span><h2>Steps</h2></header>
      <div class="cardbody" id="page-steps"></div>
    </section>
  </main>
</div>
<script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Create the CSS (matching the design doc)**

```css
/* === design-doc variables === */
:root {
  --color-background-primary: #ffffff;
  --color-background-secondary: #f5f3ee;
  --color-text-primary: #1a1a1a;
  --color-text-secondary: #4a4a4a;
  --color-text-tertiary: #888888;
  --color-border-tertiary: #e1dfd7;
  --color-border-secondary: #c4b5fd;
  --font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace;
  --r-card: 13px;
  --r-tab: 8px 8px 0 0;
  --r-input: 7px;
  --r-auth: 9px;
  --r-icon: 8px;
}

* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; color: var(--color-text-primary); background: #fafaf7; }

.app { max-width: 720px; margin: 24px auto; }

/* === topbar === */
.topbar { display: flex; align-items: center; gap: 16px; padding: 8px 12px; }
.status { display: flex; align-items: center; gap: 6px; }
.status .dot { width: 8px; height: 8px; border-radius: 50%; background: #e24b4a; }
.status.is-captured .dot { background: #22c55e; }
.session-picker { display: flex; align-items: center; gap: 6px; }
.session-picker select { padding: 4px 8px; border-radius: var(--r-input); border: 0.5px solid var(--color-border-tertiary); }
.actions { margin-left: auto; }

/* === buttons === */
.btn { padding: 6px 12px; border-radius: var(--r-input); border: 0.5px solid var(--color-border-tertiary); background: var(--color-background-primary); cursor: pointer; }
.btn:hover { border-color: var(--color-border-secondary); }
.btn.primary { background: #4338ca; color: #fff; border-color: #4338ca; }
.btn.primary:hover { background: #3730a3; }

/* === tab row === */
.tabrow { display: flex; align-items: flex-end; gap: 4px; height: 34px; padding: 0 4px; }
.tab { border: 0.5px solid var(--color-border-tertiary); border-bottom: none; border-radius: var(--r-tab); padding: 6px 14px; height: 26px; background: var(--color-background-secondary); cursor: pointer; filter: brightness(0.92); display: flex; align-items: center; gap: 4px; font-size: 13px; }
.tab.active { height: 34px; filter: brightness(1); border-color: var(--color-border-secondary); background: var(--color-background-primary); border-bottom: 1px solid var(--color-background-primary); }
.tab:hover { filter: brightness(0.97); }
.tab .ti { font-size: 14px; }

/* === card stack === */
.cardstack { position: relative; height: 520px; }
.page { position: absolute; inset: 0; background: var(--color-background-primary); border: 0.5px solid var(--color-border-tertiary); border-radius: var(--r-card); padding: 26px; overflow-y: auto; box-shadow: 0 12px 12px rgba(0,0,0,0.05); }
.page.behind-1 { z-index: 9; background: #f5f3ee; transform: translateY(4px) scaleX(0.993); pointer-events: none; }
.page.behind-2 { z-index: 8; background: #ebe9e2; transform: translateY(8px) scaleX(0.986); pointer-events: none; }
.page.behind-3 { z-index: 7; background: #e1dfd7; transform: translateY(12px) scaleX(0.979); pointer-events: none; }
.page.active { z-index: 10; }
.page { transition: transform 0.25s cubic-bezier(0.4, 0, 0.2, 1), background 0.25s; }
.page:not(.active) { pointer-events: none; }

.cardhead { padding: 0 0 18px 0; border-bottom: 0.5px solid var(--color-border-tertiary); display: flex; align-items: center; gap: 10px; }
.cardhead .eyebrow { font-size: 10px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--color-text-tertiary); }
.cardhead .cicon { width: 30px; height: 30px; border-radius: var(--r-icon); background: #ede9fe; color: #5b21b6; display: flex; align-items: center; justify-content: center; }
.cardhead h2 { font-size: 17px; font-weight: 500; margin: 0; }

.cardbody { padding: 14px 0 0 0; }

/* === field rows === */
.field { display: grid; grid-template-columns: 118px 1fr; align-items: center; padding: 6px 0; border-bottom: 0.5px solid var(--color-border-tertiary); }
.field:last-child { border-bottom: none; }
.field label { font-size: 12px; color: var(--color-text-secondary); }
.field .hint { grid-column: 2; font-size: 10px; font-family: var(--font-mono); color: var(--color-text-tertiary); }
.field .required { color: #e24b4a; font-size: 10px; margin-left: 4px; }

/* === inputs === */
.fin { padding: 6px 9px; border-radius: var(--r-input); border: 0.5px solid var(--color-border-tertiary); background: var(--color-background-primary); font: inherit; width: 100%; }
.fin:focus { outline: none; border-color: #818cf8; }
.fin.mono { font-family: var(--font-mono); font-size: 12px; }
.fin.fta { resize: vertical; min-height: 52px; line-height: 1.5; }

.tog { width: 30px; height: 17px; border-radius: 9px; background: #d1d5db; position: relative; cursor: pointer; transition: background 0.2s; }
.tog::after { content: ""; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: white; transition: left 0.2s; }
.tog.on { background: #4338ca; }
.tog.on::after { left: 15px; }

/* === tags pill === */
.tags-wrap { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.tag-pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; background: #ede9fe; color: #5b21b6; font-size: 12px; }
.tag-pill button { background: none; border: none; color: inherit; cursor: pointer; padding: 0; }

/* === step cards === */
.step-card { background: rgba(255, 255, 255, 0.55); backdrop-filter: blur(3px); border-radius: var(--r-auth); border: 0.5px solid var(--color-border-tertiary); margin-bottom: 7px; }
.step-card .shdr { display: flex; align-items: center; gap: 8px; padding: 8px 10px; cursor: pointer; }
.method-pill { padding: 2px 6px; border-radius: 4px; font-family: var(--font-mono); font-size: 11px; font-weight: 600; }
.method-pill.GET { background: #f0fdf4; color: #166534; border: 0.5px solid #bbf7d0; }
.method-pill.POST { background: #f5f3ff; color: #4c1d95; border: 0.5px solid #ddd6fe; }
.method-pill.PUT { background: #fef9c3; color: #854d0e; border: 0.5px solid #fde68a; }
.method-pill.DELETE { background: #fff1f2; color: #881337; border: 0.5px solid #fecdd3; }
.method-pill.PATCH { background: #eef2ff; color: #3730a3; border: 0.5px solid #c7d2fe; }
.path-text { font-family: var(--font-mono); font-size: 12px; color: var(--color-text-secondary); flex: 1; }

.strategy-item { background: rgba(255,255,255,0.4); border: 0.5px solid var(--color-border-tertiary); border-radius: 6px; padding: 4px 8px; margin: 4px 0; font-size: 12px; }
.strategy-item .type-tag { background: #eef2ff; color: #4338ca; border: 0.5px solid #c7d2fe; padding: 2px 6px; border-radius: 4px; font-family: var(--font-mono); font-size: 11px; }
.strategy-item .summary { font-family: var(--font-mono); color: var(--color-text-secondary); flex: 1; margin-left: 8px; }
.strategy-item .help-btn { background: none; border: none; cursor: pointer; color: var(--color-text-tertiary); }
.strategy-item .help-block { display: none; margin-top: 6px; padding: 6px; background: #f5f3ff; border-radius: 4px; font-size: 11px; }
.strategy-item.expanded .help-block { display: block; }
```

- [ ] **Step 3: Verify the static dir exists and HTML loads via FastAPI**

Re-run the integration test from Task 9 (`test_get_configure_returns_html`) — should still pass.

- [ ] **Step 4: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/web/static/index.html prism_core/web/static/styles.css
git commit -m "feat(web): SPA shell with 4-tab notebook CSS matching design doc"
```

---

### Task 12: Implement `prism_core/web/static/app.js` (state + tab switching + Meta/Config/Resource/Steps renderers)

**Files:**
- Create: `prism_core/web/static/app.js`

- [ ] **Step 1: Implement the full SPA client**

```javascript
// app.js — vanilla-JS SPA for the GIMBAL Scenario Configurator.
// Talks to the FastAPI endpoints declared in prism_core/web/app.py.

const state = {
  sessionId: null,
  draft: null,
  saveTimer: null,
};

// --- helpers ---
async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${path} -> ${res.status}: ${text}`);
  }
  return res.json();
}

function $(sel, root = document) { return root.querySelector(sel); }
function $$(sel, root = document) { return [...root.querySelectorAll(sel)]; }

function el(tag, attrs = {}, children = []) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k === "onclick") e.onclick = v;
    else if (k === "value") e.value = v;
    else if (k.startsWith("data-")) e.setAttribute(k, v);
    else e[k] = v;
  }
  for (const c of (Array.isArray(children) ? children : [children])) {
    if (c == null) continue;
    e.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return e;
}

function scheduleSave() {
  if (state.saveTimer) clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveDraft, 500);
}

async function saveDraft() {
  try {
    await api(`/api/draft/${state.sessionId}`, { method: "PUT", body: JSON.stringify(state.draft) });
    setStatus("captured");
  } catch (e) {
    setStatus("error", e.message);
  }
}

function setStatus(kind, label) {
  const dot = $("#status-dot");
  const text = $("#status-label");
  text.textContent = label || (kind === "captured" ? "prism: 已保存" : "prism: idle");
  if (kind === "captured") $(".status").classList.add("is-captured");
  else $(".status").classList.remove("is-captured");
}

// --- tab switching ---
function switchTo(idx) {
  $$(".tab").forEach((t, i) => t.classList.toggle("active", i === idx));
  $$(".page").forEach((p, i) => {
    p.classList.remove("active", "behind-1", "behind-2", "behind-3");
    if (i === idx) p.classList.add("active");
    else if (i < idx) p.classList.add(`behind-${idx - i}`);
  });
  state.draft._ui.activeTab = idx;
  scheduleSave();
}

// --- meta page ---
function renderMeta() {
  const root = $("#page-meta");
  root.innerHTML = "";
  const m = state.draft.meta;
  const fields = [
    ["name", "名称", "text", true],
    ["description", "描述", "textarea", false],
    ["module", "模块", "text", true],
    ["priority", "优先级", "number", true],
    ["author", "作者", "text", true],
    ["owner", "owner", "text", true],
    ["tags", "标签", "tags", false],
    ["version", "版本", "text", true],
    ["expire", "过期", "toggle", false],
    ["requirementRef", "需求关联", "text", false],
  ];
  for (const [key, label, kind, required] of fields) {
    const f = el("div", { class: "field" }, [
      el("label", {}, [label, required ? el("span", { class: "required" }, ["*"]) : null]),
    ]);
    if (kind === "textarea") {
      const ta = el("textarea", { class: "fin fta mono", value: m[key] || "" });
      ta.oninput = () => { m[key] = ta.value; scheduleSave(); };
      f.appendChild(ta);
    } else if (kind === "number") {
      const inp = el("input", { class: "fin mono", type: "number", value: m[key] || 1 });
      inp.oninput = () => { m[key] = parseInt(inp.value || "1", 10); scheduleSave(); };
      f.appendChild(inp);
    } else if (kind === "toggle") {
      const tog = el("div", { class: "tog" + (m[key] ? " on" : "") });
      tog.onclick = () => { tog.classList.toggle("on"); m[key] = tog.classList.contains("on"); scheduleSave(); };
      f.appendChild(tog);
    } else if (kind === "tags") {
      const wrap = el("div", { class: "tags-wrap" });
      function renderTags() {
        wrap.innerHTML = "";
        (m[key] || []).forEach((t, i) => {
          wrap.appendChild(el("span", { class: "tag-pill" }, [t,
            el("button", { onclick: (e) => { e.stopPropagation(); m[key].splice(i, 1); renderTags(); scheduleSave(); } }, ["×"])]));
        });
        const input = el("input", { class: "fin", placeholder: "+ tag", style: "width: 90px;" });
        input.onkeydown = (e) => {
          if (e.key === "Enter" || e.key === ",") {
            e.preventDefault();
            const v = input.value.trim();
            if (v) {
              if (!m[key]) m[key] = [];
              m[key].push(v);
              input.value = "";
              renderTags();
              scheduleSave();
            }
          }
        };
        input.onclick = (e) => e.stopPropagation();
        wrap.appendChild(input);
      }
      renderTags();
      f.appendChild(wrap);
    } else {
      const inp = el("input", { class: "fin mono", value: m[key] || "" });
      inp.oninput = () => { m[key] = inp.value; scheduleSave(); };
      f.appendChild(inp);
    }
    root.appendChild(f);
  }
}

// --- config page ---
function renderConfig() {
  const root = $("#page-config");
  root.innerHTML = "";
  const c = state.draft.config;

  // Services
  const sf = el("div", { class: "field" }, [el("label", {}, ["Services"])]);
  const sw = el("div", { class: "auth-blk" });
  function renderServices() {
    sw.innerHTML = "";
    Object.entries(c.services || {}).forEach(([alias, url]) => {
      const row = el("div", { class: "field" }, [
        el("label", {}, [alias]),
        el("input", { class: "fin mono", value: url, oninput: (e) => { c.services[alias] = e.target.value; scheduleSave(); } }),
        el("button", { class: "btn", onclick: () => { delete c.services[alias]; renderServices(); scheduleSave(); } }, ["×"]),
      ]);
      sw.appendChild(row);
    });
    const addBtn = el("button", { class: "btn", onclick: () => { const k = "svc_" + Date.now(); c.services[k] = "http://"; renderServices(); scheduleSave(); } }, ["+ add"]);
    sw.appendChild(addBtn);
  }
  renderServices();
  sf.appendChild(sw);
  root.appendChild(sf);

  // Users
  const uf = el("div", { class: "field" }, [el("label", {}, ["Users"])]);
  const uw = el("div");
  function renderUsers() {
    uw.innerHTML = "";
    Object.entries(c.users || {}).forEach(([tag, sess]) => {
      const blk = el("div", { class: "auth-blk", style: "padding: 8px; margin: 4px 0; border: 0.5px solid var(--color-border-tertiary); border-radius: var(--r-auth);" });
      blk.appendChild(el("div", { class: "field" }, [
        el("label", {}, ["tag"]), el("input", { class: "fin mono", value: tag, disabled: true }),
      ]));
      ["url", "username"].forEach(k => {
        blk.appendChild(el("div", { class: "field" }, [
          el("label", {}, [k]),
          el("input", { class: "fin mono", value: sess[k] || "", oninput: (e) => { sess[k] = e.target.value; scheduleSave(); } }),
        ]));
      });
      blk.appendChild(el("div", { class: "field" }, [
        el("label", {}, ["password"]),
        el("input", { class: "fin mono", type: "password", value: sess.password || "", oninput: (e) => { sess.password = e.target.value; scheduleSave(); } }),
      ]));
      blk.appendChild(el("div", { class: "field" }, [
        el("label", {}, ["expires_in"]),
        el("input", { class: "fin mono", type: "number", value: sess.expires_in || "", oninput: (e) => { sess.expires_in = parseInt(e.target.value || "0", 10); scheduleSave(); } }),
      ]));
      blk.appendChild(el("div", { class: "field" }, [
        el("label", {}, ["token_type"]),
        el("input", { class: "fin mono", value: sess.token_type || "Bearer", oninput: (e) => { sess.token_type = e.target.value; scheduleSave(); } }),
      ]));
      blk.appendChild(el("button", { class: "btn", onclick: () => { delete c.users[tag]; renderUsers(); scheduleSave(); } }, ["× delete"]));
      uw.appendChild(blk);
    });
    uw.appendChild(el("button", { class: "btn", onclick: () => { const k = "user_" + Date.now(); c.users[k] = { url: "", username: "", password: "", token_type: "Bearer" }; renderUsers(); scheduleSave(); } }, ["+ add user"]));
  }
  renderUsers();
  uf.appendChild(uw);
  root.appendChild(uf);

  // timePolicy
  const tpf = el("div", { class: "field" }, [el("label", {}, ["timePolicy"])]);
  const tpSel = el("select", { class: "fin", onchange: (e) => { c.timePolicy = { kind: e.target.value }; scheduleSave(); } });
  ["record", "timeout"].forEach(k => {
    const opt = el("option", { value: k }, [k]);
    if ((c.timePolicy || {}).kind === k) opt.selected = true;
    tpSel.appendChild(opt);
  });
  tpf.appendChild(tpSel);
  root.appendChild(tpf);

  // retry
  const rf = el("div", { class: "field" }, [el("label", {}, ["retry"])]);
  const tog = el("div", { class: "tog" + (c.retry ? " on" : "") });
  tog.onclick = () => {
    tog.classList.toggle("on");
    c.retry = tog.classList.contains("on") ? { kind: "retry_policy", maxAttempts: 1, backoffSeconds: 20, retryOn: [] } : null;
    scheduleSave();
  };
  rf.appendChild(tog);
  root.appendChild(rf);
}

// --- resource page ---
function renderResource() {
  const root = $("#page-resource");
  root.innerHTML = "";
  if (!Object.keys(state.draft.resource || {}).length) {
    root.appendChild(el("div", { style: "color: var(--color-text-tertiary); font-size: 12px;" }, [
      "prism 当前未检测到预配置资源,手动添加。"
    ]));
  }
  // Plus 4 type cards: Fixture / Mock / File / Env
  const types = [
    ["ti-database", "Fixture / DB 准备"],
    ["ti-api", "Mock 接口"],
    ["ti-file-upload", "文件资产"],
    ["ti-variable", "环境变量"],
  ];
  const grid = el("div", { style: "display: grid; grid-template-columns: 1fr 1fr; gap: 8px;" });
  types.forEach(([icon, name]) => {
    grid.appendChild(el("button", { class: "btn", style: "padding: 12px; text-align: left;", onclick: () => {
      const key = name.split(" ")[0].toLowerCase() + "_" + Date.now();
      state.draft.resource[key] = { name: key, kind: "file", path: "" };
      scheduleSave();
      renderResource();
    } }, [el("span", { class: "ti " + icon, style: "margin-right: 6px;" }), name]));
  });
  root.appendChild(grid);
  // Existing resources
  for (const [k, r] of Object.entries(state.draft.resource || {})) {
    root.appendChild(el("div", { class: "field" }, [
      el("label", {}, [k]),
      el("input", { class: "fin mono", value: r.path || "", oninput: (e) => { r.path = e.target.value; scheduleSave(); } }),
    ]));
  }
}

// --- steps page ---
function renderSteps() {
  const root = $("#page-steps");
  root.innerHTML = "";
  state.draft.steps.forEach((step, idx) => {
    const card = el("div", { class: "step-card" });
    const shdr = el("div", { class: "shdr" });
    const method = (step.api && step.api.method) || "GET";
    shdr.appendChild(el("span", { class: "method-pill " + method }, [method]));
    shdr.appendChild(el("span", { class: "path-text" }, [step.api && step.api.path || "/"]));
    shdr.onclick = () => {
      state.draft._ui.expandedSteps[idx] = !state.draft._ui.expandedSteps[idx];
      card.classList.toggle("open", state.draft._ui.expandedSteps[idx]);
      body.style.display = state.draft._ui.expandedSteps[idx] ? "block" : "none";
      scheduleSave();
    };
    card.appendChild(shdr);
    const body = el("div", { style: "display:" + (state.draft._ui.expandedSteps[idx] ? "block" : "none") + "; padding: 8px 12px;" });

    // Strategy items
    (step.strategy || []).forEach((s, si) => {
      const it = el("div", { class: "strategy-item" });
      it.appendChild(el("span", { class: "type-tag" }, [s.kind]));
      it.appendChild(el("span", { class: "summary" }, [JSON.stringify({ target: s.target, expression: s.expression, expected: s.expected }).slice(0, 80)]));
      const help = el("button", { class: "help-btn", onclick: (e) => { e.stopPropagation(); it.classList.toggle("expanded"); } }, ["(?)"]);
      it.appendChild(help);
      const helpBlock = el("div", { class: "help-block" });
      it.appendChild(helpBlock);
      // Lazy-load the schema
      help.addEventListener("click", async () => {
        if (helpBlock.dataset.loaded) return;
        const schema = await api(`/api/strategy-schema/${s.kind}`);
        helpBlock.innerHTML = "<strong>" + s.kind + "</strong><br>" +
          Object.entries(schema.properties || {}).map(([k, v]) => `<div><b>${k}</b>: ${v.description || v.type || ""}</div>`).join("");
        helpBlock.dataset.loaded = "1";
      });
      body.appendChild(it);
    });
    card.appendChild(body);
    root.appendChild(card);
  });
  root.appendChild(el("button", { class: "btn", onclick: () => {
    state.draft.steps.push({ kind: "step", api: { kind: "api", service: "", method: "GET", path: "/", headers: {}, timeout: 30 }, request: { kind: "request", body: {} }, strategy: [] });
    state.draft._ui.expandedSteps.push(true);
    scheduleSave();
    renderSteps();
  } }, ["+ add step"]));
}

// --- bootstrap ---
async function loadSessions() {
  const sessions = await api("/api/sessions");
  const sel = $("#session-select");
  sel.innerHTML = "";
  sessions.forEach(s => {
    const opt = el("option", { value: s.session_id }, [`${s.session_id}  (${s.count} captures)`]);
    sel.appendChild(opt);
  });
  // If a ?session=... is in the URL, prefer it
  const params = new URLSearchParams(location.search);
  const wanted = params.get("session");
  if (wanted) {
    state.sessionId = wanted;
    sel.value = wanted;
  } else if (sessions.length > 0) {
    state.sessionId = sessions[0].session_id;
    sel.value = state.sessionId;
  } else {
    state.sessionId = "default";
    sel.appendChild(el("option", { value: "default" }, ["default (new)"]));
    sel.value = "default";
  }
  sel.onchange = () => { state.sessionId = sel.value; reload(); };
  await reload();
}

async function reload() {
  state.draft = await api(`/api/draft/${state.sessionId}`);
  renderMeta();
  renderConfig();
  renderResource();
  renderSteps();
  setStatus("captured");
}

document.addEventListener("DOMContentLoaded", () => {
  $$(".tab").forEach(t => {
    t.onclick = (e) => { e.stopPropagation(); switchTo(parseInt(t.dataset.idx, 10)); };
  });
  $("#new-session").onclick = async () => {
    const id = "s_" + Date.now();
    state.sessionId = id;
    await reload();
    await loadSessions();
  };
  $("#export-btn").onclick = async () => {
    try {
      const r = await api(`/api/draft/${state.sessionId}/export`, { method: "POST", body: "{}" });
      alert("导出成功: " + r.path);
    } catch (e) {
      alert("导出失败: " + e.message);
    }
  };
  loadSessions();
});
```

- [ ] **Step 2: Manually verify the page renders**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism_configure --port 7890 &
SERVER_PID=$!
sleep 2
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:7890/configure
echo
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:7890/static/app.js
echo
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:7890/static/styles.css
echo
kill $SERVER_PID 2>/dev/null
```

Expected: `200` three times.

- [ ] **Step 3: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add prism_core/web/static/app.js
git commit -m "feat(web): SPA state + tab switching + 4-page renderers"
```

---

## Phase 6: Final wiring & docs

### Task 13: Write the docs/prism.md usage README

**Files:**
- Create: `docs/prism.md`

- [ ] **Step 1: Create the README**

```markdown
# prism

Capture and convert GIMBAL test scenarios from local traffic. Two binaries:

- `prism` — CLI: capture, build-scenario, build-spec, run, sessions
- `prism-configure` — web server: 4-tab notebook UI for human-in-the-loop editing

## Quickstart

```bash
# 1. Start a capture session
prism capture -s my_session

# 2. Drive traffic through the proxy (point your browser at :8080, install mitmproxy CA)

# 3. Build a draft Scenario
prism build-scenario -s my_session

# 4. Open the configurator UI
prism-configure -s my_session

# 5. Click "导出 YAML" — scenario.yaml is written to .prism/my_session/

# 6. Hand off to GIMBAL
prism run -s my_session
```

## OpenAPI → ModelRegistry

```bash
prism build-spec -i openapi.json -s user-service
```

This generates `ModelRegistry/user_service/<endpoint>.py` files with Pydantic
BaseModels and `EndpointSpec` registrations.

## Session storage

All artifacts (captures, drafts, exports) live in `<cwd>/.prism/<session_id>/`:

```
.prism/
└── my_session/
    ├── manifest.json
    ├── captures.ndjson
    ├── draft.json
    └── scenario.yaml
```

Use `prism sessions list/rm/clean` to manage.

## Exit codes

- `0` success
- `1` generic failure
- `2` usage / input error
- `3` Pydantic validation error
- `130` SIGINT

## See also

- Design spec: `docs/superpowers/specs/2026-06-15-prism-tool-design.md`
- Schema reference: `schema/README.md`
- ModelRegistry reference: `ModelRegistry/`
```

- [ ] **Step 2: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add docs/prism.md
git commit -m "docs: add prism usage README"
```

---

### Task 14: Add the E2E smoke test

**Files:**
- Create: `tests/e2e/test_capture_build_run.py`

- [ ] **Step 1: Implement the E2E test**

```python
"""End-to-end smoke test: capture -> build-scenario -> build-spec (dry-run)."""
from __future__ import annotations

import http.server
import json
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def fake_server() -> int:
    """Spin up a tiny http.server on a random port that returns canned responses."""
    responses = {
        "/api/a": (200, {"a": 1}),
        "/api/b": (200, {"b": 2}),
        "/api/c": (200, {"c": 3}),
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path in responses:
                code, body = responses[self.path]
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):  # silence
            return

    with socketserver.TCPServer(("127.0.0.1", 0), Handler) as srv:
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        yield port
        srv.shutdown()


def test_build_scenario_produces_draft(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_server: int) -> None:
    monkeypatch.chdir(tmp_path)
    # Write a synthetic captures.ndjson (skip the actual mitmdump run)
    nd = tmp_path / ".prism" / "e2e_test" / "captures.ndjson"
    nd.parent.mkdir(parents=True)
    records = [
        {
            "ts": 1.0, "method": "GET", "scheme": "http", "host": f"127.0.0.1:{fake_server}", "port": fake_server,
            "path": "/api/a", "query": {}, "headers": {}, "body": "",
            "response": {"status": 200, "headers": {}, "body": json.dumps({"a": 1})},
        },
        {
            "ts": 2.0, "method": "GET", "scheme": "http", "host": f"127.0.0.1:{fake_server}", "port": fake_server,
            "path": "/api/b", "query": {}, "headers": {"Authorization": "Bearer T"}, "body": "",
            "response": {"status": 200, "headers": {}, "body": json.dumps({"b": 2})},
        },
        {
            "ts": 3.0, "method": "GET", "scheme": "http", "host": f"127.0.0.1:{fake_server}", "port": fake_server,
            "path": "/api/c", "query": {}, "headers": {"Authorization": "Bearer T"}, "body": "",
            "response": {"status": 200, "headers": {}, "body": json.dumps({"c": 3})},
        },
    ]
    with nd.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    # Now run build-scenario
    result = subprocess.run(
        [sys.executable, "-m", "prism", "build-scenario", "-s", "e2e_test", "--no-prompt"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode == 0, f"build-scenario failed: {result.stderr}"
    draft_path = tmp_path / ".prism" / "e2e_test" / "draft.json"
    assert draft_path.exists()
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    assert len(draft["steps"]) == 3
    for s in draft["steps"]:
        assert any(st.get("kind") == "assertion" for st in s["strategy"])


def test_build_spec_dry_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    openapi = REPO / "tests" / "fixtures" / "openapi_sample.json"
    assert openapi.exists()
    out_dir = tmp_path / "ModelRegistry"
    pre = set(out_dir.rglob("*")) if out_dir.exists() else set()
    result = subprocess.run(
        [sys.executable, "-m", "prism", "build-spec",
         "-i", str(openapi), "-s", "user_service",
         "--output-dir", str(out_dir), "--dry-run"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode == 0, f"build-spec failed: {result.stderr}\nstdout: {result.stdout}"
    post = set(out_dir.rglob("*")) if out_dir.exists() else set()
    assert pre == post
```

- [ ] **Step 2: Run the E2E test**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest tests/e2e/test_capture_build_run.py -v
```

Expected: 2 passed.

- [ ] **Step 3: Commit**

```bash
cd "D:\PR1SM\PR1SM"
git add tests/e2e/test_capture_build_run.py
git commit -m "test: add e2e smoke test (capture->build->dry-run-spec)"
```

---

### Task 15: Final verification — run the full test suite

**Files:**
- (no file changes)

- [ ] **Step 1: Run all unit + integration tests**

```bash
cd "D:\PR1SM\PR1SM"
python -m pytest prism_core/tests/ prism_core/tests/integration/ tests/e2e/ -v
```

Expected: all tests pass.

- [ ] **Step 2: Run the full CLI surface**

```bash
cd "D:\PR1SM\PR1SM"
python -m prism --help
python -m prism capture --help
python -m prism build-scenario --help
python -m prism build-spec --help
python -m prism run --help
python -m prism sessions --help
python -m prism_configure --help
```

Expected: every command shows its own help without errors.

- [ ] **Step 3: Commit (only if any incidental changes were made)**

```bash
cd "D:\PR1SM\PR1SM"
git status
# If anything is dirty, commit with a "chore:" prefix; otherwise skip.
```

---

## Summary

After all 15 tasks complete, the prism toolchain is fully functional:

- `prism capture` writes raw NDJSON captures
- `prism build-scenario` produces a Pydantic-validated `schema.scenario.Scenario` (or `draft.json`)
- `prism build-spec` produces `ModelRegistry/<svc>/<ep>.py` files for OpenAPI inputs
- `prism-configure` serves the 4-tab notebook UI for human-in-the-loop editing
- `prism run` hands off the exported YAML to GIMBAL
- 40+ unit tests, 8 integration tests, 2 E2E tests

Total expected commits: ~15.
