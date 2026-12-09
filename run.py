"""Prepare the local project and start its web server from any working directory."""

import os
from pathlib import Path
import shutil
import subprocess
import venv


ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prepare_backend():
    if not PYTHON.is_file():
        print("正在创建项目专用 Python 环境…", flush=True)
        venv.create(ENV, with_pip=True)
    check = subprocess.run(
        [PYTHON, "-c", "import fastapi, uvicorn, python_multipart, httpx"],
        cwd=ROOT,
        stderr=subprocess.DEVNULL,
    )
    if check.returncode:
        print("正在安装后端依赖…", flush=True)
        subprocess.run(
            [PYTHON, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT, check=True
        )


def needs_build():
    index = FRONTEND / "dist" / "index.html"
    if not index.is_file():
        return True
    built_at = index.stat().st_mtime_ns
    for path in FRONTEND.iterdir():
        if path.name in {"node_modules", "dist"}:
            continue
        if path.stat().st_mtime_ns > built_at:
            return True
        if path.is_dir() and any(item.stat().st_mtime_ns > built_at for item in path.rglob("*")):
            return True
    return False


def prepare_frontend():
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm or not shutil.which("node"):
        raise SystemExit("请安装 Node.js（含 npm），重新打开 VS Code 后再启动。")
    lock = FRONTEND / "package-lock.json"
    installed = FRONTEND / "node_modules" / ".package-lock.json"
    install = not installed.is_file() or lock.stat().st_mtime_ns > installed.stat().st_mtime_ns
    if install:
        print("正在安装前端依赖…", flush=True)
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
    if install or needs_build():
        print("正在构建前端…", flush=True)
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


def main():
    prepare_backend()
    prepare_frontend()
    print("验收台地址 http://127.0.0.1:8775  ·  按 Ctrl+C 停止服务", flush=True)
    command = [PYTHON, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8775"]
    with subprocess.Popen(command, cwd=ROOT) as server:
        try:
            return server.wait()
        except KeyboardInterrupt:
            # The terminal sends Ctrl+C to Uvicorn too. Let it finish shutting down.
            return server.wait()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from exc
    except KeyboardInterrupt:
        raise SystemExit(130)
