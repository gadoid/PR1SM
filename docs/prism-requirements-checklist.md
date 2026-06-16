# prism 需求一致性检查文档

> 编制日期:2026-06-15
> 依据:`D:\PR1SM\GIMBAL Scenario配置器 功能设计文档.docx`(v1.0.0)+ `D:\PR1SM\e2e_gimbal.json` + `D:\PR1SM\schema\README.md`
> 范围:覆盖 `D:\PR1SM\prism\` 模块所有公共行为

每条需求按 **ID / 描述 / 文档依据 / 实现位置 / 验证方法** 列出,验收时逐条勾选。

---

## 1. 总体目标

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-1.1 | prism 是 GIMBAL Scenario 的可视化配置前端(基于 FastAPI 的 web UI) | docx §1 | [prism/server.py](../prism/server.py) | 浏览器访问 / 看到配置器 |
| REQ-1.2 | 接受 `ScenarioDraft` 草稿 JSON,用户可可视化编辑、生成、校验、导出为 GIMBAL Scenario | docx §1.1 | [prism/server.py:BuildRequest](../prism/server.py) | POST /api/build 输出 Scenario |
| REQ-1.3 | 服务端用 `schema.Scenario` 做 round-trip 校验,任何字段非法都 4xx | docx §1.1 (隐含) | [prism/builder.py:build_scenario](../prism/builder.py) | 故意构造非法字段应抛 ValidationError |

## 2. 顶层布局

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-2.1 | 顶部固定栏显示 prism 状态徽章(圆点+文字) | docx §2.1 | static/index.html `.prism-badge` | 视觉 |
| REQ-2.2 | 顶部显示当前 draft 的 scenarioId(只读) | docx §2.1 | index.html `#m-sid`(只读) | 视觉 |
| REQ-2.3 | 顶部有"只读 YAML"按钮,hover 弹出切换 | docx §2.1 | index.html `#yaml-toggle` | 视觉 |
| REQ-2.4 | 主体是 Notebook:Tab Row + Card Stack | docx §2.2 | index.html `.tab-row` + `.card-stack` | 视觉 |
| REQ-2.5 | 标签栏固定 4 个 Tab:元信息 / 配置 / 资源 / Steps | docx §2.2.1,§4 | static/app.js `TABS` 常量 | 点击切换 |
| REQ-2.6 | active 标签高 34px,inactive 26px,带 0.25s transition | docx §2.2.1 | style.css `.tab.active` | 视觉 |
| REQ-2.7 | 4 个 Tab 主题色:紫/绿/黄/蓝 | docx §2.2.1 | style.css `--tab-color-*` | 视觉 |
| REQ-2.8 | 卡片堆叠 520px 高,behind-1/2/3 三张卡片层叠 | docx §2.2.2 | style.css `.page.behind-1/2/3` | 视觉 |
| REQ-2.9 | 切换时 behind-1/2/3 自动重编号 | docx §3.2 | app.js `switchTo(idx)` | 行为 |

## 3. Page 01 — Meta

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-4.1.1 | name 输入框 | docx §4.1 | static/index.html `#m-name` | 编辑生成 Scenario 字段名 |
| REQ-4.1.2 | description textarea,min-height 52px | docx §4.1 | style.css `.fin.fta` | 视觉 |
| REQ-4.1.3 | module 输入框,宽 150px | docx §4.1 | style.css `#m-module` | 视觉 |
| REQ-4.1.4 | priority 下拉,选项 1/2/3 | docx §4.1 | static/index.html `#m-priority` | 选项数量 |
| REQ-4.1.5 | author / owner 双文本框 | docx §4.1 | index.html `#m-author/#m-owner` | 编辑 |
| REQ-4.1.6 | tags 是 pill 列表,Enter/逗号确认,× 删除 | docx §4.1.1 | static/app.js `tags-editor` | 行为 |
| REQ-4.1.7 | version 默认 1.0.0,宽 90px | docx §4.1 | index.html `#m-version` | 视觉 |
| REQ-4.1.8 | expire 是 Toggle,默认 false | docx §4.1 | index.html `#m-expire` | 切换/导出值 |
| REQ-4.1.9 | requirementRef 文本,placeholder `REQ-123, REQ-456` | docx §4.1 | index.html `#m-req` | 视觉 |
| REQ-4.1.10 | 必填字段(label 旁 4px 红圆点) | docx §5.3 | style.css `.req::before` | 视觉 |

## 4. Page 02 — Config

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-4.2.1 | Services 是 key-value 列表,每行 alias/URL/× | docx §4.2.1 | app.js `kv-services` | 增删改 |
| REQ-4.2.2 | Users 是蓝色子卡片 `.auth-blk` | docx §4.2.2 | style.css `.auth-blk` | 视觉 |
| REQ-4.2.3 | User 字段:url / username / password(type=password + 显示切换) / expires_in+单位"秒" / token_type | docx §4.2.2 | index.html `.user-block` | 字段齐 |
| REQ-4.2.4 | timePolicy.kind 下拉:record / realtime / freeze | docx §4.2.3 | index.html `#tp-kind` | 选项集合 |
| REQ-4.2.5 | retry 是 Toggle(null ↔ RetryPolicy) | docx §4.2.3 | index.html `#tp-retry` | 切换导出值 |
| REQ-4.2.6 | setup / teardown 文本(逗号分隔 ref) | docx §4.2.3 | index.html `#tp-setup/#tp-teardown` | 编辑 |

## 5. Page 03 — Resource

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-4.3.1 | 2×2 网格 4 类资源:Fixture/DB、Mock 接口、文件上传、Variable | docx §4.3.2 | index.html `.resource-grid` | 视觉 |
| REQ-4.3.2 | 默认空态提示"prism 暂未检测到预解析资源,请手动添加" | docx §4.3.1 | index.html `.empty-hint` | 视觉 |
| REQ-4.3.3 | 点击资源块追加空白 `.auth-blk` 子卡片 | docx §4.3.2 | app.js `add-resource-block` | 行为 |
| REQ-4.3.4 | 资源块最终序列化为 `Scenario.resource` 字典 | docx §4.3 | builder.py 接受 | 导出 Scenario 字段非空 |

## 6. Page 04 — Steps

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-4.4.1 | 每个 Step 是可折叠卡片(`.step-card`),默认第 1 张展开 | docx §4.4.1 | app.js `StepCard` | 视觉/行为 |
| REQ-4.4.2 | 卡片头:方法彩色 pill + 路径 + 折叠按钮 | docx §4.4.1 / §4.4.2 | style.css `.method-pill` | 视觉 |
| REQ-4.4.3 | 展开后是 Sub-Tab:API / Request / Strategy | docx §4.4.3 | app.js `StepSubTabs` | 行为 |
| REQ-4.4.4 | API Sub-Tab:service / method / path 可编辑 | docx §4.4.3 | index.html `.step-api` | 编辑 |
| REQ-4.4.5 | Request Sub-Tab:按 method 显示 params / body / headers,均可编辑 | docx §4.4.3 | index.html `.step-req` | 编辑 |
| REQ-4.4.6 | Strategy Sub-Tab:策略列表,type=assertion/extract/assign,可增删 | docx §4.4.4 | app.js `StrategyItem` | 行为 |
| REQ-4.4.7 | 列表底部"新增 Step"按钮 | docx §4.4.4 | index.html `#add-step` | 行为 |
| REQ-4.4.8 | step key 前缀用 `1-call_login` 形式 | docx §4.4.4 | builder.py `_step_key` | 导出 key |

## 7. 通用规范

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-5.1 | 字段 label 宽 118px,value flex 1,行间 0.5px 分隔 | docx §5.1 | style.css `.field-row` | 视觉 |
| REQ-5.2 | 输入控件 `.fin` 共享 padding/border-radius | docx §5.2 | style.css `.fin` | 视觉 |
| REQ-5.3 | hint 灰字 10px 提示 | docx §5.4 | style.css `.hint` | 视觉 |
| REQ-5.4 | 卡片头 eyebrow + 30×30 图标 + 标题 | docx §5.5 | index.html `.card-head` | 视觉 |
| REQ-5.5 | Tag 颜色 #ede9fe 底 / #5b21b6 字 | docx §4.1.1 | style.css `.tag-pill` | 视觉 |
| REQ-5.6 | 必填红圆点 4px #e24b4a | docx §5.3 | style.css `.req::before` | 视觉 |
| REQ-5.7 | 状态色 #22c55e,激活强调 #4338ca | docx §6.1 | style.css `--accent` | 视觉 |

## 8. 后端 API 契约(docx §7)

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-7.1 | 默认端口 7890 | docx §7.1 | prism/ui_cli.py ui serve | 启动日志 |
| REQ-7.2 | `GET /api/draft/{session_id}` 返回 ScenarioDraft JSON | docx §7.2 | server.py | curl |
| REQ-7.3 | `POST /api/draft/{session_id}/export` 返回 YAML/JSON 路径 | docx §7.2 | server.py | curl |
| REQ-7.4 | `GET /configure?session=xxx` 返回 HTML | docx §7.2 | server.py | curl |
| REQ-7.5 | 导出前字段必填校验,失败 422 | docx §7.3 | server.py | 故意缺 name 应报错 |
| REQ-7.6 | password 字段默认占位 `<REDACTED>`,用户确认后写实值 | docx §7.3 注 | server.py export | 导出文件不漏明文 |

## 9. CLI

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-CLI-1 | `prism ui serve` 启动 web 控制台 | docx §7.1 | ui_cli.py | 启动成功 |
| REQ-CLI-2 | `prism capture` 把 captures 写到指定路径 | docx §7.1 | capture.py (既有) | 落盘 NDJSON |
| REQ-CLI-3 | `prism ui build-draft` 把 captures 合成 ScenarioDraft 写到临时目录 | docx §7.1 | ui_cli.py | 落盘 draft.json |
| REQ-CLI-4 | `prism ui export` 把 draft 序列化为 Scenario(YAML/JSON) | docx §7.3 | ui_cli.py | 落盘 scenario.yaml |
| REQ-CLI-5 | `prism ui doc2model` 推断 Pydantic 模型 | docx §?（扩展需求） | ui_cli.py | 落盘 models.py |
| REQ-CLI-6 | `prism ui run` 调 gimbal 执行 | 扩展 | ui_cli.py | 进程拉起 |

## 10. doc2model

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-D2M-1 | 推断 Pydantic v2 BaseModel,带 `extra='forbid'` | spec.py §3.6 | doc2model.py | 生成的 model_config |
| REQ-D2M-2 | 字段出现率 < 阈值默认 `Optional` | doc2model 设计 | doc2model.py | 字段标注 |
| REQ-D2M-3 | 嵌套 dict / list[dict] 递归生成子 model | doc2model 设计 | doc2model.py | 嵌套类生成 |
| REQ-D2M-4 | 显式 `--into-registry` 才写 ModelRegistry | spec.py 安全约束 | doc2model.py | 行为 |
| REQ-D2M-5 | 生成的代码可直接 import + model_validate 通过 | spec.py §3.6 | doc2model.py | e2e 测试 |

## 11. 与 GIMBAL/ModelRegistry 集成

| ID | 描述 | 文档依据 | 实现位置 | 验证 |
|---|---|---|---|---|
| REQ-INT-1 | builder 用 `schema.Scenario` 校验 | schema README | builder.py | 非法输入抛 ValidationError |
| REQ-INT-2 | builder 导出的 JSON 与 e2e_gimbal.json 同构 | e2e_gimbal.json | builder.py | 字段名/层级一致 |
| REQ-INT-3 | 导出支持 YAML,与 framework_config.yaml 风格一致 | conf/framework_config.yaml | server.py | 格式可读 |
| REQ-INT-4 | doc2model 产物遵循 ModelRegistry 契约 | spec.py | doc2model.py | 校验不抛 TypeError |
| REQ-INT-5 | 不修改既有 prism/capture.py / convert.py / cli.py | 保护既有功能 | 新文件 | git diff 仅新增 |

---

## 验收矩阵

- **PASS**：所有 REQ-ID 在测试用例文档里都有对应 TC,实现位置标记存在,smoke test 通过
- **FAIL**：任一 REQ 无实现位置 / 无测试 / 测试不通过
