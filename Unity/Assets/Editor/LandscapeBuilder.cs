using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.XR.Management;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features.Interactions;

public static class LandscapeBuilder
{
    private const string Generated = "Assets/Generated";
    private const string ScenePath = "Assets/Scenes/Shanhai.unity";
    private const string Art = "Assets/Art/";
    [Serializable] private sealed class Palette { public Entry[] materials; }
    [Serializable] private sealed class Entry
    {
        public string name, albedo, normal, shader;
        public Color color = Color.white;
        public float metallic, roughness = 0.7f, emission;
        public float cutoff = 0.5f;
        public TextureBinding[] extra;
    }
    [Serializable] private sealed class TextureBinding { public string slot, texture; }
    private const string xrLoaderType = "UnityEngine.XR.OpenXR.OpenXRLoader";

    [InitializeOnLoadMethod]
    private static void ScheduleFirstScene()
    {
        if (!Application.isBatchMode && !File.Exists(ScenePath))
            EditorApplication.delayCall += AssembleOnFirstOpen;
    }

    private static void AssembleOnFirstOpen()
    {
        if (File.Exists(ScenePath) || EditorApplication.isPlayingOrWillChangePlaymode ||
            SessionState.GetBool("Shanhai.FirstSceneAttempted", false)) return;
        if (EditorApplication.isCompiling || EditorApplication.isUpdating)
        {
            EditorApplication.delayCall += AssembleOnFirstOpen;
            return;
        }
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(Art + "Environment.fbx")) return;
        var current = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
        if (current.isDirty || !string.IsNullOrEmpty(current.path)) return;
        SessionState.SetBool("Shanhai.FirstSceneAttempted", true);
        AssembleScene();
    }

    public static void VerifyScripts()
    {
        Directory.CreateDirectory(Generated);
        AssetDatabase.Refresh();
        ConfigureXR();
        Debug.Log("SHANHAI_SCRIPTS_READY");
    }

    [MenuItem("Shanhai/Assemble scene")]
    public static void AssembleScene()
    {
        AssetDatabase.Refresh();
        Directory.CreateDirectory(Generated);
        AssetDatabase.Refresh();
        LandscapeRendering.ConfigureProject();
        PlayerSettings.defaultScreenWidth = 1920;
        PlayerSettings.defaultScreenHeight = 1080;
        PlayerSettings.runInBackground = true;
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Standalone, ScriptingImplementation.Mono2x);
        ConfigureXR();

        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        var routeText = Required<TextAsset>(Art + "Route.json");
        var route = JsonUtility.FromJson<LandscapeRoute>(routeText.text);
        if (route.points == null || route.points.Length < 6)
            throw new InvalidDataException("Route needs six viewpoints.");
        route.flight ??= System.Array.Empty<Vector3>();
        var palette = JsonUtility.FromJson<Palette>(Required<TextAsset>(Art + "MaterialPalette.json").text);
        ApplyManifest(route);
        var library = palette.materials.ToDictionary(entry => entry.name, MakeMaterial, StringComparer.OrdinalIgnoreCase);
        GameObject environment = Import(Art + "Environment.fbx", library);
        LandscapeRendering.PrepareEnvironment(environment);
        LandscapeSolids.Install(environment);
        if (!environment.GetComponentInChildren<MeshCollider>())
            throw new InvalidDataException("No ground mesh identified.");
        var markers = environment.GetComponentsInChildren<Transform>(true);
        bool startsAtFirstPoint = (route.points[0].position - route.playerStart).sqrMagnitude < 0.25f;
        ResolveCoordinateAxes(route, markers);
        for (int i = 0; i < route.points.Length; i++)
        {
            Transform anchor = markers.FirstOrDefault(t => t.name == $"RoutePoint_{i:00}");
            if (anchor)
            {
                Vector3 discrepancy = anchor.position - route.points[i].position;
                Debug.Log($"ROUTE_ANCHOR {i} imported={anchor.position} authored={route.points[i].position} delta={discrepancy.magnitude}");
                route.points[i].position = anchor.position;
            }
        }
        if (startsAtFirstPoint)
            route.playerStart = route.points[0].position;
        for (int i = 0; i < route.flight.Length; i++)
        {
            Transform anchor = markers.FirstOrDefault(t => t.name == $"FlyPoint_{i:00}");
            if (anchor)
                route.flight[i] = anchor.position;
        }

        var flight = new GameObject("Mechanical Nautilus").AddComponent<NautilusFlight>();
        GameObject ship = Import(Art + "Nautilus.fbx", library);
        ship.transform.SetParent(flight.transform, false);
        flight.model = ship.transform;
        flight.signalAsset = Required<TextAsset>("Assets/Resources/NautilusSignal.json");
        flight.path = route.flight;
        flight.speed = Enumerable.Range(0, route.flight.Length).Sum(i => Vector3.Distance(route.flight[i], route.flight[(i + 1) % route.flight.Length])) / 76f;
        flight.transform.position = route.flight.Length > 0 ? route.flight[0] : route.exhibit;
        flight.transform.rotation = Quaternion.Euler(0, route.exhibitYaw, 0);
        flight.transform.localScale = Vector3.one * route.exhibitScale;
        Transform neural = ship.GetComponentsInChildren<Transform>().FirstOrDefault(t => t.name == "NeuralCloudAnchor");
        if (neural)
        {
            var cloud = neural.gameObject.AddComponent<NeuralThreads>();
            cloud.flight = flight;
            cloud.fibers = Required<TextAsset>("Assets/Resources/NeuralEdges.json");
            cloud.ink = BasicMaterial("NeuralInk", Shader.Find("Sprites/Default"), Color.white);
        }

        PelicanRoute rider = CreateCourier(route, markers, library);

        var sun = new GameObject("Sunlight").AddComponent<Light>();
        sun.type = LightType.Directional;
        sun.shadows = LightShadows.Soft;
        sun.shadowBias = 0.035f;
        sun.shadowNormalBias = 0.22f;
        sun.shadowStrength = 0.85f;
        sun.color = new Color32(255, 226, 178, 255);
        sun.intensity = 1.5f;
        QualitySettings.shadowResolution = ShadowResolution.VeryHigh;
        QualitySettings.shadowDistance = 120f;
        QualitySettings.vSyncCount = 0;
        QualitySettings.shadowCascades = 4;
        QualitySettings.shadowCascade4Split = new Vector3(0.08f, 0.23f, 0.50f);
        QualitySettings.antiAliasing = 4;
        QualitySettings.anisotropicFiltering = AnisotropicFiltering.ForceEnable;
        sun.transform.rotation = Quaternion.Euler(13, -55, 0);
        RenderSettings.sun = sun;
        RenderSettings.ambientMode = AmbientMode.Trilight;
        var player = new GameObject("Visitor");
        player.layer = 2;
        var controller = player.AddComponent<CharacterController>();
        controller.radius = 0.32f;
        controller.height = 1.78f;
        controller.center = Vector3.up * 0.90f;
        controller.stepOffset = 0.38f;
        controller.slopeLimit = 52;
        var camera = new GameObject("Eyes").AddComponent<Camera>();
        camera.transform.SetParent(player.transform, false);
        camera.tag = "MainCamera";
        camera.nearClipPlane = 0.05f;
        camera.farClipPlane = 1200;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.allowHDR = true;
        camera.fieldOfView = 64;
        LandscapeRendering.ConfigureSky(camera);
        LandscapeRendering.ConfigurePost(camera);
        var water = environment.GetComponentsInChildren<MeshRenderer>().Single(r => r.name == "Water_JadeRiver");
        water.gameObject.layer = 9;
        water.gameObject.AddComponent<RiverReflection>().viewer = camera;
        camera.gameObject.AddComponent<AudioListener>();
        var tour = player.AddComponent<LandscapeTour>();
        tour.route = route;
        tour.view = camera;
        tour.sunlight = sun;
        tour.nautilus = flight;
        tour.courier = rider;
        tour.atmosphere = LandscapeRendering.ConfigureAtmosphere(camera);
        tour.rain = Rain(camera.transform);
        tour.ambience = player.AddComponent<AudioSource>();
        player.AddComponent<MountainWind>().output = tour.ambience;
        player.AddComponent<TourDemo>().tour = tour;
        player.AddComponent<HeadsetWalk>().tour = tour;
        var markerMat = BasicMaterial("FieldMarker", Shader.Find("Shanhai/LandscapeSurface"), new Color32(79, 168, 155, 255));
        markerMat.SetFloat("_Metallic", 0.45f);
        markerMat.SetFloat("_Glossiness", 0.62f);
        markerMat.EnableKeyword("_EMISSION");
        markerMat.SetColor("_EmissionColor", new Color(.11f, .64f, .51f));
        Physics.SyncTransforms();
        foreach (var idx in Enumerable.Range(0, route.points.Length))
        {
            var point = route.points[idx];
            var marker = new GameObject();
            marker.name = $"Survey marker {idx + 1}";
            marker.layer = 8;
            Vector3 offset = Quaternion.Euler(0, point.yaw, 0) * new Vector3(0.06f, 0, 1.7f);
            Vector3 basePoint = point.position + offset;
            if (Physics.Raycast(basePoint + Vector3.up * 2.5f, Vector3.down, out var ground, 6f, 1, QueryTriggerInteraction.Ignore))
                basePoint.y = ground.point.y;
            marker.transform.position = basePoint;
            marker.transform.rotation = Quaternion.Euler(0, point.yaw, 0);
            var hitArea = marker.AddComponent<BoxCollider>();
            hitArea.center = Vector3.up * 1.35f;
            hitArea.size = new Vector3(0.75f, 1.3f, 0.7f);
            hitArea.isTrigger = true;
            marker.AddComponent<FieldMarker>().point = idx;
            LandscapeSolids.BuildBeacon(marker.transform, library["BurnishedBronze"], library["WeatheredLedge"], markerMat);
        }
        CheckMeshBudget(scene);
        Directory.CreateDirectory(Path.GetDirectoryName(ScenePath));
        if (!EditorSceneManager.SaveScene(scene, ScenePath))
            throw new IOException("Cannot save " + ScenePath);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        AssetDatabase.SaveAssets();
        Debug.Log("SHANHAI_SCENE_READY " + ScenePath);
    }

    private static void CheckMeshBudget(UnityEngine.SceneManagement.Scene scene)
    {
        long meshes = 0, farLods = 0;
        var far = new HashSet<Renderer>(scene.GetRootGameObjects()
            .SelectMany(root => root.GetComponentsInChildren<LODGroup>(true))
            .SelectMany(group => group.GetLODs().Skip(1)).SelectMany(level => level.renderers));
        foreach (var renderer in scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<Renderer>(true)))
        {
            var filter = renderer.GetComponent<MeshFilter>();
            Mesh mesh = renderer is SkinnedMeshRenderer skin ? skin.sharedMesh : filter ? filter.sharedMesh : null;
            if (!mesh) continue;
            long count = 0;
            for (int i = 0; i < mesh.subMeshCount; i++)
                if (mesh.GetTopology(i) == MeshTopology.Triangles) count += mesh.GetIndexCount(i) / 3;
            meshes += count;
            if (far.Contains(renderer)) farLods += count;
        }
        var rain = scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<ParticleSystem>(true))
            .Sum(particles => particles.main.maxParticles * 2);
        Debug.Log($"SCENE_BUDGET lod0={meshes-farLods} extraLods={farLods} particleCap={rain} upper={meshes+rain}");
        if (meshes + rain > 500000) throw new InvalidDataException("Scene triangle budget exceeded.");
    }

    [MenuItem("Shanhai/Assemble scene and build Windows")]
    public static void BuildWindows()
    {
        AssembleScene();
        var output = Environment.GetEnvironmentVariable("SHANHAI_BUILD_OUTPUT");
        var buildDir = Path.GetFullPath(output ?? Path.Combine(Application.dataPath, "../../Build"));
        Directory.CreateDirectory(buildDir);
        BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
        {
            scenes = new[] { ScenePath }, target = BuildTarget.StandaloneWindows64,
            locationPathName = Path.Combine(buildDir, "ShanhaiEchoes.exe"), options = BuildOptions.None
        });
        Debug.Log($"SHANHAI_BUILD {report.summary.result} bytes={report.summary.totalSize} errors={report.summary.totalErrors} warnings={report.summary.totalWarnings}");
        if (report.summary.result != BuildResult.Succeeded)
            throw new Exception("Windows BuildPipeline failed.");
        // XR is initialized explicitly by HeadsetWalk for --vr. Native pre-init
        // otherwise probes the system runtime before D3D11, even for desktop sessions.
        string bootConfig = Path.Combine(buildDir, "ShanhaiEchoes_Data", "boot.config");
        string[] bootLines = File.ReadAllLines(bootConfig);
        File.WriteAllLines(bootConfig, bootLines.Where(line =>
            !line.StartsWith("xrsdk-pre-init-library=", StringComparison.Ordinal)));
    }

    private static void ResolveCoordinateAxes(LandscapeRoute route, Transform[] markers)
    {
        var anchors = new List<(Vector3 authored, Vector3 imported)>();
        for (int i = 0; i < route.points.Length; i++)
        {
            Transform marker = markers.FirstOrDefault(t => t.name == $"RoutePoint_{i:00}");
            if (marker) anchors.Add((route.points[i].position, marker.position));
        }
        if (anchors.Count < 2) return;
        float[] signs = {1, -1};
        float best = float.MaxValue, sx = 1, sz = 1;
        foreach (float x in signs)
            foreach (float z in signs)
            {
                float sum = anchors.Sum(p => (Vector3.Scale(p.authored, new Vector3(x, 1, z)) - p.imported).sqrMagnitude);
                if (sum < best) { best = sum; sx = x; sz = z; }
            }
        Debug.Log($"LANDSCAPE_AXES x={sx} z={sz} anchorRms={Mathf.Sqrt(best / anchors.Count):F4}");
        if (sx == 1 && sz == 1) return;
        Vector3 Map(Vector3 point) => Vector3.Scale(point, new Vector3(sx, 1, sz));
        float Yaw(float angle) => Quaternion.LookRotation(Map(Quaternion.Euler(0, angle, 0) * Vector3.forward)).eulerAngles.y;
        route.playerStart = Map(route.playerStart);
        route.playerYaw = Yaw(route.playerYaw);
        route.overlook = Map(route.overlook);
        route.overlookYaw = Yaw(route.overlookYaw);
        route.exhibit = Map(route.exhibit);
        route.exhibitYaw = Yaw(route.exhibitYaw);
        foreach (var point in route.points) { point.position = Map(point.position); point.yaw = Yaw(point.yaw); }
        foreach (var points in new[] { route.flight, route.tour, route.bikeRoute })
            if (points != null)
                for (int i = 0; i < points.Length; i++) points[i] = Map(points[i]);
    }

    private static PelicanRoute CreateCourier(LandscapeRoute route, Transform[] markers, IDictionary<string, Material> library)
    {
        const string assetPath = Art + "PelicanExpress.fbx";
        var rider = new GameObject("Pelican Express boardwalk courier").AddComponent<PelicanRoute>();
        var instance = Import(assetPath, library);
        instance.transform.SetParent(rider.transform, false);
        var parts = instance.GetComponentsInChildren<Transform>();
        var front = parts.First(p => p.name == "Wheel_Front");
        var rear = parts.First(p => p.name == "Wheel_Rear");
        float yaw = Vector3.SignedAngle(front.position - rear.position, Vector3.forward, Vector3.up);
        instance.transform.RotateAround(instance.transform.position, Vector3.up, yaw);
        var clip = AssetDatabase.LoadAllAssetsAtPath(assetPath).OfType<AnimationClip>()
            .Where(c => !c.name.StartsWith("__preview__")).OrderByDescending(c => c.length).FirstOrDefault();
        if (!clip || clip.length < 1) throw new InvalidDataException("Pelican courier FBX animation missing.");
        if (route.bikeRoute == null || route.bikeRoute.Length < 2)
            throw new InvalidDataException("Missing courier bike route.");
        var animation = instance.GetComponent<Animation>() ?? instance.AddComponent<Animation>();
        rider.clip = clip;
        rider.player = animation;
        rider.points = route.bikeRoute;
        for (int i = 0; i < rider.points.Length; i++)
        {
            var marker = markers.FirstOrDefault(t => t.name == $"BikePoint_{i:00}");
            if (marker) rider.points[i] = marker.position;
        }
        rider.transform.position = rider.points[0];
        Debug.Log($"PELICAN_IMPORT clipSeconds={clip.length:F3}, anchors={rider.points.Length}, headingCorrection={yaw:F2}");
        return rider;
    }

    private static void ApplyManifest(LandscapeRoute route)
    {
        var asset = AssetDatabase.LoadAssetAtPath<TextAsset>(Art + "landscape_manifest.json");
        if (!asset) return;
        var manifest = JsonUtility.FromJson<Manifest>(asset.text);
        if (manifest.overlook?.position?.Length == 3)
        {
            route.overlook = Vector(manifest.overlook.position);
            route.overlookYaw = manifest.overlook.yaw;
            route.overlookPitch = manifest.overlook.pitch;
            route.fixedOverlook = true;
        }
        if (manifest.nautilusAnchor?.position?.Length == 3)
        {
            route.exhibit = Vector(manifest.nautilusAnchor.position);
            route.exhibitYaw = manifest.nautilusAnchor.yaw;
            route.exhibitScale = Mathf.Max(0.1f, manifest.nautilusAnchor.scale);
        }
    }

    [Serializable] private sealed class Manifest
    {
        public Pose overlook, nautilusAnchor;
    }
    [Serializable] private sealed class Pose
    {
        public float[] position;
        public float yaw, pitch, scale = 1;
    }
    private static Vector3 Vector(float[] p) => new Vector3(p[0], p[1], p[2]);

    private static T Required<T>(string path) where T : UnityEngine.Object
    {
        T item = AssetDatabase.LoadAssetAtPath<T>(path);
        if (!item) throw new FileNotFoundException("Required asset missing: " + path);
        return item;
    }

    private static GameObject Import(string path, IDictionary<string, Material> library)
    {
        var source = Required<GameObject>(path);
        var instance = (GameObject)PrefabUtility.InstantiatePrefab(source);
        PrefabUtility.UnpackPrefabInstance(instance, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);
        foreach (var renderer in instance.GetComponentsInChildren<Renderer>())
        {
            var materials = renderer.sharedMaterials;
            for (int i = 0; i < materials.Length; i++)
            {
                if (!materials[i]) continue;
                string key = materials[i].name;
                if (library.TryGetValue(key, out Material selected)) materials[i] = selected;
                else if (renderer.name.StartsWith("MachRing_", StringComparison.Ordinal))
                {
                    Color tint = key.StartsWith("Mach_HotLip", StringComparison.OrdinalIgnoreCase)
                        ? new Color(.70f, .92f, 1f) : new Color(.16f, .66f, 1f);
                    selected = BasicMaterial(key, Shader.Find("Standard"), tint);
                    selected.EnableKeyword("_EMISSION");
                    selected.SetColor("_EmissionColor", tint * 2.6f);
                    selected.enableInstancing = true;
                    materials[i] = selected;
                }
                else if (key.StartsWith("Neural_", StringComparison.OrdinalIgnoreCase))
                {
                    selected = BasicMaterial(key, Shader.Find("Standard"), materials[i].color);
                    selected.EnableKeyword("_EMISSION");
                    selected.SetColor("_EmissionColor", selected.color * 0.65f);
                    selected.enableInstancing = true;
                    materials[i] = selected;
                }
            }
            renderer.sharedMaterials = materials;
        }
        return instance;
    }

    private static Material MakeMaterial(Entry entry)
    {
        string shaderName = string.IsNullOrEmpty(entry.shader) ? "Standard" : entry.shader;
        var shader = Shader.Find(shaderName);
        if (!shader) throw new InvalidDataException($"Material shader not found: {entry.name} uses {shaderName}");
        var material = BasicMaterial(entry.name, shader, entry.color);
        material.SetFloat("_Metallic", entry.metallic);
        material.SetFloat("_Glossiness", 1 - entry.roughness);
        if (material.HasProperty("_Cutoff")) material.SetFloat("_Cutoff", entry.cutoff);
        if (!string.IsNullOrEmpty(entry.albedo))
            material.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(entry.albedo);
        if (!string.IsNullOrEmpty(entry.normal))
        {
            var texture = AssetDatabase.LoadAssetAtPath<Texture2D>(entry.normal);
            if (texture) { material.SetTexture("_BumpMap", texture); material.EnableKeyword("_NORMALMAP"); }
        }
        if (entry.emission > 0)
        {
            material.EnableKeyword("_EMISSION");
            material.SetColor("_EmissionColor", entry.color * entry.emission);
        }
        foreach (var slot in entry.extra ?? Array.Empty<TextureBinding>())
        {
            Texture texture = AssetDatabase.LoadAssetAtPath<Texture2D>(slot.texture);
            if (texture && material.HasProperty(slot.slot)) material.SetTexture(slot.slot, texture);
        }
        material.DisableKeyword("_ALPHABLEND_ON");
        material.renderQueue = -1;
        if (entry.color.a < 0.99f && shaderName == "Standard")
        {
            material.SetFloat("_Mode", 2);
            material.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
            material.SetInt("_DstBlend", (int)BlendMode.OneMinusSrcAlpha);
            material.SetInt("_ZWrite", 0);
            material.EnableKeyword("_ALPHABLEND_ON");
            material.renderQueue = 3000;
        }
        material.enableInstancing = true;
        EditorUtility.SetDirty(material);
        return material;
    }

    private static Material BasicMaterial(string name, Shader shader, Color color)
    {
        string path = $"{Generated}/{name.Replace('/', '_')}.mat";
        Material mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (!mat)
        {
            mat = new Material(shader);
            AssetDatabase.CreateAsset(mat, path);
        }
        mat.shader = shader;
        mat.color = color;
        EditorUtility.SetDirty(mat);
        return mat;
    }

    private static ParticleSystem Rain(Transform camera)
    {
        var particles = new GameObject("Fine valley rain").AddComponent<ParticleSystem>();
        particles.transform.SetParent(camera, false);
        particles.transform.localPosition = new Vector3(0, 4.3f, 5);
        particles.transform.localRotation = Quaternion.Euler(90, 0, 0);
        particles.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        var main = particles.main;
        main.playOnAwake = false;
        main.startLifetime = 0.95f;
        main.startSpeed = 9.5f;
        main.startSize = 0.022f;
        main.startColor = new Color(0.7f, 0.83f, 0.91f, 0.52f);
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = 384;
        var emission = particles.emission;
        emission.rateOverTime = 310;
        var shape = particles.shape;
        shape.shapeType = ParticleSystemShapeType.Box;
        shape.scale = new Vector3(12, 10, 0.3f);
        var renderer = particles.GetComponent<ParticleSystemRenderer>();
        renderer.renderMode = ParticleSystemRenderMode.Stretch;
        renderer.lengthScale = 2.0f;
        renderer.velocityScale = 0.035f;
        renderer.sharedMaterial = BasicMaterial("Rain", Shader.Find("Sprites/Default"), Color.white);
        return particles;
    }

    private static void ConfigureXR()
    {
        const BuildTargetGroup target = BuildTargetGroup.Standalone;
        var settingsType = AppDomain.CurrentDomain.GetAssemblies()
            .Select(assembly => assembly.GetType("UnityEditor.XR.OpenXR.OpenXRPackageSettings"))
            .FirstOrDefault(type => type != null);
        settingsType?.GetMethod("GetOrCreateInstance", BindingFlags.Public | BindingFlags.Static)?.Invoke(null, null);
        if (!EditorBuildSettings.TryGetConfigObject(XRGeneralSettings.k_SettingsKey, out XRGeneralSettingsPerBuildTarget perTarget))
        {
            perTarget = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
            AssetDatabase.CreateAsset(perTarget, Generated + "/XRWindows.asset");
            EditorBuildSettings.AddConfigObject(XRGeneralSettings.k_SettingsKey, perTarget, true);
        }
        if (!perTarget.HasManagerSettingsForBuildTarget(target))
            perTarget.CreateDefaultManagerSettingsForBuildTarget(target);
        var general = perTarget.SettingsForBuildTarget(target);
        general.InitManagerOnStart = false;
        if (!general.Manager.activeLoaders.Any(loader => loader.GetType().FullName == xrLoaderType) &&
            !XRPackageMetadataStore.AssignLoader(general.Manager, xrLoaderType, target))
            throw new InvalidOperationException("OpenXR loader assignment failed.");
        var settings = OpenXRSettings.GetSettingsForBuildTargetGroup(target);
        if (settings)
        {
            var featureHelpers = AppDomain.CurrentDomain.GetAssemblies()
                .Select(assembly => assembly.GetType("UnityEditor.XR.OpenXR.Features.FeatureHelpers"))
                .FirstOrDefault(type => type != null);
            featureHelpers?.GetMethod("RefreshFeatures", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic,
                null, new[] { typeof(BuildTargetGroup) }, null)?.Invoke(null, new object[] { target });
            var vive = settings.GetFeature<HTCViveControllerProfile>();
            if (vive) vive.enabled = true;
            EditorUtility.SetDirty(settings);
        }
        var player = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset")[0]);
        var handler = player.FindProperty("activeInputHandler");
        if (handler != null && handler.intValue != 2) { handler.intValue = 2; player.ApplyModifiedPropertiesWithoutUndo(); }
        EditorUtility.SetDirty(perTarget);
        EditorUtility.SetDirty(general);
        AssetDatabase.SaveAssets();
    }
}
