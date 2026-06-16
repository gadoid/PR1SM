# Prism Tool Design

**Status:** Draft
**Date:** 2026-06-15
**Author:** codfish
**Project:** PR1SM / GIMBAL

## 1. Background

`prism/` is the capture-and-convert companion to the GIMBAL test framework. Today it ships a working mitmproxy-based capture proxy (writes NDJSON) and a `convert` subcommand that turns that NDJSON into step-fragment dicts. It does **not** ship a Scenario-level builder, a web UI for human-in-the-loop editing, or a path for generating ModelRegistry endpoint contracts from external API descriptions.

This spec extends prism with the missing pieces to close the loop: capture → build → edit → run, plus a separate "build endpoint specs from OpenAPI" path for populating the ModelRegistry.

The single most important reference is the GIMBAL Scenario Configurator design doc (`GIMBAL Scenario配置器 功能设计文档.docx`) — it specifies a 4-tab "notebook-style" FastAPI UI (Meta / Config / Resource / Steps) that this design implements verbatim.

## 2. Goals & Non-Goals

### In scope

- A local proxy server for capturing API traffic (already exists; minor refactor for session path).
- A local FastAPI web server that hosts the 4-tab configurator UI.
- A `build-scenario` command that turns captures + draft hints into a Pydantic-validated `schema.scenario.Scenario` (or ScenarioDraft).
- A `build-spec` command that turns an OpenAPI 3.0.x JSON into ModelRegistry Pydantic BaseModels + `EndpointSpec` registrations.
- A CLI surface (`prism` binary) and a separate web binary (`prism-configure`), sharing a `prism_core` library.
- A `--capture` flag on `prism-configure` to optionally co-host the mitmdump process.

### Out of scope (this iteration)

- A "blank draft" mode where users author a Scenario from scratch without captures (design doc §8.1).
- Step-internal strategy fine editing (type switching, expression reordering). The UI shows the strategy type tag and an expandable help block, but the editable surface stays at the type+monospace-summary level (design doc §8.2).
- Real-time YAML preview while editing.
- Multi-scenario history, version diffing, session forking.
- Keyboard navigation for tab switching.
- Custom in-Scenario field validation rules.
- OpenAPI 3.1 (we target 3.0.x; 3.1 is a follow-up).
- `oneOf`/`anyOf` body variants in `build-spec` (we pick the first variant and warn; full support is a follow-up).

## 3. Architecture

### Package layout

```
D:\PR1SM\PR1SM\
├── prism/                     # CLI binary (slim — re-exports prism_core.cli:app)
│   ├── __init__.py
│   └── __main__.py
│
├── prism_core/                # shared library
│   ├── __init__.py
│   ├── cli.py                 # typer app
│   ├── capture.py             # mitmproxy addon
│   ├── convert.py             # NDJSON → step fragments (unchanged)
│   ├── scenario_builder.py    # NDJSON + draft → schema.scenario.Scenario
│   ├── spec_builder.py        # OpenAPI 3.0.x → ModelRegistry files
│   ├── draft.py               # ScenarioDraft load/save
│   ├── paths.py               # .prism/<session_id>/ resolution
│   └── web/
│       ├── __init__.py
│       ├── app.py             # FastAPI app factory
│       ├── static/            # index.html + 4-tab notebook UI
│       └── templates/         # (reserved; empty for now)
│
├── prism_configure/           # web server binary
│   ├── __init__.py
│   └── __main__.py            # uvicorn.run(prism_core.web.app:create_app, ...)
│
├── schema/                    # unchanged
├── ModelRegistry/             # unchanged; build-spec writes here
│
├── .prism/                    # runtime; gitignored
│   └── <session_id>/
│       ├── manifest.json
│       ├── captures.ndjson
│       ├── draft.json
│       └── scenario.yaml      # written by configurator's export endpoint
│
└── pyproject.toml             # entry points: prism, prism-configure
```

### Binaries

Two `console_scripts` entry points:

- `prism` → `prism.__main__:main` → calls `prism_core.cli:app`
- `prism-configure` → `prism_configure.__main__:main` → calls `uvicorn.run(prism_core.web.app:create_app(), ...)`

The split (rather than a single binary with subcommands) is deliberate: the web server is long-lived; the CLI commands are short-lived and should not need a server running.

## 4. Components

### 4.1 `prism_core/capture.py` (existing, refactored for session path)

- Defaults: `--out .prism/<session>/captures.ndjson` (resolved via `paths.session_dir()`).
- The CLI subcommand (not the addon) initializes `.prism/<session>/manifest.json` *before* spawning mitmdump: `{ "session_id": ..., "created_at": ..., "filter": ..., "port": ..., "count": 0 }`. The addon itself stays "dumb" — it only appends NDJSON. The `count` field is updated by the web SPA's `GET /api/sessions` endpoint on demand (it counts NDJSON line count) and by `prism sessions list`. This avoids needing a write-back channel from the mitmdump subprocess.

### 4.2 `prism_core/convert.py` (existing, unchanged)

Keeps the existing `convert` subcommand. Used internally by `scenario_builder` to produce step fragments.

### 4.3 `prism_core/scenario_builder.py` (new)

```python
def build_scenario(
    session_dir: Path,
    rules: dict[str, Any],
    *,
    prompt: Callable[[str], bool] | None = None,  # injected for testability
    no_prompt: bool = False,
) -> tuple[Scenario, ScenarioDraft]:
    """Returns (scenario, draft) — both refer to the same data, draft has _ui fields."""
```

Algorithm:

1. Read `.prism/<session>/captures.ndjson` via `convert_file()` → list of step fragments.
2. Read or initialize `.prism/<session>/draft.json` via `draft.load_or_default()`.
3. For each step fragment, ensure it has at least one assertion (`assert_status_200` for matching 2xx, otherwise skip with warning).
4. Collect unique `host` values → populate `config.services` as `{host: f"http(s)://{host}/"}`. The schema for `--tls` is heuristic (if any captured port is 443, use `https`, else `http`); in MVP we use `http` unless `--tls` is passed.
5. Detect unique `Authorization` value across all steps:
   - If exactly one distinct value, ask the prompt (unless `no_prompt=True`).
   - On positive, add `users.<inferred_name>` where `<inferred_name>` is the OS user (`$USER` / `$USERNAME`) lowercased, falling back to `"default"` if empty. Set `token=<value>, token_type="Authorization"`, and rewrite every step's `Authorization` header to `${auth.<inferred_name>.token}`.
6. Default-fill `meta.author` / `meta.owner` from `$USER` env (only if currently empty in the existing draft).
7. Wrap the result in `schema.scenario.Scenario(**payload)`. Pydantic validation surfaces field-level errors that the CLI prints verbatim.
8. Build the `ScenarioDraft` (Scenario + `_ui` defaults) and return both.
9. Caller writes the draft to disk atomically (`.tmp` then `rename`).

### 4.4 `prism_core/spec_builder.py` (new)

```python
def build_spec(
    openapi_path: Path,
    service: str,
    output_dir: Path,
    *,
    dry_run: bool = False,
) -> list[Path]:
    """Returns the list of files written (or that would be written under dry_run)."""
```

Algorithm:

1. Parse OpenAPI 3.0.x JSON. Validate minimum required fields (`openapi`, `info.title`, `paths`).
2. For each `path` × `method` in `paths`:
   - Generate a Python identifier for the endpoint (`snake_case` of operationId or method+path-hash).
   - Resolve `requestBody` (JSON) → Pydantic `BaseModel` named `<Endpoint>Request` with `model_config = ConfigDict(extra="forbid")`.
   - Resolve `parameters` (path/query/header/cookie) → Pydantic `BaseModel` named `<Endpoint>Params` (Pydantic v2 `Field` with `alias` for path params).
   - Resolve `responses` → dict of `int → BaseModel` keyed by status code. If multiple schemas for the same code, use `response_union` (reserved slot in `EndpointSpec`).
   - Build `EndpointSpec(method=..., path=..., request=Req, responses={...}, summary=..., description=..., tags=[...], auth_required=<boolean from security>)`.
3. Resolve `output_dir / resolve_dir_name(service)` (= the same logic `ModelRegistry/_aliases.py` uses, imported from there).
4. Write `<output_dir>/<dir_name>/<endpoint>.py` per endpoint. Each file's content is deterministic and human-readable; the order is: imports, request model, params model, response models, `EndpointSpec` instance.
5. After writing each file, import it in a subprocess and run `ModelRegistry.spec._assert_safe_model` on every BaseModel. If a model fails, delete the file and report the failure (we never write a half-broken file).
6. `--dry-run` skips all writes and prints `<output>/<dir>/<ep>.py  N lines` lines.

### 4.5 `prism_core/draft.py` (new)

```python
def load_or_default(session_dir: Path) -> ScenarioDraft: ...
def save_atomic(session_dir: Path, draft: ScenarioDraft) -> None: ...
def strip_ui(draft: ScenarioDraft) -> dict: ...  # returns a Pydantic-loadable dict
def empty_draft() -> ScenarioDraft: ...
```

`ScenarioDraft` is not a Pydantic model (UI fields are loose); it's a `TypedDict` overlay on the Scenario dict. Saving serializes with `ensure_ascii=False, indent=2`.

### 4.6 `prism_core/paths.py` (new)

```python
PRISM_ROOT = Path.cwd() / ".prism"  # overridable via env PRISM_ROOT for tests

def session_dir(session_id: str) -> Path: ...
def list_sessions() -> list[SessionInfo]: ...
def prune_older_than(days: int) -> int: ...
```

### 4.7 `prism_core/web/app.py` (new)

FastAPI factory:

```python
def create_app(root: Path = PRISM_ROOT) -> FastAPI:
    app = FastAPI(title="GIMBAL Scenario Configurator")
    app.state.root = root
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/configure")
    async def configure_page(): ...  # returns index.html

    @app.get("/api/draft/{session_id}")
    async def get_draft(session_id: str): ...

    @app.put("/api/draft/{session_id}")
    async def put_draft(session_id: str, body: dict): ...  # validates w/ Scenario

    @app.post("/api/draft/{session_id}/export")
    async def export_draft(session_id: str): ...

    @app.post("/api/draft/{session_id}/import-capture")
    async def import_capture(session_id: str, mode: str = "merge"): ...

    @app.get("/api/sessions")
    async def list_sessions(): ...

    @app.get("/api/strategy-schema/{kind}")
    async def strategy_schema(kind: str): ...  # returns model_json_schema() for Extract/Assign/Assertion

    return app
```

The static SPA is at `prism_core/web/static/index.html` with sibling `app.js` and `styles.css`. It implements the 4-tab notebook design from the design doc verbatim (eyebrow + icon + title card head, behind-N card stack, 26px page padding, 118px label column, Tabler Icons via CDN, CSS transition for tab switching).

Strategy help is generated client-side: when the user clicks the `(?)` next to a strategy type, the JS calls `GET /api/strategy-schema/<kind>` which returns `model_json_schema()` for the corresponding Pydantic class (`Extract` / `Assign` / `Assertion`). The schema is rendered as a key→description table.

### 4.8 `prism_configure/__main__.py` (new)

```python
def main() -> None:
    args = parse_args()  # argparse: --session, --host, --port, --root, --capture
    if args.capture and args.session:
        # spawn mitmdump in same process via subprocess
        ...
    uvicorn.run(create_app(root=Path(args.root)), host=args.host, port=args.port)
```

## 5. Data Formats

### 5.1 ScenarioDraft (`.prism/<session>/draft.json`)

A ScenarioDraft is a 1:1 superset of `schema.scenario.Scenario` with **one** UI-only addition:

```jsonc
{
  "kind": "scenario",
  "scenarioId": "sc_<session_id_or_user_input>",
  "meta":    { "name": "", "description": "", "module": "", "priority": 1, ... },
  "config":  { "setup": [], "teardown": [], "services": {}, "users": {}, "timePolicy": {"kind": "record"}, "retry": null },
  "resource": {},
  "steps":   [ { "kind": "step", "api": {...}, "request": {...}, "strategy": [...] } ],
  "_ui": {
    "activeTab": 0,
    "expandedSteps": [true, false, ...],
    "activeSubTabs": { "0": "api" }
  }
}
```

The `_ui` namespace is **never** written to the exported YAML — `strip_ui()` removes it before Pydantic-validating against `Scenario`.

### 5.2 Exported scenario (`.prism/<session>/scenario.yaml`)

A YAML serialization of `Scenario.model_dump(mode="json", exclude_none=True)`. The export endpoint also writes the password-redaction rule from the design doc: any `users.<u>.password` field is replaced with `<REDACTED>` unless the request body contains `"include_passwords": true` (a deliberate, audit-logged override).

## 6. CLI

```
prism capture              # mitmdump + addon
  -s, --session  <id>     (default: yyyymmdd-HHMMSS)
  -f, --filter   <paths>  (default: /api/)
  -o, --out      <file>   (default: .prism/<session>/captures.ndjson)
  -p, --port     <port>   (default: 8080)

prism build-scenario
  -s, --session  <id>     (required)
      --rules   <yaml>    (optional)
      --output  <file>    (optional; else writes draft.json)
      --no-prompt

prism build-spec
  -i, --input    <file>   (required; OpenAPI 3.0.x JSON)
  -s, --service  <name>   (required)
      --output-dir <dir>  (default: ./ModelRegistry)
      --dry-run

prism run
  -s, --session  <id>     (required; reads .prism/<session>/scenario.yaml)
      --gimbal-args <...> (passthrough)

prism sessions
  list                    (default)
  rm <id>
  clean                   (older than 7 days)
```

```
prism-configure
  -s, --session  <id>     (optional; opens directly to that session)
      --host      <host>  (default: 127.0.0.1)
      --port      <port>  (default: 7890)
      --root      <dir>   (default: cwd)
      --capture           (opt-in: also spawns mitmdump in same process)
```

### Exit codes

- `0` — success
- `1` — generic failure
- `2` — usage / input / prerequisite error (e.g., mitmdump not found, missing session)
- `3` — domain validation error (Pydantic rejection of assembled Scenario)
- `130` — SIGINT

## 7. Error Handling

| Failure | Behavior |
|---|---|
| `prism capture` with no `mitmdump` on PATH | Exit 2: `[prism] 找不到 mitmdump,请先 pip install mitmproxy` |
| `prism build-scenario` with missing session dir | Exit 2: `Session <id> 不存在,请先 prism capture -s <id>` |
| `prism build-scenario` Pydantic validation error | Exit 3: `字段 <field> 校验失败: <msg>`; **does not** write partial draft.json (atomic write) |
| `prism build-spec` malformed OpenAPI | Exit 2: `OpenAPI 解析失败 at <path>: <msg>` |
| `prism build-spec` generated model fails `_assert_safe_model` | Exit 3: deletes the half-written file, reports which field violated the contract |
| `prism run` no exported scenario.yaml | Exit 2: `请先 prism build-scenario ... 或 在 UI 中导出` |
| `prism-configure` port in use | Exit 2: `端口 <port> 已被占用,试试 --port <other>` |
| `PUT /api/draft/<id>` invalid Scenario after `_ui` strip | HTTP 422 with `{ "field": "...", "msg": "..." }`; SPA shows inline error |

## 8. Testing

### Unit (40+ cases, in `prism_core/tests/`)

- `test_convert.py` — preserve existing tests; add NDJSON round-trip.
- `test_scenario_builder.py`:
  - `test_build_from_empty_captures` → minimal valid Scenario, Pydantic roundtrip OK.
  - `test_build_extracts_unique_auth_token` (with `prompt=lambda _: True` injected).
  - `test_build_preserves_existing_draft_meta` — pre-filled `meta.author` is not overwritten.
  - `test_build_atomic_write` — simulate a partial write (raise mid-write); assert the original draft is intact.
  - `test_build_handles_no_auth_header` — no `Authorization` in any step → no users entry created, headers left as-is.
- `test_spec_builder.py`:
  - `test_openapi_to_endpoint_spec_simple_post` — single POST → 1 file.
  - `test_openapi_with_oneof_request_body_warns_and_uses_first`.
  - `test_generated_models_pass_assert_safe_model` — pipe every generated BaseModel through `ModelRegistry.spec._assert_safe_model`; failure means our template is broken.
  - `test_response_union_for_multiple_2xx_schemas`.
  - `test_dry_run_writes_nothing`.
- `test_draft.py`:
  - `test_ui_keys_stripped_at_export` — YAML output has no `_ui` keys.
  - `test_draft_load_missing_returns_empty_default`.
- `test_paths.py`:
  - `test_session_path_uses_cwd_prism`.
  - `test_resolve_dir_name_for_hyphenated_service` (mirrors `ModelRegistry/_aliases.py`).

### Integration (8 cases, in `prism_core/tests/integration/`)

Use FastAPI `TestClient` + `tmp_path` as `.prism/` root.

- `test_configure_endpoints.py` — every API endpoint returns expected status & shape.
- `test_pydantic_validation_422_on_invalid_draft` — PUT a draft missing `meta.name` → 422 with field path.
- `test_export_yamls_match_e2e_gimbal_structure` — round-trip `e2e_gimbal.json` → load as draft → PUT → POST export → re-parse; assert semantic equivalence.
- `test_import_capture_merge_keeps_existing_meta`.
- `test_import_capture_replace_overwrites_steps`.

### E2E (1 scripted, `tests/e2e/test_capture_build_run.py`)

1. Spin up `http.server` on a random port serving 3 canned responses.
2. Run `prism capture -s e2e_test` against it; assert 3 NDJSON records.
3. Run `prism build-scenario -s e2e_test --no-prompt`; assert `draft.json` has 3 steps + auto `assert_status_200`.
4. Run `prism build-spec -i tests/fixtures/openapi_sample.json -s sample_svc --dry-run`; assert no writes + expected output preview.

`prism run` is **not** in automated E2E (the GIMBAL venv lives in `Gimbal/Lib/`, separate install). It is exercised manually against the existing `e2e_gimbal.json`.

### Tooling

- `pytest` (already in `Gimbal/Lib/`).
- `pytest-tmp-path` fixture for isolated `.prism/`.
- No mocking framework beyond `unittest.mock`.

## 9. Risks & Mitigations

1. **Pydantic `model_dump` key ordering vs `e2e_gimbal.json`.** Default plan: accept that exports are *semantically* equal, not byte-equal; document in README. If comparison tests fail, reorder `Scenario` field declarations to match.
2. **The `users` dict holds `AuthSession` Pydantic models.** SPA reads them as dicts, PUT must validate via `Config(users=...)`. Pydantic v2 handles this; add explicit test.
3. **The design doc's `timePolicy` options (`record / realtime / freeze`) exceed the schema.** The schema has only `TimeoutPolicy` and `RecordPolicy`. We will only show the schema-supported options in the UI (label `record` → `RecordPolicy`, label `realtime` → `TimeoutPolicy(seconds=...)` with a numeric input). `freeze` is omitted; flagged as a schema gap.
4. **mitmdump Python 3.14 wheel availability.** Document `pip install mitmproxy` in README; not a code-level gate.
5. **OpenAPI 3.1 not supported in v1.** Follow-up; 3.0.x first.
6. **Password redaction at export time.** The export endpoint rewrites `users.<u>.password` to `<REDACTED>` unless the request explicitly opts in. Document and audit-log.

## 10. Rollout

- Phase 1 (in this spec): `prism_core`, `prism_configure`, scenario builder, draft, paths, web app skeleton, basic UI, build-spec for simple OpenAPI.
- Phase 2 (follow-up): real-time capture→UI stream, blank-draft mode, OpenAPI 3.1, full `oneOf` support, YAML live preview.
