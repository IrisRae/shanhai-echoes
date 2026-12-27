Shader "Shanhai/FoliageCutout"
{
    Properties
    {
        _Color ("Tint", Color) = (1,1,1,1)
        _MainTex ("Leaf card", 2D) = "white" {}
        _BumpMap ("Normal", 2D) = "bump" {}
        _Cutoff ("Alpha threshold", Range(0,1)) = 0.38
        _Glossiness ("Smoothness", Range(0,1)) = 0.08
        _Metallic ("Metallic", Range(0,1)) = 0
        _RoughnessMap ("Roughness", 2D) = "white" {}
        _OcclusionMap ("Occlusion", 2D) = "white" {}
        _HasRoughnessMap ("Use roughness", Float) = 0
        _Mineral ("Mineral pigment", Range(0,1)) = 1
        _GoldRim ("Gold rim", Range(0,2)) = .35
    }
    SubShader
    {
        Tags { "RenderType"="TransparentCutout" "Queue"="AlphaTest" }
        Cull Off
        AlphaToMask On
        LOD 200
        CGPROGRAM
        #pragma surface surf Standard alphatest:_Cutoff keepalpha addshadow fullforwardshadows nofog finalcolor:mist dithercrossfade vertex:sway
        #pragma multi_compile_instancing
        #include "ShanhaiFog.cginc"
        sampler2D _RoughnessMap, _OcclusionMap;
        half _HasRoughnessMap, _Mineral, _GoldRim;
        #pragma target 3.0
        sampler2D _MainTex, _BumpMap;
        fixed4 _Color;
        half _Glossiness, _Metallic;
        void sway(inout appdata_full v)
        {
            float3 world = mul(unity_ObjectToWorld, v.vertex).xyz;
            float weight = saturate(v.texcoord.y);
            float phase = _Time.y * 3.14159265 + dot(world.xz, float2(.19, .11));
            float3 shift = float3(sin(phase), 0, cos(phase) * .55) * (.03 * weight * weight);
            v.vertex.xyz += mul((float3x3)unity_WorldToObject, shift);
        }
        struct Input
        {
            float2 uv_MainTex;
            float3 worldPos;
            float2 uv_BumpMap;
            fixed facing : VFACE;
        };
        void surf(Input input, inout SurfaceOutputStandard output)
        {
            fixed4 leaf = tex2D(_MainTex, input.uv_MainTex);
            output.Albedo = leaf.rgb * lerp(half3(1,1,1), _Color.rgb, 0.38);
            // Leaves lean towards malachite green with a trace of azurite in the shadows.
            half3 mineral = lerp(_ShanhaiMineralB.rgb, _ShanhaiMineralA.rgb, .14);
            half3 base = output.Albedo;
            ShanhaiMineral(output.Albedo, mineral, .22);
            output.Albedo = lerp(base, output.Albedo, _Mineral);
            output.Normal = UnpackNormal(tex2D(_BumpMap, input.uv_BumpMap));
            output.Normal *= input.facing > 0 ? 1 : -1;
            output.Metallic = _Metallic;
            output.Smoothness = lerp(_Glossiness, 1-tex2D(_RoughnessMap,input.uv_MainTex).r, _HasRoughnessMap);
            output.Occlusion = tex2D(_OcclusionMap,input.uv_MainTex).r;
            output.Emission = output.Albedo * .16 + ShanhaiGoldRim(input.worldPos, output.Normal, _GoldRim);
            output.Alpha = leaf.a;
        }
        void mist(Input i, SurfaceOutputStandard o, inout fixed4 color) { ShanhaiFog(i.worldPos,color); }
        ENDCG
    }
    Fallback "Transparent/Cutout/Diffuse"
}
