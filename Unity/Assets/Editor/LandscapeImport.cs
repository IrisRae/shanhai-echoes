using System;
using UnityEditor;
using UnityEngine;

public sealed class LandscapeImport : AssetPostprocessor
{
    private void OnPreprocessModel()
    {
        if (!assetPath.StartsWith("Assets/Art/", StringComparison.Ordinal)) return;
        var importer = (ModelImporter)assetImporter;
        importer.globalScale = 1;
        importer.importCameras = false;
        importer.importLights = false;
        bool rider = assetPath.EndsWith("/PelicanExpress.fbx", StringComparison.OrdinalIgnoreCase);
        importer.importAnimation = rider;
        if (rider)
        {
            importer.animationType = ModelImporterAnimationType.Legacy;
            importer.animationCompression = ModelImporterAnimationCompression.Off;
        }
        importer.isReadable = assetPath.EndsWith("/Environment.fbx", StringComparison.OrdinalIgnoreCase);
        importer.optimizeMeshPolygons = true;
        importer.optimizeMeshVertices = true;
    }

    private void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith("Assets/Art/Textures/", StringComparison.Ordinal)) return;
        var importer = (TextureImporter)assetImporter;
        importer.maxTextureSize = 2048;
        importer.isReadable = false;
        string filename = System.IO.Path.GetFileNameWithoutExtension(assetPath);
        importer.anisoLevel = 4;
        importer.filterMode = FilterMode.Trilinear;
        bool leafCard = filename == "Leaf_BaseColor" || filename.StartsWith("LOD_", StringComparison.Ordinal);
        if (leafCard)
        {
            importer.alphaIsTransparency = true;
            importer.mipMapsPreserveCoverage = true;
            importer.alphaTestReferenceValue = filename.StartsWith("LOD_", StringComparison.Ordinal) ? .30f : .38f;
        }
        if (filename.IndexOf("normal", StringComparison.OrdinalIgnoreCase) >= 0)
            importer.textureType = TextureImporterType.NormalMap;
        else if (filename.IndexOf("roughness", StringComparison.OrdinalIgnoreCase) >= 0 ||
            filename.IndexOf("metallic", StringComparison.OrdinalIgnoreCase) >= 0 ||
            filename.IndexOf("occlusion", StringComparison.OrdinalIgnoreCase) >= 0 ||
            filename.EndsWith("_AO", StringComparison.OrdinalIgnoreCase))
            importer.sRGBTexture = false;
    }
}
