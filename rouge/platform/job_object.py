"""The parent owns the only job handle. Windows closes it even on forced exit."""

import uuid
import pywintypes
import win32api
import win32con
import win32job
import win32process
import winerror


def bind_client(job, pid):
    # Windows venv launchers can already have spawned the interpreter.
    handle = win32api.OpenProcess(
        win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE | win32con.PROCESS_QUERY_INFORMATION,
        False,
        pid,
    )
    try:
        if not win32job.IsProcessInJob(handle, job):
            win32job.AssignProcessToJobObject(job, handle)
            if not win32job.IsProcessInJob(handle, job):
                raise OSError(f"识别进程 {pid} 未加入当前 Job Object")
    finally:
        handle.Close()


def bind(process):
    job = win32job.CreateJobObject(None, "rouge-vision-" + uuid.uuid4().hex)
    kind = win32job.JobObjectExtendedLimitInformation
    limits = win32job.QueryInformationJobObject(job, kind)
    limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, kind, limits)
    handle = int(process._handle)
    try:
        win32job.AssignProcessToJobObject(job, handle)
    except pywintypes.error as error:
        if (error.winerror != winerror.ERROR_ACCESS_DENIED
                or win32process.GetExitCodeProcess(handle) == win32con.STILL_ACTIVE):
            job.Close()
            raise
        # The PID reported by the pipe still has to pass bind_client.
    return job
