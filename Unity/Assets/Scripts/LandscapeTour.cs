using System.Collections;
using System.IO;
using UnityEngine;

[RequireComponent(typeof(CharacterController))]
public sealed partial class LandscapeTour : MonoBehaviour
{
    private const float EyeHeight = 1.67f;
    public const float TourSeconds = 78f;
    public const int DesktopFrameRate = 60;

    public LandscapeRoute route;
    public Camera view;
    public Light sunlight;
    public NautilusFlight nautilus;
    public PelicanRoute courier;
    public ParticleSystem rain;
    public AudioSource ambience;
    public GorgeAtmosphere atmosphere;
    public string captureFolder = "Captures";

    private CharacterController body;
    private TourDemo demo;
    private float yaw;
    private float pitch;
    private float falling;
    private float tourTime;
    private float captureNotice;
    private enum Weather { Sunny, Overcast, Rainy }
    private Weather weather;
    private bool pavilionView;
    private const int FernStation = 4;
    private const int PavilionStation = 6;
    private int viewpoint;
    private bool automatic;
    private bool overlook;
    private bool trackingNautilus;
    private bool neuralView;
    private int worldMask;
    private CameraClearFlags worldClearFlags;
    private Color worldBackground;
    private bool showCard;
    private bool menuOpened;
    private string specimenTitle, specimenText;
    private string CardTitle => string.IsNullOrEmpty(specimenTitle) ? route.points[viewpoint].name : specimenTitle;
    private string CardBody => string.IsNullOrEmpty(specimenText) ? route.points[viewpoint].description : specimenText;
    private bool hideInterface;
    private bool captureInProgress;
    private string captureStatus;
    private Font chinese;
    private Vector3 overlookCenter;
    private float overlookRadius;
    private int smokeFrames = -1;
    private string smokeOutput;
    private const float StationHoldSeconds = 1.5f;
    private float[] stationFractions;
    private float[] stationArrival;
    private float introUntil;
    private float fadeInUntil;
    private float exitStarted = -1;
    private bool tourExitFade;
    private Vector3[] tourKnots;
    private Vector3[] tourTrack;
    private float[] tourDistances;
    private bool headsetActive;
    public bool HeadsetActive
    {
        get => headsetActive;
        set
        {
            headsetActive = value;
            Application.targetFrameRate = value ? -1 : DesktopFrameRate;
            if (!value) return;
            if (demo) demo.StopDemo();
            StopCameraModes();
            SetLocked(false);
        }
    }
    public bool DemoActive { get; private set; }
    internal bool DesktopControlsReady => !DemoActive && !HeadsetActive && !automatic && !overlook &&
        !trackingNautilus && !neuralView && !menuOpened && IsLocked && body.enabled &&
        Vector3.Distance(view.transform.localPosition, Vector3.up * EyeHeight) < 0.001f;
    public void BeginDemo()
    {
        StopCameraModes();
        DemoActive = true;
        menuOpened = false;
        SetLocked(false);
        Cursor.visible = false;
    }
    public void EndDemo()
    {
        DemoActive = false;
        JumpTo(viewpoint);
        menuOpened = false;
        SetLocked(!HeadsetActive);
    }
    public void SetInterface(bool visible) { hideInterface = !visible; }
    internal void PreviewStartPanel(float seconds) => introUntil = seconds > 0 ? Time.unscaledTime + seconds : 0;
    public void SetCard(bool visible) { showCard = visible; }
    public void GoTo(int index) { JumpTo(Mathf.Clamp(index, 0, route.points.Length - 1)); }
    public void BeginOverlook() { if (!overlook) ToggleOverlook(); }
    public void BeginGuided() { BeginTour(); }
    public void TrackNautilus(bool active) { trackingNautilus = active && nautilus && !HeadsetActive; }
    public void ShowNeuralView(bool active)
    {
        active = active && !HeadsetActive && nautilus && nautilus.NeuralNodes;
        if (neuralView == active) return;
        neuralView = active;
        if (active)
        {
            worldMask = view.cullingMask;
            worldClearFlags = view.clearFlags;
            worldBackground = view.backgroundColor;
            view.cullingMask = 1 << NautilusFlight.NeuralLayer;
            view.clearFlags = CameraClearFlags.SolidColor;
            view.backgroundColor = new Color(0.022f, 0.037f, 0.052f);
        }
        else
        {
            view.cullingMask = worldMask;
            view.clearFlags = worldClearFlags;
            view.backgroundColor = worldBackground;
        }
    }

    private void LateUpdate()
    {
        if (rain && rain.isPlaying)
        {
            var forward = Vector3.ProjectOnPlane(view.transform.forward, Vector3.up).normalized;
            rain.transform.SetPositionAndRotation(view.transform.position + Vector3.up * 4.3f + forward * 4f,
                Quaternion.Euler(90, view.transform.eulerAngles.y, 0));
        }
        if (neuralView && !HeadsetActive)
        {
            Bounds nodes = nautilus.NeuralNodes.bounds;
            float range = Mathf.Max(0.18f, nodes.extents.magnitude) * 2.5f;
            Vector3 sight = (nautilus.transform.right + nautilus.transform.forward * 0.14f + Vector3.up * 0.10f).normalized;
            view.transform.position = nodes.center + sight * range;
            view.transform.LookAt(nodes.center);
            return;
        }
        if (!trackingNautilus || HeadsetActive) return;
        Transform ship = nautilus.transform;
        float scale = Mathf.Max(0.2f, Mathf.Abs(ship.lossyScale.x));
        Vector3 target = ship.position - ship.forward * (1.1f * scale);
        view.transform.position = target + (ship.right * 13.6f - ship.forward * 6.2f + Vector3.up * 3.6f) * scale;
        view.transform.LookAt(target);
    }
    public void FrameCourier()
    {
        if (!courier || HeadsetActive) return;
        Vector3 target = courier.transform.position + Vector3.up * 0.96f + courier.transform.forward * 0.10f;
        view.transform.position = target + courier.transform.right * 2.55f + courier.transform.forward * 1.05f + Vector3.up * 1.90f;
        view.transform.LookAt(target);
    }
    public void CycleWeather() { ApplyWeather(((int)weather + 1) % 3); }
    public void WalkDemo(float seconds) { body.Move((transform.forward * 1.15f + Vector3.down * 2) * seconds); }
    public void HeadsetMove(Vector2 axis)
    {
        Vector3 forward = Vector3.ProjectOnPlane(view.transform.forward, Vector3.up).normalized;
        body.Move((forward * axis.y * 2.4f + Vector3.Cross(Vector3.up, forward) * axis.x * 2.4f - Vector3.up * 2) * Time.deltaTime);
        RecoverFromFall();
    }

    public bool TryReadMarker(Ray ray)
    {
        if (!Physics.Raycast(ray, out RaycastHit hit, 24, 1 << 8, QueryTriggerInteraction.Collide)) return false;
        var marker = hit.collider.GetComponent<FieldMarker>();
        if (!marker) return false;
        if (Physics.Raycast(ray, Mathf.Max(0, hit.distance - 0.01f), 1 << 0, QueryTriggerInteraction.Ignore))
            return false;
        if (marker.point >= 0 && marker.point < route.points.Length) viewpoint = marker.point;
        specimenTitle = marker.title;
        specimenText = marker.body;
        showCard = true;
        if (HeadsetActive)
        {
            var placard = view.transform.Find("Reading");
            var text = placard ? placard.GetComponent<TextMesh>() : new GameObject("Reading").AddComponent<TextMesh>();
            text.transform.SetParent(view.transform, false);
            text.transform.localPosition = new Vector3(-0.32f, -0.16f, 1.2f);
            text.characterSize = 0.009f;
            text.fontSize = 54;
            if (chinese) { text.font = chinese; text.GetComponent<Renderer>().material = chinese.material; }
            string wrapped = CardBody;
            for (int i = 22; i < wrapped.Length; i += 23) wrapped = wrapped.Insert(i, "\n");
            text.text = CardTitle + "\n" + wrapped;
        }
        return true;
    }

    private void Awake()
    {
        QualitySettings.vSyncCount = 0;
        Application.targetFrameRate = DesktopFrameRate;
    }

    private void Start()
    {
        body = GetComponent<CharacterController>();
        demo = GetComponent<TourDemo>();
        InitializeTrack();
        SetPosition(route.playerStart, route.playerYaw);
        ApplyWeather(0);
        chinese = Font.CreateDynamicFontFromOSFont(new[] { "Microsoft YaHei", "DengXian", "SimHei", "Arial" }, 21);
        var bounds = new Bounds(route.playerStart, Vector3.zero);
        foreach (Viewpoint point in route.points)
            bounds.Encapsulate(point.position);
        overlookCenter = bounds.center;
        overlookRadius = Mathf.Max(20, bounds.extents.magnitude * 0.82f);
        ReadLaunchArguments();
        if (captureSetFolder != null && captureSetSpec != null) StartCoroutine(CaptureSet());
        string[] commandLine = System.Environment.GetCommandLineArgs();
        if (!Application.isEditor && System.Array.Find(commandLine, a => a.StartsWith("--", System.StringComparison.Ordinal)
            && a != "--1080p" && a != "--flight-seed" && a != "--capture-folder") == null)
            introUntil = Time.unscaledTime + 3f;
        if (smokeFrames < 0 && !HeadsetActive && !DemoActive)
            SetLocked(true);
    }

    private void ReadLaunchArguments()
    {
        string[] args = System.Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length; i++)
        {
            switch (args[i])
            {
                case "--tour": BeginTour(); break;
                case "--clean": hideInterface = true; break;
                case "--1080p": Screen.SetResolution(1920, 1080, FullScreenMode.Windowed); break;
                case "--capture-folder" when i + 1 < args.Length: captureFolder = args[++i]; break;
                case "--capture-set" when i + 1 < args.Length: captureSetFolder = args[++i]; break;
                case "--capture-spec" when i + 1 < args.Length: captureSetSpec = args[++i]; break;
                case "--smoke" when i + 1 < args.Length:
                    smokeOutput = args[++i];
                    smokeFrames = 20;
                    BeginTour();
                    break;
            }
        }
    }

    private void Update()
    {
        if (exitStarted >= 0)
        {
            if (Time.unscaledTime - exitStarted >= .5f) Application.Quit();
            return;
        }
        if (introUntil > 0)
        {
            if (Input.anyKeyDown || Time.unscaledTime >= introUntil)
            {
                introUntil = 0;
                fadeInUntil = Time.unscaledTime + .5f;
            }
            return;
        }
        if (Input.GetMouseButtonDown(0) && IsLocked && !HeadsetActive)
            TryReadMarker(new Ray(view.transform.position, view.transform.forward));
        if (smokeFrames >= 0 && --smokeFrames == 0)
        {
            StartCoroutine(SmokeTest());
            return;
        }

        if (Input.GetKeyDown(KeyCode.Escape))
        {
            if (DemoActive)
            {
                if (demo) demo.StopDemo();
            }
            else if (menuOpened)
                exitStarted = Time.unscaledTime;
            else
            {
                menuOpened = true;
                SetLocked(false);
            }
        }
        if (Input.GetMouseButtonDown(1))
        {
            if (demo) demo.StopDemo();
            menuOpened = IsLocked;
            SetLocked(!IsLocked);
        }
        if (Input.GetKeyDown(KeyCode.T) && !HeadsetActive)
        {
            if (demo) demo.StopDemo();
            ToggleTour();
        }
        if (Input.GetKeyDown(KeyCode.O) && !HeadsetActive)
        {
            if (demo) demo.StopDemo();
            ToggleOverlook();
        }
        if (Input.GetKeyDown(KeyCode.N) && !HeadsetActive && !DemoActive)
        {
            bool follow = !trackingNautilus;
            StopCameraModes();
            TrackNautilus(follow);
        }
        if (Input.GetKeyDown(KeyCode.X) && !HeadsetActive && !DemoActive)
        {
            bool inspect = !neuralView;
            StopCameraModes();
            ShowNeuralView(inspect);
        }
        if (Input.GetKeyDown(KeyCode.V))
            CycleWeather();
        if (Input.GetKeyDown(KeyCode.E))
            showCard = !showCard;
        if (Input.GetKeyDown(KeyCode.F9))
            hideInterface = !hideInterface;
        if (Input.GetKeyDown(KeyCode.F12) && !captureInProgress)
            StartCoroutine(Capture());
        if (Input.GetKeyDown(KeyCode.Home))
        {
            if (demo) demo.StopDemo();
            ReturnHome();
        }
        for (int i = 0; i < Mathf.Min(route.points.Length, 9); i++)
            if (Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha1 + i)))
            {
                if (demo) demo.StopDemo();
                JumpTo(i);
            }

        if (captureHold) return;
        if (automatic)
        {
            tourTime = Mathf.Min(tourTime + Time.deltaTime, TourSeconds);
            UpdateTour(tourTime);
            if (tourTime >= TourSeconds)
            {
                JumpTo(route.points.Length - 1);
                fadeInUntil = Time.unscaledTime + .5f;
            }
        }
        else if (overlook)
        {
            if (pavilionView)
            {
                Vector3 platform = route.points[PavilionStation].position;
                Vector3 bank = route.points[FernStation].position;
                Vector3 along = Vector3.ProjectOnPlane(bank - platform, Vector3.up).normalized;
                view.transform.position = platform - along * 7f + Vector3.up * 13f;
                view.transform.LookAt(Vector3.Lerp(platform, bank, .62f));
            }
            else if (route.fixedOverlook)
                view.transform.SetPositionAndRotation(route.overlook, Quaternion.Euler(route.overlookPitch, route.overlookYaw, 0));
            else
            {
                float turn = Time.time * 0.13f;
                view.transform.position = overlookCenter + new Vector3(Mathf.Cos(turn) * overlookRadius,
                    overlookRadius * 0.76f, Mathf.Sin(turn) * overlookRadius);
                view.transform.LookAt(overlookCenter + Vector3.up * 4);
            }
        }
        else if (IsLocked && !HeadsetActive && !DemoActive && !trackingNautilus && !neuralView)
        {
            yaw += Input.GetAxisRaw("Mouse X") * 4.5f;
            pitch = Mathf.Clamp(pitch - Input.GetAxisRaw("Mouse Y") * 4.5f, -75, 75);
            ApplyView();
            float east = IsPressed(KeyCode.D, KeyCode.RightArrow) - IsPressed(KeyCode.A, KeyCode.LeftArrow);
            float north = IsPressed(KeyCode.W, KeyCode.UpArrow) - IsPressed(KeyCode.S, KeyCode.DownArrow);
            float speed = Input.GetKey(KeyCode.LeftShift) ? 8.2f : 4.1f;
            Vector3 movement = Vector3.ClampMagnitude(transform.forward * north + transform.right * east, 1) * speed;
            falling = body.isGrounded ? -2f : Mathf.Max(-35, falling - 12 * Time.deltaTime);
            if (body.isGrounded && Input.GetKeyDown(KeyCode.Space))
                falling = 4.8f;
            body.Move((movement + Vector3.up * falling) * Time.deltaTime);
            RecoverFromFall();
            int nearest = NearestPoint(transform.position);
            if (Vector3.Distance(transform.position, route.points[nearest].position) < 9f)
                viewpoint = nearest;
        }
    }

    private bool IsLocked => Cursor.lockState == CursorLockMode.Locked;

    private static int IsPressed(KeyCode first, KeyCode second)
    {
        return Input.GetKey(first) || Input.GetKey(second) ? 1 : 0;
    }

    private static void SetLocked(bool locked)
    {
        Cursor.lockState = locked ? CursorLockMode.Locked : CursorLockMode.None;
        Cursor.visible = !locked;
    }

    private void SetPosition(Vector3 position, float headingDegrees)
    {
        body.enabled = false;
        transform.position = Floor(position);
        body.enabled = true;
        yaw = headingDegrees;
        pitch = 0;
        falling = 0;
        ApplyView();
    }

    private Vector3 Floor(Vector3 position)
    {
        return Physics.Raycast(position + 2.5f * Vector3.up, Vector3.down, out RaycastHit ground, 6,
            1 << 0, QueryTriggerInteraction.Ignore) ? ground.point + 0.06f * Vector3.up : position;
    }

    private void ApplyView()
    {
        transform.rotation = Quaternion.Euler(0, yaw, 0);
        view.transform.localPosition = Vector3.up * EyeHeight;
        view.transform.localRotation = Quaternion.Euler(pitch, 0, 0);
    }

    private int NearestPoint(Vector3 position)
    {
        float best = float.MaxValue;
        int nearest = 0;
        for (int i = 0; i < route.points.Length; i++)
        {
            float square = (route.points[i].position - position).sqrMagnitude;
            if (square < best)
            {
                best = square;
                nearest = i;
            }
        }
        return nearest;
    }

    private void JumpTo(int index)
    {
        specimenTitle = null;
        specimenText = null;
        StopCameraModes();
        viewpoint = index;
        Viewpoint point = route.points[index];
        SetPosition(point.position, point.yaw);
        if (index == FernStation && !HeadsetActive)
        {
            pitch = 19f;
            ApplyView();
        }
        showCard = true;
    }

    private void ReturnHome()
    {
        JumpTo(0);
        SetPosition(route.playerStart, route.playerYaw);
    }

    private void RecoverFromFall()
    {
        if (transform.position.y < route.playerStart.y - 22) ReturnHome();
    }

    private void StopCameraModes()
    {
        ShowNeuralView(false);
        trackingNautilus = false;
        automatic = false;
        overlook = false;
        view.fieldOfView = 64;
        ApplyView();
    }

    private void BeginTour()
    {
        if (HeadsetActive) return;
        ShowNeuralView(false);
        trackingNautilus = false;
        specimenTitle = null;
        specimenText = null;
        overlook = false;
        tourTime = 0;
        tourExitFade = true;
        if (!DemoActive && smokeFrames < 0) fadeInUntil = Time.unscaledTime + .5f;
        automatic = true;
        view.fieldOfView = 62;
    }

    private void ToggleTour()
    {
        if (automatic)
        {
            JumpTo(viewpoint);
            return;
        }
        BeginTour();
    }

    private void ToggleOverlook()
    {
        if (HeadsetActive) return;
        ShowNeuralView(false);
        trackingNautilus = false;
        if (overlook)
        {
            StopCameraModes();
            return;
        }
        automatic = false;
        pavilionView = route.points.Length > PavilionStation &&
            Vector3.Distance(transform.position, route.points[PavilionStation].position) < 7f;
        overlook = true;
        view.fieldOfView = 70;
    }

    public void UpdateTour(float time)
    {
        int station = 0;
        while (station + 1 < stationArrival.Length && time >= stationArrival[station + 1])
            station++;
        int next = Mathf.Min(station + 1, stationArrival.Length - 1);
        float travel = Mathf.InverseLerp(stationArrival[station] + StationHoldSeconds, stationArrival[next], time);
        float fraction = Mathf.Lerp(stationFractions[station], stationFractions[next], travel);
        Vector3 track = TrackAt(fraction);
        Vector3 ahead = TrackAt(Mathf.Min(fraction + 0.021f, 1f));
        Vector3 back = TrackAt(Mathf.Max(fraction - 0.006f, 0f));
        float waypointSection = fraction * (route.points.Length - 1);
        int index = Mathf.Min(Mathf.FloorToInt(waypointSection), route.points.Length - 2);
        float mix = Mathf.SmoothStep(0, 1, waypointSection - index);
        float overviewYaw = Mathf.LerpAngle(route.points[index].yaw, route.points[index + 1].yaw, mix);
        Vector3 forward = Vector3.ProjectOnPlane(ahead - back, Vector3.up);
        float heading = forward.sqrMagnitude > 0.0001f ? Quaternion.LookRotation(forward).eulerAngles.y : overviewYaw;
        Vector3 floor = Floor(track);
        track.y = Mathf.Max(track.y, floor.y);
        view.transform.position = track + Vector3.up * (EyeHeight + 0.34f * Mathf.Sin(fraction * Mathf.PI));
        view.transform.rotation = Quaternion.Euler(0, Mathf.LerpAngle(heading, overviewYaw, 0.62f), 0);
        viewpoint = station;
    }

    private void InitializeTrack()
    {
        tourKnots = route.tour;
        if (tourKnots == null || tourKnots.Length < 2)
        {
            tourKnots = new Vector3[route.points.Length];
            for (int i = 0; i < route.points.Length; i++) tourKnots[i] = route.points[i].position;
        }
        int samples = (tourKnots.Length - 1) * 18 + 1;
        tourTrack = new Vector3[samples];
        tourDistances = new float[samples];
        for (int i = 0; i < samples; i++)
        {
            tourTrack[i] = CurveAt(i / 18f);
            if (i > 0)
                tourDistances[i] = tourDistances[i - 1] + Vector3.Distance(tourTrack[i - 1], tourTrack[i]);
        }
        int stations = route.points.Length;
        float totalDistance = tourDistances[samples - 1];
        float travelSeconds = TourSeconds - stations * StationHoldSeconds;
        stationFractions = new float[stations];
        stationArrival = new float[stations];
        int previous = 0;
        for (int i = 1; i < stations - 1; i++)
        {
            int best = previous;
            for (int sample = previous + 1; sample < samples - 1; sample++)
                if ((tourTrack[sample] - route.points[i].position).sqrMagnitude <
                    (tourTrack[best] - route.points[i].position).sqrMagnitude)
                    best = sample;
            previous = best;
            stationFractions[i] = totalDistance > 0 ? tourDistances[best] / totalDistance : (float)i / (stations - 1);
        }
        stationFractions[stations - 1] = 1;
        for (int i = 0; i < stations; i++)
            stationArrival[i] = i * StationHoldSeconds + stationFractions[i] * travelSeconds;
    }

    private Vector3 TrackAt(float fraction)
    {
        float distance = fraction * tourDistances[tourDistances.Length - 1];
        int boundary = System.Array.BinarySearch(tourDistances, distance);
        if (boundary >= 0) return tourTrack[boundary];
        int next = Mathf.Clamp(~boundary, 1, tourTrack.Length - 1);
        return Vector3.Lerp(tourTrack[next - 1], tourTrack[next],
            Mathf.InverseLerp(tourDistances[next - 1], tourDistances[next], distance));
    }

    private Vector3 CurveAt(float section)
    {
        int index = Mathf.Min(Mathf.FloorToInt(section), tourKnots.Length - 2);
        float t = Mathf.Clamp01(section - index);
        Vector3 a = tourKnots[index];
        Vector3 b = tourKnots[index + 1];
        Vector3 previous = tourKnots[Mathf.Max(0, index - 1)];
        Vector3 following = tourKnots[Mathf.Min(tourKnots.Length - 1, index + 2)];
        float u = t * t;
        return 0.5f * (2 * a + (-previous + b) * t +
            (2 * previous - 5 * a + 4 * b - following) * u +
            (-previous + 3 * a - 3 * b + following) * u * t);
    }

    public void ApplyWeather(int state)
    {
        weather = (Weather)Mathf.Clamp(state, 0, 2);
        bool clear = weather == Weather.Sunny;
        bool drizzle = weather == Weather.Rainy;
        sunlight.intensity = clear ? 1.5f : drizzle ? .62f : .95f;
        sunlight.color = clear ? new Color32(255,226,178,255) : new Color32(206,218,228,255);
        sunlight.shadowStrength = clear ? .85f : drizzle ? .20f : .34f;
        RenderSettings.ambientSkyColor = new Color32(165, 200, 210, 255);
        RenderSettings.ambientEquatorColor = new Color32(130, 162, 150, 255);
        RenderSettings.ambientGroundColor = new Color32(96, 118, 100, 255);
        if (atmosphere) atmosphere.Apply(!clear, drizzle);
        view.backgroundColor = RenderSettings.fogColor;
        if (rain)
        {
            if (drizzle)
                rain.Play();
            else
                rain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        }
        if (ambience)
        {
            ambience.volume = drizzle ? 0.31f : 0.20f;
            ambience.pitch = 1f;
        }
    }

    private IEnumerator Capture()
    {
        captureInProgress = true;
        bool wasHidden = hideInterface;
        hideInterface = true;
        yield return new WaitForEndOfFrame();
        try
        {
            string folder = Path.IsPathRooted(captureFolder) ? captureFolder :
                Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? Application.persistentDataPath, captureFolder);
            Directory.CreateDirectory(folder);
            string filename = Path.Combine(folder, $"Shanhai-{System.DateTime.Now:yyyyMMdd-HHmmss-fff}.png");
            ScreenCapture.CaptureScreenshot(filename);
            captureStatus = "已保存截图";
        }
        catch (IOException error)
        {
            captureStatus = "截图写入失败";
            Debug.LogException(error);
        }
        hideInterface = wasHidden;
        captureNotice = Time.unscaledTime + 3;
        captureInProgress = false;
    }

    private IEnumerator ReviewFrame(string name)
    {
        if (System.Array.IndexOf(System.Environment.GetCommandLineArgs(), "--review-images") < 0) yield break;
        yield return new WaitForSeconds(.6f);
        yield return new WaitForEndOfFrame();
        var previousTarget = view.targetTexture;
        var previousActive = RenderTexture.active;
        var target = RenderTexture.GetTemporary(1280, 720, 24, RenderTextureFormat.ARGB32);
        var frame = new Texture2D(1280, 720, TextureFormat.RGB24, false);
        try
        {
            view.targetTexture = target;
            view.Render();
            RenderTexture.active = target;
            frame.ReadPixels(new Rect(0, 0, 1280, 720), 0, 0);
            frame.Apply();
            File.WriteAllBytes(Path.Combine(Path.GetDirectoryName(smokeOutput), name + ".png"), frame.EncodeToPNG());
        }
        finally
        {
            view.targetTexture = previousTarget;
            RenderTexture.active = previousActive;
            RenderTexture.ReleaseTemporary(target);
            Destroy(frame);
        }
    }

    private IEnumerator SmokeTest()
    {
        automatic = false;
        ApplyWeather(0);
        JumpTo(FernStation);
        var fern = GameObject.Find("CliffFern_056").GetComponent<MeshRenderer>();
        Vector3 screen = view.WorldToViewportPoint(fern.bounds.center);
        bool fernInView = screen.z > 0 && screen.x > 0 && screen.x < 1 && screen.y > 0 && screen.y < 1;
        showCard = false;
        yield return ReviewFrame("fern-sunny");
        float sunnyLight = sunlight.intensity;
        CycleWeather();
        bool dryOvercast = weather == Weather.Overcast && !rain.isPlaying && sunlight.intensity < sunnyLight;
        float overcastLight = sunlight.intensity;
        yield return ReviewFrame("fern-overcast");
        CycleWeather();
        yield return new WaitForSeconds(.5f);
        bool rainPlaying = weather == Weather.Rainy && rain && rain.isPlaying && rain.particleCount > 0 &&
            sunlight.intensity < overcastLight;
        yield return ReviewFrame("fern-rain");
        CycleWeather();
        bool clearRestored = weather == Weather.Sunny && !rain.isPlaying && rain.particleCount == 0;
        JumpTo(0);
        yield return ReviewFrame("valley-sunny");
        JumpTo(7);
        yield return ReviewFrame("peaks-sunny");
        JumpTo(3);
        yield return ReviewFrame("shoal-sunny");
        UpdateTour(10);
        Vector3 first = view.transform.position;
        UpdateTour(68);
        Vector3 last = view.transform.position;
        bool routeMoves = Vector3.Distance(first, last) > 3f;
        bool flightSignal = nautilus && nautilus.SignalAvailable;
        Vector3 shipStart = nautilus.transform.position;
        float exhaustStart = nautilus.ExhaustPhase;
        for (int i = 0; i < 8; i++) yield return null;
        bool airborne = Vector3.Distance(shipStart, nautilus.transform.position) > 0.001f &&
            Mathf.Abs(nautilus.transform.position.x) <= BornFlightSampler.Width * 0.5f &&
            Mathf.Abs(nautilus.transform.position.z) <= BornFlightSampler.Depth * 0.5f &&
            nautilus.GroundClearance >= 11.9f;
        bool jet = nautilus.MachRingCount == 5 && Mathf.Abs(nautilus.ExhaustPhase - exhaustStart) > 0.0001f;
        int grounded = 0;
        int readable = 0;
        foreach (Viewpoint point in route.points)
        {
            if (Physics.Raycast(point.position + Vector3.up * 2.5f, Vector3.down, 6, 1 << 0))
                grounded++;
            if (TryReadMarker(new Ray(point.position + EyeHeight * Vector3.up, Quaternion.Euler(0, point.yaw, 0) * Vector3.forward)))
                readable++;
        }
        JumpTo(PavilionStation);
        Vector3 platformEye = view.transform.position;
        Quaternion platformRotation = view.transform.rotation;
        BeginOverlook();
        yield return null;
        bool overlookChanged = pavilionView && view.transform.position.y > platformEye.y + 5f && view.transform.forward.y < -.2f;
        showCard = false;
        yield return ReviewFrame("pavilion");
        ToggleOverlook();
        bool platformRestored = !overlook && Vector3.Distance(view.transform.position, platformEye) < .02f &&
            Quaternion.Angle(view.transform.rotation, platformRotation) < .1f;
        var specimens = new System.Collections.Generic.List<string>();
        foreach (var marker in FindObjectsOfType<FieldMarker>())
            if (marker.point < 0 && ReadSpecimenFromGround(marker)) specimens.Add(marker.title);
        int originalMask = view.cullingMask;
        var originalFlags = view.clearFlags;
        ShowNeuralView(true);
        bool isolated = neuralView && nautilus.NeuralNodes && view.cullingMask == 1 << NautilusFlight.NeuralLayer;
        ShowNeuralView(false);
        bool neuralLayerRestored = isolated && view.cullingMask == originalMask && view.clearFlags == originalFlags;
        bool markerOcclusion = VerifyMarkerOcclusion();
        ReturnHome();
        bool homeCardReset = CardTitle == route.points[0].name && CardBody == route.points[0].description;
        HeadsetActive = true;
        BeginGuided();
        BeginOverlook();
        if (demo) demo.StartDemo();
        bool vrCameraGuarded = !automatic && !overlook && !DemoActive;
        body.enabled = false;
        transform.position = route.playerStart + Vector3.down * 24;
        body.enabled = true;
        HeadsetMove(Vector2.zero);
        bool fallRecovery = Vector3.Distance(transform.position, Floor(route.playerStart)) < 0.1f;
        HeadsetActive = false;
        bool demoCompleted = false, demoInterrupted = false;
        if (demo)
            yield return demo.VerifyRecovery((completed, interrupted) =>
            {
                demoCompleted = completed;
                demoInterrupted = interrupted;
            });
        var evidence = new SmokeEvidence
        {
            routeCount = route.points.Length, groundedPoints = grounded, readableCards = readable,
            tourSeconds = TourSeconds, tourMoves = routeMoves, rainStarted = rainPlaying, signalLoaded = flightSignal,
            overlookChanged = overlookChanged, platformRestored = platformRestored, dryOvercast = dryOvercast,
            clearRestored = clearRestored, fernInView = fernInView, pelicanCycling = courier && courier.IsCycling,
            flightSeed = nautilus.FlightSeed, machRings = nautilus.MachRingCount, boundedFlight = airborne, exhaustActive = jet,
            readableSpecimens = specimens.ToArray(), neuralViewRestored = neuralLayerRestored,
            markerOcclusion = markerOcclusion, homeCardReset = homeCardReset,
            demoCompletedRestoresControls = demoCompleted, demoInterruptedRestoresControls = demoInterrupted,
            vrCameraGuarded = vrCameraGuarded, fallRecovery = fallRecovery
        };
        File.WriteAllText(smokeOutput, JsonUtility.ToJson(evidence, true));
        Application.Quit(fernInView && platformRestored && dryOvercast && clearRestored && routeMoves && rainPlaying && flightSignal && overlookChanged &&
            grounded == route.points.Length && readable == route.points.Length && specimens.Count == 8 &&
            evidence.pelicanCycling && airborne && jet && neuralLayerRestored && markerOcclusion && homeCardReset &&
            demoCompleted && demoInterrupted && vrCameraGuarded && fallRecovery ? 0 : 1);
    }

    private bool VerifyMarkerOcclusion()
    {
        Vector3 origin = Vector3.up * 1000;
        var target = new GameObject("Smoke marker");
        target.layer = 8;
        target.transform.position = origin + Vector3.forward * 4;
        target.AddComponent<BoxCollider>().isTrigger = true;
        var marker = target.AddComponent<FieldMarker>();
        marker.point = -1;
        marker.title = "Smoke specimen";
        marker.body = "Home must clear this specimen.";
        var blocker = new GameObject("Smoke occluder");
        blocker.transform.position = origin + Vector3.forward * 2;
        var obstacle = blocker.AddComponent<BoxCollider>();
        obstacle.enabled = false;
        Physics.SyncTransforms();
        var ray = new Ray(origin, Vector3.forward);
        bool readable = TryReadMarker(ray) && CardTitle == marker.title;
        obstacle.enabled = true;
        Physics.SyncTransforms();
        bool blocked = !TryReadMarker(ray);
        blocker.SetActive(false);
        Physics.SyncTransforms();
        bool restored = TryReadMarker(ray) && CardTitle == marker.title;
        target.SetActive(false);
        Destroy(blocker);
        Destroy(target);
        return readable && blocked && restored;
    }

    private bool ReadSpecimenFromGround(FieldMarker marker)
    {
        var bounds = marker.GetComponent<Collider>().bounds;
        for (int angle = 0; angle < 360; angle += 45)
        {
            var outward = Quaternion.Euler(0, angle, 0) * Vector3.forward;
            float radius = Mathf.Max(bounds.extents.x, bounds.extents.z) + 2f;
            Vector3 above = bounds.center + outward * radius + Vector3.up * 15f;
            if (!Physics.Raycast(above, Vector3.down, out var ground, 45, 1 << 0)) continue;
            Vector3 eye = ground.point + Vector3.up * EyeHeight;
            foreach (float height in new[] {0f, -.57f, .57f})
            {
                Vector3 target = bounds.center + Vector3.up * (height * bounds.extents.y);
                if (TryReadMarker(new Ray(eye, target - eye)) && CardTitle == marker.title) return true;
            }
        }
        return false;
    }

    [System.Serializable] private struct SmokeEvidence
    {
        public int routeCount, groundedPoints, readableCards;
        public float tourSeconds;
        public bool tourMoves, rainStarted, signalLoaded, overlookChanged, pelicanCycling;
        public int flightSeed, machRings;
        public string[] readableSpecimens;
        public bool boundedFlight, exhaustActive, neuralViewRestored;
        public bool markerOcclusion, homeCardReset, demoCompletedRestoresControls, demoInterruptedRestoresControls;
        public bool vrCameraGuarded, fallRecovery, platformRestored, dryOvercast, clearRestored, fernInView;
    }

}
