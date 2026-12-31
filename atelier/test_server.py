from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

import json
import server


def test_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    assert api.post("/api/demo").json() == []
    assert api.post("/api/demo").status_code == 409
    photo = BytesIO()
    Image.new("RGB", (80, 40), "gray").save(photo, "PNG")
    files = {"file": ("sample.png", photo.getvalue())}
    post = lambda url: api.post("/api/demo/import"+url, files=files)
    src = post("").json()[0]
    assert post("").status_code == 409
    assert post("?rename=true").json()[1]["name"] == "sample_2.png"

    def run(x, tool):
        return api.post("/api/demo/run/"+x["id"], json={"tool":tool,"focal":50}).json()[-1]

    variant = run(src, "crop")
    assert variant["focal"] > 50
    assert run(variant, "edges")["parent"] == variant["id"]
    cloud = run(variant, "cloud")
    assert api.get("/api/demo/file/"+cloud["id"]).content.startswith(b"ply")
    assert api.get("/api/demo/file/"+src["id"]).content == photo.getvalue()
    assert len(api.get("/api/demo").json()) == 5
    assert api.post("/api/CON").status_code == 422


def test_native(tmp_path, monkeypatch):
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    assert api.post("/api/bad", headers={"origin":"http://example.org"}).status_code==403
    api.post("/api/photo")
    png = BytesIO()
    Image.new("RGB",(4,3),"green").save(png,"PNG")
    files = {"file":("a.png",png.getvalue())}
    src = api.post("/api/photo/import", files=files).json()[0]
    def worker(route, data=None, output=None):
        if output:
            output.write_bytes(png.getvalue() if output.suffix == ".png" else b"glTF")
            return
        if route.startswith("/api/depot/"):
            return {"chemin":"source.png"}
        if route == "/api/generer":
            assert data["photos"][0]["focale"]=="50.0mm"
            assert data["options"]["forme"]=="gnm"
            return {"ok":True,"nom":data["nom"]}
        if route == "/api/tete/T":
            return {"couches":[{"nom":"T","url":"/tetes/T/studio/T.glb"}]}
        if route == "/api/topologie/T":
            assert data["source"]=="mesh" and data["vers"]=="mhr"
            return {"fichiers":[{"nom":f,"url":"/tetes/T/topologie/mhr/"+f} for f in ["mhr.glb","albedo.png"]]}
        raise AssertionError(route)
    monkeypatch.setattr(native,"call",worker)
    assert api.post("/api/photo/generate/"+src["id"],json={"moteur":"gnm","focale":50}).json()["ok"]
    route="/api/photo/collect/T"
    assert api.post(route).json()[-1]["head"]
    assert api.post(route,json={"vers":"absent"}).status_code==422
    mesh,tex=api.post(route,json={"vers":"mhr"}).json()[-2:]
    assert tex["parent"]==mesh["id"]
    key=tex["id"]
    assert api.post("/api/photo/replace/"+key, files=files).json()[-1]["versions"]==[tex["file"]]
    assert api.post("/api/photo/restore/"+key).json()[-1]["file"]==tex["file"]
    assert api.post("/api/photo/open/"+key+"?editor=unknown").status_code==422
    assert "/api/{space}/collect/{name}" in api.get("/openapi.json").json()["paths"]
    assert key not in api.get("/diagnostics").text


def test_suggestions(tmp_path, monkeypatch):
    monkeypatch.setattr(server,"ROOT",tmp_path)
    api=TestClient(server.app,base_url="http://127.0.0.1:8000")
    api.post("/api/x")
    d,_=server.project("x")
    server.commit(d,[dict(kind="mesh",head=True,id="t",file="private.glb")])
    url="/api/x/pose/t"
    assert api.post(url,json={"values":[0]*9}).status_code==422
    values=[1,2,3,4,5,6,1,1,1]
    assert api.post(url,json={"values":values}).status_code==200
    data=api.get("/assistant/x/t").json()
    assert data["pose"]==values and data["actions"]==["pose","topologie"]
    assert "private" not in str(data)


def test_external_splats(tmp_path, monkeypatch):
    import native
    calls = []

    def worker(route, output=None):
        if output is None:
            urls = ["/nuages/Test/lam.splat?123", "/nuages/Other/lam.splat",
                    "/nuages/Test/a/b.splat", "/nuages/Test/a.png",
                    "https://example.org/nuages/Test/lam.splat"]
            return {"couches": [{"nom": "LAM", "url": url} for url in urls]}
        calls.append(route)
        output.write_bytes(bytes(32))

    monkeypatch.setattr(native, "call", worker)
    layers = native.collect("Test", None, tmp_path)
    assert calls == ["/nuages/Test/lam.splat"]
    assert len(layers) == 1 and layers[0][2] == "gs"


def test_head_parameters(tmp_path, monkeypatch):
    import native
    import pytest
    image = tmp_path / "input.png"
    image.touch()
    calls = []

    def worker(route, data):
        calls.append(data)
        return {"chemin": "source.png", "ok": True}

    monkeypatch.setattr(native, "call", worker)
    for moteur in ("gnm", "p3d"):
        req = native.Generation(moteur=moteur, focale=50, valeurs={
            "texture": "4096", "peau": True, "menton": False})
        native.generate("Test", [(image, 50)], req)
        assert calls[-1]["options"] == {**dict.fromkeys(native.FIXES, False), "forme": moteur,
                                        "texture": 4096, "peau": True, "relief": 0.0}
    native.generate("Test", [(image, 50)], native.Generation(moteur="gnm", focale=50, valeurs={"relief": True}))
    assert calls[-1]["options"]["relief"] == 1.0
    assert not any(native.head_options({})[k] for k in native.FIXES)  # sortie brute sans rien demander
    assert native.head_options({"texture": 4096})["texture"] == 4096
    assert native.head_options({"texture": "auto"})["texture"] == "auto"
    for bad in [{"forme": "gnm"}, {"texture": 1200}, {"peau": "false"}]:
        with pytest.raises(native.HTTPException) as exc:
            native.head_options(bad)
        assert exc.value.status_code == 422


def test_job_recovery(tmp_path, monkeypatch):
    import native
    import jobs
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    for space in ("one", "two"):
        api.post("/api/"+space)
    d, _ = server.project("one")
    server.commit(d, [dict(kind="photo", id="input", file="Input/image.png")])
    monkeypatch.setattr(native, "generate", lambda name, *_: {"nom": name})
    route = "/api/one/generate/input"
    req = dict(moteur="gnm", focale=42, valeurs={"peau": True})
    name = api.post(route, json=req).json()["nom"]
    assert api.post(route, json=req).status_code == 409
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    ticket = api.get("/native/job").json()
    assert ticket["space"] == "one" and ticket["source"] == "input"
    state = dict(nom=name, fini=False, secondes=8)
    monkeypatch.setattr(native, "call", lambda url: state if url=="/api/etat" else [])
    url = "/native/job/"+name
    assert api.post(url).json() == {"phase":"running", "seconds":8}
    state.update(nom="other")
    assert api.post(url).json()["phase"] == "unknown"
    state.update(nom=name, fini=True, code=0)
    def collect(n, conversion, folder):
        f = folder / "test.glb"
        f.write_bytes(b"glTF")
        return [("mesh",f,"mesh",True)]
    monkeypatch.setattr(native, "collect", collect)
    item = api.post(url).json()["assets"][0]
    assert item["source"]=="input" and item["generation"]=={**req,"valeurs":native.head_options(req["valeurs"]),"base":None,"media":[],"frames":16,"parts":[],"body":None,"before":False,"after":False} and item["focal"]==42
    assert api.get("/api/two").json()==[]
    jobs.write(tmp_path, ticket)  # interruption entre commit et acquittement
    assert api.post(url).json()["assets"] == [item]
    assert len(api.get("/api/one").json())==2
    assert api.get("/native/job").json() is None
    jobs.write(tmp_path, ticket)
    state.update(code=1)
    assert api.post(url).json()["phase"]=="failed"
    assert api.get("/native/job").json() is None
    jobs.write(tmp_path,ticket)
    api.delete(url)
    assert api.get("/native/job").json() is None
    assert len(api.get("/api/one").json())==2


def test_raw_splats(monkeypatch):
    import native
    engine = dict(cle="sapiens", nom="Sapiens2", seul=True, pret=True, valeurs={"affiner": True, "normales": True},
                  parametres=[dict(cle="affiner", nom="Caler", type="case"), dict(cle="normales", nom="Normales", type="case")])
    monkeypatch.setattr(native, "call", lambda route: [engine])
    found = native.engines()[0]
    assert found["fixes"] == ["affiner"] and found["valeurs"] == {"affiner": False, "normales": True}
    ask = lambda **v: native.effective(native.Generation(moteur="sapiens", focale=50, valeurs=v))
    assert ask(normales=True) == {"affiner": False, "normales": True}
    assert ask(affiner=True) == {"affiner": True}


def test_fix_goes_under_its_base(tmp_path, monkeypatch):
    """Un fix refait un résultat à part, rangé sous la génération brute, qui reste intacte."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png")])
    monkeypatch.setattr(native, "generate", lambda name, *_: {"nom": name})
    count = iter(range(9))

    def files(n, conversion, folder):
        f = folder / "t.glb"
        f.write_bytes(b"glTF%d" % next(count))
        return [("maillage", f, "mesh", True), ("cils", f, "mesh", False)]
    monkeypatch.setattr(native, "collect", files)

    def make(**more):
        name = api.post("/api/one/generate/p", json=dict(moteur="gnm", focale=50, **more)).json()["nom"]
        monkeypatch.setattr(native, "call", lambda url: dict(nom=name, fini=True, code=0))
        return api.post("/native/job/"+name).json()["assets"]
    base = make()[0]
    content = api.get("/api/one/file/"+base["id"]).content
    assert not any(base["generation"]["valeurs"][k] for k in native.FIXES)
    fixed = make(valeurs={"menton": True}, base=base["id"])
    assert fixed[0]["parent"] == base["id"] and fixed[0]["name"] == "Fix · Chin height"
    assert fixed[1]["parent"] == fixed[0]["id"]
    again = make(valeurs={"menton": True, "cils": True}, base=fixed[1]["id"])[0]
    assert again["parent"] == base["id"]  # un fix de fix reste sous la base
    assert api.get("/api/one/file/"+base["id"]).content == content
    assert api.get("/api/one").json()[1] == {**base, "name": "Mesh"}
    assert api.post("/api/one/generate/p", json=dict(moteur="p3d", focale=50, base=base["id"])).status_code == 422


def test_import_accepte_tous_les_noms(tmp_path, monkeypatch):
    """Un nom long, accentué ou avec des signes est nettoyé, jamais refusé."""
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/demo")
    photo = BytesIO()
    Image.new("RGB", (8, 8), "gray").save(photo, "PNG")
    noms = {"l'été, à la mer & co.PNG": "l_été_ à la mer _ co.png", "x" * 180 + ".png": "x" * 80 + ".png",
            "[1] photo+😀.png": "1_ photo.png", "con.png": "photo_con.png", "(2).png": "photo_(2).png",
            "😀.png": "photo.png", "..\\..\\dehors.png": "dehors.png", "fin .png": "fin.png"}
    for nom, attendu in noms.items():
        r = api.post("/api/demo/import", files={"file": (nom, photo.getvalue())})
        assert r.status_code == 200, (nom, r.text)
        x = r.json()[-1]
        assert x["name"] == attendu
        assert api.get("/api/demo/file/" + x["id"]).content == photo.getvalue()
    assert {p.name for p in tmp_path.iterdir() if p.is_dir()} == {"demo"}
    assert len(list((tmp_path / "demo/Input").iterdir())) == len(noms)


def test_splat_transforme_sous_l_original(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/demo")
    d = tmp_path / "demo"
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.splat").write_bytes(b"a" * 64)
    server.commit(d, [dict(id="base", name="tête", kind="gs", file="Output/a/0.splat", native="x", group="g",
                           focal=50, job="j", generation={"moteur": "sapiens1"})])
    pose = "[0,0,0,0,10,0,1.2,1,1]"
    send = lambda data, values=pose, key="base": api.post(
        f"/api/demo/transform/{key}", files={"file": ("s.splat", data)}, data={"values": values})
    base, new = send(b"b" * 64).json()
    assert new["parent"] == "base" and new["transform"][4] == 10 and "job" not in new and "pose" not in new
    assert api.get("/api/demo/file/" + new["id"]).content == b"b" * 64
    assert api.get("/api/demo/file/base").content == b"a" * 64
    assert send(b"b" * 32).status_code == 422
    for bad in ("[1]", "pas du json", "[0,0,0,0,0,0,0,1,1]", "[NaN,0,0,0,0,0,1,1,1]"):
        assert send(b"b" * 64, bad).status_code == 422, bad
    assert len(list((d / "Output").iterdir())) == 2


def test_fix_isoles_activables_et_retrait(tmp_path, monkeypatch):
    """Plusieurs fix cochés : un calcul chacun, à la suite, puis activation sans recalcul."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png")])
    sent = []
    monkeypatch.setattr(native, "generate", lambda name, image, req: sent.append(req) or {"nom": name})

    def files(n, conversion, folder):
        (folder / "t.glb").write_bytes(b"glTF")
        return [("maillage", folder / "t.glb", "mesh", True), ("cils", folder / "t.glb", "mesh", False)]
    monkeypatch.setattr(native, "collect", files)

    def finish(code=0):
        name = api.get("/native/job").json()["nom"]
        monkeypatch.setattr(native, "call", lambda url: dict(nom=name, fini=True, code=code))
        return api.post("/native/job/"+name).json()
    items = lambda: api.get("/api/one").json()
    api.post("/api/one/generate/p", json=dict(moteur="gnm", focale=50))
    base = finish()["assets"][0]
    job = api.post("/api/one/fixes/"+base["id"], json=dict(cles=["menton", "cils", "levres", "menton"])).json()
    assert job["nom"] and job["waiting"] == 2 and [e["cle"] for e in job["fixes"]] == ["cils", "levres"]
    assert finish()["phase"] == "done"
    assert api.get("/native/job").json()["request"]["valeurs"]["cils"]  # le suivant part seul
    assert finish(code=1)["phase"] == "failed"  # un échec n'arrête pas les autres
    assert finish()["phase"] == "done"
    assert api.get("/native/job").json() is None
    for req in sent[1:]:  # chacun seul face à la base
        assert sum(req.valeurs[k] for k in native.FIXES) == 1 and req.base == base["id"]
    mods = [x for x in items() if x.get("modifier")]
    assert [(x["modifier"], x["active"]) for x in mods] == [("menton", True), ("levres", True)]
    assert api.post("/api/one/active/"+base["id"], json=dict(ids=[mods[1]["id"]])).status_code == 200
    assert [x["active"] for x in items() if x.get("modifier")] == [False, True]
    assert api.post("/api/one/active/"+base["id"], json=dict(ids=["autre"])).status_code == 422
    assert api.post("/api/one/fixes/"+base["id"], json=dict(cles=["inconnu"])).status_code == 422
    assert next(x for x in items() if x["id"] == base["id"]) == {**base, "name": "Mesh"}  # la base ne change pas
    # retrait : rien n'est effacé, et on peut remettre
    n, disk = len(items()), sorted(p.name for p in (d / "Output").rglob("*"))
    api.post("/api/one/unload/"+base["id"])
    assert [x["id"] for x in items() if x.get("unloaded")] == [base["id"]] and len(items()) == n
    assert sorted(p.name for p in (d / "Output").rglob("*")) == disk
    api.post("/api/one/unload/"+base["id"]+"?back=true")
    assert not any(x.get("unloaded") for x in items())
    assert api.post("/api/one/unload/p").status_code == 422


def test_file_attend_si_atelier_occupe(tmp_path, monkeypatch):
    import jobs
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    made = dict(moteur="gnm", focale=50, valeurs=native.head_options({}), base=None)
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png"),
                      dict(kind="mesh", id="b", file="Output/a/0.glb", source="p", generation=made)])

    def refuse(*_):
        raise native.HTTPException(409, "occupé")
    monkeypatch.setattr(native, "generate", refuse)
    assert api.post("/api/one/fixes/b", json=dict(cles=["cils"])).json()["waiting"] == 1
    assert "nom" not in api.get("/native/job").json() and len(jobs.waiting(tmp_path)) == 1
    api.delete("/native/queue")
    assert api.get("/native/job").json() is None


def test_remplissage_force_et_version(tmp_path, monkeypatch):
    """Zones vides prises sur un autre moteur, une seule source active, force gardée, version finale à part."""
    import jobs
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    made = dict(moteur="gnm", focale=50, valeurs=native.head_options({}), base=None)
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.glb").write_bytes(b"base")
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png"),
                      dict(kind="mesh", id="b", file="Output/a/0.glb", source="p", native="atelier_x", generation=made,
                           focal=50, engine="gnm", head=True)])
    asked = []

    def call(route, data=None, output=None):
        if output:
            output.write_bytes(b"glTF")
        elif route.startswith("/api/remplir/"):
            asked.append((route, data))
            if data["moteur"] == "facelift" and len(asked) == 3:
                raise native.HTTPException(502, "panne")
        return dict(fini=True)
    monkeypatch.setattr(native, "call", call)

    def finish():
        name = api.get("/native/job").json()["nom"]
        while (state := api.post("/native/job/"+name).json())["phase"] == "running":
            pass
        return state
    items = lambda: api.get("/api/one").json()
    active = lambda: [(x["modifier"], x["active"]) for x in items() if x.get("modifier")]
    api.post("/api/one/fixes/b", json=dict(cles=["remplir_avatar", "remplir_facelift"]))
    jobs._fills.clear()  # serveur relancé pendant le calcul : la demande repart
    assert finish()["phase"] == "done"
    assert active() == [("remplir_avatar", True)]
    assert finish()["phase"] == "failed" and api.get("/native/job").json() is None
    api.post("/api/one/fixes/b", json=dict(cles=["remplir_facelift"]))
    assert finish()["phase"] == "done"
    assert active() == [("remplir_avatar", False), ("remplir_facelift", True)]
    assert asked[0] == ("/api/remplir/atelier_x", dict(moteur="avatar"))
    ids = [x["id"] for x in items() if x.get("modifier")]
    url = "/api/one/active/b"
    assert api.post(url, json=dict(ids=ids)).status_code == 422
    assert api.post(url, json=dict(ids=ids[1:], forces={ids[1]: 151})).status_code == 422
    api.post(url, json=dict(ids=ids[1:], forces={ids[1]: 60}))
    glb = b"glTF" + (2).to_bytes(4, "little") + (12).to_bytes(4, "little")
    send = lambda data: api.post("/api/one/version/b", files=dict(file=("v.glb", data)))
    assert send(glb + b"x").status_code == 422
    made = send(glb).json()[-1]
    assert made["name"] == "Version 1" and made["parent"] == "b" and "generation" not in made
    assert made["recipe"] == [dict(cle="remplir_facelift", nom="Empty areas taken from FaceLift", force=60)]
    assert send(glb).json()[-1]["version"] == 2
    assert (d / "Output/a/0.glb").read_bytes() == b"base"
    api.post("/api/one/fixes/b", json=dict(cles=["menton"]))
    monkeypatch.setattr(jobs, "waiting", lambda root: [dict(base="b", cle="cils"), dict(base="b", cle="levres")])
    kept = []
    monkeypatch.setattr(jobs, "enqueue", lambda root, entries: kept.extend(entries))
    api.delete("/native/queue?base=b&cle=cils")
    assert kept == [dict(base="b", cle="levres")]


def test_details_cheveux_et_iris(tmp_path, monkeypatch):
    """Coiffures et iris : calculés à côté, un seul actif par famille, réglages gardés, export Unreal."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.glb").write_bytes(b"base")
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png"),
                      dict(kind="mesh", id="b", file="Output/a/0.glb", source="p", native="atelier_x", engine="gnm", head=True,
                           generation=dict(moteur="gnm", focale=50, valeurs=native.head_options({}), base=None))])
    asked = []

    def call(route, data=None, output=None):
        if output:
            output.write_bytes(route.encode())
        elif data:
            asked.append((route, data))
        return dict(fini=True, liste=[dict(id="00390", cm=8)])
    monkeypatch.setattr(native, "call", call)
    url = "/api/one/fixes/b"
    for bad in ("cheveux_../x", "iris_9_photo_38", "iris_1_photo_99", "cheveux_"):
        assert api.post(url, json=dict(cles=[bad])).status_code == 422
    api.post(url, json=dict(cles=["cheveux_photo", "cheveux_00390", "iris_3_iris_38"]))
    for _ in range(3):
        name = api.get("/native/job").json()["nom"]
        while (state := api.post("/native/job/"+name).json())["phase"] == "running":
            pass
        assert state["phase"] == "done", state
    mods = {x["modifier"]: x for x in api.get("/api/one").json() if x.get("modifier")}
    assert {k: v["active"] for k, v in mods.items()} == dict(cheveux_photo=False, cheveux_00390=True, iris_3_iris_38=True)
    for key in ("peau_commune", "nez_dos"):  # une seule photo : sans effet
        assert api.post(url, json=dict(cles=[key])).status_code == 422
    assert native.fits("cornee", "gnm") and not native.fits("cornee", "p3d") and not native.fits("iris_3_iris_38", "p3d")
    assert native.fits("cils", "p3d") and native.fits("cheveux_photo", "p3d") and native.fits("remplir_facelift", "p3d")
    assert mods["iris_3_iris_38"]["name"] == "Fix · Iris 4, pupil 38%"
    assert asked[1:] == [("/api/details/atelier_x", dict(quoi="cheveux", source="00390")),
                         ("/api/details/atelier_x", dict(quoi="iris", iris="3", couleur="iris", pupille=.38))]
    both = [mods["cheveux_photo"]["id"], mods["cheveux_00390"]["id"]]
    assert api.post("/api/one/active/b", json=dict(ids=both)).status_code == 422
    hair = "/api/one/hair/"+both[1]
    assert api.post(hair, json=dict(longueur=500)).status_code == 422
    assert api.post("/api/one/hair/b", json=dict(longueur=50)).status_code == 422
    assert api.post(hair, json=dict(longueur=50)).status_code == 200
    assert api.get("/api/one/groom/"+both[1]).content == b"/tetes/atelier_x/details/cheveux_00390/cheveux.abc"
    assert asked[-1][1]["reglages"]["longueur"] == 50
    assert api.get("/native/coiffures").json()[0]["id"] == "00390"
    monkeypatch.setattr(native, "image", lambda route: route.encode())
    assert api.get("/native/iris/3.jpg").content == b"/iris/3.jpg"
    assert api.get("/native/iris/x.jpg").status_code == 404
    assert (d / "Output/a/0.glb").read_bytes() == b"base"


def test_fix_par_topologie(tmp_path, monkeypatch):
    """Un fix de topologie vaut pour tous les moteurs de la même famille ; ceux des splats remplacent la base, un à la fois."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.splat").write_bytes(b"base")
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png")] + [
        dict(kind="gs", id=m, file="Output/a/0.splat", source="p", native="atelier_"+m, engine=m,
             generation=dict(moteur=m, focale=50, valeurs=dict(caler=True, combler=True, limiter_etirement=True), base=None)) for m in ("sapiens1", "facelift")])
    asked = []

    def call(route, data=None, output=None):
        if output:
            output.write_bytes(route.encode())
        elif data:
            asked.append((route, data))
        if route == "/api/agrandir":
            return [dict(cle="dlss5", manque=[]), dict(cle="seedvr2", manque=["poids"])]
        if route == "/api/moteurs_splats":
            return [dict(cle=m, seul=True, pret=m != "match", parametres=[], valeurs={}) for m in ("sapiens1", "sharp_natif", "facelift", "avatar", "match")]
        return dict(fini=True)
    monkeypatch.setattr(native, "call", call)
    fixes = {f["cle"]: f for f in native.offered()}
    assert "visage_sapiens" in fixes and "net" not in fixes  # moteur ou modèle absent
    assert fixes["completer_facelift"]["topologie"] == "splats" and fixes["crane"]["moteurs"] == ["gnm", "p3d"]
    assert [k for k, f in fixes.items() if f["propre"]] == ["cornee"]
    for base, key in (("sapiens1", "visage_sapiens"), ("facelift", "completer_facelift"), ("facelift", "menton")):
        assert api.post("/api/one/fixes/"+base, json=dict(cles=[key])).status_code == 422
    assert native.fits("visage_sapiens", "orbite360") and not native.fits("completer_orbite360", "orbite360") and native.family("completer_orbite360") == "splats"
    assert not native.fits("completer_facelift", "gnm") and not native.fits("crane", "sapiens1")
    assert native.family("visage_contour") is None
    api.post("/api/one/fixes/sapiens1", json=dict(cles=["completer_facelift", "completer_avatar"]))
    for _ in range(2):
        name = api.get("/native/job").json()["nom"]
        while (state := api.post("/native/job/"+name).json())["phase"] == "running":
            pass
        assert state["phase"] == "done", state
    mods = {x["modifier"]: x for x in api.get("/api/one").json() if x.get("modifier")}
    assert {k: v["active"] for k, v in mods.items()} == dict(completer_facelift=False, completer_avatar=True)
    assert all(v["kind"] == "gs" and v["parent"] == "sapiens1" for v in mods.values())
    assert mods["completer_avatar"]["name"] == "Fix · Sides and back from FlexAvatar"
    assert asked == [("/api/fix/atelier_sapiens1", dict(cle=k)) for k in ("completer_facelift", "completer_avatar")]
    assert api.post("/api/one/active/sapiens1", json=dict(ids=[v["id"] for v in mods.values()])).status_code == 422
    assert (d / "Output/a/0.splat").read_bytes() == b"base"


def test_deformation_autour_du_visage(tmp_path, monkeypatch):
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.splat").write_bytes(b"x"*32)
    gs = dict(kind="gs", file="Output/a/0.splat")
    server.commit(d, [dict(gs, id="base"), dict(gs, id="fix", parent="base", modifier="net", active=True),
                      dict(kind="mesh", id="tete", file="Output/a/0.splat", head=True, native="atelier_a"),
                      dict(kind="mesh", id="libre", file="Output/a/0.splat")])
    asked = []
    monkeypatch.setattr(native, "call", lambda route, data=None, output=None: asked.append((route, data)) or dict(centre=[0, 0, 0]))
    pose = [0, 0, 0, 0, 0, 0, 1, 1, 1]
    warp = [0.1, 0, 0, 0, 0, 30, 0, 12]
    assert api.post("/api/one/pose/tete", json=dict(values=pose, warp=warp)).status_code == 422  # axe pas encore cherché
    for key in ("base", "tete", "tete"):
        assert api.post("/api/one/axis/"+key).json() == dict(centre=[0, 0, 0])
    assert asked == [("/api/axe", b"x"*32), ("/api/axe/atelier_a", {})]  # gardé, donc demandé une seule fois
    assert api.post("/api/one/axis/libre").status_code == 422
    item = lambda key: next(x for x in api.get("/api/one").json() if x["id"] == key)
    assert api.post("/api/one/pose/tete", json=dict(values=pose, warp=warp)).status_code == 200 and item("tete")["warp"] == warp
    api.post("/api/one/pose/tete", json=dict(values=pose, warp=[0]*7))
    assert "warp" not in item("tete")
    assert api.post("/api/one/pose/tete", json=dict(values=pose, warp=[0.1]+[0]*6)).status_code == 200 and item("tete")["warp"] == [0.1]+[0]*7  # réglage d'avant la torsion
    assert api.post("/api/one/pose/tete", json=dict(values=pose, warp=[0]*7+[91])).status_code == 422
    api.post("/api/one/pose/tete", json=dict(values=pose, warp=[0]*8))
    assert api.post("/api/one/pose/tete", json=dict(values=pose, warp=[0.6]+[0]*6)).status_code == 422
    send = lambda v: api.post("/api/one/transform/fix", files={"file": ("s.splat", b"y"*32)}, data={"values": json.dumps(v)})
    made = send(pose+warp).json()[-1]
    assert made["parent"] == "base" and made["warp_of"] == warp and "modifier" not in made and "axis" not in made
    assert send(pose+[0]).status_code == 422
    assert (d / "Output/a/0.splat").read_bytes() == b"x"*32


def test_inputs_mix_and_order(tmp_path, monkeypatch):
    import native, jobs
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    for n in ("p", "q"):
        (d / "Input" / n).mkdir()
        (d / "Input" / n / "x.jpg").write_bytes(b"x")
    (d / "Input/p/frames").mkdir()
    for n in range(40):
        (d / f"Input/p/frames/{n:03d}.jpg").write_bytes(b"x")
    made = lambda ident, moteur, **more: dict(id=ident, name="splats FaceLift", kind="gs", file="Output/x", native="atelier_"+ident, source="p", generation=dict(moteur=moteur, focale=50, valeurs={}), **more)
    server.commit(d, [dict(id="p", name="p", kind="photo", file="Input/p/x.jpg", focal=50), dict(id="q", name="q", kind="photo", file="Input/q/x.jpg", focal=85),
                      dict(id="o", name="orbit", kind="video", file="Input/p/x.mp4", frames="Input/p/frames", focal=50, parent="p"),
                      made("a", "facelift"), made("b", "sapiens1"), made("c", "sapiens1") | {"generation": dict(moteur="sapiens1", focale=35, valeurs={})}])
    assert api.get("/api/one").json()[3]["name"] == "FaceLift splats"
    sent = {}
    monkeypatch.setattr(native, "effective", lambda req: req.valeurs)
    monkeypatch.setattr(native, "generate", lambda name, images, req: sent.update(images=images) or {"nom": name})
    assert api.post("/api/one/generate/p", json=dict(moteur="gnm", focale=42, media=["q", "o", "p"], frames=8)).status_code == 200
    assert [f for _, f in sent["images"][:2]] == [42, 85] and len(sent["images"]) == 10 and sent["images"][-1][0].name == "035.jpg"
    jobs.write(tmp_path, None)
    assert api.post("/api/one/generate/p", json=dict(moteur="facelift", focale=42, after=True)).status_code == 422
    # mélange : même photo et même focale, une tête complète et un visage
    asked = []
    monkeypatch.setattr(jobs, "start_side", lambda root, space, key, name, fill, request: asked.append((fill, request)))
    assert api.post("/api/one/mix", json=dict(a="b", b="a")).status_code == 422
    assert api.get("/api/one/mix/b").json() == [dict(kind="splats", a="a", b="b")]
    assert api.get("/api/one/file/o?frame=3").content == b"x" and api.get("/api/one/file/q?frame=0").status_code == 404
    assert api.post("/api/one/mix", json=dict(a="a", b="c")).status_code == 422
    assert api.post("/api/one/mix", json=dict(a="a", b="b", mode="adapt", shape=40)).status_code == 200
    assert asked[0][0]["demande"]["genre"] == "splats" and asked[0][0]["demande"]["shape"] == 40 and asked[0][1]["mix"]["kind"] == "splats"
    # pile : le premier calque est au-dessus, le calcul part du bas ; une vue de face n'a pas l'arrière
    d, _ = server.project("one")
    items = server.project("one")[1]
    server.commit(d, items+[made("s", "sharp_natif"), made("u", "uika"), made("m", "facelift") | dict(source="q")])
    why = {x["id"]: x["why"] for x in api.get("/api/one/stack/a").json()}
    assert why["a"] is None and why["b"] is None and why["s"] is None and "focal" in why["c"] and "camera" in why["u"] and "photo" in why["m"]
    lay = lambda i, *z, **k: dict(id=i, zones=list(z), **k)
    post = lambda *v: api.post("/api/one/stack", json=dict(base="a", layers=list(v)))
    for bad in (lay("a", "hf:nose:L"), lay("c", "hf:nose:L"), lay("b", "hb:crown:L"), lay("b", "hf:tail:L"), lay("b")):
        assert post(bad).status_code == 422
    n = len(asked)
    assert post(lay("s", "hf:eye:L", "hf:eye:R"), lay("b", "hf:nose:L", blend=12)).status_code == 200
    sent, made_ = asked[n][0]["demande"], asked[n][1]["mix"]
    assert sent["genre"] == "pile" and [c["tete"] for c in sent["calques"]] == ["atelier_b", "atelier_s"] and sent["calques"][0]["blend"] == 12
    assert made_["kind"] == "pile" and made_["a"] == "a" and [v["id"] for v in made_["layers"]] == ["s", "b"]
    asked.pop()
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin=str(images[0][0]), focale="50mm")])
    assert api.post("/api/one/orbit/p", json=dict(before=0, after=1)).status_code == 422
    assert api.post("/api/one/orbit/p", json=dict(before=30, after=90, size=1024)).status_code == 200
    assert asked[1][0]["demande"]["avant"] == 30 and asked[1][0]["orbit"] and "agrandi" not in asked[1][0]["demande"]
    # photo de dos obligatoire pour ce style ; agrandissement seulement au-dessus de la taille générée
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin=str(i), focale="50mm") for i, _ in images])
    turn = lambda **v: api.post("/api/one/orbit/p", json=dict(before=30, after=90, **v)).status_code
    assert turn(style="face_dos") == 422 and turn(style="face_dos", back="p") == 422 and turn(style="face_dos", back="q", size=1024, upscale=True) == 200
    assert asked[-1][0]["demande"]["dos"].endswith("x.jpg") and asked[-1][0]["demande"]["agrandi"] == "seedvr2"
    assert turn(upscale=True) == 200 and "agrandi" not in asked[-1][0]["demande"] and asked[-1][0]["demande"]["dos_auto"] is False
    assert turn(style="fige", refs=["q"]) == 422 and turn(refs=["p"]) == 422 and turn(refs=["q"], invent_back=True) == 200
    assert len(asked[-1][0]["demande"]["refs"]) == 1 and asked[-1][0]["demande"]["dos_auto"] and "dos" not in asked[-1][0]["demande"]


def test_upscale(tmp_path, monkeypatch):
    import native, jobs
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    (d / "Input/p/frames").mkdir(parents=True)
    for n in range(3):
        (d / f"Input/p/frames/{n:03d}.jpg").write_bytes(b"x")
    (d / "Input/p/x.jpg").write_bytes(b"x")
    server.commit(d, [dict(id="p", name="p", kind="photo", file="Input/p/x.jpg", focal=85), dict(id="v", name="film", kind="video", file="Input/p/x.mp4", focal=50),
                      dict(id="o", name="orbit", kind="video", file="Input/p/x.mp4", frames="Input/p/frames", count=3, focal=50, parent="p")])
    row = lambda k, video, *need: dict(cle=k, nom=k, manque=list(need), video=video, redessine=not video)

    def call(route, data=None, output=None):
        if output:
            return output.write_bytes(b"new")
        if route == "/api/methodes_agrandir":
            return dict(methodes=[row("seedvr2", True), row("klein3", False), row("faceup", False) | dict(redessine=False), row("ideogram", False, "weights")], orbites=dict(orb360=[]), turbo=dict(orb360=True))
        return dict(images=3, apres=[1536, 1536])
    monkeypatch.setattr(native, "call", call)
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin=i.name) for i, _ in images])
    asked = []
    monkeypatch.setattr(jobs, "start_side", lambda root, space, key, name, fill, request: asked.append(dict(source=key, fill=fill, request=request)))
    go = lambda key, method: api.post("/api/one/upscale/"+key, json=dict(method=method, detail=60)).status_code
    assert [go("p", "ideogram"), go("p", "unknown"), go("o", "klein3"), go("v", "seedvr2"), go("p", "seedvr2")] == [422]*5
    assert api.post("/api/one/upscale/p", json=dict(method="faceup", goals=["light"])).status_code == 422
    assert go("p", "klein3") == 200 and asked[0]["fill"]["demande"] | dict(detail=.6, video=False) == asked[0]["fill"]["demande"]
    assert go("o", "seedvr2") == 200 and len(asked[1]["fill"]["demande"]["images"]) == 3 and asked[1]["fill"]["demande"]["video"]
    assert api.post("/api/one/upscale/p", json=dict(method="klein3", goals=["colour", "detail"], text="green eyes")).status_code == 200
    assert asked.pop()["fill"]["demande"]["buts"] == ["couleur", "detail"]
    photo, film = (server._collect_upscale("one", "job", t)[0] for t in asked)
    assert photo["parent"] == "p" and photo["focal"] == 85 and (d / photo["file"]).read_bytes() == b"new"
    assert film["count"] == 3 and len(list((d / film["frames"]).iterdir())) == 3 and (d / "Input/p/x.jpg").read_bytes() == b"x"


def test_favourites(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    # favoris communs à tous les workspaces
    assert api.post("/native/favourites", json=dict(key="gnm", on=True)).json() == ["gnm"]
    assert api.post("/native/favourites", json=dict(key="mix:splats", on=True)).json() == ["gnm", "mix:splats"]
    assert api.post("/native/favourites", json=dict(key="gnm", on=False)).json() == ["mix:splats"]


def test_fix_photos_and_order(tmp_path, monkeypatch):
    import native, jobs
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    head = dict(kind="mesh", file="Output/x", source="p", native="atelier_a")
    base = dict(moteur="gnm", focale=50, valeurs=native.head_options({}))
    fix = lambda ident, key: dict(head, id=ident, name="x", parent="a", generation=dict(base, base="a", valeurs={**base["valeurs"], key: True}))
    server.commit(d, [dict(id="p", name="p", kind="photo", file="Input/p.jpg", focal=50), dict(id="q", name="q", kind="photo", file="Input/q.jpg", focal=50),
                      dict(head, id="a", name="maillage", head=True, generation=base), fix("f", "nez_forme"), fix("g", "menton")])
    monkeypatch.setattr(native, "call", lambda *a, **k: dict(fini=False))
    assert api.post("/api/one/fixes/a", json=dict(cles=["nez_profil"])).status_code == 422
    assert api.post("/api/one/fixes/a", json=dict(cles=["nez_profil"], media=["p"])).status_code == 422
    seen = []
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin=i[0].name, focale="50mm") for i in images])
    monkeypatch.setattr(jobs, "start_side", lambda root, space, key, name, fill, request: seen.append(fill))
    assert api.post("/api/one/fixes/a", json=dict(cles=["nez_profil"], media=["q"])).status_code == 200
    assert seen[0]["demande"] == dict(cle="nez_profil", photos=[dict(chemin="q.jpg", focale="50mm")])
    items = {x["id"]: x for x in api.post("/api/one/active/a", json=dict(ids=["f"], order=["g", "f"])).json()}
    assert items["g"]["order"] == 0 and items["f"]["order"] == 1 and items["f"]["active"] and not items["g"]["active"]
    assert api.post("/api/one/active/a", json=dict(ids=[], order=["p"])).status_code == 422


def test_cacher_isoler_poils_expressions(tmp_path, monkeypatch):
    """La base ne change jamais ; un mélange n'accepte que cacher ou garder."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    (d / "Output/a").mkdir(parents=True)
    (d / "Output/a/0.splat").write_bytes(b"base")
    made = dict(moteur="facelift", focale=50, valeurs={}, base=None)
    server.commit(d, [dict(kind="photo", id="p", file="Input/i.png"),
                      dict(kind="gs", id="g", file="Output/a/0.splat", source="p", native="atelier_g", engine="facelift", generation=made),
                      dict(kind="gs", id="m", parent="g", file="Output/a/0.splat", source="p", native="atelier_g", engine="facelift", mix={}, generation=made | dict(mix={})),
                      dict(kind="mesh", id="f", modifier="poils", parent="g", file="Output/a/0.splat"),
                      dict(kind="map", id="l", parent="f", name="Hair length", file="Output/a/0.splat"),
                      dict(kind="mesh", id="e", modifier="expressions", parent="g", file="Output/a/0.splat")])
    asked = []

    def call(route, data=None, output=None):
        if output:
            output.write_bytes(route.encode())
        elif data is not None:
            asked.append((route, data))
        return dict(fini=True)
    monkeypatch.setattr(native, "call", call)
    for bad in ("seg_hide_40_", "seg_erase_40_hair", "seg_hide_40_../x", "seg_hide_99_hair" + "_a" * 9):
        assert api.post("/api/one/fixes/g", json=dict(cles=[bad])).status_code == 422, bad
    assert api.post("/api/one/fixes/m", json=dict(cles=["completer_avatar"])).status_code == 422
    for base in ("g", "m"):
        r = api.post("/api/one/fixes/"+base, json=dict(cles=["seg_hide_40_face-skin_hair"]))
        assert r.status_code == 200, r.text
        name = api.get("/native/job").json()["nom"]
        while (state := api.post("/native/job/"+name).json())["phase"] == "running":
            pass
        assert state["phase"] == "done", state
        assert state["assets"][0]["parent"] == base and "face skin, hair" in state["assets"][0]["name"]
    assert asked[0][0].startswith("/api/segment_depot/segment_") and asked[0][1] == b"base"
    assert asked[1][1]["mots"] == ["face skin", "hair"] and asked[1][1]["seuil"] == 0.4
    assert (d / "Output/a/0.splat").read_bytes() == b"base"
    assert api.post("/api/one/morph/e", json=dict(weights=dict(smile=2))).status_code == 422
    assert api.post("/api/one/morph/g", json=dict(weights={})).status_code == 422
    got = api.post("/api/one/morph/e", json=dict(weights=dict(smile=.5, frown=0))).json()
    assert next(x for x in got if x["id"] == "e")["morphs"] == dict(smile=.5)
    got = {x["id"]: x for x in api.post("/api/one/fuzz/f").json()}
    assert ("/api/carte_poils/atelier_g", b"") in asked and got["f"]["stamp"] == 1 and got["l"]["file"] == "Output/a/0.splat"
    assert api.post("/api/one/hair/f", json=dict(server.Hair().model_dump(), densite=40)).status_code == 200


def test_inspection(tmp_path, monkeypatch):
    """Focale essayée puis retenue, analyses, points suivis sur une vidéo."""
    import native
    monkeypatch.setattr(server, "ROOT", tmp_path)
    api = TestClient(server.app, base_url="http://127.0.0.1:8000")
    api.post("/api/one")
    d, _ = server.project("one")
    for name in ("photo.png", "film.mp4"):
        (d / "Input" / name[:4]).mkdir(parents=True)
        (d / "Input" / name[:4] / name).write_bytes(b"x")
    server.commit(d, [dict(kind="photo", id="p", focal=50, file="Input/phot/photo.png"), dict(kind="video", id="v", file="Input/film/film.mp4")])
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin="photo.png", focale="50mm")])
    monkeypatch.setattr(native, "shelve", lambda key, file: ("video_"+key, "film.mp4"))
    asked = []

    def call(route, data=None, output=None):
        if output:
            output.write_bytes(b"made")
        elif data is not None:
            asked.append(data)
            kind = data["quoi"]
            files = dict(focale=["a.splat"], analyse=["b.png"], suivi=["c.mp4", "c.csv", "c.exe"])[kind]
            return dict(fichiers=[dict(nom="depth" if kind != "analyse" else data["moteurs"][0], fichier=f, url="/x/"+f) for f in files], erreurs=[],
                        focale=35, estimee=True, images=9, fps=30, unit="px", reference="r", points={}, camera_fixed=True)
        return dict(fini=True)
    monkeypatch.setattr(native, "call", call)

    def run(key, **values):
        r = api.post("/api/one/inspect/"+key, json=values)
        assert r.status_code == 200, r.text
        name = api.get("/native/job").json()["nom"]
        while (state := api.post("/native/job/"+name).json())["phase"] == "running":
            pass
        assert state["phase"] == "done", state
        return state["assets"]
    point = dict(nom="a", x=.5, y=.5)
    for key, bad in (("v", dict(tool="focal")), ("p", dict(tool="track", points=[point])), ("p", dict(tool="analyse", engines=["rbsm"])), ("p", dict(tool="analyse", engines=["sam3"], words=[])),
                     ("v", dict(tool="track", points=[point | dict(reference=True)])), ("v", dict(tool="track", points=[point, point]))):
        assert api.post("/api/one/inspect/"+key, json=bad).status_code == 422, bad
    tried, = run("p", tool="focal", focal="35mm")
    assert tried["kind"] == "gs" and tried["tried"] == 35 and tried["parent"] == "p"
    assert server.asset(server.project("one")[1], "p")["focal"] == 50  # un essai ne change rien
    assert next(x for x in api.post("/api/one/focal/p", json=dict(focal=35)).json() if x["id"] == "p")["focal"] == 35
    assert run("p", tool="analyse", engines=["normales"])[0]["kind"] == "analysis"
    video, table = run("v", tool="track", points=[point])
    assert video["track"]["images"] == 9 and table["kind"] == "test"
    assert (d / "Input/film/film.mp4").read_bytes() == b"x"


def test_likeness(monkeypatch):
    """Têtes brutes de la photo, photos jamais vues par un moteur, contrôle venu d'une autre personne."""
    import native
    import pytest
    from fastapi import HTTPException
    monkeypatch.setattr(native, "deposit", lambda name, images: [dict(chemin=str(f)) for f, _ in images])
    head = lambda key, source, engine="sharp_natif", media=(), **more: dict(id=key, kind="gs", name=engine+" splats", engine=engine, native="n_"+key, source=source, generation=dict(media=list(media)), **more)
    photos = [dict(id=k, kind="photo", name=k+".png") for k in "abcz"]
    items = [*photos, head("1", "a"), head("2", "a"), head("fix", "a", parent="1"), head("9", "z")]
    ask = lambda found=items, key="a", **v: native.likeness(found, key, native.Inspection(tool="likeness", **v), lambda x: x["id"])
    sent = ask(photos=["b", "c", "b"], control="z")["demande"]
    assert sent["temoins"] == ["b", "c"] and sent["photo"] == "a" and sent["controle"] == "z"
    assert [x["nom"] for x in sent["tetes"]] == ["sharp_natif", "sharp_natif +"] and sent["autres"] == [dict(tete="n_9", nom="sharp_natif (other person)")]
    assert ask(photos=["b"])["demande"]["controle"] is None
    for bad in (dict(photos=[]), dict(photos=["a"]), dict(photos=["1"]), dict(photos=["b"], control="b"), dict(photos=["b"], control="c"),
                dict(key="c", photos=["b"]), dict(found=[*items, head("3", "a", media=["b"])], photos=["b"])):
        with pytest.raises(HTTPException):
            ask(**bad)


def test_aide_complete(monkeypatch):
    """Chaque moteur, fix et analyse proposé a son explication en anglais."""
    import guide
    import native
    assert not native.CARDS.keys() - guide.ENGINES.keys()
    keys = {"poils", "expressions", *native.FIXES, *native.FILLS, *native.HEADS, *native.WITH_PHOTOS, *native.SPLATS}
    assert not keys - guide.FIXES.keys()
    texts = [t for _, t in guide.ENGINES.values()] + list(guide.FIXES.values()) + [u for u, _ in guide.COMMON.values()] + [t for _, t in guide.ANALYSES.values()]
    assert all(t and not any(c in t for c in "éèàçêù") for t in texts)
    assert all(r is None or r.startswith("https://github.com/") for r, _ in guide.ENGINES.values())


def test_fond_des_moteurs_de_scene(monkeypatch):
    import native
    monkeypatch.setattr(native.guide, "described", lambda k: {})
    cards, todo = native.catalogue([dict(cle=m, nom=m, pret=True) for m in ("worldmirror", "uika")] + [dict(cle="lam", nom="LAM", pret=False)])
    assert {c["cle"]: c["whole"] for c in cards if c["cle"] in ("worldmirror", "uika")} == dict(worldmirror=True, uika=False)
    assert "lam" not in {c["cle"] for c in cards} and "LAM" in {t["nom"] for t in todo}
    for engine in native.SCENE:
        assert native.fits(native.backdrop(engine), engine)


def test_profondeur_mesuree_sur_photos():
    """Fix de splats qui demande d'autres photos : proposé avec son besoin, rendu en splats, un seul actif à la fois."""
    import native
    k = "profondeur_photos"
    assert native.WITH_PHOTOS[k][4] == 1 and k not in native.HEADS and native.family(k) == "splats"
    assert all(native.fits(k, m) for m in native.PLACED) and not native.fits(k, "gnm") and not native.fits(k, "lam")
    fill = native.side(k, "atelier_x", [dict(chemin="a", focale="auto")])
    assert fill["demande"] == dict(cle=k, photos=[dict(chemin="a", focale="auto")]) and fill["fichiers"][0][2] == "gs"
