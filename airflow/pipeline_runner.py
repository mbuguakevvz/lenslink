# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')

"""
LensLink Pipeline Orchestrator
Simulates an Airflow DAG with task dependencies,
logging, retry logic and schedule enforcement.
"""

import subprocess
import os
import time
import json
from datetime import datetime
from pathlib import Path

# -- Config ────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent
PYTHON       = str(PROJECT_ROOT / "venv" / "Scripts" / "python.exe")
LOG_DIR      = PROJECT_ROOT / "airflow" / "logs"
RUN_LOG      = PROJECT_ROOT / "airflow" / "run_history.json"
LOG_DIR.mkdir(parents=True, exist_ok=True)
# -- Colours for terminal output ───────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
BLUE   = "\033[94m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

# ═══════════════════════════════════════════════════════════
# TASK DEFINITION
# ═══════════════════════════════════════════════════════════
PIPELINE = [
    {
        "task_id"    : "generate_synthetic_data",
        "script"     : "data/generate_data.py",
        "description": "Generate fresh synthetic beneficiary & survey data",
        "retries"    : 1,
    },
    {
        "task_id"    : "ingest_to_duckdb",
        "script"     : "ingestion/ingestion.py",
        "description": "Ingest CSV files into DuckDB raw schema",
        "retries"    : 2,
    },
    {
        "task_id"    : "run_transformations",
        "script"     : "transforms/transform.py",
        "description": "Build staging and mart models in DuckDB",
        "retries"    : 1,
    },
    {
        "task_id"    : "cohort_analysis",
        "script"     : "transforms/cohort_analysis.py",
        "description": "Compute retention curves and dropout profiles",
        "retries"    : 1,
    },
    {
        "task_id"    : "sentiment_pipeline",
        "script"     : "sentiment/sentiment_pipeline.py",
        "description": "Run NLP sentiment scoring on feedback data",
        "retries"    : 1,
    },
    {
        "task_id"    : "healthcheck",
        "script"     : None,
        "description": "Verify all mart tables exist in DuckDB",
        "retries"    : 0,
    },
]

# ═══════════════════════════════════════════════════════════
# LOGGING
# ═══════════════════════════════════════════════════════════
def get_log_file(run_id):
    return LOG_DIR / f"run_{run_id}.log"

def log(msg, run_id=None, level="INFO"):
    ts    = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{ts}] [{level}] {msg}"
    print(entry)
    if run_id:
        clean = entry.encode("ascii", errors="ignore").decode("ascii")
        with open(get_log_file(run_id), "a", encoding="utf-8") as f:
            f.write(clean + "\n")

# ═══════════════════════════════════════════════════════════
# HEALTHCHECK (built-in task)
# ═══════════════════════════════════════════════════════════
def run_healthcheck(run_id):
    import duckdb
    con = duckdb.connect(str(PROJECT_ROOT / "data" / "lenslink.duckdb"))
    tables = con.execute("""
        SELECT schema_name || '.' || table_name AS full_name
        FROM duckdb_tables()
        WHERE schema_name IN ('staging', 'mart')
    """).fetchdf()

    expected = {
        "mart.adherence_by_program",
        "mart.beneficiary_summary",
        "mart.dropout_analysis",
        "mart.sentiment_scored",
        "mart.sentiment_summary",
        "staging.stg_beneficiaries",
        "staging.stg_followup_surveys",
        "staging.stg_sentiment",
    }
    found   = set(tables["full_name"].tolist())
    missing = expected - found

    if missing:
        raise Exception(f"Missing tables: {missing}")

    log(f"  All {len(expected)} expected tables confirmed in DuckDB", run_id)
    con.close()

# ═══════════════════════════════════════════════════════════
# TASK RUNNER WITH RETRY
# ═══════════════════════════════════════════════════════════
def run_task(task, run_id):
    task_id     = task["task_id"]
    script      = task["script"]
    max_retries = task["retries"]

    log(f"Starting [{task_id}] - {task['description']}", run_id)
    start = time.time()

    for attempt in range(max_retries + 1):
        try:
            if script is None:
                run_healthcheck(run_id)
            else:
                script_path = str(PROJECT_ROOT / script)
                result = subprocess.run(
                    [PYTHON, script_path],
                    capture_output=True,
                    text=True,
                    cwd=str(PROJECT_ROOT)
                )
                if result.stdout:
                    for line in result.stdout.strip().split("\n"):
                        log(f"  {line}", run_id)
                if result.returncode != 0:
                    raise Exception(result.stderr.strip())

            elapsed = round(time.time() - start, 2)
            log(f"SUCCESS [{task_id}] in {elapsed}s", run_id)
            return {"status": "success", "elapsed": elapsed, "attempts": attempt + 1}

        except Exception as e:
            if attempt < max_retries:
                log(f"RETRY {attempt+1}/{max_retries} [{task_id}]: {e}",
                    run_id, "WARN")
                time.sleep(3)
            else:
                elapsed = round(time.time() - start, 2)
                log(f"FAILED [{task_id}] after {attempt+1} attempt(s): {e}",
                    run_id, "ERROR")
                return {
                    "status"  : "failed",
                    "elapsed" : elapsed,
                    "attempts": attempt + 1,
                    "error"   : str(e)
                }

# ═══════════════════════════════════════════════════════════
# PIPELINE RUNNER
# ═══════════════════════════════════════════════════════════
def run_pipeline():
    run_id  = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    started = datetime.utcnow()

    print(f"\n{BOLD}{BLUE}")
    print("=" * 60)
    print("   LensLink Pipeline Orchestrator")
    print(f"   DAG: lenslink_pipeline  |  Run ID: {run_id}")
    print(f"   Started: {started.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print("=" * 60)
    print(f"{RESET}")

    log(f"Pipeline started - Run ID: {run_id}", run_id)

    results   = {}
    failed_at = None

    for task in PIPELINE:
        print(f"\n{BOLD}-- Task: {task['task_id']} {'─'*30}{RESET}")
        result = run_task(task, run_id)
        results[task["task_id"]] = result

        if result["status"] == "failed":
            failed_at = task["task_id"]
            log(f"Pipeline halted at [{failed_at}]", run_id, "ERROR")
            break

    # -- Summary ───────────────────────────────────────────
    finished = datetime.utcnow()
    duration = round((finished - started).total_seconds(), 2)
    status   = "SUCCESS" if not failed_at else "FAILED"

    print(f"\n{BOLD}{'=' * 60}")
    print(f"   Pipeline {status} in {duration}s")
    print(f"{'=' * 60}{RESET}\n")

    print(f"{'Task':<30} {'Status':<10} {'Time':>8}  {'Attempts'}")
    print("-" * 60)
    for task_id, r in results.items():
        icon    = "[OK]" if r["status"] == "success" else "[FAIL]"
        elapsed = f"{r['elapsed']}s"
        print(f"{icon} {task_id:<28} {r['status']:<10} {elapsed:>8}  {r['attempts']}")

    # -- Save run history ──────────────────────────────────
    history = []
    if RUN_LOG.exists():
        with open(RUN_LOG) as f:
            history = json.load(f)

    history.append({
        "run_id"  : run_id,
        "started" : started.isoformat(),
        "finished": finished.isoformat(),
        "duration": duration,
        "status"  : status,
        "tasks"   : results,
    })

    with open(RUN_LOG, "w") as f:
        json.dump(history, f, indent=2)

    log(f"Run history saved -> airflow/run_history.json", run_id)
    log(f"Full log -> airflow/logs/run_{run_id}.log", run_id)

    return status

# ═══════════════════════════════════════════════════════════
# SCHEDULER
# ═══════════════════════════════════════════════════════════
def run_scheduler(interval_hours=24):
    print(f"\n{BOLD}LensLink Scheduler started")
    print(f"Pipeline will run every {interval_hours} hour(s)")
    print(f"Press Ctrl+C to stop{RESET}\n")

    while True:
        run_pipeline()
        print(f"\nNext run in {interval_hours} hour(s). Sleeping...\n")
        time.sleep(interval_hours * 3600)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="LensLink Pipeline Orchestrator")
    parser.add_argument(
        "--mode",
        choices=["run", "schedule"],
        default="run",
        help="run: execute once | schedule: run on interval"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=24,
        help="Schedule interval in hours (default: 24)"
    )
    args = parser.parse_args()

    if args.mode == "schedule":
        run_scheduler(args.interval)
    else:
        run_pipeline()