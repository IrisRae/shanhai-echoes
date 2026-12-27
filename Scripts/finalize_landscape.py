"""Finalize the landscape export without starting a graphics editor."""
import json
import math
from pathlib import Path
import shutil
import struct


def bundle(root):
    export = root / "Blender" / "Landscape" / "export"
    with (export / "Landscape.glb").open("rb") as stream:
        assert stream.read(4) == b"glTF"
        stream.seek(12)
        length, kind = struct.unpack("<II", stream.read(8))
        assert kind == 0x4E4F534A
        model = json.loads(stream.read(length))
    names = ("CloudPine", "MountainPine", "SilverShrub", "RibbonGrass", "CliffFern", "RockVine")
    manifest_path = export / "landscape_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    instances = {"VEG_" + name: [] for name in names}
    for node in model["nodes"]:
        group = node["name"].rsplit("_", 1)[0]
        if group not in names:
            continue
        x, y, z = node["translation"]
        scale = node.get("scale", [1, 1, 1])
        _, yaw, _, w = node.get("rotation", [0, 0, 0, 1])
        instances["VEG_" + group].append({
            "p": [round(x, 5), round(y, 5), round(-z, 5)],
            "r": round(-math.degrees(2 * math.atan2(yaw, w)), 4),
            "s": round(scale[0], 5), "scaleXYZ": [round(a, 5) for a in scale]
        })
    count = sum(len(v) for v in instances.values())
    expected = manifest["stats"]["vegetation"]
    assert all(len(instances["VEG_" + k]) == v for k, v in expected.items())
    assert count == 500

    texture_stats = []
    source = export / "unity_textures"
    for name in ("Moss", "Rock", "Soil", "Timber", "Bark", "Foliage", "Leaf"):
        subdir = root / "Textures" / name
        subdir.mkdir(parents=True, exist_ok=True)
        for channel in ("BaseColor", "Normal", "Roughness", "Metallic", "AO"):
            path = source / f"{name}_{channel}.png"
            with path.open("rb") as stream:
                png = stream.read(29)
            assert png[:8] == b"\x89PNG\r\n\x1a\n"
            width, height = struct.unpack(">II", png[16:24])
            assert width == height == 512
            if name == "Leaf" and channel == "BaseColor":
                assert png[25] == 6, "Leaf PNG requires an alpha channel."
            shutil.copy2(path, subdir / path.name)
            texture_stats.append({"material": name, "channel": channel, "file": str(path.relative_to(root)).replace(chr(92), "/"),
                                  "width": width, "height": height, "bitDepth": png[24]})
    heightfile = export / manifest["heightmap"]["file"]
    with heightfile.open("rb") as stream:
        png = stream.read(29)
        assert struct.unpack(">II", png[16:24]) == (1025, 1025)
        assert png[24] == 16 and png[25] == 0
    # The FBX has typed geometry. The manifest keeps source vertices in its own explicitly
    # documented Unity scheme and named FBX markers allow validation after Unity import.
    with (export / "Environment.fbx").open("rb") as stream:
        assert stream.read(18).startswith(b"Kaydara FBX Binary")

    bike = manifest["bikeRoute"]
    grid = [((q[0]-p[0]) ** 2 + (q[2]-p[2]) ** 2) ** .5 for p, q in zip(bike, bike[1:])]
    max_grade = max(abs(q[1]-p[1])/dist for p,q,dist in zip(bike,bike[1:],grid))
    manifest["bikeLengthM"] = round(sum(grid), 3)
    manifest["bikeMaxGrade"] = round(max_grade, 4)
    manifest["instances"] = instances
    manifest["textureSets"] = 7
    manifest["textureMaps"] = texture_stats
    manifest["purchaseAsset"] = {
        "package": "054.blender科幻国风写实山水大气山脉概念3D模型场景工程文件带贴图",
        "inputs": ["Moss", "Rock_102", "Wood", "Bark002", "LeafSet013"],
        "use": "Downsampled color, normal and roughness maps for local course project; LeafSet013 opacity combined with color.",
        "generated": ["Soil and Foliage procedural maps", "constructed river, karst, terraces, architecture and vegetation"]
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"vegetation": count, "materials": len(texture_stats)//5, "maps": len(texture_stats),
                      "bike_length_m": sum(grid), "bike_max_grade": max_grade,
                      "environment_triangles": manifest["stats"]["trianglesTotalWithInstances"]}))


if __name__ == "__main__":
    bundle(Path(__file__).resolve().parent.parent)

