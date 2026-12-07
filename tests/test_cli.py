"""Integration tests using the real JARs, not mocked analysis results."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "tests/fixtures/sampleExhauster.wmod"
EXAMPLE = ROOT / "examples/machine.json"
NS = {"m": "http://waters.sourceforge.net/xsd/module"}


class RealEngineTests(unittest.TestCase):
    def run_cli(self, *args, expected=0):
        proc = subprocess.run([sys.executable, str(ROOT / "supremica.py"), "--json", *map(str, args)],
                              cwd=tempfile.gettempdir(), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_doctor_and_inspect_from_another_directory(self):
        self.assertIn("Waters/Supremica", self.run_cli("doctor")["stdout"])
        info = self.run_cli("inspect", MODEL)
        self.assertEqual(info["format"], "Module")
        self.assertEqual(len(info["components"]), 6)
        self.assertEqual(len(info["events"]), 6)

    def test_positive_and_negative_verification(self):
        self.assertTrue(self.run_cli("verify", MODEL, "nonblocking")["satisfied"])
        result = self.run_cli("verify", MODEL, "controllable")
        self.assertFalse(result["satisfied"])
        self.assertIn("counterexample", result["stdout"])

    def test_sync_count_and_synthesis_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="supremica test spaces ") as folder:
            supervisor = Path(folder) / "supervisor.wmod"
            self.assertEqual(self.run_cli("count", MODEL)["statistics"][0]["TotStates"], "8")
            product = self.run_cli("sync", MODEL)
            self.assertTrue(product["satisfied"])
            self.assertIn("plant sync", product["stdout"])
            self.assertTrue(self.run_cli("synthesize", MODEL, "-o", supervisor)["satisfied"])
            info = self.run_cli("inspect", supervisor)
            self.assertEqual(info["components"][0]["states"], 4)
            self.assertTrue(self.run_cli("verify", supervisor, "nonblocking")["satisfied"])
            before = supervisor.read_bytes()
            self.run_cli("synthesize", MODEL, "-o", supervisor, expected=1)
            self.assertEqual(before, supervisor.read_bytes())
            self.run_cli("synthesize", MODEL, "-o", supervisor, "--overwrite")

    def test_invalid_files_timeout_and_unsupported_algorithm(self):
        self.run_cli("inspect", "missing-model.wmod", expected=1)
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.wmod"
            broken.write_text("<Module>", encoding="utf-8")
            self.run_cli("verify", broken, "nonblocking", expected=1)
            self.run_cli("inspect", broken, expected=1)
            self.run_cli("synthesize", MODEL, "--algorithm", "po", "-o", Path(folder) / "unsupported.wmod", expected=1)
        self.run_cli("verify", MODEL, "nonblocking", "--timeout", "0.001", expected=1)

    def test_native_help_and_passthrough(self):
        self.assertIn("MonolithicSynthesizer", self.run_cli("native-help")["stdout"])
        self.assertIn("Waters/Supremica", self.run_cli("native", "--", "-version")["stdout"])
        self.run_cli("verify", expected=1)

    def test_build_json_and_controller_behavior(self):
        with tempfile.TemporaryDirectory() as folder:
            model, supervisor = [Path(folder) / n for n in ("machine.wmod", "supervisor.wmod")]
            self.run_cli("model", "build", EXAMPLE, "-o", model)
            self.run_cli("model", "build", EXAMPLE, "-o", model, expected=1)
            self.assertTrue(self.run_cli("verify", model, "controllable")["satisfied"])
            self.assertTrue(self.run_cli("synthesize", model, "-o", supervisor)["satisfied"])
            control = self.run_cli("model", "show", supervisor)["automata"][0]
            self.assertEqual(len(control["states"]), 3)
            initial = next(s["name"] for s in control["states"] if s["initial"])
            transitions = {(t["source"], t["event"]): t["target"] for t in control["transitions"]}
            working = transitions[(initial, "start")]
            waiting = transitions[(working, "finish")]
            self.assertNotIn((waiting, "start"), transitions)
            self.assertEqual(transitions[(waiting, "reset")], initial)

    def test_incremental_modeling_and_explicit_alphabet(self):
        with tempfile.TemporaryDirectory() as folder:
            model, supervisor = [Path(folder) / n for n in ("motor.wmod", "supervisor.wmod")]
            self.run_cli("model", "new", model, "--name", "MotorControl")
            for event, kind in (("on", "controllable"), ("off", "uncontrollable")):
                self.run_cli("event", "add", model, event, "--kind", kind)
            self.run_cli("automaton", "add", model, "Motor", "--kind", "plant")
            self.run_cli("state", "add", model, "Motor", "Stopped", "--initial", "--marked")
            self.run_cli("state", "add", model, "Motor", "Running")
            self.run_cli("state", "set", model, "Motor", "Running", "--initial", "--marked")
            states = self.run_cli("model", "show", model)["automata"][0]["states"]
            self.assertFalse(states[0]["initial"])
            self.assertTrue(states[1]["marked"])
            self.run_cli("state", "set", model, "Motor", "Running", "--no-marked")
            self.run_cli("state", "set", model, "Motor", "Stopped", "--initial")
            self.run_cli("transition", "add", model, "Motor", "Stopped", "on", "Running")
            self.run_cli("transition", "add", model, "Motor", "Running", "off", "Stopped")
            self.run_cli("transition", "remove", model, "Motor", "Running", "off", "Stopped")
            self.run_cli("transition", "add", model, "Motor", "Running", "off", "Stopped")
            self.run_cli("automaton", "add", model, "NeverStart", "--kind", "spec")
            self.run_cli("state", "add", model, "NeverStart", "Safe", "--initial", "--marked")
            self.run_cli("automaton", "alphabet", model, "NeverStart", "on")
            self.assertTrue(self.run_cli("synthesize", model, "-o", supervisor)["satisfied"])
            control = self.run_cli("model", "show", supervisor)["automata"][0]
            self.assertEqual(len(control["states"]), 1)
            self.assertFalse(any(t["event"] == "on" for t in control["transitions"]))
            before = model.read_bytes()
            self.run_cli("state", "add", model, "Motor", "Stopped", expected=1)
            self.run_cli("transition", "add", model, "Motor", "Missing", "on", "Running", expected=1)
            self.run_cli("transition", "add", model, "Motor", "Stopped", "unknown", "Running", expected=1)
            self.run_cli("transition", "add", model, "Motor", "Stopped", "on", "Stopped", expected=1)
            self.assertEqual(before, model.read_bytes())

    def test_invalid_definition_preserves_existing_model(self):
        with tempfile.TemporaryDirectory() as folder:
            model, definition = [Path(folder) / n for n in ("model.wmod", "invalid.json")]
            self.run_cli("model", "new", model, "--name", "Original")
            before = model.read_bytes()
            data = json.loads(EXAMPLE.read_text())
            data["automata"][0]["states"][1]["initial"] = True
            definition.write_text(json.dumps(data))
            self.run_cli("model", "build", definition, "-o", model, "--overwrite", expected=1)
            self.assertEqual(before, model.read_bytes())

    def test_graphical_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            model, supervisor = [Path(folder) / n for n in ("model.wmod", "sup.wmod")]
            self.run_cli("model", "build", EXAMPLE, "-o", model)
            self.run_cli("synthesize", model, "-o", supervisor)
            before = self.run_cli("model", "show", supervisor)
            for path in (model, supervisor):
                root = ET.parse(path).getroot()
                for graph in root.findall(".//m:Graph", NS):
                    states = graph.findall("m:NodeList/m:SimpleNode", NS)
                    points = [s.find("m:PointGeometry/m:Point", NS) for s in states]
                    self.assertTrue(all(p is not None for p in points))
                    self.assertEqual(len(points), len({(p.get("X"), p.get("Y")) for p in points}))
                    for s in states:
                        self.assertIsNotNone(s.find("m:LabelGeometry", NS))
                        if s.get("Initial") == "true":
                            self.assertIsNotNone(s.find("m:InitialArrowGeometry", NS))
                    for edge in graph.findall("m:EdgeList/m:Edge", NS):
                        self.assertIsNotNone(edge.find("m:SplineGeometry/m:Point", NS))
                        self.assertIsNotNone(edge.find("m:LabelBlock/m:LabelGeometry", NS))
                        if edge.get("Source") == edge.get("Target"):
                            self.assertEqual(1, len(edge.findall("m:SplineGeometry/m:Point", NS)))
            raw = supervisor.read_bytes()
            self.run_cli("model", "layout", supervisor)
            self.assertEqual(raw, supervisor.read_bytes())
            self.run_cli("model", "layout", supervisor, "--force")
            self.assertEqual(before, self.run_cli("model", "show", supervisor))
            self.assertTrue(self.run_cli("verify", supervisor, "nonblocking")["satisfied"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
