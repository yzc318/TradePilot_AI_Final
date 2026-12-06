"""Local service lifecycle for the desktop launcher. No Tk calls from workers."""
from pathlib import Path
import hashlib
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
BACK = ROOT / "backend"
DATA = BACK / "data"
LOG = DATA / "launcher.log"
PIP_LOG = DATA / "launcher-install.log"
VENV = BACK / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
RELEASE = "1.2.0-rc.7"
MIGRATION = "0010"

def environment():
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "APP_ENV", "HOST", "PORT", "SERVE_FRONTEND",
                 "API_KEY", "CLOUD_DEMO_PASSWORD"):
        env.pop(name, None)
    # A local desktop .env is the configuration authority for explicitly present AI keys.
    # Do not inherit stale system values over settings saved by the desktop dialog.
    try:
        from launcher_ai_config import read_env, CONFIG_KEYS
        values = read_env(BACK / ".env")
        for name in CONFIG_KEYS:
            if name in values:
                for inherited in list(env):
                    if inherited.upper() == name:
                        env.pop(inherited, None)
    except OSError:
        pass
    env.update(PYTHONUTF8="1", PYTHONUNBUFFERED="1", APP_ENV="local",
               HOST="127.0.0.1", SERVE_FRONTEND="true", API_KEY="")
    return env

def check_ready(address):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(address + "/health", timeout=1.5) as response:
        health = json.load(response)["data"]
        if health.get("app_release") != RELEASE:
            return False
    with opener.open(address + "/ready", timeout=1.5) as response:
        result = json.load(response)["data"]
        return result.get("migration") == MIGRATION and result.get("status") == "ready" and result.get("database") == "ok"

def get_port():
    for port in range(8000, 8010):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

class Controller:
    def __init__(self):
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.child = None

    @property
    def running(self):
        return bool(self.worker and self.worker.is_alive())

    def emit(self, kind, value=None):
        self.events.put((kind, value))

    def start(self):
        if self.running:
            return False
        self.cancel.clear()
        self.worker = threading.Thread(target=self._run, name="TradePilotService", daemon=True)
        self.worker.start()
        return True

    def stop(self):
        # The owner worker terminates and waits; Tk never waits on subprocesses.
        self.cancel.set()

    def _check_cancel(self):
        if self.cancel.is_set():
            raise InterruptedError("启动已取消")

    def _terminate(self, child, setup=False):
        if child is None or child.poll() is not None:
            return
        try:
            if setup and os.name == "nt":
                # Pip may spawn a compiler; stop the process tree on explicit cancellation.
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=FLAGS, timeout=5, check=False)
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
        except (OSError, subprocess.SubprocessError):
            try:
                child.kill()
                child.wait(timeout=3)
            except (OSError, subprocess.SubprocessError):
                pass

    def _step(self, args, logfile, env):
        self._check_cancel()
        with logfile.open("ab") as log:
            child = subprocess.Popen(args, cwd=BACK, env=env, stdout=log,
                                     stderr=subprocess.STDOUT, creationflags=FLAGS)
            self.child = child
            try:
                while child.poll() is None:
                    if self.cancel.wait(.15):
                        self._terminate(child, setup=True)
                        raise InterruptedError("启动已取消")
                self._check_cancel()
                if child.returncode:
                    raise RuntimeError(f"环境准备失败（退出码 {child.returncode}），请查看安装日志。")
            finally:
                if child.poll() is None:
                    self._terminate(child, setup=True)
                self.child = None

    def _run(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            self.emit("stage", (0, "正在检查 Python 环境"))
            self._check_cancel()
            if not (BACK / ".env").exists():
                shutil.copyfile(BACK / ".env.example", BACK / ".env")
            env = environment()
            if not PY.exists():
                self.emit("stage", (0, "首次启动 · 正在创建虚拟环境"))
                self._step([sys.executable, "-m", "venv", str(VENV)], PIP_LOG, env)
            else:
                probe = subprocess.run(
                    [str(PY), "-I", "-c", "import encodings,sys; assert (3,11)<=sys.version_info[:2]<=(3,14)"],
                    cwd=BACK, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=FLAGS, timeout=15)
                if probe.returncode:
                    raise RuntimeError("虚拟环境损坏。关闭启动器，备份并重命名 backend/.venv 后再启动。")
            self._check_cancel()
            self.emit("stage", (1, "正在检查运行依赖"))
            req = BACK / "requirements-tested.txt"
            digest = hashlib.sha256(req.read_bytes()).hexdigest()
            marker = VENV / "tradepilot-dependencies.sha256"
            if not marker.exists() or marker.read_text().strip() != digest:
                self.emit("stage", (1, "首次安装依赖 · 请保持网络连接"))
                self._step([str(PY), "-m", "pip", "install", "--disable-pip-version-check",
                            "-r", str(req)], PIP_LOG, env)
                marker.write_text(digest)
            self._check_cancel()
            port = get_port()
            url = f"http://127.0.0.1:{port}"
            self.emit("stage", (2, "正在启动服务并检查数据库"))
            with LOG.open("wb") as log:
                self.child = subprocess.Popen([str(PY), "run.py"], cwd=BACK,
                    env=env | {"PORT": str(port)}, stdout=log,
                    stderr=subprocess.STDOUT, creationflags=FLAGS)
            self.emit("stage", (3, "等待数据库迁移与健康检查"))
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                self._check_cancel()
                if self.child.poll() is not None:
                    raise RuntimeError("后端进程未能启动，请查看运行日志。")
                try:
                    if check_ready(url):
                        self._check_cancel()
                        self.emit("ready", url)
                        break
                except InterruptedError:
                    raise
                except Exception:
                    pass
                self.cancel.wait(.45)
            else:
                raise RuntimeError("服务就绪检查超时，请查看运行日志。")
            while not self.cancel.wait(.3):
                if self.child.poll() is not None:
                    raise RuntimeError("后端进程意外停止，请查看运行日志。")
            self.emit("stopping")
        except InterruptedError:
            self.emit("stopping")
        except Exception as exc:
            if not self.cancel.is_set():
                self.emit("error", str(exc))
        finally:
            self._terminate(self.child)
            self.child = None
            self.emit("finished", self.cancel.is_set())
