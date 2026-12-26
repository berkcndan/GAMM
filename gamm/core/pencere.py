"""Hesap penceresi: uygulamada GAMM'ın kendi penceresi, tarayıcı sürümünde Edge/Chrome. İkisi aynı arayüzü sunar.

js(ifade) · click(öğe veren ifade) · type(metin) · key("Enter" | "Shift+Enter" | "Escape") · show() · close()
Yalnızca core.egress oluşturur; o da önce gizlilik kapısına sorar.
"""
from __future__ import annotations

from typing import Any, Callable


class AppWindow:
    def __init__(self, shell, k: str, on_close: Callable[[], None]):
        self.shell, self.k, self.on_close = shell, k, on_close

    async def js(self, code: str) -> Any:
        return await self.shell.call("js", k=self.k, code=code)

    async def click(self, code: str) -> bool:
        return await self.shell.call("click", k=self.k, code=code)

    async def type(self, text: str) -> None:
        await self.shell.call("type", k=self.k, text=text)

    async def key(self, name: str) -> None:
        await self.shell.call("key", k=self.k, name=name)

    async def go(self, url: str) -> None:
        await self.shell.call("go", k=self.k, url=url, timeout=40)

    async def show(self) -> None:
        await self.shell.call("show", k=self.k)

    async def close(self) -> None:
        await self.shell.call("close", k=self.k, timeout=8)


class BrowserWindow:
    def __init__(self, ctx, page, on_close: Callable[[], None]):
        self.ctx, self.page, self._open = ctx, page, True

        def gone(*_) -> None:
            if self._open:
                self._open = False
                on_close()
        page.on("close", gone)
        ctx.on("close", gone)

    async def js(self, code: str) -> Any:
        return await self.page.evaluate(code)

    async def click(self, code: str) -> bool:
        el = (await self.page.evaluate_handle(code)).as_element()
        if el:
            await el.click()
        return el is not None

    async def type(self, text: str) -> None:
        await self.page.keyboard.insert_text(text)

    async def key(self, name: str) -> None:
        await self.page.keyboard.press(name)

    async def go(self, url: str) -> None:
        await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)

    async def show(self) -> None:
        await self.page.bring_to_front()

    async def close(self) -> None:
        self._open = False
        await self.ctx.close()
