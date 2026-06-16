"""prism CLI — capture / convert 两个子命令。

CLI 只组织执行发起,不承载业务逻辑:
- capture: 拼装参数并拉起 mitmdump 子进程,addon 在 prism/capture.py
- convert: 调用 prism/convert.py 的纯函数,负责 IO 与出口
"""
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

from prism import capture as capture_module
from prism.convert import convert_file, load_rules

app = typer.Typer(
    name="prism",
    help="代理捕获 API 流量并转换为 GIMBAL step 片段。",
    no_args_is_help=True,
)


@app.command()
def capture(
    filter: str = typer.Option(
        "/api/", "--filter", "-f",
        help="path 前缀过滤,逗号分隔,如 /api/order,/api/user",
    ),
    out: Path = typer.Option(
        Path("captures.ndjson"), "--out", "-o", help="NDJSON 输出文件(追加写)",
    ),
    port: int = typer.Option(8080, "--port", "-p", help="代理监听端口"),
    mitmdump: str = typer.Option("mitmdump", help="mitmdump 可执行文件路径"),
):
    """启动捕获代理(包装 mitmdump),Ctrl+C 停止。"""
    addon_path = Path(capture_module.__file__)
    cmd = [
        mitmdump,
        "-s", str(addon_path),
        "-p", str(port),
        "--set", f"prism_filter={filter}",
        "--set", f"prism_out={out}",
        "-q",
    ]
    typer.echo(f"[prism] proxy on :{port}  filter={filter}  out={out}")
    typer.echo("[prism] 浏览器代理指向此端口,并信任 mitmproxy CA(http://mitm.it)")
    try:
        raise SystemExit(subprocess.call(cmd))
    except KeyboardInterrupt:
        typer.echo("\n[prism] stopped")
    except FileNotFoundError:
        typer.secho(
            f"[prism] 找不到 {mitmdump},请先 pip install mitmproxy",
            fg=typer.colors.RED, err=True,
        )
        raise typer.Exit(code=2)


@app.command()
def convert(
    source: Path = typer.Argument(..., help="capture 产出的 NDJSON 文件"),
    out: Optional[Path] = typer.Option(
        None, "--out", "-o", help="输出文件,缺省写 stdout",
    ),
    rules: Optional[Path] = typer.Option(
        None, "--rules", "-r", help="rules.yaml,缺省用内置规则(仅保留 Authorization)",
    ),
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


# 必须在装饰器之后、if __name__ 之前 import:
# - 放 if __name__ 里时,python -m prism.cli 模式下 ui_cli 的 from prism.cli import app
#   会拿到影子 app(因为 __main__ 和 prism.cli 在 sys.modules 是不同 key)
# - 放 import 顶部时,app 还没创建,ui_cli 拿不到
# - ui_cli.py 内部已优先从 sys.modules['__main__'] 拿 app,这里只需保证它在
#   capture/convert 注册完之后、app() 被调之前执行
import prism.ui_cli  # noqa: E402  -- 副作用:挂载 ui 子命令到 app


if __name__ == "__main__":
    app()
