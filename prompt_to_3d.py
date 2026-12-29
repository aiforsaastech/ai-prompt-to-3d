"""Text to primitive-based 3D scenes. No generated code is executed."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib import error, parse, request

import numpy as np
import trimesh


SYSTEM_PROMPT = """You design simple low-poly 3D models using geometric primitives.
Return ONLY a JSON object with a "parts" array of 1 to 80 objects.
Each part has exactly these fields:
  "shape": "box", "sphere", "cylinder", or "cone"
  "size": [x, y, z], all positive, between 0.01 and 100
  "position": [x, y, z], each between -100 and 100
  "rotation": [x, y, z], Euler angles in degrees, between -360 and 360
  "color": "#RRGGBB"
Use meters, Y-up, and place the model on the ground at Y=0.
Size is the final bounding-box dimensions, not a radius.
Cylinders and cones point along Y before rotation; cones point toward +Y.
Use clear silhouettes, balanced proportions and a small harmonious palette.
Do not produce code, textures, external resources, or explanatory text.
"""


def vector(value, name, low, high):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{name} must contain three numbers")
    if any(
        isinstance(n, bool)
        or not isinstance(n, (int, float))
        or not math.isfinite(n)
        or not low <= n <= high
        for n in value
    ):
        raise ValueError(f"{name} values must be finite and in [{low}, {high}]")
    return value


def validate_scene(data):
    if not isinstance(data, dict) or set(data) != {"parts"}:
        raise ValueError("Scene must contain only a parts array")
    parts = data["parts"]
    if not isinstance(parts, list) or not 1 <= len(parts) <= 80:
        raise ValueError("Scene must contain 1 to 80 parts")
    fields = {"shape", "size", "position", "rotation", "color"}
    for part in parts:
        if not isinstance(part, dict) or set(part) != fields:
            raise ValueError("Each part needs shape, size, position, rotation and color")
        if part["shape"] not in ("box", "sphere", "cylinder", "cone"):
            raise ValueError("Unsupported primitive")
        vector(part["size"], "size", 0.01, 100)
        vector(part["position"], "position", -100, 100)
        vector(part["rotation"], "rotation", -360, 360)
        if not isinstance(part["color"], str) or not re.fullmatch(
            r"#[0-9a-fA-F]{6}", part["color"]
        ):
            raise ValueError("Colors must use #RRGGBB")
    return data


def build_scene(data):
    validate_scene(data)
    scene = trimesh.Scene(base_frame="world")
    for index, part in enumerate(data["parts"]):
        shape = part["shape"]
        if shape == "box":
            mesh = trimesh.creation.box()
        elif shape == "sphere":
            mesh = trimesh.creation.icosphere(subdivisions=2)
        else:
            factory = (
                trimesh.creation.cylinder if shape == "cylinder"
                else trimesh.creation.cone
            )
            mesh = factory(radius=1, height=1, sections=32)
            # Trimesh primitives are Z-up; the scene convention is Y-up.
            mesh.apply_transform(
                trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0])
            )
        mesh.apply_translation(-mesh.bounds.mean(axis=0))
        mesh.apply_scale(np.asarray(part["size"]) / mesh.extents)
        mesh.apply_transform(
            trimesh.transformations.euler_matrix(
                *np.radians(part["rotation"]), axes="sxyz"
            )
        )
        mesh.apply_translation(part["position"])
        color = part["color"]
        mesh.visual.vertex_colors = [
            int(color[i:i + 2], 16) for i in (1, 3, 5)
        ] + [255]
        scene.add_geometry(mesh, node_name=f"part_{index}", geom_name=f"part_{index}")
    return scene


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward credentials to a redirect target.
        return None


def generate(prompt, model, base_url, api_key):
    url = parse.urlsplit(base_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Use an API base URL without credentials, query or fragment")
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Remote API endpoints must use HTTPS")
    if not prompt.strip() or len(prompt) > 4000:
        raise ValueError("Prompt must contain 1 to 4000 characters")
    if not model.strip():
        raise ValueError("Set OPENAI_MODEL or pass --model")
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY locally, or try --demo")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    req = request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=90) as response:
            raw = response.read(1_000_001)
    except error.HTTPError as exc:
        raise ValueError(f"AI request failed (HTTP {exc.code}); check local API settings") from None
    except (error.URLError, TimeoutError, OSError):
        raise ValueError("AI request could not connect or timed out") from None
    if len(raw) > 1_000_000:
        raise ValueError("AI response exceeds the size limit")
    try:
        result = json.loads(raw)
        choice = result["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError("AI response was incomplete; simplify the prompt and retry")
        data = json.loads(choice["message"]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, UnicodeError):
        raise ValueError("AI returned an invalid response; expected a JSON scene") from None
    return validate_scene(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("prompt", nargs="?", help="Describe a simple object")
    source.add_argument("--demo", action="store_true", help="Build the offline robot")
    source.add_argument("--scene", type=Path, help="Build a saved scene JSON")
    parser.add_argument("-o", "--output", type=Path, default=Path("output/model.glb"))
    parser.add_argument("--model", default=os.environ.get("OPENAI_MODEL", ""))
    parser.add_argument(
        "--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    args = parser.parse_args(argv)
    try:
        if args.output.suffix.lower() not in (".glb", ".stl"):
            raise ValueError("Output must end in .glb or .stl")
        if args.output.exists():
            raise ValueError("Output already exists; choose a different path")
        if args.demo:
            data = DEMO
        elif args.scene:
            if args.scene.stat().st_size > 1_000_000:
                raise ValueError("Scene file exceeds the size limit")
            data = json.loads(args.scene.read_text(encoding="utf-8"))
        else:
            data = generate(
                args.prompt, args.model, args.base_url,
                os.environ.get("OPENAI_API_KEY", ""),
            )
        scene = build_scene(data)
        # GLB preserves colors and parts; STL contains triangles only.
        content = (
            scene.export(file_type="glb")
            if args.output.suffix.lower() == ".glb"
            else trimesh.util.concatenate(tuple(scene.geometry.values())).export(file_type="stl")
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as output:
            output.write(content)
        print(f"Created {args.output} ({len(data['parts'])} parts)")
        return 0
    except (ValueError, OSError):
        # Exceptions can include endpoint URLs or user data. Only show known,
        # sanitized validation messages; never dump request/response bodies.
        print("Could not generate the model. Check the scene, API settings and output path.", file=sys.stderr)
        return 1


def demo_part(shape, size, position, color):
    return {
        "shape": shape, "size": size, "position": position,
        "rotation": [0, 0, 0], "color": color,
    }


DEMO = {"parts": [
    demo_part("box", [1.1, 1.1, 0.65], [0, 1.55, 0], "#259D91"),
    demo_part("box", [0.9, 0.65, 0.7], [0, 2.5, 0], "#E9EBEE"),
    demo_part("box", [0.16, 0.16, 0.08], [-0.23, 2.55, 0.38], "#202936"),
    demo_part("box", [0.16, 0.16, 0.08], [0.23, 2.55, 0.38], "#202936"),
    demo_part("cylinder", [0.18, 0.25, 0.18], [0, 2.05, 0], "#F2B84B"),
    demo_part("box", [0.26, 0.85, 0.3], [-0.76, 1.6, 0], "#E9EBEE"),
    demo_part("box", [0.26, 0.85, 0.3], [0.76, 1.6, 0], "#E9EBEE"),
    demo_part("box", [0.32, 0.7, 0.34], [-0.3, 0.65, 0], "#202936"),
    demo_part("box", [0.32, 0.7, 0.34], [0.3, 0.65, 0], "#202936"),
    demo_part("box", [0.44, 0.3, 0.65], [-0.3, 0.15, 0.1], "#F2B84B"),
    demo_part("box", [0.44, 0.3, 0.65], [0.3, 0.15, 0.1], "#F2B84B"),
]}


if __name__ == "__main__":
    sys.exit(main())
