"""Dependency-free preflight for both daily schedules. Use Beijing dates."""
import datetime
import json
from pathlib import Path

WEEKLY_MANAGED_WATCHES = {"watch-us-china-llm", "watch-compute-supply", "watch-vc-reports"}


def checked_today(doc, day):
    try:
        timestamp = datetime.datetime.fromisoformat(doc['updatedAt'])
        return (timestamp.tzinfo is not None and
                timestamp.astimezone(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat() == day)
    except (ValueError, KeyError, TypeError):
        return False


def ready(root, day):
    try:
        for folder in ('briefs', 'dcharts'):
            doc = json.loads((root / folder / (day + '.json')).read_text('utf-8'))
            if not isinstance(doc, dict) or not doc:
                return False
        panels = [p for p in (root / 'sitedata').glob('watch-*.json')
                  if p.stem not in WEEKLY_MANAGED_WATCHES]
        return bool(panels) and all(checked_today(json.loads(p.read_text('utf-8')), day) for p in panels)
    except (OSError, ValueError):
        return False


if __name__ == '__main__':
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    print('skip=' + str(ready(Path('data'), now.date().isoformat())).lower())
