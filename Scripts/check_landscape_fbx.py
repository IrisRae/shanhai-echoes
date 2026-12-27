"""Inspect the exported FBX using the parser included with the local Blender installation."""
from pathlib import Path
import sys
import types
import numpy as np

module = types.ModuleType("fbx_reader")
module.__path__ = [str(Path(sys.executable).resolve().parents[2] / "scripts" / "addons_core" / "io_scene_fbx")]
sys.modules[module.__name__] = module
from fbx_reader.parse_fbx import parse

project = Path(__file__).resolve().parent.parent
root, version = parse(str(project / "Unity/Assets/Art/Environment.fbx"))
objects = next(node for node in root.elems if node.id == b"Objects")
geom = next(node for node in objects.elems if node.id == b"Geometry" and b"Terrain_Yunji" in node.props[1])
layer = next(node for node in geom.elems if node.id == b"LayerElementColor")
value = next(node for node in layer.elems if node.id == b"Colors")
index = next(node for node in layer.elems if node.id == b"ColorIndex")
colors = np.array(value.props[0], dtype=float).reshape(-1,4)[:,:3]
weights = colors.sum(axis=1)
decoded = np.where(colors <= .04045, colors / 12.92, ((colors + .055) / 1.055) ** 2.4)
print("FBX", version, "distinct RGB triples", len(colors), "indices", len(index.props[0]),
      "raw_sum_min_max", weights.min(), weights.max(), "decoded_sum_max_error", np.abs(decoded.sum(axis=1)-1).max())
assert len(index.props[0]) >= 98304 and len(colors) > 100
