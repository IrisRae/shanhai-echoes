#ifndef SHANHAI_MIST_INCLUDED
#define SHANHAI_MIST_INCLUDED
float _ShanhaiFogHeight, _ShanhaiFogHeightFalloff, _ShanhaiFogDensity;
float4 _ShanhaiFogColor;
float4 _ShanhaiMineralA, _ShanhaiMineralB, _ShanhaiGold;
float _ShanhaiMineralAmount, _ShanhaiGoldAmount;
float3 _ShanhaiSunDirection;

// Mineral pigment: the albedo luminance drives the painted colour, so texture detail
// survives while dark foliage and rock are lifted towards azurite (A) or malachite (B).
inline void ShanhaiMineral(inout half3 albedo, half3 mineral, float lift)
{
    float lum = dot(albedo, float3(.299, .587, .114));
    albedo = lerp(albedo, mineral * (lift + lum * 2.2), _ShanhaiMineralAmount);
}

// Gold-leaf rim: only on sun-facing crests and cliffs seen at a grazing angle, never on
// flat ground, so the gold reads as outlining rather than as a wash.
inline half3 ShanhaiGoldRim(float3 worldPos, float3 worldNormal, float amount)
{
    float3 n = normalize(worldNormal);
    float3 view = normalize(_WorldSpaceCameraPos - worldPos);
    float fresnel = pow(1.0 - saturate(dot(n, view)), 5.0);
    float sunlit = saturate(dot(n, _ShanhaiSunDirection));
    float steep = saturate(1.0 - n.y);
    return _ShanhaiGold.rgb * (fresnel * steep * (.15 + .85 * sunlit) * _ShanhaiGoldAmount * amount);
}

inline void ShanhaiFog(float3 worldPos, inout fixed4 color)
{
    float3 ray = worldPos - _WorldSpaceCameraPos;
    float h0 = max(0.0, _WorldSpaceCameraPos.y - _ShanhaiFogHeight);
    float h1 = max(0.0, worldPos.y - _ShanhaiFogHeight);
    float k = max(0.001, _ShanhaiFogHeightFalloff);
    float spread = k * abs(h1 - h0);
    float column = exp(-k * min(h0, h1)) * (spread < .001 ? 1.0 : (1.0 - exp(-spread)) / max(spread, .001));
    float distance = length(ray);
    float aerial = smoothstep(90.0, 460.0, distance) * .84;
    float haze = 1.0 - (1.0 - aerial) * exp(-distance * _ShanhaiFogDensity * column);
    #ifdef UNITY_PASS_FORWARDADD
        color.rgb *= 1.0 - saturate(haze);
    #else
        float glow = pow(saturate(dot(normalize(ray), _ShanhaiSunDirection)), 6.0) * _ShanhaiGoldAmount * .45;
        half3 mist = lerp(_ShanhaiFogColor.rgb, _ShanhaiGold.rgb, glow);
        color.rgb = lerp(color.rgb, mist, saturate(haze));
    #endif
}
#endif
