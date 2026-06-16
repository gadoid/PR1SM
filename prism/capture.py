"""prism capture — mitmproxy addon.

由 `prism capture` 子命令通过 mitmdump -s 加载,不直接运行。
只做两件事:按 path 前缀过滤、把请求/响应原样写入 NDJSON。
不做任何清洗或转换 —— 捕获层只记录事实。
"""
import json
import sys
import time

from mitmproxy import ctx, http


class PrismCapture:
    def __init__(self):
        self.count = 0

    def load(self, loader):
        loader.add_option(
            "prism_filter", str, "/api/",
            "path 前缀过滤,逗号分隔,如 /api/order,/api/user",
        )
        loader.add_option(
            "prism_out", str, "captures.ndjson", "NDJSON 输出文件(追加写)",
        )

    def response(self, flow: http.HTTPFlow):
        prefixes = [p for p in ctx.options.prism_filter.split(",") if p]
        path = flow.request.path.split("?")[0]
        if not any(path.startswith(p) for p in prefixes):
            return

        record = {
            "ts": time.time(),
            "method": flow.request.method,
            "scheme": flow.request.scheme,
            "host": flow.request.host,
            "port": flow.request.port,
            "path": path,
            "query": dict(flow.request.query),
            "headers": dict(flow.request.headers),
            "body": flow.request.get_text(),
            "response": {
                "status": flow.response.status_code,
                "headers": dict(flow.response.headers),
                "body": flow.response.get_text(),
            },
        }
        with open(ctx.options.prism_out, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        self.count += 1
        print(
            f"[prism] #{self.count} {record['method']} {record['path']}",
            file=sys.stderr,
            flush=True,
        )


addons = [PrismCapture()]
