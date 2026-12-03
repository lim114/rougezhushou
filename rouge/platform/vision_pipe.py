"""One reader and one writer can wait independently on this byte pipe."""

import os
import uuid

import pywintypes
import win32event
import win32file
import win32pipe

from rouge.core.vision_protocol import encode, receive


def operation():
    op = pywintypes.OVERLAPPED()
    op.hEvent = win32event.CreateEvent(None, True, False, None)
    return op


class Pipe:
    def __init__(self, handle, name):
        self.handle = handle
        self.name = name

    @classmethod
    def server(cls):
        name = rf"\\.\pipe\rouge-vision-{os.getpid()}-{uuid.uuid4()}"
        handle = win32pipe.CreateNamedPipe(
            name,
            win32pipe.PIPE_ACCESS_DUPLEX | win32file.FILE_FLAG_OVERLAPPED,
            win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_REJECT_REMOTE_CLIENTS,
            1,
            65536,
            65536,
            0,
            None,
        )
        server = cls(handle, name)
        server.pending = operation()
        win32pipe.ConnectNamedPipe(handle, server.pending)
        return server

    @classmethod
    def connect(cls, name):
        return cls(
            win32file.CreateFile(
                name,
                win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                win32file.FILE_FLAG_OVERLAPPED,
                None,
            ),
            name,
        )

    def accept(self, process):
        op = self.pending
        if win32event.WaitForSingleObject(op.hEvent, 0) == win32event.WAIT_TIMEOUT:
            ready = win32event.WaitForMultipleObjects(
                [op.hEvent, int(process._handle)], False, win32event.INFINITE
            )
            if ready != win32event.WAIT_OBJECT_0:
                win32file.CancelIo(self.handle)
                raise EOFError("识别进程在连接前退出")
            win32file.GetOverlappedResult(self.handle, op, True)

        return win32pipe.GetNamedPipeClientProcessId(self.handle)

    def read(self, size):
        op = operation()
        _, data = win32file.ReadFile(self.handle, size, op)
        count = win32file.GetOverlappedResult(self.handle, op, True)
        return bytes(data[:count])

    def recv(self, decoder):
        return receive(self.read, decoder)

    def send(self, message):
        data = encode(message)
        op = operation()
        win32file.WriteFile(self.handle, data, op)
        if win32file.GetOverlappedResult(self.handle, op, True) != len(data):
            raise EOFError("识别消息未完整写入")
