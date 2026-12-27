using System;
using UnityEngine;

public sealed class NeuralThreads : MonoBehaviour
{
    [Serializable] private sealed class Edge { public int source, target; public float weight; }
    [Serializable] private sealed class FiberData { public Vector3[] endpoints; public Edge[] edges; }
    public TextAsset fibers;
    public NautilusFlight flight;
    public Material ink;
    private Mesh mesh;
    private Vector3[] endpoints;
    private Vector3[] vertices;
    private Color32[] colors;
    private float[] pulseSpeeds;
    private float nextFrame;

    private void Start()
    {
        var data = JsonUtility.FromJson<FiberData>(fibers.text);
        endpoints = data.endpoints;
        for (int i = 0; i < endpoints.Length; i++)
        {
            // The FBX root already rotates Blender's Z-up basis into world space.
            Vector3 p = endpoints[i];
            endpoints[i] = new Vector3(-p.x, p.z, p.y);
        }
        int count = endpoints.Length / 2;
        bool weighted = data.edges != null && data.edges.Length == count;
        float maximum = 0.000001f;
        if (weighted)
            foreach (var edge in data.edges) maximum = Mathf.Max(maximum, Mathf.Abs(edge.weight));
        pulseSpeeds = new float[count];
        vertices = new Vector3[endpoints.Length * 2];
        colors = new Color32[vertices.Length];
        int[] indices = new int[vertices.Length];
        Array.Copy(endpoints, vertices, endpoints.Length);
        for (int i = 0; i < count; i++)
        {
            float weight = weighted ? data.edges[i].weight : maximum * .5f;
            float strength = Mathf.Sqrt(Mathf.Abs(weight) / maximum);
            pulseSpeeds[i] = .28f + .78f * strength;
            Color pulse = Color.Lerp(weight < 0 ? new Color(.30f,.63f,.97f) : new Color(.97f,.58f,.22f),
                Color.white, .13f + .48f * strength);
            pulse.a = .35f + .65f * strength;
            var trace = new Color(.33f, .76f, .79f, .12f + .24f * strength);
            int k = 2 * i;
            colors[k] = colors[k + 1] = trace;
            colors[endpoints.Length + k] = colors[endpoints.Length + k + 1] = pulse;
        }
        for (int i = 0; i < indices.Length; i++) indices[i] = i;
        mesh = new Mesh { name = "Connectome pulse traces" };
        mesh.MarkDynamic();
        mesh.vertices = vertices;
        mesh.colors32 = colors;
        mesh.SetIndices(indices, MeshTopology.Lines, 0);
        mesh.bounds = new Bounds(Vector3.zero, Vector3.one * 4);
        gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
        gameObject.AddComponent<MeshRenderer>().sharedMaterial = ink;
    }

    private void LateUpdate()
    {
        if (Time.time < nextFrame) return;
        nextFrame = Time.time + 1f / 24;
        for (int i = 0; i < endpoints.Length; i += 2)
        {
            float t = Mathf.Repeat(Time.time * pulseSpeeds[i / 2] + i * 0.117f + flight.CurrentSignal.pulse * 0.15f, 1);
            vertices[i + endpoints.Length] = Vector3.Lerp(endpoints[i], endpoints[i + 1], t);
            vertices[i + endpoints.Length + 1] = Vector3.Lerp(endpoints[i], endpoints[i + 1], Mathf.Min(1, t + 0.15f));
        }
        mesh.vertices = vertices;
    }

    private void OnDestroy() { if (mesh) Destroy(mesh); }
}
