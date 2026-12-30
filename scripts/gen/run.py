#!/usr/bin/env python3
"""AI商业周刊 自动生成与构建统一入口（供 GitHub Actions 与本地调用）。

用法：
  python3 -m scripts.gen.run brief [--day YYYY-MM-DD] [--force]
  python3 -m scripts.gen.run dchart [--day YYYY-MM-DD] [--force]
  python3 -m scripts.gen.run watch [--only watch-ai-capex]
  python3 -m scripts.gen.run daily [--day YYYY-MM-DD] [--force]
  python3 -m scripts.gen.run weekly [--day YYYY-MM-DD] [--force]
  python3 -m scripts.gen.run issue [--day YYYY-MM-DD] [--force] [--skip-pdf]
  python3 -m scripts.gen.run charts [--day YYYY-MM-DD]
  python3 -m scripts.gen.run special [--topic "题目"] [--slug slug] [--day YYYY-MM-DD]
  python3 -m scripts.gen.run plan [--mode plan|revise|approve|lock|sync] [--day YYYY-MM-DD] [--feedback "..."]
  python3 -m scripts.gen.run reports [--day YYYY-MM-DD] [--lookback-days 14] [--backfill-2026] [--no-topic-pool] [--sync-only]
  python3 -m scripts.gen.run build-check
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .common import ROOT


def run_build_and_check() -> None:
    print("[run] 1/3 校验全部数据文件 Schema...")
    subprocess.run([sys.executable, str(ROOT / "scripts/gen/check_schemas.py")], cwd=ROOT, check=True)

    print("[run] 2/3 执行最新正刊独立事实与引文硬核审计门禁...")
    subprocess.run([sys.executable, "-m", "scripts.gen.audit_issue"], cwd=ROOT, check=True)

    print("[run] 3/3 重新构建 docs/ 并执行发布前自检...")
    subprocess.run([sys.executable, str(ROOT / "scripts/build.py")], cwd=ROOT, check=True)

    docs = ROOT / "docs"
    index = json.loads((docs / "feed.json").read_text("utf-8"))
    briefs = json.loads((docs / index["files"]["briefs"]).read_text("utf-8"))
    assert briefs and index.get("latest"), "没有简报数据"
    html = (docs / "index.html").read_text("utf-8")
    assert "manifest.webmanifest" in html and "window.__aiwBlobs=" in html and "@font-face" in html, "index.html 缺少 App 外壳"
    assert "fonts.googleapis.com" not in html, "index.html 里还有 Google Fonts"
    print(f"[run] 自检通过：最新简报 {index['latest']}，rev={index['rev']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="AI商业周刊 内容生成与构建入口")
    ap.add_argument(
        "task",
        choices=["brief", "dchart", "watch", "daily", "weekly", "issue", "charts", "precharts", "unicorns", "domestic", "special", "plan", "reports", "build-check"],
    )
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="覆盖当日已有文件")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不写盘、不构建")
    ap.add_argument("--skip-build", action="store_true", help="生成后不自动执行 build-check")
    ap.add_argument("--skip-pdf", action="store_true", help="周刊任务跳过 PDF 打印")
    ap.add_argument("--only", help="watch/charts 任务仅运行单个文件")
    ap.add_argument("--apply-patch", help="unicorns 任务：从本地 JSON 补丁文件应用已核实的更新")
    ap.add_argument("--sync-course-only", action="store_true", help="unicorns 任务：仅同步课件提纲")
    ap.add_argument("--topic", help="special 任务指定题目")
    ap.add_argument("--slug", help="special 任务指定 slug")
    ap.add_argument("--mode", choices=["plan", "revise", "approve", "lock", "sync"], default="plan", help="plan 任务执行模式")
    ap.add_argument("--feedback", default="", help="plan 任务人工修改意见或初始侧重")
    ap.add_argument("--reviewer", default="", help="plan 任务审阅人标识")
    ap.add_argument("--issue-body-out", help="plan/reports 任务将渲染的 Markdown 纪要写入指定文件路径")
    ap.add_argument("--lookback-days", type=int, default=14, help="reports 任务增量检索回看天数")
    ap.add_argument("--backfill-2026", action="store_true", help="reports 任务回填 2026-01-01 至今的报告")
    ap.add_argument("--no-topic-pool", action="store_true", help="reports 任务不自动追加 TOPIC_POOL.md")
    ap.add_argument("--sync-only", action="store_true", help="reports 任务仅基于本地 JSON 重建派生文档与看板")
    ap.add_argument("--render-only", action="store_true", help="precharts 任务仅根据现有 .charts.json 重绘清单与画廊")
    args = ap.parse_args()

    if args.task == "build-check":
        run_build_and_check()
        return

    if args.task == "brief":
        from .gen_brief import generate_brief
        generate_brief(args.day, force=args.force, dry_run=args.dry_run)
    elif args.task == "dchart":
        from .gen_dchart import generate_dchart
        generate_dchart(args.day, force=args.force, dry_run=args.dry_run)
    elif args.task == "watch":
        from .gen_watch import main as watch_main
        sys.argv = ["gen_watch"] + (["--only", args.only] if args.only else []) + (["--dry-run"] if args.dry_run else [])
        watch_main()
    elif args.task == "daily":
        from .gen_brief import generate_brief
        from .gen_dchart import generate_dchart
        from .gen_watch import main as watch_main
        generate_brief(args.day, force=args.force, dry_run=args.dry_run)
        generate_dchart(args.day, force=args.force, dry_run=args.dry_run)
        sys.argv = ["gen_watch"] + (["--dry-run"] if args.dry_run else [])
        watch_main()
    elif args.task == "weekly":
        from .gen_weekly import generate_weekly
        generate_weekly(args.day, force=args.force, dry_run=args.dry_run)
    elif args.task == "issue":
        from .gen_issue import generate_issue
        generate_issue(args.day, force=args.force, dry_run=args.dry_run, skip_pdf=args.skip_pdf)
    elif args.task == "charts":
        from .gen_charts import main as charts_main
        sys.argv = (
            ["gen_charts"]
            + (["--only", args.only] if args.only else [])
            + (["--day", args.day] if args.day else [])
            + (["--dry-run"] if args.dry_run else [])
        )
        charts_main()
    elif args.task == "precharts":
        from .gen_precharts import generate_precharts
        generate_precharts(args.day, force=args.force, dry_run=args.dry_run, render_only=args.render_only)
    elif args.task == "unicorns":
        from .gen_unicorns import generate_unicorns
        generate_unicorns(
            args.day,
            patch_file=args.apply_patch,
            sync_course_only=args.sync_course_only,
            dry_run=args.dry_run,
        )
    elif args.task == "domestic":
        from .gen_domestic import update_domestic
        update_domestic(args.day, dry_run=args.dry_run)
    elif args.task == "special":
        from .gen_special import generate_special
        generate_special(args.topic, slug=args.slug, day_str=args.day, force=args.force, dry_run=args.dry_run)
    elif args.task == "plan":
        from .gen_plan import generate_plan
        generate_plan(
            args.day,
            mode=args.mode,
            feedback=args.feedback,
            reviewer=args.reviewer,
            force=args.force,
            dry_run=args.dry_run,
            issue_body_out=args.issue_body_out,
        )
    elif args.task == "reports":
        from .gen_reports import generate_reports
        generate_reports(
            args.day,
            lookback_days=args.lookback_days,
            backfill_2026=args.backfill_2026,
            no_topic_pool=args.no_topic_pool,
            sync_only=args.sync_only,
            dry_run=args.dry_run,
            issue_body_out=args.issue_body_out,
        )

    if not args.dry_run and not args.skip_build:
        run_build_and_check()


if __name__ == "__main__":
    main()
