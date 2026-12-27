using UnityEngine;

public sealed class MountainWind : MonoBehaviour
{
    public AudioSource output;
    private AudioClip sound;

    private void Start()
    {
        const int rate = 22050;
        const int seconds = 8;
        var samples = new float[rate * seconds];
        var noise = new System.Random(7103);
        float slow = 0, fast = 0;
        for (int i = 0; i < samples.Length; i++)
        {
            float white = (float)noise.NextDouble() * 2 - 1;
            slow += (white - slow) * 0.03f;
            fast += (white - fast) * 0.26f;
            float time = i / (float)rate;
            float gust = 0.57f + 0.27f * Mathf.Sin(Mathf.PI * time / 4);
            float edge = Mathf.Clamp01(Mathf.Min(time, seconds - time) * 4);
            samples[i] = (slow * gust + (fast - slow) * 0.18f) * edge;
        }
        sound = AudioClip.Create("Ravine wind and stream", samples.Length, 1, rate, false);
        sound.SetData(samples, 0);
        output.clip = sound;
        output.loop = true;
        output.spatialBlend = 0;
        output.Play();
    }

    private void OnDestroy() { if (sound) Destroy(sound); }
}
