"""Labo et serveur MCP, avec un faux serveur de calcul."""
import base64
from io import BytesIO
import json

from fastapi.testclient import TestClient
from PIL import Image

import jobs
import lab
import mcp_server as mcp
import native
import server

CODE = "def corrige(N, S, r):\n    return N\n"


def test_lab(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(jobs, "_fills", {})
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    png = BytesIO()
    Image.new("RGB", (4, 3)).save(png, "PNG")
    photo = api.post("/api/one/import", files={"file": ("private-name.png", png.getvalue())}).json()[0]
    (tmp_path / "one/Output/a.splat").write_bytes(b"\0" * 32)
    made = dict(moteur="sapiens1", focale=50, valeurs={})
    base = dict(id="base", kind="gs", name="Sapiens2 splats", file="Output/a.splat", native="atelier_1", source=photo["id"], generation=made)
    server.commit(tmp_path / "one", [photo, base, dict(base, id="lam", generation=dict(made, moteur="lam"))])
    sent, alike, answer = [], {}, dict(verdict="better", gains=["nose"], losses=[], remaining=[], problems=[dict(zone="nose", what="Nose too long")], before=dict(zones={}))

    def call(route, data=None, output=None):
        sent.append((route, data))
        if output:
            output.write_bytes(b"\0" * 32)
        if route == "/api/labo_visages":
            return dict(pareil={"|".join(sorted((a, b))): alike["score"] for a in data["noms"] for b in data["noms"] if a != b})
        if route.startswith("/api/labo/") and answer.get("fail"):
            raise server.HTTPException(502, "Fix refused")
        return dict(fini=True, ok=True, rapport=answer)

    monkeypatch.setattr(native, "call", call)
    monkeypatch.setattr(native, "offered", lambda: [])
    monkeypatch.setattr(mcp, "api", lambda route, body=None, raw=False: _answer(api, route, body, raw))
    tool = lambda name, **a: mcp.answer(dict(id=1, method="tools/call", params=dict(name=name, arguments=a)))["result"]
    read = lambda name, **a: json.loads(tool(name, **a)["content"][0]["text"])

    assert "private-name" not in tool("list_results", workspace="one")["content"][0]["text"]
    assert read("diagnose", workspace="one", id="base")["problems"][0]["zone"] == "nose"
    assert tool("diagnose", workspace="one", id="lam")["isError"]
    ask = dict(workspace="one", id="base", title="Shorter nose", why="the nose sticks out", zones=["nose"], code=CODE)
    first = read("try_new_fix", **ask)
    assert set(first) == {"key", "state", "waiting", "next"}  # aucun chemin du poste
    out = read("wait_for_result", seconds=10)["finished"][0]
    assert out["state"] == "done" and out["report"]["verdict"] == "better"
    found = next(x for x in api.get("/api/one").json() if x.get("modifier"))
    assert found["parent"] == "base" and found["active"] and found["name"] == "Fix · Experimental · Shorter nose"
    assert "already" in read("try_new_fix", **ask)
    assert any(r.startswith("/api/labo_depot/labo_") and isinstance(d, bytes) for r, d in sent)

    for score, person in ((.9, "same person"), (.3, "unsure"), (.05, "other person")):
        alike["score"] = score
        r = read("check_on_others", key=first["key"], results=[dict(workspace="one", id="base")])
        assert r["checked"][0]["person"] == person and r["advice"].startswith("Keep it")
    r = read("check_on_others", key=first["key"], results=[dict(workspace="one", id="base")] * 2)
    assert r["other_people"] == 2 and r["advice"].startswith("General")

    answer["fail"] = True
    second = read("try_new_fix", **dict(ask, title="Other", settings={"gain": 2}))
    assert read("wait_for_result", seconds=10)["finished"][0]["state"] == "failed"
    assert lab.read(second["key"])["trials"][0]["verdict"] == "failed"
    assert read("record_user_verdict", key=first["key"], verdict="drop", note="still long")["verdict"] == "drop"
    assert {h["key"] for h in read("history", zone="nose")} == {first["key"], second["key"], "recette_profondeur", "recette_equerre", "recette_relief"}
    assert tool("show_board", board="labo_" + "0" * 12)["isError"]
    assert tool("try_new_fix", **dict(ask, zones=["elbow"]))["isError"] and tool("read_fix", key="../x")["isError"]
    assert not native.known("ia_" + "0" * 12)


def _answer(api, route, body, raw):
    r = api.get(route) if body is None else api.post(route, json=body)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code}: {r.json()['detail']}")
    return r.content if raw else r.json()


def test_protocol(monkeypatch):
    ask = lambda method, **p: mcp.answer(dict(id=7, method=method, params=p))
    assert ask("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"] == "2025-06-18"
    assert mcp.answer(dict(method="notifications/initialized")) is None
    tools = ask("tools/list")["result"]["tools"]
    assert {t["name"] for t in tools} == set(mcp.TOOLS) and all(set(t["inputSchema"]["required"]) <= set(t["inputSchema"]["properties"]) for t in tools)
    assert ask("x")["error"]["code"] == -32601 and ask("tools/call", name="open")["error"]["code"] == -32602
    assert ask("tools/call", name="diagnose", arguments={})["result"]["isError"]
    assert (mcp.HERE.parent / "tools/atelier_3d/tete/recettes/relief.py").read_text("utf8") in mcp.fix_guide()
    monkeypatch.setattr(mcp, "IMAGES", True)
    monkeypatch.setattr(mcp, "api", lambda *a, **k: b"jpg")
    assert ask("tools/call", name="show_board", arguments=dict(board="b"))["result"]["content"][0]["data"] == base64.b64encode(b"jpg").decode()
