# prism 测试用例

> 编制日期:2026-06-15
> 关联:[prism-requirements-checklist.md](prism-requirements-checklist.md)
> 执行方式:每条 TC 都可手工跑通(命令/curl/浏览器),并对应一段可重复的 smoke 脚本

测试用例编号与需求 ID 强对应:`TC-<需求ID首段>-<序号>`,便于追踪。

---

## TC-1 总体目标

### TC-1.1 服务可启动
- 前置:`pip install mitmproxy typer fastapi uvicorn pydantic pyyaml`
- 步骤:`python -m prism.cli ui serve --web 7890 --no-proxy`
- 预期:控制台打印 `[prism] web  -> http://127.0.0.1:7890`,浏览器 GET / 返回 200,HTML 包含 `<title>prism configurator</title>`

### TC-1.2 后端校验路径
- 步骤:`POST /api/build` body `{"scenario_id": "x", "name": ""}`(缺 name 必填)
- 预期:返回 422 / 抛 `ValidationError`,错误信息含 `meta.name`

### TC-1.3 端到端 round-trip
- 步骤:用合法 draft 调 `POST /api/build`,返回 JSON 喂给 `schema.Scenario.model_validate`
- 预期:无异常,`parsed.steps` 长度与 draft 一致

---

## TC-2 顶层布局

### TC-2.1 顶部徽章
- 步骤:浏览器打开 /,查看 `.prism-badge`
- 预期:含绿点 `.prism-status-dot` 和文字 "prism · captured"

### TC-2.2 scenarioId 只读
- 步骤:点击 `#m-sid` 试图输入
- 预期:`readonly` 属性生效,无法编辑

### TC-2.3 YAML 按钮
- 步骤:点击 `#yaml-toggle`
- 预期:页面弹出 modal/抽屉,显示当前 draft 的 YAML 序列化(`yaml.safe_dump`)

### TC-2.4 4 个 Tab
- 步骤:浏览器打开 /
- 预期:可见 `[元信息][配置][资源][Steps]`,初始 active = 元信息

### TC-2.5 Tab 高度
- 步骤:DOM 检视 `.tab.active` 与 `.tab:not(.active)`
- 预期:`active` 高度 34px,inactive 26px

### TC-2.6 Tab 主题色
- 步骤:检视四个 Tab 的 `border-bottom-color`
- 预期:紫 #c4b5fd / 绿 #86efac / 黄 #fde68a / 蓝 #93c5fd

### TC-2.7 卡片堆叠
- 步骤:检视 `.page` 元素的 class
- 预期:当前 active 之外有 `.behind-1` / `.behind-2` / `.behind-3`,transform 依次递增

### TC-2.8 切换时重编号
- 步骤:从 Tab 1 切到 Tab 3
- 预期:之前 Tab 1 变成 `.behind-3`,Tab 3 变成 `.active`,transform 重排

---

## TC-3 Page 01 — Meta

### TC-4.1.1 name 编辑
- 步骤:输入 name=`新用例 V2`,点 "生成 Scenario"
- 预期:JSON `meta.name == "新用例 V2"`

### TC-4.1.2 description min-height
- 步骤:检视 `#m-desc` 元素
- 预期:computed `min-height: 52px`

### TC-4.1.3 module 宽
- 步骤:检视 `#m-module`
- 预期:computed `width: 150px`

### TC-4.1.4 priority 选项
- 步骤:检视 `#m-priority`
- 预期:`<select>` 含 `<option>1</option><option>2</option><option>3</option>`

### TC-4.1.5 author / owner
- 步骤:分别输入 "alice" / "bob"
- 预期:导出 `meta.author == "alice"`,`meta.owner == "bob"`

### TC-4.1.6 tags pill 编辑
- 步骤:
  1. 焦点进 `#m-tags` 输入框,输入 `smoke` 回车
  2. 输入 `settlement,` 逗号
  3. 点击 `regression` pill 的 ×
- 预期:
  - pill 列表依次出现 `smoke`、`settlement`
  - × 按钮能删除对应 pill
  - 导出 `meta.tags == ["smoke", "settlement"]`

### TC-4.1.7 version
- 步骤:检视 `#m-version`
- 预期:`value="1.0.0"`,computed `width: 90px`

### TC-4.1.8 expire toggle
- 步骤:点击 `#m-expire` 切换
- 预期:toggle 视觉切换,导出 `meta.expire` 在 `true`/`false` 之间变化

### TC-4.1.9 requirementRef
- 步骤:输入 `REQ-123, REQ-456`
- 预期:导出 `meta.requirementRef == [{ref: "REQ-123"}, {ref: "REQ-456"}]`

### TC-4.1.10 必填红点
- 步骤:检视所有必填字段 label
- 预期:`.req::before` 显示 4×4px 红圆点(`#e24b4a`)

---

## TC-4 Page 02 — Config

### TC-4.2.1 Services KV 增删改
- 步骤:
  1. 点 "添加 service",输入 alias=`tidb-test-service`,URL=`https://fin-tidb.21eflag.com/`
  2. 再添加一个
  3. 删除第一个
- 预期:对应 3 个动作后,`config.services` 字典与 DOM 同步

### TC-4.2.2 Users 蓝色子卡片
- 步骤:检视 `.user-block`
- 预期:`background` 含蓝色调色板,`border-radius: 9px`,内含 5 个字段 label

### TC-4.2.3 User 完整字段
- 步骤:添加一个 user,逐字段输入
- 预期:每个字段都能编辑,且 `password` 默认 `type=password`,可点击眼睛切换显示

### TC-4.2.4 timePolicy.kind 三选一
- 步骤:检视 `#tp-kind`
- 预期:`<option>record</option><option>realtime</option><option>freeze</option>`

### TC-4.2.5 retry toggle
- 步骤:关闭 toggle → 打开 toggle
- 预期:导出 `config.retry` 在 `null` 与 `{kind: "retry_policy", maxAttempts: 1, ...}` 之间切换

### TC-4.2.6 setup / teardown
- 步骤:输入 `setup_ref_db, setup_ref_seed`
- 预期:导出 `config.setup == [{kind: "setup_ref", ref: "setup_ref_db"}, ...]`

---

## TC-5 Page 03 — Resource

### TC-4.3.1 资源网格
- 步骤:检视 `.resource-grid`
- 预期:`grid-template-columns: 1fr 1fr`,4 个块,标题分别是 DB 接入 / Mock 接口 / 文件上传 / 变量

### TC-4.3.2 空态提示
- 步骤:页面初始
- 预期:网格下显示"prism 暂未检测到预解析资源,请手动添加。"

### TC-4.3.3 资源块编辑
- 步骤:点 "DB 接入" 块
- 预期:网格下追加空白 `.auth-blk` 风格子卡,可在内编辑

### TC-4.3.4 资源导出
- 步骤:在子卡里填入 name=`db1`, image=`postgres:13`, config=`{"port":5432}`, portMapping=`{5432: 5432}`
- 预期:导出 `resource.db1.kind == "mock"`,`image` / `config` / `portMapping` 字段与填入一致

---

## TC-6 Page 04 — Steps

### TC-4.4.1 Step 卡片默认展开
- 步骤:勾选 2 条 capture,点 "生成 Scenario"
- 预期:出现 2 张 `.step-card`,第 1 张 `.expanded`,第 2 张折叠

### TC-4.4.2 卡片头
- 步骤:检视 `.step-card .method-pill`
- 预期:背景色与文档一致(GET 绿底/POST 紫底/...)

### TC-4.4.3 Sub-Tab
- 步骤:点开 Step 1
- 预期:内部出现 `[API][Request][Strategy]` 3 个 Sub-Tab,默认 active API

### TC-4.4.4 API Sub-Tab 可编辑
- 步骤:把 service 改为 `custom-svc`,method 改为 `PUT`
- 预期:导出 Scenario 该 Step 的 `api.service / api.method` 同步

### TC-4.4.5 Request Sub-Tab
- 步骤:在 Request Sub-Tab 改 `body` 的 `customer_id` 为 `999`
- 预期:导出 `request.body.customer_id == 999`

### TC-4.4.6 Strategy 增删
- 步骤:在 Strategy Sub-Tab 点 "添加 assertion",target=`response.data.id`,operator=`eq`,expected=`1`
- 预期:导出 `step.strategy` 多一条 assertion,字段值正确

### TC-4.4.7 新增 Step
- 步骤:点 "新增 Step",配 method=`GET`、path=`/health`
- 预期:Scenario 多一条 Step,且 `key` 形如 `1-health`(按位置编号)

### TC-4.4.8 Step key
- 步骤:检视第一条 step 的 `meta._step_key` 或 DOM `data-key`
- 预期:形如 `1-call_login` / `2-...` / 数字前缀 + 路径 slug

---

## TC-7 通用规范

### TC-5.1 字段行
- 步骤:检视 `.field-row`
- 预期:`grid-template-columns: 118px 1fr`

### TC-5.2 控件类 .fin
- 步骤:检视所有 `.fin` 元素
- 预期:共享 `padding: 6px 9px; border-radius: 7px`

### TC-5.3 hint
- 步骤:检视 `.hint`
- 预期:`font-size: 10px; color: var(--color-text-tertiary)`

### TC-5.4 卡片头
- 步骤:检视每个 `.card-head`
- 预期:含 `.eyebrow`(10px 大写)+ `.cicon`(30×30)+ `h2`

### TC-5.5 Tag pill 颜色
- 步骤:检视 `.tag-pill`
- 预期:`background: #ede9fe; color: #5b21b6`

### TC-5.6 红圆点
- 步骤:检视 `.req::before`
- 预期:4×4px,color `#e24b4a`

### TC-5.7 强调色
- 步骤:检视 `--accent`
- 预期:`#4338ca`

---

## TC-8 API 契约

### TC-7.1 默认端口
- 步骤:`python -m prism.cli ui serve`(无参数)
- 预期:启动日志含 `http://127.0.0.1:7890`

### TC-7.2 GET draft
- 步骤:
  1. 浏览器进入 `/configure?session=abc`
  2. JS 自动 `GET /api/draft/abc`
  3. 服务端返回 session 关联的 draft JSON
- 预期:返回 200,`Content-Type: application/json`,body 形如 `{"scenario_id":"sc_xxx", "meta":{...}}`

### TC-7.3 POST export
- 步骤:
  1. 客户端调 `POST /api/draft/abc/export` body 包含完整 draft + 字段值(可能含 password)
  2. 服务端写文件,返回 `{path: "..."}`
- 预期:返回 200,body `{"path": "/abs/.../sc_xxx.yaml"}`

### TC-7.4 GET /configure
- 步骤:`curl http://127.0.0.1:7890/configure?session=abc`
- 预期:200,HTML 内容与 `/` 一致(包含 session 参数感知)

### TC-7.5 字段必填校验
- 步骤:`POST /api/draft/abc/export` body 缺 `meta.name`
- 预期:422,`{"error": "meta.name 必填"}`

### TC-7.6 password 占位
- 步骤:export 流程里 password 字段值为 `"<REDACTED>"`
- 预期:导出文件不写明文,仅占位

---

## TC-9 CLI

### TC-CLI-1 ui serve
- 步骤:`python -m prism.cli ui serve --web 7890 --no-proxy`
- 预期:web 进程启动并阻塞前台

### TC-CLI-2 capture
- 步骤:`python -m prism.cli capture -f /api/ -o captures.ndjson -p 8080`
- 预期:mitmdump 启动并阻塞前台,Ctrl+C 后 captures.ndjson 存在

### TC-CLI-3 build-draft
- 步骤:`python -m prism.cli ui build-draft --in captures.ndjson --session abc`
- 预期:落盘 `<tmp>/prism-draft-abc.json`

### TC-CLI-4 export
- 步骤:`python -m prism.cli ui export --in draft.json --out scenario.yaml`
- 预期:落盘 `scenario.yaml`,内容是合法 YAML,可被 `yaml.safe_load` 解析

### TC-CLI-5 doc2model
- 步骤:`python -m prism.cli ui doc2model --in captures.ndjson --service foo --out-dir /tmp/gen`
- 预期:`/tmp/gen/foo/models.py` 存在,内容含 `class AutoRequest` 与 `class AutoResponse`

### TC-CLI-6 run
- 步骤:`python -m prism.cli ui run scenario.yaml`
- 预期:子进程 `python -m gimbal scenario.yaml` 拉起

---

## TC-10 doc2model

### TC-D2M-1 model_config
- 步骤:生成 `models.py`,检视 `class AutoRequest`
- 预期:`model_config = ConfigDict(extra='forbid', str_strip_whitespace=False, coerce_numbers_to_str=False, use_enum_values=False)`

### TC-D2M-2 Optional
- 步骤:用出现率 0.5 的字段(单条样本)生成
- 预期:该字段标注 `Optional[...]`

### TC-D2M-3 嵌套
- 步骤:用含 list[dict] 的样本生成
- 预期:出现 `class AutoRequestXxxItem` 嵌套类 + `list[AutoRequestXxxItem]`

### TC-D2M-4 --into-registry
- 步骤:带 `--into-registry` 跑
- 预期:`D:\PR1SM\ModelRegistry\<service>\<endpoint>.py` 被创建

### TC-D2M-5 导入并校验
- 步骤:把生成的 .py 临时 import 一下,造一条样本跑 `model_validate`
- 预期:无 `TypeError`,无 `ValidationError`

---

## TC-11 集成

### TC-INT-1 schema 校验
- 步骤:故意构造 `strategy` 元素缺 `target`
- 预期:builder 抛 `ValidationError`

### TC-INT-2 JSON 同构
- 步骤:对比 `builder.build_scenario(draft).keys()` 与 `e2e_gimbal.json.keys()`
- 预期:完全相同(`kind/scenarioId/meta/config/resource/steps`)

### TC-INT-3 YAML 导出
- 步骤:export 选 YAML
- 预期:导出文件可用 `yaml.safe_load` 解析,且与对应 JSON 字段语义等价

### TC-INT-4 doc2model 契约
- 步骤:把生成 models 喂给 `ModelRegistry.spec._assert_safe_model`
- 预期:不抛 `TypeError`

### TC-INT-5 不修改既有
- 步骤:列 `D:\PR1SM\prism\capture.py / convert.py / cli.py / __init__.py` mtime
- 预期:全部保持 2026-06-15 之前(本次任务只新增)

---

## Smoke 脚本

`docs/run-prism-smoke.py`(本次实现一并提交)会按顺序执行下列子集,30 秒内跑完:

1. TC-INT-2 JSON 同构
2. TC-D2M-1 model_config
3. TC-D2M-5 导入并校验
4. TC-1.2 后端校验路径
5. TC-7.4 GET /configure(无 session 时回退到 /)
6. TC-7.3 export
7. TC-1.3 round-trip

不通过则退出码 1,任意服务启动失败则跳过对应 TC。
