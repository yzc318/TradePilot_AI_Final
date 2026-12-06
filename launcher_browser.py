"""Dispatch exact local TradePilot destinations, including native Windows browsers."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit
import webbrowser

BROWSERS = (
    ("msedge.exe", ("Microsoft", "Edge", "Application", "msedge.exe")),
    ("chrome.exe", ("Google", "Chrome", "Application", "chrome.exe")),
    ("firefox.exe", ("Mozilla Firefox", "firefox.exe")),
    ("brave.exe", ("BraveSoftware", "Brave-Browser", "Application", "brave.exe")),
)
def preferred_exe():
    import winreg
    try:
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            value = winreg.QueryValueEx(handle, "ProgId")[0].lower()
        for token, exe in (("msedge","msedge.exe"), ("chrome","chrome.exe"),
                           ("firefox","firefox.exe"), ("brave","brave.exe")):
            if value.startswith(token):
                return exe
    except (OSError, TypeError, AttributeError):
        pass
    return None

def windows_candidates():
    import winreg
    preferred = preferred_exe()
    choices = sorted(BROWSERS, key=lambda pair: pair[0] != preferred)
    seen = set()
    for exe, relative in choices:
        candidates = []
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths"+"\\"+exe,
                                        0, winreg.KEY_READ | view) as handle:
                        value = winreg.QueryValueEx(handle, "")[0]
                    if isinstance(value, str):
                        candidates.append(Path(os.path.expandvars(value.strip().strip('"'))))
                except OSError:
                    pass
        for root in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA", "ProgramW6432"):
            if os.environ.get(root):
                candidates.append(Path(os.environ[root]).joinpath(*relative))
        found = shutil.which(exe)
        if found:
            candidates.append(Path(found))
        for candidate in candidates:
            # Do not execute a registry command line or an unexpected executable.
            key = str(candidate).casefold()
            if key in seen or not candidate.is_absolute() or candidate.name.lower() != exe:
                continue
            seen.add(key)
            if candidate.is_file():
                yield candidate

def workspace_url(base, path="/"):
    """Only the launcher-owned loopback origin and known application routes."""
    parts = urlsplit(base)
    if (parts.scheme != "http" or parts.hostname != "127.0.0.1"
        or parts.username is not None or parts.password is not None
        or not parts.port or parts.path not in ("", "/") or parts.query or parts.fragment):
        raise ValueError("本地服务地址不合法")
    if path not in ("/", "/inquiries/", "/quotes/", "/market/", "/guide/"):
        raise ValueError("未知页面地址")
    return f"http://127.0.0.1:{parts.port}{path}"

def dispatch(url, native_file=None):
    """Return the dispatch method, not a claim that navigation completed."""
    if os.name == "nt":
        for exe in windows_candidates():
            try:
                arg = str(native_file) if native_file is not None else url
                # Pass an argument vector, not a shell command or browser homepage.
                subprocess.Popen([str(exe), arg], shell=False,
                                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                return exe.name
            except OSError:
                continue
        # Unknown/default browser fallback. Do not substitute a homepage.
        os.startfile(str(native_file) if native_file is not None else url)
        return "Windows 默认打开方式"
    if not webbrowser.open(url, new=2):
        raise OSError("系统未接受浏览器打开请求")
    return "系统浏览器"

def open_workspace(base, path="/"):
    return dispatch(workspace_url(base,path))

def open_html(path):
    file=Path(path).resolve(strict=True)
    if not file.is_file() or file.suffix.lower() not in (".html",".htm"):
        raise ValueError("教程 HTML 文件不存在或格式错误")
    return dispatch(file.as_uri(), native_file=file)
