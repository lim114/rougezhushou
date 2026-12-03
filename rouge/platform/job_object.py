"""The parent owns the only job handle. Windows closes it even on forced exit."""

import uuid
import win32job, win32api, win32con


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
    finally:
        handle.Close()


def bind(process):
    job = win32job.CreateJobObject(None, "rouge-vision-" + uuid.uuid4().hex)
    kind = win32job.JobObjectExtendedLimitInformation
    limits = win32job.QueryInformationJobObject(job, kind)
    limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, kind, limits)
    win32job.AssignProcessToJobObject(job, int(process._handle))
    return job
