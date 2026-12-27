Shader "Shanhai/LandscapeSurface"
{
    Properties
    {
        _Color ("Tint", Color) = (1,1,1,1)
        _MainTex ("Albedo", 2D) = "white" {}
        _BumpMap ("Normal", 2D) = "bump" {}
        _RoughnessMap ("Roughness", 2D) = "white" {}
        _OcclusionMap ("Occlusion", 2D) = "white" {}
        _HasRoughnessMap ("Use roughness", Float) = 0
        _Glossiness ("Smoothness", Range(0,1)) = 0.3
        _Metallic ("Metallic", Range(0,1)) = 0
        _TextureTint ("Texture tint strength", Range(0,1)) = 1
        _TextureRect ("Atlas sample rectangle", Vector) = (0,0,1,1)
        _UseTextureRect ("Use atlas rectangle", Float) = 0
        _Patina ("Weathered bronze", Range(0,1)) = 0
        _UseWorldTimber ("Timber UV per metre", Float) = 0
        _Fill ("Diffuse fill", Range(0,0.15)) = 0
        _Mineral ("Mineral pigment", Range(0,1)) = 0
        _GoldRim ("Gold rim", Range(0,2)) = 0
        [HDR] _EmissionColor ("Light emission", Color) = (0,0,0,1)
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        CGPROGRAM
        #pragma surface surf Standard fullforwardshadows nofog finalcolor:mist dithercrossfade
        #pragma target 3.0
        #pragma multi_compile_instancing
        #include "ShanhaiFog.cginc"
        sampler2D _MainTex, _BumpMap, _RoughnessMap, _OcclusionMap;
        fixed4 _Color;
        half4 _EmissionColor;
        half _Metallic, _Glossiness, _HasRoughnessMap;
        half _TextureTint, _UseTextureRect, _Patina, _UseWorldTimber, _Fill, _Mineral, _GoldRim;
        float4 _TextureRect;
        struct Input { float2 uv_MainTex; float3 worldPos; };
        void surf(Input i, inout SurfaceOutputStandard o)
        {
            float2 baseUV = lerp(i.uv_MainTex, i.worldPos.zx, _UseWorldTimber);
            float2 uv = lerp(baseUV, _TextureRect.xy + frac(baseUV) * _TextureRect.zw, _UseTextureRect);
            o.Albedo = tex2D(_MainTex,uv).rgb * lerp(half3(1,1,1), _Color.rgb, _TextureTint);
            float corrosion = smoothstep(0.20,0.72, sin(i.worldPos.x*6.3 + sin(i.worldPos.z*4.7)) *
                sin(i.worldPos.y*8.1 + i.worldPos.z*2.6)) * _Patina;
            o.Albedo = lerp(o.Albedo, half3(.075,.24,.16), corrosion);
            // Peaks take azurite, lower slopes take malachite, as in a blue-green scroll.
            half3 mineral = lerp(_ShanhaiMineralB.rgb, _ShanhaiMineralA.rgb, saturate((i.worldPos.y - 3.0) / 26.0));
            half3 base = o.Albedo;
            ShanhaiMineral(o.Albedo, mineral, .10);
            o.Albedo = lerp(base, o.Albedo, _Mineral);
            o.Metallic = lerp(_Metallic, .12, corrosion);
            o.Smoothness = lerp(lerp(_Glossiness,1-tex2D(_RoughnessMap,uv).r,_HasRoughnessMap), .24, corrosion);
            o.Occlusion = tex2D(_OcclusionMap,uv).r;
            o.Normal = UnpackNormal(tex2D(_BumpMap,uv));
            o.Emission = _EmissionColor.rgb + o.Albedo * _Fill + ShanhaiGoldRim(i.worldPos, o.Normal, _GoldRim);
            o.Alpha = 1;
        }
        void mist(Input i, SurfaceOutputStandard o, inout fixed4 color) { ShanhaiFog(i.worldPos,color); }
        ENDCG
    }
    Fallback "Diffuse"
}
