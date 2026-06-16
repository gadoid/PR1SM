"""prism ui_cli — 扩展子命令 ui / run / convert-scenario / doc2model。

为什么不直接改 prism/cli.py:
- 既有 cli.py 是 MVP 阶段产物,本模块只 *新增* 子命令,不修改既有 capture/convert。
- 通过 ``prism`` 的 typer app 直接挂载:``from prism.cli import app; app.add_typer(ui_app, name='ui')``

CLI 表:
    prism ui --web 8765 --proxy 8080
    prism run scenario.json
    prism convert-scenario captures.ndjson -o scenario.json
    prism doc2model --in captures.ndjson --service foo
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

# 直接 import 既有 app,挂载子命令(不修改 cli.py)
# 修复 python -m prism.cli 时的双模块问题:在 -m 模式下 cli.py 以 __main__ 跑,
# sys.modules['prism.cli'] 不存在,from prism.cli import app 会触发重新加载,
# 导致 ui 注册到影子 app 上。优先从 sys.modules['__main__'] 拿。
import sys as _sys
_main_mod = _sys.modules.get("__main__")
if _main_mod is not None and getattr(_main_mod, "__file__", None) and _main_mod.__file__.endswith("cli.py") and hasattr(_main_mod, "app"):
    root_app = _main_mod.app
else:
    from prism.cli import app as root_app
from prism import doc2model as doc2model_mod
from prism.builder import (
    AuthDraft,
    ScenarioDraft,
    StepDraft,
    build_scenario,
)
from prism.convert import convert_file, load_rules
from prism.recorder import Recorder, build_mitm_addon, event_from_dict

ui_app = typer.Typer(help="本地 UI / 转换 / 执行等扩展子命令", no_args_is_help=True)
root_app.add_typer(ui_app, name="ui")


# ────────────────────────────────────────────────────────────────────────────
# prism ui
# ────────────────────────────────────────────────────────────────────────────


@ui_app.command("serve")
def ui_serve(
    web: int = typer.Option(8765, "--web", help="Web UI HTTP 端口"),
    proxy: int = typer.Option(8080, "--proxy", "-p", help="mitmproxy 端口(代理客户端指向)"),
    no_proxy: bool = typer.Option(False, "--no-proxy", help="不拉起 mitmdump(只起 web)"),
    mitmdump: str = typer.Option("mitmdump", help="mitmdump 可执行路径"),
    out: Path = typer.Option(
        Path("captures.ndjson"), "--out", "-o",
        help="mitmdump 录制输出文件(传给 prism_out);相对路径以 CWD 为基准,会转绝对路径",
    ),
    proxy_filter: str = typer.Option(
        "/api/", "--filter", "-f",
        help="mitmproxy path 前缀过滤(传给 prism_filter)",
    ),
):
    """启动 prism 控制台:Web UI + 录制代理(可选)。"""
    # 1) 拉起 web(阻塞前台,Ctrl+C 退出)
    cmd: list[str] = [
        sys.executable, "-m", "uvicorn",
        "prism.server:app",
        "--host", "0.0.0.0",
        "--port", str(web),
    ]
    # 把 out 解析成绝对路径,避免 mitmdump 子进程的 CWD 与 prism 不一致
    out_abs = out if out.is_absolute() else (Path.cwd() / out).resolve()
    out_abs.parent.mkdir(parents=True, exist_ok=True)
    typer.echo(f"[prism] web   -> http://127.0.0.1:{web}")
    typer.echo(f"[prism] out   -> {out_abs}")
    if not no_proxy:
        typer.echo(f"[prism] proxy -> :{proxy}  filter={proxy_filter}")
    # 2) 拉起 mitmdump(后台,共享 in-process recorder 不可行 —— 用 HTTP 推回 web 即可)
    # 简化方案:mitmdump 写 NDJSON 到本进程,本进程读后 POST /api/captures/inject
    # 这里复用 prism/capture.py 的 addon(它走 mitmdump 进程),先保留这个:
    proxy_proc: Optional[subprocess.Popen] = None
    if not no_proxy:
        addon_path = Path(__file__).parent / "capture.py"
        pcmd = [mitmdump, "-s", str(addon_path), "-p", str(proxy), "-q",
                "--set", f"prism_filter={proxy_filter}",
                "--set", f"prism_out={out_abs.as_posix()}"]
        try:
            proxy_proc = subprocess.Popen(pcmd)
        except FileNotFoundError:
            typer.secho(f"[prism] 找不到 {mitmdump},Web 仍会启动,代理不会捕获", fg=typer.colors.YELLOW, err=True)
    try:
        raise SystemExit(subprocess.call(cmd))
    finally:
        if proxy_proc is not None:
            proxy_proc.terminate()


@ui_app.command("convert-scenario")
def convert_scenario(
    source: Path = typer.Argument(..., help="capture 产出的 NDJSON 文件"),
    out: Optional[Path] = typer.Option(None, "--out", "-o"),
    rules: Optional[Path] = typer.Option(None, "--rules", "-r"),
    scenario_id: str = typer.Option("sc_new", "--id", help="scenarioId"),
    name: str = typer.Option("auto-scenario", "--name"),
    module: str = typer.Option("default", "--module"),
    services: str = typer.Option("", "--services", help='service→URL, 逗号分隔,如 "tidb-test-service=https://x/"'),
):
    """把捕获 NDJSON 一步合成为完整 GIMBAL Scenario JSON(不经 UI)。"""
    if not source.exists():
        typer.secho(f"[prism] 文件不存在: {source}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    rules_dict = load_rules(rules)
    raw_steps = convert_file(source, rules_dict)  # 既有 convert 产 step 片段
    # 转成 StepDraft(capture 字段塞整条 step,builder 会重做映射)
    # 简化:重新从 NDJSON 读原 capture,合成 StepDraft
    steps: list[StepDraft] = []
    with source.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            steps.append(StepDraft(capture=json.loads(line), enabled=True, add_status_assertion=True))
    svc_map: dict[str, str] = {}
    for kv in services.split(","):
        kv = kv.strip()
        if "=" in kv:
            k, v = kv.split("=", 1)
            svc_map[k.strip()] = v.strip()
    draft = ScenarioDraft(
        scenario_id=scenario_id, name=name, description=f"auto-generated from {source.name}",
        module=module, services=svc_map, steps=steps,
    )
    scenario = build_scenario(draft)
    payload = json.dumps(scenario, ensure_ascii=False, indent=2)
    if out:
        out.write_text(payload + "\n", encoding="utf-8")
        typer.echo(f"[prism] -> {out}  ({len(scenario['steps'])} steps)", err=True)
    else:
        sys.stdout.write(payload + "\n")


@ui_app.command("run")
def run_scenario(
    scenario_file: Path = typer.Argument(..., exists=True),
    framework_root: Optional[Path] = typer.Option(None, "--framework", help="gimbal 项目根"),
):
    """调用 gimbal 框架执行一份 scenario JSON。

    实现:把 gimbal/src 加入 PYTHONPATH,执行 ``python -m gimbal <scenario>``。
    如果 gimbal 还没提供 __main__ 子命令,这里给出友好失败。
    """
    fw = framework_root or Path(__file__).resolve().parent.parent / "Gimbal" / "Gimbal"
    src = fw / "src"
    if not src.exists():
        typer.secho(f"[prism] 找不到 gimbal src: {src}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    env = dict(**__import__("os").environ)
    env["PYTHONPATH"] = str(src) + ";" + env.get("PYTHONPATH", "")
    # 兜底入口
    cmd = [sys.executable, "-m", "gimbal", str(scenario_file)]
    typer.echo(f"[prism] exec {' '.join(cmd)}  (PYTHONPATH={src})")
    raise SystemExit(subprocess.call(cmd, env=env))


@ui_app.command("doc2model")
def doc2model_cmd(
    source: Optional[Path] = typer.Option(None, "--in", help="NDJSON/JSON 文件"),
    source_dir: Optional[Path] = typer.Option(None, "--in-dir", help="目录"),
    service: str = typer.Option(..., "--service"),
    method: str = typer.Option("GET", "--method"),
    path: str = typer.Option("/", "--path"),
    out_dir: Path = typer.Option(Path("generated"), "--out-dir", "-o"),
    into_registry: bool = typer.Option(False, "--into-registry", help="写入 ModelRegistry/<service>/"),
    required_ratio: float = typer.Option(0.8, "--required-ratio"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """推断 NDJSON/JSON 样本的 Pydantic 模型代码。"""
    argv = [
        "--service", service, "--method", method, "--path", path,
        "--out-dir", str(out_dir), "--required-ratio", str(required_ratio),
    ]
    if source:
        argv += ["--in", str(source)]
    elif source_dir:
        argv += ["--in-dir", str(source_dir)]
    else:
        typer.secho("[prism] --in 或 --in-dir 二选一必填", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    if into_registry:
        argv += ["--into-registry"]
    if dry_run:
        argv += ["--dry-run"]
    raise SystemExit(doc2model_mod.main(argv))


# ── 保留一条隐藏的 "init" 模板,方便 UI 用户从 CLI 起手
@ui_app.command("init")
def init_template(
    path: Path = typer.Argument(Path("prism-draft.json")),
):
    """生成一份 UI 草稿模板(含空 captures + 默认 config),供 ``prism ui`` 之外的离线使用。"""
    template = {
        "scenario_id": "sc_new",
        "name": "新用例",
        "description": "",
        "module": "default",
        "priority": 1,
        "author": "prism",
        "owner": "prism",
        "tags": ["smoke"],
        "version": "1.0.0",
        "services": {},
        "users": [],
        "time_policy_kind": "record",
        "time_policy_seconds": 60,
        "step_ids": [],
        "captures": [],
    }
    path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    typer.echo(f"[prism] -> {path}")
