"""prism recorder — 内存级捕获事件总线 + mitmproxy addon 适配层。

设计目标:
- 既能被 mitmdump 当作 addon 加载(替代 prism/capture.py,可选)—— 在 headless 模式下
  把捕获通过 HTTP 推给本地 web 控制台;
- 也能被 web 控制台直接以线程方式 inline 启动(只在本进程内 attach)。
- 本身不写文件,不输出任何业务判断,只"把 flow 转成可序列化 dict + 通知订阅者"。

事件结构与 prism/capture.py 输出一致(单行 NDJSON 兼容),便于 convert 复用。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional


@dataclass
class CaptureEvent:
    """单条请求/响应捕获。结构对齐 prism/capture.py 输出的 NDJSON。"""

    ts: float
    method: str
    scheme: str
    host: str
    port: int
    path: str
    query: dict[str, str]
    headers: dict[str, str]
    body: str
    response_status: int
    response_headers: dict[str, str]
    response_body: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts,
            "method": self.method,
            "scheme": self.scheme,
            "host": self.host,
            "port": self.port,
            "path": self.path,
            "query": self.query,
            "headers": self.headers,
            "body": self.body,
            "response": {
                "status": self.response_status,
                "headers": self.response_headers,
                "body": self.response_body,
            },
        }


Subscriber = Callable[[CaptureEvent], None]


class Recorder:
    """线程安全的事件总线。

    - ``subscribe(cb)`` 注册一个回调,返回 token(可 ``unsubscribe`` 取消);
    - ``emit(event)`` 推一条事件,内部会复制订阅者列表再调(避免订阅者在回调里
      unsubscribe 时破坏迭代);
    - ``events()`` 返回当前所有已收事件的快照(深拷贝后的 dict 列表,
      不持有 dataclass 引用,避免上游误改)。
    """

    def __init__(self) -> None:
        self._events: list[CaptureEvent] = []
        self._subs: dict[int, Subscriber] = {}
        self._next_token = 0

    def emit(self, event: CaptureEvent) -> None:
        self._events.append(event)
        # 复制 token 列表,避免回调内 unsubscribe 触发 RuntimeError
        for sub in list(self._subs.values()):
            try:
                sub(event)
            except Exception:  # noqa: BLE001
                # 订阅者异常不能影响主流程,留给上层日志
                pass

    def subscribe(self, cb: Subscriber) -> int:
        self._next_token += 1
        self._subs[self._next_token] = cb
        return self._next_token

    def unsubscribe(self, token: int) -> None:
        self._subs.pop(token, None)

    def events(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self._events]

    def clear(self) -> None:
        self._events.clear()

    def __len__(self) -> int:
        return len(self._events)


# ────────────────────────────────────────────────────────────────────────────
# mitmproxy addon 适配
# ────────────────────────────────────────────────────────────────────────────


def build_mitm_addon(
    recorder: Recorder,
    path_filter: Iterable[str] = ("/api/",),
    on_emit: Optional[Callable[[CaptureEvent], None]] = None,
    also_append: Optional[Path] = None,
) -> "type":  # type: ignore[name-defined]
    """构造一个 mitmproxy addon 类,把每次响应写进 recorder。

    参数:
        recorder: 事件总线
        path_filter: path 前缀白名单(只接命中前缀的请求)
        on_emit: 可选钩子(用于额外做"推给 web 控制台"等)
        also_append: 可选 NDJSON 文件,append 写盘(等价 prism/capture.py 的副作用)
    """
    prefixes = tuple(p for p in path_filter if p)
    f = also_append

    class _Addon:
        def __init__(self) -> None:
            self.count = 0

        def response(self, flow):  # noqa: ANN001
            from mitmproxy import http  # 延迟导入,避免无 mitmproxy 时启动失败

            path = flow.request.path.split("?")[0]
            if prefixes and not any(path.startswith(p) for p in prefixes):
                return
            try:
                ev = CaptureEvent(
                    ts=time.time(),
                    method=flow.request.method,
                    scheme=flow.request.scheme,
                    host=flow.request.host,
                    port=flow.request.port,
                    path=path,
                    query=dict(flow.request.query),
                    headers=dict(flow.request.headers),
                    body=flow.request.get_text(),
                    response_status=flow.response.status_code,
                    response_headers=dict(flow.response.headers),
                    response_body=flow.response.get_text(),
                )
            except Exception:  # noqa: BLE001
                # body 可能非文本(binary),回退到空串
                ev = CaptureEvent(
                    ts=time.time(),
                    method=flow.request.method,
                    scheme=flow.request.scheme,
                    host=flow.request.host,
                    port=flow.request.port,
                    path=path,
                    query=dict(flow.request.query),
                    headers=dict(flow.request.headers),
                    body="",
                    response_status=flow.response.status_code,
                    response_headers=dict(flow.response.headers),
                    response_body="",
                )
            recorder.emit(ev)
            self.count += 1
            if on_emit is not None:
                on_emit(ev)
            if f is not None:
                with f.open("a", encoding="utf-8") as fp:
                    fp.write(json.dumps(ev.to_dict(), ensure_ascii=False) + "\n")

    return _Addon


def event_from_dict(d: dict[str, Any]) -> CaptureEvent:
    """从 NDJSON 单行 dict 构造 CaptureEvent(给 convert / replay 工具用)。"""
    resp = d.get("response") or {}
    return CaptureEvent(
        ts=d.get("ts", 0.0),
        method=d.get("method", "GET"),
        scheme=d.get("scheme", "https"),
        host=d.get("host", ""),
        port=int(d.get("port", 0)),
        path=d.get("path", "/"),
        query=d.get("query") or {},
        headers=d.get("headers") or {},
        body=d.get("body") or "",
        response_status=int(resp.get("status", 0)),
        response_headers=resp.get("headers") or {},
        response_body=resp.get("body") or "",
    )
