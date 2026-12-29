"""Bounded non-seekable PCM stream for pyatv."""
import io
import queue
import struct
import threading


def allowed(names, target, default_is_cable):
    return bool(names) and not default_is_cable and all(
        name.casefold() == target.casefold() for name in names
    )


class LiveWave(io.BufferedIOBase):
    def __init__(self, rate):
        self.blocks = queue.Queue(100)
        self.done = threading.Event()
        self.buf = bytearray(struct.pack(
            "<4sI4s4sIHHIIHH4sI", b"RIFF", 0xffffffff, b"WAVE", b"fmt ",
            16, 1, 2, rate, rate * 4, 4, 16, b"data", 0xffffffd8
        ))

    def push(self, data):
        if self.blocks.full():
            try:
                self.blocks.get_nowait()
            except queue.Empty:
                pass
        self.blocks.put_nowait(data)

    def read(self, size=-1):
        if size < 0:
            size = 4096
        while len(self.buf) < size and not self.done.is_set():
            try:
                self.buf.extend(self.blocks.get(timeout=0.1))
            except queue.Empty:
                continue
        if self.done.is_set():
            return b""
        chunk = self.buf[:size]
        del self.buf[:size]
        return bytes(chunk)
