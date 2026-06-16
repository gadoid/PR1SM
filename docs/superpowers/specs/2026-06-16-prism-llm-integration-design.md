# prism LLM 集成 · 设计文档

- **日期**: 2026-06-16
- **状态**: Approved (设计完成,待实施)
- **作者**: brainstorming session (claude + user)
- **范围**: MVP(从 0 到第一个可用版本)

---

## 1. 概述与目标

在 prism Web 配置器中接入 LLM(Anthropic Claude),让用户能用自然语言让 AI 协助填写、修改、诊断 scenario 配置。LLM 直接修改 draft state(配合现有 Ctrl+Z 提供安全网),不打断用户的 4-Tab 配置流程。

### 1.1 痛点
当前 Web UI 是纯手填的表单(1464 行 vanilla JS),用户在以下场景下效率低:
- 复制粘贴一批 captures 进 scenario,反复填 services / users / headers
- 修改一项要翻多个 Tab,容易漏
- 没有"为什么 export 失败"的诊断提示
- 重复字段(每个 step 的 Authorization header)在多个 step 间手动同步

### 1.2 成功标准(MVP)
- 用户能在侧边聊天面板输入"把 name 改成订单到应收",1 次对话内看到字段更新并能 Ctrl+Z 撤销
- 用户能粘贴一段 markdown 接口文档,AI 自动批量填充 services / users
- 用户能问"这个 draft 有什么问题",AI 给出可操作的修改建议
- API key 仅在 session 内存,关浏览器即清;不写盘不写明文日志(写日志时一律脱敏)
- 9 个 tool 调用总成功率 ≥ 90%(典型 happy path)

---

## 2. 已确认决策(8 项)

| # | 决策点 | 选定 | 备注 |
|---|---|---|---|
| 1 | LLM 提供方 | Anthropic Claude | 对齐 Gimbal `providers/anthropic` 约定 |
| 2 | 权限模型 | 直接改 state | 撤销靠现有 Ctrl+Z |
| 3 | 交互方式 | 侧边聊天面板 | 常驻右栏 · 可拖拽宽度 |
| 4 | MVP 范围 | 改字段 / 诊断 / 文本起手 | ❌ captures 自动生成 steps(留 v2) |
| 5 | 上下文 | draft state + schema/builder rules(必送) | captures 走按需工具(暂不做) · 无多轮记忆 |
| 6 | 响应方式 | SSE 流文本 + 一次提交字段 | tool_calls 收齐后 patch state |
| 7 | 配置入口 | UI Settings 模态(覆盖 env) | API key / Base URL / Model 三个字段 |
| 8 | Model 输入 | 文本框(非下拉) | 支持自定义模型名 + 内部代理别名 |

---

## 3. 架构

### 3.1 数据流

```
浏览器(4-Tab 配置器 + 侧边聊天面板)
  │  fetch (REST: 已有 + 新增 ai/config × 2, ai/test)
  │  fetch + ReadableStream (SSE: ai/chat/stream)
  ▼
FastAPI 后端(prism.server · 扩展)
  ├ prism.ai.assistant.Assistant    ← 编排
  ├ prism.ai.tools.ToolRegistry      ← 9 个工具
  ├ prism.ai.prompts.build_system_prompt
  └ prism.ai.providers.anthropic.AnthropicProvider
        │
        │  HTTPS (PRISM_ANTHROPIC_* 环境变量 / UI 覆盖)
        ▼
   Anthropic API(claude-sonnet-4-6 / opus-4-8 / haiku-4-5)
```

### 3.2 边界 / 关键约束
- **API key 仅 session 内存**,关浏览器即丢,不写盘
- **每个 session 独立 ai_config**,多 Tab 同时打开互不干扰
- **工具直接改 server 的 `sessions[sid].draft`**,已有 `GET /api/draft/{sid}` 自动同步前端
- **整轮 LLM 一个 snapshot**,任一 tool 失败回滚整轮,前端 Ctrl+Z 一键撤销

---

## 4. 后端模块结构(`prism/ai/*`)

### 4.1 文件树

```
D:\DD\PR1SM\prism\ai\
├── __init__.py             # 暴露 Assistant, AIConfig
├── config.py               # AIConfig Pydantic 模型 + env 加载
├── assistant.py            # Assistant.run() 编排
├── prompts.py              # system prompt 模板
├── tools.py                # ToolRegistry + 9 个内置 tools
├── streaming.py            # StreamEvent + SSE 格式化
├── errors.py               # AIError / ProviderError / ToolError / RateLimitError / ConfigError
└── providers/
    ├── __init__.py
    └── anthropic.py        # AnthropicProvider
```

### 4.2 模块职责

| 模块 | 职责 | 依赖 |
|---|---|---|
| `config.py` | `AIConfig(api_key?, base_url, model)`;`resolve(session_cfg)` 合并 env 默认 | os, dataclasses |
| `assistant.py` | `Assistant.run(sid, user_msg) -> AsyncIterator[StreamEvent]`;编排:load draft → 拼 system → 调 provider.stream → 累积 tool_calls → 执行 → yield | provider, tools, prompts, sessions |
| `prompts.py` | `build_system_prompt(draft: dict) -> str`;包含:角色 + schema 摘要 + builder 规则 + 当前 draft state;**纯函数**,由 assistant.py 传入 draft | schema |
| `tools.py` | `ToolRegistry` + `@register_tool` 装饰器;每个 tool = `(name, description, input_schema, fn(ctx, args) -> result)`;注册 9 个内置 tools | json, builder, schema |
| `streaming.py` | `StreamEvent(type, payload)` dataclass;`sse_encode(event) -> str` 输出 `event:<type>\ndata:<json>\n\n` | json, dataclasses |
| `providers/anthropic.py` | `AnthropicProvider(ai_config, tools)`;`async stream(msgs) -> AsyncIterator[(text_delta \| tool_use_block)]`;内部 `AsyncAnthropic(api_key, base_url)` | anthropic SDK |
| `errors.py` | 异常层次:AIError → ProviderError / ToolError / ConfigError / RateLimitError;每类带 status_code,SSE 流中转 `{type:'error', code, message}` | — |
| `server.py` 改动 | +4 个端点(无业务逻辑,只做路由 + SSE 包装) | ai.assistant, ai.streaming |

### 4.3 Assistant.run 时序

```python
async def Assistant.run(sid, user_msg) -> AsyncIterator[StreamEvent]:
    draft = sessions[sid]["draft"]                         # 1. 读当前 draft
    sys_prompt = build_system_prompt(draft)                # 2. 拼 system (schema + builder + draft)
    messages = [{"role": "user", "content": user_msg}]

    async for event in provider.stream(                    # 3. 调 Anthropic,流式拿
        model=ai_config.model,
        system=sys_prompt,
        tools=tool_registry.as_anthropic_tools(),
        messages=messages,
    ):
        if event.type == "text_delta":
            yield StreamEvent("text", event.content)       # 4. 文本 delta → SSE
        elif event.type == "tool_use":
            yield StreamEvent("tool_call", event.input)    # 5. tool_call → SSE
            tool_results.append(event)

    # 6. 流结束,执行所有 tool_use
    for tu in tool_results:
        try:
            result = await tool_registry.execute(tu, ctx={"sid": sid})
            yield StreamEvent("tool_result", {"name": tu.name, "ok": True, "result": result})
        except ToolError as e:
            yield StreamEvent("tool_result", {"name": tu.name, "ok": False, "error": str(e)})

    # 7. 整轮结束
    yield StreamEvent("done", {"changes": [...], "tokens_in": ..., "tokens_out": ...})
```

---

## 5. REST + SSE API 契约

### 5.1 端点总览

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | /api/ai/config | 读取当前 session 的 AI 配置(key 永远不返回) |
| POST | /api/ai/config | 更新配置,留空字段保持原值 |
| POST | /api/ai/test | 用当前 config ping 一次,验证连通 |
| POST | /api/ai/chat/stream | SSE 流,LLM 一次完整对话 |

### 5.2 GET /api/ai/config

**Request**: 无 body

**Response 200 OK**:
```json
{
  "source": "session" | "env",
  "base_url": "https://api.anthropic.com",
  "model": "claude-sonnet-4-6",
  "has_key": true,
  "env": {
    "base_url": "https://api.anthropic.com",
    "model": "claude-sonnet-4-6",
    "has_key": false
  }
}
```

### 5.3 POST /api/ai/config

**Request**:
```json
{
  "api_key": "sk-ant-..." | null,
  "base_url": "https://..." | null,
  "model": "claude-..." | null
}
```
`null` = 清除 session 覆盖,回 env。

**Response 200 OK**:
```json
{ "status": "ok", "source": "session" }
```

**副作用**: `sessions[sid]["ai_config"] = AIConfig(...)`,仅内存不持久化。

**错误**: 422 参数校验失败(base_url 不是 http(s) / model 非空)。

### 5.4 POST /api/ai/test

**Request**: 无 body(用当前 session config + env 默认)

**Response 200 OK**:
```json
{
  "ok": true | false,
  "model": "claude-sonnet-4-6",
  "latency_ms": 320,
  "error": null | "auth_invalid_key" | "model_not_found" | "network_error" | "rate_limited"
}
```

后端发最小请求 "Hi"(max_tokens=8),计 latency。

### 5.5 POST /api/ai/chat/stream (SSE)

**Request**:
```json
{ "message": "把 m-name 改成 订单到应收", "sid": "sc_payment_flow" }
```

**Response Headers**:
```
Content-Type: text/event-stream
Cache-Control: no-cache
X-Accel-Buffering: no
```

**SSE 事件流**:

```
event: hello
data: {"ts": 1700000000, "draft_hash": "abc123"}

event: text
data: {"content": "好的,我把"}

event: text
data: {"content": " m-name 改为"}

event: tool_call
data: {"name": "update_draft_field", "input": {"path": "meta.name", "value": "订单到应收"}}

event: tool_result
data: {"name": "update_draft_field", "ok": true, "result": {"changed": true, "path": "meta.name"}}

event: done
data: {"changes": [{"path": "meta.name", "old": "", "new": "订单到应收"}],
       "tokens_in": 1240, "tokens_out": 280, "duration_ms": 3210}
```

错误统一为 `event: error`:
```
event: error
data: {"code": "provider_error", "message": "API key 无效", "recoverable": false}
```

前端关闭 fetch ReadableStream = 中断 LLM 调用。

### 5.6 SSE 事件类型

| 事件 | data.payload | 前端处理 |
|---|---|---|
| hello | `{ts, draft_hash}` | 显示"思考中..." |
| text | `{content}` | 追加到当前气泡(流式) |
| tool_call | `{name, input}` | 追加 ⚙ 工具调用日志(展开态) |
| tool_result | `{name, ok, result?, error?}` | 日志变绿 ✅ 或红 ❌ |
| done | `{changes, tokens_in, tokens_out, duration_ms}` | 刷新 draft,弹 Toast,收起日志 |
| error | `{code, message, recoverable}` | 气泡变红,弹错误,关闭流 |

---

## 6. Tool 工具目录

### 6.1 工具一览(9 个)

| # | name | 作用 | 频率 |
|---|---|---|---|
| 1 | update_draft_field | 改任意字段(按 dot-path) | 高 |
| 2 | append_user | 新增一个 user | 中 |
| 3 | remove_user | 删除一个 user(按 key) | 低 |
| 4 | append_resource | 新增一个 resource | 中 |
| 5 | remove_resource | 删除一个 resource(按 name) | 低 |
| 6 | append_step | 新增一个 step(完整 spec) | 中 |
| 7 | remove_step | 删除一个 step(按 id) | 低 |
| 8 | import_from_text | 从 markdown 批量填充 | 高 |
| 9 | diagnose_draft | 扫描 draft,返回问题清单 | 中 |

留 1 个扩展位(Anthropic 推荐 ≤10)。

### 6.2 通用约定

- 签名: `async def tool(ctx, args) -> dict`
- `ctx = {"sid": str, "ai_config": AIConfig}`
- 修改类工具完成后,内部 push 到 `sessions[sid]["history"]`,前端 Ctrl+Z 可撤销
- 返回值带 `changed: bool`,便于前端只对真正变化的部分更新 DOM
- 失败抛 `ToolError(status_code, message)`,被 `assistant.py` 转成 SSE `tool_result.ok=false`
- **dot-path 语法**: `"meta.name"` / `"services.tidb-test-service"` / `"users.codfish.password"` / `"tags[0]"`
- 不支持 wildcard (`*`),不支持创建新 key(创建用 `append_*`)

### 6.3 工具详情(3 个核心)

#### ① update_draft_field(path, value)

**Input schema**:
```json
{
  "path": "meta.name" | "description" | "module" | "services.tidb-test-service"
        | "users.codfish.password" | "timePolicy.kind" | "tags[0]" | "...",
  "value": <any>
}
```

**执行**:
1. 解析 path → `(parent_obj, key)`
2. `old_value = parent_obj[key]`
3. Pydantic 校验新值类型匹配 → 失败抛 `ToolError(422)`
4. `parent_obj[key] = value`
5. push history snapshot
6. return `{changed: true, path, old: old_value, new: value}`

**路径白名单**(防越权):`meta.* / services / users / resources / tags / timePolicy.* / retry.* / steps`,其他前缀(如 `_internal`, `__class__`)一律拒绝。

#### ⑥ append_step(step_spec)

**Input schema**:
```json
{
  "step": {
    "api": {"service": "tidb-test-service", "method": "POST", "path": "/api/orders",
            "headers": {"Authorization": "${auth.codfish.token}"}, "timeout": 30},
    "request": {"body": {"sku": "TEST-001", "qty": 1}},
    "strategy": [
      {"kind": "assertion", "target": "response_status", "operator": "eq", "expected": 200},
      {"kind": "extract", "expression": "$.data.order_id", "target": "order_id", "scope": "scenario"}
    ]
  }
}
```

**执行**:
1. `StepDraft(step=step_spec, enabled=True, add_status_assertion=True)`
2. 校验 → 失败抛 `ToolError(422)`
3. 生成 `step_id = uid("step")`
4. `sessions[sid].draft.steps.append(step)`
5. push history
6. return `{changed: true, step_id, index}`

#### ⑧ import_from_text(text, target)

**Input schema**:
```json
{ "text": "<markdown>", "target": "meta" | "services" | "users" | "steps" | "all" }
```

**执行**:
1. 调 LLM 第二次(`messages=[system_schema, {role:'user', content:text}]`),返回严格 JSON,符合 `prism.builder` 的 ScenarioDraft 形态
2. Pydantic 校验
3. 按 target merge 到 `sessions[sid].draft`
4. push history
5. return `{changed: true, summary: "导入 3 个 service / 2 个 user / 5 个 step"}`

**设计取舍**: 二次调 LLM 增加 latency(~3s)但保证结构准确。前端可禁用(import 按钮),流式显示进度。

### 6.4 事务性

整轮 LLM 一个 snapshot:
- `Assistant.run()` 开始前拍 `snapshot(sessions[sid].draft 当前状态)`
- 所有 tool_use 完成后,如果任一 tool 抛错 → 回滚整个 snapshot
- 全部成功 → 把这个 snapshot push 到 `sessions[sid]["history"]`
- 前端 Ctrl+Z → 触发已有 PUT /api/draft/{sid} 回滚

---

## 7. 前端集成

### 7.1 新增 / 改动文件

```
D:\DD\PR1SM\prism\static\
├── (已有)
│   ├── index.html         ← 改:挂载 #chat-panel 容器
│   ├── app.js             ← 改:增加 ~30 行(chat 钩子 + 字段高亮)
│   └── style.css          ← 改:增加 ~80 行(.chat-panel / .llm-flash / .ai-modal)
└── (新增)
    ├── chat.js            · 侧边聊天面板 · SSE 消费 · 工具日志 · 输入/取消
    └── ai-settings.js     · Settings 模态 · Test · Save · 加载/保存 config
```

挂载方式:在 `index.html` 底部加 `<script src="/static/chat.js" defer></script>` 和 `<script src="/static/ai-settings.js" defer></script>`。

### 7.2 chat.js 模块结构

```javascript
const Chat = (() => {
  let es = null;
  let curBubble = null;
  let toolLogs = [];
  let isStreaming = false;

  function init() {
    mountPanel();
    bindInput();       // Ctrl+Enter 发送 / Esc 取消
    bindSettings();    // ⚙ → Settings 模态
    bindDrag();        // 拖拽调整宽度
  }

  async function send(text) {
    isStreaming = true;
    curBubble = appendUserBubble(text);
    curBubble = appendAssistantPlaceholder();
    await streamChat(text);  // fetch + ReadableStream 解析 SSE
  }

  function cancel() {
    if (es) { es.abort(); es = null; }
    isStreaming = false;
    markBubbleCancelled(curBubble);
  }

  function handleEvent(evt) {
    if (evt.type === 'text')          appendText(curBubble, evt.content);
    else if (evt.type === 'tool_call')    appendToolLog(curBubble, evt);
    else if (evt.type === 'tool_result')  markToolLog(curBubble, evt);
    else if (evt.type === 'done')     finalizeBubble(curBubble, evt), triggerAppRefresh(evt.changes);
    else if (evt.type === 'error')    markBubbleError(curBubble, evt);
  }

  function triggerAppRefresh(changes) {
    window.prism?.refresh?.();
    for (const {path, old, new: nv} of changes) flashField(path, old, nv);
  }

  return { init, send, cancel };
})();
document.addEventListener('DOMContentLoaded', Chat.init);
```

### 7.3 字段高亮(.llm-flash)

```css
@keyframes flash {
  0%   { background-color: #fef9c3; border-color: #f59e0b; }
  60%  { background-color: #fef9c3; border-color: #f59e0b; }
  100% { background-color: transparent; border-color: #d1d5db; }
}
.llm-flash { animation: flash 2.5s ease-out; }
```

### 7.4 app.js 改动(最小侵入)

```javascript
window.prism = window.prism || {};

window.prism.refresh = async function() {
  await loadDraft();  // 复用现有函数,完整重新拉 + 渲染
};

window.prism.flashField = function(path, oldValue, newValue) {
  const MAP = {
    'meta.name':        () => document.getElementById('m-name'),
    'meta.description': () => document.getElementById('m-desc'),
    'meta.module':      () => document.getElementById('m-module'),
    'services':         () => document.querySelectorAll('[data-field="service-url"]'),
    'tags':             () => document.querySelectorAll('[data-field="tag"]'),
    // ... 后续按需扩展
  };
  const target = MAP[path]?.();
  if (!target) return;
  const el = Array.isArray(target) ? target[0] : target;
  el.classList.remove('llm-flash');
  void el.offsetWidth;  // 强制 reflow 重新触发动画
  el.classList.add('llm-flash');
};
```

### 7.5 键盘 / 交互

| 操作 | 快捷键 | 行为 |
|---|---|---|
| 发送 | Ctrl+Enter | 在输入框时发送(流式开始) |
| 取消 | Esc | 流式进行中按 Esc → 中断 LLM 调用 |
| 撤销 | Ctrl+Z | 撤销整轮 LLM 改动(后端 snapshot) |
| 重做 | Ctrl+Y | 重做 |
| 折叠/展开工具日志 | 点击日志标题 | 默认折叠,展开看 tool_call input |
| 调整面板宽度 | 拖左侧边界 | 250~500px,记 localStorage |
| 关闭面板 | 右上 ✕ | 整个 chat-panel 隐藏,顶栏多一个 🤖 按钮可重开 |

### 7.6 布局

- 默认宽 340px,占右侧
- 头部固定:🤖 + 模型 badge + ⚙ Settings + ✕ 关闭
- 中间对话流: flex:1, overflow-y:auto
- 底部固定: 输入 textarea (rows=2) + 发送按钮(流式时变"取消") + 状态条(tokens in/out)
- 响应式: 窗口 < 1200px → 自动收到 280px; < 900px → 折叠成浮动按钮
- 主题色: 沿用 `#a78bfa`(紫色),与现有 prism 配色一致

---

## 8. 安全

| 风险 | 措施 |
|---|---|
| API key 泄露 | 只存 `sessions[sid].ai_config` 内存;写日志前脱敏;`GET /api/ai/config` 只回 `has_key: bool`;单测断言"任何含 'sk-ant-' 的字符串不出现在 HTTP response / log / SSE event" |
| System prompt 注入 | system prompt 与 user message 严格分离(Anthropic SDK 天然支持);user 输入只放进 `messages[].content`,不参与 system prompt 拼装;tool input 由 LLM 产生但执行前 Pydantic 校验 + dot-path 白名单 |
| Path 越权 | `update_draft_field` 解析 path 后,只允许白名单前缀:`meta.* / services / users / resources / tags / timePolicy.* / retry.* / steps`;敏感前缀(`_internal`, `__class__`)一律拒绝;数组索引必须是整数,字符串 / 负数 / 越界全部抛 ToolError |
| CORS / 同源 | 后端不额外放开 CORS,浏览器同源访问;nginx 暴露时强制 https + 不转发 Authorization 头 |
| 数据外泄 | 出网只到配置的 base_url;draft state / captures 不持久化;文档明确写:draft 里的 password / token 字段会进 system prompt → 出网到 LLM,用户自己评估 |

---

## 9. 错误处理

| 失败位置 | 错误类型 | 处理 |
|---|---|---|
| Test 端点 | `auth_invalid_key` | 返回 ok=false,前端 Test 按钮下显示红字"API key 无效" |
| SSE 流(LLM) | `provider_error` | SSE `event:error` · code=provider_error · 气泡变红 · 关闭流 |
| SSE 流(LLM) | `rate_limited` | 气泡显示"触发限流,等 30s 后重试" · 自动 1 次重试 · 仍失败则放弃 |
| SSE 流(LLM) | `network_error` | 前端 fetch 抛 AbortError → 气泡显示"已取消" |
| Tool 执行 | `validation_error` | 单条 tool_result.ok=false,日志变红,其余 tool 继续,整轮不中断 |
| Tool 执行 | `path_not_allowed` | 同上 · 日志显示"路径不允许: meta.__class__" |
| 整轮 LLM | `timeout (60s)` | 后端 `asyncio.wait_for` · 抛 ProviderError("timeout") → SSE error · 状态回滚到轮前 snapshot |
| config 未设 | `ConfigError("no_key")` | 首次 send → 后端 503 + 提示"请先在 ⚙ Settings 配置 API key" · 前端弹 Toast + 自动打开 Settings |

---

## 10. 测试策略

| 层级 | 覆盖范围 | 工具 |
|---|---|---|
| 单元 | AIConfig resolve / ToolRegistry 9 个 tool / SSE formatter / 路径解析 + 白名单 | pytest + mock provider |
| 集成 | Assistant.run 用 MockProvider 模拟完整流(text delta + 2 个 tool_use + done),验证 SSE 事件顺序 | pytest-asyncio + 自写 FakeProvider |
| 契约 | 4 个 HTTP 端点的 request/response/error schema | fastapi TestClient |
| 真实 LLM | 1 个 smoke test:用 haiku 模型发"改 name 为 test",断言 API 200 + draft.name == "test" + tokens_out > 0 | pytest + `ANTHROPIC_API_KEY` env,默认 skip |
| 前端 | chat.js SSE 解析(`parseSSE`) / ai-settings.js 表单校验 / app.js flashField path 映射 | vitest + jsdom |
| E2E | 手工 checklist:<br>① 配 key → Test 通<br>② 发"改 name"→ draft 变 → Ctrl+Z 还原<br>③ 发"加 user"→ 列表追加<br>④ Esc 取消<br>⑤ 改坏 path → 工具报错不崩<br>⑥ 断网 → 错误回显 | 人工 |

---

## 11. 性能 / 成本

- 每次 LLM 调用 system prompt ~10 KB(draft state 2-5 KB + schema 摘要 5-8 KB)
- sonnet 输入价 $3/MTok,典型一轮 ~$0.04
- 加 `cache_control: ephemeral`:schema 段标记,同一 session 内连续轮 schema 段命中缓存,折扣 90% → ~$0.01/轮
- 状态条始终显示 tokens_in/out,用户直观感受成本
- 单 session 单日调用上限: 暂不限,后续按需加(后端 dict 计数即可)
- 长时间空闲(>5min)session 自动清理 ai_config(避免内存泄漏)

---

## 12. 依赖

新增 requirements:
- `anthropic>=0.39.0` — 官方 SDK,带 AsyncAnthropic + Tool Use + streaming
- `sse-starlette>=2.0` — FastAPI SSE 响应封装(可选,也可用 StreamingResponse)

可选(测试):
- `pytest-asyncio>=0.23`
- `respx>=0.21` — mock httpx(anthropic SDK 底层用 httpx)

环境变量:
- `PRISM_ANTHROPIC_API_KEY` — 可选,UI 不填时用
- `PRISM_ANTHROPIC_BASE_URL` — 可选,默认 `https://api.anthropic.com`
- `PRISM_ANTHROPIC_MODEL` — 可选,默认 `claude-sonnet-4-6`

---

## 13. 后续 / 留 v2

- 多轮聊天记忆(sessions 内滑动窗口 20 轮)
- captures 自动生成 steps(MVP 范围外,留 v2)
- `get_draft_state` on-demand 工具(节省 system prompt token)
- 工具细分(如 `update_step_assertions` 单独工具,降低单 tool input 复杂度)
- 多 session 间 ai_config 持久化(目前每次开新 Tab 都要重配)
- 用户级使用量统计 / 配额

---

## 14. 开放问题

无(全部已确认)。