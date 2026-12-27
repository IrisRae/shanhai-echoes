Shader "Shanhai/RiverWater"
{
    Properties
    {
        _Color ("River", Color) = (.035,.16,.155,1)
        _ReflectionColor ("Reflection tint", Color) = (.64,.83,.82,1)
        [Normal] _NormalA ("Current", 2D) = "bump" {}
        [Normal] _NormalB ("Ripples", 2D) = "bump" {}
        [HideInInspector] _PlanarReflection ("Planar reflection", 2D) = "black" {}
        [HideInInspector] _HasPlanarReflection ("Planar reflection active", Float) = 0
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #pragma multi_compile_instancing
            #include "UnityCG.cginc"
            #include "ShanhaiFog.cginc"
            sampler2D _NormalA, _NormalB, _PlanarReflection;
            float4 _Color, _ReflectionColor;
            float _HasPlanarReflection;
            struct input { float4 vertex:POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct output
            {
                float4 pos:SV_POSITION;
                float3 world:TEXCOORD0;
                float4 screen:TEXCOORD1;
                UNITY_VERTEX_OUTPUT_STEREO
            };
            output vert(input v)
            {
                output o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                o.pos = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.screen = ComputeScreenPos(o.pos);
                return o;
            }
            fixed4 frag(output i):SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(i);
                float2 uv = i.world.xz;
                float2 direction = normalize(float2(.32, 1));
                float2 ripple = UnpackNormal(tex2D(_NormalA, uv * .14 + direction * (_Time.y * .02))).xy * .36;
                ripple += UnpackNormal(tex2D(_NormalB, uv * .31 - direction * (_Time.y * .013))).xy * .24;
                float3 normal = normalize(float3(ripple.x, 1, ripple.y));
                float3 view = normalize(_WorldSpaceCameraPos - i.world);
                float reflectionWeight = .07 + .93 * pow(1 - saturate(dot(normal, view)), 4);
                float2 screen = saturate(i.screen.xy / i.screen.w + ripple * .018);
                float3 reflection = lerp(_ShanhaiFogColor.rgb * .54, tex2D(_PlanarReflection, screen).rgb, _HasPlanarReflection);
                float glint = pow(saturate(dot(normal, normalize(view + _ShanhaiSunDirection))), 84);
                fixed4 color = fixed4(lerp(_Color.rgb, reflection * _ReflectionColor.rgb, reflectionWeight)
                    + float3(.55,.38,.22) * glint, lerp(.73, .98, reflectionWeight));
                ShanhaiFog(i.world,color);
                return color;
            }
            ENDCG
        }
    }
}
