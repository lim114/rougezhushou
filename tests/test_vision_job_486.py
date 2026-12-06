from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import pywintypes

from rouge.platform import job_object as jobs


@pytest.fixture
def job_api(monkeypatch):
    job = Mock()
    client = Mock()
    assign = Mock()
    active = Mock(return_value=jobs.win32con.STILL_ACTIVE)
    monkeypatch.setattr(jobs.win32job, "CreateJobObject", Mock(return_value=job))
    monkeypatch.setattr(jobs.win32job, "QueryInformationJobObject", Mock(
        return_value={"BasicLimitInformation": {"LimitFlags": 0}}
    ))
    monkeypatch.setattr(jobs.win32job, "SetInformationJobObject", Mock())
    monkeypatch.setattr(jobs.win32job, "AssignProcessToJobObject", assign)
    monkeypatch.setattr(jobs.win32process, "GetExitCodeProcess", active)
    monkeypatch.setattr(jobs.win32api, "OpenProcess", Mock(return_value=client))
    monkeypatch.setattr(jobs.win32job, "IsProcessInJob", Mock(side_effect=[False, True]))
    return job, client, assign, active


def denied():
    return pywintypes.error(5, "AssignProcessToJobObject", "Access is denied")


def test_exited_launcher_does_not_skip_real_client_assignment(job_api):
    job, client, assign, exit_code = job_api
    exit_code.return_value = 0
    assign.side_effect = [denied(), None]
    assert jobs.bind(SimpleNamespace(_handle=123)) is job
    jobs.bind_client(job, 456)
    exit_code.assert_called_once_with(123)
    assign.assert_called_with(job, client)
    client.Close.assert_called_once()


def test_active_process_denial_is_reported(job_api):
    job, _, assign, _ = job_api
    assign.side_effect = denied()
    with pytest.raises(pywintypes.error):
        jobs.bind(SimpleNamespace(_handle=123))
    job.Close.assert_called_once()


def test_real_client_denial_is_never_waived(job_api):
    _, client, assign, exit_code = job_api
    assign.side_effect = denied()
    with pytest.raises(pywintypes.error):
        jobs.bind_client(Mock(), 456)
    exit_code.assert_not_called()
    client.Close.assert_called_once()
