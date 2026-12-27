using System;
using UnityEngine;

public sealed class PelicanRoute : MonoBehaviour
{
    public Vector3[] points;
    public Animation player;
    public AnimationClip clip;
    public float speed = 1.245f;
    private float[] distance;
    private float elapsed;
    public bool IsCycling => player && clip && player.IsPlaying(clip.name);

    private void Awake()
    {
        distance = new float[points.Length];
        for (int i = 1; i < points.Length; i++)
            distance[i] = distance[i - 1] + Vector3.Distance(points[i], points[i - 1]);
        player.AddClip(clip, clip.name);
        player.clip = clip;
        player[clip.name].wrapMode = WrapMode.Loop;
        player.cullingType = AnimationCullingType.AlwaysAnimate;
        player.Play(clip.name);
        UpdatePose(0);
    }

    private void Update()
    {
        elapsed += Time.deltaTime;
        UpdatePose(elapsed);
    }

    private void UpdatePose(float time)
    {
        float end = distance[distance.Length - 1];
        float pass = Mathf.Repeat(time * speed, 2 * end);
        float rail = Mathf.PingPong(pass, end);
        int search = Array.BinarySearch(distance, rail);
        int i = Mathf.Clamp(search < 0 ? ~search - 1 : search, 0, points.Length - 2);
        Vector3 section = points[i + 1] - points[i];
        transform.position = Vector3.Lerp(points[i], points[i + 1], Mathf.InverseLerp(distance[i], distance[i + 1], rail));
        Vector3 tangent = section.normalized * (pass < end ? 1 : -1);
        float endDistance = Mathf.Min(rail, end - rail);
        float turn = Mathf.Clamp01(1f - endDistance / 0.54f);
        bool approachingEndpoint = (pass < end) == (rail > end * 0.5f);
        float turnAngle = (approachingEndpoint ? 90f : -90f) * turn;
        transform.rotation = Quaternion.LookRotation(tangent, Vector3.up) * Quaternion.Euler(0, turnAngle, 0);
    }
}
