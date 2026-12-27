"""Yarıda kesilen bağlantı dinlenen kapıyı kapatmamalı."""
import asyncio

import pytest

from gamm.core.dinle import lasting


class Sock:
    open = True

    def fileno(self):
        return 5 if self.open else -1

    def close(self):
        self.closed = True


def scripted(*steps):
    steps, calls = list(steps), []

    def accept(self, listener):
        calls.append(1)
        s = steps.pop(0)
        if s == "raise":
            raise OSError(64, "senkron")
        f = asyncio.get_running_loop().create_future()
        if isinstance(s, BaseException):
            f.set_exception(s)
        elif s is not None:
            f.set_result(s)
        calls.append(f)
        return f
    return lasting(accept), calls


async def test_broken_connection_is_skipped():
    ok = (Sock(), ("127.0.0.1", 1))
    accept, _ = scripted(OSError(64, "ağ adı yok"), "raise", ok)
    assert await asyncio.wait_for(accept(None, Sock()), 2) == ok


async def test_closed_listener_and_other_errors_still_end():
    shut = Sock()
    shut.open = False
    accept, _ = scripted(OSError(64, "x"))
    with pytest.raises(OSError):
        await accept(None, shut)
    accept, _ = scripted(ValueError("x"))
    with pytest.raises(ValueError):
        await accept(None, Sock())


async def test_cancel_reaches_the_real_accept():
    accept, calls = scripted(None)
    f = accept(None, Sock())
    f.cancel()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert calls[-1].cancelled()
