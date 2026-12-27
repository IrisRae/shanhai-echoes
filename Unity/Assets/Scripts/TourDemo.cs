using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

public sealed class TourDemo : MonoBehaviour
{
    public LandscapeTour tour;
    private const int Rate = 24;
    private const int Duration = 96;
    private string frames, benchmark, readyFile, captureTimes;
    private System.Collections.Generic.HashSet<int> wantedFrames;
    private bool running, presentation, benchmarkVsync, benchmarkCap;
    private Coroutine routine;
    [Serializable]
    private sealed class BenchmarkResult
    {
        public string graphicsDeviceName;
        public float startupToFirstSceneSeconds, measuredSeconds, meanFps, worstFrameMs, p95FrameMs, percentFramesWithin16Point7Ms;
        public int frames, width, height;
        public int vSyncCount;
        public int targetFrameRate;
        public float displayRefreshRate;
        public int flightSeed, randomTargets, machRings;
        public float minShipGroundClearance, maxShipAbsX, maxShipAbsZ;
        public long allocatedMB;
    }

    private void Start()
    {
        string[] args = Environment.GetCommandLineArgs();
        for (int i = 0; i + 1 < args.Length; i++)
        {
            if (args[i] == "--capture-demo") frames = args[++i];
            else if (args[i] == "--capture-polish") { frames = args[++i]; presentation = true; }
            else if (args[i] == "--benchmark") benchmark = args[++i];
            else if (args[i] == "--benchmark-vsync") { benchmark = args[++i]; benchmarkVsync = true; }
            else if (args[i] == "--benchmark-cap") { benchmark = args[++i]; benchmarkCap = true; }
            else if (args[i] == "--ready-file") readyFile = args[++i];
            else if (args[i] == "--capture-demo-times") captureTimes = args[++i];
        }
        if (captureTimes != null)
        {
            wantedFrames = new System.Collections.Generic.HashSet<int>();
            foreach (string value in captureTimes.Split(','))
                if (float.TryParse(value, System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out float seconds))
                    wantedFrames.Add(Mathf.RoundToInt(seconds * Rate));
        }
        if (readyFile != null) StartCoroutine(RecordFirstFrame());
        if (frames != null || benchmark != null) StartDemo();
    }

    private IEnumerator RecordFirstFrame()
    {
        yield return new WaitForEndOfFrame();
        File.WriteAllText(readyFile, DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture));
    }

    private void Update()
    {
        if (!Input.GetKeyDown(KeyCode.G) || tour.HeadsetActive) return;
        if (running) StopDemo();
        else StartDemo();
    }

    public void StartDemo()
    {
        if (running || tour.HeadsetActive) return;
        routine = StartCoroutine(Run(presentation ? 44 : Duration));
    }

    public void StopDemo()
    {
        if (!running) return;
        if (routine != null) StopCoroutine(routine);
        FinishDemo();
    }

    private void FinishDemo()
    {
        Time.captureFramerate = 0;
        running = false;
        routine = null;
        tour.EndDemo();
    }

    internal IEnumerator VerifyRecovery(Action<bool, bool> result)
    {
        routine = StartCoroutine(Run(0.05f));
        while (running) yield return null;
        bool completed = tour.DesktopControlsReady;
        StartDemo();
        yield return null;
        StopDemo();
        yield return null;
        result(completed, tour.DesktopControlsReady && Time.captureFramerate == 0);
    }

    private IEnumerator Run(float duration)
    {
        running = true;
        tour.BeginDemo();
        if (frames != null || benchmark != null)
        {
            Screen.SetResolution(1920, 1080, FullScreenMode.Windowed);
            QualitySettings.vSyncCount = benchmarkVsync ? 1 : 0;
            Application.targetFrameRate = benchmarkCap ? LandscapeTour.DesktopFrameRate : -1;
        }
        float loaded = Time.realtimeSinceStartup;
        for (int i = 0; i < 12; i++) yield return null;
#if UNITY_STANDALONE_WIN
        if (frames != null) Directory.CreateDirectory(frames);
#endif
        if (frames != null) Time.captureFramerate = Rate;
        tour.GoTo(0);
        tour.SetCard(false);
        float elapsed = 0;
        var frameTimes = benchmark != null ? new List<float>(7200) : null;
        float measuredSeconds = 0;
        int withinBudget = 0;
        float minGround = float.MaxValue, maxX = 0, maxZ = 0;
        int frame = 0;
        int shot = -1;
        while (elapsed < duration)
        {
            float sceneTime = presentation ? elapsed - 3.5f : elapsed;
            int section = sceneTime < 0 ? -2 : sceneTime < 5 ? 0 : sceneTime < 11 ? 1 : sceneTime < 16 ? 2 :
                sceneTime < (presentation ? 40 : 94) ? 3 : 4;
            if (section != shot)
            {
                shot = section;
                switch (shot)
                {
                    case -2: break;
                    case 0: tour.GoTo(0); tour.SetCard(false); break;
                    case 1: tour.GoTo(Mathf.Min(1, tour.route.points.Length - 1)); tour.SetCard(true); tour.ApplyWeather(2); break;
                    case 2: tour.BeginOverlook(); tour.SetCard(false); break;
                    case 3: tour.ApplyWeather(0); tour.BeginGuided(); tour.SetCard(false); break;
                    case 4: tour.GoTo(tour.route.points.Length - 1); tour.SetCard(true); tour.ApplyWeather(1); break;
                }
            }
            if (shot == -2) tour.PreviewStartPanel(Mathf.Max(0, -sceneTime - .5f));
            if (shot == 0 && sceneTime < 2) tour.WalkDemo(Time.deltaTime);
            if (shot == 0 && sceneTime >= 2) tour.FrameCourier();
            if (shot == 1) tour.TryReadMarker(new Ray(tour.view.transform.position, tour.view.transform.forward));
            if (shot == 3) tour.UpdateTour(sceneTime - 16);
            float trackStart = presentation ? 31 : 39;
            float neuralStart = trackStart + (presentation ? 4 : 5);
            float trackEnd = trackStart + (presentation ? 8 : 10);
            tour.TrackNautilus(sceneTime >= trackStart && sceneTime < trackEnd);
            tour.ShowNeuralView(sceneTime >= neuralStart && sceneTime < trackEnd);
            if (benchmark != null)
            {
                Vector3 ship = tour.nautilus.transform.position;
                minGround = Mathf.Min(minGround, tour.nautilus.GroundClearance);
                maxX = Mathf.Max(maxX, Mathf.Abs(ship.x));
                maxZ = Mathf.Max(maxZ, Mathf.Abs(ship.z));
            }
            if (frames != null)
            {
                yield return new WaitForEndOfFrame();
                if (wantedFrames == null || wantedFrames.Contains(frame))
                {
                    Texture2D screenshot = ScreenCapture.CaptureScreenshotAsTexture();
                    File.WriteAllBytes(Path.Combine(frames, $"frame_{frame:00000}.png"), screenshot.EncodeToPNG());
                    Destroy(screenshot);
                }
                frame++;
                elapsed = frame / (float)Rate;
            }
            else
            {
                yield return null;
                float dt = Time.unscaledDeltaTime;
                elapsed += dt;
                if (frameTimes != null && elapsed >= 1)
                {
                    frameTimes.Add(dt * 1000f);
                    measuredSeconds += dt;
                    if (dt <= .0167f) withinBudget++;
                }
            }
        }
        if (benchmark != null)
        {
            frameTimes.Sort();
            int count = frameTimes.Count;
            var result = new BenchmarkResult {
                graphicsDeviceName = SystemInfo.graphicsDeviceName, startupToFirstSceneSeconds = loaded,
                frames = count, measuredSeconds = measuredSeconds, meanFps = count / measuredSeconds,
                worstFrameMs = frameTimes[count - 1], p95FrameMs = frameTimes[Mathf.CeilToInt(.95f * count) - 1],
                percentFramesWithin16Point7Ms = withinBudget * 100f / count,
                width = Screen.width, height = Screen.height,
                vSyncCount = QualitySettings.vSyncCount,
                targetFrameRate = Application.targetFrameRate,
                displayRefreshRate = (float)Screen.currentResolution.refreshRateRatio.value,
                flightSeed = tour.nautilus.FlightSeed, randomTargets = tour.nautilus.TargetsDrawn,
                machRings = tour.nautilus.MachRingCount, minShipGroundClearance = minGround,
                maxShipAbsX = maxX, maxShipAbsZ = maxZ,
                allocatedMB = UnityEngine.Profiling.Profiler.GetTotalAllocatedMemoryLong() / 1048576
            };
            File.WriteAllText(benchmark, JsonUtility.ToJson(result, true));
        }
        FinishDemo();
        if (benchmark != null || frames != null) Application.Quit();
    }
}
