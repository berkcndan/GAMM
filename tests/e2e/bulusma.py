"""PeerJS buluşma sunucusunun küçük taklidi: bulusma.py <düz port> <TLS port> <sertifika> <anahtar>. Gördüğü zarfları stdout'a yazar."""
import asyncio
import json
import ssl
import sys
from urllib.parse import parse_qs, urlsplit

import websockets

peers: dict = {}
tokens: dict = {}


async def peer(ws):
    me = parse_qs(urlsplit(ws.request.path).query)["id"][0]
    tok = parse_qs(urlsplit(ws.request.path).query).get("token", [""])[0]
    if me in peers and tokens.get(me) != tok:
        await ws.send('{"type":"ID-TAKEN"}')
        return
    peers[me], tokens[me] = ws, tok
    await ws.send('{"type":"OPEN"}')
    try:
        async for raw in ws:
            m = json.loads(raw)
            p = m.get("payload") or {}
            if m["type"] in ("OFFER", "ANSWER") and not (isinstance(p.get("sdp"), dict) and p["sdp"].get("sdp", "").startswith("v=0") and p.get("connectionId")):
                await ws.close(1000)                             # gerçek sunucu gibi: biçim dışı mesajda hattı kapatır
                return
            if m["type"] in ("OFFER", "ANSWER", "LEAVE"):
                print(raw, flush=True)
                if m["dst"] in peers:
                    await peers[m["dst"]].send(json.dumps({**m, "src": me}))
                elif m["type"] == "OFFER":                       # gerçek sunucu karşı taraf 5 saniye gelmezse böyle bildirir
                    await ws.send(json.dumps({"type": "EXPIRE", "src": m["dst"], "dst": me}))
    except websockets.ConnectionClosed:
        pass
    finally:
        if peers.get(me) is ws:
            peers.pop(me)


async def main():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(sys.argv[3], sys.argv[4])
    async with websockets.serve(peer, "127.0.0.1", int(sys.argv[1])), websockets.serve(peer, "127.0.0.1", int(sys.argv[2]), ssl=ctx):
        await asyncio.Future()
asyncio.run(main())
