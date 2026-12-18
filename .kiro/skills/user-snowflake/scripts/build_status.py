"""Show how the scheduled FEATURELAB graphs ran in DEV and PROD: dbt builds, statistics checks, leakage check.

Usage: python3 build_status.py [--hours <n>] [--all-runs] [--env dev|prod]... [--section core|stats|leakage]...

Scope: --env and --section each repeat and default to all; the report covers the product of the two choices, e.g.
`--env prod --section stats` reads only the PROD statistics checks. Sections: core = the CORE dbt build graph,
stats = the three PREPROCESS_STATS_CHECK_* graphs, leakage = the FEATURE_LEAKAGE_RUN graph.

Default: the latest run of each graph (CORE build, the three PREPROCESS_STATS_CHECK_* checks, FEATURE_LEAKAGE_RUN)
that was scheduled within the last 24 hours, with every task's state, duration and, for dbt tasks, the dbt summary
line (PASS/WARN/ERROR/SKIP). --all-runs lists every run in the window. All times are Beijing time (UTC+8).
Then every failed task's full error is listed, with the dbt error lines when the task ran a dbt project.

Connections: DEV task history is read on SNOWFLAKE_CONNECTION_DEV_OP (the personal role sees no task of FEATURELAB.DEV);
PROD is tried on SNOWFLAKE_CONNECTION. When no PROD task is visible to that role, the report says so and falls back to
the tables each PROD schema changed in the window, which shows what built but not why a task failed.
dbt logs are read on the personal connection; they are readable for DEV only (knowledge/verified-facts.md).
"""

import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sf  # noqa: E402

FAILED_STATES = ("FAILED", "FAILED_AND_AUTO_SUSPENDED", "CANCELLED")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
DBT_ERROR_LINE = re.compile(r"\[error|\b(ERROR|FAIL)\b|Database Error|Compilation Error|Runtime Error")
LOG_LINES = 2000
# Graph label (its first-scheduled task) -> report section; a label no prefix matches is listed under "other".
SECTIONS = (("core", "dbt build", "CORE"), ("stats", "statistics checks", "PREPROCESS_STATS_CHECK"),
            ("leakage", "leakage check", "FEATURE_LEAKAGE"))


def section_of(label: str) -> str:
    """Return the key of the section a graph label belongs to, "other" when none."""
    return next((key for key, _, prefix in SECTIONS if label.startswith(prefix)), "other")


def title_of(key: str) -> str:
    return next((title for k, title, _ in SECTIONS if k == key), "other")


def when(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text.replace(" +", "+")) if text else None


def hhmm(moment: datetime | None) -> str:
    return moment.strftime("%m-%d %H:%M:%S") if moment else "-"


def task_runs(env: str, connection: str, hours: int) -> list[dict]:
    """Return each started task run of `env` scheduled within `hours`, one row (the last attempt) per task and graph run."""
    return sf.sql(
        "select name, state, graph_run_group_id g, query_id, return_value, error_code, error_message, "
        "query_text ilike '%execute dbt project%' as dbt, "
        "convert_timezone('Asia/Shanghai', scheduled_time)::varchar s, "
        "convert_timezone('Asia/Shanghai', query_start_time)::varchar b, "
        "convert_timezone('Asia/Shanghai', completed_time)::varchar c "
        "from table(FEATURELAB.INFORMATION_SCHEMA.TASK_HISTORY("
        f"SCHEDULED_TIME_RANGE_START => dateadd('hour', -{hours}, current_timestamp()), "
        "DATABASE_NAME => 'FEATURELAB', RESULT_LIMIT => 10000)) "
        f"where schema_name = '{env}' and state <> 'SCHEDULED' "
        "qualify row_number() over (partition by graph_run_group_id, name order by attempt_number desc) = 1",
        connection=connection)


def graphs_of(rows: list[dict], all_runs: bool) -> list[list[dict]]:
    """Group task runs by graph run, label a graph by its first-scheduled task, and keep the latest run per label."""
    groups = {}
    for row in rows:
        groups.setdefault(row["G"], []).append(row)
    for tasks in groups.values():
        tasks.sort(key=lambda t: (t["S"], t["NAME"]))
    ordered = sorted(groups.values(), key=lambda tasks: tasks[0]["S"])
    if all_runs:
        return ordered
    latest = {tasks[0]["NAME"]: tasks for tasks in ordered}
    return sorted(latest.values(), key=lambda tasks: tasks[0]["S"])


def dbt_query_ids(tasks: list[dict]) -> dict[str, str]:
    """Return task query id -> id of the EXECUTE DBT PROJECT it ran: its RETURN_VALUE, else the one run inside its window."""
    ids = {t["QUERY_ID"]: t["RETURN_VALUE"] for t in tasks if t["RETURN_VALUE"]}
    lost = [t for t in tasks if not t["RETURN_VALUE"] and t["B"] and t["C"]]
    if lost:
        first = min(when(t["B"]) for t in lost) - timedelta(minutes=1)
        last = max(when(t["C"]) for t in lost) + timedelta(minutes=1)
        found = sf.sql(
            "select query_id, convert_timezone('Asia/Shanghai', start_time)::varchar b, "
            "convert_timezone('Asia/Shanghai', end_time)::varchar e "
            "from table(FEATURELAB.INFORMATION_SCHEMA.QUERY_HISTORY("
            f"END_TIME_RANGE_START => '{first.isoformat()}'::timestamp_ltz, END_TIME_RANGE_END => '{last.isoformat()}'::timestamp_ltz, "
            "RESULT_LIMIT => 10000)) where query_text ilike 'execute dbt project%'")
        for t in lost:
            inside = [f for f in found if when(f["B"]) >= when(t["B"]) and when(f["E"]) <= when(t["C"]) + timedelta(seconds=5)]
            if inside:
                ids[t["QUERY_ID"]] = max(inside, key=lambda f: f["B"])["QUERY_ID"]
    return ids


def dbt_logs(query_ids: list[str]) -> dict[str, list[str]]:
    """Return the last log lines of each dbt run, ANSI colours removed, fetched in one statement."""
    if not query_ids:
        return {}
    rows = sf.sql(" union all ".join(f"select '{q}' as q, system$get_dbt_log('{q}', {LOG_LINES}) as l" for q in query_ids))
    return {r["Q"]: ANSI.sub("", r["L"]).split("\n") for r in rows}


def dbt_summary(lines: list[str]) -> str | None:
    """Return the dbt `Done. PASS=...` line; a compile-only run has none."""
    done = [ln for ln in lines if "Done. PASS=" in ln]
    return done[-1].split("]: ", 1)[-1].strip() if done else None


def dbt_error_lines(lines: list[str]) -> list[str]:
    return [ln for ln in lines if DBT_ERROR_LINE.search(ln) and "[debug" not in ln and "Done. PASS=" not in ln][:30]


def report_env(env: str, connection: str, hours: int, all_runs: bool, sections: set[str]) -> tuple[list[dict], bool]:
    """Print the graphs of one environment; return its failed task runs (with graph label and dbt error lines) and whether any task run was visible."""
    try:
        rows = task_runs(env, connection, hours)
    except RuntimeError as error:
        print(f"[{env}] task history is not readable on connection '{connection}': {str(error).strip()[-300:]}\n")
        return [], False
    if not rows:
        print(f"[{env}] no task run visible in the last {hours} h on connection '{connection}'.\n")
        return [], False
    graphs = [tasks for tasks in graphs_of(rows, all_runs) if section_of(tasks[0]["NAME"]) in sections]
    if not graphs:
        print(f"[{env}] no run of the selected sections in the last {hours} h.\n")
        return [], True
    dbt_tasks = [t for tasks in graphs for t in tasks if t["DBT"] and t["STATE"] != "EXECUTING"]
    ids = dbt_query_ids(dbt_tasks) if env == "DEV" else {}
    logs = dbt_logs(sorted(set(ids.values()))) if ids else {}
    failed = []
    order = [key for key, _, _ in SECTIONS] + ["other"]
    graphs.sort(key=lambda tasks: order.index(section_of(tasks[0]["NAME"])))
    shown = None
    for tasks in graphs:
        label = tasks[0]["NAME"]
        if section_of(label) != shown:
            shown = section_of(label)
            print(f"[{env}] == {title_of(shown)} ==")
        state = "FAILED" if any(t["STATE"] in FAILED_STATES for t in tasks) else \
            "EXECUTING" if any(t["STATE"] == "EXECUTING" for t in tasks) else "SUCCEEDED"
        start = min(when(t["B"] or t["S"]) for t in tasks)
        finish = max((when(t["C"]) for t in tasks if t["C"]), default=None)
        print(f"[{env}] {label} graph {tasks[0]['G'][:8]}  {state}  {hhmm(start)} -> {hhmm(finish)}")
        for t in tasks:
            lines = logs.get(ids.get(t["QUERY_ID"], ""), [])
            note = f"  dbt {dbt_summary(lines)}" if dbt_summary(lines) else ""
            print(f"    {t['NAME']}: {t['STATE']}  {hhmm(when(t['B'] or t['S']))} -> {hhmm(when(t['C']))}{note}")
            if t["STATE"] in FAILED_STATES:
                failed.append({**t, "ENV": env, "SECTION": section_of(label), "GRAPH": label, "DBT_ERRORS": dbt_error_lines(lines)})
    print()
    return failed, True


def prod_table_activity(hours: int):
    """Print per PROD schema how many tables changed within `hours`; LAST_ALTERED moves on rebuilds and on inserts alike."""
    rows = sf.sql(
        "select table_schema, count(*) as total, count_if(last_altered >= dateadd('hour', -" + str(hours) + ", current_timestamp())) as recent, "
        "convert_timezone('Asia/Shanghai', max(last_altered))::varchar as latest "
        "from FEATURELAB.INFORMATION_SCHEMA.TABLES where table_schema like 'PROD%' and table_type = 'BASE TABLE' "
        "group by table_schema order by table_schema")
    print(f"[PROD] fallback evidence, base tables changed within {hours} h:")
    for r in rows:
        print(f"    {r['TABLE_SCHEMA']}: {r['RECENT']} of {r['TOTAL']} changed, latest {hhmm(when(r['LATEST']))}")
    print()


def prod_stats_violations():
    """Print what the PROD statistics checks recorded: each check replaces its rows per run, and the checks of `main` raise on any row."""
    rows = sf.sql(
        "select split_part(source_table, '.', 3) as t, convert_timezone('Asia/Shanghai', max(detected_at))::varchar as at, "
        "count(*) as n, count_if(abs(mean_value) > 0.05) as mean_c, count_if(abs(std_value - 1) > 0.05) as std_c, "
        "count_if(abs(positive_count / nullif(positive_count + negative_count, 0) - 0.5) >= 0.25) as pos_c, "
        "count_if(min_value < -10 or max_value > 10) as range_c, count_if(nan_count != 0 or inf_count != 0) as nan_c, "
        "count_if(std_value = 0) as zero_std_c "
        "from FEATURELAB.PROD.PREPROCESS_STATS_VIOLATIONS group by 1 order by 1")
    print("[PROD] statistics checks, latest run's violation rows (a row means that check raised; a row can breach several thresholds):")
    for r in rows:
        print(f"    {r['T']} at {hhmm(when(r['AT']))}: {r['N']} rows; |mean|>0.05 {r['MEAN_C']}, |std-1|>0.05 {r['STD_C']} (std=0 {r['ZERO_STD_C']}), "
              f"positive ratio {r['POS_C']}, range {r['RANGE_C']}, nan/inf {r['NAN_C']}")
    print()


def print_errors(failed: list[dict]):
    print("== Errors ==")
    if not failed:
        print("no failed task in the visible task history (PROD statistics failures show as violation rows above)")
    for t in failed:
        print(f"\n[{t['ENV']}] {title_of(t['SECTION'])}: {t['GRAPH']} / {t['NAME']}  {t['STATE']}  code {t['ERROR_CODE']}  query {t['QUERY_ID']}")
        print((t["ERROR_MESSAGE"] or "(no error message)").strip())
        for line in t["DBT_ERRORS"]:
            print("  dbt> " + line.strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--all-runs", action="store_true")
    parser.add_argument("--env", action="append", choices=["dev", "prod"])
    parser.add_argument("--section", action="append", choices=[key for key, _, _ in SECTIONS])
    args = parser.parse_args()
    if not sf.DEV_OP_CONNECTION:
        raise SystemExit("SNOWFLAKE_CONNECTION_DEV_OP is not set in .kiro/local-context.sh")
    envs = set(args.env or ["dev", "prod"])
    # "other" graphs (a task name no section claims) are listed only when no section was chosen.
    sections = set(args.section) if args.section else {key for key, _, _ in SECTIONS} | {"other"}
    failed = []
    if "dev" in envs:
        failed += report_env("DEV", sf.DEV_OP_CONNECTION, args.hours, args.all_runs, sections)[0]
    if "prod" in envs:
        prod_failed, prod_visible = report_env("PROD", sf.CONNECTION, args.hours, args.all_runs, sections)
        failed += prod_failed
        if not prod_visible:
            if "core" in sections:
                prod_table_activity(args.hours)
            if "stats" in sections:
                prod_stats_violations()
    print_errors(failed)
