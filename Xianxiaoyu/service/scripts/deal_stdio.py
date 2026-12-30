"""Electron 离线演示专用的行协议，只能调用本地模拟议价路由。"""

import json
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent.deal_authority import AuthorityCheck
from agent.deal_port import Check, Receipt
from deal_routes import lab_router


class DemoCheck(AuthorityCheck):
    unavailable = False

    async def check(self, request: Check) -> Receipt:
        if self.unavailable:
            raise TimeoutError
        return await super().check(request)


def serve(database: Path) -> None:
    app = FastAPI()
    port = DemoCheck()
    app.include_router(lab_router(database, port=port))
    with TestClient(app, raise_server_exceptions=False) as client:
        for line in sys.stdin:
            try:
                msg = json.loads(line)
                if msg["method"] not in ("GET", "POST"):
                    raise ValueError
                port.unavailable = msg["fault"] is True
                response = client.request(msg["method"], "/api/pricing/lab", json=msg.get("body"))
                answer = {
                    "status": response.status_code,
                    "data": response.json() if response.is_success else None,
                }
            except Exception:
                answer = {"status": 500, "data": None}
            print(json.dumps(answer, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    if "--demo-test" in sys.argv:
        import tempfile

        serve(Path(tempfile.gettempdir()) / "desktop-test.sqlite3")
    else:
        serve(Path("data/desktop-demo.sqlite3"))
