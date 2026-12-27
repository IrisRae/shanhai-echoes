using System.Collections;
using System.IO;
using UnityEngine;

public sealed partial class LandscapeTour
{
    private string captureSetFolder;
    private string captureSetSpec;
    private bool captureHold;
    private CaptureShot captureShot;

    [System.Serializable]
    public struct CaptureShot
    {
        public string name;
        public int mode;            // 0 fixed camera, 1 station, 2 tour, 3 overlook, 4 track, 5 neural, 6 courier
        public int station;
        public float tourTime;
        public int weather;
        public bool interfaceVisible;
        public bool card;
        public bool readMarker;
        public int anchor;          // 0 none, 1 ship, 2 courier
        public Vector3 eye;         // world position, or (side, forward, up) offsets when anchored
        public Vector3 focus;
        public float fov;
        public float settle;
    }

    [System.Serializable]
    public struct CaptureSpec
    {
        public CaptureShot[] shots;
    }

    private IEnumerator CaptureSet()
    {
        Screen.SetResolution(1920, 1080, FullScreenMode.Windowed);
        for (int i = 0; i < 40; i++) yield return null;
        var spec = JsonUtility.FromJson<CaptureSpec>(File.ReadAllText(captureSetSpec));
        Directory.CreateDirectory(captureSetFolder);
        var info = new System.Text.StringBuilder();
        info.AppendLine(Screen.width + "x" + Screen.height + " shots=" + spec.shots.Length);
        foreach (string probe in new[] { "Deck_PavilionDoubleEaves", "Observatory_Armillary",
            "Boardwalk_ContinuousDeck", "Walkway_PineAndBrass_no_collider", "Terrain_Yunji_224m" })
        {
            var found = GameObject.Find(probe);
            if (found) info.AppendLine(probe + " " + found.transform.position.ToString("F2") + " scale " + found.transform.lossyScale.ToString("F2"));
            else info.AppendLine(probe + " not found");
        }
        File.WriteAllText(Path.Combine(captureSetFolder, "capture-info.txt"), info.ToString());
        foreach (CaptureShot shot in spec.shots)
        {
            captureShot = shot;
            ApplyCaptureShot(shot);
            float waited = 0f;
            while (waited < Mathf.Max(0.3f, shot.settle))
            {
                yield return null;
                waited += Time.unscaledDeltaTime;
                if (captureHold) PlaceCaptureCamera();
            }
            yield return new WaitForEndOfFrame();
            string ground = Physics.Raycast(view.transform.position + Vector3.up * 30f, Vector3.down,
                out RaycastHit below, 80f, 1 << 0) ? below.point.y.ToString("F2") : "none";
            File.AppendAllText(Path.Combine(captureSetFolder, "capture-info.txt"),
                shot.name + " cam " + view.transform.position.ToString("F2") + " ground " + ground + "\n");
            var frame = ScreenCapture.CaptureScreenshotAsTexture();
            File.WriteAllBytes(Path.Combine(captureSetFolder, shot.name + ".png"), frame.EncodeToPNG());
            Destroy(frame);
        }
        Application.Quit(0);
    }

    private void ApplyCaptureShot(CaptureShot shot)
    {
        StopCameraModes();
        captureHold = shot.mode == 0 || shot.mode == 1 || shot.mode == 2 || shot.mode == 6;
        hideInterface = !shot.interfaceVisible;
        showCard = shot.card;
        ApplyWeather(shot.weather);
        fadeInUntil = 0;
        introUntil = 0;
        switch (shot.mode)
        {
            case 1:
                JumpTo(shot.station);
                break;
            case 2:
                automatic = true;
                tourTime = shot.tourTime;
                tourExitFade = false;
                view.fieldOfView = 62f;
                break;
            case 3:
                JumpTo(0);
                ToggleOverlook();
                break;
            case 4:
                TrackNautilus(true);
                break;
            case 5:
                ShowNeuralView(true);
                break;
        }
        if (shot.fov > 0) view.fieldOfView = shot.fov;
    }

    private void PlaceCaptureCamera()
    {
        switch (captureShot.mode)
        {
            case 0: PlaceFixedCamera(); break;
            case 2: UpdateTour(captureShot.tourTime); break;
            case 6: FrameCourier(); break;
        }
        if (captureShot.readMarker)
            TryReadMarker(new Ray(view.transform.position, view.transform.forward));
    }

    private void PlaceFixedCamera()
    {
        Vector3 eye = captureShot.eye;
        Vector3 focus = captureShot.focus;
        if (captureShot.anchor != 0)
        {
            Transform anchor = captureShot.anchor == 1 ? nautilus.transform : courier.transform;
            Vector3 forward = Vector3.ProjectOnPlane(anchor.forward, Vector3.up).normalized;
            Vector3 side = new Vector3(forward.z, 0f, -forward.x);
            eye = anchor.position + side * captureShot.eye.x + forward * captureShot.eye.y +
                Vector3.up * captureShot.eye.z;
            focus = anchor.position + side * captureShot.focus.x + forward * captureShot.focus.y +
                Vector3.up * captureShot.focus.z;
            if (captureShot.anchor == 1 &&
                Physics.Raycast(eye + Vector3.up * 40f, Vector3.down, out RaycastHit ground, 90f, 1 << 0))
                eye.y = Mathf.Max(eye.y, ground.point.y + 4f);
        }
        view.transform.position = eye;
        view.transform.LookAt(focus);
    }
}
