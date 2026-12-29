# AI Prompt to 3D

A lightweight command-line tool for generating primitive-based 3D models from natural-language descriptions.

AI Prompt to 3D uses a text model to produce a structured scene description, validates the result, and constructs geometry with [Trimesh](https://trimesh.org/). Models can be exported as GLB or STL without executing AI-generated code or downloading dedicated 3D model weights.

The project is intended for low-poly concept models, simple furniture, block-style objects, and experiments with language-driven procedural geometry. It is not a precision CAD system or a text-to-3D diffusion model.

## Features

- Natural-language input through a compatible Chat Completions API.
- Four geometric primitives: box, sphere, cylinder, and cone.
- Per-part dimensions, position, rotation, and color.
- GLB export with colors and separate parts; STL export for triangle geometry.
- Offline generation from a built-in example or a local JSON scene.
- Scene validation with bounded values and a maximum of 80 parts.
- No execution of generated scripts and no overwrite of existing output files.

## Requirements

- Python 3.10 or later.
- NumPy and Trimesh, installed automatically with the project.
- For AI generation: API access to a model supporting Chat Completions and JSON mode (`response_format: {"type": "json_object"}`).

API access is not required for the offline example or JSON-based generation.

## Installation

Run the following commands from the project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows, use `.venv\Scripts\activate` to activate the virtual environment.

## Quick Start

Generate the included example without an API connection:

```bash
ai-prompt-to-3d --demo -o output/robot.glb
```

This creates a colored robot assembled from 11 primitives. Open the resulting file in a GLB-compatible viewer. The demo uses a predefined scene and does not call an AI service.

## API Configuration

Configure these environment variables in your local shell or secret manager:

| Variable | Required | Description |
| --- | --- | --- |
| `OPENAI_API_KEY` | For AI generation | Credential for the selected API service. |
| `OPENAI_MODEL` | Unless `--model` is provided | Model identifier supported by the service. |
| `OPENAI_BASE_URL` | No | API base URL. Defaults to `https://api.openai.com/v1`. |

The client appends `/chat/completions` to the base URL. Remote endpoints must use HTTPS; HTTP is accepted only for `localhost`, `127.0.0.1`, and `::1`. Redirects are not followed.

The service must accept JSON mode and return a compatible Chat Completions response. Compatibility with every provider or model is not guaranteed. Credentials are read from the environment, not from command-line arguments. The application does not automatically load `.env` files.

## Usage

### Generate From a Prompt

```bash
ai-prompt-to-3d "A small table with a green top and four white legs" -o output/table.glb
ai-prompt-to-3d "A low-poly red and white rocket" -o output/rocket.glb
ai-prompt-to-3d "A yellow desk lamp with a round base" -o output/lamp.stl
```

Specify the model explicitly when needed:

```bash
ai-prompt-to-3d "A simple geometric chair" --model YOUR_MODEL_ID -o output/chair.glb
```

Descriptions of individual objects with clear proportions, colors, and component arrangements are best suited to the primitive-based representation. Output quality depends on the selected model and prompt.

### Generate From a JSON Scene

To construct geometry without an AI request, create a `scene.json` file:

```json
{
  "parts": [
    {
      "shape": "box",
      "size": [2, 0.15, 1],
      "position": [0, 1, 0],
      "rotation": [0, 0, 0],
      "color": "#259D91"
    }
  ]
}
```

```bash
ai-prompt-to-3d --scene scene.json -o output/scene.glb
```

The example defines a single rectangular slab. Every part must include all five fields; additional fields are rejected.

### Command Reference

```text
ai-prompt-to-3d (PROMPT | --demo | --scene PATH)
               [-o PATH] [--model MODEL] [--base-url URL]
```

| Argument | Description |
| --- | --- |
| `PROMPT` | Natural-language description, up to 4,000 characters. |
| `--demo` | Generate the built-in offline example. |
| `--scene PATH` | Generate from a local scene JSON file, up to 1 MB. |
| `-o`, `--output PATH` | Output path ending in `.glb` or `.stl`. Default: `output/model.glb`. |
| `--model MODEL` | Override `OPENAI_MODEL`. |
| `--base-url URL` | Override `OPENAI_BASE_URL`. |

Provide exactly one input source. Parent directories are created automatically. Existing output files are rejected rather than overwritten.

## Scene Specification

Scenes contain a single `parts` array with 1 to 80 entries. Geometry uses a Y-up coordinate system with dimensions interpreted as meters.

| Field | Type | Constraints |
| --- | --- | --- |
| `shape` | String | `box`, `sphere`, `cylinder`, or `cone`. |
| `size` | Three numbers | Bounding-box dimensions before rotation; each value from 0.01 to 100. |
| `position` | Three numbers | Part center in world coordinates; each value from -100 to 100. |
| `rotation` | Three numbers | XYZ Euler angles in degrees; each value from -360 to 360. |
| `color` | String | Hexadecimal RGB color in `#RRGGBB` format. |

Boolean values and non-finite numbers are rejected. Cylinders and cones are aligned with the Y axis before rotation; cone tips point toward +Y. Each primitive is centered on its bounding box before scaling, rotation, and translation.

## Export Formats

| Format | Preserved Data | Notes |
| --- | --- | --- |
| GLB | Triangle geometry, vertex colors, and separate parts | Recommended when color and scene structure matter. |
| STL | Triangle geometry | No colors, part hierarchy, or unit metadata. Receiving applications must interpret dimensions consistently. |

Exporting to STL does not fuse intersecting parts or validate a model for printing.

## Architecture

```text
Natural-language prompt
          |
          v
Chat Completions API
          |
          v
JSON scene validation <--- Local JSON / built-in example
          |
          v
Trimesh geometry construction
          |
          v
GLB / STL export
```

The AI service generates scene data only. Geometry construction and file export run locally. The application does not use `eval` or `exec`, retrieve external assets from generated scenes, or execute generated Python.

## Limitations

- Models are assemblies of primitives, not reconstructed meshes or parametric CAD solids.
- Photo reconstruction, textures, Boolean operations, precision surfaces, and STEP export are not supported.
- Parts may intersect, remain disconnected, or float. Ground placement is requested in the prompt but is not enforced geometrically.
- Watertightness, physical stability, dimensional correctness, and manufacturing suitability are not guaranteed.
- Generation is not deterministic. Invalid or incomplete responses cause the command to fail; automatic repair and retries are not implemented.
- API calls use a 90-second timeout and a 1 MB response-body limit.

Treat generated models as conceptual assets, not engineering drawings or manufacturing specifications.

## Privacy and Credentials

AI generation sends your prompt to the configured provider. Provider charges, data retention policies, and output usage terms apply. Do not submit confidential drawing information without reviewing those terms.

Keep credentials out of source files, documentation, screenshots, and version control. The application does not print API credentials, configuration values, or raw response bodies. Offline demo and JSON generation do not make AI requests.

## Development

After installation, run the test suite:

```bash
python -m unittest discover -s tests -v
```

Tests cover primitive dimensions, scene validation, GLB round-trip loading, export and overwrite protection, endpoint validation, and a simulated API response. They do not require credentials or make live AI requests.

This standalone project does not bundle third-party model weights, the PawCAD SDK, or private application code.

## Related Product

### PawCAD

[PawCAD](https://www.pawcad.cc) is a CAD and 3D model viewer focused on drawing review, annotation, measurement, and format conversion. It brings 2D drawings and 3D models into a dedicated review workflow without modifying the source geometry.

- **Drawing and model viewing:** Navigate 2D drawings and inspect 3D models with view controls, layer visibility, and model-tree navigation where supported.
- **Annotations and measurements:** Add review notes and take measurements with tools appropriate to the drawing or model. Measurement accuracy depends on the source geometry and available tools.
- **Format conversion:** Convert supported documents and models, including PDF to DXF, 2D drawings to PDF or PNG, and 3D models to STEP or IGES, subject to format-specific limitations.
- **File access and organization:** Work with local files, PawCAD cloud storage, and supported third-party storage connections.

For AI Prompt to 3D users, PawCAD provides a separate viewing workflow for generated GLB and STL files. Conversion does not recover engineering-grade CAD surfaces from primitive or triangle geometry.

Visit **[www.pawcad.cc](https://www.pawcad.cc)** for product information and supported formats. Feature availability, format compatibility, and measurement and conversion capabilities vary by platform and release.

PawCAD is a separate, proprietary application, not a dependency or component of AI Prompt to 3D. Releases explicitly titled "PawCAD" distribute its installers. GitHub-generated source archives contain the AI Prompt to 3D source code, not the PawCAD application source.

## License

The [MIT License](LICENSE) applies only to the AI Prompt to 3D source code in this repository.

PawCAD installers distributed through Releases are proprietary software, are not covered by the MIT License, and are subject to their accompanying license agreements.

Third-party dependencies and API services remain subject to their respective licenses and terms.
