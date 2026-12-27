"""Verify the displayed shell connections against their sampled directed graph and layout."""
import hashlib
import importlib
import json
from pathlib import Path
import random
import sys
import types

root = Path(__file__).resolve().parents[1]
graph_path = root / "01_graph/graph.json"
layout_path = root / "01_graph/layout.json"
resource = root / "Unity/Assets/Resources/NeuralEdges.json"
evidence = root / "Process/Nautilus/edge_provenance.json"
model_path = root / "Unity/Assets/Art/Nautilus.fbx"

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

graph, layout, asset = map(read, (graph_path, layout_path, resource))
selected = random.Random(411).sample(layout["links"], 3072)
source_edges = {(s, t, w) for s, t, w in graph["links"]}
node_ids = {n["id"] for n in graph["nodes"]}
# Blender's binary FBX reader only needs its pure-Python package for this operation.
reader_folder = Path(sys.executable).resolve().parents[2] / "scripts/addons_core/io_scene_fbx"
if not (reader_folder / "parse_fbx.py").is_file():
    raise SystemExit("Run with Blender 5.2's bundled python/bin/python.exe.")
reader = types.ModuleType("fbx_audit")
reader.__path__ = [str(reader_folder)]
sys.modules["fbx_audit"] = reader
document, _ = importlib.import_module("fbx_audit.parse_fbx").parse(str(model_path))
objects = next(item for item in document.elems if item.id == b"Objects")
nodes_mesh = next(item for item in objects.elems if item.id == b"Geometry" and b"Neural_Nodes" in item.props[1])
vertices = next(item.props[0] for item in nodes_mesh.elems if item.id == b"Vertices")
assert len(vertices) == 12 * len(layout["nodes"])
fbx_centers = [tuple(sum(vertices[j + k + 3*t] for t in range(4)) / 4 for k in range(3))
               for j in range(0, len(vertices), 12)]
endpoints = asset["endpoints"]
assert len(endpoints) == 2 * len(selected)
cx, cy, cz = layout["center"]
records = []
max_coordinate_error = 0
max_mesh_error = 0
for i, (a, b, weight) in enumerate(selected):
    first, last = (layout["nodes"][j] for j in (a, b))
    source, target = first["id"], last["id"]
    assert source in node_ids and target in node_ids and (source, target, weight) in source_edges, i
    for k, node in enumerate((first, last)):
        x, y, z = node["p"]
        expected = ((z - cz) * 2.45, (y - cy) * 2.45, -(x - cx) * 2.45)
        actual = endpoints[2 * i + k]
        error = max(abs(actual[axis] - value) for axis, value in zip("xyz", expected))
        max_coordinate_error = max(max_coordinate_error, error)
        assert error < 0.000011, (i, node["id"], error)
        bx, by, bz = fbx_centers[(a, b)[k]]
        mesh_local = (-bx, by, bz)
        runtime_local = (-actual["x"], actual["z"], actual["y"])
        mesh_error = max(abs(v - m) for v, m in zip(runtime_local, mesh_local))
        max_mesh_error = max(max_mesh_error, mesh_error)
        assert mesh_error < 0.000011, (i, node["id"], mesh_error)
    records.append({"source": source, "target": target, "weight": weight})

if "edges" in asset:
    assert asset["edges"] == records
else:
    asset["edges"] = records
    resource.write_text(json.dumps(asset, separators=(",", ":")) + "\n", encoding="utf-8")
weights = [r["weight"] for r in records]
report = {
    "pass": True, "samplingSeed": 411, "sourceNeurons": graph["source"]["neurons"],
    "sourceWeightedConnections": graph["source"]["synapses"],
    "sampledGraphNodes": len(graph["nodes"]), "sampledGraphEdges": len(graph["links"]),
    "verifiedDirectedEdges": len(records), "verifiedEndpointPositions": len(endpoints),
    "maximumCoordinateErrorMetres": round(max_coordinate_error, 9),
    "fbxNodeMesh": "Neural_Nodes", "fbxNodeTetrahedra": len(fbx_centers),
    "runtimeEndpointsComparedToFbxCenters": len(endpoints),
    "maximumFbxCenterCoordinateErrorMetres": round(max_mesh_error, 9),
    "weightPrecision": "Signed fly.ai weights rounded to five decimals in 01_graph/graph.json.",
    "positiveEdges": sum(w > 0 for w in weights), "negativeEdges": sum(w < 0 for w in weights),
    "zeroEdges": weights.count(0), "minimumSignedWeight": min(weights), "maximumSignedWeight": max(weights),
    "minimumAbsoluteWeight": min(map(abs, weights)), "maximumAbsoluteWeight": max(map(abs, weights)),
    "sha256": {p.relative_to(root).as_posix(): digest(p) for p in (graph_path, layout_path, resource, model_path)}
}
evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
