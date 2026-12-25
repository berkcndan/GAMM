"""Anlama sistemini GERÇEK bir modelle ölçer (elle çalıştırılır; pytest toplamaz).

python tests/anlama_olc.py http://127.0.0.1:8091 [ad süzgeci]      OpenAI uyumlu herhangi bir yerel sunucu: llama-server, Ollama (/v1)...
Karakteri bilinen sohbetlerde: beklenen işaret bulundu mu, olmaması gereken satır çıktı mı?
"""
import asyncio
import os
import sys
import time
from pathlib import Path

import httpx

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent / "ornek")]
from gamm.memory import karakter as K                                                                              # noqa: E402
from sohbetler import CHATS                                                                                        # noqa: E402

URL, ONLY = sys.argv[1], sys.argv[2:]
EFFORT = os.environ.get("CABA", "medium")                  # GAMM ağır işlerde Groq'a "medium" ister


class Quota:
    soonest = staticmethod(lambda: None)


class Brain:
    quota = Quota()

    def __init__(self):
        self.log = []

    async def ask(self, prompt, *, system="", needs=(), heavy=False, max_tokens=600, info=None, **_):
        t = time.time()
        async with httpx.AsyncClient(timeout=1500) as c:
            r = (await c.post(URL + "/v1/chat/completions", json={"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}], "max_tokens": max_tokens + 2000, "temperature": .5, "reasoning_effort": EFFORT})).json()
        out = r["choices"][0]["message"]["content"] or ""
        self.log.append(out)
        print(f"   · {time.time() - t:.0f} sn, giren {r['usage']['prompt_tokens']}, çıkan {r['usage']['completion_tokens']}", flush=True)
        return out


class People:
    def __init__(self):
        self.cards = {}

    def ensure(self, s, uid, name, ts=None):
        self.cards.setdefault(uid, {})
        return uid

    def save(self):
        pass


class App:
    def __init__(self):
        self.brain, self.people = Brain(), People()


async def main():
    good = bad = 0
    for who, c in CHATS.items():
        if ONLY and not any(o.lower() in who.lower() for o in ONLY):
            continue
        app = App()
        print(f"\n===== {who}", flush=True)
        try:
            r = await K.study(app, "whatsapp", c["msgs"], who)
        except ValueError as e:
            print("   HATA", e)
            bad += 1
            continue
        finally:
            Path(f"/tmp/anlama-{who.split()[0]}.json").write_text("\n\n#####\n\n".join(app.brain.log))
        b = app.people.cards[r["key"]]["bond"]
        print(f"   yakınlık {b['close']} ({b['level']}), uyum {b['match']} | {b['summary']}")
        for t in r["traits"]:
            print(f"   huy     {t['title']}: {t['text']} [{t['n']}]")
        for k in ("sevgi", "mesafe", "baski", "ortak", "surtusme"):
            for x in b[k]:
                print(f"   {k:8}{x['text']} [{x['n']}]")
        print("   anı     " + " | ".join(m["text"] for m in b["memories"]))
        print("   öneri   " + r["tip"], "| denetlendi" if r["checked"] else "| DENETLENEMEDİ")
        for k in c["var"]:
            ok = bool(b[k])
            good, bad = good + ok, bad + (not ok)
            print(f"   {'✓' if ok else '✗'} {k} bulunmalıydı")
        for k in c["yok"]:
            ok = not b[k]
            good, bad = good + ok, bad + (not ok)
            print(f"   {'✓' if ok else '✗'} {k} olmamalıydı")
        ok = c["close"][0] <= b["close"] <= c["close"][1]
        good, bad = good + ok, bad + (not ok)
        print(f"   {'✓' if ok else '✗'} yakınlık {c['close']}")
    print(f"\nSONUÇ: {good} doğru, {bad} yanlış")

if __name__ == "__main__":
    asyncio.run(main())
