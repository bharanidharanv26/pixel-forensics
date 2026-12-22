"""Opt-in, time-limited access to the same local models on a trusted home LAN."""
import base64
import ipaddress
import secrets
import socket
import time
from io import BytesIO
from threading import Lock, Thread, Timer

import qrcode
import uvicorn
from fastapi import HTTPException, Request
from starlette.responses import PlainTextResponse, RedirectResponse


def lan_address():
    # Ask the routing table for a suitable source address, without sending any packets.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.168.254.254", 80))
        addr = ipaddress.ip_address(sock.getsockname()[0])
    if not any(addr in ipaddress.ip_network(block) for block in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise OSError("No home LAN")
    return str(addr)


class PhoneAccess:
    def __init__(self):
        self.lock = Lock()
        self.server = None
        self.timer = None

    def stop(self):
        if self.server:
            self.server.should_exit = True
            self.timer.cancel()
            self.server = None

    def start(self, app, addr):
        token = secrets.token_urlsafe(24)
        deadline = time.monotonic() + 3600
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((addr, 0))
            listener.listen(8)
        except OSError:
            listener.close()
            raise
        host = f"{addr}:{listener.getsockname()[1]}"
        join = "/join/" + token

        async def gate(scope, receive, send):
            if scope["type"] != "http":
                return
            request = Request(scope)
            if (server.should_exit or time.monotonic() >= deadline or request.headers.get("host") != host
                    or request.url.path.startswith("/api/phone")):
                response = PlainTextResponse("Access denied.", 403)
            elif secrets.compare_digest(scope["path"].encode(), join.encode()):
                response = RedirectResponse("/", status_code=303, headers={"Cache-Control":"no-store", "Referrer-Policy":"no-referrer"})
                response.set_cookie("lensora", token, max_age=3600, httponly=True, samesite="lax")
            elif secrets.compare_digest(request.cookies.get("lensora", "").encode(), token.encode()):
                return await app(scope, receive, send)
            else:
                response = PlainTextResponse("Scan the QR code in AI detector on your computer.", 403)
            await response(scope, receive, send)

        config = uvicorn.Config(gate, lifespan="off", access_log=False, proxy_headers=False,
                                ws="none", limit_concurrency=12, log_config=None)
        server = uvicorn.Server(config)
        self.server = server
        self.url = f"http://{host}{join}"
        self.expires = int(time.time()+3600)
        Thread(target=server.run, kwargs={"sockets":[listener]}, daemon=True).start()

        def expire():
            with self.lock:
                if self.server is server:
                    self.stop()
        self.timer = Timer(3600, expire)
        self.timer.daemon = True
        self.timer.start()

    def control(self, request: Request, action: str):
        if (request.client.host not in {"127.0.0.1", "::1"} or
                request.url.hostname not in {"127.0.0.1", "localhost", "::1"}):
            raise HTTPException(403, "Manage phone access on the host computer.")
        with self.lock:
            if action == "stop":
                self.stop()
            if action == "start" and not self.server:
                try:
                    self.start(request.app, lan_address())
                except OSError:
                    raise HTTPException(409, "Connect this computer to a trusted home Wi-Fi network and try again.")
            if not self.server:
                return {"enabled":False}
            out = BytesIO()
            qrcode.make(self.url, box_size=6).save(out, format="PNG")
            return {"enabled":True, "expires":self.expires,
                    "qr":"data:image/png;base64,"+base64.b64encode(out.getvalue()).decode()}
