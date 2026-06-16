"""prism server — FastAPI 控制台后端(docx §7 API 契约)。

端点:
  GET  /api/draft/{session_id}              → ScenarioDraft JSON
  POST /api/draft/{session_id}/export       → 写 Scenario(YAML/JSON),返回路径
  GET  /configure?session=xxx               → HTML(同 /,带 session)
  GET  /                                   → 默认 HTML
  WS   /ws/captures                        → 实时推 capture
  GET  /api/captures / DELETE /api/captures → 列出/清空内存中的 captures

默认端口 7890(docx §7.1);可通过 ``PRISM_WEB_PORT`` 环境变量覆盖。
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import yaml
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# AI 错误类型(用于 SSE 流错误分类)
try:
    from prism.ai.errors import (
        AIError,
        ProviderError as _ProviderError,
        AuthInvalidKeyError as _AuthInvalidKeyError,
        RateLimitError as _RateLimitError,
        NetworkError as _NetworkError,
        ConfigError,
        NoAPIKeyError as _NoAPIKeyError,
    )
except ImportError:  # 极端情况下 ai 包不可用,定义占位
    _ProviderError = _NetworkError = AIError = ConfigError = _AuthInvalidKeyError = _RateLimitError = _NoAPIKeyError = Exception  # type: ignore[misc,assignment]

from prism.builder import (
    AuthDraft,
    ResourceDraft,
    ScenarioDraft,
    StepDraft,
    build_scenario,
)
from prism.recorder import Recorder


# ────────────────────────────────────────────────────────────────────────────
# 应用
# ────────────────────────────────────────────────────────────────────────────

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_WEB_PORT = int(os.environ.get("PRISM_WEB_PORT", "7890"))

app = FastAPI(title="prism configurator", version="0.2.0")
recorder = Recorder()
ws_clients: set[WebSocket] = set()
_loop: Optional[asyncio.AbstractEventLoop] = None

# session_id → ScenarioDraft(draft 状态) ;session_id 也可绑 captures 列表
sessions: dict[str, dict[str, Any]] = {}

# 默认 provider 名称:
# - 真实业务场景用 'minimax'(anthropic 兼容网关);这是阶段 4 已接入的 provider
# - 开发 / 测试 / CI 用 'mock'(不连真实 LLM,按关键词做规则式回应)
# - 直连 Anthropic 用 'anthropic'(需要 PRISM_ANTHROPIC_API_KEY 直连官方网关)
# 优先级:环境变量 > 'minimax'(业务默认)
# 注意:即使 PRISM_AI_PROVIDER 设了,缺少 API Key 时 stream() 会立即 raise NoAPIKeyError,
# 前端会看到清晰的 "请配置 API Key" 提示,并自动弹出设置模态。
_DEFAULT_AI_PROVIDER = os.environ.get("PRISM_AI_PROVIDER", "minimax")


# ────────────────────────────────────────────────────────────────────────────
# WS 广播
# ────────────────────────────────────────────────────────────────────────────


def _broadcast(ev_dict: dict[str, Any]) -> None:
    if _loop is None:
        return
    asyncio.run_coroutine_threadsafe(_broadcast_async(ev_dict), _loop)


async def _broadcast_async(ev_dict: dict[str, Any]) -> None:
    dead: list[WebSocket] = []
    for ws in list(ws_clients):
        try:
            await ws.send_json({"type": "capture", "data": ev_dict})
        except Exception:  # noqa: BLE001
            dead.append(ws)
    for d in dead:
        ws_clients.discard(d)


recorder.subscribe(lambda ev: _broadcast(ev.to_dict()))


@app.on_event("startup")
async def _on_startup() -> None:
    global _loop
    _loop = asyncio.get_running_loop()


# ────────────────────────────────────────────────────────────────────────────
# Pydantic 输入
# ────────────────────────────────────────────────────────────────────────────


class StepIn(BaseModel):
    capture: dict[str, Any]
    enabled: bool = True
    add_status_assertion: bool = True
    extracts: list[dict[str, Any]] = Field(default_factory=list)
    assigns: list[dict[str, Any]] = Field(default_factory=list)
    assertions: list[dict[str, Any]] = Field(default_factory=list)
    key_hint: str = ""
    note: str = ""


class ResourceIn(BaseModel):
    name: str
    kind: str = "mock"
    image: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    port_mapping: dict[str, int] = Field(default_factory=dict)
    path: str = ""
    ref: str = ""
    value: Any = None


class UserIn(BaseModel):
    key: str
    url: str = ""
    username: str = ""
    password: str = ""
    expires_in: int = 7200
    token_type: str = "Authorization"
    token: Optional[str] = None
    confirm_password: bool = False  # docx §7.3:用户确认后,password 才落实值


class DraftIn(BaseModel):
    """ScenarioDraft 的 wire 形式。直接由 UI 表单序列化。"""
    scenario_id: str = "sc_new"
    name: str = ""
    description: str = ""
    module: str = "default"
    priority: int = 1
    author: str = "prism"
    owner: str = "prism"
    tags: list[str] = Field(default_factory=list)
    version: str = "1.0.0"
    expire: bool = False
    requirement_ref: list[str] = Field(default_factory=list)
    services: dict[str, str] = Field(default_factory=dict)
    users: list[UserIn] = Field(default_factory=list)
    time_policy_kind: str = "record"
    time_policy_seconds: int = 60
    retry_enabled: bool = False
    retry_max_attempts: int = 3
    retry_backoff_seconds: float = 20.0
    retry_on: list[str] = Field(default_factory=list)
    setup_refs: list[str] = Field(default_factory=list)
    teardown_refs: list[str] = Field(default_factory=list)
    resources: list[ResourceIn] = Field(default_factory=list)
    step_ids: list[str] = Field(default_factory=list)


class ExportIn(DraftIn):
    fmt: str = "yaml"            # yaml | json
    output_path: Optional[str] = None  # 显式路径,缺省写临时目录


# ────────────────────────────────────────────────────────────────────────────
# 工具
# ────────────────────────────────────────────────────────────────────────────


def _redact_user(u: UserIn) -> AuthDraft:
    """docx §7.3:password 字段默认写占位;``confirm_password=True`` 才落实值。"""
    pw = u.password or ""
    if not u.confirm_password and pw and pw != "<REDACTED>":
        pw = "<REDACTED>"
    return AuthDraft(
        url=u.url, username=u.username, password=pw,
        expires_in=u.expires_in, token_type=u.token_type, token=u.token,
    )


def _draft_from_in(payload: DraftIn) -> ScenarioDraft:
    users = {u.key: _redact_user(u) for u in payload.users}
    resources: dict[str, ResourceDraft] = {r.name: ResourceDraft(
        name=r.name, kind=r.kind, image=r.image, config=r.config,
        port_mapping={str(k): v for k, v in (r.port_mapping or {}).items()},
        path=r.path, ref=r.ref, value=r.value,
    ) for r in payload.resources}
    all_events = recorder.events()
    id_to_event = {str(i): e for i, e in enumerate(all_events)}
    steps: list[StepDraft] = []
    for sid in payload.step_ids:
        if sid in id_to_event:
            steps.append(StepDraft(capture=id_to_event[sid]))
    return ScenarioDraft(
        scenario_id=payload.scenario_id, name=payload.name, description=payload.description,
        module=payload.module, priority=payload.priority, author=payload.author, owner=payload.owner,
        tags=payload.tags or ["smoke"], version=payload.version,
        expire=payload.expire, requirement_ref=payload.requirement_ref,
        services=payload.services, users=users,
        time_policy_kind=payload.time_policy_kind, time_policy_seconds=payload.time_policy_seconds,
        retry_enabled=payload.retry_enabled, retry_max_attempts=payload.retry_max_attempts,
        retry_backoff_seconds=payload.retry_backoff_seconds, retry_on=payload.retry_on,
        setup_refs=payload.setup_refs, teardown_refs=payload.teardown_refs,
        resources=resources, steps=steps,
    )


def _validate_draft(d: ScenarioDraft) -> None:
    """docx §7.3 字段必填校验。"""
    if not d.name.strip():
        raise HTTPException(status_code=422, detail="meta.name 必填")
    if not d.scenario_id.strip():
        raise HTTPException(status_code=422, detail="scenarioId 必填")
    if d.priority not in (1, 2, 3):
        raise HTTPException(status_code=422, detail=f"priority 必须是 1/2/3,实际 {d.priority}")
    if d.time_policy_kind not in ("record", "realtime", "freeze", "timeout"):
        raise HTTPException(status_code=422, detail=f"timePolicy.kind 非法: {d.time_policy_kind}")


# ────────────────────────────────────────────────────────────────────────────
# 通用
# ────────────────────────────────────────────────────────────────────────────


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "0.2.0",
        "default_port": DEFAULT_WEB_PORT,
        "captures": len(recorder),
        "sessions": len(sessions),
    }


@app.get("/api/captures")
def list_captures() -> dict[str, Any]:
    return {"count": len(recorder), "events": recorder.events()}


@app.delete("/api/captures")
def clear_captures() -> dict[str, str]:
    recorder.clear()
    return {"status": "cleared"}


@app.post("/api/captures/inject")
def inject_capture(payload: dict[str, Any]) -> dict[str, str]:
    from prism.recorder import event_from_dict
    recorder.emit(event_from_dict(payload))
    return {"status": "ok"}


@app.post("/api/captures/import-from-path")
def import_from_path(payload: dict[str, Any]) -> dict[str, Any]:
    """docx §7.1:从 captures.ndjson 路径批量导入到内存 recorder。"""
    from prism.recorder import event_from_dict
    p = Path(payload.get("path", ""))
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"文件不存在: {p}")
    count = 0
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            recorder.emit(event_from_dict(json.loads(line)))
            count += 1
    return {"status": "ok", "imported": count}


@app.post("/api/build")
def build(payload: DraftIn) -> JSONResponse:
    """(兼容旧 UI)直接给 draft → 返回 Scenario JSON。"""
    draft = _draft_from_in(payload)
    _validate_draft(draft)
    scenario = build_scenario(draft)
    return JSONResponse(scenario)


# ────────────────────────────────────────────────────────────────────────────
# docx §7.2 — session API
# ────────────────────────────────────────────────────────────────────────────


def _ensure_session(session_id: str) -> dict[str, Any]:
    if session_id not in sessions:
        sessions[session_id] = {
            "draft": DraftIn().model_dump(),
            "created_at": time.time(),
            "ai_config": None,  # type: ignore[assignment]  # Optional[AIConfig]
            "history": [],        # list[dict] 快照栈
            "redo_stack": [],     # list[dict]
        }
    sess = sessions[session_id]
    # 兼容老 session dict:补缺失字段
    sess.setdefault("ai_config", None)
    sess.setdefault("history", [])
    sess.setdefault("redo_stack", [])
    return sess


@app.get("/api/draft/{session_id}")
def get_draft(session_id: str) -> dict[str, Any]:
    return _ensure_session(session_id)


@app.put("/api/draft/{session_id}")
def put_draft(session_id: str, payload: DraftIn) -> dict[str, str]:
    # 保留 ai_config / history / redo_stack,只更新 draft
    sess = _ensure_session(session_id)
    sess["draft"] = payload.model_dump()
    sess["updated_at"] = time.time()
    # PUT 会冲掉 history(用户主动覆盖整个 draft,旧历史无意义)
    sess["history"] = []
    sess["redo_stack"] = []
    return {"status": "ok", "session_id": session_id}


@app.post("/api/draft/{session_id}/export")
def export_scenario(session_id: str, payload: ExportIn) -> dict[str, Any]:
    draft = _draft_from_in(payload)
    _validate_draft(draft)
    scenario = build_scenario(draft)

    if payload.output_path:
        out_path = Path(payload.output_path)
    else:
        out_dir = Path(tempfile.gettempdir()) / "prism-export"
        out_dir.mkdir(parents=True, exist_ok=True)
        ext = "yaml" if payload.fmt == "yaml" else "json"
        out_path = out_dir / f"{payload.scenario_id or session_id}.{ext}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if payload.fmt == "yaml":
        out_path.write_text(yaml.safe_dump(scenario, allow_unicode=True, sort_keys=False), encoding="utf-8")
    else:
        out_path.write_text(json.dumps(scenario, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": "ok", "path": str(out_path), "fmt": payload.fmt}


@app.post("/api/draft/{session_id}/yaml")
def preview_yaml(session_id: str, payload: DraftIn) -> dict[str, str]:
    """docx §2.1:只读 YAML 预览。"""
    draft = _draft_from_in(payload)
    scenario = build_scenario(draft)
    return {"yaml": yaml.safe_dump(scenario, allow_unicode=True, sort_keys=False)}


# ────────────────────────────────────────────────────────────────────────────
# WS
# ────────────────────────────────────────────────────────────────────────────


@app.websocket("/ws/captures")
async def ws_captures(ws: WebSocket) -> None:
    await ws.accept()
    ws_clients.add(ws)
    await ws.send_json({"type": "hello", "count": len(recorder), "events": recorder.events()})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        ws_clients.discard(ws)


# ────────────────────────────────────────────────────────────────────────────
# AI 端点(阶段 1:骨架 + MockProvider;阶段 4 切 anthropic SDK)
# ────────────────────────────────────────────────────────────────────────────


def _get_ai_assistant(provider_name: str = "") -> Any:
    """按需构造 Assistant(provider 缓存避免每次重建)。"""
    from prism.ai import (
        AIConfig,
        Assistant,
        build_default_registry,
        get_provider,
    )

    name = provider_name or _DEFAULT_AI_PROVIDER
    sess_cfg = _ensure_session("__ai_default__")  # 占位 sid,实际走 ai_config 注入
    ai_cfg = sess_cfg.get("ai_config") or AIConfig()
    provider = get_provider(name, ai_cfg)
    return Assistant(provider=provider, registry=build_default_registry(), history_sink=_history_sink)


def _history_sink(sid: str, before: dict[str, Any], after: dict[str, Any]) -> None:
    """Assistant 调成功后的 history 写入。"""
    if sid not in sessions:
        return
    sessions[sid].setdefault("history", []).append(before)
    # 成功推入 → 清空 redo
    sessions[sid]["redo_stack"] = []


@app.get("/api/ai/config")
def get_ai_config(session: str = Query(...)) -> dict[str, Any]:
    """设计文档 §5.2:返回脱敏配置 + env 默认 + 当前 provider。"""
    from prism.ai import config_source, resolve_config

    sess = _ensure_session(session)
    sess_cfg = sess.get("ai_config")
    effective = resolve_config(sess_cfg)
    env_cfg = _env_default()
    return {
        "source": config_source(sess_cfg),
        "provider": sess.get("ai_provider") or _DEFAULT_AI_PROVIDER,
        **effective.to_public_dict(),
        "env": env_cfg.to_public_dict(),
    }


def _env_default() -> Any:
    from prism.ai import env_default_config

    return env_default_config()


@app.post("/api/ai/config")
def post_ai_config(payload: dict[str, Any], session: str = Query(...)) -> dict[str, str]:
    """设计文档 §5.3:更新 session ai_config;null 字段=清除该字段(回 env 默认);缺省字段=保留原值。

    支持 provider 字段:"mock" / "anthropic" / "minimax",用于单 session 切换。
    """
    from prism.ai import AIConfig, AIConfigUpdate

    sess = _ensure_session(session)
    try:
        update = AIConfigUpdate.model_validate(payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=str(e)) from e
    cur = sess.get("ai_config") or AIConfig()

    # 显式 null = 清除该字段(回 env 默认);缺省(键不存在)=保留原值。
    def _explicit(field: str, parsed_value: Any) -> Any:
        if field in payload and payload[field] is None:
            return None  # 显式 null → 清空
        if field in payload and payload[field] != "":
            return parsed_value  # 显式新值 → 用新值
        return getattr(cur, field)  # 未传 → 保留原值

    new_cfg = AIConfig(
        api_key=_explicit("api_key", update.api_key),
        base_url=_explicit("base_url", update.base_url),
        model=_explicit("model", update.model),
    )
    # 字段全空(全 None / 全 "" ) → 等价 None(回 env)
    if not (new_cfg.api_key or new_cfg.base_url or new_cfg.model):
        sess["ai_config"] = None
    else:
        sess["ai_config"] = new_cfg

    # provider 是 session 级覆盖(无 env 默认的概念,None = 回 _DEFAULT_AI_PROVIDER)
    if "provider" in payload:
        sess["ai_provider"] = update.provider  # None = 回默认
    return {"status": "ok", "source": "session"}


@app.post("/api/ai/test")
def post_ai_test(session: str = Query(...)) -> dict[str, Any]:
    """设计文档 §5.4:连通性测试(用当前 session 的 provider)。"""
    from prism.ai import resolve_config

    sess = _ensure_session(session)
    eff = resolve_config(sess.get("ai_config"))
    provider_name = sess.get("ai_provider") or _DEFAULT_AI_PROVIDER
    from prism.ai import get_provider

    provider = get_provider(provider_name, eff)
    import asyncio

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(provider.test())


@app.post("/api/ai/chat/stream")
async def post_ai_chat_stream(payload: dict[str, Any]) -> StreamingResponse:
    """设计文档 §5.5:SSE 流。"""
    from fastapi.responses import StreamingResponse as _SR

    from prism.ai import AIConfig, Assistant, build_default_registry, get_provider, resolve_config

    sid = payload.get("sid") or ""
    user_msg = payload.get("message") or ""
    if not sid or not isinstance(sid, str):
        raise HTTPException(status_code=400, detail="sid 必填")
    if not user_msg.strip():
        raise HTTPException(status_code=400, detail="message 必填且非空")

    sess = _ensure_session(sid)
    eff = resolve_config(sess.get("ai_config"))
    provider_name = sess.get("ai_provider") or _DEFAULT_AI_PROVIDER

    # draft 必须是 dict(tool 直接改)
    draft = sess["draft"]
    if not isinstance(draft, dict):
        # 兼容老 session 是 Pydantic 的情况
        try:
            draft = dict(draft)
        except Exception:  # noqa: BLE001
            draft = DraftIn().model_dump()
        sess["draft"] = draft

    provider = get_provider(provider_name, eff)
    assistant = Assistant(
        provider=provider,
        registry=build_default_registry(),
        history_sink=_history_sink,
    )

    async def event_iter():
        try:
            async for evt in assistant.run(sid=sid, user_msg=user_msg, draft=draft, ai_config=eff):
                yield evt.sse_encode()
        except _NoAPIKeyError as e:
            # 缺 API Key → 显式 code,前端自动弹出设置模态
            from prism.ai.streaming import StreamEvent
            msg = (e.message if getattr(e, "message", None) else None) or "缺少 API Key,请先在 AI 设置中填写"
            yield StreamEvent("error", {"code": "no_key", "message": msg, "recoverable": True}).sse_encode()
        except _AuthInvalidKeyError as e:
            from prism.ai.streaming import StreamEvent
            yield StreamEvent("error", {"code": "auth_invalid_key", "message": str(e), "recoverable": False}).sse_encode()
        except _RateLimitError as e:
            from prism.ai.streaming import StreamEvent
            yield StreamEvent("error", {"code": "rate_limited", "message": str(e), "recoverable": True}).sse_encode()
        except _NetworkError as e:
            from prism.ai.streaming import StreamEvent
            yield StreamEvent("error", {"code": "network_error", "message": str(e), "recoverable": True}).sse_encode()
        except _ProviderError as e:
            from prism.ai.streaming import StreamEvent
            yield StreamEvent("error", {"code": "provider_error", "message": str(e), "recoverable": False}).sse_encode()
        except Exception as e:  # noqa: BLE001
            from prism.ai.streaming import StreamEvent
            err = StreamEvent("error", {"code": "internal_error", "message": str(e), "recoverable": False})
            yield err.sse_encode()

    return _SR(
        event_iter(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/draft/{session_id}/undo")
def undo_draft(session_id: str) -> dict[str, Any]:
    """阶段 2 预留:history 栈弹一版。"""
    sess = _ensure_session(session_id)
    history = sess.get("history", [])
    if not history:
        raise HTTPException(status_code=409, detail="无可撤销历史")
    sess["redo_stack"].append(copy.deepcopy(sess["draft"]))
    prev = history.pop()
    sess["draft"] = prev
    return {"status": "ok", "session_id": session_id, "history_size": len(history)}


@app.post("/api/draft/{session_id}/redo")
def redo_draft(session_id: str) -> dict[str, Any]:
    """阶段 2 预留:redo 栈弹一版。"""
    sess = _ensure_session(session_id)
    redo = sess.get("redo_stack", [])
    if not redo:
        raise HTTPException(status_code=409, detail="无可重做历史")
    sess["history"].append(copy.deepcopy(sess["draft"]))
    nxt = redo.pop()
    sess["draft"] = nxt
    return {"status": "ok", "session_id": session_id, "redo_size": len(redo)}


# ────────────────────────────────────────────────────────────────────────────
# 静态
# ────────────────────────────────────────────────────────────────────────────


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index() -> HTMLResponse:
    idx = STATIC_DIR / "index.html"
    if not idx.exists():
        return HTMLResponse("<h1>prism ui not built</h1>", status_code=500)
    return HTMLResponse(idx.read_text(encoding="utf-8"))


@app.get("/configure")
def configure(session: str = Query(...)) -> HTMLResponse:
    """docx §7.2:返回带 session 参数感知的同一 HTML;JS 会读 query 带 session 调 API。"""
    _ensure_session(session)
    idx = STATIC_DIR / "index.html"
    if not idx.exists():
        return HTMLResponse("<h1>prism ui not built</h1>", status_code=500)
    html = idx.read_text(encoding="utf-8")
    # 在 head 注入 session,前端 JS 读取
    inject = f'<meta name="prism-session" content="{session}" />'
    html = html.replace("<head>", f"<head>\n  {inject}", 1)
    return HTMLResponse(html)
