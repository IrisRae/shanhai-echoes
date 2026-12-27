using System;
using System.Linq;
using UnityEngine;

public sealed class NautilusFlight : MonoBehaviour
{
    private static readonly int EmissionColor = Shader.PropertyToID("_EmissionColor");

    public Vector3[] path;
    public TextAsset signalAsset;
    public float speed = 10;
    public Transform model;

    private SignalRecording signal;
    private Transform[] arms;
    private Quaternion[] restAngles;
    private Renderer[] illuminated;
    private Color[] illuminatedColors;
    private MaterialPropertyBlock colorBlock;
    private System.Random random;
    private Vector3 segmentStart, control, nextControl, segmentEnd;
    private float segmentLength, progress;
    private float altitude, verticalSpeed;
    private Transform nozzle;
    private Renderer[] rings;
    private Vector3[] ringRest, ringScale;
    private Vector3 tailAxis;
    private float exhaustPhase;
    private float elapsed;
    public int FlightSeed { get; private set; }
    public int TargetsDrawn { get; private set; }
    public int MachRingCount => rings.Length;
    public const int NeuralLayer = 9;
    public Renderer NeuralNodes { get; private set; }
    public float GroundClearance { get; private set; }
    public float ExhaustPhase => exhaustPhase;

    public SignalFrame CurrentSignal { get; private set; }
    public bool SignalAvailable => signal != null;

    private void Awake()
    {
        signal = signalAsset ? JsonUtility.FromJson<SignalRecording>(signalAsset.text) : null;
        if (signal?.frames == null || signal.frames.Length < 2 || signal.sampleHz <= 0)
            signal = null;

        arms = model.GetComponentsInChildren<Transform>()
            .Where(part => part.name.StartsWith("Arm_", StringComparison.OrdinalIgnoreCase))
            .OrderBy(part => part.name).ToArray();
        restAngles = arms.Select(part => part.localRotation).ToArray();
        illuminated = model.GetComponentsInChildren<Renderer>()
            .Where(part => part.name.IndexOf("Signal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                part.sharedMaterials.Any(mat => mat && mat.IsKeywordEnabled("_EMISSION")))
            .ToArray();
        illuminatedColors = illuminated.Select(part =>
        {
            Material material = part.sharedMaterial;
            return material && material.HasProperty(EmissionColor)
                ? material.GetColor(EmissionColor) : new Color(0.1f, 0.8f, 0.7f);
        }).ToArray();
        colorBlock = new MaterialPropertyBlock();
        Transform graph = model.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == "NeuralCloudAnchor");
        if (graph)
        {
            foreach (Transform part in graph.GetComponentsInChildren<Transform>(true))
                part.gameObject.layer = NeuralLayer;
            NeuralNodes = graph.GetComponentsInChildren<Renderer>(true).FirstOrDefault(r => r.name == "Neural_Nodes");
        }

        nozzle = model.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == "MachNozzle");
        rings = model.GetComponentsInChildren<Renderer>(true)
            .Where(r => r.name.StartsWith("MachRing_", StringComparison.Ordinal))
            .OrderBy(r => r.name).ToArray();
        if (nozzle && rings.Length > 1)
        {
            Vector3 outward = rings[rings.Length - 1].bounds.center - nozzle.position;
            float correction = Vector3.SignedAngle(Vector3.ProjectOnPlane(-outward, Vector3.up),
                transform.forward, Vector3.up);
            model.RotateAround(transform.position, Vector3.up, correction);
            // Each ring is translated in its own parent's units, including the FBX import scale.
            tailAxis = (rings[rings.Length - 1].bounds.center - nozzle.position).normalized;
            tailAxis = transform.InverseTransformDirection(tailAxis);
        }
        ringRest = rings.Select(r => r.transform.localPosition).ToArray();
        ringScale = rings.Select(r => r.transform.localScale).ToArray();
        FlightSeed = Guid.NewGuid().GetHashCode();
        string[] args = Environment.GetCommandLineArgs();
        int seedArg = Array.IndexOf(args, "--flight-seed");
        if (seedArg >= 0 && seedArg + 1 < args.Length && int.TryParse(args[seedArg + 1], out int seed))
            FlightSeed = seed;
        random = new System.Random(FlightSeed);
        segmentStart = transform.position;
        control = DrawTarget();
        nextControl = DrawTarget();
        PrepareSegment();
        altitude = SurfaceHeight(segmentStart) + 15;
        transform.position = new Vector3(segmentStart.x, altitude, segmentStart.z);
        Vector3 initialDirection = Vector3.ProjectOnPlane(control - segmentStart, Vector3.up);
        if (initialDirection.sqrMagnitude > 0.001f) transform.rotation = Quaternion.LookRotation(initialDirection);
        Debug.Log($"NAUTILUS_FLIGHT seed={FlightSeed} rings={rings.Length} localAft={tailAxis}");
    }

    private void Update()
    {
        elapsed += Time.deltaTime;
        CurrentSignal = signal != null ? signal.Sample(elapsed) : default;
        Fly();

        for (int i = 0; i < arms.Length; i++)
        {
            float beat = Mathf.Sin(elapsed * (2.2f + CurrentSignal.pulse) - i * 0.55f);
            arms[i].localRotation = restAngles[i] * Quaternion.Euler(9 * beat + 12 * CurrentSignal.pulse,
                CurrentSignal.turn * (i % 2 == 0 ? -10 : 10), beat * 4);
        }
        for (int i = 0; i < illuminated.Length; i++)
        {
            illuminated[i].GetPropertyBlock(colorBlock);
            colorBlock.SetColor(EmissionColor, illuminatedColors[i] * (0.45f + 1.9f * CurrentSignal.glow));
            illuminated[i].SetPropertyBlock(colorBlock);
        }
        AnimateExhaust();
    }

    private Vector3 DrawTarget()
    {
        TargetsDrawn++;
        double x = BornFlightSampler.Quantile(random.NextDouble(), elapsed * BornFlightSampler.XBeat);
        double z = BornFlightSampler.Quantile(random.NextDouble(), elapsed * BornFlightSampler.ZBeat + Math.PI / 2);
        return new Vector3((float)((x - 0.5) * BornFlightSampler.Width), 0,
            (float)((z - 0.5) * BornFlightSampler.Depth));
    }

    private void PrepareSegment()
    {
        segmentStart.y = 0;
        segmentEnd = (control + nextControl) * 0.5f;
        segmentLength = Mathf.Max(1f, Vector3.Distance(segmentStart, control) + Vector3.Distance(control, segmentEnd));
    }

    private static float SurfaceHeight(Vector3 point)
    {
        Vector3 origin = new Vector3(point.x, 160, point.z);
        return Physics.SphereCast(origin, 4, Vector3.down, out RaycastHit hit, 220, 1,
            QueryTriggerInteraction.Ignore) ? hit.point.y : 0;
    }

    private void Fly()
    {
        float distance = Time.deltaTime * Mathf.Clamp(speed, 3f, 7f) * (0.85f + 0.30f * CurrentSignal.pulse);
        progress += distance / segmentLength;
        while (progress >= 1)
        {
            float remaining = (progress - 1) * segmentLength;
            segmentStart = segmentEnd;
            control = nextControl;
            nextControl = DrawTarget();
            PrepareSegment();
            progress = remaining / segmentLength;
        }
        Vector3 a = Vector3.Lerp(segmentStart, control, progress);
        Vector3 b = Vector3.Lerp(control, segmentEnd, progress);
        Vector3 position = Vector3.Lerp(a, b, progress);
        Vector3 tangent = (b - a).normalized;
        float ground = SurfaceHeight(position);
        float ahead = SurfaceHeight(position + tangent * 5);
        float desired = Mathf.Max(ground, ahead) + 15 + 2 * Mathf.Sin(elapsed * 0.17f);
        float previousHeight = altitude;
        altitude = Mathf.Max(ground + 12, Mathf.SmoothDamp(altitude, desired, ref verticalSpeed, 0.8f));
        position.y = altitude;
        GroundClearance = altitude - ground;
        transform.position = position;
        if (tangent.sqrMagnitude < 0.001f) return;
        tangent.y = Mathf.Clamp((altitude - previousHeight) / Mathf.Max(distance, 0.001f), -0.32f, 0.32f);
        Quaternion heading = Quaternion.LookRotation(tangent) * Quaternion.Euler(0, 0, -12 * CurrentSignal.turn);
        transform.rotation = Quaternion.Slerp(transform.rotation, heading, 1 - Mathf.Exp(-4 * Time.deltaTime));
    }

    private void AnimateExhaust()
    {
        exhaustPhase = Mathf.Repeat(exhaustPhase + Time.deltaTime * (1.4f + CurrentSignal.pulse), 1);
        Vector3 aft = transform.TransformDirection(tailAxis);
        for (int i = 0; i < rings.Length; i++)
        {
            Transform ring = rings[i].transform;
            float wave = Mathf.Sin(2 * Mathf.PI * (exhaustPhase - 0.18f * i));
            ring.localPosition = ringRest[i] + ring.parent.InverseTransformVector(aft * (0.12f * wave));
            ring.localScale = ringScale[i] * (1 + 0.085f * wave);
            float glow = (0.74f + 0.24f * wave + 0.34f * CurrentSignal.glow) * (1f - i * 0.08f);
            Color flame = Color.Lerp(new Color(0.52f, 0.94f, 1f), new Color(0.21f, 0.44f, 1f), i / 4f);
            rings[i].GetPropertyBlock(colorBlock);
            colorBlock.SetColor("_Color", flame * glow);
            colorBlock.SetColor(EmissionColor, flame * (glow * 2.6f));
            rings[i].SetPropertyBlock(colorBlock);
        }
    }
}
