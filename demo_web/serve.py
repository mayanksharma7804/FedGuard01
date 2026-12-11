"""FedGuard demo page: a small local web server for the live demo, the replays and the results.

Start it with ONE command from the repo root (Project_Final):

    .venv\\Scripts\\python.exe demo_web\\serve.py

It opens http://127.0.0.1:8765 in the default browser. Stop it with Ctrl+C (a running demo is stopped too).

What it does, and what it never does:
- It RUNS the existing demo script, unchanged:
      powershell -ExecutionPolicy Bypass -File scripts\\windows\\demo_flower.ps1 -Aggregator <autogm|fedguard> -NoDashboard
  (AutoGM first, then FedGuard; never two at once - Findings F25).
- It READS files the project already writes: results/demo_<aggregator>/ (live), results/runs/<run>/ (replay),
  results/*/ summary tables, results/figures/*.png, results/master.csv, Findings.md, configs/*.yaml.
- It never changes src/, configs/ or any result file itself. The demo script writes results/demo_<aggregator>/
  as it always does; before every live run the server copies those folders to demo_web/live_runs/<id>/before/.
- Every number the page shows comes from those files; the server only parses them.

Standard library only, plus PyYAML from the project's own .venv (already pinned in requirements.txt).
"""
from __future__ import annotations

import ast
import csv
import ctypes
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import yaml
except ImportError:  # pragma: no cover - the project .venv has PyYAML
    sys.exit("PyYAML is missing. Start the page with the project's Python: .venv\\Scripts\\python.exe demo_web\\serve.py")

WEB = Path(__file__).resolve().parent
REPO = WEB.parent
STATIC = WEB / "static"
LIVE_RUNS = WEB / "live_runs"
RESULTS = REPO / "results"
RUNS = RESULTS / "runs"
FIGURES = RESULTS / "figures"
DEMO_SCRIPT = REPO / "scripts" / "windows" / "demo_flower.ps1"
AGGREGATORS = ("autogm", "fedguard")          # the order the page runs them in
FLOWER_PROCS = ("flower-superlink", "flower-supernode", "flwr-serverapp", "flwr-clientapp", "flower-superexec")

HOST = "127.0.0.1"
PORTS = range(8765, 8776)
# Memory thresholds for a live run (settings of this page, not results). On 9 Dec 2026 a run that started with
# about 4 GB free ran the laptop out of memory (CUDA out-of-memory in the clients); a second test that day started
# with 5.5 GB free and fell to 0.6 GB within 65 s, before round 1, while the five clients loaded.
RAM_WARN_GB = 8.0
RAM_BLOCK_GB = 6.0
RAM_STOP_GB = 1.0      # during a run: stop it automatically below this, before the laptop runs out

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


# ----------------------------------------------------------------------------------------------- helpers
def now_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time()).isoformat(timespec="seconds")


def rel(p: Path) -> str:
    """Repo-relative path with forward slashes, for showing the source of every number."""
    try:
        return p.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return p.as_posix()


def num(v: str):
    """CSV cell -> int / float / bool / None / str."""
    if v is None:
        return None
    s = v.strip()
    if s == "":
        return None
    if s in ("True", "False"):
        return s == "True"
    if s.lower() in ("inf", "+inf", "-inf", "infinity", "nan"):
        return s  # kept as text: JSON has no infinity, and "inf" here is a label (no DP)
    try:
        if re.fullmatch(r"[-+]?\d+", s):
            return int(s)
        f = float(s)
        if f != f:  # NaN
            return None
        return f
    except ValueError:
        return s


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [{k: num(v) for k, v in row.items()} for row in csv.DictReader(fh)]


def read_pandas_multiheader(path: Path) -> list[dict]:
    """The B1/B2 summary tables were written by pandas with a two-row column header
    (metric, statistic) and an index-name row. Flatten to metric_statistic columns."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    metrics, stats, index_row = rows[0], rows[1], rows[2]
    index_name = index_row[0] or "index"
    cols = [index_name] + [f"{m}_{s}" for m, s in zip(metrics[1:], stats[1:])]
    return [{c: num(v) for c, v in zip(cols, r)} for r in rows[3:] if r]


def table(path: Path, parser=read_csv) -> dict:
    """A results table with its source, or an explicit error (never a stand-in)."""
    if not path.exists():
        return {"source": rel(path), "error": f"File not found: {rel(path)}"}
    try:
        return {"source": rel(path), "rows": parser(path), "modified": now_iso(path.stat().st_mtime)}
    except Exception as exc:  # noqa: BLE001 - show any parse failure on the page
        return {"source": rel(path), "error": f"Could not read {rel(path)}: {exc}"}


def read_json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_yaml(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def copy_tree(src: Path, dst: Path) -> None:
    if src.exists():
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():
            if f.is_file():
                shutil.copy2(f, dst / f.name)


# ------------------------------------------------------------------------------------- system checks
class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def memory_gb() -> dict | None:
    if not IS_WINDOWS:
        return None
    st = _MemStatus()
    st.dwLength = ctypes.sizeof(_MemStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return {"available": round(st.ullAvailPhys / 2**30, 2), "total": round(st.ullTotalPhys / 2**30, 2)}


def on_ac_power() -> bool | None:
    if not IS_WINDOWS:
        return None
    st = _PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return None
    return {0: False, 1: True}.get(st.ACLineStatus)


def keep_awake(on: bool) -> None:
    """Stop Windows from sleeping or entering Modern Standby while a demo runs (no setting is changed;
    the request ends with the run). On 9 Dec 2026 standby during a run broke CUDA in the clients."""
    if not IS_WINDOWS:
        return
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED if on else 0)
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


PS_PROBE = r"""
$ErrorActionPreference = 'SilentlyContinue'
$train = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'run_experiments\.py' }).Count
$fl = @(Get-Process flower-superlink, flower-supernode, flwr-serverapp, flwr-clientapp, flower-superexec).Count
$t = $null
$s = (Get-Counter '\Thermal Zone Information(*)\Temperature').CounterSamples
if ($s) { $t = [math]::Round((($s | Measure-Object -Property CookedValue -Maximum).Maximum - 273.15), 1) }
@{ training = $train; flower = $fl; temp = $t } | ConvertTo-Json -Compress
"""


class SystemMonitor(threading.Thread):
    """Refreshes the slow checks (training jobs, Flower processes, temperature, GPU memory) every few seconds."""

    def __init__(self):
        super().__init__(daemon=True)
        self.state: dict = {"checked": None}
        self.lock = threading.Lock()
        self.wake = threading.Event()

    def probe(self) -> dict:
        out: dict = {"training_running": None, "flower_running": None, "temp_c": None, "gpu": None}
        if IS_WINDOWS:
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_PROBE],
                                   capture_output=True, text=True, timeout=25, creationflags=CREATE_NO_WINDOW)
                d = json.loads(r.stdout.strip() or "{}")
                out["training_running"] = bool(d.get("training"))
                out["flower_running"] = bool(d.get("flower"))
                out["temp_c"] = d.get("temp")
            except Exception:  # noqa: BLE001 - a failed probe shows as "unknown" on the page
                pass
        smi = shutil.which("nvidia-smi")
        if smi:
            try:
                r = subprocess.run([smi, "--query-gpu=name,memory.used,memory.total",
                                    "--format=csv,noheader,nounits"],
                                   capture_output=True, text=True, timeout=10, creationflags=CREATE_NO_WINDOW)
                name, used, total = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
                out["gpu"] = {"name": name, "used_mib": int(used), "total_mib": int(total)}
            except Exception:  # noqa: BLE001
                pass
        return out

    def run(self):
        while True:
            data = self.probe()
            data["checked"] = now_iso()
            with self.lock:
                self.state = data
            self.wake.wait(5)
            self.wake.clear()

    def snapshot(self) -> dict:
        with self.lock:
            s = dict(self.state)
        s["memory_gb"] = memory_gb()
        s["on_ac_power"] = on_ac_power()
        return s


MONITOR = SystemMonitor()


def flower_processes_running() -> bool:
    if not IS_WINDOWS:
        return False
    r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                       creationflags=CREATE_NO_WINDOW)
    names = {line.split(",")[0].strip('"').lower() for line in r.stdout.splitlines() if line}
    return any(f"{p}.exe" in names for p in FLOWER_PROCS)


def training_running() -> bool:
    if not IS_WINDOWS:
        return False
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object "
                        "{ $_.CommandLine -match 'run_experiments\\.py' }).Count"],
                       capture_output=True, text=True, timeout=25, creationflags=CREATE_NO_WINDOW)
    try:
        return int(r.stdout.strip() or "0") > 0
    except ValueError:
        return False


# --------------------------------------------------------------------------------------- live runner
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
PLAIN_PREFIX = re.compile(r"^(INFO|WARNING|ERROR|DEBUG)\s*:\s?(.*)$")
STAMP_PREFIX = re.compile(r"^(\d\d/\d\d/\d{4} \d\d:\d\d:\d\d):(INFO|WARNING|ERROR|DEBUG):(.*)$")
ROUND_START = re.compile(r"\[ROUND (\d+)/(\d+)\]")
ROUND_RESULT = re.compile(r"aggregate_train: Received (\d+) results and (\d+) failures")
NODE_ERROR = re.compile(r"Received error in reply from node (\d+): (.*)")


class Dedup:
    """Flower prints each server message twice: first plain ('INFO :  msg'), then with a time
    ('12/09/2026 21:41:42:INFO:msg'), continuation lines included. Show every message once: always the plain
    copy, and a timed line only when it is not the twin of the plain line just before it."""

    def __init__(self):
        self.last_plain: str | None = None
        self.skipping = False

    def feed(self, text: str) -> str | None:
        mp, ms = PLAIN_PREFIX.match(text), STAMP_PREFIX.match(text)
        if mp:
            self.last_plain, self.skipping = mp.group(2).strip(), False
            body = mp.group(2).replace("\t", "    ").rstrip()
            return f"{mp.group(1)}  {re.sub(r'^ {1,8}', '', body)}"
        if ms:
            body = ms.group(3)
            if self.last_plain is not None and body.strip() == self.last_plain:
                self.last_plain, self.skipping = None, True
                return None
            self.last_plain, self.skipping = None, False
            return f"{ms.group(1)[11:]}  {body.replace(chr(9), '    ').rstrip()}"
        if self.skipping:
            return None
        return text.replace("\t", "    ")


def line_kind(text: str, body: str, mres) -> str:
    if text.startswith("==>"):
        return "step"
    if text.startswith("$ "):
        return "cmd"
    if mres is not None and int(mres.group(2)) > 0:
        return "warn"
    if re.search(r"\berror\b|traceback|exception|failed|stopped responding", body or "", re.I):
        return "warn"
    return "out"


def summarise_error(text: str) -> str:
    """'<class 'torch.AcceleratorError'>:<'CUDA error: out of memory' -> 'CUDA error: out of memory'."""
    m = re.search(r"<'([^']*)", text)
    if m:
        return m.group(1).strip()
    return text.strip()


class LiveSession:
    """One press of Start: AutoGM, then FedGuard, one after the other. Everything is archived in
    demo_web/live_runs/<id>/ so the summary survives a page reload or a server restart."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data: dict | None = None
        self.log: list[dict] = []
        self.proc: subprocess.Popen | None = None
        self.stop_requested = False
        self.thread: threading.Thread | None = None

    # -- state ------------------------------------------------------------------------------------
    def active(self) -> bool:
        return bool(self.data and self.data["phase"] in ("running", "stopping"))

    def _save(self) -> None:
        if not self.data:
            return
        d = Path(self.data["dir"])
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "session.json.tmp"
        tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        os.replace(tmp, d / "session.json")

    def _emit(self, agg: str | None, text: str, kind: str = "out") -> None:
        with self.lock:
            entry = {"seq": len(self.log) + 1, "agg": agg, "text": text, "kind": kind, "t": now_iso()}
            self.log.append(entry)

    # -- start / stop -----------------------------------------------------------------------------
    def start(self) -> tuple[bool, str]:
        with self.lock:
            if self.active():
                return False, "A live run is already in progress."
        if not DEMO_SCRIPT.exists():
            return False, f"The demo script was not found: {rel(DEMO_SCRIPT)}"
        if training_running():
            return False, ("Training jobs (run_experiments.py) are running. Pause them first: "
                           "powershell -ExecutionPolicy Bypass -File scripts\\windows\\queue_pause.ps1 "
                           "(Flower next to training runs out of memory, Findings F25).")
        if flower_processes_running():
            return False, ("Flower processes are already running (another demo, or one left behind). "
                           "Close it, or stop them with: Get-Process flower-*, flwr-* | Stop-Process")
        mem = memory_gb()
        if mem and mem["available"] < RAM_BLOCK_GB:
            return False, (f"Only {mem['available']:.1f} GB of memory is available; a live run needs at least "
                           f"{RAM_BLOCK_GB:.0f} GB. Close other programs (browser tabs, IDEs) and try again.")
        sid = datetime.now().strftime("%Y%m%d-%H%M%S")
        d = LIVE_RUNS / sid
        d.mkdir(parents=True, exist_ok=True)
        for agg in AGGREGATORS:  # the files a live run will replace
            copy_tree(RESULTS / f"demo_{agg}", d / "before" / f"demo_{agg}")
        with self.lock:
            self.log = []
            self.stop_requested = False
            self.data = {
                "id": sid, "dir": str(d), "phase": "running", "started": now_iso(), "ended": None,
                "message": "", "memory_at_start_gb": mem, "on_ac_power_at_start": on_ac_power(),
                "order": list(AGGREGATORS), "current": None,
                "runs": {a: {"status": "waiting", "started": None, "started_ts": None, "ended": None,
                             "exit_code": None, "error": None, "stage": "Waiting", "round": 0,
                             "rounds_total": None, "round_results": {}, "finished_marker": False,
                             "command": self.command_text(a), "out_dir": f"results/demo_{a}"}
                         for a in AGGREGATORS},
            }
            self._save()
        self.thread = threading.Thread(target=self._run_all, daemon=True)
        self.thread.start()
        return True, "Started."

    @staticmethod
    def command_text(agg: str) -> str:
        return (f"powershell -ExecutionPolicy Bypass -File scripts\\windows\\demo_flower.ps1 "
                f"-Aggregator {agg} -NoDashboard")

    def stop(self, reason: str | None = None) -> tuple[bool, str]:
        with self.lock:
            if not self.active():
                return False, "No live run is in progress."
            self.stop_requested = True
            self.data["phase"] = "stopping"
            if reason:
                self.data["message"] = reason
            proc = self.proc
        self._emit(None, reason or "Stop pressed: stopping the demo script and every Flower process.", "note")
        if proc and proc.poll() is None:
            kill_tree(proc.pid)
        stop_flower_processes()
        return True, "Stopping."

    # -- the run ----------------------------------------------------------------------------------
    def _memory_guard(self) -> None:
        """Stops the run before the laptop runs out of memory (what happened on 9 Dec 2026)."""
        while self.active():
            mem = memory_gb()
            if mem:
                with self.lock:
                    low = self.data.get("memory_min_gb")
                    self.data["memory_min_gb"] = mem["available"] if low is None else min(low, mem["available"])
                if mem["available"] < RAM_STOP_GB and not self.stop_requested:
                    self.stop(f"Stopped automatically: free memory fell to {mem['available']:.1f} GB (the limit is "
                              f"{RAM_STOP_GB:.0f} GB), so the clients were about to run out of memory. Close other "
                              f"programs and try again.")
                    return
            time.sleep(2)

    def _run_all(self) -> None:
        keep_awake(True)
        threading.Thread(target=self._memory_guard, daemon=True).start()
        try:
            for agg in AGGREGATORS:
                if self.stop_requested:
                    with self.lock:
                        self.data["runs"][agg]["status"] = "skipped"
                        self.data["runs"][agg]["stage"] = "Not run (stopped)"
                    continue
                ok = self._run_one(agg)
                if not ok and not self.stop_requested:
                    with self.lock:  # no comparison without both runs
                        for other in AGGREGATORS[AGGREGATORS.index(agg) + 1:]:
                            self.data["runs"][other]["status"] = "skipped"
                            self.data["runs"][other]["stage"] = f"Not run ({agg} failed)"
                    break
        finally:
            keep_awake(False)
            with self.lock:
                runs = self.data["runs"].values()
                if self.stop_requested:
                    self.data["phase"] = "stopped"
                elif all(r["status"] == "done" for r in runs):
                    self.data["phase"] = "done"
                else:
                    self.data["phase"] = "failed"
                self.data["ended"] = now_iso()
                self.data["current"] = None
                self.proc = None
                self._save()
            MONITOR.wake.set()

    def _run_one(self, agg: str) -> bool:
        run_dir = Path(self.data["dir"])
        started_ts = time.time()
        with self.lock:
            r = self.data["runs"][agg]
            r.update(status="running", started=now_iso(started_ts), started_ts=started_ts, stage="Starting")
            self.data["current"] = agg
            self._save()
        self._emit(agg, f"$ {self.command_text(agg)}", "cmd")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        raw_log = open(run_dir / f"{agg}.log", "w", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(DEMO_SCRIPT),
                 "-Aggregator", agg, "-NoDashboard"],
                cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=env, creationflags=CREATE_NO_WINDOW)
        except OSError as exc:
            raw_log.close()
            with self.lock:
                r.update(status="failed", error=f"Could not start PowerShell: {exc}", ended=now_iso(),
                         stage="Failed to start")
                self._save()
            return False
        with self.lock:
            self.proc = proc
            stop_now = self.stop_requested  # Stop pressed (or the memory guard fired) while PowerShell was starting
        if stop_now:
            kill_tree(proc.pid)
            stop_flower_processes()
        dedup = Dedup()
        cur_round = 0
        for raw in iter(proc.stdout.readline, b""):
            text = ANSI.sub("", raw.decode("utf-8", errors="replace")).rstrip("\r\n")
            raw_log.write(text + "\n")
            raw_log.flush()
            m_stamp = STAMP_PREFIX.match(text)
            show = dedup.feed(text)
            body = m_stamp.group(3) if m_stamp else (PLAIN_PREFIX.match(text) or [None, None, text])[2]
            mres = None
            # progress from the real output (each message is parsed once: from its plain copy)
            with self.lock:
                if "==> Starting SuperLink" in text:
                    r["stage"] = "Starting the Flower server (SuperLink)"
                elif text.startswith("==> Starting SuperNode"):
                    r["stage"] = text.replace("==> ", "")
                elif text.startswith("==> flwr run"):
                    r["stage"] = "Connecting the 5 organisations"
                elif "Installing application dependencies" in body:
                    r["stage"] = "Preparing the Flower run"
                elif (mr := ROUND_START.search(body)) and m_stamp is None:
                    cur_round = int(mr.group(1))
                    r["round"] = cur_round
                    r["rounds_total"] = int(mr.group(2))
                    r["stage"] = f"Round {cur_round} of {mr.group(2)}: clients training"
                elif (mres := ROUND_RESULT.search(body)) and m_stamp is None:
                    r["round_results"][str(cur_round)] = {"results": int(mres.group(1)),
                                                          "failures": int(mres.group(2)), "errors": []}
                elif (merr := NODE_ERROR.search(body)) and m_stamp is None and cur_round:
                    rr = r["round_results"].setdefault(str(cur_round), {"results": None, "failures": None,
                                                                        "errors": []})
                    rr["errors"].append(summarise_error(merr.group(2)))
                elif "FLOWER RUN FINISHED" in text:
                    r["finished_marker"] = True
                    r["stage"] = "Training finished, stopping Flower"
                elif text.startswith("==> Stopping Flower processes"):
                    r["stage"] = "Stopping Flower"
            if show is not None:
                self._emit(agg, show, line_kind(text, body, mres))
        code = proc.wait()
        raw_log.close()
        out = RESULTS / f"demo_{agg}"
        copy_tree(out, run_dir / f"demo_{agg}")  # the files this run wrote, kept with its log
        problems = check_outputs(out, started_ts)
        with self.lock:
            r["exit_code"] = code
            r["ended"] = now_iso()
            if self.stop_requested:
                r.update(status="stopped", stage="Stopped", error=self.data.get("message") or "Stopped before the end.")
            elif code == 0 and r["finished_marker"] and not problems:
                r.update(status="done", stage="Finished")
            else:
                why = problems or ([f"The script exited with code {code}."] if code else [])
                if not r["finished_marker"]:
                    why.append("Flower never printed 'FLOWER RUN FINISHED'.")
                r.update(status="failed", stage="Failed", error=" ".join(why) + " See the training output below.")
            self.proc = None
            self._save()
        return r["status"] == "done"


def check_outputs(out: Path, started_ts: float) -> list[str]:
    """The run counts only if it wrote fresh, complete files."""
    problems = []
    for name in ("clients.json", "flower_weights.csv", "flower_rounds.csv", "flower_run.json"):
        f = out / name
        if not f.exists():
            problems.append(f"{rel(f)} was not written.")
        elif f.stat().st_mtime < started_ts - 2:
            problems.append(f"{rel(f)} is from an earlier run.")
    return problems


def kill_tree(pid: int) -> None:
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)
    else:  # pragma: no cover
        os.kill(pid, signal.SIGTERM)


def stop_flower_processes() -> None:
    """The same clean-up the demo script runs in its 'finally' block."""
    if IS_WINDOWS:
        names = ", ".join(FLOWER_PROCS)
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        f"Get-Process {names} -ErrorAction SilentlyContinue | Stop-Process -Force "
                        f"-ErrorAction SilentlyContinue"], capture_output=True, creationflags=CREATE_NO_WINDOW)


LIVE = LiveSession()


def latest_archived_session() -> dict | None:
    if not LIVE_RUNS.exists():
        return None
    for d in sorted((p for p in LIVE_RUNS.iterdir() if p.is_dir()), reverse=True):
        f = d / "session.json"
        if f.exists():
            try:
                s = read_json(f)
            except Exception:  # noqa: BLE001
                continue
            if s.get("phase") in ("running", "stopping"):
                s["phase"] = "interrupted"  # the server stopped while it ran
                s["message"] = "The page's server stopped while this run was in progress."
            return s
    return None


def live_payload(since: int) -> dict:
    with LIVE.lock:
        data = json.loads(json.dumps(LIVE.data)) if LIVE.data else None
        lines = [e for e in LIVE.log if e["seq"] > since]
        last_seq = len(LIVE.log)
    from_disk = False
    if data is None:
        data = latest_archived_session()
        from_disk = data is not None
        if from_disk:
            lines = []
            for agg in AGGREGATORS:  # replay the archived raw logs once, deduplicated the same way
                f = Path(data["dir"]) / f"{agg}.log"
                if f.exists() and since == 0:
                    lines += archived_log_lines(f, agg)
            for i, e in enumerate(lines, 1):
                e["seq"] = i
            last_seq = len(lines)
    return {"session": data, "from_disk": from_disk, "lines": lines, "last_seq": last_seq}


def archived_log_lines(path: Path, agg: str) -> list[dict]:
    out, dedup = [], Dedup()
    out.append({"agg": agg, "text": f"$ {LiveSession.command_text(agg)}", "kind": "cmd", "t": None})
    for text in path.read_text(encoding="utf-8", errors="replace").splitlines():
        show = dedup.feed(text)
        if show is None:
            continue
        ms = STAMP_PREFIX.match(text)
        body = ms.group(3) if ms else (PLAIN_PREFIX.match(text) or [None, None, text])[2]
        out.append({"agg": agg, "text": show, "kind": line_kind(text, body, ROUND_RESULT.search(body or "")),
                    "t": None})
    return out


# --------------------------------------------------------------------------------------- demo files
def demo_files(folder: Path, after_ts: float | None) -> dict:
    """clients.json, flower_weights.csv, flower_rounds.csv, flower_run.json of one Flower demo run.
    With after_ts (a live run), files older than the run are reported as not written yet."""
    res: dict = {"folder": rel(folder), "files": {}}
    for name in ("clients.json", "flower_weights.csv", "flower_rounds.csv", "flower_run.json"):
        f = folder / name
        info = {"source": rel(f), "exists": f.exists()}
        if f.exists():
            info["modified"] = now_iso(f.stat().st_mtime)
            info["stale"] = bool(after_ts and f.stat().st_mtime < after_ts - 2)
        res["files"][name] = info
    fresh = lambda n: res["files"][n]["exists"] and not res["files"][n].get("stale")  # noqa: E731
    try:
        if fresh("clients.json"):
            res["clients"] = read_json(folder / "clients.json")
        if fresh("flower_weights.csv"):
            res["weights"] = read_csv(folder / "flower_weights.csv")
        if fresh("flower_rounds.csv"):
            res["rounds"] = read_csv(folder / "flower_rounds.csv")
        if fresh("flower_run.json"):
            res["run"] = read_json(folder / "flower_run.json")
    except Exception as exc:  # noqa: BLE001 - a file caught mid-write; the next poll reads it again
        res["error"] = f"Could not read the demo files yet: {exc}"
    return res


# ------------------------------------------------------------------------------------------- replays
_PAIRS_CACHE: dict = {}


def _agg_key(agg: dict) -> str:
    return json.dumps({k: agg[k] for k in sorted(agg)}, sort_keys=True)


def reference_aggregators() -> dict:
    """The AutoGM and FedGuard settings every main experiment used, read from the repo's configs."""
    fg = read_yaml(REPO / "configs" / "fedguard_frozen.yaml")["fl"]["aggregator"]
    ag = read_yaml(REPO / "configs" / "demo_autogm.yaml")["fl"]["aggregator"]
    return {"fedguard": fg, "autogm": ag,
            "sources": {"fedguard": "configs/fedguard_frozen.yaml", "autogm": "configs/demo_autogm.yaml"}}


def scan_pairs() -> dict:
    if not RUNS.exists():
        return {"error": f"Folder not found: {rel(RUNS)}", "pairs": []}
    stamp = max((p.stat().st_mtime for p in RUNS.iterdir()), default=0)
    if _PAIRS_CACHE.get("stamp") == stamp:
        return _PAIRS_CACHE["data"]
    ref = reference_aggregators()
    want = {name: _agg_key(a) for name, a in ref.items() if name in AGGREGATORS}
    master_path = RESULTS / "master.csv"
    master = {r["run"]: r for r in read_csv(master_path)} if master_path.exists() else {}
    groups: dict[str, dict] = {}
    for d in sorted(RUNS.iterdir()):
        if not d.is_dir() or d.name.startswith("_") or d.name not in master:
            continue
        if not all((d / f).exists() for f in ("config.yaml", "weights_log.csv", "rounds.csv", "metrics_test.json")):
            continue
        try:
            cfg = read_yaml(d / "config.yaml")
        except Exception:  # noqa: BLE001
            continue
        agg = (cfg.get("fl") or {}).get("aggregator") or {}
        name = agg.get("name")
        if name not in want or _agg_key(agg) != want[name]:
            continue
        rest = json.loads(json.dumps(cfg))
        rest.pop("name", None)
        rest["fl"].pop("aggregator", None)
        key = json.dumps(rest, sort_keys=True)
        g = groups.setdefault(key, {"setting": rest, "runs": {}})
        g["runs"].setdefault(name, []).append(d.name)
    pairs = []
    for key, g in groups.items():
        if not all(len(g["runs"].get(a, [])) == 1 for a in AGGREGATORS):
            continue
        s = g["setting"]
        eps = (s.get("dp") or {}).get("epsilon")
        att = s.get("attack") or {}
        entry = {
            "id": "|".join(g["runs"][a][0] for a in AGGREGATORS),
            "clients": s["fl"]["clients"], "alpha": s["fl"]["alpha"], "local_epochs": s["fl"]["local_epochs"],
            "max_rounds": s["fl"]["max_rounds"], "seed": s.get("seed"), "epsilon": eps,
            "clip": (s.get("dp") or {}).get("clip"), "attack": att.get("type", "none"),
            "attack_fraction": att.get("fraction", 0.0),
            "runs": {a: g["runs"][a][0] for a in AGGREGATORS},
            "test_macro_f1": {a: master[g["runs"][a][0]].get("test_macro_f1") for a in AGGREGATORS},
        }
        pairs.append(entry)

    def order(p):
        eps = p["epsilon"]
        kind = 0 if isinstance(eps, list) else (1 if eps is not None else 2)
        return (kind, p["attack"] != "none", p["attack"], p["attack_fraction"], p["alpha"] != 0.5, p["alpha"],
                p["seed"] or 0)

    pairs.sort(key=order)
    data = {"pairs": pairs, "reference": ref, "source": rel(RUNS), "master": rel(master_path)}
    _PAIRS_CACHE.update(stamp=stamp, data=data)
    return data


def replay_run(name: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name or ""):
        return {"error": "Bad run name."}
    d = RUNS / name
    if not d.is_dir():
        return {"error": f"Run folder not found: {rel(d)}"}
    out: dict = {"name": name, "folder": rel(d)}
    try:
        out["config"] = read_yaml(d / "config.yaml")
        out["meta"] = read_json(d / "meta.json") if (d / "meta.json").exists() else None
        test = read_json(d / "metrics_test.json")
        keep = ("macro_f1", "accuracy", "binary_f1", "benign_fpr", "attack_detection_rate", "best_round",
                "rounds_run", "best_val_macro_f1", "client_sizes", "attackers", "hrr_mean", "attacker_share_mean",
                "declared_radius_per_client", "epsilon_target_per_client", "epsilon_spent_per_client", "seed",
                "device", "rounds_budget", "clip")
        out["test"] = {k: test.get(k) for k in keep}
        cols = ("round", "client", "weight", "n", "is_attacker", "delta_norm", "declared_radius", "dist")
        out["weights"] = [{k: r.get(k) for k in cols} for r in read_csv(d / "weights_log.csv")]
        out["rounds"] = [{k: r.get(k) for k in ("round", "val_macro_f1", "hrr", "attacker_share")}
                         for r in read_csv(d / "rounds.csv")]
        out["model_files"] = sorted(p.name for p in d.iterdir()
                                    if p.suffix in (".pt", ".pth", ".ckpt", ".safetensors"))
        out["files"] = sorted(p.name for p in d.iterdir() if p.is_file())
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"Could not read {rel(d)}: {exc}"
    return out


def model_inventory() -> dict:
    """Which trained-model files exist anywhere under results/ (the page never pretends one exists)."""
    found = []
    for p in RESULTS.rglob("*"):
        if p.suffix in (".pt", ".pth", ".ckpt", ".safetensors") and p.is_file():
            found.append({"path": rel(p), "size": p.stat().st_size, "modified": now_iso(p.stat().st_mtime)})
    return {"files": found}


# ------------------------------------------------------------------------------------------- results
def findings_titles() -> dict:
    f = REPO / "Findings.md"
    titles = {}
    if not f.exists():
        return {"error": "Findings.md not found", "titles": {}}
    lines = f.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^### (F\d+)\s*$", line)
        if m:
            for nxt in lines[i + 1:i + 4]:
                if nxt.strip():
                    titles[m.group(1)] = nxt.strip().strip("*").strip()
                    break
    return {"source": "Findings.md", "titles": titles}


def attack_scales() -> dict:
    """DEFAULT_SCALE from src/fedguard/attacks.py, read without importing the research code."""
    f = REPO / "src" / "fedguard" / "attacks.py"
    try:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DEFAULT_SCALE" for t in node.targets):
                return {"source": rel(f), "scale": ast.literal_eval(node.value)}
    except Exception as exc:  # noqa: BLE001
        return {"source": rel(f), "error": str(exc)}
    return {"source": rel(f), "error": "DEFAULT_SCALE not found"}


def png_size(p: Path) -> dict:
    """Width and height from the PNG header (so every <img> on the page has real dimensions)."""
    with open(p, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return {"width": None, "height": None}
    return {"width": int.from_bytes(head[16:20], "big"), "height": int.from_bytes(head[20:24], "big")}


def results_payload() -> dict:
    R = RESULTS
    return {
        "tables": {
            "b0": table(R / "b0_centralised" / "summary.csv"),
            "b1": table(R / "b1_fedavg" / "summary_by_alpha.csv", read_pandas_multiheader),
            "b2": table(R / "b2_dpfedavg" / "summary_by_epsilon.csv", read_pandas_multiheader),
            "e0": table(R / "e0_calibration" / "e0_table.csv"),
            "e4_autogm_hrr": table(R / "e4_conflict" / "autogm_hrr_mean.csv"),
            "e4_fedguard_hrr": table(R / "e4_conflict" / "fedguard_hrr_mean.csv"),
            "e4_autogm_f1": table(R / "e4_conflict" / "autogm_test_macro_f1.csv"),
            "e4_fedguard_f1": table(R / "e4_conflict" / "fedguard_test_macro_f1.csv"),
            "e5": table(R / "e5_attacks" / "summary.csv"),
            "e5_paired": table(R / "e5_attacks" / "paired_fedguard_vs_autogm.csv"),
            "e5m": table(R / "e5_mixed_privacy" / "summary.csv"),
            "e5m_weights": table(R / "e5_mixed_privacy" / "mean_weight_by_epsilon.csv"),
            "e6": table(R / "e6_ablation" / "summary.csv"),
            "e7_share": table(R / "e7_stress" / "attacker_share.csv"),
            "e7_eps": table(R / "e7_stress" / "epsilon.csv"),
        },
        "figures": [dict(name=p.name, **png_size(p)) for p in sorted(FIGURES.glob("*.png"))] if FIGURES.exists() else [],
        "figures_source": rel(FIGURES),
        "findings": findings_titles(),
        "attack_scale": attack_scales(),
        "reference": reference_aggregators(),
        "models": model_inventory(),
        "demo_configs": {a: read_yaml(REPO / "configs" / f"demo_{a}.yaml") for a in AGGREGATORS},
        "k10_clients": (read_yaml(REPO / "configs" / "k10_base.yaml").get("fl") or {}).get("clients"),
    }


# ---------------------------------------------------------------------------------------------- HTTP
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".png": "image/png",
        ".svg": "image/svg+xml", ".json": "application/json", ".txt": "text/plain; charset=utf-8"}


class Handler(BaseHTTPRequestHandler):
    server_version = "FedGuardDemo/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet; errors still print
        pass

    # -- plumbing -------------------------------------------------------------------------------
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code: int, body: bytes, ctype: str, cache: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _file(self, path: Path, cache: bool = False) -> None:
        if not path.is_file():
            self._json({"error": "Not found"}, 404)
            return
        self._send(200, path.read_bytes(), MIME.get(path.suffix, "application/octet-stream"), cache)

    # -- routes ---------------------------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            self._json({"error": "Use http://127.0.0.1"}, 403)
            return
        url = urlparse(self.path)
        q = parse_qs(url.query)
        p = url.path
        try:
            if p in ("/", "/index.html"):
                self._file(STATIC / "index.html")
            elif p.startswith("/static/"):
                target = (STATIC / p[len("/static/"):]).resolve()
                if STATIC.resolve() not in target.parents:
                    self._json({"error": "Not found"}, 404)
                else:
                    self._file(target, cache=target.suffix == ".woff2")
            elif p.startswith("/figures/"):
                name = p[len("/figures/"):]
                if re.fullmatch(r"[A-Za-z0-9_.\-]+\.png", name):
                    self._file(FIGURES / name, cache=True)
                else:
                    self._json({"error": "Not found"}, 404)
            elif p == "/api/status":
                self._json({"system": MONITOR.snapshot(), "ram_warn_gb": RAM_WARN_GB, "ram_block_gb": RAM_BLOCK_GB,
                            "repo": str(REPO), "python": sys.version.split()[0],
                            "demo_script": rel(DEMO_SCRIPT), "demo_script_exists": DEMO_SCRIPT.exists()})
            elif p == "/api/live":
                self._json(live_payload(int((q.get("since") or ["0"])[0] or 0)))
            elif p == "/api/demo":
                agg = (q.get("agg") or [""])[0]
                source = (q.get("source") or ["results"])[0]
                after = float((q.get("after") or ["0"])[0] or 0) or None
                if agg not in AGGREGATORS:
                    self._json({"error": "Unknown aggregator"}, 400)
                    return
                if source == "results":
                    folder = RESULTS / f"demo_{agg}"
                elif re.fullmatch(r"\d{8}-\d{6}", source):
                    folder = LIVE_RUNS / source / f"demo_{agg}"
                else:
                    self._json({"error": "Unknown source"}, 400)
                    return
                self._json(demo_files(folder, after))
            elif p == "/api/replay/pairs":
                self._json(scan_pairs())
            elif p == "/api/replay/run":
                self._json(replay_run((q.get("name") or [""])[0]))
            elif p == "/api/results":
                self._json(results_payload())
            else:
                self._json({"error": "Not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001 - the page shows the message instead of guessing
            self._json({"error": f"Server error: {exc}"}, 500)

    def do_POST(self):  # noqa: N802
        if not self._host_ok() or self.headers.get("X-FedGuard-Page") != "1":
            self._json({"error": "Forbidden"}, 403)
            return
        p = urlparse(self.path).path
        if p == "/api/live/start":
            ok, msg = LIVE.start()
            self._json({"ok": ok, "message": msg}, 200 if ok else 409)
        elif p == "/api/live/stop":
            ok, msg = LIVE.stop()
            self._json({"ok": ok, "message": msg}, 200 if ok else 409)
        else:
            self._json({"error": "Not found"}, 404)


def main() -> None:
    os.chdir(REPO)
    MONITOR.start()
    server = None
    for port in PORTS:
        try:
            server = ThreadingHTTPServer((HOST, port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit(f"No free port in {PORTS.start}-{PORTS.stop - 1}.")
    server.daemon_threads = True
    url = f"http://{HOST}:{server.server_address[1]}/"
    print(f"FedGuard demo page: {url}")
    print(f"Repo: {REPO}")
    print("Press Ctrl+C to stop the page (a running demo is stopped as well).")

    def shutdown(*_):
        if LIVE.active():
            print("Stopping the running demo ...")
            LIVE.stop()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, shutdown)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        if LIVE.active():
            LIVE.stop()
        server.server_close()


if __name__ == "__main__":
    main()
