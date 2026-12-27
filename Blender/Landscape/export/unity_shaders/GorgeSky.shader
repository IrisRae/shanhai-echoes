Shader "Shanhai/GorgeSky"
{
    Properties { _Zenith ("Zenith", Color) = (0.051,0.188,0.352,1) }
    SubShader
    {
        Tags { "Queue"="Background" "RenderType"="Background" "PreviewType"="Skybox" }
        Cull Off ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "UnityCG.cginc"
            float4 _Zenith, _ShanhaiFogColor, _ShanhaiGold;
            float3 _ShanhaiSunDirection;
            float _ShanhaiCloudCover, _ShanhaiGoldAmount;
            float cloudHash(float2 p) { return frac(sin(dot(p, float2(31.7, 147.3))) * 4375.13); }
            float cloudNoise(float2 p)
            {
                float2 i = floor(p), f = frac(p);
                f = f * f * (3.0 - 2.0 * f);
                return lerp(lerp(cloudHash(i), cloudHash(i+float2(1,0)), f.x),
                    lerp(cloudHash(i+float2(0,1)), cloudHash(i+1), f.x), f.y);
            }
            struct input { float4 vertex:POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct output { float4 pos:SV_POSITION; float3 dir:TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };
            output vert(input v)
            {
                output o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                o.pos=UnityObjectToClipPos(v.vertex); o.dir=v.vertex.xyz; return o;
            }
            fixed4 frag(output p):SV_Target
            {
                float3 d=normalize(p.dir);
                // The horizon keeps the warm tone of aged silk, the zenith takes azurite.
                float3 horizon = lerp(_ShanhaiFogColor.rgb, float3(.93,.86,.70), .32);
                float blend = smoothstep(-.035, .38, d.y);
                float3 sky = lerp(horizon, _Zenith.rgb, blend);
                float alignment = dot(d, _ShanhaiSunDirection);
                float halo = smoothstep(.86, 1, alignment) * .16;
                float disc = smoothstep(.99965, .99982, alignment) * .9;
                sky += float3(1,.78,.42) * (halo + disc) * (1.0 - _ShanhaiCloudCover * .8) * lerp(.6, 1.0, _ShanhaiGoldAmount);
                if (_ShanhaiCloudCover > 0)
                {
                    float2 uv = d.xz / (max(d.y, 0.0) + .22) + _Time.y * float2(.003,.001);
                    float field = .65 * cloudNoise(uv * 2.4) + .35 * cloudNoise(uv * 5.0);
                    float3 cloud = lerp(float3(.34,.39,.42), float3(.90,.86,.76), field);
                    cloud *= lerp(1.15,.80,_ShanhaiCloudCover);
                    sky = lerp(sky, cloud, _ShanhaiCloudCover * smoothstep(-.025,.18,d.y));
                }
                return float4(sky, 1);
            }
            ENDCG
        }
    }
}
