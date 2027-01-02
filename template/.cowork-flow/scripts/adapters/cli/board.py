#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`run board [flags]` — the read-only project-wide board view.

Modes (mutually exclusive): default terminal summary, `--json` snapshot,
`--html [path]` offline single-file report (default
`.cowork-flow/.runtime/board.html`, gitignored via the runtime self-ignore
file), and `--serve` minimal live mode. The command never writes anything
except the requested HTML snapshot file.
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from collections import Counter
from pathlib import Path
from typing import Callable

if __package__:
    from . import _bootstrap as _bootstrap  # noqa: F401
else:
    import _bootstrap  # noqa: F401

from adapters.cli.board_html import render_board_html
from adapters.cli.board_server import serve_board
from adapters.cli.task_support import Colors, colored
from infra.paths import (
    DIR_WORKFLOW,
    ensure_runtime_gitignore,
    get_developer,
    get_repo_root,
)
from services.project_board import build_project_board

DIR_RUNTIME = ".runtime"
DEFAULT_HTML_RELATIVE = f"{DIR_WORKFLOW}/{DIR_RUNTIME}/board.html"
COPY_UPDATE_COMMAND = "./.cowork-flow/run board --html"


def _archive_arg(value: str) -> int | None:
    if value == "all":
        return None
    try:
        limit = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("--archive 需要是 'all' 或非负整数") from None
    if limit < 0:
        raise argparse.ArgumentTypeError("--archive 需要是 'all' 或非负整数")
    return limit


def _port_arg(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("--port 需要 0-65535 的整数（0 = 自动分配）") from None
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("--port 需要 0-65535 的整数（0 = 自动分配）")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="board",
        description="只读项目全景看板（终端 / JSON / 单文件 HTML / 本地实时服务）。",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON 快照")
    parser.add_argument("--status", help="按状态过滤活动任务（如 planning / in_progress）")
    parser.add_argument("--mine", action="store_true", help="只看当前开发者的任务")
    parser.add_argument(
        "--archive",
        type=_archive_arg,
        default="20",
        help="归档任务显示条数：数字 / 0 关闭 / all 全量（默认 20）",
    )
    parser.add_argument(
        "--html",
        nargs="?",
        const="default",
        default=None,
        help="写出单文件 HTML（默认 .cowork-flow/.runtime/board.html）",
    )
    parser.add_argument("--open", action="store_true", dest="do_open", help="写出 HTML 后打开浏览器")
    parser.add_argument("--serve", action="store_true", help="启动本地只读实时看板服务")
    parser.add_argument("--port", type=_port_arg, default=None, help="--serve 端口（默认自动分配）")
    parser.add_argument("--no-open", action="store_true", dest="no_open", help="--serve 不自动打开浏览器")
    return parser


def _resolve_html_path(repo_root: Path, value: str | None) -> Path:
    if value in (None, "default"):
        return repo_root / DIR_WORKFLOW / DIR_RUNTIME / "board.html"
    path = Path(value)
    return path if path.is_absolute() else Path.cwd() / path


def _write_html(repo_root: Path, board: dict, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_runtime_gitignore(target)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_board_html(board, live=False))


def _task_line(card: dict, conflict_tag: str) -> str:
    name = colored(card["name"], Colors.BLUE)
    status = colored(f"[{card['status']}]", Colors.YELLOW)
    who = f" {card['assignee']}" if card.get("assignee") else ""
    return f"  - {name} {status}{who}{conflict_tag}"


def _evidence_summary(card: dict) -> str:
    evidence = card.get("evidence") or {}
    coverage = evidence.get("coverage")
    summary = f"证据 {coverage['withEvidence']}/{coverage['total']}" if coverage else ""
    counts = Counter(row["status"] for row in evidence.get("freshness", []))
    if not counts:
        return summary
    diagnostics = "，".join(f"{status} {count}" for status, count in sorted(counts.items()))
    return f"{summary or '证据变化'}（{diagnostics}）"


def render_terminal_board(board: dict) -> str:
    summary = board["summary"]
    lines = [
        f"项目看板  {board['projectName']} @ {board.get('currentBranch') or '(unknown)'}"
        f"  ({board['generatedAt']})",
        (
            f"活动 {summary['activeCount']}"
            f"  租约冲突 {summary['leaseConflicts']}"
            f"  依赖阻断 {summary['blockedCount']}"
            f"  归档 {summary['archivedShown']}/{summary['archivedTotal']}"
        ),
        "",
    ]
    if not board["active"]:
        lines.append("没有活动任务。用 ./.cowork-flow/run task next --run 创建并开工一个任务。")
    else:
        lines.append("活动任务:")
        for card in board["active"]:
            conflict = ""
            if card["leaseConflict"]:
                conflict = colored("  租约冲突: " + card["leaseConflict"], Colors.RED)
            lines.append(_task_line(card, conflict))
            facts = []
            acceptance = card["acceptance"]
            if acceptance["total"]:
                facts.append(f"AC {acceptance['checked']}/{acceptance['total']}")
            evidence = _evidence_summary(card)
            if evidence:
                facts.append(evidence)
            review = card.get("review") or {}
            if review.get("count"):
                latest = review.get("latest") or {}
                facts.append(f"复核 {latest.get('result')} ({review['count']} 轮)")
            else:
                facts.append("复核: 无")
            if card.get("blockedBy"):
                facts.append("阻断于 " + ", ".join(card["blockedBy"]))
            if card.get("goal"):
                goal = card["goal"].splitlines()[0]
                facts.append("目标: " + (goal[:80] + "…" if len(goal) > 80 else goal))
            lines.append("      " + " · ".join(facts))
            lines.append(f"      路径: {card['taskPath']}")
    if board["archived"]:
        lines.append("")
        shown = len(board["archived"])
        total = summary["archivedTotal"]
        lines.append(f"归档任务 (显示最近 {shown} / 共 {total}):")
        for card in board["archived"]:
            month = f" @{card['archivedMonth']}" if card.get("archivedMonth") else ""
            acceptance = card["acceptance"]
            ac = f"  AC {acceptance['checked']}/{acceptance['total']}" if acceptance["total"] else ""
            evidence = _evidence_summary(card)
            suffix = f"  {evidence}" if evidence else ""
            lines.append(f"  - {card['name']} [{card['status']}] {card.get('completedAt') or ''}{month}{ac}{suffix}")
    lines.append("")
    lines.append("只读视图：写操作请通过 ./.cowork-flow/run task 系列命令。")
    return "\n".join(lines)


def main(argv: list[str] | None = None, *, opener: Callable[[str], object] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    repo_root = get_repo_root()
    if not (repo_root / DIR_WORKFLOW).is_dir():
        print(
            colored(
                "Error: 当前目录不在 cowork-flow 项目内（未找到 .cowork-flow/）。",
                Colors.RED,
            ),
            file=sys.stderr,
        )
        return 1

    if args.serve:
        if args.as_json or args.html is not None:
            print(
                colored("Error: --serve 不能与 --json / --html 同时使用。", Colors.RED),
                file=sys.stderr,
            )
            return 2
        return serve_board(
            repo_root,
            port=args.port or 0,
            open_browser=not args.no_open,
            opener=opener,
        )
    if args.as_json and args.html is not None:
        print(colored("Error: --json 与 --html 不能同时使用。", Colors.RED), file=sys.stderr)
        return 2

    assignee_filter = None
    if args.mine:
        assignee_filter = get_developer(repo_root)
        if not assignee_filter:
            print(
                colored(
                    "Error: 未设置开发者名称。先运行 init-developer，或去掉 --mine。",
                    Colors.RED,
                ),
                file=sys.stderr,
            )
            return 1

    board = build_project_board(
        repo_root,
        archive_limit=args.archive,
        status_filter=args.status,
        assignee_filter=assignee_filter,
    )

    if args.as_json:
        print(json.dumps(board, ensure_ascii=False, indent=2))
        return 0

    if args.html is not None or args.do_open:
        target = _resolve_html_path(repo_root, args.html)
        _write_html(repo_root, board, target)
        print(f"已写出看板快照: {target}")
        if args.do_open:
            (opener or webbrowser.open)(target.resolve().as_uri())
        return 0

    print(render_terminal_board(board))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
