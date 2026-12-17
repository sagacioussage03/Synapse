"""
Synapse – Cron Jobs Router
Manages cron jobs via the system crontab and a metadata JSON file.
The source of truth for enabled/disabled state is the live crontab;
jobs.json provides display metadata (name, description, etc.).
"""

import json
import os
import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from logger import get_logger

logger = get_logger("cronjobs")

router = APIRouter(prefix="/api/cron-jobs", tags=["Cron Jobs"])

# ── Paths ────────────────────────────────────────────────

HOME = os.path.expanduser("~")
CRON_JOBS_DIR = os.path.join(HOME, "projects", "Dendrite-cron-jobs")
JOBS_JSON = os.path.join(os.path.dirname(__file__), "jobs.json")


# ── Request models ───────────────────────────────────────

class ToggleRequest(BaseModel):
    enabled: bool


# ── Helpers ──────────────────────────────────────────────

def _read_jobs_json() -> list[dict]:
    """Read the cron job metadata file."""
    try:
        with open(JOBS_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.warning("jobs.json not found at %s", JOBS_JSON)
        return []
    except json.JSONDecodeError as e:
        logger.error("Failed to parse jobs.json: %s", e)
        return []


def _write_jobs_json(jobs: list[dict]) -> None:
    """Write updated metadata back to jobs.json."""
    with open(JOBS_JSON, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    logger.info("Updated jobs.json")


def _get_crontab() -> str:
    """Return the current user crontab contents, or '' if empty."""
    try:
        result = subprocess.run(
            ["crontab", "-l"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        # crontab -l returns exit code 1 when there's no crontab
        if result.returncode != 0:
            return ""
        return result.stdout
    except Exception as e:
        logger.error("Failed to read crontab: %s", e)
        return ""


def _set_crontab(content: str) -> bool:
    """Write new content to the user crontab. Returns True on success."""
    try:
        result = subprocess.run(
            ["crontab", "-"],
            input=content,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            logger.error("Failed to write crontab: %s", result.stderr)
            return False
        return True
    except Exception as e:
        logger.error("Failed to write crontab: %s", e)
        return False


def _is_job_enabled(crontab: str, script_name: str) -> bool:
    """
    Check if a job is active (uncommented) in the crontab.
    A line is enabled if it contains the script name and does NOT
    start with '#'.
    """
    for line in crontab.splitlines():
        stripped = line.strip()
        if script_name in stripped and not stripped.startswith("#"):
            return True
    return False


def _cron_to_human(expr: str) -> str:
    """
    Convert common cron expressions to human-readable strings.
    Handles a subset of patterns; returns the raw expression for
    anything too complex.
    """
    parts = expr.strip().split()
    if len(parts) != 5:
        return expr

    minute, hour, dom, month, dow = parts

    # Every minute
    if all(p == "*" for p in parts):
        return "Every minute"

    # */N minutes
    if minute.startswith("*/") and hour == "*" and dom == "*" and month == "*" and dow == "*":
        n = minute[2:]
        return f"Every {n} minutes"

    # Specific minute, every hour
    if minute.isdigit() and hour == "*" and dom == "*" and month == "*" and dow == "*":
        return f"Every hour at minute {minute}"

    # Specific minute, hour range (e.g., 0 8-22 * * *)
    if minute.isdigit() and "-" in hour and dom == "*" and month == "*" and dow == "*":
        try:
            start, end = hour.split("-")
            start_h = int(start)
            end_h = int(end)
            start_label = f"{start_h} AM" if start_h < 12 else f"{start_h - 12 or 12} PM"
            end_label = f"{end_h} AM" if end_h < 12 else f"{end_h - 12 or 12} PM"
            if minute == "0":
                return f"Every hour from {start_label} to {end_label}"
            else:
                return f"At minute {minute}, every hour from {start_label} to {end_label}"
        except ValueError:
            pass

    # Specific minute and hour (e.g., 30 14 * * *)
    if minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow == "*":
        h = int(hour)
        period = "AM" if h < 12 else "PM"
        display_h = h if h <= 12 else h - 12
        if display_h == 0:
            display_h = 12
        return f"Daily at {display_h}:{minute.zfill(2)} {period}"

    # Specific minute, hour, and DOW (e.g., 0 9 * * 1-5)
    if minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow != "*":
        h = int(hour)
        period = "AM" if h < 12 else "PM"
        display_h = h if h <= 12 else h - 12
        if display_h == 0:
            display_h = 12

        dow_map = {
            "0": "Sun", "1": "Mon", "2": "Tue", "3": "Wed",
            "4": "Thu", "5": "Fri", "6": "Sat", "7": "Sun",
            "1-5": "Mon–Fri", "0,6": "Weekends",
        }
        dow_label = dow_map.get(dow, dow)
        return f"{dow_label} at {display_h}:{minute.zfill(2)} {period}"

    return expr


# ── Routes ───────────────────────────────────────────────

@router.get("")
def list_cron_jobs():
    """
    Return all registered cron jobs with live enabled status from
    the crontab and human-readable schedule descriptions.
    """
    jobs = _read_jobs_json()
    crontab = _get_crontab()

    enriched = []
    for job in jobs:
        enabled = _is_job_enabled(crontab, job.get("script", ""))
        enriched.append({
            **job,
            "enabled": enabled,
            "cron_human": _cron_to_human(job.get("cron_expression", "")),
        })

    return {"jobs": enriched}


@router.post("/{job_id}/toggle")
def toggle_cron_job(job_id: str, body: ToggleRequest):
    """Enable or disable a specific cron job in the crontab."""
    jobs = _read_jobs_json()
    job = next((j for j in jobs if j["id"] == job_id), None)

    if not job:
        raise HTTPException(status_code=404, detail=f"Unknown cron job: {job_id}")

    script_name = job["script"]
    crontab = _get_crontab()
    lines = crontab.splitlines()
    modified = []
    found = False

    for line in lines:
        stripped = line.strip()
        if script_name in stripped:
            found = True
            if body.enabled:
                # Uncomment: remove leading '#' (and optional space after it)
                if stripped.startswith("#"):
                    uncommented = stripped.lstrip("#").lstrip()
                    modified.append(uncommented)
                    logger.info("Enabled cron job: %s", job_id)
                else:
                    modified.append(line)  # Already enabled
            else:
                # Comment out: prepend '#'
                if not stripped.startswith("#"):
                    modified.append(f"#{stripped}")
                    logger.info("Disabled cron job: %s", job_id)
                else:
                    modified.append(line)  # Already disabled
        else:
            modified.append(line)

    if not found:
        if body.enabled:
            # Job not in crontab at all — add it
            cron_expr = job.get("cron_expression", "")
            script_path = os.path.join(CRON_JOBS_DIR, script_name)
            new_line = f"{cron_expr} {script_path}"
            modified.append(new_line)
            logger.info("Added new crontab entry for: %s", job_id)
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Job '{job_id}' is not in the crontab; nothing to disable.",
            )

    new_crontab = "\n".join(modified) + "\n"
    if not _set_crontab(new_crontab):
        raise HTTPException(status_code=500, detail="Failed to update crontab")

    # Update jobs.json metadata
    for j in jobs:
        if j["id"] == job_id:
            j["enabled"] = body.enabled
            break
    _write_jobs_json(jobs)

    return {
        "success": True,
        "job_id": job_id,
        "enabled": body.enabled,
        "message": f"{'Enabled' if body.enabled else 'Disabled'} {job['name']}",
    }


@router.get("/daemon")
def get_daemon_status():
    """Check whether the crond daemon is running."""
    try:
        result = subprocess.run(
            ["pgrep", "crond"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        running = result.returncode == 0
        pid = result.stdout.strip().split("\n")[0] if running else None
        return {"running": running, "pid": pid}
    except Exception as e:
        logger.error("Failed to check crond status: %s", e)
        return {"running": False, "pid": None, "error": str(e)}


@router.post("/daemon")
def toggle_daemon(body: ToggleRequest):
    """Start or stop the crond daemon."""
    if body.enabled:
        logger.info("Starting crond daemon")
        try:
            result = subprocess.run(
                ["crond"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                return {"success": True, "running": True, "message": "crond started"}
            else:
                return {
                    "success": False,
                    "running": False,
                    "message": f"Failed to start crond: {result.stderr.strip()}",
                }
        except Exception as e:
            logger.error("Failed to start crond: %s", e)
            return {"success": False, "running": False, "message": str(e)}
    else:
        logger.info("Stopping crond daemon")
        try:
            result = subprocess.run(
                ["pkill", "crond"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return {"success": True, "running": False, "message": "crond stopped"}
        except Exception as e:
            logger.error("Failed to stop crond: %s", e)
            return {"success": False, "running": True, "message": str(e)}


@router.get("/crontab-raw")
def get_raw_crontab():
    """Return the raw output of `crontab -l`."""
    crontab = _get_crontab()
    return {"output": crontab if crontab else "(no crontab entries)"}
