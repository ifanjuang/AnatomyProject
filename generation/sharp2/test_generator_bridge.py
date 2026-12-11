import json
import tempfile
import unittest
from pathlib import Path

from comfy_provider import ComfyProvider, ComfyError, apply_bindings, collect_artifacts, validate_api_workflow
from generator_bridge import parse_sets


WF = {
    "1": {"class_type": "LoadImage", "inputs": {"image": "old.png"}},
    "2": {"class_type": "KSampler", "inputs": {"seed": 1}},
}
BIND = {
    "input_image": {"node": "1", "input": "image"},
    "seed": {"node": "2", "input": "seed"},
}


class FakeTransport:
    def __init__(self):
        self.posted = None
        self.downloaded = []
        self.uploaded = []
    def upload_image(self, base_url, path, timeout=60, remote_name=None):
        self.uploaded.append((Path(path).name, remote_name))
        return {"name": remote_name or Path(path).name, "subfolder": "sharp2", "type": "input"}
    def request_json(self, method, url, payload=None, timeout=30):
        if url.endswith("/system_stats"):
            return {"devices": []}
        if url.endswith("/prompt"):
            self.posted = payload
            return {"prompt_id": "p1", "number": 1}
        if "/history/p1" in url:
            return {"p1": {"status": {"completed": True, "status_str": "success"}, "outputs": {
                "9": {"images": [{"filename": "x.png", "subfolder": "out", "type": "output"}]},
                "10": {"gifs": [{"filename": "x.mp4", "subfolder": "vid", "type": "output"}]},
            }}}
        raise AssertionError((method,url,payload))
    def download(self, url, destination, timeout=120):
        destination.write_bytes(b"data")
        self.downloaded.append((url, destination))


class GeneratorBridgeTests(unittest.TestCase):
    def test_apply_bindings_does_not_mutate_source(self):
        out = apply_bindings(WF, BIND, {"seed": 99, "input_image": "new.png"})
        self.assertEqual(out["2"]["inputs"]["seed"], 99)
        self.assertEqual(out["1"]["inputs"]["image"], "new.png")
        self.assertEqual(WF["2"]["inputs"]["seed"], 1)

    def test_reject_ui_workflow(self):
        with self.assertRaises(ComfyError):
            validate_api_workflow({"nodes": []})

    def test_collect_generic_outputs(self):
        arts = collect_artifacts({"outputs":{"3":{"images":[{"filename":"a.png","type":"output","subfolder":""}]},
                                             "4":{"files":[{"filename":"b.mp4","type":"output","subfolder":"v"}]}}})
        self.assertEqual([a.filename for a in arts], ["a.png", "b.mp4"])

    def test_generate_upload_patch_poll_download(self):
        fake = FakeTransport()
        p = ComfyProvider("http://localhost:8188", transport=fake, sleep=lambda _: None)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); img = root/"i.png"; img.write_bytes(b"image")
            r = p.generate(workflow=WF, bindings=BIND, values={"seed":7}, output_dir=root/"out", input_image=img)
            self.assertEqual(r.job_id, "p1")
            self.assertIn("sharp2/sharp2_input_image_",fake.posted["prompt"]["1"]["inputs"]["image"])
            self.assertEqual(fake.posted["prompt"]["2"]["inputs"]["seed"], 7)
            self.assertEqual(len(r.artifacts), 2)
            self.assertTrue((root/"out"/"generator-report.json").is_file())

    def test_generate_multiple_named_images(self):
        fake = FakeTransport()
        p = ComfyProvider("http://localhost:8188", transport=fake, sleep=lambda _: None)
        wf = {
            "1": {"class_type":"LoadImage","inputs":{"image":"a.png"}},
            "2": {"class_type":"LoadImage","inputs":{"image":"b.png"}},
            "3": {"class_type":"KSampler","inputs":{"seed":1}},
        }
        bind = {
            "input_image":{"node":"1","input":"image"},
            "silhouette_image":{"node":"2","input":"image"},
            "seed":{"node":"3","input":"seed"},
        }
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/"a.png";b=root/"b.png";a.write_bytes(b"a");b.write_bytes(b"b")
            p.generate(workflow=wf,bindings=bind,values={"seed":3},output_dir=root/"out",input_image=a,input_images={"silhouette_image":b})
            self.assertIn("sharp2/sharp2_input_image_",fake.posted["prompt"]["1"]["inputs"]["image"])
            self.assertIn("sharp2/sharp2_silhouette_image_",fake.posted["prompt"]["2"]["inputs"]["image"])
            self.assertEqual([x[0] for x in fake.uploaded],["a.png","b.png"])
            self.assertNotEqual(fake.uploaded[0][1],fake.uploaded[1][1])

    def test_parse_set_json_literals(self):
        self.assertEqual(parse_sets(["seed=12","flag=true","prompt=hello"]), {"seed":12,"flag":True,"prompt":"hello"})


if __name__ == "__main__":
    unittest.main()
