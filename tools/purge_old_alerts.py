"""Delete stored alert records and evidence snapshots older than the retention period (default 30 days).

Run daily (for example with Windows Task Scheduler):
    python tools/purge_old_alerts.py --days 30            # delete
    python tools/purge_old_alerts.py --days 30 --dry-run  # only list what would be deleted
A run folder is any folder under outputs/ that contains run_summary.json; its age is the time of that file.
"""
import argparse
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=30)
    ap.add_argument("--root", default=str(ROOT / "outputs"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cutoff = time.time() - a.days * 86400
    old = [p.parent for p in Path(a.root).rglob("run_summary.json") if p.stat().st_mtime < cutoff]
    for d in old:
        print(("would delete " if a.dry_run else "deleting ") + str(d))
        if not a.dry_run:
            shutil.rmtree(d)
    print(f"{len(old)} run folder(s) older than {a.days:g} days")


if __name__ == "__main__":
    main()
