"""
Experiment log parser for the Scribe agent.

WHY PARSE LOGS:
The Runner's logging_utils.py template generates structured log lines with a
consistent format. Parsing them automatically means the Scribe can populate
the results table without the researcher manually entering data — removing
one error-prone step from the workflow.

LOG FORMAT (from utils/logging_utils.py template):
  2026-03-15 14:30:22 | INFO | Run 1/21 | START | config: {...}
  2026-03-15 15:30:45 | INFO | Run 1/21 | COMPLETE | primary_metric=0.34
  2026-03-15 15:30:46 | INFO | Checkpoint saved: run 1 of 21

WHY REGEX + FALLBACK:
Researchers modify the logging format. A regex-based parser with graceful
fallback (skip unmatched lines) is more robust than a strict parser that
crashes on any deviation.
"""

import json
import re
from pathlib import Path

from .models import ResultsRow

# Matches: "2026-03-15 15:30:45 | INFO | Run 3/21 | COMPLETE | primary_metric=0.34"
_COMPLETE_PATTERN = re.compile(
    r"(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"
    r"\s*\|\s*\w+\s*\|"
    r"\s*Run\s+(?P<run>\d+)/(?P<total>\d+)\s*\|"
    r"\s*COMPLETE\s*\|"
    r".*?primary_metric=(?P<metric>[\d.eE+\-]+)",
    re.IGNORECASE,
)

# Matches: "2026-03-15 14:30:22 | INFO | Run 1/21 | START | config: {...}"
_START_PATTERN = re.compile(
    r"(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"
    r"\s*\|\s*\w+\s*\|"
    r"\s*Run\s+(?P<run>\d+)/(?P<total>\d+)\s*\|"
    r"\s*START\s*\|"
    r"\s*config:\s*(?P<config>.+)$",
    re.IGNORECASE,
)


def parse_log_file(log_path: Path) -> list[ResultsRow]:
    """
    Parse one experiment log file into ResultsRows.

    Pairs each COMPLETE line with the config from the preceding START line
    for the same run index. Falls back to empty config if no START line found.

    Args:
        log_path: Path to a .log file.

    Returns:
        List of ResultsRow, one per completed run found in the file.
    """
    if not log_path.exists():
        return []

    configs: dict[int, dict] = {}   # run_idx → config dict
    rows: list[ResultsRow] = []

    try:
        lines = log_path.read_text(errors="replace").splitlines()
    except OSError:
        return []

    for line in lines:
        # Try START line first (to collect config)
        start_match = _START_PATTERN.match(line)
        if start_match:
            run_idx = int(start_match.group("run"))
            config_str = start_match.group("config").strip()
            configs[run_idx] = extract_config_from_log_line(config_str)
            continue

        # Try COMPLETE line
        complete_match = _COMPLETE_PATTERN.match(line)
        if complete_match:
            run_idx = int(complete_match.group("run"))
            metric = float(complete_match.group("metric"))
            ts = complete_match.group("ts")
            rows.append(ResultsRow(
                run_idx=run_idx,
                config=configs.get(run_idx, {}),
                primary_metric=metric,
                timestamp=ts,
            ))

    return rows


def parse_log_directory(log_dir: Path) -> list[ResultsRow]:
    """
    Parse all .log files in a directory and return deduplicated ResultsRows.

    WHY DEDUP:
    If a run is logged in multiple files (e.g. when restarting from checkpoint),
    we keep the latest occurrence (highest run_idx wins in case of conflict).

    Args:
        log_dir: Directory containing .log files.

    Returns:
        Deduplicated list of ResultsRow sorted by run_idx.
    """
    if not log_dir.exists():
        return []

    all_rows: dict[int, ResultsRow] = {}   # run_idx → row (last write wins)

    for log_file in sorted(log_dir.glob("*.log")):
        for row in parse_log_file(log_file):
            all_rows[row.run_idx] = row   # overwrite: last file's entry wins

    return sorted(all_rows.values(), key=lambda r: r.run_idx)


def extract_config_from_log_line(config_str: str) -> dict:
    """
    Parse the config dict from a START log line.

    Tries JSON first (clean), falls back to Python repr-like parsing (messy),
    falls back to storing the raw string in {"raw": ...}.

    WHY THREE ATTEMPTS:
    The config is logged with json.dumps() in the template, so JSON parse
    should succeed 99% of the time. The fallbacks handle researchers who
    customise the logging format.
    """
    if not config_str:
        return {}

    # Attempt 1: JSON (most common)
    try:
        return json.loads(config_str)
    except (json.JSONDecodeError, ValueError):
        pass

    # Attempt 2: Python repr with single quotes → replace with double quotes
    try:
        normalised = config_str.replace("'", '"').replace("True", "true").replace("False", "false").replace("None", "null")
        return json.loads(normalised)
    except (json.JSONDecodeError, ValueError):
        pass

    # Fallback: store raw string
    return {"raw": config_str}
