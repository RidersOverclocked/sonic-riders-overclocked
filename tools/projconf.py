"""Project settings shared by BOOST and the tools: boost/config.json (written by BOOST),
overridable by an environment variable of the same name in upper case. No fixed drive paths
in the tools - every machine keeps its own paths in its config."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "boost", "config.json")


def get(key, default=""):
    v = os.environ.get(key.upper())
    if v:
        return v
    try:
        v = json.load(open(CONFIG, encoding="utf-8")).get(key)
    except (OSError, ValueError):
        v = None
    return v or default


def python_cmd():
    """command that runs a tool script: inside BOOST.exe (PyInstaller) the exe itself with --run"""
    import sys
    return [sys.executable, "--run"] if getattr(sys, "frozen", False) else [sys.executable]
