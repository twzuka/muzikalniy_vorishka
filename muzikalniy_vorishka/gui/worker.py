"""Run each download in a separate process so it can be stopped safely."""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
from queue import Empty, Queue
import signal
import subprocess
import sys
from threading import Thread

from PySide6.QtCore import QThread, Signal

from muzikalniy_vorishka.config import Settings


def _worker_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--download-worker"]
    executable = Path(sys.executable)
    if os.name == "nt" and executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    return [str(executable), "-m", "muzikalniy_vorishka.gui.download_process"]


def _windows_job(process: subprocess.Popen):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateJobObject.restype = wintypes.BOOL
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel.AssignProcessToJobObject(job, int(process._handle)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(job)
        raise ctypes.WinError(error)
    return kernel, job


def _resume_windows_process(process: subprocess.Popen) -> None:
    import ctypes
    from ctypes import wintypes

    resume = ctypes.WinDLL("ntdll").NtResumeProcess
    resume.argtypes = [wintypes.HANDLE]
    resume.restype = ctypes.c_long
    status = resume(int(process._handle))
    if status < 0:
        raise OSError(f"Не удалось запустить процесс загрузки (код {status})")


def _stop_process(process: subprocess.Popen, job=None) -> None:
    if os.name == "nt":
        if job:
            kernel, handle = job
            if not kernel.TerminateJobObject(handle, 1):
                import ctypes
                raise ctypes.WinError(ctypes.get_last_error())
        elif process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=10)


class DownloadWorker(QThread):
    message = Signal(str)
    progress_changed = Signal(int, int)
    result = Signal(str, str)
    stage = Signal(str)
    review = Signal(object)
    item = Signal(str)
    files = Signal(object)

    def __init__(self, source: str, value: str, tracks: list[tuple[str, ...]], settings: Settings, mode: str = "download") -> None:
        super().__init__()
        self.source = source
        self.value = value
        self.tracks = tracks
        self.settings = settings
        self.mode = mode

    def run(self) -> None:
        process = None
        job = None
        try:
            if self.isInterruptionRequested():
                self.result.emit("cancelled", "Загрузка остановлена")
                return
            settings = asdict(self.settings)
            settings["output"] = str(settings["output"])
            settings["ym_token_file"] = str(settings["ym_token_file"])
            payload = {"source": self.source, "value": self.value, "tracks": self.tracks, "settings": settings, "mode": self.mode}
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            process = subprocess.Popen(
                _worker_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", env=env,
                cwd=str(Path(__file__).resolve().parents[2]),
                # Suspend before the interpreter can start any child processes;
                # all descendants must join the job before work begins.
                creationflags=(subprocess.CREATE_NO_WINDOW | 0x00000004) if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
            )
            if os.name == "nt":
                job = _windows_job(process)
                _resume_windows_process(process)
            process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            process.stdin.close()
            lines: Queue[str | None] = Queue()

            def read_output() -> None:
                try:
                    for line in process.stdout:
                        lines.put(line)
                finally:
                    lines.put(None)

            Thread(target=read_output, daemon=True).start()
            got_result = False
            while True:
                if self.isInterruptionRequested():
                    _stop_process(process, job)
                    self.result.emit("cancelled", "Загрузка остановлена")
                    return
                try:
                    line = lines.get(timeout=0.1)
                except Empty:
                    continue
                if line is None:
                    break
                try:
                    kind, value = json.loads(line)
                except (ValueError, TypeError):
                    self.message.emit(line.rstrip())
                    continue
                if kind == "message":
                    self.message.emit(str(value))
                elif kind == "progress":
                    self.progress_changed.emit(*value)
                elif kind == "stage":
                    self.stage.emit(str(value))
                elif kind == "item":
                    self.item.emit(str(value))
                elif kind == "files":
                    self.files.emit(value)
                elif kind == "review":
                    got_result = True
                    self.review.emit(value)
                elif kind in {"finished", "partial", "error"}:
                    got_result = True
                    self.result.emit(kind, str(value))
            process.wait()
            if not got_result:
                self.result.emit("error", f"Процесс загрузки завершился с кодом {process.returncode}")
        except Exception as exc:
            if process is not None and process.poll() is None:
                try:
                    _stop_process(process, job)
                except Exception:
                    pass
            self.result.emit("error", str(exc))
        finally:
            if job:
                job[0].CloseHandle(job[1])
