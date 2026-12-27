using System;
using UnityEngine;

[Serializable]
public sealed class Viewpoint
{
    public string name;
    public string description;
    public Vector3 position;
    public float yaw;
}

[Serializable]
public sealed class LandscapeRoute
{
    public Vector3 playerStart;
    public float playerYaw;
    public Viewpoint[] points;
    public Vector3[] flight;
    public Vector3[] tour;
    public Vector3[] bikeRoute;
    public Vector3 overlook;
    public float overlookYaw;
    public float overlookPitch;
    public bool fixedOverlook;
    public Vector3 exhibit;
    public float exhibitYaw;
    public float exhibitScale = 1;
}

[Serializable]
public sealed class LightingPreset
{
    public float[] sunRotation, sunDirection, sunColor, fogColor;
    public float sunIntensity, fogDensity, fogHeight, heightFalloff;
}

[Serializable]
public sealed class LightingManifest
{
    public LightingTable lighting;
}

[Serializable]
public sealed class LightingTable
{
    public LightingPreset sunny, mist, clear, fog, thinFog;
}

[Serializable]
public struct SignalFrame
{
    public float turn;
    public float glow;
    public float pulse;

    public static SignalFrame Lerp(SignalFrame a, SignalFrame b, float t)
    {
        return new SignalFrame
        {
            turn = Mathf.Lerp(a.turn, b.turn, t),
            glow = Mathf.Lerp(a.glow, b.glow, t),
            pulse = Mathf.Lerp(a.pulse, b.pulse, t)
        };
    }
}

[Serializable]
public sealed class SignalRecording
{
    public float sampleHz;
    public SignalFrame[] frames;

    public SignalFrame Sample(float seconds)
    {
        float sample = seconds * sampleHz;
        int current = Mathf.FloorToInt(sample);
        return SignalFrame.Lerp(frames[current % frames.Length],
            frames[(current + 1) % frames.Length], sample - current);
    }
}
