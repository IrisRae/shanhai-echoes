using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class LandscapeSolids
{
    public static void Install(GameObject environment)
    {
        var collisionMeshes = new Dictionary<Mesh, Mesh>();
        foreach (var filter in environment.GetComponentsInChildren<MeshFilter>())
        {
            string name = filter.name;
            Mesh mesh = filter.sharedMesh;
            if (!mesh || name.StartsWith("Far_") || name.StartsWith("Terrain_LOD")) continue;
            bool tree = name.StartsWith("CloudPine_") || name.StartsWith("MountainPine_");
            bool rails = name == "Walkway_PineAndBrass_no_collider";
            bool solid = name.StartsWith("Terrain_") || name.StartsWith("Boardwalk_") ||
                name.StartsWith("Deck_") || name.StartsWith("Rocks_") ||
                name.StartsWith("Karst_") || name.StartsWith("Observatory_");
            if (!tree && !rails && !solid) continue;
            if (tree || rails)
            {
                if (!collisionMeshes.TryGetValue(mesh, out var selected))
                {
                    var materials = filter.GetComponent<Renderer>().sharedMaterials;
                    var triangles = new List<int>();
                    for (int submesh = 0; submesh < mesh.subMeshCount; submesh++)
                    {
                        string material = materials[submesh].name;
                        if (tree ? material == "PineBark" : material == "BurnishedBronze" || material == "Cable")
                            triangles.AddRange(mesh.GetTriangles(submesh));
                    }
                    if (triangles.Count == 0) throw new InvalidOperationException("Missing solid geometry for " + name);
                    string path = "Assets/Generated/Collision_" + (rails ? "WalkwayRails" : name.Split('_')[0]) + ".asset";
                    selected = AssetDatabase.LoadAssetAtPath<Mesh>(path);
                    if (!selected) { selected = new Mesh(); AssetDatabase.CreateAsset(selected, path); }
                    selected.Clear();
                    selected.name = "Collision_" + name;
                    selected.indexFormat = mesh.indexFormat;
                    selected.vertices = mesh.vertices;
                    selected.SetTriangles(triangles, 0);
                    selected.RecalculateBounds();
                    EditorUtility.SetDirty(selected);
                    collisionMeshes.Add(mesh, selected);
                }
                var child = new GameObject(tree ? "Solid tree trunk" : "Solid walkway rails");
                child.transform.SetParent(filter.transform, false);
                child.AddComponent<MeshCollider>().sharedMesh = selected;
            }
            else
            {
                var collider = filter.GetComponent<MeshCollider>();
                if (!collider) collider = filter.gameObject.AddComponent<MeshCollider>();
                collider.sharedMesh = mesh;
                collider.isTrigger = false;
            }
        }
        Debug.Log("LANDSCAPE_SOLIDS count=" + environment.GetComponentsInChildren<MeshCollider>().Length);
        var armillary = environment.GetComponentsInChildren<Renderer>().First(r => r.name == "Observatory_Armillary");
        var bronze = AssetDatabase.LoadAssetAtPath<Material>("Assets/Generated/BurnishedBronze.mat");
        var stone = AssetDatabase.LoadAssetAtPath<Material>("Assets/Generated/WeatheredLedge.mat");
        var stand = new GameObject("Armillary pedestal");
        stand.transform.SetParent(environment.transform, true);
        stand.transform.position = new Vector3(armillary.bounds.center.x, armillary.bounds.min.y + 0.42f, armillary.bounds.center.z);
        Part(stand.transform, "Stone plinth", PrimitiveType.Cylinder, new Vector3(0, .18f, 0), new Vector3(1.18f, .18f, 1.18f), stone, true);
        Part(stand.transform, "Bronze column", PrimitiveType.Cylinder, new Vector3(0, 1.10f, 0), new Vector3(.27f, .76f, .27f), bronze, true);
        Part(stand.transform, "Bearing collar", PrimitiveType.Sphere, new Vector3(0, 1.9f, 0), Vector3.one * .40f, bronze, true);
    }

    public static void BuildBeacon(Transform root, Material bronze, Material stone, Material glass)
    {
        Part(root, "Stone foot", PrimitiveType.Cylinder, new Vector3(0, .10f, 0), new Vector3(.44f, .10f, .44f), stone, true);
        Part(root, "Bronze stem", PrimitiveType.Cylinder, new Vector3(0, .59f, 0), new Vector3(.11f, .49f, .11f), bronze, true);
        Part(root, "Lantern base", PrimitiveType.Cylinder, new Vector3(0, 1.13f, 0), new Vector3(.33f, .045f, .33f), bronze, false);
        var lantern = new GameObject("Chamfered verdigris lantern");
        lantern.transform.SetParent(root, false);
        lantern.transform.localPosition = Vector3.up * 1.32f;
        lantern.AddComponent<MeshFilter>().sharedMesh = LanternMesh();
        lantern.AddComponent<MeshRenderer>().sharedMaterial = glass;
        Part(root, "Lantern cap", PrimitiveType.Cylinder, new Vector3(0, 1.52f, 0), new Vector3(.35f, .055f, .35f), bronze, false);
        foreach (float x in new[] {-.115f, .115f})
            foreach (float z in new[] {-.115f, .115f})
                Part(root, "Bronze frame", PrimitiveType.Cylinder, new Vector3(x, 1.32f, z), new Vector3(.025f, .18f, .025f), bronze, false);
    }

    private static Mesh LanternMesh()
    {
        const string asset = "Assets/Generated/VerdigrisLantern.asset";
        var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(asset);
        if (mesh) return mesh;
        const int sides = 12;
        float[] heights = { -.168f, -.136f, .136f, .168f };
        float[] radii = { .085f, .117f, .117f, .085f };
        var vertices = new Vector3[sides * heights.Length];
        var triangles = new System.Collections.Generic.List<int>();
        for (int ring = 0; ring < heights.Length; ring++)
            for (int side = 0; side < sides; side++)
            {
                float angle = side * 2 * Mathf.PI / sides;
                int index = ring * sides + side;
                vertices[index] = new Vector3(Mathf.Cos(angle) * radii[ring], heights[ring], Mathf.Sin(angle) * radii[ring]);
                if (ring == heights.Length - 1) continue;
                int next = ring * sides + (side + 1) % sides;
                triangles.AddRange(new[] { index, index + sides, next, next, index + sides, next + sides });
            }
        int top = sides * (heights.Length - 1);
        for (int side = 1; side < sides - 1; side++)
            triangles.AddRange(new[] { 0, side, side + 1, top, top + side + 1, top + side });
        mesh = new Mesh { name = "Chamfered verdigris lantern", vertices = vertices, triangles = triangles.ToArray() };
        mesh.RecalculateNormals();
        AssetDatabase.CreateAsset(mesh, asset);
        return mesh;
    }

    private static void Part(Transform parent, string name, PrimitiveType shape, Vector3 position, Vector3 scale, Material material, bool solid)
    {
        var part = GameObject.CreatePrimitive(shape);
        part.name = name;
        part.transform.SetParent(parent, false);
        part.transform.localPosition = position;
        part.transform.localScale = scale;
        part.GetComponent<Renderer>().sharedMaterial = material;
        if (!solid) UnityEngine.Object.DestroyImmediate(part.GetComponent<Collider>());
    }
}
