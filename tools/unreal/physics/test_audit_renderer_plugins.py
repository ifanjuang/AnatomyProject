import json
from pathlib import Path
import tempfile
import unittest

from audit_renderer_plugins import audit


class RendererInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.engine=self.root/"Engine"
        build=self.engine/"Build"
        build.mkdir(parents=True)
        self.version=build/"Build.version"
        self.version.write_text(json.dumps({"MajorVersion":5,"MinorVersion":9,"Changelist":1234}))
        self.project=self.root/"Project"

    def plugin(self,base,name,meta):
        folder=base/name
        folder.mkdir(parents=True)
        (folder/(name+".uplugin")).write_text(json.dumps(meta))
        return folder

    def test_inventory_and_static_markers(self):
        folder=self.plugin(self.engine/"Plugins"/"Experimental","UnknownInternalName",
                           {"FriendlyName":"Gaussian Splat Asset","VersionName":"test",
                            "IsExperimentalVersion":True,
                            "Modules":[{"Name":"GSRuntime","Type":"Runtime"},
                                       {"Name":"GSEditor","Type":"Editor"}]})
        src=folder/"Source"/"GSRuntime"
        src.mkdir(parents=True)
        (src/"Example.cpp").write_text("// diagnostic\nFRDGBuilder Graph;\n// secret source text\n")
        self.plugin(self.project/"Plugins","OpenSplat4D",{"Modules":[{"Name":"NanoGS","Type":"Runtime"}]})
        self.plugin(self.engine/"Plugins","Unrelated",{"FriendlyName":"Unrelated"})
        report=audit(self.root,self.project)
        self.assertEqual(len(report["plugins"]),2)
        p=report["plugins"][0]
        self.assertEqual(p["name"],"UnknownInternalName")
        self.assertEqual(p["modules"][1]["Type"],"Editor")
        self.assertEqual(p["marker_hits"]["gpu_resources"],[{"file":"Source/GSRuntime/Example.cpp","line":2}])
        self.assertEqual(len(p["descriptor_sha256"]),64)
        self.assertNotIn("secret source text",json.dumps(report))
        self.assertEqual(p["qualification"],"not_run")

    def test_missing_source_and_empty_install(self):
        self.assertEqual(audit(self.root)["plugins"],[])
        self.plugin(self.engine/"Plugins","GaussianBinary",{"Modules":[{"Name":"GS","Type":"Runtime"}]})
        p=audit(self.root)["plugins"][0]
        self.assertEqual(p["source_files_scanned"],0)
        self.assertEqual(p["qualification"],"not_run")

    def test_wrong_engine_version(self):
        self.version.write_text(json.dumps({"MajorVersion":5,"MinorVersion":8}))
        with self.assertRaises(ValueError):
            audit(self.root)
