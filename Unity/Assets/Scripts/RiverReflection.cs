using UnityEngine;

[RequireComponent(typeof(Renderer))]
public sealed class RiverReflection : MonoBehaviour
{
    public Camera viewer;
    private Camera mirror;
    private RenderTexture reflection;
    private MaterialPropertyBlock properties;
    private bool reflecting;

    private void OnWillRenderObject()
    {
        Camera source = Camera.current;
        if (reflecting || source != viewer || source.stereoEnabled) return;

        if (!mirror)
        {
            var rig = new GameObject("River reflection camera") { hideFlags = HideFlags.HideAndDontSave };
            mirror = rig.AddComponent<Camera>();
            mirror.enabled = false;
        }
        int height = Mathf.Clamp(source.pixelHeight / 3, 144, 360);
        int width = Mathf.RoundToInt(height * source.aspect);
        if (!reflection || reflection.height != height || reflection.width != width)
        {
            if (reflection) Destroy(reflection);
            reflection = new RenderTexture(width, height, 16, RenderTextureFormat.DefaultHDR)
                { name = "River reflection", hideFlags = HideFlags.DontSave };
        }

        mirror.CopyFrom(source);
        mirror.enabled = false;
        mirror.allowMSAA = false;
        mirror.useOcclusionCulling = false;
        mirror.depthTextureMode = DepthTextureMode.None;
        mirror.cullingMask = source.cullingMask & ~(1 << gameObject.layer);
        mirror.targetTexture = reflection;
        Vector3 plane = GetComponent<Renderer>().bounds.center;
        var flip = Matrix4x4.identity;
        flip.m11 = -1;
        flip.m13 = 2 * plane.y;
        Vector3 reflectedEye = flip.MultiplyPoint(source.transform.position);
        mirror.transform.SetPositionAndRotation(reflectedEye, source.transform.rotation);
        mirror.worldToCameraMatrix = source.worldToCameraMatrix * flip;
        Vector3 clipPoint = mirror.worldToCameraMatrix.MultiplyPoint(plane + Vector3.up * .05f);
        Vector3 clipNormal = mirror.worldToCameraMatrix.MultiplyVector(Vector3.up).normalized;
        mirror.projectionMatrix = source.CalculateObliqueMatrix(
            new Vector4(clipNormal.x, clipNormal.y, clipNormal.z, -Vector3.Dot(clipPoint, clipNormal)));

        bool oldCulling = GL.invertCulling;
        reflecting = true;
        try
        {
            GL.invertCulling = !oldCulling;
            mirror.Render();
        }
        finally
        {
            GL.invertCulling = oldCulling;
            reflecting = false;
        }
        properties ??= new MaterialPropertyBlock();
        var surface = GetComponent<Renderer>();
        surface.GetPropertyBlock(properties);
        properties.SetTexture("_PlanarReflection", reflection);
        properties.SetFloat("_HasPlanarReflection", 1);
        surface.SetPropertyBlock(properties);
    }

    private void OnDisable()
    {
        if (mirror) Destroy(mirror.gameObject);
        if (reflection) Destroy(reflection);
        if (properties == null) return;
        var surface = GetComponent<Renderer>();
        surface.GetPropertyBlock(properties);
        properties.SetFloat("_HasPlanarReflection", 0);
        surface.SetPropertyBlock(properties);
    }
}
