using UnityEngine;

[ExecuteAlways]
public sealed class GorgeAtmosphere : MonoBehaviour
{
    public GorgeFogPreset clear;
    public GorgeFogPreset mist;
    [Header("Mineral pigments and gold")]
    public Color mineralAzurite = new Color32(52, 104, 168, 255);
    public Color mineralMalachite = new Color32(64, 152, 112, 255);
    public Color gold = new Color32(255, 196, 92, 255);

    private void OnEnable() => Apply(false);

    public void Apply(bool misty, bool raining = false)
    {
        GorgeFogPreset preset = misty ? mist : clear;
        if (!preset) return;

        bool linear = QualitySettings.activeColorSpace == ColorSpace.Linear;
        Color tint = linear ? preset.tint.linear : preset.tint;
        float density = preset.density * (raining ? 1.65f : 1f);
        Shader.SetGlobalFloat("_ShanhaiCloudCover", raining ? 1f : misty ? .70f : 0f);
        Shader.SetGlobalFloat("_ShanhaiFogDensity", density);
        Shader.SetGlobalFloat("_ShanhaiFogHeight", preset.height);
        Shader.SetGlobalFloat("_ShanhaiFogHeightFalloff", preset.heightFalloff);
        Shader.SetGlobalColor("_ShanhaiFogColor", tint);
        // Sunny weather shows the full mineral colour and the gold rim; overcast and rain
        // keep the pigments but let the gold recede.
        Shader.SetGlobalColor("_ShanhaiMineralA", linear ? mineralAzurite.linear : mineralAzurite);
        Shader.SetGlobalColor("_ShanhaiMineralB", linear ? mineralMalachite.linear : mineralMalachite);
        Shader.SetGlobalColor("_ShanhaiGold", linear ? gold.linear : gold);
        Shader.SetGlobalFloat("_ShanhaiMineralAmount", misty ? .48f : .62f);
        Shader.SetGlobalFloat("_ShanhaiGoldAmount", raining ? .08f : misty ? .2f : .55f);
        if (RenderSettings.sun)
            Shader.SetGlobalVector("_ShanhaiSunDirection", -RenderSettings.sun.transform.forward);

        RenderSettings.fog = true;
        RenderSettings.fogMode = FogMode.Exponential;
        RenderSettings.fogDensity = density;
        RenderSettings.fogColor = preset.tint;
    }
}
