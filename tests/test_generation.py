import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import trimesh

import prompt_to_3d as app


class GenerationTests(unittest.TestCase):
    def test_all_shapes_have_requested_extents(self):
        for shape in ("box", "sphere", "cylinder", "cone"):
            part = app.demo_part(shape, [2, 3, 4], [1, 2, 3], "#112233")
            scene = app.build_scene({"parts": [part]})
            np.testing.assert_allclose(scene.extents, [2, 3, 4])
            np.testing.assert_allclose(scene.bounds.mean(axis=0), [1, 2, 3])

    def test_demo_glb_roundtrip(self):
        content = app.build_scene(app.DEMO).export(file_type="glb")
        scene = trimesh.load(io.BytesIO(content), file_type="glb")
        self.assertEqual(len(scene.geometry), 11)
        self.assertAlmostEqual(scene.bounds[0, 1], 0, places=5)

    def test_reject_invalid_scenes(self):
        bad_values = [
            ("shape", "__import__"), ("size", [0, 1, 1]),
            ("size", [True, 1, 1]), ("position", [float("nan"), 0, 0]),
            ("rotation", [0, 0, float("inf")]), ("color", "red"),
        ]
        for field, value in bad_values:
            data = copy.deepcopy(app.DEMO)
            data["parts"][0][field] = value
            with self.assertRaises(ValueError):
                app.validate_scene(data)
        for data in ([], {"parts": []}, {"parts": app.DEMO["parts"] * 8}):
            with self.assertRaises(ValueError):
                app.validate_scene(data)

    def test_mock_ai_response(self):
        response = {
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": json.dumps(app.DEMO)},
            }]
        }
        with patch.object(app.request, "build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = (
                json.dumps(response).encode()
            )
            result = app.generate("a robot", "test-model", "https://example.test/v1", "test-only")
            self.assertEqual(len(result["parts"]), 11)
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://example.test/v1/chat/completions")

    def test_reject_insecure_or_credential_urls(self):
        for url in ("http://example.test/v1", "https://user:pass@example.test/v1"):
            with self.assertRaises(ValueError):
                app.generate("a robot", "test-model", url, "test-only")

    def test_cli_exports_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            for extension in ("glb", "stl"):
                output = Path(directory) / f"robot.{extension}"
                with patch("sys.stdout", new_callable=io.StringIO):
                    self.assertEqual(app.main(["--demo", "-o", str(output)]), 0)
                self.assertGreater(output.stat().st_size, 100)
                original = output.read_bytes()
                with patch("sys.stderr", new_callable=io.StringIO):
                    self.assertEqual(app.main(["--demo", "-o", str(output)]), 1)
                self.assertEqual(output.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
