Shader "Shanhai/TerrainSplat"
{
    Properties
    {
        _Color ("Tint", Color) = (1,1,1,1)
        _MainTex ("Moss", 2D) = "white" {}
        _Splat1 ("Soil", 2D) = "white" {}
        _Splat2 ("Rock", 2D) = "white" {}
        _BumpMap ("Normal", 2D) = "bump" {}
        _Glossiness ("Smoothness", Range(0,1)) = 0.1
        _Metallic ("Metallic", Range(0,1)) = 0
        _RoughnessMap ("Roughness", 2D) = "white" {}
        _SoilRoughness ("Soil roughness", 2D) = "white" {}
        _RockRoughness ("Rock roughness", 2D) = "white" {}
        _OcclusionMap ("Occlusion", 2D) = "white" {}
        _HasRoughnessMap ("Use roughness", Float) = 0
        _Mineral ("Mineral pigment", Range(0,1)) = 1
        _GoldRim ("Gold rim", Range(0,2)) = 1
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 220
        CGPROGRAM
        #pragma surface surf Standard fullforwardshadows nofog finalcolor:mist dithercrossfade
        #pragma multi_compile_instancing
        #include "ShanhaiFog.cginc"
        sampler2D _RoughnessMap, _SoilRoughness, _RockRoughness, _OcclusionMap;
        half _HasRoughnessMap, _Mineral, _GoldRim;
        #pragma target 3.0
        sampler2D _MainTex, _Splat1, _Splat2, _BumpMap;
        fixed4 _Color;
        half _Glossiness, _Metallic;
        struct Input
        {
            float2 uv_MainTex;
            float3 worldPos;
            float2 uv_BumpMap;
            fixed4 color : COLOR;
            float3 worldNormal;
            INTERNAL_DATA
        };
        void surf(Input input, inout SurfaceOutputStandard output)
        {
            half3 w = max(input.color.rgb, half3(0.0001, 0.0001, 0.0001));
            w /= dot(w, half3(1, 1, 1));
            float3 worldNormal = normalize(WorldNormalVector(input, float3(0,0,1)));
            float slope = 1 - smoothstep(.805, .833, worldNormal.y);
            w = lerp(w, half3(0,0,1), slope);
            fixed3 foliage = tex2D(_MainTex, input.uv_MainTex).rgb;
            fixed3 soil = tex2D(_Splat1, input.uv_MainTex).rgb;
            fixed3 rock = tex2D(_Splat2, input.uv_MainTex).rgb;
            output.Albedo = (w.r * foliage + w.g * soil + w.b * rock) * lerp(half3(1,1,1), _Color.rgb, 0.20);
            // Moss takes malachite, bare rock takes azurite, soil keeps its warm ochre.
            half3 mineral = w.r * _ShanhaiMineralB.rgb + w.b * _ShanhaiMineralA.rgb + w.g * half3(.62,.56,.44);
            half3 base = output.Albedo;
            ShanhaiMineral(output.Albedo, mineral, .06);
            output.Albedo = lerp(base, output.Albedo, _Mineral);
            output.Normal = UnpackNormal(tex2D(_BumpMap, input.uv_BumpMap));
            output.Metallic = _Metallic;
            half3 roughness = half3(tex2D(_RoughnessMap,input.uv_MainTex).r,
                tex2D(_SoilRoughness,input.uv_MainTex).r, tex2D(_RockRoughness,input.uv_MainTex).r);
            output.Smoothness = 1 - dot(roughness, w);
            output.Occlusion = tex2D(_OcclusionMap,input.uv_MainTex).r;
            output.Emission = ShanhaiGoldRim(input.worldPos, worldNormal, _GoldRim);
            output.Alpha = 1;
        }
        void mist(Input i, SurfaceOutputStandard o, inout fixed4 color) { ShanhaiFog(i.worldPos,color); }
        ENDCG
    }
    Fallback "Diffuse"
}
