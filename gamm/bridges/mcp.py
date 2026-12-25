"""MCP istemcisi (stdio): standart MCP sunucularının araçlarını GAMM'ın araç kaydına ekler.

Sunucu bilgisayarında ayrı bir program olarak çalışır ve KENDİ ağına GAMM'ın gizlilik kapısı dışından çıkabilir; bu yüzden her
başlatma komutu gösterilerek onaylanır. Araçları modelce istenirse ayrıca sorulur; dönen metin yabancı veri sayılır.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from ..core.config import KEYS
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError


class Server:
    def __init__(self, name: str, command: str):
        self.name, self.command, self.proc, self.why, self.tools = name, command, None, "", []
        self._n, self._wait, self._task = 0, {}, None

    @property
    def on(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def start(self) -> None:
        argv = shlex.split(self.command, posix=sys.platform != "win32")
        argv = [a.strip('"') for a in argv]
        exe = shutil.which(argv[0]) if argv else None
        if not exe:
            raise ValueError(f"“{argv[0] if argv else ''}” bulunamadı. Kurulu mu?")
        env = {k: v for k, v in os.environ.items() if k not in KEYS.values() and not re.search(r"KEY|TOKEN|SECRET|PASSW", k, re.I)}
        self.proc = await asyncio.create_subprocess_exec(exe, *argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=Path.home(), env=env, limit=8 << 20,
                                                         **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
        self._task = asyncio.create_task(self._read())
        try:
            await self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "gamm", "version": "2"}}, 40)
            await self._send({"method": "notifications/initialized"})
            self.tools = [t for t in (await self.call("tools/list", {}, 20)).get("tools", []) if isinstance(t, dict) and re.fullmatch(r"[\w.-]{1,64}", str(t.get("name")))][:60]
        except BaseException:
            await self.stop()
            raise

    async def _send(self, m: dict) -> None:
        self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", **m}, ensure_ascii=False) + "\n").encode())
        await self.proc.stdin.drain()

    async def call(self, method: str, params: dict, timeout: float = 60) -> dict:
        if not self.on:
            raise ValueError(f"{self.name} çalışmıyor")
        self._n += 1
        f = self._wait[self._n] = asyncio.get_running_loop().create_future()
        await self._send({"id": self._n, "method": method, "params": params})
        try:
            return await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            raise ValueError(f"{self.name} {timeout:.0f} saniyede cevap vermedi") from None
        finally:
            self._wait.pop(self._n, None)

    async def _read(self) -> None:
        try:
            while line := await self.proc.stdout.readline():
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(m, dict):
                    continue
                if "method" in m and "id" in m:                    # sunucunun bizden istekleri: hiçbir yetki verilmez
                    await self._send({"id": m["id"], **({"result": {}} if m["method"] == "ping" else {"error": {"code": -32601, "message": "desteklenmiyor"}})})
                elif (f := self._wait.get(m.get("id"))) and not f.done():
                    f.set_exception(ValueError(str(m["error"].get("message", "hata"))[:300])) if m.get("error") else f.set_result(m.get("result") or {})
        except (ValueError, ConnectionError):
            pass
        for f in self._wait.values():
            if not f.done():
                f.set_exception(ValueError(f"{self.name} kapandı"))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        if self.on:
            self.proc.kill()
            await self.proc.wait()
        self.proc, self.tools = None, []


def register(app) -> None:
    path = app.cfg.data / "mcp.json"
    raw = read_json(path, [])
    servers = {s["name"]: Server(s["name"], s["command"]) for s in (raw if isinstance(raw, list) else []) if isinstance(s, dict) and {"name", "command"} <= s.keys()}
    app.mcp = servers

    def save() -> None:
        write_json(path, [{"name": s.name, "command": s.command} for s in servers.values()])

    def drop(s: Server) -> None:
        app.tools.remove(f"mcp_{fold(s.name)}_")

    def bind(s: Server) -> None:
        drop(s)
        for t in s.tools:
            async def run(args: dict, t=t) -> str:
                try:
                    r = await s.call("tools/call", {"name": t["name"], "arguments": args})
                except ValueError as e:
                    raise ToolError(str(e)) from None
                text = "\n".join(str(c.get("text", "")) if c.get("type") == "text" else f"[{c.get('type')}]" for c in r.get("content") or [] if isinstance(c, dict))[:8000]
                if r.get("isError"):
                    raise ToolError(text[:300] or "araç hata verdi")
                return text or "(boş sonuç)"
            about = " ".join(str(t.get("description", "")).split())[:300]
            schema = t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {"type": "object", "properties": {}}
            words = {fold(s.name)} | {w for w in re.split(r"[\W_]+", fold(t["name"])) if len(w) > 3}
            app.tools.add(Tool(f"mcp_{fold(s.name)}_{re.sub(r'[^a-zA-Z0-9_]', '_', t['name'])}"[:64], about or t["name"], run, "mcp.call", hint="|".join(map(re.escape, words)), schema=schema,
                               yields=frozenset({"contact"}), detail=lambda a, t=t: f"{s.name} · {t['name']}\n{json.dumps(a, ensure_ascii=False)[:1500]}"))

    async def view(d):
        return [{"name": s.name, "command": s.command, "on": s.on, "why": s.why, "tools": [{"name": t["name"], "about": str(t.get("description", ""))[:160]} for t in s.tools]} for s in servers.values()]

    async def add(d):
        name = re.sub(r"[^\w-]", "", str(d["name"]))[:24]
        cmd = str(d["command"]).strip()[:500]
        if not name or not cmd or "\n" in cmd:
            raise ValueError("Ad ve tek satırlık komut gerekli.")
        if name in servers:
            raise ValueError("Bu adda bir sunucu var.")
        servers[name] = Server(name, cmd)
        save()

    async def start(d):
        s = servers[str(d["name"])]
        if s.on:
            return
        if app.gate.lock:
            raise ValueError("Dışarıya kapalısın; MCP sunucuları internete kendileri çıkabildiği için başlatılmaz.")
        if not await app.perms.allow("pc.command", "user", f"MCP sunucusu başlatılacak. Bu program bilgisayarında çalışır ve internete GAMM'ın gizlilik kapısından geçmeden çıkabilir; güvenmiyorsan başlatma:\n{s.command}"):
            return
        try:
            await s.start()
            s.why = ""
            bind(s)
        except (ValueError, OSError) as e:
            s.why = str(e)[:200]
            raise ValueError(f"{s.name} başlatılamadı: {s.why}") from None

    async def stop(d):
        s = servers[str(d["name"])]
        drop(s)
        await s.stop()

    async def remove(d):
        await stop(d)
        servers.pop(str(d["name"]))
        save()

    async def stop_all():
        for s in servers.values():
            drop(s)
            await s.stop()

    async def on_lock(ev):
        if ev.data["lock"]:
            await stop_all()

    async def boot():
        app.bus.on("privacy.changed", handler=on_lock, name="mcp")
    app.starts.append(boot)
    app.stops.append(stop_all)
    for n, f in (("view", view), ("add", add), ("start", start), ("stop", stop), ("remove", remove)):
        app.command(f"mcp.{n}", f)
