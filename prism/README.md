# prism — 流量捕获 → GIMBAL Scenario 配置器

`prism` 是 PR1SM 项目里的"流量 → 用例"工具链:本地代理录制、可视化配置、一键导出为
GIMBAL 框架可执行的 Scenario JSON。

```
浏览器/客户端 ──→ prism 代理 (mitmproxy) ──→ Web 配置器 ──→ GIMBAL Scenario JSON ──→ gimbal runner
                                          │
                                          └─→ 也能输出 Pydantic 模型 (ModelRegistry)
```

## 安装

```bash
pip install mitmproxy typer fastapi uvicorn pydantic
# 可选:验证生成代码
pip install pydantic
```

`prism` 仅依赖 `D:\PR1SM\schema` + `D:\PR1SM\ModelRegistry` 这两个本地包,运行时
`sys.path` 需能 import 到它们。

## CLI 速查

| 命令 | 作用 |
|---|---|
| `prism capture -f /api/ -o captures.ndjson -p 8080` | (既有)mitmproxy 包装,落 NDJSON |
| `prism convert captures.ndjson -o steps.json` | (既有)NDJSON → step 片段数组 |
| `prism ui serve --web 8765 --proxy 8080` | (新)启动 web 配置器 + 录制代理 |
| `prism ui convert-scenario captures.ndjson -o scenario.json` | (新)NDJSON → 完整 Scenario JSON |
| `prism ui run scenario.json` | (新)调 gimbal 框架执行 |
| `prism ui doc2model --in captures.ndjson --service foo` | (新)样本 → Pydantic 模型 |
| `prism ui doc2model --in captures.ndjson --service foo --into-registry` | (新)直接写入 `ModelRegistry/foo/` |
| `prism ui init prism-draft.json` | (新)离线用草稿模板 |

## 工作流

### 1. 启动控制台

```bash
# 终端 1:启动 web + 代理
python -m prism.cli ui serve --web 8765 --proxy 8080

# 终端 2:让浏览器 / 客户端走代理
#   HTTP 代理 -> 127.0.0.1:8080
#   并安装 mitmproxy CA (http://mitm.it)
```

打开 <http://127.0.0.1:8765>。

### 2. 录制并编辑

- 左边是实时捕获列表(WebSocket 推送)
- 右上填 meta(name/description/module/...)
- 右中配 services / users
- 勾选要纳入用例的捕获,点 **生成 Scenario**
- 底部 JSON 预览可一键下载

### 3. 不开浏览器的纯 CLI 路径

```bash
# 录
python -m prism.cli capture -f /api/ -o captures.ndjson -p 8080

# 转(给 UI 用也兼容此 NDJSON)
python -m prism.cli ui convert-scenario captures.ndjson \
    --id sc_demo --name "订单到应收" --module settlement \
    --services "tidb-test-service=https://fin-tidb.21eflag.com/" \
    -o scenario.json

# 跑
python -m prism.cli ui run scenario.json
```

### 4. doc2model:存储样本 → Pydantic 模型

```bash
# 推断成独立文件(不污染仓库)
python -m prism.cli ui doc2model \
    --in captures.ndjson --service tidb_test_service \
    --method POST --path /api/orders --out-dir generated/

# 写入 ModelRegistry(谨慎,会修改源仓库)
python -m prism.cli ui doc2model \
    --in captures.ndjson --service tidb_test_service \
    --method POST --path /api/orders --into-registry
```

生成的文件遵循 `ModelRegistry/spec.py` 的契约:
- `model_config = ConfigDict(extra='forbid', str_strip_whitespace=False, coerce_numbers_to_str=False, use_enum_values=False)`
- 字段出现率 < 80% 默认标 `Optional`
- 嵌套 dict / list[dict] 递归生成子 `BaseModel`
- Pydantic v2 forward-ref 通过末尾 `model_rebuild()` 解决

## 架构

```
D:\PR1SM\prism\
├── __init__.py            (既有,未动)
├── capture.py             (既有)mitmproxy addon
├── convert.py             (既有)NDJSON → step 片段
├── cli.py                 (既有)capture/convert 子命令
│
├── recorder.py            (新)内存事件总线 + mitm addon 工厂
├── builder.py             (新)captures + 草稿 → Scenario (Pydantic 校验)
├── doc2model.py           (新)样本 → Pydantic 模型代码
├── server.py              (新)FastAPI 后端 (REST + WebSocket)
├── ui_cli.py              (新)ui/run/convert-scenario/doc2model 子命令
├── static/
│   ├── index.html         (新)配置器页面
│   ├── app.js             (新)vanilla JS
│   └── style.css          (新)
└── README.md              (新,本文件)
```

## 关键设计取舍

- **不修改既有 capture/convert/cli**:`capture.py` 仍做它最简单的事(只写 NDJSON),
  新文件 `recorder.py` / `ui_cli.py` 是平行的扩展。
- **复用 schema.* 做校验**:`builder.py` 不自己重定义字段名/类型,所有结构都过
  `schema.Scenario` 校验,导出和 `e2e_gimbal.json` 形态完全一致。
- **不侵入 Gimbal 源码**:`ui run` 用 `python -m gimbal` 调用;若该入口尚不存在,会
  友好提示。
- **doc2model 不写盘默认**:`--into-registry` 必须显式声明;独立生成走 `--out-dir`。
- **不联网、不发请求**:prism 本身不外联任何服务,纯粹本地工具。

## 字段速查(导出 JSON)

导出结构与 `D:\PR1SM\e2e_gimbal.json` 等价:

```json
{
  "kind": "scenario",
  "scenarioId": "sc_xxx",
  "meta":   { "name": "...", "description": "...", "module": "...", "priority": 1, "author": "...", "owner": "...", "tags": [...], "version": "1.0.0", "createTime": "ISO", "expire": false, "requirementRef": [] },
  "config": { "setup": [], "teardown": [], "services": { "<svc>": "https://..." }, "users": { "<key>": { url, username, password, expires_in, token_type, token, expires_at } }, "timePolicy": { "kind": "record" | "timeout", "seconds": 60 }, "retry": null },
  "resource": {},
  "steps": [
    {
      "kind": "step",
      "api":     { "kind": "api", "service": "...", "method": "GET|POST|...", "path": "...", "headers": { "Authorization": "${auth.<user>.token}" }, "timeout": 30 },
      "request": { "kind": "request", "body": { ... } },
      "strategy": [
        { "kind": "assertion", "target": "response_status", "operator": "eq", "expected": 200, "message": "...", "phase": "verifying", ... },
        { "kind": "extract",   "expression": "$.data.token", "target": "auth_token", "scope": "scenario", "phase": "after_request", ... }
      ]
    }
  ]
}
```
