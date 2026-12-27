"""Build six 512px PBR tile sets. Archive read and downsampling happen one image at a time."""
import json
import math
from pathlib import Path
from zipfile import ZipFile
import bpy
import numpy as np


PROJECT = Path(__file__).resolve().parent.parent
FOLDER = PROJECT / "Blender" / "Landscape" / "export" / "unity_textures"
FOLDER.mkdir(parents=True, exist_ok=True)
SIZE = 512


def pixels_to_png(name, rgb, *, data=False, alpha=None):
    img = bpy.data.images.new(name, SIZE, SIZE, alpha=True)
    img.colorspace_settings.name = "Non-Color" if data else "sRGB"
    rgba = np.ones((SIZE, SIZE, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    if alpha is not None:
        rgba[:, :, 3] = alpha
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = str(FOLDER / (name + ".png"))
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def archive_texture(archive, entry, key, map_name):
    scratch = FOLDER / ("_read_one" + Path(entry).suffix)
    scratch.write_bytes(archive.read(entry))
    image = bpy.data.images.load(str(scratch))
    try:
        image.colorspace_settings.name = "sRGB" if map_name == "BaseColor" else "Non-Color"
        image.scale(SIZE, SIZE)
        image.filepath_raw = str(FOLDER / f"{key}_{map_name}.png")
        image.file_format = "PNG"
        image.save()
    finally:
        bpy.data.images.remove(image)
        scratch.unlink(missing_ok=True)


def procedural(key, base, rough, pitch, style):
    y, x = np.mgrid[0:SIZE, 0:SIZE] * (2 * math.pi / SIZE)
    rng = np.random.default_rng(73 + pitch)
    field = np.zeros_like(x)
    ripple = np.sin(x * 2 + .68 * np.sin(y * 3) + .37 * np.cos(x + y))
    for octave in range(1, 6):
        k = 2 ** octave
        for _ in range(3):
            ax, ay = rng.integers(1, k + 1, 2)
            phase = rng.uniform(0, math.tau)
            field += np.sin(ax * x + ay * y + phase) / (octave ** 1.6 * 3)
    if style == "fibers":
        detail = np.sin(pitch * x + 1.1 * np.sin(3 * y + x) + 1.45 * np.sin(x * 4 + y))
        height = .35 * field + .42 * detail + .15 * np.sin(3 * pitch * x + detail)
    elif style == "veins":
        height = .32 * field + .36 * np.cos(x * 19 + np.cos(y * 5)) + .16 * ripple
    else:
        height = .65 * field + .12 * np.sin(x * pitch + .76 * np.cos(y * pitch)) + .2 * ripple
    tinted = np.array(base)[None, None, :] * (1 + .19 * height[:, :, None])
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 1.65
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 1.65
    normals = np.stack((-dx, -dy, np.ones_like(dx)), 2)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    pixels_to_png(key + "_BaseColor", np.clip(tinted, .006, 1))
    pixels_to_png(key + "_Normal", normals * .5 + .5, data=True)
    ru = np.clip(rough + .045 * height, .06, 1)
    pixels_to_png(key + "_Roughness", ru[:, :, None], data=True)
    pixels_to_png(key + "_Metallic", np.full((SIZE,SIZE,1),0.0), data=True)
    ao = np.clip(.95 + .105 * height, .7, 1)
    pixels_to_png(key + "_AO", ao[:, :, None], data=True)


def combine_leaf(archive):
    def read(name):
        entry="textures/"+name
        scratch=FOLDER/("_leaf"+Path(name).suffix)
        scratch.write_bytes(archive.read(entry))
        img=bpy.data.images.load(str(scratch))
        try:
            img.scale(SIZE,SIZE)
            pixels=np.empty(SIZE*SIZE*4,dtype=np.float32)
            img.pixels.foreach_get(pixels)
            return pixels.reshape(SIZE,SIZE,4)
        finally:
            bpy.data.images.remove(img)
            scratch.unlink(missing_ok=True)
    base=read("LeafSet013_1K_Color.jpg")
    opacity=read("LeafSet013_1K_Opacity.jpg")
    pixels_to_png("Leaf_BaseColor",base[:,:,:3],alpha=opacity[:,:,0])
    archive_texture(archive,"textures/LeafSet013_1K_NormalGL.jpg","Leaf","Normal")
    archive_texture(archive,"textures/LeafSet013_1K_Roughness.jpg","Leaf","Roughness")
    pixels_to_png("Leaf_Metallic", np.full((SIZE,SIZE,1),0.0), data=True)
    pixels_to_png("Leaf_AO", np.full((SIZE,SIZE,1),0.94), data=True)


def main():
    downloads = Path.home() / "Downloads"
    source = next(downloads.glob("054.*"))
    with ZipFile(source / "textures.zip") as archive:
        for key, prefix, maps in (
            ("Moss", "textures/Moss_", {"BaseColor": "color.jpg", "Normal": "normal.jpg", "Roughness": "roughness.jpg"}),
            ("Rock", "textures/Rock_102_", {"BaseColor": "diffuse_deligh_opt.jpg", "Normal": "diffuse_delight_normal.png",
                                           "Roughness": "roughness_opt.jpg", "AO": "diffuse_delight_occlusion_opt.jpg"}),
            ("Timber","textures/Wood_",{"BaseColor":"color_fix_03.jpg","Normal":"normal.jpg","Roughness":"roughness.jpg"}),
            ("Bark","textures/Bark002_2K_",{"BaseColor":"Color.jpg","Normal":"NormalGL.jpg","Roughness":"Roughness.jpg"}),
        ):
            for name, suffix in maps.items():
                archive_texture(archive, prefix + suffix, key, name)
            if "AO" not in maps:
                pixels_to_png(key+"_AO",np.full((SIZE,SIZE,1),0.95),data=True)
            pixels_to_png(key+"_Metallic",np.full((SIZE,SIZE,1),0.0),data=True)
        combine_leaf(archive)
    procedural("Soil", (.21, .135, .070), .9, 26, "gravel")
    procedural("Foliage", (.14, .25, .12), .87, 19, "veins")
    print("Seven PBR texture sets created:", len(list(FOLDER.glob("*.png"))))


if __name__ == "__main__":
    main()

