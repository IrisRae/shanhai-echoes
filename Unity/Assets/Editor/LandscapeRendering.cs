using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.PostProcessing;

public static class LandscapeRendering
{
    private const string Generated = "Assets/Generated";
    private static readonly HashSet<string> RockMaterials = new HashSet<string>(StringComparer.Ordinal) {
        "CliffSilver", "CliffBasalt", "WeatheredLedge", "LichenMantle", "DistantSlate",
        "DistantRidge", "DistantLichen", "MountainGranite", "RiverShale", "Loam", "MossBank"
    };
    private static readonly HashSet<string> GiltMaterials = new HashSet<string>(StringComparer.Ordinal) {
        "RoofGilt", "BurnishedBronze", "RidgeMetal"
    };
    private static readonly string[] Species = {
        "CloudPine", "MountainPine", "SilverShrub", "RibbonGrass", "CliffFern", "RockVine"
    };

    public static void ConfigureProject()
    {
        PlayerSettings.colorSpace = ColorSpace.Linear;
        PlayerSettings.productName = "山海回响";
        PlayerSettings.companyName = "Shanhai Studio";
        PlayerSettings.bundleVersion = "1.1.0";
        var icon = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Art/ShanhaiIcon.png");
        if (icon)
            PlayerSettings.SetIconsForTargetGroup(BuildTargetGroup.Unknown, new[] { icon });
    }

    public static void ConfigurePost(Camera camera)
    {
        var layer = camera.gameObject.AddComponent<PostProcessLayer>();
        layer.volumeTrigger = camera.transform;
        layer.volumeLayer = 1 << 2;
        layer.antialiasingMode = PostProcessLayer.Antialiasing.SubpixelMorphologicalAntialiasing;
        layer.subpixelMorphologicalAntialiasing.quality = SubpixelMorphologicalAntialiasing.Quality.High;
        var package = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(PostProcessLayer).Assembly);
        string[] resourceFiles = Directory.GetFiles(package.resolvedPath, "PostProcessResources.asset", SearchOption.AllDirectories);
        if (resourceFiles.Length != 1) throw new IOException("Expected one Post Processing resource asset.");
        string resource = package.assetPath + resourceFiles[0].Substring(package.resolvedPath.Length).Replace('\\', '/');
        layer.Init(AssetDatabase.LoadAssetAtPath<PostProcessResources>(resource));

        const string path = Generated + "/InkWashNight.asset";
        var profile = AssetDatabase.LoadAssetAtPath<PostProcessProfile>(path);
        if (!profile)
        {
            profile = ScriptableObject.CreateInstance<PostProcessProfile>();
            AssetDatabase.CreateAsset(profile, path);
        }
        var grading = Setting<ColorGrading>(profile);
        grading.gradingMode.Override(GradingMode.HighDefinitionRange);
        grading.tonemapper.Override(Tonemapper.ACES);
        grading.postExposure.Override(.6f);
        grading.contrast.Override(6);
        grading.saturation.Override(13);
        grading.temperature.Override(4);
        grading.tint.Override(-4);
        var bloom = Setting<Bloom>(profile);
        bloom.threshold.Override(1.0f);
        bloom.intensity.Override(.45f);
        // Stack v2 exposes its spread as diffusion on a 1–10 scale.
        bloom.diffusion.Override(7f);
        bloom.color.Override(new Color32(255, 214, 150, 255));
        var vignette = Setting<Vignette>(profile);
        vignette.intensity.Override(.18f);
        vignette.smoothness.Override(.4f);
        EditorUtility.SetDirty(profile);
        var volumeObject = new GameObject("Ink-wash night") { layer = 2 };
        var volume = volumeObject.AddComponent<PostProcessVolume>();
        volume.isGlobal = true;
        volume.sharedProfile = profile;
    }

    private static T Setting<T>(PostProcessProfile profile) where T : PostProcessEffectSettings
    {
        if (!profile.TryGetSettings(out T setting))
        {
            setting = profile.AddSettings<T>();
            setting.name = typeof(T).Name;
            AssetDatabase.AddObjectToAsset(setting, profile);
        }
        EditorUtility.SetDirty(setting);
        return setting;
    }

    public static GorgeAtmosphere ConfigureAtmosphere(Camera camera)
    {
        var setup = camera.gameObject.AddComponent<GorgeAtmosphere>();
        setup.clear = FogAsset("ClearFog", .0015f, new Color32(206, 218, 206, 255));
        setup.mist = FogAsset("MistFog", .004f, new Color32(188, 208, 208, 255));
        setup.mineralAzurite = new Color32(52, 104, 168, 255);
        setup.mineralMalachite = new Color32(64, 152, 112, 255);
        setup.gold = new Color32(255, 196, 92, 255);
        setup.Apply(false);
        return setup;
    }

    private static GorgeFogPreset FogAsset(string name, float density, Color32 tint)
    {
        string path = Generated + "/" + name + ".asset";
        var preset = AssetDatabase.LoadAssetAtPath<GorgeFogPreset>(path);
        if (!preset)
        {
            preset = ScriptableObject.CreateInstance<GorgeFogPreset>();
            AssetDatabase.CreateAsset(preset, path);
        }
        preset.density = density;
        preset.tint = tint;
        EditorUtility.SetDirty(preset);
        return preset;
    }

    public static void ConfigureSky(Camera view)
    {
        Shader shader = Shader.Find("Shanhai/GorgeSky");
        if (!shader) throw new InvalidDataException("Missing sky shader.");
        const string path = Generated + "/GorgeSky.mat";
        var sky = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (!sky)
        {
            sky = new Material(shader);
            AssetDatabase.CreateAsset(sky, path);
        }
        sky.shader = shader;
        sky.SetColor("_Zenith", new Color32(78, 134, 176, 255));
        EditorUtility.SetDirty(sky);
        RenderSettings.skybox = sky;
        view.clearFlags = CameraClearFlags.Skybox;
        view.renderingPath = RenderingPath.Forward;
        Shader.SetGlobalVector("_ShanhaiSunDirection", -RenderSettings.sun.transform.forward);
    }

    public static void PrepareEnvironment(GameObject environment)
    {
        var renderers = environment.GetComponentsInChildren<MeshRenderer>();
        var cardShader = Shader.Find("Shanhai/FoliageCutout");
        var opaqueShader = Shader.Find("Shanhai/LandscapeSurface");
        var waterShader = Shader.Find("Shanhai/RiverWater");
        if (!opaqueShader || !cardShader || !waterShader) throw new InvalidDataException("Landscape shaders have not imported.");
        foreach (Material mat in renderers.SelectMany(r => r.sharedMaterials).Where(m => m).Distinct())
        {
            Texture albedo = mat.mainTexture;
            if (mat.shader.name == "Standard") mat.shader = opaqueShader;
            if (mat.name == "GlacialWater")
            {
                mat.shader = waterShader;
                mat.SetColor("_Color", new Color32(22, 67, 64, 255));
                mat.SetColor("_ReflectionColor", new Color32(181, 214, 209, 255));
                mat.SetTexture("_NormalA", WaterMap("WaterCurrent"));
                mat.SetTexture("_NormalB", WaterMap("WaterRipples"));
            }
            if (mat.shader == opaqueShader)
            {
                mat.SetFloat("_TextureTint", albedo ? .24f : 1f);
                mat.SetFloat("_UseTextureRect", 0);
                mat.SetFloat("_UseWorldTimber", 0);
                mat.SetFloat("_Patina", 0);
                bool rock = RockMaterials.Contains(mat.name);
                mat.SetFloat("_Mineral", rock ? 1f : 0f);
                mat.SetFloat("_GoldRim", !rock ? GiltMaterials.Contains(mat.name) ? .5f : 0f :
                    mat.name.StartsWith("Distant", StringComparison.Ordinal) ? .2f : 1f);
                if (mat.name == "BlueRoof") mat.color = new Color32(34, 96, 128, 255);
                if (mat.name == "RidgeMetal")
                {
                    mat.color = new Color(.72f, .46f, .16f);
                    mat.SetFloat("_Metallic", .80f);
                    mat.SetFloat("_Glossiness", .62f);
                }
                if (mat.name.StartsWith("Pine", StringComparison.Ordinal))
                    mat.SetFloat("_Fill", .09f);
                if (mat.name == "CoolTimber" || mat.name == "WetTimber")
                {
                    // The purchased wood image is an atlas. Sample a continuous
                    // grain strip instead of repeating its unused black regions.
                    mat.SetVector("_TextureRect", new Vector4(.02f, .04f, .96f, .20f));
                    mat.SetFloat("_UseTextureRect", 1);
                    mat.SetFloat("_UseWorldTimber", 1);
                    mat.SetFloat("_TextureTint", mat.name == "WetTimber" ? .26f : .12f);
                }
                if (mat.name == "BurnishedBronze" || mat.name == "RoofGilt" || mat.name == "SignalJade")
                {
                    bool oxidized = mat.name == "SignalJade";
                    mat.color = oxidized ? (Color)new Color32(79, 168, 155, 255) : new Color(.64f, .38f, .13f);
                    mat.SetFloat("_Metallic", .72f);
                    mat.SetFloat("_Glossiness", oxidized ? .40f : .56f);
                    mat.SetFloat("_Patina", oxidized ? .72f : .25f);
                    mat.SetColor("_EmissionColor", Color.black);
                }
                if (mat.name == "BeaconLight")
                {
                    mat.color = new Color32(79, 168, 155, 255);
                    mat.SetColor("_EmissionColor", new Color(.10f, .76f, .59f));
                }
            }
            if (mat.shader == cardShader)
            {
                mat.SetFloat("_Mineral", 1f);
                mat.SetFloat("_GoldRim", .35f);
            }
            if (mat.shader.name == "Shanhai/TerrainSplat")
            {
                const string maps = "Assets/Art/Textures/Landscape/";
                BindMap(mat, "_SoilRoughness", maps + "Soil_Roughness.png");
                BindMap(mat, "_RockRoughness", maps + "Rock_Roughness.png");
            }
            if (albedo)
            {
                string albedoPath = AssetDatabase.GetAssetPath(albedo);
                if (albedoPath.EndsWith("_BaseColor.png", StringComparison.Ordinal))
                {
                    string basePath = albedoPath.Substring(0, albedoPath.Length - "_BaseColor.png".Length);
                    BindMap(mat, "_RoughnessMap", basePath + "_Roughness.png");
                    BindMap(mat, "_OcclusionMap", basePath + "_AO.png");
                }
            }
            mat.enableInstancing = true;
            EditorUtility.SetDirty(mat);
        }
        foreach (var renderer in renderers.Where(r => r.name.StartsWith("Water_", StringComparison.Ordinal)))
        {
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            if (renderer.name == "Water_SurfaceGlints") renderer.enabled = false;
        }
        MeshRenderer ground = renderers.First(r => r.name.StartsWith("Terrain_", StringComparison.Ordinal));
        MeshFilter groundFilter = ground.GetComponent<MeshFilter>();
        Mesh terrain = groundFilter.sharedMesh;
        if (!terrain.HasVertexAttribute(VertexAttribute.Color) || !ground.sharedMaterials.Any(m => m.shader.name == "Shanhai/TerrainSplat"))
            throw new InvalidDataException("Terrain RGB vertex weights or weight shader are missing.");
        terrain = PreserveLinearWeights(terrain);
        groundFilter.sharedMesh = terrain;
        var reduced = new Dictionary<string, Mesh>();
        foreach (var renderer in renderers)
        {
            string species = Species.FirstOrDefault(s => renderer.name.StartsWith(s + "_", StringComparison.Ordinal));
            if (species == null) continue;
            Mesh sourceMesh = renderer.GetComponent<MeshFilter>().sharedMesh;
            string proxyKey = species == "CliffFern" && renderer.sharedMaterials.Any(mat => mat && mat.name == "Fern_0")
                ? "CliffFern_Forma" : species;
            if (!reduced.TryGetValue(proxyKey, out var low))
            {
                low = VegetationProxy(proxyKey, sourceMesh.bounds, renderer.transform.InverseTransformDirection(Vector3.up));
                reduced.Add(proxyKey, low);
            }
            var child = new GameObject("Far_" + species);
            child.transform.SetParent(renderer.transform, false);
            child.AddComponent<MeshFilter>().sharedMesh = low;
            var lodRenderer = child.AddComponent<MeshRenderer>();
            lodRenderer.sharedMaterial = FarMaterial(species);
            lodRenderer.shadowCastingMode = ShadowCastingMode.Off;
            lodRenderer.receiveShadows = false;
            var group = renderer.gameObject.AddComponent<LODGroup>();
            group.fadeMode = LODFadeMode.CrossFade;
            group.SetLODs(new[] {
                new LOD(species.Contains("Pine") ? .045f : .038f, new Renderer[] { renderer }) { fadeTransitionWidth = .20f },
                new LOD(species.Contains("Pine") ? .005f : .0075f, new Renderer[] { lodRenderer }) { fadeTransitionWidth = .20f }
            });
            group.RecalculateBounds();
        }
        AddTerrainLods(ground, terrain);
        InstallSpecimens(environment, renderers);
        Debug.Log($"LANDSCAPE_RENDERING weights={terrain.GetVertexAttributeDimension(VertexAttribute.Color)} " +
            $"vegetationLODs={environment.GetComponentsInChildren<LODGroup>().Length - 1} sharedFarMeshes={reduced.Count} colorSpace={PlayerSettings.colorSpace}");
    }

    private static Texture2D WaterMap(string name)
    {
        string path = "Assets/Art/Textures/Landscape/" + name + ".png";
        var importer = AssetImporter.GetAtPath(path) as TextureImporter;
        if (!importer) throw new IOException("Missing water normal: " + path);
        if (importer.textureType != TextureImporterType.NormalMap)
        {
            importer.textureType = TextureImporterType.NormalMap;
            importer.wrapMode = TextureWrapMode.Repeat;
            importer.SaveAndReimport();
        }
        return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
    }

    private static void BindMap(Material material, string property, string path)
    {
        if (!material.HasProperty(property)) return;
        var texture = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        if (!texture) return;
        material.SetTexture(property, texture);
        if (property == "_RoughnessMap") material.SetFloat("_HasRoughnessMap", 1);
    }

    private static Mesh PreserveLinearWeights(Mesh imported)
    {
        Color[] values = imported.colors;
        if (values.Length != imported.vertexCount)
            throw new InvalidDataException("The vertex weights are incomplete.");
        float rawError = 0, convertedError = 0;
        foreach (Color value in values)
        {
            Color linear = value.linear;
            rawError += Mathf.Abs(value.r + value.g + value.b - 1);
            convertedError += Mathf.Abs(linear.r + linear.g + linear.b - 1);
        }
        bool convert = convertedError < rawError * .5f;
        if (!convert && rawError / values.Length < .002f) return imported;
        for (int i = 0; i < values.Length; i++)
        {
            Color raw = convert ? values[i].linear : values[i];
            float sum = raw.r + raw.g + raw.b;
            if (sum <= .0001f) throw new InvalidDataException("An empty terrain weight was imported.");
            values[i] = new Color(raw.r / sum, raw.g / sum, raw.b / sum, 1);
        }
        const string path = Generated + "/Terrain_LinearWeights.asset";
        Mesh output = AssetDatabase.LoadAssetAtPath<Mesh>(path);
        Mesh copy = UnityEngine.Object.Instantiate(imported);
        copy.name = "Terrain_LinearWeights";
        copy.colors = values;
        if (output)
        {
            EditorUtility.CopySerialized(copy, output);
            UnityEngine.Object.DestroyImmediate(copy);
            EditorUtility.SetDirty(output);
        }
        else { output = copy; AssetDatabase.CreateAsset(output, path); }
        Debug.Log($"TERRAIN_WEIGHTS sRGBdecoded={convert} before={rawError / values.Length:F5} decoded={convertedError / values.Length:F5}");
        return output;
    }

    private static Material FarMaterial(string species)
    {
        string path = Generated + "/Far_" + species + ".mat";
        var material = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (!material)
        {
            material = new Material(Shader.Find("Shanhai/FoliageCutout"));
            AssetDatabase.CreateAsset(material, path);
        }
        material.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Art/Textures/Landscape/LOD_" + species + ".png");
        if (!material.mainTexture) throw new InvalidDataException("Missing billboard texture for " + species);
        material.SetFloat("_Cutoff", .30f);
        material.SetFloat("_Mineral", 1f);
        material.SetFloat("_GoldRim", .25f);
        material.color = Color.white;
        material.enableInstancing = true;
        EditorUtility.SetDirty(material);
        return material;
    }

    private static Mesh VegetationProxy(string species, Bounds bounds, Vector3 worldUpInMesh)
    {
        string path = Generated + "/Far_" + species + ".asset";
        var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(path);
        if (!mesh) { mesh = new Mesh(); AssetDatabase.CreateAsset(mesh, path); }
        mesh.Clear();
        mesh.name = "Far_" + species;
        var positions = new List<Vector3>();
        var uvs = new List<Vector2>();
        var faces = new List<int>();
        Vector3 up = worldUpInMesh.normalized;
        Vector3 side = Vector3.Cross(up, Mathf.Abs(up.x) < .7f ? Vector3.right : Vector3.forward).normalized;
        Vector3 forward = Vector3.Cross(up,side).normalized;
        float extent = Mathf.Abs(up.x)*bounds.extents.x + Mathf.Abs(up.y)*bounds.extents.y + Mathf.Abs(up.z)*bounds.extents.z;
        float radius = Mathf.Max(
            Mathf.Abs(side.x)*bounds.extents.x + Mathf.Abs(side.y)*bounds.extents.y + Mathf.Abs(side.z)*bounds.extents.z,
            Mathf.Abs(forward.x)*bounds.extents.x + Mathf.Abs(forward.y)*bounds.extents.y + Mathf.Abs(forward.z)*bounds.extents.z);
        Vector3 origin = bounds.center - up * extent;
        for (int panel = 0; panel < 3; panel++)
        {
            float angle = panel * Mathf.PI / 3;
            Vector3 edge = (Mathf.Cos(angle)*side + Mathf.Sin(angle)*forward) * radius;
            Vector3 top = up * (2 * extent);
            int i = positions.Count;
            positions.AddRange(new[] { origin-edge, origin+edge, origin+edge+top, origin-edge+top });
            uvs.AddRange(new[] { Vector2.zero, Vector2.right, Vector2.one, Vector2.up });
            faces.AddRange(new[] {i,i+2,i+1, i,i+3,i+2});
        }
        mesh.SetVertices(positions);
        mesh.SetUVs(0, uvs);
        mesh.SetTriangles(faces, 0);
        mesh.RecalculateNormals();
        mesh.RecalculateTangents();
        mesh.RecalculateBounds();
        EditorUtility.SetDirty(mesh);
        return mesh;
    }

    private static void AddTerrainLods(MeshRenderer ground, Mesh terrain)
    {
        Color[] colors = terrain.colors;
        Vector3[] vertices = terrain.vertices;
        Vector3[] normals = terrain.normals;
        Vector2[] uvs = terrain.uv;
        var xs = vertices.Select(v => Mathf.RoundToInt(v.x * 100)).Distinct().OrderBy(x => x).ToList();
        var zs = vertices.Select(v => Mathf.RoundToInt(v.z * 100)).Distinct().OrderBy(z => z).ToList();
        if (xs.Count != 129 || zs.Count != 129)
        {
            // Some FBX imports keep Z as mesh-space up; sorted XY forms the same square grid.
            var ys = vertices.Select(v => Mathf.RoundToInt(v.y * 100)).Distinct().OrderBy(y => y).ToList();
            if (xs.Count == 129 && ys.Count == 129)
            {
                zs = ys;
                CreateTerrainLods(ground, terrain, vertices, normals, colors, uvs, xs, zs, false);
                return;
            }
            throw new InvalidDataException($"Terrain grid has unexpected dimensions {xs.Count} x {zs.Count}.");
        }
        CreateTerrainLods(ground, terrain, vertices, normals, colors, uvs, xs, zs, true);
    }

    private static void CreateTerrainLods(MeshRenderer ground, Mesh original, Vector3[] vertices, Vector3[] normals,
        Color[] colors, Vector2[] uvs, List<int> xs, List<int> zs, bool useZ)
    {
        var lookup = new Dictionary<Vector2Int,int>();
        for (int i = 0; i < vertices.Length; i++)
            lookup[new Vector2Int(Mathf.RoundToInt(vertices[i].x * 100), Mathf.RoundToInt((useZ ? vertices[i].z : vertices[i].y) * 100))] = i;
        var levels = new List<LOD> { new LOD(.72f, new Renderer[] {ground}) { fadeTransitionWidth = .12f } };
        foreach (int step in new[] {2, 4})
        {
            int count = 128 / step + 1;
            var v = new List<Vector3>(); var n = new List<Vector3>();
            var uv = new List<Vector2>(); var c = new List<Color>();
            var faces = new List<int>();
            for (int j = 0; j < count; j++)
                for (int i = 0; i < count; i++)
                {
                    int index = lookup[new Vector2Int(xs[i * step], zs[j * step])];
                    v.Add(vertices[index]); n.Add(normals[index]); c.Add(colors[index]); uv.Add(uvs[index]);
                    if (i == 0 || j == 0) continue;
                    int b = j * count + i, a = b - count - 1;
                    bool positive = Vector3.Dot(Vector3.Cross(v[a + 1] - v[a], v[b] - v[a]), n[a]) >= 0;
                    faces.AddRange(positive ? new[] { a, a+1, b, a, b, b-1 } : new[] { a, b, a+1, a, b-1, b });
                }
            string path = Generated + "/Terrain_LOD" + step + ".asset";
            var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(path);
            if (!mesh) { mesh = new Mesh(); AssetDatabase.CreateAsset(mesh, path); }
            mesh.Clear(); mesh.name = "Terrain_LOD" + step;
            mesh.SetVertices(v); mesh.SetNormals(n); mesh.SetColors(c); mesh.SetUVs(0,uv);
            mesh.SetTriangles(faces,0); mesh.RecalculateTangents(); mesh.RecalculateBounds(); EditorUtility.SetDirty(mesh);
            var child = new GameObject(mesh.name);
            child.transform.SetParent(ground.transform, false); child.AddComponent<MeshFilter>().sharedMesh = mesh;
            var renderer = child.AddComponent<MeshRenderer>(); renderer.sharedMaterials = ground.sharedMaterials;
            levels.Add(new LOD(step == 2 ? .27f : .001f, new Renderer[] {renderer}) { fadeTransitionWidth = .12f });
        }
        var group = ground.gameObject.AddComponent<LODGroup>();
        group.fadeMode = LODFadeMode.CrossFade;
        group.SetLODs(levels.ToArray()); group.RecalculateBounds();
    }

    private static void InstallSpecimens(GameObject environment, MeshRenderer[] renderers)
    {
        var route = environment.GetComponentsInChildren<Transform>()
            .Where(t => t.name.StartsWith("RoutePoint_", StringComparison.Ordinal)).OrderBy(t => t.name).ToArray();
        if (route.Length < 6) throw new InvalidDataException("Six field stations are required.");
        string[] titles = { "叠枝云松", "山地松林", "岸边银灌", "溪洲草带", "石隙蕨叶", "攀岩藤本" };
        string[] notes = {
            "观察枝盘的轮廓。松枝伸向开阔处，层层针叶在日光下投出不同密度的阴影。",
            "观察树冠与树干的比例。坡地上较矮的树形与河岸高松构成不同的林冠层次。",
            "灌木的多个木质枝条从近地面处分开，连续枝叶为岸边提供低矮的覆盖层。",
            "沿溪浅滩生长的草本植株形成窄叶丛。细长叶片与较高的木本灌木容易区分。",
            "在湿润的石隙附近观察分裂状叶片。游戏中的羽状轮廓表现了蕨类常见的叶形。",
            "细长茎绕过岩石向上伸展，叶片从茎的两侧伸出，展示藤本与灌木不同的生长姿态。"
        };
        Transform rockRenderer = renderers.First(r => r.name.StartsWith("Rocks_12Forms", StringComparison.Ordinal)).transform;
        for (int i = 0; i < Species.Length; i++)
        {
            Transform station = route[i % route.Length];
            var selected = i == 4 ? renderers.Single(r => r.name == "CliffFern_056") : renderers.Where(r => r.name.StartsWith(Species[i] + "_", StringComparison.Ordinal))
                .OrderBy(r => (r.bounds.center - station.position).sqrMagnitude).First();
            BindSpecimen(selected.gameObject, selected.GetComponent<MeshFilter>().sharedMesh, i, titles[i], notes[i]);
        }
        // Individual rocks are merged for rendering. A scoped click volume can bind
        // a visible rock body without making the whole riverbank one interactive object.
        Mesh rockMesh = rockRenderer.GetComponent<MeshFilter>().sharedMesh;
        Vector3[] rockPositions = rockMesh.vertices;
        Vector3[] stations = { route[0].position, route[3].position };
        for (int k = 0; k < stations.Length; k++)
        {
            Vector3 target = stations[k];
            Vector3 best = rockPositions.OrderBy(v => (rockRenderer.TransformPoint(v)-target).sqrMagnitude).First();
            Vector3 center = rockRenderer.TransformPoint(best);
            var spot = new GameObject("FieldRock_" + k);
            spot.transform.SetParent(environment.transform, false);
            spot.transform.position = center;
            spot.layer = 8;
            var collider = spot.AddComponent<SphereCollider>(); collider.radius = .72f; collider.isTrigger = true;
            var card = spot.AddComponent<FieldMarker>(); card.point = -1;
            card.title = k == 0 ? "河岸砾石" : "风化岩面";
            card.body = k == 0 ? "溪水搬运砾石，反复碰撞与磨蚀会逐渐钝化岩块棱角。观察水边较圆的石体。" :
                "裸露岩面可见不同方向的棱线和裂隙。沿节理的剥落、表层风化和湿度差异使岩面形成明暗变化。";
        }
        Debug.Log("ECOLOGY_SPECIMENS plants=6 rocks=2");
    }

    private static void BindSpecimen(GameObject obj, Mesh mesh, int station, string title, string body)
    {
        obj.layer = 8;
        if (obj.name.StartsWith("RibbonGrass_", StringComparison.Ordinal))
        {
            var cluster = obj.AddComponent<BoxCollider>();
            cluster.center = mesh.bounds.center;
            cluster.size = mesh.bounds.size * 1.15f + Vector3.one * .12f;
            cluster.isTrigger = true;
        }
        else
        {
            var target = obj.AddComponent<BoxCollider>();
            target.center = mesh.bounds.center;
            target.size = mesh.bounds.size;
            target.isTrigger = true;
        }
        var card = obj.AddComponent<FieldMarker>();
        card.point = -1; card.title = title; card.body = body;
    }
}

