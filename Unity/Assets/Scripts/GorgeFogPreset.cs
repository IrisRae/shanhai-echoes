using UnityEngine;

[CreateAssetMenu(menuName = "Shanhai/Gorge fog preset")]
public sealed class GorgeFogPreset : ScriptableObject
{
    [Min(0)] public float density = .0015f;
    public float height = 2f;
    [Min(0)] public float heightFalloff = .12f;
    public Color tint = new Color32(168, 182, 180, 255);
}
