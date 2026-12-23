"""Screenshot a local page containing real command output, never fabricated terminal output."""

import argparse
import html
import json
import os
import subprocess
import sys
from types import SimpleNamespace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import sha256_file, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    parser.add_argument("--title")
    parser.add_argument("--meaning")
    parser.add_argument("--rerender", action="store_true", help="Render retained real logs again; do not rerun the command")
    parser.add_argument("--limitation", default="工程验证记录；不是正式 CORD 训练成绩。")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not command and not args.rerender:
        parser.error("A real command is required after --")
    directory = ROOT / "evidence" / args.id
    if args.rerender:
        metadata = json.loads((directory / "record.json").read_text(encoding="utf-8"))
        if sha256_file(directory / "output.log") != metadata["log_sha256"]:
            raise RuntimeError("Retained command output changed; refusing to rerender.")
        command = metadata["command"]
        started, ended = metadata["started_at"], metadata["finished_at"]
        args.title, args.meaning, args.limitation = metadata["title"], metadata["meaning"], metadata["limitation"]
        completed = SimpleNamespace(stdout=(directory / "output.log").read_text(encoding="utf-8"), returncode=metadata["exit_code"])
    else:
        if not args.title or not args.meaning:
            parser.error("--title and --meaning are required for a new record")
        directory.mkdir(parents=True, exist_ok=False)
        started = datetime.now(timezone.utc).isoformat()
        environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", COLUMNS="110")
        completed = subprocess.run(command, cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        ended = datetime.now(timezone.utc).isoformat()
        (directory / "output.log").write_text(completed.stdout, encoding="utf-8")
        metadata = {"title": args.title, "meaning": args.meaning, "limitation": args.limitation,
                    "command": command, "started_at": started, "finished_at": ended,
                    "exit_code": completed.returncode, "log_sha256": sha256_file(directory / "output.log"),
                    "capture_type": "headless_browser_screenshot_of_actual_command_record"}
        write_json(directory / "record.json", metadata)
    # The page explicitly identifies itself as a command record, not a desktop/terminal capture.
    display = (completed.stdout if len(completed.stdout) <= 18000 else completed.stdout[:4000] +
               "\n[中间输出省略；完整原始输出见 output.log]\n" + completed.stdout[-12000:])
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{title}</title>
<style>*{{box-sizing:border-box}}body{{margin:0;padding:38px 48px;background:#eef2f7;color:#18263b;font:17px/1.55 'Microsoft YaHei',sans-serif}}
.card{{background:white;border:1px solid #d4dce7;border-radius:16px;padding:28px 32px}}h1{{margin:8px 0 18px;font-size:28px}}
.label{{color:#426793;font-weight:bold;font-size:14px;letter-spacing:1px}}.status{{float:right;color:{color};font-weight:bold}}
.meta{{color:#526078;font-size:14px}}.meaning{{padding:13px 16px;background:#edf5ff;border-radius:8px;margin:18px 0}}
code{{overflow-wrap:anywhere}}pre{{white-space:pre-wrap;word-break:break-word;background:#132238;color:#e4eefb;padding:22px;border-radius:10px;font:14px/1.5 Consolas,'Microsoft YaHei',monospace}}
.note{{border-left:4px solid #c38a2d;padding:10px 14px;background:#fff8e8;margin-top:18px}}</style>
<div class="card"><div class="label">成员 B · 实际命令运行记录 <span class="status">EXIT {code}</span></div><h1>{title}</h1>
<div class="meta">开始 UTC：{started}<br>结束 UTC：{ended}<br>截图类型：真实输出记录页面的浏览器截图</div>
<div class="meaning"><strong>本图含义：</strong>{meaning}</div><div><strong>执行命令：</strong><code>{command}</code></div>
<pre>{output}</pre><div class="note"><strong>适用范围：</strong>{limitation}</div>
<div class="meta">原始日志：output.log · SHA256：{digest}</div></div></html>""".format(
        title=html.escape(args.title), color="#14754a" if completed.returncode == 0 else "#b35c16",
        code=completed.returncode, started=started, ended=ended, meaning=html.escape(args.meaning),
        command=html.escape(subprocess.list2cmdline(command)), output=html.escape(display),
        limitation=html.escape(args.limitation), digest=metadata["log_sha256"])
    page_path = directory / "record.html"
    page_path.write_text(page, encoding="utf-8")
    browsers = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")]
    browser = next((path for path in browsers if path.is_file()), None)
    if browser is None:
        raise RuntimeError("No Edge/Chrome available. HTML and real logs have been retained.")
    screenshot = directory / "screenshot.png"
    profile = ROOT / ".cache" / "evidence-browser" / args.id
    # Size derived from actual output so that the footer/limitations remain visible.
    height = min(9000, max(1000, 520 + 23 * len(display.splitlines())))
    capture = subprocess.run([str(browser), "--headless", "--disable-gpu", "--no-first-run",
        "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
        "--hide-scrollbars", "--force-device-scale-factor=1", "--user-data-dir=" + str(profile),
        "--window-size=1440," + str(height), "--screenshot=" + str(screenshot), page_path.as_uri()],
        capture_output=True, timeout=60)
    if capture.returncode or not screenshot.is_file():
        raise RuntimeError("Browser capture failed; original logs and HTML have been retained.")
    metadata["screenshot_sha256"] = sha256_file(screenshot)
    metadata["captured_at"] = datetime.now(timezone.utc).isoformat()
    write_json(directory / "record.json", metadata, overwrite=True)
    explanation = "# {}\n\n- 开始（UTC）：{}\n- 结束（UTC）：{}\n- 命令：`{}`\n- 退出码：{}\n\n{}\n\n{}\n\n截图来自本地真实运行记录页面，未捕获个人桌面或已有浏览器会话。完整输出保存在 [output.log](output.log)，结构化记录见 [record.json](record.json)。\n\n![运行记录截图](screenshot.png)\n".format(
        args.title, started, ended, subprocess.list2cmdline(command), completed.returncode, args.meaning, args.limitation)
    (directory / "说明.md").write_text(explanation, encoding="utf-8")
    print(json.dumps({"evidence": str(directory), "exit_code": completed.returncode,
                      "screenshot": str(screenshot)}, ensure_ascii=False))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
