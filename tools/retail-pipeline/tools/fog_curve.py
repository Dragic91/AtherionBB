"""How much of the land shows at each distance, by the shipping source itself: near land, the hand-off at the full terrain's far clip, far land out to its reach. No client.

  python -I pipeline/tools/fog_curve.py            the whole walk, then every mutation below
  python -I pipeline/tools/fog_curve.py --quick    every tenth row

Retail (0x1014534d0, 0x1005b7550, terrain.bls, terrainlow.bls) has one fog, read by near land and low mesh alike, which ends at the true far clip on a map holding MPHD 0x100; a map without it holds the far clip at 1300 and its fog closes there.

Nothing of the sums is written here. Each expression is cut out of the C++ and HLSL as they stand and evaluated by the small parser below: the five programs' factors and the constants each one is given; DayNight's far clip, the row's start, per yard and rate; CalcFogRate, the override, under water; the composite's mix; the volume's densities. So a changed line is what gets measured.
The rows: every LightData (density, scaler) pair of retail's table, at the nearest fog end it is seen with, stock's whole range of rates, each with four overrides, in and out of water, at all ten levels, with far land and without.

A row fails where:
  land shows more farther away than nearer: the composite's share, the volume over the land at its most (no height falloff, the one thing here that is a model: CGxD3d11Froxel.cpp's integral on a level ray)
  a program's factor differs from another's at the same distance, with the constants it is given: so a step at the hand-off
  with far land: the fog does not end at the reach, or start before its end, or its slope at the start is not the row's density (retail's exp), or land shows at the reach, or land is not gone in the composite at the sky's colour
  with none: land shows at the far clip, or the fog passes it
  under water land shows more than in the air; under an override any shows past its end
The owner's far air (ledger LR39) is a named rule beside retail's, not a loosening of it: every row above still reads what retail's row and formula do, far_air_faults below holds the new curve to limits of its own, fixed before its first client read. It fails where: a row's air is not the row's under 200 yards past its start; a clear row at the owner's reach does not leave its share at 1300, 2000, 4000 and 7000 yards; land shows more farther away, or at the reach; a heavy row or rain keeps too little of what it means; a script's fog, liquid, a retail fog list keep it; what is drawn after the composite reads another curve; the switch is not gated.
Then it changes the source, a copy in memory, one line at a time, and runs the same walk on a sample of rows: every mutation must be caught. If one passes, the check proves nothing and this fails. If a line is not there to mutate, this fails too.
"""
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "client")
MAPLOW = "WoW/Source/WorldClient/MapLowDetail.cpp"
FAROBJ = "WoW/Source/WorldClient/MapFarObjects.cpp"
CHUNK = "WoW/Source/WorldClient/Retail/MapRenderChunkRetail.cpp"
CHUNK_CONSTANTS = "WoW/Source/WorldClient/MapRenderChunk.cpp"
MAPOBJ = "WoW/Source/WorldClient/Retail/MapObjRetail.cpp"
CLUTTER = "WoW/Source/WorldClient/RetailClutter.cpp"
COMPOSITE = "Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11LuxVelum.cpp"
# LR49 moved the composite's fog over land into one text shared with the see-through programs, GX_FOG_COMPOSE_HLSL (ledger LR52 repoints this proof at it)
GXH = "Engine/Source/Gx/GxLuxVelum.h"
LUX = "WoW/Source/WorldClient/Retail/LuxVelum.cpp"
DAYNIGHT = "WoW/Source/WorldClient/DayNight.cpp"
FRAME = "WoW/Source/Ui/WorldFrame.cpp"
QUALITY = "WoW/Source/Retail/Core/GraphicsQuality.cpp"
FROXEL = "Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11Froxel.cpp"
RETAILFOG = "WoW/Source/WorldClient/Retail/RetailFog.cpp"
M2RENDER = "Engine/Source/Model2/Retail/M2RetailRender.cpp"
DAYNIGHT_RENDER = "WoW/Source/WorldClient/DayNightRender.cpp"
WORLD = "WoW/Source/WorldClient/World.cpp"
WATER = "WoW/Source/LiquidSystem/Retail/MaterialWaterRetail.cpp"
SHADER_EFFECT = "Engine/Source/ShaderEffect/ShaderEffect.cpp"
M2SCENE = "Engine/Source/Model2/CM2SceneRender.cpp"
PARAM = "WoW/Source/WorldClient/WorldParam_CVar.cpp"
FILES = [PARAM, GXH, MAPLOW, FAROBJ, CHUNK, CHUNK_CONSTANTS, MAPOBJ, CLUTTER, COMPOSITE, LUX, DAYNIGHT, FRAME, QUALITY, FROXEL, RETAILFOG, M2RENDER, DAYNIGHT_RENDER, WORLD, SHADER_EFFECT, M2SCENE, WATER]

OVERRIDES = [None, (50.0, 0.0), (200.0, 0.25), (800.0, 0.5), (3000.0, 0.8)]
STOCK_RATES = [1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
STOCK_MULTS = [0.0, 0.25, 0.5, 0.8, 1.0]

# one line changed in a copy of the source: each must make the walk fail
# Retail's View Distance rows, 0x1037fc7f0, levels 1 to 10, read in IDA for ledger LR52: farClip (= horizonClip) and horizonStart. Data, not the source: the source is held to them
RETAIL_FAR_CLIP = (1500.0, 2000.0, 3000.0, 5000.0, 6000.0, 6000.0, 7000.0, 8000.0, 8000.0, 10000.0)
RETAIL_HORIZON_START = (400.0, 600.0, 800.0, 1000.0, 1400.0, 1700.0, 1900.0, 2400.0, 3000.0, 4000.0)


def retail_fog_end(level):
    """Retail's fog end on a far land map: its view's +1212, 0x1014577e0's min(horizonStart, farClip - 66.67) clamped to 400 .. 6000 (0x1013F56E0), passed to DayNight's +68 by 0x1014534d0"""
    return min(max(min(RETAIL_HORIZON_START[level], RETAIL_FAR_CLIP[level] - 66.666664), 400.0), 6000.0)


MUTATIONS = [
    # the owner's far air, ledger LR39
    ("far air: the old values, a clear row at its own rate", DAYNIGHT, "static const float kFarAirClear = 0.35f;", "static const float kFarAirClear = 22.0f;"),
    ("far air: at stock's clearest density, LR19's 35, 19, 2.2", DAYNIGHT, "static const float kFarAirClear = 0.35f;", "static const float kFarAirClear = 1.5f;"),
    ("far air: the near air under the composite's factor gone", GXH, "const float visible = air * GxEngineFogShowing(", "const float visible = GxEngineFogShowing("),
    ("far air: the near air not over the scene", GXH, "scene = k.farFogColor.w > 0.5 ? scene : lerp(k.fogColorDisplay.rgb, scene, air);", ""),
    ("far air: the scene taken to another colour", GXH, "scene = k.farFogColor.w > 0.5 ? scene : lerp(k.fogColorDisplay.rgb, scene, air);", "scene = k.farFogColor.w > 0.5 ? scene : lerp(k.farFogColor.rgb, scene, air);"),
    ("far air: the near air twice with water in view", GXH, "scene = k.farFogColor.w > 0.5 ? scene : lerp(k.fogColorDisplay.rgb, scene, air);", "scene = lerp(k.fogColorDisplay.rgb, scene, air);"),
    ("far air: water by its floor's air, none laid before it", WORLD, "LuxVelumNearAirBeforeWater();", ""),
    ("far air: the pass before the water by another air", COMPOSITE, "return float4(cFog.rgb, 1.0 - NearAir(z));", "return float4(cFog.rgb, 1.0 - NearAir(0.5 * z));"),
    ("far air: the knee short, a thinner near air", DAYNIGHT, "static const float kFarAirKnee = 300.0f;", "static const float kFarAirKnee = 150.0f;"),
    ("far air: the knee's turn inside the near air", DAYNIGHT, "static const float kFarAirKneeSoft = 100.0f;", "static const float kFarAirKneeSoft = 200.0f;"),
    ("far air: no near air at all", DAYNIGHT, "s_farAirNearYard = (row > rate ? row - rate : 0.0f) / span * DayNight::FogAltitudeShare();", "s_farAirNearYard = 0.0f;"),
    ("far air: the near air whole on a flyer", DAYNIGHT, "s_farAirNearYard = (row > rate ? row - rate : 0.0f) / span * DayNight::FogAltitudeShare();", "s_farAirNearYard = (row > rate ? row - rate : 0.0f) / span;"),
    ("far air: the far land's end a line, under stock's lowest", DAYNIGHT, "    return wet > lowest ? wet : lowest;", "    return wet;"),
    ("far air: a heavy row thinned as a clear one", DAYNIGHT, "const float clear = clearDensity * heavy * heavy * heavy * span * 0.0005f;", "const float clear = clearDensity * span * 0.0005f;"),
    ("far air: rain thinned as clear air", DAYNIGHT, "const float wet = clear + storm * fmaxf(kFarAirStorm * row - clear, 0.0f);", "const float wet = clear;"),
    ("far air: thicker than the row's own", DAYNIGHT, "const float rate = flyer + ((goal < flyer ? goal : flyer) - flyer) * s_farAirShare;", "const float rate = flyer + (goal - flyer) * s_farAirShare;"),
    ("far air: under a script's fog", DAYNIGHT, "        // Not in the original: a script's fog is the script's: no far air (below)\n        s_farAirShare = 0.0f;\n        s_farAirNearYard = 0.0f;\n        CShaderEffect::s_farAir.x = 0.0f;\n", ""),
    ("far air: under liquid", DAYNIGHT, "const bool under = World::SceneCamLiquidStatus(nullptr) != 0;", "const bool under = false;"),
    ("far air: a dip under water takes the share, seconds to come back", DAYNIGHT, "    } else if (!under) {", "    } else if (under) {\n        s_farAirShare = 0.0f;\n    } else {"),
    ("far air: a long frame sets the share whatever the target", DAYNIGHT, "s_farAirShare += (target - s_farAirShare) * follow;", "s_farAirShare = info.m_deltaSec > 1.0f ? 1.0f : s_farAirShare + (target - s_farAirShare) * follow;"),
    ("far air: a long frame not at once", DAYNIGHT, "const float follow = switched || info.m_deltaSec > 1.0f ? 1.0f : 1.0f - exp(-info.m_deltaSec / kFarAirFollow);", "const float follow = 1.0f - exp(-info.m_deltaSec / kFarAirFollow);"),
    ("far air: sand with no fog clear", DAYNIGHT, "const float goal = FarAirRateOf(row, span, storm, clearDensity);", "const float goal = FarAirRateOf(row, span, info.m_stormBlend, clearDensity);"),
    ("far air: the mirror with no near air", WORLD, "DayNight::FarAirMirror(true);", ""),
    ("far water in the minimap's colour again (LR51)", MAPLOW, "    albedo = lerp(albedo, cFarSea.rgb, nrm.w * cFarSea.w);", ""),
    ("far water in the river's colour (LR51)", MAPLOW, "const CImVector& deep = info->m_bands.m_waterColors[1];", "const CImVector& deep = info->m_bands.m_waterColors[3];"),
    ("far water's colour off as it ships (LR51)", MAPLOW, '0 (LR51)", "1");', '0 (LR51)", "0");'),
    ("far air: the floor through near water by the thin air", WATER, 'text.insert(floorRead + sizeof(kFloorRead) - 1, " _t.xyw = lerp(cb1[41].rgb, _t.xyw, WaterFloorKeep(ViewDepth(float2(r1.x, r1.y)).x));");', ""),
    ("far air: water takes no air of its own", WATER, 'text.replace(close, 3, ".w * WaterAir(" + input + ".z))");', ''),
    ("far air: water's air by another distance", WATER, 'text.replace(close, 3, ".w * WaterAir(" + input + ".z))");', 'text.replace(close, 3, ".w * WaterAir(" + input + ".w))");'),
    ("far air: water's constant not its near air", WATER, "waterAir[0] = LuxVelumNearAirLaid() ? waterAir[0] : 0.0f;", "waterAir[0] = 0.0f;"),
    ("far air: water's constant over the composite's own", WATER, "waterAir[0] = LuxVelumNearAirLaid() ? waterAir[0] : 0.0f;", ""),
    ("far air: over a retail fog list", DAYNIGHT, "info.m_bands.m_retailFog.m_count != 0 || !FogPastFullTerrain()", "!FogPastFullTerrain()"),
    ("far air: on a map with no far land", DAYNIGHT, "info.m_bands.m_retailFog.m_count != 0 || !FogPastFullTerrain()", "info.m_bands.m_retailFog.m_count != 0"),
    ("far air: over a row whose fog ends before the reach", DAYNIGHT, "!LuxVelumDrew() || end < info.m_farClip ? 0.0f : 1.0f;", "!LuxVelumDrew() ? 0.0f : 1.0f;"),
    ("far air: inside a building", DAYNIGHT, "const float target = info.m_interiorFogBlend > 0.0f || !LuxVelumDrew()", "const float target = !LuxVelumDrew()"),
    ("far air: with no composite to hold the near air", DAYNIGHT, "info.m_interiorFogBlend > 0.0f || !LuxVelumDrew() || end", "info.m_interiorFogBlend > 0.0f || end"),
    ("far air: a step in time", DAYNIGHT, "static const float kFarAirFollow = 1.5f;", "static const float kFarAirFollow = 0.01f;"),
    ("far air: the switch off as it ships", DAYNIGHT, "The owner's far air: 1 on, as it ships; 0 retail's rows\", \"1\");", "The owner's far air: 1 on, as it ships; 0 retail's rows\", \"0\");"),
    ("far air: the switch reached by an add-on", DAYNIGHT, "static CVar* s_var = CMap::HarnessVar(\"farAir\", ", "static CVar* s_var = CVar::Register(\"farAir\", "),
    ("far air: the see-through models' fog another curve", SHADER_EFFECT, "return left < 1.0f ? rate + CShaderEffect::s_farAir.x * yards / -logf(left) : rate;", "return left < 1.0f ? rate + CShaderEffect::s_farAir.x * yards : rate;"),
    ("far air: the see-through models take none", M2SCENE, "this->m_pass == M2PASS_1 ? CShaderEffect::FogRateWithAir(", "this->m_pass == M2PASS_2 ? CShaderEffect::FogRateWithAir("),
    ("far air: the volume adding all the way", LUX, "const float volumeReach = kDerivedLayerLimit + (DayNight::FarAirVolumeReach() - kDerivedLayerLimit) * DayNight::FarAirShare();", "const float volumeReach = kDerivedLayerLimit;"),
    ("far air: the volume stopping inside the near air", DAYNIGHT, "static const float kFarAirVolumeReach = 700.0f;", "static const float kFarAirVolumeReach = 150.0f;"),
    ("the air thinning on foot, a street in Dalaran", DAYNIGHT, "(g_gxPerfOff & 262144) != 0 || !LuxVelumPlayerFlying() || info.m_interiorFogBlend", "(g_gxPerfOff & 262144) != 0 || info.m_interiorFogBlend"),
    ("the hand-off not whole before near land ends", MAPLOW, "const float end = World::s_farClip - kFarHandOffEnds;", "const float end = World::s_farClip + 200.0f;"),
    ("the hand-off a line again", MAPLOW, "static const float kFarHandOffYards = 300.0f;", "static const float kFarHandOffYards = 10.0f;"),
    ("the hand-off drawn in a reflection", WORLD, "if (!s_mirrorClipOn) {\n        CMap::FarHandOff();", "if (true) {\n        CMap::FarHandOff();"),
    ("the hand-off testing its fragments' own depth", MAPLOW, "o.pos.z = cFarTile.w * o.pos.w;", "o.pos.z = o.pos.z * 1.0;"),
    ("the hand-off's depth another's than the fade's start", MAPLOW, "s_farHandOffZ = device->m_projNative.c2 + device->m_projNative.d2 / start;", "s_farHandOffZ = device->m_projNative.c2 + device->m_projNative.d2 / end;"),
    ("the hand-off walking the horizon pass's culled list", MAPLOW, "if (z + area->m_sphere.r > start && z - area->m_sphere.r < World::s_farClip) {", "if (z + area->m_sphere.r > World::s_farClip - 50.0f && z - area->m_sphere.r < World::s_farClip) {"),
    ("the hand-off cut off short of near land's end", MAPLOW, "device->m_viewport.m_z.m_h + 0.00002f", "device->m_viewport.m_z.m_h - 0.0001f"),
    ("the hand-off drawn on foot", MAPLOW, "const float strength = fmaxf((1.0f - DayNight::FogAltitudeShare()) / kFarHandOffFull, (showing - kFarHandOffShowing) / 0.02f);", "const float strength = 1.0f;"),
    ("the flyer's rate ending in one frame", DAYNIGHT, "    if (none) {\n        s_altitudeHeld = false;\n    }", "    if (none) {\n        s_altitudeHeld = false;\n        s_altitudeShare = 1.0f;\n    }"),
    ("the air following over a tenth of the time", DAYNIGHT, "static const float kAltitudeFollow = 1.5f;", "static const float kAltitudeFollow = 0.1f;"),
    ("a taxi not flying", LUX, "(player->IsOnFlyingSpline() || player->m_movement->IsFlyingOrGliding())", "player->m_movement->IsFlyingOrGliding()"),
    ("the hand-off clipped at near's far plane", MAPLOW, "o.pos.z = cFarTile.w * o.pos.w;", ""),
    ("the hand-off on foot at any row", MAPLOW, "static const float kFarHandOffShowing = 0.06f;", "static const float kFarHandOffShowing = 0.001f;"),
    ("the hand-off writing depth", MAPLOW, "GxRsSet(GxRs_DepthWrite, 0);", "GxRsSet(GxRs_DepthWrite, 1);"),
    ("the air thinning on the ground", DAYNIGHT, "static const float kAltitudeOnTheGround = 20.0f;", "static const float kAltitudeOnTheGround = -60.0f;"),
    ("the air thinner than it is", DAYNIGHT, "const float want = x > 0.001f ? (1.0f - exp(-x)) / x : 1.0f;", "const float want = x > 0.001f ? 0.2f * (1.0f - exp(-x)) / x : 1.0f;"),
    ("the air thicker high up", DAYNIGHT, "const float want = x > 0.001f ? (1.0f - exp(-x)) / x : 1.0f;", "const float want = x > 0.001f ? 1.0f + x : 1.0f;"),
    ("no least rate, land not closing at the reach", DAYNIGHT, "info.m_fog.m_density = thinned > lowest ? thinned : lowest;", "info.m_fog.m_density = thinned;"),
    ("the air clearer than the join's limit", DAYNIGHT, "static const float kAltitudeLeastPerYard = 0.00165f;", "static const float kAltitudeLeastPerYard = 0.0006f;"),
    ("the hand-off off as it ships", MAPLOW, "0 off, 1 on, as it ships\", \"1\");", "0 off, 1 on, as it ships\", \"0\");"),
    ("a row clearer than the least thickened", DAYNIGHT, "const float lowest = info.m_fog.m_density < least ? info.m_fog.m_density : least;", "const float lowest = least;"),
    ("the row's density off retail's: a tenth", DAYNIGHT, "light->m_fogPerYard = density * 0.0005f;", "light->m_fogPerYard = density * 0.00005f;"),
    ("the glare fading by the raw answer", DAYNIGHT, "((g_gxPerfOff & 131072) ? this->m_seenTarget : this->m_seen) * this->m_fadeTarget", "this->m_seenTarget * this->m_fadeTarget"),
    ("the share not smoothed", DAYNIGHT, "float seenStep = deltaSec * 1.25f * (this->m_seenTarget - this->m_seen);", "float seenStep = this->m_seenTarget - this->m_seen;"),
    ("the air's compare the wrong way", FROXEL, "float4 lit = step(c.z + bias, map.GatherRed(gClamp, uv));", "float4 lit = step(map.GatherRed(gClamp, uv), c.z + bias);"),
    ("the air's texel half off", FROXEL, "float2 f = frac(uv * gShadowLight.w - 0.5);", "float2 f = frac(uv * gShadowLight.w);"),
    ("the air's filter by the wrong corners", FROXEL, "return lerp(lerp(lit.w, lit.z, f.x), lerp(lit.x, lit.y, f.x), f.y);", "return lerp(lerp(lit.x, lit.y, f.x), lerp(lit.w, lit.z, f.x), f.y);"),
    ("the air's rows another map's", FROXEL, "int row = int(index) * 3;", "int row = int(index) * 4;"),
    ("a tile's bytes past the file taken", MAPLOW, "offsets[i] <= size && size - offsets[i] >= 545 * 3", "offsets[i] <= size"),
    ("the far mesh's x doubled", MAPLOW, "curve[0] = -(CShaderEffect::s_fogMul * range);", "curve[0] = -(CShaderEffect::s_fogMul * range) * 2.0f;"),
    ("the far mesh's y moved", MAPLOW, "curve[1] = info->m_fog.m_end * range;", "curve[1] = info->m_fog.m_end * range * 1.1f;"),
    ("the far mesh's rate its own", MAPLOW, "curve[2] = info->m_fog.m_density;", "curve[2] = info->m_fog.m_density * 0.5f;"),
    ("the far mesh's factor with no pow", MAPLOW, "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0);", "float visible = min(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), 1.0);"),
    ("the far mesh coming out of the fog", MAPLOW, "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0);", "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0) * saturate((viewPos.z - 1300.0) / 400.0);"),
    ("far objects' factor with no pow", FAROBJ, "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0);", "float visible = min(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), 1.0);"),
    ("far objects coming out of the fog", FAROBJ, "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0);", "float visible = min(pow(max(viewPos.z * cFarCurve.x + cFarCurve.y, 0.0), cFarCurve.z), 1.0) * saturate((viewPos.z - 1300.0) / 400.0);"),
    ("the terrain's factor with no pow", CHUNK, "float fog = min(pow(max(vp.z * cFog.x + cFog.y, 0.0), cFog.z), 1.0);", "float fog = min(max(vp.z * cFog.x + cFog.y, 0.0), 1.0);"),
    ("the terrain's constant", CHUNK_CONSTANTS, "consts.m_fog.y = end * range;", "consts.m_fog.y = end * range * 1.2f;"),
    ("the map objects' constant", MAPOBJ, "fog.m_end * fogScale : 1.0f", "fog.m_end * fogScale * 0.9f : 1.0f"),
    ("the clutter's rate", CLUTTER, "constants[8][2] = fogged ? info->m_fog.m_density : 1.0f;", "constants[8][2] = fogged ? info->m_fog.m_density * 2.0f : 1.0f;"),
    ("DayNight's far clip the full terrain's, the old near fog closing at the hand-off", FRAME, "info->m_farClip = fogFar;", "info->m_farClip = World::s_farClip;"),
    ("the fog ending at the horizon's far clip, not retail's horizonStart (LR52)", FRAME, "World::s_retailViewDistance ? World::RetailHorizonStart() :", "World::s_retailViewDistance ? World::s_horizonFarClipScale * World::s_farClip :"),
    ("retail's horizonStart not under the far clip", WORLD, "World::s_horizonStart < farClip ? World::s_horizonStart : farClip - 66.666664f;", "World::s_horizonStart;"),
    ("retail's clamp of horizonStart gone", WORLD, "return start < 400.0f ? 400.0f : (start > 6000.0f ? 6000.0f : start);", "return start;"),
    ("a level's horizonStart not retail's", QUALITY, "kHorizonStart[] = { 400.0f, 600.0f, 800.0f, 1000.0f, 1400.0f, 1700.0f, 1900.0f, 2400.0f, 3000.0f, 4000.0f };", "kHorizonStart[] = { 400.0f, 600.0f, 800.0f, 1000.0f, 1400.0f, 1700.0f, 1900.0f, 2400.0f, 3000.0f, 10000.0f };"),
    ("far objects past retail's horizonStart", FAROBJ, "std::min(World::RetailHorizonStart() + 33.333332f, horizon) : horizon;", "horizon : horizon;"),
    ("the switch's default the far view of before", PARAM, 'as before (ledger LR52)", 1, "1", [](CVar*', 'as before (ledger LR52)", 1, "0", [](CVar*'),
    ("the switch not reaching the engine", PARAM, "World::s_retailViewDistance = SStrToInt(value) != 0 ? 1 : 0;", "(void)value;"),
    ("the rate from the wrong field", DAYNIGHT, "light->m_fogRate = light->m_fogPerYard * (light->m_fogEnd - FogStartOf(light->m_fogEnd, light->m_fogStartMul));", "light->m_fogRate = light->m_fogPerYard * 1300.0f;"),
    ("the fog's start past its end", DAYNIGHT, "return start < end * 0.99f ? start : end * 0.99f;", "return start;"),
    ("retail's 3000 gone", DAYNIGHT, "const float start = (end > 3000.0f ? 3000.0f : end) * share;", "const float start = (end > 300.0f ? 300.0f : end) * share * 20.0f;"),
    ("per yard wrong", DAYNIGHT, "light->m_fogPerYard = density * 0.0005f;", "light->m_fogPerYard = density * 0.005f;"),
    ("under water halved", DAYNIGHT, "info.m_fog.m_density = density * 2.0f;", "info.m_fog.m_density = density * 0.5f;"),
    ("the override's end ignored", DAYNIGHT, "info.m_fog.m_end = end;\n        info.m_fog.m_color = s_overrideFogColor;", "info.m_fog.m_end = info.m_farClip;\n        info.m_fog.m_color = s_overrideFogColor;"),
    ("the composite keeping the fog colour's volume", GXH, "scene * (1.0 - fog.a) + fog.a * (1.0 - visible) * farFogColor + visible * fog.rgb", "scene * (1.0 - fog.a) + visible * fog.rgb"),
    ("the composite's volume whole", GXH, "scene * (1.0 - fog.a) + fog.a * (1.0 - visible) * farFogColor + visible * fog.rgb", "scene * (1.0 - fog.a) + fog.a * (1.0 - visible) * farFogColor + fog.rgb"),
    ("the composite clearing land with distance", GXH, "scene * (1.0 - fog.a) + fog.a * (1.0 - visible) * farFogColor + visible * fog.rgb", "scene * (1.0 - fog.a * visible) + fog.a * (1.0 - visible) * farFogColor + visible * fog.rgb"),
    ("the composite's factor another's", GXH, "float GxEngineFogShowing(float z, float4 farFog) { return min(pow(max(z * farFog.x + farFog.y, 0.0), farFog.z), 1.0); }", "float GxEngineFogShowing(float z, float4 farFog) { return min(pow(max(z * farFog.x + farFog.y, 0.0), 1.0), 1.0); }"),
    ("the composite's far land factor not the engine's", GXH, "const float visible = air * GxEngineFogShowing(z, k.farFog);", "const float visible = air * min(max(z * k.farFog.x + k.farFog.y, 0.0), 1.0);"),
    ("the composite's glow at the sky", GXH, "colour = lerp(colour, GxBeforeClientGlow(colour, glow), fog.a * visible);", "colour = lerp(colour, GxBeforeClientGlow(colour, glow), fog.a);"),
    ("a level's reach under its far clip", QUALITY, "kHorizon[] = { 1500.0f,", "kHorizon[] = { 300.0f,"),
    ("a map with no bit reading colours", MAPLOW, 'SStrCmpI(mapName, "Azeroth", 256) && SStrCmpI(mapName, "Kalimdor", 256) && SStrCmpI(mapName, "Northrend", 256)', 'SStrCmpI(mapName, "Azeroth", 256) && SStrCmpI(mapName, "Kalimdor", 256)'),
    ("the sun's fog over what no fog holds", GXH, "colour += fogged * t * t * t * k.sunFog.a * (k.sunFog.rgb - k.fogColorDisplay.rgb);", "colour += t * t * t * k.sunFog.a * (k.sunFog.rgb - k.fogColorDisplay.rgb);"),
    ("the sun's fog past its angle", GXH, "float toward = saturate(saturate(dot(normalize(viewRay), k.toSun.xyz)) - k.toSun.w);", "float toward = saturate(saturate(dot(normalize(viewRay), k.toSun.xyz)));"),
    ("the sun's fog not cubed", GXH, "colour += fogged * t * t * t * k.sunFog.a * (k.sunFog.rgb - k.fogColorDisplay.rgb);", "colour += fogged * t * k.sunFog.a * (k.sunFog.rgb - k.fogColorDisplay.rgb);"),
    ("the sun's fog on far land by the wrong share", GXH, "        fogged = 1.0 - visible;\n", "        fogged = visible;\n"),
    ("the sun's fog off far land by a factor of its own", GXH, "fogged = 1.0 - (beyond ? 0.0 : GxEngineFogShowing(z, k.farFog));", "fogged = 1.0 - (beyond ? 0.0 : min(max(z * k.farFog.x + k.farFog.y, 0.0), 1.0));"),
    ("the sun's fog another number than the dome's", LUX, "frame.m_sunFogStrength = DayNight::SunFogOnHorizon() * (1.0f - interior);", "frame.m_sunFogStrength = bands.m_sunStrength * (1.0f - interior);"),
    ("the sun's fog over a script's fog", LUX, "|| DayNight::FogOverridden() ", ""),
    ("the sun's fog from indoors", LUX, "frame.m_sunFogStrength = DayNight::SunFogOnHorizon() * (1.0f - interior);", "frame.m_sunFogStrength = DayNight::SunFogOnHorizon();"),
    ("the dome's horizon not that number", DAYNIGHT_RENDER, "bands.m_sunColor.b / 255.0f, SunFogOnHorizonOf(hours),", "bands.m_sunColor.b / 255.0f, bands.m_sunStrength,"),
    ("a shaft taking the fog itself", FROXEL, "scatter += d * (gLayerC[i].rgb * (1.0 - shadow) * phase * seen + lerp(gLayerB[i].rgb, gLayerE[i].rgb, shadow) * endShift);", "scatter += seen * d * (gLayerC[i].rgb * (1.0 - shadow) * phase + lerp(gLayerB[i].rgb, gLayerE[i].rgb, shadow) * endShift);"),
    ("the air's cascades by other depths", FROXEL, "float index = min(depth > 180.0 ? 3.0 : (depth > 60.0 ? 2.0 : (depth > 20.0 ? 1.0 : 0.0)), last);", "float index = min(depth > 200.0 ? 3.0 : (depth > 60.0 ? 2.0 : (depth > 20.0 ? 1.0 : 0.0)), last);"),
    ("a wall in the air at the last cascade", FROXEL, "saturate((stop - depth) / (stop * 0.2))", "saturate(1.0)"),
    ("a partial map taken", MAPLOW, "whole = !this->m_areas[i] || (offsets[i] && offsets[i] <= size && size - offsets[i] >= 545 * 3);", "whole = true;"),
]


class Parser:
    """C and HLSL expressions: ?:, ||, &&, comparisons, + - * /, unary, calls, names with . -> ::, numbers with an f. To a function of an environment of names, numpy arrays or floats."""

    TOKEN = re.compile(r"\s*(\d+\.\d*(?:[eE][-+]?\d+)?f?|\.\d+f?|\d+(?:[eE][-+]?\d+)?f?|[A-Za-z_][\w]*(?:(?:::|->|\.)[A-Za-z_][\w]*|\[\d+\])*|\|\||&&|==|!=|<=|>=|[-+*/()?:<>,!])")

    def __init__(self, text):
        self.tokens = []
        at = 0
        text = text.strip()
        while at < len(text):
            found = self.TOKEN.match(text, at)
            if not found:
                raise ValueError("cannot read %r at %d" % (text, at))
            self.tokens.append(found.group(1))
            at = found.end()
        self.at = 0
        self.tree = self.ternary()
        if self.at != len(self.tokens):
            raise ValueError("left over in %r: %s" % (text, self.tokens[self.at:]))

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self):
        self.at += 1
        return self.tokens[self.at - 1]

    def ternary(self):
        test = self.logic_or()
        if self.peek() != "?":
            return test
        self.take()
        yes = self.ternary()
        if self.take() != ":":
            raise ValueError("no : in a ternary")
        no = self.ternary()
        return lambda env: np.where(test(env), yes(env), no(env)) if isinstance(test(env), np.ndarray) else (yes(env) if test(env) else no(env))

    def logic_or(self):
        left = self.logic_and()
        while self.peek() == "||":
            self.take()
            right, old = self.logic_and(), left
            left = lambda env, a=old, b=right: np.logical_or(a(env), b(env))
        return left

    def logic_and(self):
        left = self.compare()
        while self.peek() == "&&":
            self.take()
            right, old = self.compare(), left
            left = lambda env, a=old, b=right: np.logical_and(a(env), b(env))
        return left

    def compare(self):
        left = self.add()
        while self.peek() in ("<", ">", "<=", ">=", "==", "!="):
            op = self.take()
            right, old = self.add(), left
            operate = {"<": np.less, ">": np.greater, "<=": np.less_equal, ">=": np.greater_equal, "==": np.equal, "!=": np.not_equal}[op]
            left = lambda env, a=old, b=right, f=operate: f(a(env), b(env))
        return left

    def add(self):
        left = self.mul()
        while self.peek() in ("+", "-"):
            op = self.take()
            right, old = self.mul(), left
            left = (lambda env, a=old, b=right: a(env) + b(env)) if op == "+" else (lambda env, a=old, b=right: a(env) - b(env))
        return left

    def mul(self):
        left = self.unary()
        while self.peek() in ("*", "/"):
            op = self.take()
            right, old = self.unary(), left
            left = (lambda env, a=old, b=right: a(env) * b(env)) if op == "*" else (lambda env, a=old, b=right: a(env) / b(env))
        return left

    def unary(self):
        if self.peek() == "-":
            self.take()
            inner = self.unary()
            return lambda env: -inner(env)
        if self.peek() == "!":
            self.take()
            inner = self.unary()
            return lambda env: np.logical_not(inner(env))
        return self.primary()

    def primary(self):
        token = self.take()
        if token == "(":
            inner = self.ternary()
            if self.take() != ")":
                raise ValueError("no )")
            return inner
        if token[0].isdigit() or token[0] == ".":
            value = float(token.rstrip("f"))
            return lambda env: value
        if self.peek() == "(":
            self.take()
            args = []
            while self.peek() != ")":
                args.append(self.ternary())
                if self.peek() == ",":
                    self.take()
            self.take()
            return lambda env, name=token: env[name](*[a(env) for a in args])
        return lambda env, name=token: env[name]


def parse(text):
    return Parser(text).tree


def intrinsic_env():
    def pow_(a, b):
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            return np.power(a, b)

    def clamp(x, low, high):
        return np.minimum(np.maximum(x, low), high)

    return {"air": 1.0, "logf": np.log, "min": np.minimum, "max": np.maximum, "pow": pow_, "fminf": np.minimum, "fmaxf": np.maximum, "saturate": lambda x: clamp(x, 0.0, 1.0), "exp": np.exp, "float": lambda x: x, "Clamp": clamp, "CShaderEffect::s_fogMul": 1.0}


class Shipping:
    """The source's expressions, cut out of the given text of the files. A missing line raises: nothing here says anything of code it cannot read."""

    def __init__(self, texts):
        self.t = texts
        self.env = intrinsic_env()
        grab = self.grab
        # the programs' factors, with the names their constants come in
        self.factors = {
            "far mesh": parse(grab(MAPLOW, r"float visible = (.*?);")),
            "far objects": parse(grab(FAROBJ, r"float visible = (.*?);")),
            "retail terrain": parse(re.findall(r"float fog = (.*?);", self.t[CHUNK])[0]),
            "near terrain": parse(re.findall(r"float fog = (.*?);", self.t[CHUNK])[-1]),
            "map objects": parse(grab(MAPOBJ, r"o\.nrmFog = float4\(n, (.*?)\);")),
            "clutter": parse(grab(CLUTTER, r"float fog = (.*?);")),
            "composite": parse(self.composite_visible()),
        }
        # what each is given
        curve = self.slice(MAPLOW, "void CMap::FarFogCurve", "// Not in the original: how the horizon pass")
        self.far_range = parse(grab(curve, r"const float range = (.*?);"))
        self.far_curve = [parse(grab(curve, r"curve\[%d\] = (.*?);" % i)) for i in range(3)]
        chunk = self.slice(CHUNK_CONSTANTS, "float end = info->m_fog.m_end;\n        float range", "consts.m_fog.w = 0.0f;")
        self.chunk_range = parse(grab(chunk, r"float range = (.*?);"))
        self.chunk_curve = [parse(grab(chunk, r"consts\.m_fog\.%s = (.*?);" % c)) for c in "xyz"]
        self.clutter_range = parse(grab(CLUTTER, r"float range = (fogged \? 1\.0f / .*?);"))
        self.clutter_curve = [parse(grab(CLUTTER, r"constants\[8\]\[%d\] = (.*?);" % i)) for i in range(3)]
        self.mapobj_scale = parse(grab(MAPOBJ, r"float fogScale = (.*?);"))
        params = grab(MAPOBJ, r"float fogParams\[4\] = \{ (.*?), 0\.0f \};")
        self.mapobj_curve = [parse(p) for p in params.split(", ")]
        # DayNight
        # DayNight's far clip: retail's horizonStart under the far clip (World::RetailHorizonStart, ledger LR52), or the horizon's far clip with retailViewDistance 0
        self.dn_far = parse(grab(FRAME, r"const float fogFar = (.*?);"))
        retail = self.slice(WORLD, "float World::RetailHorizonStart() {", "\n}\n")
        self.horizon_far = parse(grab(retail, r"const float farClip = (.*?);"))
        self.horizon_start = parse(grab(retail, r"const float start = (.*?);"))
        self.horizon_clamp = parse(grab(retail, r"return (start .*?);"))
        body = self.slice(DAYNIGHT, "static float FogStartOf", "// VERIFY: 71473e14")
        self.start_off = parse(grab(body, r"if \(!FogPastFullTerrain\(\)\) \{\s*return (.*?);"))
        self.start_a = parse(grab(body, r"const float start = (.*?);"))
        self.start_b = parse(grab(body, r"return (start .*?);"))
        self.per_yard_retail = parse(grab(DAYNIGHT, r"light->m_fogPerYard = (density \* 0\.0005f);"))
        self.per_yard_stock = parse(grab(DAYNIGHT, r"light->m_fogPerYard = (light->m_fogRate \* 0\.0005f);"))
        self.row_end = parse(grab(DAYNIGHT, r"light->m_fogEnd = (DayNight::g_dnInfo\.m_farClip);"))
        self.rate_past = parse(grab(DAYNIGHT, r"FogPastFullTerrain\(\) && light->m_fogEnd >= DayNight::g_dnInfo\.m_farClip\) \{\s*light->m_fogRate = (.*?);"))
        self.rate_retail = parse(grab(DAYNIGHT, r"light->m_fogRate = (density \* 0\.0005f \* light->m_fogEnd);"))
        self.fog_start = parse(grab(DAYNIGHT, r"info\.m_fog\.m_start = (FogStartOf\(end, info\.m_bands\.m_fogStartMul\));"))
        update = self.slice(DAYNIGHT, "if (s_fogOverride) {\n        if (s_overrideFogEnd < end)", "info.m_fog.m_density = info.m_bands.m_fogRate;")
        self.override_end = parse(grab(update, r"info\.m_fog\.m_end = (.*?);\n\s*info\.m_fog\.m_color = s_overrideFogColor"))
        self.override_test = parse(grab(update, r"if \((s_overrideFogEnd < end)\)"))
        self.override_start = parse(grab(update, r"info\.m_fog\.m_start = (end \* s_overrideFogStart);"))
        self.water = parse(grab(DAYNIGHT, r"info\.m_fog\.m_density = (density \* 2\.0f);"))
        rate = self.slice(DAYNIGHT, "float DayNight::CalcFogRate", "// VERIFY: 71473e14")
        self.fog_rate_range = parse(grab(rate, r"s_rateRange = (.*?);"))
        self.fog_rate_near = parse(grab(rate, r"float range = (.*?);"))
        self.fog_rate_value = parse(grab(rate, r"return (\(1\.0f - .*?);"))
        # the composite's mix and its glow's weight
        far_branch = self.slice(GXH, "[branch] if (k.farFog.w > 0.5) {", "} else {")
        near_branch = self.slice(GXH, "} else {\n        // Not LuxVelum's: the far world gives the fog back", "k.fogColorDisplay.rgb += endMove;")
        land_mix = self.slice(GXH, "float3 GxFarLandSceneColour(", "// Not LuxVelum's: retail's sun in the fog")
        self.mix = parse(grab(land_mix, r"GxRollOffHighlights\((scene .*?), max\(kGxHighlightKnee").replace("farFogColor", "cFarFogColor").replace(".rgb", "").replace(".a", "_a"))
        self.glow = parse(grab(land_mix, r"colour = lerp\(colour, GxBeforeClientGlow\(colour, glow\), (.*?)\);").replace(".a", "_a"))
        # the sun's fog: the composite's lines against retail's own, the fog colour both go from
        body = self.slice(GXH, "float3 GxSunInTheFog", "float3 GxFogOverLand")
        self.sun_toward = parse(grab(body, r"float toward = (.*?);").replace("dot(normalize(viewRay), k.toSun.xyz)", "cosine").replace("k.toSun.w", "angle"))
        self.sun_t = parse(grab(body, r"float t = (.*?);").replace("k.toSun.w", "angle"))
        self.sun_add = parse(grab(body, r"colour \+= (.*?);").replace("k.sunFog.a", "strength").replace("k.sunFog.rgb", "sun").replace("k.fogColorDisplay.rgb", "fog_colour"))
        retail = self.t[RETAILFOG]
        self.retail_toward = parse(grab(retail, r"float towardSun = (.*?);").replace("dot(toVertex, cFogSun.xyz)", "cosine").replace("c.z", "angle"))
        self.retail_t = parse(grab(retail, r"float sunFactor = (.*?);").replace("c.z", "angle"))
        self.retail_mix = parse(grab(retail, r"fogColor = towardSun > 0\.0 \? (fogColor \+ .*?) : fogColor;").replace("fogColor", "fog_colour").replace("cFogColorSun.rgb", "sun").replace("c.w", "strength"))
        # the share the sun's fog goes by: GxFogOverLand's own `fogged` in each branch, as its one call passes it
        sun_arg = grab(GXH, r"GxSunInTheFog\(colour, viewRay, (.*?), k\)")
        far_fogged = grab(far_branch, r"fogged = (.*?);") if sun_arg == "fogged" else sun_arg
        near_fogged = grab(near_branch, r"fogged = (.*?);") if sun_arg == "fogged" else sun_arg
        self.sun_far_arg = parse(far_fogged)
        near_showing = grab(near_fogged, r"^1\.0 - \(beyond \? 0\.0 : (.*)\)$") if near_fogged.startswith("1.0 - (beyond ? 0.0 : ") else None
        self.sun_near_arg = parse("1.0 - showing" if near_showing else near_fogged)
        self.factors["composite, no far land"] = parse(self.inline_showing(near_showing or "0.0"))
        self.sun_guard = grab(LUX, r"void SunFog\(float interior.*?if \((.*?)\) \{")
        self.sun_strength = grab(LUX, r"frame\.m_sunFogStrength = ([^;]*interior[^;]*);")
        self.dome_strength = grab(DAYNIGHT_RENDER, r"bands\.m_sunColor\.b / 255\.0f, (.*?),\n")
        # the shafts: the fog line with what of it the sun's share touches; the cascades against the world programs' own
        scatter = grab(FROXEL, r"scatter \+= (.*?d \* \(gLayerC.*?);").replace("[i]", "").replace(".rgb", "").replace(".w", "_w")
        self.scatter = parse(scatter)
        self.air_index = parse(grab(FROXEL, r"float index = (min\(depth > .*?);"))
        self.world_index = parse(grab(M2RENDER, r"float index = (min\(depth > .*?);"))
        self.air_stop = parse(grab(FROXEL, r"float stop = (index > .*?);"))
        self.world_stop = parse(grab(M2RENDER, r"float stop = (index > .*?);"))
        self.air_fade = parse(grab(FROXEL, r"\* 10\.0\) \* (saturate\(.*?)\);\n"))
        # the sun's share and the glare: DNGlare::Update's lines, as they stand. No raw answer may reach the fade
        update = self.slice(DAYNIGHT, "void DayNight::DNGlare::Update(float deltaSec)", "this->m_screenGlow = pow(")
        fade = grab(update, r"this->m_fadeTarget = (\(\(g_gxPerfOff.*?|this->m_seen.*?);")
        self.glare_fade_text = fade
        self.glare_fade = parse(fade.replace("(g_gxPerfOff & 131072)", "perf"))
        self.seen_step = parse(grab(update, r"float seenStep = (.*?);"))
        self.seen_clamp = parse(grab(update, r"seenStep = (seenStep < .*?);"))
        # the air's compare: MapRead's lines, the bytes it reads and the corners Gather gives
        read = self.slice(FROXEL, "float MapRead(", "float SunSeen(")
        self.air_step = grab(read, r"float4 lit = (.*?);")
        self.air_f = parse(grab(read, r"float2 f = (.*?);").replace("uv * gShadowLight.w", "at_texels").replace("frac(", "frac_("))
        self.air_lerp = parse(grab(read, r"return (lerp\(lerp.*?);").replace("lit.w", "lit_w").replace("lit.z", "lit_z").replace("lit.x", "lit_x").replace("lit.y", "lit_y").replace("f.x", "f_x").replace("f.y", "f_y"))
        self.air_row = grab(FROXEL, r"int row = (.*?);")
        # the fog's rate with the height of the camera: DayNight's lines
        air = self.slice(DAYNIGHT, "static float AltitudeWant", "void DayNight::UpdateFog()")
        self.air_follow = parse(grab(air, r"const float step = (.*?);"))
        self.air_update = self.slice(DAYNIGHT, "static void UpdateFogAltitude", "void DayNight::UpdateFog()")
        self.air_above = parse(grab(air, r"const float above = (.*?);").replace("camera.z", "camera_z").replace("s_altitudeLand", "land"))
        self.air_x = parse(grab(air, r"const float x = (.*?);"))
        self.air_want = parse(grab(air, r"const float want = (.*?);"))
        self.air_constants = {name: float(value) for name, value in re.findall(r"static const float (kAltitude\w+) = ([-0-9.]+)f;", self.t[DAYNIGHT])}
        apply_ = self.slice(DAYNIGHT, "const float thinned =", "SMOFog fog;")
        self.air_thinned = parse(grab(apply_, r"const float thinned = (.*?);").replace("info.m_fog.m_density", "row_rate").replace("s_altitudeShare", "share"))
        self.air_least = parse(grab(apply_, r"const float least = (.*?);").replace("info.m_fog.m_start", "start"))
        self.air_lowest = parse(grab(apply_, r"const float lowest = (.*?);").replace("info.m_fog.m_density", "row_rate"))
        self.air_rate = parse(grab(apply_, r"info\.m_fog\.m_density = (.*?);").replace("info.m_fog.m_density", "row_rate"))
        # the owner's far air, ledger LR39: the rate's lines, the near air's in the composite and for what draws after it
        far = self.slice(DAYNIGHT, "static float FarAirRateOf", "static void UpdateFarAir")
        self.far_lines = [(name, parse(grab(far, r"const float %s = (.*?);" % name))) for name in ("density", "heavy", "clear", "wet", "lowest")]
        self.far_return = parse(re.findall(r"return (.*?);", far)[-1])
        update = self.slice(DAYNIGHT, "static void UpdateFarAir", "float DayNight::FarAirShare()")
        self.far_update = update
        self.far_blend = parse(grab(update, r"const float rate = (flyer .*?);").replace("s_farAirShare", "share"))
        self.far_near_yard = parse(re.findall(r"s_farAirNearYard = (.*?);", update)[-1].replace("DayNight::FogAltitudeShare()", "altitude"))
        self.far_none = grab(update, r"const bool none = (.*?);")
        self.far_target = grab(update, r"const float target = (.*?);")
        self.far_follow = parse(grab(update, r"const float follow = (.*?);").replace("info.m_deltaSec", "seconds"))
        self.far_move = grab(update, r"(s_farAirShare \+= .*?;)")
        self.far_branch = grab(update, r"if \(none\) \{(.*?)if \(s_farAirShare <= 0\.0f \|\| under\)")
        self.far_storm = grab(update, r"const float goal = (.*?);")
        self.water_air = grab(WATER, r'text\.replace\(close, 3, (.*?)\);')
        self.water_const = grab(WATER, r"waterAir\[0\] = (.*?);")
        self.far_constants = {name: float(value) for name, value in re.findall(r"static const float (kFarAir\w+) = ([-0-9.]+)f;", self.t[DAYNIGHT])}
        self.far_override = self.slice(DAYNIGHT, "if (s_fogOverride) {\n        if (s_overrideFogEnd < end)", "info.m_fog.m_density = info.m_bands.m_fogRate;")
        body = self.slice(GXH, "float GxNearAir(float z, float4 farAir) {", ')HLSL"').replace("farAir.", "cFarAir.")
        self.air_past = parse(grab(body, r"const float past = (.*?);"))
        self.air_t = parse(grab(body, r"const float t = (.*?);"))
        self.air_near = parse(grab(body, r"return (exp\(.*?);"))
        land = self.slice(GXH, "[branch] if (k.farFog.w > 0.5) {", "} else {")
        self.air_in_factor = "const float air = GxNearAir(z, k.farAir);" in land and "const float visible = air * " in land
        over = re.search(r"scene = k\.farFogColor\.w > 0\.5 \? scene : lerp\(k\.fogColorDisplay\.rgb, scene, air\);", land)
        self.air_over_scene = over is not None
        with_air = self.slice(SHADER_EFFECT, "float CShaderEffect::FogRateWithAir", "void CShaderEffect::SetFogParams")
        self.after_past = parse(grab(with_air, r"const float past = (.*?);"))
        self.after_over = parse(grab(with_air, r"const float over = (.*?);"))
        self.after_t = parse(grab(with_air, r"const float t = (.*?);"))
        self.after_yards = parse(grab(with_air, r"const float yards = (.*?);"))
        self.after_left = parse(grab(with_air, r"const float left = (.*?);"))
        self.after_rate = parse(grab(with_air, r"return (left < 1\.0f.*?);"))
        self.after_pass = grab(M2SCENE, r"const float fogRate = (this->m_pass == \w+) \?")
        self.volume_reach = grab(LUX, r"const float volumeReach = (.*?);")
        # the volume
        self.lux = {name: float(value) for name, value in re.findall(r"constexpr float (k\w+) = ([-0-9.e]+)f;", self.t[LUX])}
        self.fog_distance = parse(grab(LUX, r"const float fogDistance = (.*?);"))
        self.foggy_zone = parse(grab(LUX, r"const float foggyZone = (.*?);"))
        self.haze = parse(grab(LUX, r"haze\.m_density = (.*?);"))
        self.low_sun_peak = max(float(grab(LUX, r'CVar::Register\("airLowSun", "[^"]*", 0, "([0-9.]+)"')), 1.0)
        self.ground = parse(grab(LUX, r"ground\.m_density = (.*?);"))
        # the levels and the maps
        floats = lambda s: [float(v.replace("f", "")) for v in s.split(",")]
        self.full_row = floats(grab(QUALITY, r"kFullTerrain\[\] = \{ ([^}]*) \}"))
        self.reach_row = floats(grab(QUALITY, r"kHorizon\[\] = \{ ([^}]*) \}"))
        self.start_row = floats(grab(QUALITY, r"kHorizonStart\[\] = \{ ([^}]*) \}"))
        if len(self.full_row) != 10 or len(self.reach_row) != 10 or len(self.start_row) != 10:
            raise ValueError("not ten levels")
        gate = grab(MAPLOW, r"if \((SStrCmpI\(mapName.*?)\) \{")
        self.lod_maps = re.findall(r'SStrCmpI\(mapName, "(\w+)", 256\)', gate)
        self.partial_rule = grab(MAPLOW, r"(whole = !this->m_areas\[i\] \|\| \(offsets\[i\] && .*?;)")
        self.tile_rule = parse(self.partial_rule.split(" = ", 1)[1].rstrip(";").replace("!this->m_areas[i]", "no_area").replace("offsets[i]", "offset"))

    def inline_showing(self, text):
        """GxEngineFogShowing(z, k.farFog) written out from its own body, in the names the factors are evaluated by (landZ, cFarFog)"""
        body = self.grab(GXH, r"float GxEngineFogShowing\(float z, float4 farFog\) \{ return (.*?); \}")
        body = body.replace("farFog.", "cFarFog.")
        text = text.replace("GxEngineFogShowing(z, k.farFog)", "(%s)" % body).replace("k.farFog.", "cFarFog.")
        return re.sub(r"(?<![\w.])z\b", "landZ", text)

    def composite_visible(self):
        """The composite's far land factor: GxFogOverLand's `visible`, its near air (GxNearAir, evaluated apart) as `air`"""
        land = self.slice(GXH, "[branch] if (k.farFog.w > 0.5) {", "} else {")
        return self.inline_showing(self.grab(land, r"const float visible = (.*?);"))

    def slice(self, path, begin, end):
        text = self.t[path]
        a = text.index(begin)
        return text[a:text.index(end, a + len(begin))]

    def grab(self, where, pattern):
        text = self.t.get(where, where)
        found = re.search(pattern, text, re.S)
        if not found:
            raise ValueError("no line %s in %s" % (pattern, where if where in self.t else "a slice"))
        return found.group(1)

    def calc_fog_rate(self, start, end, far):
        far_near = min(far, 700.0)
        env = dict(self.env, farClip=far_near)
        distance = end - start
        span = float(self.fog_rate_near(env))
        if distance > span:
            return 1.5
        return float(self.fog_rate_value(dict(self.env, distance=distance, range=span, s_rateRange=float(self.fog_rate_range(self.env)))))

    def start_of(self, end, share, past):
        env = dict(self.env, end=end, share=share)
        if not past:
            return float(self.start_off(env))
        env["start"] = float(self.start_a(env))
        return float(self.start_b(env))

    def retail_horizon_start(self, env):
        env = dict(env, farClip=float(self.horizon_far(env)))
        return float(self.horizon_clamp(dict(env, start=float(self.horizon_start(env)))))

    def fog(self, per_yard, mult, full, reach, far_land, water, override, horizon_start=None, retail_view=1):
        """DayNight's far clip, then the row, then UpdateFog: start, end, rate of info.m_fog. horizon_start: the level's, retail's row (None: the horizon's far clip)"""
        env = dict(self.env, **{"World::s_horizonFarClipScale": reach / full, "World::s_farClip": full, "World::s_horizonStart": reach if horizon_start is None else horizon_start, "World::s_retailViewDistance": retail_view if horizon_start is not None else 0})
        env["World::RetailHorizonStart"] = lambda: self.retail_horizon_start(env)
        far = max(float(self.dn_far(env)), full) if far_land else full
        if override:
            over_end, share = override
            env = dict(self.env, end=far, s_overrideFogEnd=over_end)
            end = over_end if self.override_test(env) else far
            override_env = dict(self.env, end=end, s_overrideFogEnd=over_end, s_overrideFogStart=share, **{"info.m_farClip": far})
            end = float(self.override_end(override_env))
            rate = self.calc_fog_rate(share * over_end, over_end, far)
            start = float(self.override_start(dict(override_env, end=end)))
        else:
            end = float(self.row_end({"DayNight::g_dnInfo.m_farClip": far}))
            start = self.start_of(end, mult, far_land)
            if far_land:
                env = dict(self.env, FogStartOf=lambda e, s: self.start_of(e, s, True), **{"light->m_fogPerYard": per_yard, "light->m_fogEnd": end, "light->m_fogStartMul": mult})
                rate = float(self.rate_past(env))
            else:
                rate = float(self.rate_retail(dict(self.env, density=per_yard / 0.0005, **{"light->m_fogEnd": end})))
        if water:
            rate = float(self.water(dict(self.env, density=rate)))
        return far, start, end, rate

    def constants(self, start, end, rate):
        """What each program is given for this fog, by its own lines: x, y, rate."""
        env = dict(self.env, **{"info->m_fog.m_start": start, "info->m_fog.m_end": end, "info->m_fog.m_density": rate, "fog.m_start": start, "fog.m_end": end, "fog.m_density": rate, "fogged": True, "materialFogged": True})
        env["end"] = end
        env_far = dict(env, range=float(self.far_range(env)))
        env_chunk = dict(env, range=float(self.chunk_range(env)))
        env_clutter = dict(env, range=float(self.clutter_range(env)))
        env_obj = dict(env, fogScale=float(self.mapobj_scale(env)))
        return {
            "far mesh": [float(c(env_far)) for c in self.far_curve],
            "far objects": [float(c(env_far)) for c in self.far_curve],
            "composite": [float(c(env_far)) for c in self.far_curve],
            "near terrain": [float(c(env_chunk)) for c in self.chunk_curve],
            "retail terrain": [float(c(env_chunk)) for c in self.chunk_curve],
            "clutter": [float(c(env_clutter)) for c in self.clutter_curve],
            "map objects": [float(c(env_obj)) for c in self.mapobj_curve],
        }

    def visible(self, program, z, curve):
        x, y, rate = curve
        env = dict(self.env, **{"viewPos.z": z, "vp.z": z, "landZ": z, "cFarCurve.x": x, "cFarCurve.y": y, "cFarCurve.z": rate, "cFog.x": x, "cFog.y": y, "cFog.z": rate, "cFarFog.x": x, "cFarFog.y": y, "cFarFog.z": rate})
        return self.factors[program](env)

    def alpha(self, z, full, row_end, map_density):
        """The volume at its most on a level ray: LuxVelum.cpp's densities by their lines, CGxD3d11Froxel.cpp's integral. Past its reach it holds its last slice."""
        env = dict(self.env, **self.lux)
        env.update(zoneFog=row_end, fogEnd=full, farClip=full, density=self.lux["kDensity"] * map_density)
        # at its most: the haze at a low sun thickened by airLowSun's default, its peak (LR49 sky3); the sun 3 degrees up, outdoors
        env.update(moon=0.0, interior=0.0, **{"toLight.z": 0.05, "LowSunAir": lambda moon, height, interior: self.low_sun_peak})
        env["fogDistance"] = float(self.fog_distance(env))
        env["foggyZone"] = float(self.foggy_zone(env))
        haze = float(self.haze(env))
        ground = float(self.ground(env))
        z = np.minimum(z, self.lux["kMaxDistance"])
        return 1.0 - np.exp(-(haze * z + ground * np.maximum(z - self.lux["kGroundStart"], 0.0)))

    def land_share(self, visible, alpha):
        """How much of the land the composite's own mix leaves: its derivative in the scene, times what the engine's fog left."""
        env = dict(self.env, fog_a=alpha, visible=visible, cFarFogColor=0.5, fog=0.3)
        one = self.mix(dict(env, scene=1.0))
        zero = self.mix(dict(env, scene=0.0))
        return visible * (one - zero)


def table_rows():
    """(name, per yard, the row's start share, its own end for the volume, the band's end): every distinct (density, scaler) of retail's LightData, read by the rule CalcColors reads them; stock's range of rates."""
    sys.path.insert(0, HERE)
    import retail_db2

    seen = {}
    for row in retail_db2.Tables()["LightData"]:
        density = float(row.get("FogDensity", 0.0))
        scaler = max(min(float(row.get("FogScaler", 0.0)), 1.0), 0.0)
        end = float(row.get("FogEnd", 0.0))
        band = 100000.0 if end >= 50000.0 else end * 0.027777778
        per_yard = max(density, 0.9) * 0.0005 if density > 0.0 else None
        volume_end = band if 50.0 < band < 20000.0 else 0.0
        key = (None if per_yard is None else round(per_yard, 7), round(scaler, 3))
        # one row of each (density, scaler), at the nearest fog end they are seen with: the volume at its thickest, and with none
        best = seen.get(key)
        if best is None or (0.0 < volume_end < best[3]) or best[3] == 0.0:
            seen[key] = ("retail", per_yard, scaler, volume_end, band)
    out = list(seen.values())
    out = sorted(out, key=lambda row: (row[1] or 0.0, row[2]))
    if not out:
        raise RuntimeError("LightData read empty")
    for rate in STOCK_RATES:
        for mult in STOCK_MULTS:
            out.append(("stock", rate * 0.0005, mult, 0.0, 0.0))
    return out


def air_faults(s):
    """The fog's rate with the camera's height, by DayNight's lines: exactly the row's on the ground; never over it; thinner the higher; never under stock's least where the row is over it. And the row against retail's formula (terrain.bls), so a density off retail's cannot pass: at Elwynn's noon, reach 10000, ours at most what retail's leaves and not under half of it where retail's leaves over 1%."""
    out = []
    env = dict(s.env, exp=np.exp, **s.air_constants)
    def share(height):
        e = dict(env, camera_z=height, land=0.0)
        e["above"] = float(s.air_above(e))
        e["x"] = float(s.air_x(e))
        return float(s.air_want(e))
    for height in (0.0, 5.0, 10.0, 15.0, 19.9):
        if share(height) != 1.0:
            out.append("on the ground, %.0f yards up, the air's share is %.3f" % (height, share(height)))
    last = 1.0
    for height in (25.0, 50.0, 100.0, 200.0, 400.0, 800.0, 2000.0):
        now = share(height)
        if not 0.0 < now <= last + 1e-6 or now > 1.0:
            out.append("at %.0f yards the air's share is %.3f after %.3f" % (height, now, last))
        last = now
    if not share(200.0) < 0.6:
        out.append("200 yards up the air's share is still %.3f" % share(200.0))
    if share(200.0) < 0.2:
        out.append("200 yards up the air's share is only %.3f: thinner than an 80 yard air" % share(200.0))
    for row_rate in (1.0, 1.5, 3.0, 22.3, 100.0):
        for sh in (1.0, 0.5, 0.1, 0.01):
            e = dict(env, row_rate=row_rate, share=sh, start=0.0, end=10000.0, **{k: v for k, v in s.air_constants.items()})
            e["thinned"] = float(s.air_thinned(e))
            e["least"] = float(s.air_least(e))
            e["lowest"] = float(s.air_lowest(e))
            rate = float(s.air_rate(e))
            # the join's limit with no hand-off: no clearer than 0.00165 a yard, and a row clearer than that keeps its own rate
            if rate < min(row_rate, 0.00165 * 10000.0) - 1e-3:
                out.append("the rate %.2f, the row's %.2f: clearer than the join's limit, 16.5 at a reach of 10000" % (rate, row_rate))
            if rate > row_rate + 1e-6:
                out.append("the rate %.2f over the row's %.2f" % (rate, row_rate))
            if row_rate >= s.air_constants["kAltitudeLeast"] and rate < s.air_constants["kAltitudeLeast"] - 1e-6:  # stock's least
                out.append("the rate %.2f under the least, land would not close at the reach" % rate)
            if sh == 1.0 and abs(rate - row_rate) > 1e-6:
                out.append("on the ground the rate %.2f, the row's %.2f" % (rate, row_rate))
    # the rule that keeps a street on a floating city or a roof the row's
    apply_ = s.slice(DAYNIGHT, "UpdateFogAltitude(info.m_cameraPos", "const float thinned =")
    if "!LuxVelumPlayerFlying()" not in apply_:
        out.append("the air's rate is not held to a flyer: on foot in Dalaran, 500 yards over its land, it thins")
    # far land's hand-off: whole before near land ends, a fade and not a line, by near's projection, no depth written, not in a reflection
    low = s.t[MAPLOW]
    yards = float(s.grab(MAPLOW, r"static const float kFarHandOffYards = ([-0-9.]+)f;"))
    ends = float(s.grab(MAPLOW, r"static const float kFarHandOffEnds = ([-0-9.]+)f;"))
    if "const float end = World::s_farClip - kFarHandOffEnds;" not in low or ends <= 0.0:
        out.append("the hand-off does not end before near land does")
    if yards < 100.0:
        out.append("the hand-off is %.0f yards: a line" % yards)
    if "if (s_farHandOff) {\n            GxRsSet(GxRs_DepthWrite, 0);" not in low.replace("\r\n", "\n"):
        out.append("the hand-off writes depth: the horizon pass and the composite would read it")
    if "if (!s_mirrorClipOn) {\n        CMap::FarHandOff();" not in s.t[WORLD]:
        out.append("the hand-off draws in a reflection")
    if "o.pos.z = cFarTile.w * o.pos.w;" not in low:
        out.append("the hand-off tests its fragments' own depth, or clips at near's far plane: where far mesh lies under near land it would fail in patches (ledger LR32, LR39)")
    if "s_farHandOffZ = device->m_projNative.c2 + device->m_projNative.d2 / start;" not in low:
        out.append("the hand-off's depth is not where its fade starts: it cuts the fade, or stops saving")
    if '0 off, 1 on, as it ships", "1");' not in low or "(s_var && s_var->m_intValue <= 0)" not in low:
        out.append("the hand-off is off as it ships: a flyer's join is 5 to 13 codes without it (ledger LR32)")
    if "(1.0f - DayNight::FogAltitudeShare()) / kFarHandOffFull" not in low:
        out.append("the hand-off is not in step with the air: it draws on foot, or steps")
    if "(showing - kFarHandOffShowing) / 0.02f" not in low or "kFarHandOffShowing = 0.06f" not in low:
        out.append("the hand-off is not by what the row leaves showing, on foot")
    if "device->m_viewport.m_z.m_h + 0.00002f" not in low:
        out.append("the hand-off ends short of near land's far depth: from 800 yards on it would not draw")
    if "z + area->m_sphere.r > start" not in low:
        out.append("the hand-off's tiles do not cover its whole band: its fade stops at a tile's edge")
    if "(player->IsOnFlyingSpline() ||" not in s.t[LUX]:
        out.append("a taxi does not count as flying, against the camera's own test")
    # no step in time: the share moves by the follow both ways. The worst frame's change of what land shows at 1300 yards as a flyer's air ends, from 800 up, at 160, 60 and 30 frames a second
    update = s.air_update
    if "s_altitudeShare = 1.0f;\n    }\n\n    const float target" in update or "s_altitudeShare += (target - s_altitudeShare)" not in update or "const float target = none ? 1.0f :" not in update:
        out.append("as flying ends the air's share does not follow: the land steps in one frame")
    for dt in (1.0 / 160.0, 1.0 / 60.0, 1.0 / 30.0):
        step = float(s.air_follow(dict(env, seconds=dt)))
        now = 0.1
        worst = 0.0
        seen = lambda share: (1.0 - 1300.0 / 10000.0) ** max(22.5 * share, 6.0)     # the worst of it, 6.0, as read on the client: the limit today is less than that
        for _ in range(1000):
            after = now + (1.0 - now) * step
            worst = max(worst, abs(seen(after) - seen(now)))
            now = after
        if worst > 0.03:
            out.append("as flying ends land at 1300 yards moves %.3f in one frame at %.0f a second" % (worst, 1.0 / dt))
    per_yard = float(s.per_yard_retail(dict(env, density=4.5)))
    start, end = 0.0, 10000.0
    rate = per_yard * (end - start)
    for d in (500.0, 1300.0, 2000.0):
        retail = float(np.exp(-(d - start) * 4.5 * 0.0005))
        ours = (1.0 - (d - start) / (end - start)) ** rate
        if retail > 0.01 and not 0.5 * retail <= ours <= 1.02 * retail:
            out.append("at %.0f yards ours leaves %.4f, retail's formula %.4f" % (d, ours, retail))
    return out


def sun_faults(s):
    """The sun's fog over the engine's fog, and the shafts, by the source's own lines: nothing over what no fog holds, nothing past the angle, the same colour as retail's fog at the same numbers, the dome's number, no wall where the cascades end."""
    out = []
    env = dict(s.env, lerp=lambda a, b, x: a + (b - a) * x)
    # leaves before the sun: the raw answer flips every frame, 120 frames a second. The share and so the fade may not follow it: at most 0.012 a frame, retail's 1.25 a second (0x1005a9d20, 0x1005aa820). And an open sun must be reached in the end
    seen, peak, last = 0.0, 0.0, 0.0
    for frame in range(1200):
        answer = 1.0 if frame % 2 else 0.0
        e = dict(env, deltaSec=1.0 / 120.0, perf=False, **{"this->m_seenTarget": answer, "this->m_seen": seen, "this->m_fadeTarget": 1.0})
        step = float(s.seen_clamp(dict(e, seenStep=float(s.seen_step(e)))))
        fade = float(s.glare_fade(e))
        seen = min(max(seen + step, 0.0), 1.0)
        peak = max(peak, abs(fade - last)) if frame > 600 else peak
        last = fade
    if peak > 0.012:
        out.append("through leaves the glare's fade moves %.4f a frame, flipping with the query" % peak)
    if not 0.2 < seen < 0.8:
        out.append("through leaves half the time the share stands at %.3f" % seen)
    seen = 0.0
    for frame in range(1200):
        e = dict(env, deltaSec=1.0 / 120.0, perf=False, **{"this->m_seenTarget": 1.0, "this->m_seen": seen, "this->m_fadeTarget": 1.0})
        seen = min(max(seen + float(s.seen_clamp(dict(e, seenStep=float(s.seen_step(e))))), 0.0), 1.0)
    if seen < 0.95:
        out.append("an open sun is not reached in 10 s: %.3f" % seen)
    # the air's compare: a point in front of what the map holds is lit, behind it dark, by the program's own step
    size = 2048.0
    for depth, z, want in ((0.5, 0.4, 1.0), (0.5, 0.6, 0.0)):
        text = s.air_step.replace("c.z + bias", "%f" % z).replace("map.GatherRed(gClamp, uv)", "%f" % depth)
        got = float(parse(text)(dict(env, step=lambda edge, x: 1.0 if x >= edge else 0.0)))
        if got != want:
            out.append("the air at %.1f before a map's %.1f reads %.0f" % (z, depth, got))
    # its filter: at a texel's own centre, the texel. Gather's corners: x (0,1), y (1,1), z (1,0), w (0,0)
    frac_ = lambda x: x - np.floor(x)
    for texel in (10.0, 11.0):
        f = float(s.air_f(dict(env, at_texels=texel + 0.5, frac_=frac_)))
        if abs(f) > 1e-6:
            out.append("at a texel's centre the air's filter stands %.3f across" % f)
    corners = dict(lit_x=1.0, lit_y=2.0, lit_z=3.0, lit_w=4.0)
    for fx, fy, want in ((0.0, 0.0, 4.0), (1.0, 0.0, 3.0), (0.0, 1.0, 1.0), (1.0, 1.0, 2.0)):
        got = float(s.air_lerp(dict(env, f_x=fx, f_y=fy, **corners)))
        if abs(got - want) > 1e-6:
            out.append("the air's filter at (%.0f, %.0f) reads the corner %.0f, Gather's is %.0f" % (fx, fy, got, want))
    if s.air_row != "int(index) * 3":
        out.append("the air reads a map's rows at %s, three a map" % s.air_row)
    for angle in (0.0, 0.5, 0.87, 0.94, 0.99):
        for cosine in np.linspace(-1.0, 1.0, 41):
            for strength in (0.0, 0.3, 0.5, 1.0):
                for fogged in (0.0, 0.25, 1.0):
                    e = dict(env, cosine=float(cosine), angle=angle, strength=strength, fogged=fogged, sun=0.9, fog_colour=0.3)
                    toward = float(s.sun_toward(e))
                    t = float(s.sun_t(dict(e, toward=toward)))
                    add = float(s.sun_add(dict(e, t=t)))
                    if fogged == 0.0 and abs(add) > 1e-7:
                        out.append("the sun's fog adds %.4f where no fog holds the pixel" % add)
                    if cosine <= angle and abs(add) > 1e-7:
                        out.append("the sun's fog adds %.4f past its angle %.2f at %.2f" % (add, angle, cosine))
                    if fogged > 0.0:
                        r_toward = float(s.retail_toward(e))
                        r_t = float(s.retail_t(dict(e, towardSun=r_toward)))
                        retail = float(s.retail_mix(dict(e, sunFactor=r_t))) if r_toward > 0.0 else 0.3
                        if abs(0.3 + add / fogged - retail) > 1e-5:
                            out.append("under whole fog the composite %.5f, retail's own line %.5f, cosine %.2f angle %.2f" % (0.3 + add / fogged, retail, cosine, angle))
    # the share it goes by: what the engine's fog holds of the pixel, by the same factor as every program
    for visible in (0.0, 0.4, 1.0):
        if abs(float(s.sun_far_arg(dict(env, visible=visible))) - (1.0 - visible)) > 1e-6:
            out.append("on far land the sun's fog goes by %s at %.1f showing" % (float(s.sun_far_arg(dict(env, visible=visible))), visible))
        if abs(float(s.sun_near_arg(dict(env, showing=visible))) - (1.0 - visible)) > 1e-6:
            out.append("off far land the sun's fog goes by %s at %.1f showing" % (float(s.sun_near_arg(dict(env, showing=visible))), visible))
    if "DayNight::FogOverridden()" not in s.sun_guard or "m_retailFog.m_count" not in s.sun_guard:
        out.append("the sun's fog is read over a script's fog or a retail light's own: %s" % s.sun_guard)
    if "SunFogOnHorizon()" not in s.sun_strength or "(1.0f - interior)" not in s.sun_strength:
        out.append("the sun's fog's strength is %s" % s.sun_strength)
    if s.dome_strength != "SunFogOnHorizonOf(hours)":
        out.append("the dome's horizon reads %s, the world's another" % s.dome_strength)
    # the shafts: the sun's share takes only the sun's term; none of the fog's own light, none of its density
    e = dict(env, d=2.0, gLayerC=3.0, shadow=0.0, phase=0.5, gLayerB=7.0, gLayerE=11.0, gLayerE_w=1.0, seen=0.0, endShift=1.0)   # endShift 1: the air with no colour by distance (LR49)
    if abs(float(s.scatter(e)) - 2.0 * 7.0) > 1e-6:
        out.append("in shadow the air gives %.4f, its own light alone %.4f" % (float(s.scatter(e)), 14.0))
    e["seen"] = 1.0
    if abs(float(s.scatter(e)) - 2.0 * (1.5 + 7.0)) > 1e-6:
        out.append("in the sun the air gives %.4f, LuxVelum's line %.4f" % (float(s.scatter(e)), 17.0))
    for last in (0.0, 1.0, 2.0, 3.0):
        for depth in np.linspace(0.0, 800.0, 321):
            e = dict(env, depth=float(depth), last=last)
            air = float(s.air_index(e))
            if air != float(s.world_index(e)):
                out.append("the air reads cascade %.0f at %.0f yards, the world %.0f" % (air, depth, float(s.world_index(e))))
            if float(s.air_stop(dict(e, index=air))) != float(s.world_stop(dict(e, index=air))):
                out.append("the air's cascade %.0f stops at another distance than the world's" % air)
    fade = [float(s.air_fade(dict(env, depth=float(z), stop=540.0))) for z in (0.0, 300.0, 432.0, 480.0, 539.9, 540.0)]
    if fade[0] != 1.0 or fade[2] < 0.999 or fade[-1] != 0.0 or fade[-2] > 0.01 or not fade[3] < fade[2]:
        out.append("the last cascade's fade in the air reads %s: a wall, or none" % fade)
    return out


def far_air_rate(s, row, span, storm=0.0, altitude=1.0, share=1.0):
    """DayNight's lines: the rate every program reads, and the near air per yard the composite holds"""
    env = dict(s.env, row=row, span=span, storm=storm, clearDensity=s.far_constants["kFarAirClear"], kAltitudeLeast=s.air_constants["kAltitudeLeast"], fmaxf=np.maximum, **s.far_constants)
    for name, line in s.far_lines:
        env[name] = float(line(env))
    goal = float(s.far_return(env))
    env = dict(s.env, flyer=row, goal=goal, row=row, span=span, share=share, altitude=altitude)
    env["rate"] = float(s.far_blend(env))
    return env["rate"], float(s.far_near_yard(env))


def far_air_near(s, z, per_yard, start):
    """The composite's lines: what it leaves at view z"""
    env = dict(s.env, z=z, **{"cFarAir.x": per_yard, "cFarAir.y": start, "cFarAir.z": s.far_constants["kFarAirKnee"] - s.far_constants["kFarAirKneeSoft"], "cFarAir.w": 0.5 / s.far_constants["kFarAirKneeSoft"]})
    env["past"] = s.air_past(env)
    env["t"] = s.air_t(env)
    return s.air_near(env)


def far_air_faults(s):
    """The owner's far air, ledger LR39: a rule of its own, its limits fixed before its first read on a client. Near the row's, far the owner's, the end retail's: closing into the sky at the reach"""
    out = []
    if "farAir" not in s.t[DAYNIGHT] or 'CMap::HarnessVar("farAir", ' not in s.far_update:
        out.append("the switch back to retail's rows is not the harness's alone")
    if 'as it ships; 0 retail\'s rows", "1");' not in s.far_update:
        out.append("the far air is off as it ships")
    if "const bool under = World::SceneCamLiquidStatus(nullptr) != 0;" not in s.far_update or "if (s_farAirShare <= 0.0f || under) {" not in s.far_update:
        out.append("the far air stands under liquid")
    for need, why in (("m_retailFog.m_count != 0", "over a retail fog list"), ("!FogPastFullTerrain()", "on a map with no far land")):
        if need not in s.far_none:
            out.append("the far air stands %s" % why)
    for need, why in (("info.m_interiorFogBlend > 0.0f", "inside a building"), ("!LuxVelumDrew()", "with no composite to hold its near air"), ("end < info.m_farClip", "a row whose fog ends before the reach")):
        if need not in s.far_target:
            out.append("the far air stands %s" % why)
    if "s_farAirShare = 0.0f;" not in s.far_override or "s_farAir.x = 0.0f;" not in s.far_override:
        out.append("the far air stands under a script's fog")
    if not s.air_over_scene:
        out.append("the near air is not over the scene in the programs' own display colour")
    if not s.air_in_factor:
        out.append("the composite's land factor has no near air: the volume and the sun's fog read another share than the pixel")
    if s.after_pass != "this->m_pass == M2PASS_1":
        out.append("what draws after the composite is %s, not the pass that needs it" % s.after_pass)
    if "volumeReach" not in s.volume_reach and "FarAirVolumeReach" not in s.volume_reach or "FarAirShare" not in s.volume_reach:
        out.append("the volume's near layers add all the way: %s" % s.volume_reach)
    if s.far_constants["kFarAirVolumeReach"] < 400.0:
        out.append("the volume stops adding at %.0f yards: inside the near air" % s.far_constants["kFarAirVolumeReach"])
    end = 10000.0
    z = np.linspace(0.0, end, 2001)
    at = lambda values, d: float(np.interp(d, z, values))
    row_of = lambda rate, start: np.minimum(np.power(np.maximum((end - z) / (end - start), 0.0), rate), 1.0)
    # the near air, every clear and heavy row's density, its start
    for density in (2.0, 3.0, 4.5, 5.0, 6.0, 8.0, 9.0, 14.0, 30.0):
        for start in (0.0, 90.0, 300.0, 600.0):
            row = density * 0.0005 * (end - start)
            rate, near = far_air_rate(s, row, end - start)
            product = row_of(rate, start) * far_air_near(s, z, near, start)
            old = row_of(row, start)
            tag = "density %.1f start %.0f" % (density, start)
            if (np.diff(product) > 1e-7).any():
                out.append("%s: land shows more farther away" % tag)
            if at(product, end) > 1e-3:
                out.append("%s: %.4f shows at the reach" % (tag, at(product, end)))
            if rate < min(row, 1.5) - 1e-6:
                out.append("%s: the rate %.2f under stock's lowest: a line at the reach" % (tag, rate))
            if rate > row + 1e-6:
                out.append("%s: the rate %.2f over the row's %.2f" % (tag, rate, row))
            if (product < old - 1e-3).any():
                out.append("%s: land shows less than the row's" % tag)
            for yards in (25.0, 50.0, 100.0, 150.0, 200.0):
                d = start + yards
                limit = 0.012
                if abs(at(product, d) - at(old, d)) > limit:
                    out.append("%s: %.0f yards past its start the air moves %.4f, limit %.3f: near air is the row's" % (tag, yards, abs(at(product, d) - at(old, d)), limit))
    # a short reach too: every level's fog ends at its reach, no line: at least stock's lowest rate where the row holds it
    for span in (1500.0, 3000.0, 5000.0):
        rate, _ = far_air_rate(s, 4.5 * 0.0005 * span, span)
        if rate < min(4.5 * 0.0005 * span, 1.5) - 1e-6:
            out.append("a reach of %.0f: the rate %.2f, under stock's lowest: a line at its end" % (span, rate))
    # the owner's target, at his reach
    for density, start, want in ((4.5, 0.0, (0.38, 0.32, 0.18, 0.04)), (4.5, 90.0, (0.38, 0.32, 0.18, 0.04)), (3.0, 600.0, (0.45, 0.38, 0.22, 0.05)), (6.0, 0.0, (0.28, 0.24, 0.13, 0.03))):
        row = density * 0.0005 * (end - start)
        rate, near = far_air_rate(s, row, end - start)
        product = row_of(rate, start) * far_air_near(s, z, near, start)
        for d, least in zip((1300.0, 2000.0, 4000.0, 7000.0), want):
            if at(product, d) < least:
                out.append("density %.1f start %.0f: %.3f of land at %.0f yards, the target at least %.2f" % (density, start, at(product, d), d, least))
    # what a row means. A heavy row closes its land, rain thickens, a heavier row never shows more
    for density, d, most in ((9.0, 2000.0, 0.12), (9.0, 4000.0, 0.02), (14.0, 1300.0, 0.03), (30.0, 1300.0, 0.002)):
        row = density * 0.0005 * end
        rate, near = far_air_rate(s, row, end)
        product = row_of(rate, 0.0) * far_air_near(s, z, near, 0.0)
        if at(product, d) > most:
            out.append("a heavy row, density %.1f: %.3f of land at %.0f yards, limit %.3f" % (density, at(product, d), d, most))
    last = np.ones_like(z)
    for density in (4.5, 6.0, 7.0, 8.0, 9.0, 12.0, 14.0, 20.0, 30.0):
        row = density * 0.0005 * end
        rate, near = far_air_rate(s, row, end)
        product = row_of(rate, 0.0) * far_air_near(s, z, near, 0.0)
        if (product > last + 1e-6).any():
            out.append("density %.1f shows more than a clearer row" % density)
        last = product
    for density in (4.5, 5.0, 10.0):
        row = density * 0.0005 * end
        rate, near = far_air_rate(s, row, end, storm=1.0)
        clear, _ = far_air_rate(s, row, end)
        if rate < 0.3 * row - 1e-6:
            out.append("full rain, density %.1f: the rate %.2f, under 0.3 of the row's %.2f" % (density, rate, row))
        if rate < clear - 1e-6:
            out.append("full rain, density %.1f: clearer than a clear sky" % density)
    # the share and the flyer: none of the rule at share 0, all of the row's near air on foot, less aloft
    rate, near = far_air_rate(s, 22.5, end, share=0.0)
    if abs(rate - 22.5) > 1e-6 or near != 0.0:
        out.append("at share 0 the rate is %.2f and the near air %.6f: not the row's" % (rate, near))
    rate, near = far_air_rate(s, 22.5, end, altitude=0.25)
    if not near < far_air_rate(s, 22.5, end)[1] * 0.3:
        out.append("aloft the near air stands whole")
    # a dip at the waterline leaves the share where it was: no assignment of it in the branch under water, so the first frame out reads as the last frame in; a long frame goes to the target, whatever it is, and a short one by the follow
    if "} else if (!under) {" not in s.far_branch or "s_farAirShare = 0.0f;\n    } else if (!under)" not in s.far_branch:
        out.append("under water the far air's share moves: a dip at the waterline takes seconds to come back: %s" % s.far_branch[:80])
    for seconds, switched, want in ((2.0, False, 1.0), (1.01, False, 1.0), (0.016, False, None), (0.016, True, 1.0)):
        got = float(s.far_follow(dict(s.env, seconds=seconds, switched=switched, kFarAirFollow=s.far_constants["kFarAirFollow"])))
        if want is not None and abs(got - want) > 1e-6:
            out.append("a frame of %.3f s moves the share %.3f of the way to its target, not at once" % (seconds, got))
        if want is None and got > 0.03:
            out.append("a frame of %.3f s moves the share %.3f: a step" % (seconds, got))
    for target in (0.0, 1.0):
        env = dict(s.env, seconds=2.0, switched=False, kFarAirFollow=s.far_constants["kFarAirFollow"])
        share = 0.5
        if s.far_move != "s_farAirShare += (target - s_farAirShare) * follow;":
            out.append("the share does not go by its target and follow alone: %s" % s.far_move)
        else:
            share += (target - share) * float(s.far_follow(env))
        if abs(share - target) > 1e-6:
            out.append("after a long frame the share stands %.2f, its target %.0f" % (share, target))
    if "storm" not in s.far_storm or "info.m_stormBlend" in s.far_storm:
        out.append("the far air goes by the storm's blend alone: weather with no fog of its own, sand, stays clear: %s" % s.far_storm)
    if s.water_air != '".w * WaterAir(" + input + ".z))"':
        out.append("water reads %s: not its own air by its own distance, so a low look over water takes the floor's fog" % s.water_air)
    # LR51: far water takes the light's ocean colour, as near water's ramp does, on as it ships
    if "    albedo = lerp(albedo, cFarSea.rgb, nrm.w * cFarSea.w);" not in s.t[MAPLOW] or "const CImVector& deep = info->m_bands.m_waterColors[1];" not in s.t[MAPLOW]:
        out.append("far water is not in the light's ocean colour: the minimap's deep sea, near black, stands as a dark sheet past near water from a height (ledger LR51)")
    if '0 (LR51)", "1");' not in s.t[MAPLOW]:
        out.append("far water's colour is off as it ships (ledger LR51)")
    if "WaterFloorKeep(ViewDepth(float2(r1.x, r1.y)).x)" not in s.t[WATER]:
        out.append("a floor through near water stands in the thin air: sand on the sea at a low look")
    if "DayNight::FarAirMirror(true);" not in s.t[WORLD] or "DayNight::FarAirMirror(false);" not in s.t[WORLD]:
        out.append("a reflection holds far land whole: no pass holds its near air")
    if s.water_const != "LuxVelumNearAirLaid() ? waterAir[0] : 0.0f":
        out.append("water's air is %s: not there only where the pass before it ran" % s.water_const)
    if "scene = k.farFogColor.w > 0.5 ? scene : lerp(k.fogColorDisplay.rgb, scene, air);" not in s.t[GXH] or "LuxVelumNearAirBeforeWater();" not in s.t[WORLD] or "return float4(cFog.rgb, 1.0 - NearAir(z));" not in s.t[COMPOSITE]:
        out.append("with water in view the near air is not laid once, before it: the water takes its floor's, or the land's twice")
    # no step in time: the far air coming and going, the worst frame's change of land at 1300 yards, against the row's own move of 0.03
    for dt in (1.0 / 160.0, 1.0 / 60.0, 1.0 / 30.0):
        now, worst = 0.0, 0.0
        seen = lambda share: float(np.interp(1300.0, z, row_of(far_air_rate(s, 22.5, end, share=share)[0], 0.0) * far_air_near(s, z, far_air_rate(s, 22.5, end, share=share)[1], 0.0)))
        step = float(s.far_follow(dict(s.env, seconds=dt, switched=False, kFarAirFollow=s.far_constants["kFarAirFollow"])))
        before = seen(now)
        for _ in range(60):
            now += (1.0 - now) * step
            after = seen(now)
            worst = max(worst, abs(after - before))
            before = after
        if worst > 0.03:
            out.append("as the far air comes land at 1300 yards moves %.3f in one frame at %.0f a second" % (worst, 1.0 / dt))
    # what draws after the composite: the rate that leaves the product at the model's distance, or none at no air
    for near_per_yard in (0.0, 0.002, 0.004):
        rate = 1.75
        for d in (30.0, 150.0, 400.0, 1300.0, 4000.0, 7000.0):
            env = dict(s.env, distance=d, start=0.0, end=end, rate=rate, logf=np.log, **{"CShaderEffect::s_farAir.x": near_per_yard, "CShaderEffect::s_farAir.y": 0.0, "CShaderEffect::s_farAir.z": s.far_constants["kFarAirKnee"] - s.far_constants["kFarAirKneeSoft"], "CShaderEffect::s_farAir.w": 0.5 / s.far_constants["kFarAirKneeSoft"]})
            env["past"] = float(s.after_past(env))
            env["over"] = float(s.after_over(env))
            env["t"] = float(s.after_t(env))
            env["yards"] = float(s.after_yards(env))
            env["left"] = float(s.after_left(env))
            got = float(s.after_rate(env))
            drawn = (1.0 - d / end) ** got
            want = (1.0 - d / end) ** rate * float(far_air_near(s, np.array([d]), near_per_yard, 0.0)[0])
            if abs(drawn - want) > 1e-4:
                out.append("a see-through model at %.0f yards reads %.4f, the composite leaves %.4f" % (d, drawn, want))
    return out


def view_faults(s):
    """Retail's View Distance (ledger LR52): the levels' rows retail's, the fog's end and the far objects' reach retail's +1212 at each level, the switch on as it ships and back to the far clip at 0"""
    out = []
    if tuple(s.reach_row) != RETAIL_FAR_CLIP:
        out.append("the levels' horizon %s, retail's farClip %s" % (s.reach_row, RETAIL_FAR_CLIP))
    if tuple(s.start_row) != RETAIL_HORIZON_START:
        out.append("the levels' horizonStart %s, retail's %s" % (s.start_row, RETAIL_HORIZON_START))
    reach_line = parse(s.grab(FAROBJ, r"const float reach = (World::s_retailViewDistance .*?);"))
    if "info->m_farClip = fogFar;" not in s.t[FRAME]:
        out.append("DayNight's far clip is not fogFar: the fog's end is not the one evaluated here")
    # a player's own horizonStart past the far clip, and under retail's least: 0x1014577e0 takes the far clip less 66.67, 0x1013F56E0 the clamp
    for level, own, want in ((0, 6000.0, 1433.333336), (9, 6000.0, 6000.0), (9, 200.0, 400.0)):
        env = dict(s.env, **{"World::s_horizonFarClipScale": s.reach_row[level] / s.full_row[level], "World::s_farClip": s.full_row[level], "World::s_horizonStart": own})
        got = s.retail_horizon_start(env)
        if abs(got - want) > 0.01:
            out.append("level %d, horizonStart %.0f: +1212 is %.2f, retail's %.2f" % (level + 1, own, got, want))
    for level in range(10):
        full, reach = s.full_row[level], s.reach_row[level]
        far = s.fog(4.5 * 0.0005, 0.25, full, reach, True, False, None, s.start_row[level])[0]
        want = max(retail_fog_end(level), full)
        if abs(far - want) > 0.5:
            out.append("level %d: the fog ends at %.1f, retail's %.1f" % (level + 1, far, want))
        old = s.fog(4.5 * 0.0005, 0.25, full, reach, True, False, None, s.start_row[level], retail_view=0)[0]
        if abs(old - reach) > 0.5:
            out.append("level %d, retailViewDistance 0: the fog ends at %.1f, not the far clip %.0f as before" % (level + 1, old, reach))
        env = dict(s.env, horizon=reach, **{"World::s_horizonFarClipScale": reach / full, "World::s_farClip": full, "World::s_horizonStart": s.start_row[level], "World::s_retailViewDistance": 1, "std::min": np.minimum})
        env["World::RetailHorizonStart"] = lambda env=env: s.retail_horizon_start(env)
        got = float(reach_line(env))
        if abs(got - min(retail_fog_end(level) + 33.333332, reach)) > 0.5:
            out.append("level %d: far objects reach %.1f, retail's %.1f" % (level + 1, got, min(retail_fog_end(level) + 33.333332, reach)))
    switch = re.search(r'CVar::Register\("retailViewDistance", "[^"]*", 1, "(\d)", \[\]\(CVar\*, const char\*, const char\* value, void\*\) -> bool \{\s*World::s_retailViewDistance = SStrToInt\(value\) != 0 \? 1 : 0;', s.t[PARAM])
    if not switch or switch.group(1) != "1":
        out.append("retailViewDistance is not on as it ships, or does not reach the engine")
    return out


def walk(s, rows, levels=range(10), first_fault=False, report=None):
    """Every line against every row: returns the faults and the number of cases."""
    faults = []
    cases = 0

    def fault(text):
        faults.append(text)
        if report:
            report(text)

    for text in (view_faults(s) + sun_faults(s) + air_faults(s) + far_air_faults(s))[:30]:
        fault(text)
    if first_fault and faults:
        return faults, cases
    # the map's rule and the levels' own order
    if sorted(s.lod_maps) != ["Azeroth", "Kalimdor", "Northrend"]:
        fault("the maps read for far land are %s" % s.lod_maps)
    # the rule by what it answers, not its text: no area needs no bytes; an area needs its offset, in the file, with a whole picture after it
    for no_area, offset, size, want in ((True, 0, 100, True), (False, 0, 100000, False), (False, 200000, 100000, False), (False, 99000, 100000, False), (False, 90000, 100000, True)):
        got = bool(s.tile_rule(dict(s.env, no_area=no_area, offset=offset, size=size)))
        if got != want:
            fault("a map's tile: no area %s, offset %d of %d answers %s" % (no_area, offset, size, got))
    for level in levels:
        full, reach = s.full_row[level], s.reach_row[level]
        if reach <= full:
            fault("level %d: the reach %.0f is not past the far clip %.0f" % (level, reach, full))
        z = np.unique(np.concatenate([np.linspace(0.0, reach, 201), [full - 0.01, full, full + 0.01]]))
        for row in rows:
            name, per_yard, mult, volume_end, band = row
            if per_yard is None:
                # a row with no density of its own: the rate CalcFogRate gives it, 0.9 at the least
                per_yard = max(s.calc_fog_rate(mult * band, max(band, 27.8), 700.0), 0.9) * 0.0005
            for override in OVERRIDES:
                plain = {}
                for water in (False, True):
                    for far_land in (True, False):
                        cases += 1
                        far, start, end, rate = s.fog(per_yard, mult, full, reach, far_land, water, override, s.start_row[level])
                        if far_land and far <= full:
                            continue    # retail's horizonStart at the full terrain's far clip (levels 1 to 4): no far land's fog, the case without it holds
                        tag = "level %d %s per yard %.5f share %.2f override %s water %s far land %s" % (level, name, per_yard, mult, override, water, far_land)
                        if end <= start:
                            if far_land or override:
                                fault(tag + ": start %.1f at or past the end %.1f" % (start, end))
                            continue
                        curves = s.constants(start, end, rate)
                        seen = {program: s.visible(program, z, curves["composite" if program == "composite, no far land" else program]) for program in s.factors}
                        ref = seen["far mesh"]
                        for program, values in seen.items():
                            if np.nanmax(np.abs(values - ref)) > 1e-5:
                                fault(tag + ": %s differs from the far mesh by %.5f" % (program, np.nanmax(np.abs(values - ref))))
                        if np.isnan(ref).any():
                            fault(tag + ": the factor is no number")
                            continue
                        plain[(far_land, water)] = ref
                        if far_land:
                            a = s.alpha(z, full, volume_end, 1.0)
                            share = s.land_share(ref, a)
                            if override is None:
                                if abs(end - retail_fog_end(level)) > 1.0:
                                    fault(tag + ": the fog ends at %.0f, retail's horizonStart %.0f (LR52)" % (end, retail_fog_end(level)))
                                want_start = min(mult * min(end, 3000.0), end * 0.99)     # retail's: 0x1005b7550
                                if abs(start - want_start) > 0.5:
                                    fault(tag + ": the fog starts at %.1f, retail's rule %.1f" % (start, want_start))
                                slope = rate / (end - start)
                                want = per_yard * (2.0 if water else 1.0)
                                if abs(slope - want) > want * 1e-3:
                                    fault(tag + ": the slope at the start is %.6f, the row's density %.6f" % (slope, want))
                        else:
                            share = np.where(z >= full, 0.0, ref)     # the silhouette's: FF fog from 0 to 1
                            if end > full + 1.0:
                                fault(tag + ": the fog passes the far clip: %.0f" % end)
                            if override is None and float(s.visible("far mesh", np.array([full]), curves["far mesh"])[0]) > 1e-3:
                                fault(tag + ": land shows at the far clip with no far land")
                        rise = np.diff(share)
                        if (rise > 1e-7).any():
                            i = int(np.argmax(rise))
                            fault(tag + ": %.4f at %.0f yards after %.4f at %.0f" % (share[i + 1], z[i + 1], share[i], z[i]))
                        at_end = float(s.visible("far mesh", np.array([end]), curves["far mesh"])[0])
                        if at_end > 1e-3:
                            fault(tag + ": %.4f still shows at the fog's end %.0f" % (at_end, end))
                        if override and end > override[0] + 0.5:
                            fault(tag + ": the fog ends at %.0f, past the override's %.0f" % (end, override[0]))
                        if override and z.max() > end:
                            past = ref[z > end + 0.01]
                            if past.size and past.max() > 1e-6:
                                fault(tag + ": %.4f shows past the override's end" % past.max())
                for far_land in (True, False):
                    if (far_land, False) in plain and (far_land, True) in plain and override is None and rate > 0:
                        if (plain[(far_land, True)] - plain[(far_land, False)]).max() > 1e-6:
                            fault("level %d %s far land %s: land shows more under water than in the air" % (level, name, far_land))
                if first_fault and faults:
                    return faults, cases
    # the sky's colour: a pixel the fog holds whole is the fog's colour whatever the volume holds; none of the volume's glow there
    for alpha in (0.0, 0.3, 0.9):
        env = dict(s.env, fog_a=alpha, visible=0.0, cFarFogColor=0.5, fog=0.3, scene=0.5)
        if abs(float(s.mix(env)) - 0.5) > 1e-6:
            fault("at no land the composite is not the fog's colour: %.4f, volume %.1f" % (float(s.mix(env)), alpha))
        if abs(float(s.glow(env))) > 1e-6:
            fault("at no land the composite's glow weighs %.3f" % float(s.glow(env)))
        env = dict(env, visible=1.0, scene=0.2)
        if abs(float(s.mix(env)) - (0.2 * (1.0 - alpha) + 0.3)) > 1e-6:
            fault("at all land the composite is not the volume over the scene")
    return faults, cases


def main():
    quick = "--quick" in sys.argv
    texts = {}
    for path in FILES:
        with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace", newline="") as f:
            texts[path] = f.read().replace("\r\n", "\n")
    try:
        s = Shipping(texts)
    except (ValueError, KeyError) as e:
        print("FAIL: the source no longer reads:", e)
        return 1
    rows = table_rows()
    every = rows[::10] if quick else rows
    bad = []
    faults, cases = walk(s, every, report=lambda text: print("FAIL", text) if len(bad) < 30 and not bad.append(text) else None)

    # the far air's shares, by the same lines
    z = np.array([1300.0, 2000.0, 4000.0, 7000.0])
    for density, start, name in ((4.5, 0.0, "Elwynn, Dragonblight"), (3.0, 600.0, "Barrens' noon"), (6.0, 0.0, "Stranglethorn"), (9.0, 0.0, "Duskwood"), (14.0, 0.0, "Tirisfal")):
        row = density * 0.0005 * (10000.0 - start)
        rate, near = far_air_rate(s, row, 10000.0 - start)
        print("far air, %-22s rate %5.2f to %5.2f, near per yard %.6f: before %s, after %s" % (name, row, rate, near, " ".join("%.2f%%" % (100.0 * (1.0 - (d - start) / (10000.0 - start)) ** row) for d in z), " ".join("%.2f%%" % (100.0 * (1.0 - (d - start) / (10000.0 - start)) ** rate * float(far_air_near(s, np.array([d]), near, start)[0])) for d in z)))

    for per_yard, name in ((4.5 * 0.0005, "density 4.5, Elwynn's"), (1.5 * 0.0005, "stock's clearest row, rate 1.5")):
        for level in (0, 3, 6, 9):
            full, reach = s.full_row[level], s.reach_row[level]
            _, start, end, rate = s.fog(per_yard, 0.0, full, reach, True, False, None, s.start_row[level])
            points = np.array([full / 2.0, full, full * 1.3, (full + reach) / 2.0, reach * 0.9, reach])
            print("level %d, full terrain %4.0f, reach %5.0f, %-30s %s" % (level, full, reach, name, " ".join("%.0f:%.3f" % pair for pair in zip(points, s.visible("far mesh", points, s.constants(start, end, rate)["far mesh"])))))

    print("levels 10, rows %d, overrides %d, in and out of water, far land and none: %d cases: %s" % (len(every), len(OVERRIDES) - 1, cases, "FAIL %d" % len(faults) if faults else "every line holds"))

    # the check itself: one line of the source changed, in a copy: each must fail
    sample = rows[::97] + rows[-35::3]
    passed = []
    for name, path, old, new in MUTATIONS:
        if old not in texts[path]:
            print("FAIL: the mutation %r has no line to change in %s" % (name, path))
            passed.append(name)
            continue
        changed = dict(texts)
        changed[path] = texts[path].replace(old, new)
        try:
            mutated, _ = walk(Shipping(changed), sample, first_fault=True)
            caught = mutated[0] if mutated else None
        except (ValueError, KeyError, ZeroDivisionError) as e:
            caught = "the source no longer reads: %s" % e
        print("%-5s %-72s %s" % ("caught" if caught else "PASSED", name, (caught or "")[:110]))
        if not caught:
            passed.append(name)
    if passed:
        print("FAIL: mutated source passes, so the check proves nothing there: %s" % passed)
    print("mutations %d, caught %d" % (len(MUTATIONS), len(MUTATIONS) - len(passed)))
    return 1 if faults or passed else 0


if __name__ == "__main__":
    sys.exit(main())
