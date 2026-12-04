# The rows of docs/verification/VERIFICATION_MAP.md, by hand: one per feature. build.py joins them to git and the code.
# R(id, name, authority, lane, reach, files, subj, claim, what, level, note)
#   lane   the lane whose topic it is; build.py turns it into GAP when nothing leads that lane to it
#   reach  1 every session, 2 most play, 3 now and then, 4 rarely, 5 no player meets it
#   files  basenames, or path parts ending in /, that belong to this row
#   subj   regex on commit subjects, for commits the files do not place
#   claim  regex on the documents: a hit in TASKS, ISSUES, the status pages or the audits is a claim
#   level  set by hand where the rule in build.py would say too much
ROWS = []
GROUP = [None]


def G(name):
    GROUP[0] = name


def R(id, name, auth, lane, reach, files='', subj='', claim='', what='', level=None, note=''):
    ROWS.append(dict(id=id, name=name, auth=auth, lane=lane, reach=reach, files=files.split(), subj=subj,
                     claim=claim, what=what, level=level, note=note, group=GROUP[0]))


G('Skyriding and movement')
R('mv.glide', 'Glide as a movement mode', 'retail', 'sky', 2, 'MovementGlide.cpp MovementShared.cpp MovementShared.h Movement.cpp Movement.h',
  r'glide is a movement mode|glide flies and moves|keyboard pitch|ground debounce', r'SKYRIDING_AUDIT|glide',
  'the glide in closed form from an anchor, its statuses and events, the mapping to 3.3.5 flight', 'IDA')
R('mv.step', 'Skyriding flight step and abilities', 'retail', 'sky', 2, 'Skyriding.cpp GlideEventData.inc retail_glide_events.py skyriding.md skyriding.json skyriding-port.md skyriding-tree.md skyriding-tree.json skyriding-tree-port.md world_retail_spells_skyriding.sql world_retail_spells_skyriding-tree.sql retail_flight_files.py', r'[Ss]kyriding|the mount with the glide',
  r'[Ss]kyriding', 'flight step, abilities, charges on their buttons, bar page, style switch, clips, kits, view', 'IDA')
R('mv.tree', 'Skyriding talent tree', 'retail', 'sky', 3, 'SkyridingTree.cpp SkyridingTreeData.inc retail_skyriding_tree.py', r"Skyriding's tree",
  r'[Ss]kyriding.{0,40}tree|tree.{0,30}[Ss]kyriding', 'the tree shown through C_Traits, nodes by level', 'DATA')
R('mv.input', 'Input under a glide', 'retail', 'sky', 2, 'InputControl.cpp InputControl_Scripts.cpp InputControl.h EvtInput.cpp', '',
  r'advFlyPitch|click-to-move|InputControl', 'mouse and key input, double jump into flight', 'IDA')
R('mv.realm', 'Skyriding, realm side', 'retail', 'realm', 2, 'SkyridingScripts.cpp mod_atherion_skyriding.conf.dist 14-skyriding.patch 17-water-capitals.patch character_skyriding.sql atherion_skyriding_q3.sql atherion_flight_style.sql', r'Skyriding, realm',
  r'SkyridingScripts|14-skyriding', 'relay, permission, abilities, charges, validation, FALLING; the character\'s stored charges and flight style', 'MEAS', 'deployed 2026-10-31 11:05, first proof Batch 13 (SERVER_STATUS); e61df580\'s guard waits on the realm rebuild (KNOWN_ISSUES)')
R('mv.units', 'Other units gliding', 'retail', 'sky', 3, '', r"other units' glides",
  r"[Oo]ther units", 'other players seen gliding, by GUID, replayed in one client', 'MEAS')
R('mv.flyzones', 'Flying over Azeroth', 'ours', 'proof', 2, '16-azeroth-flight.patch', r'Flying over Azeroth',
  r'Eastern Kingdoms and Kalimdor|[Ff]lying over Azeroth|flight_areas', 'Eastern Kingdoms and Kalimdor flown: a choice of ours, 3.3.5 had no such rule', None)
R('mv.base', 'Base movement', 'retail', 'proof', 1, '', '', r'Movement 1:1',
  'walking, swimming, jumping, collision: the step is still 3.3.5, ISSUES 45 asks for retail', 'UNVERIFIED', 'ISSUES 45 open, no work against retail recorded')

G('Spells and spell visuals')
R('sp.unit', 'Unit_C and Player_C', 'retail', 'proof', 1, 'Unit_C.cpp Unit_C.h Player_C.cpp Player_C.h', r'', r'Unit_C|0x101b903a0|0x101bed480', 'one file, 64 tagged sites: mount clips, glide, kits, retail bodies, plates, beams, dead targets; each has its row, this is where they join', 'BIN')
R('sp.records', 'Retail visuals as engine records', 'retail', 'proof', 1, 'SpellVisuals.cpp SpellVisuals.h Visuals.h retail_spell_visuals.py spell_visual_sweep_list.py CastVisual.cpp retail_spell_walk.py spell_runtime_check.py', r"[Ss]pell visuals|Retail visuals for every spell",
  r'[Ss]pell visual', 'kits and visuals of 27,775 spells on the engine\'s records, ranks, renumbered spells, conditions', 'BIN')
R('sp.animkit', 'AnimKits', 'retail', 'proof', 1, 'AnimKit.cpp', r'AnimKit', r'AnimKit', 'AnimKits on units, bone priorities, attach kits, group kits', 'BIN')
R('sp.pos', 'Positioners', 'retail', 'proof', 1, 'Positioner.cpp Positioner.h positioner_shim.cpp', r'[Pp]ositioner', r'[Pp]ositioner', 'retail positioners, styles, impact, loading wait', 'BIN', 'its 2,913 identical came from the oracle REPROOF.md rules out')
R('sp.effects', 'Kit effects', 'retail', 'vis', 1, 'PositionerEffects.cpp retail_dissolve_files.py retail_litsphere_files.py', r'Edge glow as retail|Beams and retail|Unit sounds as retail|State kits|Mount specials|ShadowMonk|Special unit effects|Gradient|Dissolve, kit effect|^Deep pass: dissolve|LitSphere',
  r'kit effect|Edge glow|[Bb]eams|State kits|ShadowMonk|procedural', 'kit effect types, edge glow, beams, unit sounds, state kits, gradient, ShadowMonk, procedural kinds', 'BIN', 'procedural 18-34, kit types 9, 18: UNVERIFIED (Batch 7)')
R('sp.curve', 'Curves', 'retail', 'proof', 4, 'Curve.cpp curve_check.py', '', r'\bCurve\b', 'retail Curve evaluation', 'BIN')
R('sp.cam', 'Camera effects', 'retail', 'proof', 2, 'CameraEffects.cpp CameraNoise.inc UnitCombat_C.cpp', r'Camera effects as retail', r'[Cc]amera effects|shakes, sways', 'shakes, sways, rolls, FOV pulses from kits', 'BIN')
R('sp.missile', 'Missile motions', 'retail', 'proof', 2, 'Missile_C.cpp Missile_C.h SimpleScript.cpp', r"[Mm]issile", r'[Mm]issile', 'retail motion scripts, attachments, rows after a set\'s first', 'BIN', 'firing rule of later rows UNVERIFIED (Batch 7)')
R('sp.effectc', 'Effect objects', 'retail', 'proof', 2, 'Effect_C.cpp Effect_C.h Corpse_C.cpp DynamicObject_C.cpp', r'corpse kit', r'corpse kit|Effect_C|[Ll]oot sparkle|area kit', 'attached models, start delays, variations, loot sparkle, corpse and area kits', 'BIN')
R('sp.cast', 'Casting in Spell_C', 'retail', 'proof', 1, 'Spell_C.cpp Spell_C.h SpellTable.cpp DanceStudio.cpp', r'', r'Spell_C|DEST_TARGET_ALLY|UNIT_SPELLCAST_SENT', 'cast path changes: interface spells, retail targets, sent event, toy cooldowns', 'BIN')
R('sp.ledger', 'Spell ledger', 'retail', 'realm', 3, 'retail_spell_ledger.py retail_spells.py spell_parts.tsv spell_icons.tsv spells-84996-84997-84998.md spells-84996-84997-84998.json spells-84996-84997-84998-port.md world_retail_spells_spells-84996-84997-84998.sql', r'[Ll]edger of every aspect', r'spell ledger|retail_spell_ledger|retail_spells', 'every aspect of a retail spell and how it is ported', 'DATA')
R('sp.interface', 'Interface spells', 'retail', 'proof3', 3, '', r'Retail interface spells', r'interface spell|FindInterfaceSpell', 'spells only the interface has, shown and cooled down though the realm has no row', None)
R('sp.shadercache', 'Shader compile off the frame', 'ours', 'vis', 1, 'CGxShaderHlsl.cpp CGxShaderHlsl.h', r'Frame drops while casting', r'Cache.Shaders|shaders compiled on|cast_frames', 'files in Cache\\Shaders and a background pool: no compile on the frame', 'MEAS', 'our engine, no retail rule (Batch 7)')
R('sp.arachno', 'Arachnophobia mode', 'retail', 'proof3', 3, 'Arachnophobia.cpp ArachnophobiaData.inc retail_arachnophobia.py arachnophobia.lua', r'Arachnophobia', r'Arachnophobia', 'spiders replaced by retail\'s table, procedural type 0', 'BIN')

G('Rendering')
R('rn.m2shaders', 'M2 drawn by retail shaders', 'retail', 'proof2', 1, 'M2RetailRender.cpp M2RetailRender.h m2_render_census.py', r"Retail models drawn|guild and illumination|Projected batches",
  r'combiner|M2RetailRender|retail shaders|[Pp]rojected batch', 'every combiner mode, edge fade, retail light and fog, guild and illumination shaders', 'BIN', 'TASKS: combiner modes a reading of DXBC, no rendered comparison')
R('rn.particles', 'Particles and ribbons', 'retail', 'proof2', 1, 'ParticleSystem2.cpp ParticleSystem2.h RibbonEmitter.cpp RibbonEmitter.h SceneDepth.cpp', r'[Pp]articles?\b', r'[Pp]article|[Rr]ibbon', 'retail particle shaders, three textures, EXP2, TXAC, gravity vectors, geoset emitters, three-texture ribbons', 'BIN')
R('rn.terrain', 'Retail terrain', 'retail', 'proof2', 2, 'world_mips.py MapRenderChunkRetail.cpp MapRenderChunk.cpp MapRenderChunk.h MapArea.cpp MapArea.h MapChunk.cpp Map.cpp Map.h', r'Retail terrain|[Rr]etail maps?\b',
  r'[Rr]etail terrain|MapRenderChunkRetail|_tex0', 'retail WDT and ADT read, terrain shaders: on retail maps (the camps) only; the 3.3.5 world keeps its chunks', 'DATA', 'falls back to the engine\'s chunk when not ready (census 5)')
R('rn.wmo', 'Retail map objects', 'retail', 'proof2', 2, 'MapObjRetail.cpp MapObj.cpp MapObj.h MapObjGroup.cpp MapObjGroup.h MapObjRead.cpp MapObjDef.h', r'[Mm]ap objects|split groups', r'[Mm]ap object|MapObjRetail|WMO', 'retail WMO read by token, MPY2, split groups, drawn by retail shaders', 'DATA')
R('rn.light', 'Retail light', 'retail', 'proof2', 1, 'RetailLighting.cpp RetailLighting.h DayNight.cpp DayNight.h Lights.cpp Lights.h MapLights.cpp MapLights.h M2Light.cpp M2Light.h', r"\b[Ll]ight\b", r'[Rr]etail.{0,20}light|LightData|hemispher', 'hemisphere, sun, light buffer, a map\'s own lights, sky by FileDataID', 'DATA')
R('rn.fog', 'Retail fog', 'retail', 'proof2', 1, 'RetailFog.cpp RetailFog.h', r"[Ff]og\b", r'[Ff]og\b', 'height fog, gradients, sun, curves, as the shader', 'DATA')
R('rn.ffx', 'Full screen glow', 'retail', 'proof2', 1, 'RetailShaders.h PassBox4.cpp PassGauss4.cpp PassGlow.cpp PassGlowWave.h FFX.cpp EffectGlow.cpp', r"Retail's glow", r'ffxbox4|ffxglow|[Gg]low pass', 'ffxbox4, ffxgauss4, ffxglow from DXBC, over everything', 'DATA')
R('rn.texgen', 'Projected textures on D3D11', '3.3.5', 'proof2', 1, 'CGxD3d11FixedFunction.cpp', r'Projected textures land', r'texgen', 'target circle, blob shadow, reticle: D3D9\'s ISetTexGen brought to D3D11', 'MEAS')
R('rn.outline', 'Object outlines', 'retail', 'vis', 1, 'Outline.cpp outline.py outline_setup.lua', r'[Oo]utline', r'[Oo]utline', 'four programs from DXBC, stencil ids, CPU side a helper\'s reading', 'DATA', 'CPU side UNVERIFIED: needs IDA')
R('rn.selfhl', 'Self Highlight', 'retail', 'vis', 2, 'self_highlight.lua', r'[Ss]elf [Hh]ighlight', r'Self Highlight', 'circle and outline through retail\'s setting', 'UNVERIFIED', 'retail\'s rule unread')
R('rn.scene', 'World frame and scene order', '3.3.5', 'proof2', 1, 'shadow.cpp CWorldSceneRender.cpp World.cpp World.h WorldFrame.cpp scene_diff.py WorldFrame.h', '', r'blob shadow|WorldFrame', 'world frame order, effect lifetimes, retail batches in shadows', None)
R('rn.liquid', 'Retail liquids', 'retail', 'proof2', 3, 'Liquids.cpp Liquids.h', '', r'[Ll]iquid', 'a retail liquid mapped to the client\'s of its kind', None)
R('rn.owed', 'Render features owed', 'retail', 'ui', 3, '', '', r'Features owed', 'what retail has and this client does not: Ride Along, Real Time Chat Filtering. Render Scale, FXAA, Target FPS are built (rn.post)', 'NONE', 'PROJECT_STATUS, Features owed; CMAA dropped, no compute stage here')
R('rn.post', 'Render scale, FXAA, Target FPS, screen fade', 'retail', 'proof2', 1, 'CGxD3d11Post.cpp RetailPostPrograms.inc retail_post_inc.py EffectFade.cpp EffectFade.h', r'[Rr]ender scale|FXAA|Target FPS', r'Render Scale|FXAA|ffxAntiAliasing|Target FPS|EffectFade',
  'retail\'s last passes of the world from DXBC: resample, FSR, FXAA, DynamicRenderScale; ScreenEffect kind 4', 'MEAS', 'proofs F285, F281 run on a lane\'s build, not on one build of main; a scale over 1 reads as 1, CMAA dropped')
R('rn.sky', 'Sky dither and sky files', 'retail', 'proof2', 1, 'RetailSkyPrograms.inc DayNightRender.cpp CGxD3d11Sky.cpp retail_sky_files.py retail_sky_hd.py sky_archives.py sky_audit.py sky_run.py sky_target.py SKY.md ledger/U.md sky_capitals.py sky_cities.py sky_city_run.py sky_measure.py sky_models.py glow_rows.py mapobj_compile.py light_rows.py RetailLightSets.inc', r'^Sky, water, light', r'dnsky|skyDither',
  'retail\'s blue noise dither on band skies, the sky files no pack held, who wins each file', 'DATA', 'dither ran, its effect not measured: no zone measured draws bands (SKY_WATER_LIGHT); model skies still band')
R('rn.ssao', 'Retail ambient occlusion, quality pass', 'retail', 'history', 2, 'CGxD3d11Ssao.cpp CGxD3d11Cmaa2.cpp GraphicsQuality.cpp WorldFrame.cpp quality.py onupdate.py Q.md RENDER_QUALITY.md',
  claim='retail ASSAO programs over what is opaque; first sight off the frame thread')
R('rn.zerofail', 'Every shader through the client path, offline', 'retail', 'history', 2, 'shader_zero_fail.py shader_check.cpp ShaderTranslator.cpp',
  claim='no generated program refused')
R('rn.ground', 'Retail ground and props', 'retail', 'glue', 2, 'retail_ground_assets.py retail_ground.py MapRenderChunkRetail.cpp PatchFiles.cpp CGxD3d11Clutter.cpp CDetailDoodadData.h DetailDoodad.cpp DetailDoodad.h RetailClutter.h', '',
  r'retail-ground|RETAIL_GROUND', "every terrain layer, clutter row and placed doodad against retail's file, the ground by retail's terrain program, retail's decoration on ground that is ours", 'IDA', note='docs/verification/RETAIL_GROUND.md')
R('rn.worldcode', 'Retail world by its code', 'retail', 'proof2', 2, 'retail_world_code.py World.cpp CWorldSceneRender.cpp CGxD3d11State.cpp RetailLighting.cpp RetailClutter.cpp MapLoad.h SceneOcclusion.cpp SceneOcclusion.h SceneOcclusionRules.h MapChunk.h', '',
  r'RETAIL_WORLD_CODE|ledger/X', "retail's frame, ground, buildings, doodads and lights read down from 0x10145C640; doodads by retail's rule, clutter's speed in rain, a depth prepass with the occlusion in the programs", 'IDA', note='docs/verification/RETAIL_WORLD_CODE.md')
R('rn.water', 'Retail water', 'retail', 'move', 2, 'Liquid.h LiquidSettingsBank.cpp MaterialWater.cpp MaterialMagma.cpp water_run.py F994.lua MaterialWaterRetail.cpp RetailWaterPrograms.inc Unit_C.cpp GraphicsQuality.cpp WorldFrame.cpp CGxDevice.h CGxDevice.cpp CGxDeviceD3d11.h CGxDeviceD3d11.cpp CGxD3d11Resources.cpp CGxD3d11State.cpp shader_check.cpp retail_water_check.py retail_water_files.py retail_water_hlsl.py client_assets.py water_measure.py LiquidRenderer.cpp MapChunkLiquid.cpp', r'^Sky, water, light|^Retail water', r'retailWater|MaterialWaterRetail',
  'retail\'s water, lava, slime programs at every detail, sky reflection, ripple simulation, rain, screen under water, on by default', 'UNVERIFIED', 'code matched to retail, no client has run it; what is owed in docs/ledger/I.md')
R('rn.shadow', 'Shadow maps: the ground casts, jump anchor', 'retail', 'proof2', 1, 'shadow_soft_reach.py shadow_tiles_check.py CGxD3d11ShadowTiles.cpp ShadowCache.cpp ShadowCache.h ShadowFit.h ShadowQuery.cpp ShadowQuery.h Northlight.py shadow_soft.py', r'^Shadows:|Northlight', r'ShadowMapTerrain|shadowSoft',
  'terrain in the maps, retail\'s soft kernel; from Northlight the jump-stable anchor, tiny skinned parts left out', 'MEAS', 'F106, F107, F368, F369 ran on a lane build; the anchor and the skip, 2ff1ad52: proofs/Northlight.py written, no result recorded; Northlight is rewritten here, not loaded (client/NOTICE.md)')
R('rn.modellight', 'Character light blend at a door', 'retail', 'proof2', 1, 'MapEntity.cpp MapEntity.h model_light.py', r"model's light", r'BlendLight',
  'a model\'s light walks to its place\'s at 255 a second, CMapEntity::BlendLight, 0x101355900', 'MEAS', 'f0deba1e on slot 3: 186 of 255 in a frame before, 5.9 at most after; floats and elapsed time where retail has bytes; no creature or other player seen crossing; Hellfire\'s report not reproduced (RENDERING_REVIEW)')
R('rn.sharptext', 'Sharp Text (Lexara)', 'ours', 'proof3', 1, 'GxuFontMsdf.cpp GxuFontMsdf.h GxuFontFace.cpp GxuFontFont.cpp GxuFontFont.h GxuFontTextureCache.cpp GxuFontString.cpp GxuFontMiscClasses.cpp S_fonts.py', r'Sharp Text|Lexara', r'Sharp Text|Lexara|msdfText',
  'distance field text on D3D11, Lexara, on by default, layout left as the game\'s', 'MEAS', 'S_fonts 2712 of 2712 at 1920x1080, 51 cells fail at 1280x720; the last shader change built, not run; no pixel comparison with retail, whose text is Slug and bitmaps')
R('rn.luxvelum', 'LuxVelum volumetric fog', 'ours', 'proof3', 1, 'LuxVelum.cpp LuxVelum.h CGxD3d11LuxVelum.cpp GxLuxVelum.h LuxVelum.py shaft_check.py CGxD3d11Shafts.cpp', r'LuxVelum', r'LuxVelum|luxVelum',
  'a fork of CoAVolFog fitted to this device: march, temporal filter, composite, god rays; on by default', 'MEAS', 'cost and flicker measured on a shared machine (SKY_WATER_LIGHT); retail\'s fog is a compute pass, against it unmeasured; panels sweep not run on this build')
R('rn.froxel', 'Fog in a volume, bounced light by probes, far terrain, contact shadows', 'ours', 'proof3', 2, 'far_colors.py far_albedo.py far_air_read.py far_air_sky.py far_objects.py MapFarObjects.cpp fog_curve.py far_land_read.py ssao_read.py CGxD3d11Froxel.cpp CGxD3d11Gi.cpp CGxD3d11Contact.cpp water_fields.py MapLowDetail.cpp MapLowDetail.h',
  r'[Ff]roxel|giProbes|farTerrain|[Cc]ontact shadows', r'fogFroxel|giProbes|farTerrain|contactShadows', 'the volume on (docs/ledger/LR8.md: measured); far terrain on, retail\'s three maps (docs/ledger/LR14.md: measured); probes and contact shadows off: built and compiled, not measured', 'UNVERIFIED', 'docs/ledger/AC.md')
R('rn.pbrwater', 'Our physically based water', 'ours', 'proof3', 2, 'CGxD3d11PbrWater.cpp GxPbrWater.h WOW_FOREVER.md AC.md',
  r'PBR water|physically based water', r'waterPbr', 'wave spectra by FFT, a surface pass, a resolve, 3.3.5 meshes; off by default', 'UNVERIFIED', 'docs/ledger/AC.md')
R('rn.lumenveil', 'Lumenveil lamps, spell light, wet surfaces', 'ours', 'proof3', 2, 'lamp_lights_survey.py Lumenveil.cpp Lumenveil.h CGxD3d11Lumenveil.cpp GxLumenveil.h Lumenveil.py', r'Lumenveil', r'Lumenveil',
  'what LuxVelum lacked of Lumenveil, rewritten for this device, four variables off by default', 'UNVERIFIED', 'built, not run: no cost, no flicker measure, no look; GPL-2.0 beside GPL-3.0 for the owner (KNOWN_ISSUES)')
R('rw.world', "Retail's world files: map objects, their textures, Reforged's tiles", 'retail', 'sky', 1, 'retail_world_assets.py retail_world_bounds.py RETAIL_WORLD_ASSETS.md ledger/S.md', r'retail world', r'retail-world',
  what='Every map object and texture it names, file by file, every check per file; a run reads loaded bounds back', note='docs/verification/RETAIL_WORLD_ASSETS.md')
R('rn.reforged', "Project Reforged's world", 'ours', 'proof3', 1, 'reforged_gaps.py reforged_world.py', r'Reforged', r'Reforged',
  'their buildings, doodads, skies, maps in the client; the doodads they lack and files they ship broken', 'MEAS', 'proofs/reforged_world.py on the final data; patch-D\'s ground against the realm\'s stock maps open; no word from Reforged on shipping (KNOWN_ISSUES)')
R('rn.m3', 'M3 models', 'retail', 'proof2', 4, 'M3Model.cpp M3Model.h M3WorldRender.cpp retail_m3.py retail_m3_pack.py retail_m3_census.md retail_m3_census_ptr.md retail_m3_census_12.1.7.70668.md retail_m3_check.py retail_m3_cpp_check.py m3_device_test.cpp m3_parse_test.cpp CGxD3d11M3.cpp', r'\bM3\b', r'\bM3\b|M3DT',
  'census, format through IDA, a reduced path drawing them beside M2 by a dev spawn', 'MEAS', 'F375 passed in a slot on a lane\'s build, not the main slot; no table names an M3, so no player meets one')
R('rn.worldart', "The world's art direction", 'ours', 'world', 1, 'world_art.py book.tsv mapping.tsv terrain_book.tsv terrain_mapping.tsv M2Art.cpp M2Art.h M2Cache.cpp MapDoodadDef.cpp MapDoodadDef.h', r"[Tt]he world's art|^The art", r'retailWorldArt|WORLD_ART',
  "a modern file of another path by look, zone by zone, on stock's placements and collision; retail's doodad levels, wind on modern models", 'MEAS', 'docs/ledger/LR33.md, docs/ledger/LR35.md, docs/verification/WORLD_ART.md: the walk, 13 mutations, 12 zones\' proof pass; costs 0 to 1.3 ms p50')
R('rn.collide', "The world's collision against retail's", 'retail', 'move', 1, 'CollideProbe.cpp CollideFlat.h MapChunk.h MapObjDef.cpp MapDoodadDef.cpp MapDoodadDef.h', r"[Tt]he world's collision|game object's doodad", r'CollideFlat|ATHERION_DEV_COLLIDE',
  "World::Intersect's shape: flat lists, terrain first, a chunk's box; a ray no longer goes through a doodad the camera last saw elsewhere", 'IDA', 'docs/ledger/LR34.md: its "Not read, not proven" stands: 0x101407F00 past its first lines, list 1\'s rule, instances, a walker on a transport, cold load')
R('rn.farsight', "Creatures seen far past 100 yards", 'ours', 'world', 1, 'far_sight_check.py unit_levels.py clip_keys.py S_far_bones.py 23-far-sight.patch far_units.py far_camp.py far_ui.py far_chase.py far_stand.py realm_tick.py', r"[Ff]ar sight|[Ff]ar units", r'FarBonesCarry|EntityCasts|ATHERION_DEV_FARUNITS',
  "the realm's sight at 400, 300, 400 with AI, speech and sound as before; far bones read less and carried; a unit's shadow by retail's rule", 'MEAS', 'docs/ledger/LR40.md: 0 frozen by band, a carry moves nothing, the realm within its limits, pops 0 and jumps 0 on a walk; S_far_bones owes a rerun on its rotation-only pose; flicker at the edge 29 to 0, one chase 0 jumps, 3 far players; the FPS in pairs is not zero; S_plates, a crowd of players and a window not read')

G('Items and models')
R('it.m2load', 'Retail M2 loader', 'retail', 'proof2', 1, 'M2Retail.cpp M2Retail.h M2Shared.cpp M2Shared.h m2info.py', r"Load retail models|^M2Shared", r'MD21|M2Retail|\.skel\b|\.anim\b', 'MD21, skins, .anim, .skel, FileDataID names, split skins', 'BIN')
R('it.m2engine', 'M2 model engine changes', 'retail', 'proof2', 1, 'M2Model.cpp M2Model.h M2Scene.cpp M2Scene.h CM2SceneRender.cpp CM2SceneRender.h', r'blend between sequences|event times', r'blend between|M2Model|0x1010b2ba0', 'sequence blending, id fallbacks, shared parent bones, bone corrections, mirrored models, world bounds', 'BIN')
R('it.displays', 'Item displays', 'retail', 'proof2', 1, 'ItemDisplays.cpp item_displays.tsv item_appearances.tsv appearances.tsv', r'item displays|[Ii]tem models|[Cc]lassic item|Classic helms', r'ItemDisplay|[Ii]tem model', 'file per race and sex, geosets by retail\'s rule, models hung on points', 'BIN')
R('it.component', 'Character component on retail items', 'retail', 'proof2', 1, 'CharacterComponent.cpp CharacterComponent.h', r'^Belts:|^Shoulders:|^Weapons:|Retail item textures|weapon flips', r'[Bb]elts?\b|buckle|sheathe|[Ss]houlders?\b', 'section textures, belts, shoulders, helms, capes, sheathe and flips, hands', 'BIN', 'TASKS: belts "every race and sex", one character drawn')
R('it.tabards', 'Tabards on retail bodies', 'retail', 'proof2', 2, 'retail_guild_tabards.py TabardModelFrame_Scripts.cpp bot_tabard.lua', r'[Tt]abard', r'[Tt]abard', 'guild colours, emblem, defaults without a guild', 'BIN', 'a guild\'s own colours still to see')
R('it.items', 'Retail items as realm items', 'retail', 'main', 2, 'retail_items.py retail_item_sweep.py retail_item_classes.py items.tsv item_sets.tsv item_set_appearances.tsv area_groups.tsv world_retail_items*.sql atherion_retail_items*.sql ItemClassData.inc retail_items_sweep.md retail_sparse_helper.py retail_sparse_helper.md', r'[Ii]tems\b|armour|every expansion',
  r'105,729|retail_items|ItemSparse|[Ee]very retail item', '105,729 items from retail tables into realm rows', 'DATA', 'a retail item\'s stats on a 3.3.5 realm: no comparison recorded')
R('it.creatures', 'Creature and effect models', 'retail', 'main', 2, 'retail_model_sweep.py retail_models_sweep.md retail_errorcube.py', r'Creature geosets|Every retail model|Every mount measured|Effects: no error cube|Effect names', r'[Cc]reature geoset|retail_model_sweep|error cube', 'creature geosets by retail\'s rule, the model sweep, no error cube', 'MEAS')
R('it.blp', 'Texture loading for retail files', 'retail', 'proof3', 1, 'blp_reload_walk.py icon_misread.py world_names.py world_names_fix.py CGxTex.h CGxTexFlags.cpp CGxTexFlags.h blp.cpp Texture.cpp Blp.cpp Blp.h Gx.cpp TextureCache.cpp texture_sweep.py Texture.h', r'4096 BLPs|4x4 textures|Missing-texture', r'BLP|4x4|8x8', 'short mips, 4096 size, no 8x8 floor, no-mip textures, missing-texture measure', 'MEAS')

G('Bodies and races')
R('bd.custom', 'Customization resolver', 'retail', 'proof2', 1, 'Customization.cpp Customization.h Bodies.h Character.cpp Character.h', r'[Cc]ustomization', r'[Cc]ustomization', 'retail customization choices resolved in the client, unlocked choices, geosets', 'BIN')
R('bd.composite', 'Composite kernels', 'retail', 'proof2', 1, 'Composite.cpp Composite.h', r'^retail: Composite', r'[Cc]omposite', 'skin composited with retail\'s kernels', 'BIN')
R('bd.world', 'Retail bodies in the world', 'retail', 'proof2', 1, 'retail_body_slots.py body_walk.py WorldBodies.cpp SelectionBodies.cpp every_body.py retail_body_audit.py retail_race_sweep.py retail_body_audit.md retail_races_sweep.md', r'[Ee]very race|retail bodies|their own retail', r'[Ee]very race|retail bod', 'every race drawn as its retail body, in the world and on selection', 'BIN', 'TASKS: "every race and sex"; Batch 9 measures')
R('bd.races', 'Races on client and realm', 'retail', 'proof2', 1, 'Races.cpp FactionRaces.inc realm_races.py realm_faction_races.py retail_races.py world_atherion_races.sql 02-races.patch AlternateFormScripts.cpp atherion_retail_forms.sql spells-68996-351239.md spells-68996-351239.json spells-68996-351239-port.md world_retail_spells_spells-68996-351239.sql', r'^Races:|^races:|retail race', r'[Rr]ace mask|RaceMgr|retail race', 'RaceMgr, masks, starting reputations, languages, drawn-as races', 'DATA')
R('bd.barber', 'Barber shop', 'retail', 'proof2', 3, 'BarberShopApi.cpp BarberShop.cpp BarberShop.h', r'[Bb]arber', r'[Bb]arber', 'C_BarberShop at the game\'s chair, the realm\'s check', 'DATA')
R('bd.creatures', 'Retail creatures', 'retail', 'world', 1, 'retail_creatures.py CreatureDisplays.cpp creatures.py RETAIL_CREATURES.md RETAIL_CREATURES_MAP.tsv RETAIL_CREATURES_SIZES.tsv creature_displays_tdb.tsv O.md creatures.tsv', r'[Rr]etail creatures', r'RETAIL_CREATURES', 'every display of the realm on retail model and textures, its size 3.3.5', 'BIN')
R('bd.npc', 'NPC bodies and transforms', 'retail', 'proof2', 2, 'retail_npc_textures.py retail_transforms.py transforms.tsv world_retail_transforms.sql atherion_retail_transforms.sql', r'NPC bodies|NPC displays|Transforms', r'NPC bod', 'retail NPC displays under retail ids, dressed by the client; bakes and items', 'DATA', 'TASKS 19: box open')
R('bd.store', 'Realm keeps looks', 'retail', 'proof2', 2, 'CharacterStore.cpp CustomizationScripts.cpp realm_customizations.py character_customizations.sql world_atherion_customizations.sql', r'keeps each character|holds every look', r'CustomizationScripts|holds every look', 'looks stored and held to retail\'s rules by the realm', 'DATA')

G('Wardrobe and collections')
R('wd.catalogue', 'Own wardrobe catalogue', 'ours', 'proof2', 2, 'Wardrobe.cpp Wardrobe.h WardrobeApi.h CollectionData.inc retail_wardrobe.py transmog_audit.py WardrobeScripts.cpp atherion_wardrobe.sql atherion_wardrobe_world.sql world_atherion_wardrobe.sql transmog_audit.md TransmogMicroButton.cpp', r'^Wardrobe: |^wardrobe: ', r'[Ww]ardrobe', 'catalogue under retail ids, realm module', 'MEAS')
R('wd.transmog', 'Transmogrifier', 'retail', 'proof2', 2, 'TransmogApi.cpp Transmog.h q2_transmogrifiers.sql', r'[Tt]ransmogrifier|Illusions|Clear Current|custom sets', r'[Tt]ransmog', 'Blizzard_Transmog over our wardrobe, slots, illusions, custom sets', 'MEAS', 'npc_atherion_transmogrifier on no creature (TASKS 4)')
R('wd.collection', 'Appearance collection', 'retail', 'proof2', 2, 'TransmogCollectionApi.cpp WeaponCameraSubclass.inc retail_weapon_subclass.py q2_wardrobe_tracked.sql transmog_sets_walk.py', r'collections journal|cosmetic armour', r'C_TransmogCollection|TransmogCollection', 'C_TransmogCollection, C_TransmogSets', 'MEAS')
R('wd.outfit', 'Outfit actions', 'retail', 'proof2', 3, '03-wardrobe.patch q2_action_outfit.sql', r'Outfit actions', r'[Oo]utfit action', 'outfits on action bars and the cursor', 'MEAS')
R('wd.dress', 'Dressing room', 'retail', 'proof2', 2, 'DressUpMethods.cpp DressUpModelFrame.cpp DressUpModelFrame.h DressUpModelFrame_Scripts.cpp ActorDressing.cpp', r'[Dd]ressing room', r'[Dd]ressing room', 'actor TryOn, set details, outfit panel', 'MEAS')
R('wd.journal', 'Mount and pet journals, heirlooms', 'retail', 'proof3', 2, 'CollectionsApi.cpp retail_collections.py CollectionTraits.inc', r'Mount Journal|Collections|Toy Box and Heirlooms|Pet journal', r'Mount Journal|C_MountJournal|Pet Journal|C_PetJournal|Heirloom', 'the collections tabs over the realm', 'BIN')
R('wd.mounts', 'Retail mounts', 'retail', 'proof3', 2, 'retail_mounts.py retail_mount_skins.py mounts.tsv MountScripts.cpp atherion_retail_mounts.sql world_retail_mounts.sql bot_mounts.lua', r'[Mm]ounts\b|^Mount', r'1,417|retail_mounts|[Rr]etail mounts', '1,417 mounts, riding rules by 3.3.5, clips, poof, customizable mounts', 'DATA', 'TASKS: "every retail mount": one mount measured')
R('wd.toys', 'Toy Box and toys', 'retail', 'proof3', 3, 'toys.md toys.json toys-port.md ToyScripts.cpp retail_toys.py retail_toys_dropped.py toys_dropped.tsv world_retail_toys.sql atherion_retail_toys.sql atherion_retail_spells_toys.sql world_retail_spells_toys.sql atherion_toy_scripts.sql atherion_core_toy_companion.sql bot_toys.lua 05-toys.patch toys_cosmetic.tsv retail_toys_cosmetic.py cosmetic.md atherion_toys_cosmetic.sql atherion_toys_q3.sql atherion_toys_q4.sql q2_toy_data.sql mod_atherion_wardrobe.conf.dist', r'[Tt]oys?\b|Flags of Victory', r'[Tt]oy Box|\btoys?\b', '1,317 toy spells, items, cooldowns, transforms, summons, gameobjects', 'DATA', 'toy data second-hand from TDB files (SERVER_STATUS)')

G('Glue')
R('ui.walk', "Retail's panels against ours, by code", 'retail', 'data', 1, 'retail_ui_compare.py PANEL_WALK.md', r"PANEL_WALK|retail_ui_compare", r'retail_ui_compare|PANEL_WALK', 'byte comparison of retail XML and Lua with the shipped copies, atlases, natives by name', 'DATA')
R('ui.scans', "Natives against retail's Lua and documentation, by code", 'retail', 'data', 1, 'stub_scan.py native_walk.py S_natives_walk.lua const_scan.py doc_scan.py doc_args.py arity_scan.py args_scan.py shape_scan.py event_scan.py dropped_scan.py rank_list.py NATIVE_RANKS.tsv S_natives.lua', r"native_scans|shape scan", r'native_scans|shape_scan', 'stubs, constants, returns, arguments and event payloads of our natives against what retail reads', 'DATA')
R('gl.addons', 'Glue add-ons', 'retail', 'proof3', 1, 'GlueAddOns.cpp retail_glue.py', r"[Rr]etail's glue|glue addons|Glue status", r'GlueAddOns|retail_glue', 'retail glue add-ons, TOC conditions, game-mode rules, the glue Lua state', 'MEAS')
R('gl.login', 'Login screen', 'retail', 'proof3', 1, 'GlueBridge.cpp CGlueMgr.cpp CWOWClientStatus.cpp atherion_branding.py GlueScriptEvents_Scripts.cpp retail_glue_sounds.py', r"^Login:|Into the world", r'C_Login|[Ll]ogin screen', 'C_Login, states, Midnight scene, our mark', None)
R('gl.create', 'Character creator', 'retail', 'proof3', 1, 'CharacterCreateApi.cpp CustomizeMenus.cpp', r"[Cc]reator", r'[Cc]reator', 'C_CharacterCreation, framing, scenes, camera', None)
R('gl.select', 'Character selection', 'retail', 'proof3', 1, 'CharacterSelectApi.cpp CharacterSelection.cpp CharacterSelection.h CharacterSelectionDisplay.cpp CharacterListScripts.cpp NameGen.cpp NameGen.h', r'[Cc]haracter select', r'[Cc]haracter select', 'list, realm-held names, store and service answers', None)
R('gl.camps', 'Warband camps', 'retail', 'proof3', 1, 'MapScene.cpp MapScene.h WarbandGroups.cpp WarbandGroups.h', r'[Cc]amps?\b|[Gg]lue scene', r'[Cc]amps?\b|C_WarbandScene', 'retail maps as the selection\'s backdrop, groups, framing', None)
R('gl.ffx', 'Scene models in the glue', '3.3.5', 'proof3', 1, 'CSimpleModelFFX.cpp CSimpleModelFFX.h', r'', r'ModelFFX', 'ModelFFX under retail\'s draw order', None)
R('gl.social', 'Glue social answers', 'retail', 'proof3', 4, 'SocialApi.cpp', '', r'C_AuthChallenge|ConfigurationWarnings|SocialContract', 'C_AuthChallenge, C_ConfigurationWarnings', None)

G('Interface runtime')
R('ui.frametypes', 'Retail frame types', 'retail', 'proof3', 1, 'RetailFrames.cpp', r'[Ff]rame types|Browser frame', r'FogOfWarFrame|UnitPositionFrame|[Ff]rame types', "FogOfWarFrame, UnitPositionFrame, ScenarioPOIFrame, Browser and others, made in place of retail's natives", None)
R('ui.xml', 'XML loader', 'retail', 'proof3', 1, 'RetailXML.cpp RetailXML.h FrameXML.cpp FrameXML.h LoadXML.cpp LoadXML.h retail_xml_layout.py retail_xml_order.py', r'XML|[Tt]emplates', r'XML attribute|intrinsic|retail_xml_layout', 'retail XML, intrinsics, template order, keys, named colours', 'MEAS')
R('ui.widgets', 'Widget methods', 'retail', 'ui', 1, 'CSimpleScrollFrame_Scripts.cpp RetailWidgets.cpp RetailWidgets.h CScriptObject.cpp CScriptObject.h CScriptObject_Scripts.cpp', r'[Ww]idget.method|FontString Get|Checkout as', r'[Ww]idget method', 'the widget API retail calls', 'MEAS', 'ISSUES 62: 27 methods unread')
R('ui.region', 'Regions, frames, layout', 'retail', 'ui', 1, 'Coordinate.cpp Coordinate.h CLayoutFrame.cpp CLayoutFrame.h CScriptRegion.cpp CScriptRegion.h CScriptRegion_Scripts.cpp CSimpleFrame.cpp CSimpleFrame.h CSimpleFrame_Scripts.cpp CSimpleRegion.cpp CSimpleRegion.h SimpleFrameScript_Scripts.cpp CSimpleButton_Scripts.cpp CSimpleCheckbox_Scripts.cpp CSimpleSlider_Scripts.cpp', r'useParentLevel|Region OnLoad|[Ff]rames: ', r'useParentLevel|ignoreParent|clampedToScreen|Anchoring', 'anchors, keys, levels, attributes, script ordering', 'MEAS')
R('ui.draw', 'Interface drawing', 'retail', 'ui', 1, 'CRenderBatch.cpp CRenderBatch.h CSimpleRender.cpp CSimpleRender.h CSimpleTop.cpp CSimpleTexture.h CSimpleTexture_Scripts.cpp CSimpleBatchedMesh.h CSimpleTop.h', r"UI shaders|Clipping|Layer draw|^Textures: |CompressStrata", r'clipChildren|desaturat|[Tt]exel snap|ui\.bls', 'strata, layers, masks, clipping, desaturation by degree, texel snapping', 'DATA')
R('ui.atlas', 'Atlases and nine-slice', 'retail', 'proof3', 1, 'icon_walk.py RetailAtlas.cpp RetailAtlas.h Atlas.cpp', r'[Aa]tlas|nine-slice', r'[Aa]tlas|[Nn]ine-slice', 'atlas lookup, nine-slice, canvases', 'DATA')
R('ui.anim', 'Animations', 'retail', 'proof3', 1, 'RetailAnim.cpp RetailAnim.h CSimpleAnim.cpp CSimpleAnim.h CSimpleAnimGroup.cpp CSimpleAnimGroup.h CSimpleAnimGroup_Scripts.cpp CSimpleAnim_Scripts.cpp CSimpleAlphaAnim.cpp CSimpleAlphaAnim.h CSimpleAlphaAnim_Scripts.cpp CSimpleScaleAnim.cpp CSimpleScaleAnim.h CSimpleScaleAnim_Scripts.cpp CSimplePathAnim.cpp CSimpleRotationAnim.cpp CSimpleTranslationAnim.cpp', r'VertexColor animation', r'Animations \(alpha|VertexColor|flipbook', 'alpha, scale, translation, rotation, flipbook, vertex colour', 'BIN')
R('ui.statusbar', 'Status bars', 'retail', 'ui', 1, 'CSimpleStatusBar.cpp CSimpleStatusBar.h CSimpleStatusBar_Scripts.cpp', '', r'[Ss]tatus ?[Bb]ar', 'fill styles, reverse, interpolation', None)
R('ui.cooldown', 'Cooldown widget', 'retail', 'proof3', 1, 'CGCooldown.cpp CGCooldown.h CGCooldown_Scripts.cpp', r'OnCooldownDone', r'SetCooldownFromDuration|OnCooldownDone|FrameAPICooldown|Cooldown methods', 'swipe, edge, bling, countdown, duration objects', None)
R('ui.fonts', 'Fonts and text', 'retail', 'proof3', 1, 'CSimpleFont.cpp CSimpleFont.h CSimpleFontString_Scripts.cpp CSimpleFont_Scripts.cpp CSimpleFontStringSelection.cpp CSimpleEditBox.cpp CSimpleEditBox_Scripts.cpp GxuFontMain.cpp GxuNamedColor.h GxuFont.h GxuFontString.cpp GxuFontString.h GxuFontMiscClasses.cpp GxuFontUtil.cpp TextBlock.cpp', r'[Ff]ont', r'FontString|\|cn|named colou?r', 'font copies, line heights, selection, named colour codes', 'BIN')
R('ui.color', 'Color picker', 'retail', 'proof3', 4, 'CSimpleColorSelect.cpp CSimpleColorSelect.h CSimpleColorSelect_Scripts.cpp', r'ColorSelect', r'[Cc]olor picker|ColorSelect', 'alpha bar, wheel texture', 'BIN')
R('ui.html', 'SimpleHTML', 'retail', 'proof3', 3, 'CSimpleHTML.cpp CSimpleHTML.h CSimpleHTML_Scripts.cpp', r'SimpleHTML', r'GetContentHeight|SimpleHTML', 'GetContentHeight, GetTextData, resize', 'BIN')
R('ui.msgframe', 'Message frames', 'retail', 'proof3', 1, 'CSimpleMessageFrame.cpp CSimpleMessageFrame.h CSimpleMessageFrame_Scripts.cpp CSimpleHyperlinkedFrame.cpp', '', r'ScrollingMessageFrame|MessageFrame', 'scrolling message frame methods retail calls: the chat box', None)
R('ui.modelscene', 'ModelScene', 'retail', 'proof3', 1, 'CSimpleModelScene.cpp CSimpleModelScene.h CSimpleModelScene_Scripts.cpp ModelSceneApi.cpp', r'ModelScene|Model scenes', r'ModelScene', 'scenes and actors, active box, C_ModelInfo', 'MEAS')
R('ui.model', 'Model widgets', 'retail', 'proof3', 2, 'CSimpleModel.cpp CSimpleModel.h CSimpleModel_Scripts.cpp CharacterModelBase.cpp CharacterModelBase.h CharacterModelBase_Scripts.cpp ModelMethods.cpp', r'Model and PlayerModel|PlayerModel', r'PlayerModel', 'Model and PlayerModel methods, portrait zoom', None)
R('ui.fs', 'FrameScript and Lua natives', 'retail', 'proof3', 1, 'FrameScript.cpp FrameScript.h FrameScript_Object.cpp FrameScript_Object.h FrameScript_Scripts.cpp FrameScript_Retail.cpp FrameScript_RetailNatives.cpp FrameScript_RetailObjects.cpp', r"Retail natives|RegisterUnitEvent", r'RegisterUnitEvent|C_EventUtils|FrameScript', 'language natives, timers, objects, unit events, payload', 'BIN')
R('ui.lua', 'Lua VM changes', 'retail', 'proof3', 1, 'lapi.c lbaselib.c lbitlib.c ldo.c lstate.c lstate.h lua.h ldebug.c', r'the bit library', r'[Bb]it library|bitlib|xpcall', 'scopes in ldo.c, xpcall, bit library', None, 'ldo.c, lstate.c, lstate.h say "Atherion", not "Not in the original"')
R('ui.duration', 'Duration objects', 'retail', 'proof3', 1, 'FrameScript_Duration.cpp FrameScript_Duration.h DurationApi.cpp', r'[Dd]uration', r'[Dd]uration object', 'Midnight duration objects behind cooldowns and auras', None)
R('ui.scope', 'Retail interface scope', 'retail', 'proof3', 1, 'GameInterface.cpp retail_game.py retail_interface.py', r'Two Lua scopes|game interface|interface boots|Retail UI only|Retail loader', r'retail-game|two scopes', 'load order, TOC, retail-only, archives, the game\'s frames', None)
R('ui.secure', 'Secure environment', 'retail', 'proof3', 1, 'FrameworkApi.cpp', r'[Ss]ecure', r'[Ss]ecure environment|C_SecureTransfer', 'secure load env, standard mode, sublevels', 'BIN')
R('ui.bool', 'Booleans and documented returns', 'retail', 'proof3', 1, 'Booleans.cpp retail_payloads.py retail_returns.py payloads.json payloads.md returns.json returns.md payloads.lua', r'[Bb]ooleans?|[Dd]ocumented (returns|bools)|hard-wired', r'[Bb]oolean', 'what retail documents as a boolean or may-return-nothing', 'DATA')
R('ui.events', 'Event bridge', 'retail', 'proof3', 1, 'EventBridge.cpp ScriptEvents.cpp ScriptEvents_Scripts.cpp', r"Event bridge|PLAYER_LEVEL_CHANGED|UNIT_ENTERING", r'EventBridge|[Ee]vent bridge|PLAYER_LEVEL_CHANGED', 'retail events derived from the game\'s, unit tokens', 'BIN')
R('ui.guid', 'Retail GUID strings', 'retail', 'proof3', 1, 'Guid.cpp', r'GUIDs in retail', r'GUID', 'Player-, Creature-, both ways', None)
R('ui.absent', 'Absent-system answers', 'retail', 'proof3', 2, 'GlobalsApi.cpp not_game_natives.tsv missing_calls.txt', r'[Aa]bsent|pending|decided', r'kAbsent|[Pp]ending fallback|documented defaults', '388 systems answered as empty; undocumented answers inferred', 'UNVERIFIED', 'ISSUES 62')
R('ui.iface', 'Sound, colour, CVar and UI natives', 'retail', 'proof3', 1, 'InterfaceApi.cpp', r'CVar arrays', r'C_CVar|C_UIColor|C_GameRules|C_Sound|C_ColorOverrides', 'C_Sound, C_UIColor, C_ClassColor, C_ColorOverrides, C_CVar, C_GameRules', 'BIN')
R('ui.natives', 'Undocumented and system natives', 'retail', 'proof3', 1, 'NativesApi.cpp SystemApi.cpp GameApi.cpp HudApi.cpp retail_ui_inventory.py REPORT.md reproof_natives.py', r'[Nn]atives|Inventory', r'[Ii]nventory|[Nn]atives', 'the inventory diff of natives, events, CVars', 'BIN')
R('ui.helpers', 'Shared helpers of the native files', 'ours', 'proof3', 1, 'LuaHelpers.h GameHelpers.h', r'^F352: one definition', '', 'one definition of each small Lua and game helper, 257 pasted copies gone', 'UNVERIFIED', 'bodies matched token for token and built; no proof of its own, the panels sweep passed on 4c100a98\'s later build')
R('ui.encoding', 'C_EncodingUtil', 'retail', 'proof3', 4, 'EncodingApi.cpp', r'C_EncodingUtil', r'EncodingUtil', 'compress, base64, CBOR, serialize: 1,211 lines', None)
R('ui.date', 'C_DateAndTime', 'retail', 'proof3', 3, 'DateApi.cpp', r'C_DateAndTime', r'C_DateAndTime', 'calendar time, server time', None)
R('ui.addonsapi', 'C_AddOns', 'retail', 'proof3', 1, 'AddOnsApi.cpp AddOnNames.inc retail_addon_names.py AddOns.cpp', r'addon names', r'C_AddOns|ADDON_LOADED', 'retail add-on list and loading', None)
R('ui.bindings', 'Key bindings', 'retail', 'proof3', 1, 'BindingsApi.cpp UIBindings.cpp UIBindings.h UIBindings_Scripts.cpp', r'[Kk]ey bindings', r'[Kk]ey ?[Bb]inding|IsKeyDown', 'retail\'s bindings file, contexts, IsKeyDown, C_KeyBindings', None)
R('ui.macros', 'Macros', 'retail', 'proof3', 2, 'UIMacros.cpp UIMacros.h UIMacros_Scripts.cpp UIMacroOptions.cpp', r'[Mm]acros', r'[Mm]acros?\b', 'C_Macro, macro lines through the interface', 'DATA')
R('ui.errors', 'Game errors', 'retail', 'proof3', 1, 'GameErrors.inc retail_game_errors.py game_errors.tsv', '', r'game_errors|GameErrors|UI_ERROR_MESSAGE', 'error tokens mapped to retail\'s', None)
R('ui.strings', 'Numbers and native strings', 'retail', 'proof3', 1, 'native_strings_audit.txt', r'number formatting|numbers and words|[Nn]ative strings', r'[Nn]ative strings|number formatting|BreakUpLargeNumbers', 'retail\'s number format in tooltips, native strings 56 of 393 differ', 'MEAS')
R('ui.art', 'Retail art archives', 'retail', 'proof3', 1, 'retail_art.py retail_ui_effects.py retail_ui_sounds.py sounds.md', r"[Aa]rt\b", r'retail_art|[Ii]nterface art', 'every retail texture of the interface packed, missing-art measure', 'DATA')
R('ui.engine', 'The interface engine: mouse lists, raise, widget tables, events by retail', 'retail', 'proof3', 1, 'S_mouse.lua S_secure.lua S_layoutcheck.py layout_check.lua lbaselib.c CSimplePathAnim.cpp CSimpleMovieFrame.cpp UI_ENGINE.md M.md GuildInfo.cpp ItemSocketInfo.cpp ItemSocketInfo.h CSimpleTop.cpp CSimpleButton.cpp CSimplePathAnim_Scripts.cpp CSimpleSlider.cpp CSimpleSlider.h', r"mouse by retail|Raise by retail|registration tables|userInput",
  r'UI_ENGINE|interface engine', 'clicks and motion apart, the capture per button, the raise number, RegisterForMouse, SetToDefaults, Slider, the tables walked, events from 3.3.5 data', 'MEAS', 'S_mouse, S_clicks, panels sweep, the hit test on slot 3; about 1,500 method bodies not read one by one')

G('HUD and panels')
R('hd.gameui', 'Game UI hooks', 'retail', 'proof3', 1, 'GameUI.cpp GameUI.h GameUI_CVar.cpp GameUI_Scripts.cpp', r'account data|/reload|[Ww]eather', r'WEATHER_CHANGED|account data|WORLD_CURSOR', 'world enter and leave, account data timing, world cursor, chat error sound, weather, cursor payloads', 'BIN')
R('hd.actionbar', 'Action bars', 'retail', 'proof3', 1, 'ActionBarApi.cpp ActionBarFrame.cpp ActionBarFrame.h ActionBarFrame_Scripts.cpp ActionBarExtScripts.cpp atherion_action_button_ext.sql', r'[Aa]ction bars?|Dragging', r'[Aa]ction [Bb]ar|C_ActionBar', 'C_ActionBar, drag, toggles, press and hold', 'BIN')
R('hd.unit', 'Unit natives and frames', 'retail', 'proof3', 1, 'UnitApi.cpp PortraitButton.cpp PortraitButton.h', r'[Uu]nit frame|SetPortraitToTexture|UnitPosition|GetUnitSpeed|player and target frames|focus frame', r'[Uu]nit frame|player and target frames|UnitPosition', 'unit functions, portraits, frames in retail\'s shape', 'BIN')
R('hd.aura', 'Auras', 'retail', 'proof3', 1, 'AuraApi.cpp', r'[Rr]etail auras|Buff frame', r'C_UnitAuras|UNIT_AURA', 'C_UnitAuras over the game\'s, UNIT_AURA changes', None)
R('hd.cast', 'Spell and spellbook API', 'retail', 'proof3', 1, 'SpellApi.cpp SpellBookFrame.cpp SpellBookFrame.h SpellSignalScripts.cpp SpellBookFrame_Scripts.cpp', r"C_Spell|[Ss]pellbook|isOnGCD", r'C_Spell\b|C_SpellBook|isOnGCD', 'C_Spell, C_SpellBook, cast info, flyouts, GCD', None)
R('hd.systems', 'Retail systems sweep, stream Z', 'retail', 'world', 2, 'Z_toys.lua Z_collections.lua Z_systems.lua Z_persist.py retail_systems_audit.py RETAIL_SYSTEMS_NATIVES.tsv RETAIL_SYSTEMS.md toys-without-looks.md Z_toylooks.lua Z_learn.lua', r'Stream Z', r'C_ToyBox|C_Heirloom', 'every native of each retail system against retail by IDA, each walked by reading state', 'MEAS', 'docs/ledger/Z.md')
R('hd.talents', 'Talents and specialization', 'retail', 'proof3', 2, 'glyph_art.py TalentsApi.cpp TalentInfo.cpp TalentsPanel.cpp GlyphCatalog.inc glyph_layout_check.py glyph_catalog.py TalentResetScripts.cpp atherion_talent_spec_drop.sql', r'[Tt]alent', r'C_Traits|[Tt]alent', 'C_Traits, C_ClassTalents over 3.3.5 trees', 'DATA', 'ISSUES 33: talent trees, owner\'s decision')
R('hd.combatlog', 'Combat log', 'retail', 'proof3', 2, 'CombatLogApi.cpp UnitCombatLog_C.cpp UnitCombatLog_C.h', r'[Cc]ombat log', r'[Cc]ombat log', 'C_CombatLog, retail event form, filters', None)
R('hd.meter', 'Damage meter', 'retail', 'proof3', 3, 'DamageMeterApi.cpp damage_meter.lua', r'[Dd]amage meter', r'[Dd]amage meter', 'C_DamageMeter over the combat log', None, 'census 6.1: "set aside on Aleksa\'s word"')
R('hd.cdviewer', 'Cooldown Manager', 'retail', 'proof3', 2, 'CooldownViewerApi.cpp CooldownData.inc retail_cooldowns.py', r'Cooldown Manager', r'Cooldown Manager|CooldownViewer', 'retail\'s viewer from its tables', 'DATA')
R('hd.lossctrl', 'Loss of control', 'retail', 'proof3', 2, 'LossOfControlApi.cpp', r'[Ll]oss of control', r'[Ll]oss of control', 'C_LossOfControl', 'BIN')
R('hd.recap', 'Death recap', 'retail', 'proof3', 2, 'DeathRecapApi.cpp', r'Death recap', r'[Dd]eath recap', 'C_DeathRecap over the combat log', 'BIN')
R('hd.death', 'Death, resurrection, summons', 'retail', 'proof3', 2, 'DeathSummonApi.cpp GraveyardScripts.cpp', r'^Death|Return to Graveyard', r'[Dd]eath and resurrection|C_DeathInfo|Return to Graveyard', 'C_DeathInfo, C_SummonInfo, spirit healer', 'DATA')
R('hd.unitframes', 'Unit frames, cast bars, raid and group frames', 'retail', 'ui', 1, 'S_unitframes.lua S_unitstates.lua S_castbars.py S_raidframes.py S_combopoints.lua S_editframes.py S_arenaframes.py S_classbars.lua', r'[Uu]nit frame|[Rr]aid frame|[Cc]ast bar', r'UNIT_FRAMES', 'what feeds retail\'s frames: the anchors raid frames draw auras through, UnitInRaid, power numbering, combo points, vehicles, cast events, connection and range', 'MEAS', 'proofs named; no rogue, death knight or shaman on the sweep characters: a rogue made by hand, UNIT_FRAMES.md')
R('hd.np', 'Nameplates', 'retail', 'ui', 1, 'NamePlateApi.cpp NamePlateAuraData.inc NamePlateFrame.cpp NamePlateFrame.h retail_nameplate_auras.py PlayerName.cpp PlayerName_CVar.cpp proof.py click.lua components.lua overlap.lua state.lua styles.lua TextBlock.h', r'[Nn]ameplate', r'[Nn]ameplate', 'retail plates over the game\'s, stacking, placing, auras', 'DATA', 'native manager unread (Batch 6)')
R('hd.tooltip', 'Tooltips', 'retail', 'proof3', 1, 'DBCache.h TooltipInfoApi.cpp Tooltip.cpp Tooltip.h Tooltip_Scripts.cpp', r'[Tt]ooltip', r'[Tt]ooltip', 'C_TooltipInfo, layout, compare', 'BIN')
R('hd.minimap', 'Minimap', 'retail', 'proof3', 1, 'MinimapApi.cpp MinimapFrame.cpp MinimapFrame.h MinimapFrame_Scripts.cpp GameObject_C.cpp', r'[Mm]inimap', r'[Mm]inimap', 'C_Minimap, tracking table, ring, blips, arrows', 'BIN')
R('hd.map', 'World map', 'retail', 'proof3', 1, 'MapApi.cpp UiMapData.inc retail_uimaps.py CGQuestPOIFrame.h CGQuestPOIFrame_Scripts.cpp WorldMap.cpp WorldMap.h', r'[Ww]orld map|C_Map|Map points', r'[Ww]orld map|C_Map\b|uiMapID', 'C_Map by retail\'s uiMapIDs, POIs, exploration', 'DATA')
R('hd.taxi', 'Flight points and flight map', 'retail', 'proof3', 2, 'TaxiMapFrame.cpp TaxiMapFrame.h TaxiNodeScripts.cpp', r"Flight masters|Flight points", r'[Ff]light (points|masters?|map)|C_TaxiMap', 'retail flight map over the game\'s taxi, realm\'s node list', None)
R('hd.quest', 'Quest log and text', 'retail', 'proof3', 1, 'QuestApi.cpp QuestLog.cpp QuestLogLeaderBoardParams.cpp QuestLogLeaderBoardParams.h QuestTextParser.cpp QuestTextParser.h QuestInfoSystemApi.cpp TaskQuestApi.cpp QuestLineData.inc retail_questlines.py', r'[Qq]uest', r'C_QuestLog|[Qq]uest (log|frame|objective)', 'C_QuestLog, classification, objectives, tracker', 'BIN')
R('hd.questmark', 'Quest markers and offers', 'retail', 'proof3', 1, 'Object_C.cpp QuestOfferScripts.cpp', r'quest givers|quest markers|quest offer', r'[Qq]uest (marker|offer)|Icons over NPCs', 'retail marker models, offer pins from the realm', 'DATA')
R('hd.gossip', 'Gossip', 'retail', 'proof3', 1, 'GossipApi.cpp', r'^Gossip', r'C_GossipInfo|[Gg]ossip', 'C_GossipInfo', None)
R('hd.npcwin', 'NPC windows', 'retail', 'proof3', 1, 'MerchantApi.cpp TrainerApi.cpp ClassTrainerFrame.cpp ClassTrainerFrame.h ClassTrainerFrame_Scripts.cpp', r'NPC windows|Trainer|Merchant', r'NPC windows|[Mm]erchant|[Tt]rainer', 'interaction manager, merchant, trainer', 'BIN')
R('hd.bags', 'Bags', 'retail', 'proof3', 1, 'ContainerApi.cpp ContainerFrame_Scripts.cpp ContainerFrame.cpp', r"Retail's bags|key ring", r'C_Container|[Bb]ags? bar|[Kk]ey ring', 'C_Container, bags bar, key ring', None)
R('hd.bagsort', 'Bag clean up', 'retail', 'proof3', 2, 'BagSortApi.cpp', r'Bag and bank clean', r'[Cc]lean ?up|[Bb]ag sort', 'client sorts with the game\'s item moves', None)
R('hd.bank', 'Tabbed bank', 'retail', 'proof3', 2, 'BankApi.cpp', r'tabbed bank', r'C_Bank|[Tt]abbed bank|bank slot', 'retail bank over the game\'s', None)
R('hd.ah', 'Auction house', 'retail', 'proof3', 2, 'AuctionHouseApi.cpp AuctionHouse.cpp', r'[Aa]uction', r'[Aa]uction', '2,862 lines of retail\'s auction house over 3.3.5\'s list', None)
R('hd.prof', 'Professions', 'retail', 'proof3', 2, 'TradeSkillApi.cpp ProfessionsLayout.cpp TradeSkillFrame.cpp TradeSkillFrame.h Bag_C.cpp', r'Professions|C_TradeSkillUI', r'C_TradeSkillUI|[Pp]rofessions', 'recipes, enchanting, vellum', None)
R('hd.socket', 'Item API and sockets', 'retail', 'proof3', 3, 'ItemApi.cpp Item_C.cpp Item_C.h', r'Gems socket|C_Item', r'C_ItemSocketInfo|C_Item\b', 'C_Item over the cache, sockets', None)
R('hd.paperdoll', 'Character panel', 'retail', 'proof3', 1, 'PaperDollApi.cpp PaperDollStats.cpp PaperDollInfoFrame.cpp ReputationInfo.cpp', r'C_PaperDollInfo|Character pane|C_Reputation', r'[Cc]haracter (panel|pane)|C_PaperDollInfo|C_Reputation', 'slots, stats, reputation, equipment sets', 'BIN')
R('hd.eqset', 'Equipment sets per spec', 'retail', 'realm', 3, 'EquipmentManager.cpp EquipmentSetSpecScripts.cpp atherion_equipment_set_spec.sql bot_equipsets.lua', r'[Ee]quipment set', r'[Ee]quipment set', 'C_EquipmentSet, spec assignment on the realm', None)
R('hd.currency', 'Currencies', 'retail', 'proof3', 2, 'CurrencyApi.cpp', r'Currenc', r'C_CurrencyInfo|[Cc]urrenc', 'C_CurrencyInfo', None)
R('hd.stable', 'Hunter stable', 'retail', 'proof3', 3, 'StableApi.cpp StableInfo.cpp', r'[Ss]table|C_PetInfo', r'[Ss]table|C_PetInfo', 'C_StableInfo, C_PetInfo', 'UNVERIFIED', 'seven lines say inferred')
R('hd.loot', 'Loot window and rolls', 'retail', 'proof3', 1, 'LootApi.cpp LootRoll.cpp LootRoll.h 15-group-loot.patch', r'[Ll]oot rolls', r'[Ll]oot (window|roll)|GetLootInfo', 'loot natives, group rolls', 'BIN')
R('hd.loothist', 'Loot history', 'retail', 'proof3', 3, 'LootHistoryApi.cpp LootEncounterScripts.cpp', r'Loot history', r'[Ll]oot history', 'C_LootHistory, realm encounter message', 'BIN')
R('hd.toast', 'Level-up toasts', 'retail', 'proof3', 2, 'EventToastApi.cpp LevelUpData.inc retail_levelup.py', r'Level-up|level-up|^Toasts show', r'C_EventToast|[Ll]evel.up', 'C_EventToastManager over the realm\'s rules', 'BIN')
R('hd.ach', 'Achievements', 'retail', 'proof3', 2, 'AchievementInfoApi.cpp AchievementInfo.cpp ContentTrackingApi.cpp ContentTrackingData.inc AchievementInfo_Scripts.cpp', r'[Aa]chievement|GetStatistic', r'[Aa]chievement', 'C_AchievementInfo, search, statistics', 'DATA')
R('hd.edit', 'Edit Mode', 'retail', 'proof3', 1, 'EditModeApi.cpp', r'Edit Mode|C_EditMode', r'Edit Mode|C_EditMode', 'layouts per talent group, settings', None)
R('hd.widgets', 'UI widgets', 'retail', 'proof3', 2, 'WidgetApi.cpp WidgetModel.cpp WidgetData.inc retail_widgets.py', r'UI widget|^Widgets|UIWidget', r'C_UIWidgetManager|UiWidget', 'visualization types over the realm\'s world states', 'DATA')
R('hd.clickbind', 'Click bindings', 'retail', 'proof3', 3, 'ClickBindingsApi.cpp', '', r'C_ClickBindings|[Cc]lick [Bb]indings', 'C_ClickBindings', None)
R('hd.small', 'Small systems file', 'retail', 'proof3', 3, 'SmallSystemsApi.cpp', r'small systems|small pending', r'C_ReportSystem|C_NewItems|C_VignetteInfo|C_PlayerChoice|C_AreaPoiInfo', 'C_ReportSystem, C_PlayerChoice, C_VignetteInfo, C_AreaPoiInfo, C_NewItems, C_QuestLine: one file, many systems', None)
R('hd.layout', 'Realm layout', 'ours', 'proof3', 1, 'RealmLayout.cpp hud.lua', r"[Aa]dapt|The realm's game rules", r'RealmLayout', 'the code that bends retail\'s panels to what the realm has', 'MEAS', 'each cut is a decision of ours')
R('hd.tutorial', 'Tutorials and help tips', 'retail', 'proof3', 2, '', r'help tips|tutorial', r'closedInfoFrames|[Hh]elp tips', 'closedInfoFrames bits, tutorial keywords', 'MEAS')
R('hd.cinematic', 'Cinematics', 'retail', 'proof3', 3, 'CSimpleMovieFrame.cpp CSimpleMovieFrame.h CSimpleMovieFrame_Scripts.cpp', r'Cinematic', r'[Cc]inematic', 'CINEMATIC_START, the dialog, Alt+Z', 'DATA')

G('Social and group')
R('so.chat', 'Chat', 'retail', 'proof3', 1, 'ChatApi.cpp ChatFrame.cpp ChatBubbleFrame.cpp ChatBubbleFrame.h ChatFrame_Scripts.cpp', r'GetChannelDisplayInfo|chat languages|[Rr]etail auras, chat', r'C_ChatInfo|[Cc]hat (bubble|frame|line|language)|GetChannelDisplayInfo', 'C_ChatInfo, channels, languages, bubbles', None)
R('so.friends', 'Friends, ignore, who', 'retail', 'proof3', 2, 'FriendListApi.cpp', r'Friends, ignores', r'C_FriendList|[Ff]riends', 'C_FriendList', None)
R('so.guild', 'Guild and communities', 'retail', 'proof3', 2, 'GuildInfo_Scripts.cpp ClubApi.cpp GuildApi.cpp 04-guild-roster.patch', r'Guild|guild', r'C_Club|[Gg]uild', 'C_Club, C_GuildInfo over the game\'s guild; events, roster', 'BIN')
R('so.mail', 'Mail', 'retail', 'proof3', 2, 'MailApi.cpp bot_mail.lua', r'\b[Mm]ail\b', r'C_Mail|\b[Mm]ail\b', 'C_Mail, send shapes, inbox', 'BIN')
R('so.party', 'Party', 'retail', 'proof3', 2, 'PartyInfoApi.cpp 19-convert-to-party.patch atherion_group_everyone_assistant.sql', r'C_PartyInfo', r'C_PartyInfo', 'C_PartyInfo', None)
R('so.calendar', 'Calendar', 'retail', 'proof3', 3, 'CalendarApi.cpp Calendar.cpp Calendar.h', r'[Cc]alendar', r'C_Calendar|[Cc]alendar', 'C_Calendar', 'IDA', 'guild events only, Batch 3; the rest BIN')
R('so.trade', 'Trade', 'retail', 'proof3', 3, 'TradeApi.cpp', r'^Trade:', r'GetTradePlayerItemInfo|[Tt]rade window', 'trade item shapes', None)
R('so.lfg', 'Dungeon finder', 'retail', 'proof3', 2, 'LfgApi.cpp LFGInfo.cpp RaidBrowser.cpp', r'[Dd]ungeon finder|group finder|Random dungeons', r'[Dd]ungeon finder|C_LFG|group finder', 'C_LFGInfo over the game\'s', 'DATA', 'to prove with a group')
R('so.pvp', 'PvP', 'retail', 'proof3', 3, 'PvpApi.cpp BattlefieldInfo.cpp BattlefieldInfo.h', r'\bPvP\b', r'C_PvP|PvP', 'C_PvP over battlefields and arena teams', None)
R('so.instance', 'Saved instances', 'retail', 'proof3', 2, 'InstanceApi.cpp SavedInstanceScripts.cpp', r'[Ss]aved instance|C_RaidLocks|Defeated bosses', r'[Ss]aved instance|C_RaidLocks', 'C_RaidLocks, defeated encounters', None)
R('so.journal', 'Adventure guide', 'retail', 'proof3', 2, 'EncounterJournalApi.cpp retail_settings_compare.py retail_bindings_compare.py retail_settings_docs.py ItemSpec.cpp ItemSpec.h ItemSpecData.inc retail_item_specs.py JournalData.inc retail_journal.py retail_journal_models.py realm_boss_kits.py', r"[Aa]dventure guide", r'[Aa]dventure [Gg]uide|C_EncounterJournal', 'C_EncounterJournal, retail\'s tables over the realm\'s instances', 'DATA', 'boss model still differs (ISSUES 11)')
R('un.overlay', 'Spell activation overlays', 'retail', 'data', 2, 'SpellOverlayApi.cpp SpellOverlayRows.inc retail_spell_overlays.py', r'[Ss]pell activation|proc glow', r'SpellOverlay|[Ss]pell activation', 'off by the owner (2026-11-07, LR55): no art at the screen edge, no glow on action buttons, as 3.3.5', 'DATA', 'proof S_overlay')
R('un.healpred', 'Heal prediction and absorbs', 'retail', 'data', 2, 'UnitApi.cpp HealPredictionScripts.cpp', r'[Hh]eal prediction', r'[Hh]eal prediction', 'incoming heals and absorb amounts on unit and raid frames, told by the realm', 'DATA', 'written, never run')
R('rm.split', 'Client and realm split: every message', 'retail', 'realm', 2, 'realm_messages.py atherion_customization_choice.sql atherion_races.sql atherion_warband_camps.sql GroupRuleScripts.cpp', r'CLIENT_REALM|realm_messages', r'CLIENT_REALM|realm_messages', 'each realm message on the wire: size, refusal, resync; the SQL a fresh database needs to start', 'DATA', 'docs/verification/CLIENT_REALM.md')
R('rm.ready', 'Production readiness: clean start, soak, failure paths, crafted packets, reports', 'ours', 'sky', 2, 'crafted.py stock_view.py game.py clean.py failures.py soak.py S_play_chat.lua S_play_combat.lua S_play_two.py S_play_world.lua S_play_hostile.py S_addon_talk.lua', r'PRODUCTION_READINESS|Stream AB', r'PRODUCTION_READINESS', 'a new folder started, a player client free of the proofs, hours of soak with slopes, every failure a machine can give, crafted packets, the release gate', 'MEAS', 'docs/verification/PRODUCTION_READINESS.md: the long soak not run, its lines by reading say so')
R('pv.arena', 'Arena teams route', 'retail', 'data', 2, 'RealmLayout.cpp S_arena.lua', r'[Aa]rena team', r'[Aa]rena team', 'invite popup, team panel, charter panel over the game natives', 'DATA', 'proof S_arena')
R('so.countdown', 'Group countdown', 'retail', 'data', 2, 'PartyInfoApi.cpp CountdownScripts.cpp', r'[Cc]ountdown', r'[Cc]ountdown', '/countdown and the raid manager button through the realm, the client timer alone', 'DATA', 'written, never run')
R('so.ping', 'Pings', 'retail', 'proof3', 2, 'PingApi.cpp PingScripts.cpp', r'\b[Pp]ings?\b', r'\b[Pp]ings?\b', 'unit, place, action pings through the realm, restriction, pins, inline atlases in chat, the ping cursor', 'BIN', 'group proof owed; 667f06d9 (atlases at line height, pins on their ground, the cursor) built, not run (KNOWN_ISSUES)')
R('so.marker', 'World markers', 'retail', 'proof3', 3, 'RaidMarkerApi.cpp RaidMarkerScripts.cpp 12-raid-markers.patch atherion_retail_raid_markers.sql', r'[Ww]orld markers|raid target|raid markers', r'[Ww]orld marker|[Rr]aid marker', 'PlaceRaidMarker, realm side', 'BIN')
R('so.tts', 'Text to speech', 'retail', 'proof3', 4, 'TextToSpeechApi.cpp', r'[Tt]ext to speech', r'[Tt]ext to speech', 'C_VoiceChat TTS', 'BIN', 'speech unheard (ISSUES 48)')
R('so.alerts', 'Combat audio alerts', 'retail', 'proof3', 3, 'CombatAudioAlertApi.cpp', r'combat audio', r'[Cc]ombat [Aa]udio', 'C_CombatAudioAlert', 'BIN')
R('so.soft', 'Soft interact target', 'retail', 'proof3', 1, 'SoftTargetApi.cpp soft_target.lua', r'[Ss]oft interact', r'[Ss]oft (interact|target)', 'softinteract token, key, icon, tooltip', 'UNVERIFIED', 'scoring inferred')
R('so.nav', 'In-game navigation', 'retail', 'proof3', 3, 'NavigationApi.cpp', r'navigation', r'[Nn]avigation', 'C_Navigation super-tracked frame', 'UNVERIFIED', 'no proof recorded')

G('Settings')
R('st.defaults', "Retail defaults for 3.3.5's own CVars", 'retail', 'ui', 1, '', r"retail's defaults for the game's own settings|[Ll]ocale CVars", r"retail's defaults|CVars\.lua", "CVars the engine had, defaults changed to retail's at registration, in many files", 'DATA')
R('st.panel', 'Settings panel', 'retail', 'ui', 1, 'retail_settings_audit.py settings_audit.md settings_live.txt census.lua exercise.lua small.lua', r'^Settings|[Ss]ettings audit', r'[Ss]ettings', 'panel over retail\'s, one count of options', 'MEAS')
R('st.gq', 'Graphics Quality', 'retail', 'ui', 1, 'GraphicsQuality.cpp VideoOptionsApi.cpp VideoOptions_Scripts.cpp ConsoleDevice.cpp ConsoleDevice_CVar.cpp graphics.lua ConsoleDevice_Console.cpp', r'Graphics Quality|graphics settings|Window size', r'Graphics Quality|C_VideoOptions|gxMaxFrameLatency', 'Graphics Quality over the engine, vsync, FPS, MSAA, FOV, monitor', 'DATA')
R('st.live', 'Settings, the live pass', 'retail', 'uigap', 1, 'SettingsProbe.cpp CVarScope.inc retail_cvar_scope.py settings_live_docs.py live.py live_walk.lua live_revert.lua live_ui.lua live_keys.lua live_keys.py live_persist.py live_device.py live_addons.lua live_carry.py live_wet.lua S_engine.lua ConsoleVar.h', r'[Ll]ive pass|account and character scope', r'SETTINGS_LIVE', 'every option driven on a client, the engine read; where a variable is stored as retail stores it', 'MEAS')
R('st.color', 'Colour correction and filter', 'retail', 'ui', 1, 'Client_CVar.cpp Gx.h', r'Brightness|colorblind', r'Brightness|[Cc]olorblind|ffxcolorshift', 'ffxcolorcorrection, ffxcolorshift', 'DATA')
R('st.access', 'Accessibility camera and cursor', 'retail', 'ui', 2, 'Camera.cpp Camera.h Camera_CVar.cpp CGxDevice.cpp CGxDevice.h cursor_size.py motion.lua mount_camera_events.py Cursor.cpp Cursor.h', r'Motion Sickness|Cursor Size|Camera Shake|motion sickness', r'Motion Sickness|Cursor Size|Camera Shake|Lock Cursor', 'camera shake scale, motion sickness, cursor size, lock cursor', 'MEAS')
R('st.game', 'Gameplay switches', 'retail', 'ui', 1, 'press_hold.lua Input.h Input.cpp', r'Interact On Left|Block Guild|raid chat bubbles', r'Interact On Left|Block Guild Invites|[Pp]ress and [Hh]old', 'interact on left click, press and hold, block guild invites, bubbles, mouse speed', 'MEAS')
R('st.audio', 'Sound system', 'retail', 'proof3', 1, 'SoundInterface2.cpp SoundInterface2.h SoundInterface2Internal.cpp SoundInterface2_CVar.cpp SoundEngine.cpp SoundEngine.h SoundInterface2Glue.cpp SoundInterface2Internal.h', r'[Ss]ound kits|Toy sounds|SoundKit', r'SoundKit|Dialog channel|distance filter', 'retail SoundKits, Dialog channel, distance filter', 'DATA')

G('Add-ons')
R('ad.scope', '3.3.5 add-on scope', 'ours', 'proof3', 1, 'AddOnScope.cpp AddOnScopeFrames.inc addon_scope_frames.py Atherion335Test.lua Atherion335Test.toc Atherion335Test.xml', r'3\.3\.5 scope|3\.3\.5 add-ons|add-on rule', r'3\.3\.5 scope|AddOnScope', '3.3.5 add-ons on retail\'s interface: a compatibility layer', 'MEAS', 'own test add-on only; TASKS 22: real set not installed')

G('Realm')
R('rm.commands', 'GM commands', 'ours', 'realm', 5, '', r'unlockall|learnall', r'unlockall|learnall', '.wardrobe unlockall, .mounts learnall, SEC_GAMEMASTER', 'MEAS')
R('rm.proto', 'Opcodes past the stock table', 'ours', 'realm', 1, '01-client-protocol.patch Net.cpp Net.h NetClient.cpp NetClient.h ClientServices.cpp ClientServices.h', '', r'0x0700|[Cc]ustom opcode|client-protocol', 'realm-client extension protocol', 'MEAS')
R('rm.targets', 'Retail spell target shapes', 'retail', 'realm', 2, '06-retail-targets.patch atherion_core_spell_cone_width.sql', r"retail's spell targets", r'retail-targets|TARGET_RETAIL', 'rectangle, cone width', 'DATA', 'second-hand')
R('rm.creature', 'Creature family past 8 bits', 'retail', 'realm', 5, '07-retail-creatures.patch atherion_core_creature_family.sql atherion_creature_models_unbounded.sql creature_models_tdb.tsv creature_templates_tdb.tsv gameobject_templates_tdb.tsv', r'302 retail creatures|Toy gameobjects', r'retail-creatures', 'family, models, TDB rows', 'DATA', 'TDB is second-hand')
R('rm.console', 'Console freeze', 'ours', 'realm', 5, '08-console.patch server_console.py', r'', r'08-console|QuickEdit', 'QuickEdit no longer freezes the realm', 'MEAS')
R('rm.procs', 'Jump procs and aura interrupts', 'retail', 'realm', 2, '09-retail-procs.patch 10-retail-interrupts.patch 20-interrupt-walk.patch 21-race-language.patch 22-created-mover-time.patch atherion_core_spell_interrupt_retail.sql 18-interrupted-by.patch 20-interrupt-walk.patch', r'jump procs', r'retail-procs|retail-interrupts|aura interrupt', 'jump procs, retail aura interrupts', 'DATA', 'second-hand: TrinityCore master')
R('rm.spells', 'Spell parts past three', 'retail', 'realm', 2, '11-retail-spells.patch atherion_core_spell_part.sql', r'effects past three', r'retail-spells|effects past three', 'spell parts past three effects, link keys', 'DATA')
R('rm.crash', 'Realm crash fixes', 'ours', 'realm', 5, '13-crash-fixes.patch', r'^Core:', r'crash-fixes', 'rune list, aura without an amount', 'MEAS')
R('rm.series', 'Patch series and module loaders', 'tooling', 'realm', 5, 'series.py mod_atherion_characters_loader.cpp mod_atherion_wardrobe_loader.cpp sql_applied.py sql_applied.md helper_diff.py HELPER_DIFF.md', r'AzerothCore changes|Patches are kept', r'series\.py', 'the patch series, loaders', 'MEAS')

G('Foundation')
R('fn.offline', 'The offline check and the final load check', 'retail', 'uigap', 2, 'offline_check.py offline/ final_load_check.py texture_gaps.py', r'offline_check', r'offline_check|final_load_check', 'every check needing no client: names, XML, tables, textures, shaders, realm, crash reports', 'DATA', 'what it cannot prove: its own closing list')
R('fn.packs', 'Data\\Atherion archives', 'retail', 'proof3', 1, 'retail_ui_gaps.py client_assets.py retail_packs_check.py', r"retail-game\.MPQ|Atherion's archives", r'Data.Atherion|retail-[a-z-]+\.MPQ', 'the MPQs every client loads: built by the pipeline, kept outside the repository', 'DATA', 'the packs are not in git: their content is proven only by the tools that wrote them')
R('fn.perf', 'Frame rate and stalls', 'ours', 'proof3', 1, 'memreport.py memwalk.py shadow_same.py upload_test.cpp SMemTrack.cpp SMemTrack.h FlatGroups.h cost.py route.py flicker.py Jobs.cpp Jobs.h FrameTime.cpp FrameTime.h Movement_C.cpp', r'[Ss]talls|frame rate|^Performance:', r'CompressStrata|[Ff]rame recorder|Zero frame drop', 'CompressStrata, hitches, frame recorder: TASKS 11', 'MEAS', 'no route, no gate; every headless number before Batch 7 sat on a 47.5 ms floor')
R('fn.build', 'x64 Atherion build', 'ours', 'proof3', 1, 'BuildAtherion.bat GameVersion.h Client.cpp Retail.h Core.h Game.h Glue.h make_icon.py atherion.ico atherion.rc atherion-emblem.png Client.h', r'^brand|^branding|^Atherion: |Add .client/|Client retail code in one folder', r'x64|Atherion\.exe', 'the decompiled client built x64 as Atherion.exe', 'MEAS')
R('fn.d3d11', 'Direct3D 11 device', 'ours', 'proof3', 1, 'CGxDeviceD3d11.cpp CGxDeviceD3d11.h CGxD3d11Resources.cpp CGxD3d11State.cpp ShaderTranslator.cpp ShaderTranslator.h CGxDeviceD3d.cpp CGxDeviceD3d.h CGxDeviceD3d9Ex.cpp CGxDeviceD3d9Ex.h CGxDeviceOpenGl.cpp', r'^gx: ', r'Direct3D 11|D3D11', 'the renderer every frame goes through: Zachary Kaiser\'s backend, shader translator, default with D3D9 fallback', 'MEAS')
R('fn.mpq', 'Archive slots and order', 'ours', 'proof3', 1, 'PatchFiles.cpp', r'archive slot', r'[Aa]rchive slot', 'too many patch MPQs crashed; our archives first', 'MEAS')
R('fn.fileid', 'Files by FileDataID', 'retail', 'proof3', 1, 'SFile2-Core.cpp SFile2-Core.h retail_filedata.py', r'FileDataID|doubled separators', r'FileDataID', 'FileData\\<id> names, listfile, doubled separators', 'DATA')
R('fn.db2', 'Retail DB2 reader', 'retail', 'proof3', 1, 'Db2.cpp Db2.h Db2Format.cpp Db2Format.h Db2Load.cpp Records.cpp Records.h Tables.inc Db2Check.cpp retail_db2.py retail_db2_check.py retail_db2_cpp_check.py retail_db2_records.py db2.tsv retail_db2_meta_check.py', r"[Rr]etail's tables|DB2", r'DB2|WDC5', '190 tables read in the client, 186 equal to wago, 4 explained', 'DATA')
R('fn.dbcappend', 'Table appendices', 'ours', 'proof3', 1, 'WowClientDB.h DBClient.cpp', r'appendices', r'appendices|DBFilesClient.Atherion', 'our rows appended to the game\'s DBC tables at load', None)
R('fn.crash', 'Crash and exit fixes', 'ours', 'proof3', 1, 'SErr.cpp ConsoleVar.cpp', r'[Cc]rash|exits again|Logout', r'CrashStack|[Cc]rash', 'CrashStack.txt, logout, quit, world load crashes', 'MEAS', 'quit proof owed (ISSUES Crashes-1)')
R('fn.ascension', 'Ascension removal', 'ours', 'proof3', 5, '', r'Ascension|ascension|frost-wardrobe|A fresh realm|No more links|custom\.MPQ', r'Ascension', 'wardrobe of the first days, removed; code and archives out', 'MEAS', 'nothing of it left to compare')
R('fn.player', "A player's client: a folder by any name, true pixels, bounded logs, a lost device", 'ours', 'proof3', 1, 'IOFileUnit.cpp Filestack.cpp Log.cpp Log.h Layer.cpp', '', '',
  'wide file names, DPI declared, class 1 logs held under 4 MB, three tries for a lost device', 'MEAS', 'docs/ledger/AB.md: clean.py path ran; AB08, AB21 by reading, never run')
R('fn.heap', 'Heap audit: the ASan build and what it found', 'ours', 'ui', 1, 'OsMemory.h CDataAllocator.cpp HeapCheck.h OsMemory.cpp OsVersionHash.cpp AsyncFile.cpp SMem.cpp SThread.cpp lmemPool.cpp ObjectAlloc.cpp AE.md', r'ASan|[Hh]eap audit', r'ATHERION_HEAPCHECK|ATHERION_ASAN',
  'ATHERION_ASAN instruments the pools and object heaps, ATHERION_HEAPCHECK validates at load steps, the writes and reads found closed', 'MEAS', 'docs/ledger/AE.md: S09 and W22 stay open, writer not found; AE03 to AE15 built, not run')
R('fn.wxl', 'WarcraftXL seams', 'ours', 'GAP', 5, 'Binding.cpp Binding.h Init.cpp Init.h Points.gen.h Points.h Profile.h Seams.h wxl_seams_map.py README.WarcraftXL.md', r'^feat: |^fix: |^docs: |^build: |^merge: |^refactor: |^chore: ', r'WarcraftXL', 'the mod runtime the fork grew from: 55 engine files call its seams, built from core/ and sdk/, WarcraftXL.dll ships', 'MEAS', 'check_seams in every build is the only check; never read against anything else')
R('fn.cmd', 'Retired switches', 'tooling', 'GAP', 5, 'CmdLine.cpp', r'-retailui', r'retailui|retailglue', '-retailui and -retailglue kept as no-ops; 14 CMD_RETAIL_UI branches', 'MEAS', 'Batch 12')
R('fn.pacing', 'Frame pacing', 'ours', 'proof3', 1, 'TimeManager.cpp TimeManager.h CMath.h pacing.py', r'[Pp]acing|Flip chain', r'OsSleepUntilClocks|[Ff]lip model',
  'retail\'s limiter 0x102f39650, a high resolution wait, the flip model one frame deep, fint_ in one instruction', 'MEAS', 'alternating test and cap table in real windows on a shared GPU (PERFORMANCE); flip chain resize built, not run; the flip model has no retail evidence; on a full GPU this build spikes more')
R('fn.exepatch', "St0ny's patcher, ported", 'ours', 'proof3', 3, 'ConsoleDetect.cpp DBCacheInstances.cpp MailInfo_Scripts.cpp WorldParam_CVar.cpp WorldScene.cpp', r"exe patcher", r'St0ny', 'one-liners of the exe patcher in source, each by its number (docs/systems/ExePatches.md)', 'UNVERIFIED', 'built; a row of that page is proven only if it says so')

G('Tools')
R('tl.harness', 'Dev harness', 'tooling', 'GAP', 5, 'DevHarness.cpp Headless.cpp Headless.h FrameScript_Journal.cpp dev.py sweep.py gui.ps1 crash_log.cpp XvidDecoder.cpp XvidDecoder.def RetailLook.cpp RetailLook/ tour.lua ref_behavior.lua ref_behavior_32.txt ref_natives.lua ref_natives_32.txt ref_surface.lua ref_surface_32.txt ref_wardrobe_32.png panels.lua layout_check.lua runner.lua CGxD3d11Probe.cpp GxFrameProbe.h VisualsDev.cpp Spell_C_Scripts.cpp UnitSound_C.cpp SoundInterface2VocalErrorSounds.cpp WinMain.cpp', r'[Hh]arness|[Hh]eadless|Parity|[Pp]robe|^tools: |[Ss]weep', r'[Hh]arness|[Hh]eadless', 'headless client, error journal, dev natives, sweeps', 'MEAS')
R('tl.bots', 'Bot scenarios', 'tooling', 'GAP', 5, 'bot.lua bot_combat.lua bot_items.lua bot_npcs.lua bot_quests.lua bot_queues.lua bot_rotation.lua bot_social.lua bot_spellvisuals.lua bot_talents.lua spellvisuals_list.lua', r'[Bb]ot ', r'[Bb]ot ', 'the character plays scenarios through retail\'s frames', 'MEAS')
R('tl.emu', 'Retail emulator oracle', 'tooling', 'GAP', 5, 'Tools/Parity/RetailEmu/', r'Positioners proven', r'pemu|oracle', 'retail code run in an emulator, older than the IDA rule', 'NONE', 'not evidence (docs/verification/REPROOF.md): its oracles import a downloaded repository')
R('tl.proofs', 'Proof scripts', 'tooling', 'GAP', 5, 'Tools/Parity/ cast_frames.py missile_rows.lua sampler.py clips.lua gl2.lua keys.lua land.lua realm.lua relay.lua rules.lua setup.sh steady.lua', r'^Proof audit', r'', 'Parity/flight, spells, rendering, settings', 'MEAS')
R('gl.kits', 'Kits on the glue screens', 'retail', 'glue', 3, 'GlueKits.cpp GlueKits.h retail_creator_kits.py DepthOfField.cpp PreviewGear.inc retail_preview_gear.py', r'[Cc]lass animation', r'GlueKits|retail_creator_kits', 'spell visual kits on bodies of the character screens', 'IDA')
R('tl.pipeline', 'CDN and pipeline tools', 'tooling', 'GAP', 5, 'AtherionCdn.cpp retail_cdn.py retail_tact.py retail_files.py retail_coverage.py retail_enums.py dbc.py disasm.py paths.py references.py storm.py world_sql.py build.ini build.py rows.py retail_coverage.md retail_dbcache.py retail_dbcache.md retail_keys.md', r'^pipeline|^retail: Download|[Dd]ownload', r'retail_cdn|range fetcher', 'pinned build, range fetcher, ledgers', 'DATA')
R('tl.third', 'Third party added', 'tooling', 'GAP', 5, 'ThirdParty/CascLib/ pipeline/third_party/', '', r'CascLib', 'CascLib, StormLib', 'MEAS')
R('tl.org', 'Report and organisation tools', 'tooling', 'GAP', 5, 'final_report.py organisation_scan.py restructure_moves.py against_335_hunks.py doc_links.py', r'^Final report|^Restructure|^F352: the organisation list', '', 'FINAL_REPORT.md\'s counts, the scan of ORGANISATION_LIST.md, the move list of RESTRUCTURE_PLAN.md', 'MEAS', 'restructure_moves.py applied once in a lane and built, then put back; no client run on it')
R('tl.docs', 'Project documents', 'tooling', 'n/a', 5, 'SKYRIDING_AUDIT.md SKYRIDING_AUDIT_CONDITIONS.md SKYRIDING_AUDIT_SPELLS.md SKYRIDING_AUDIT_VISUALS.md SKYRIDING_RE.md MOVEMENT_AUDIT.md AGENTS.md TASKS.md ISSUES.md KNOWN_ISSUES.md FIX_LIST.md STORY.md RULES.md PROJECT_STATUS.md PROJECT_CENSUS.md PROJECT_INFERRED.md SERVER_STATUS.md WORK_BATCHES.md VERIFICATION_MAP.md RETAIL_RE.md NOTICE.md README.md README.upstream.md UPSTREAM.md', r'^AGENTS|^TASKS|^ISSUES|^STORY|^Batch |^Work batches|Project organised|^RETAIL_RE|^docs:|^Ledgers|^Sounds report|^Verification map|^Re-proof', '', 'the documents themselves', 'NONE', 'no feature; a commit here touched only documents')

G('3.3.5 base')
LANE335 = 'history'
NAMING = r'^F\d+:|recover|restore|Naming|Godclass|readable|[Mm]agic numbers|enum|constants|aliases|bitmasks|^update names|^revert|^Little nits|mask enum|OBJECT_TYPE|SPLINE_MODE|M2TEXTURETYPE|^Merge|Match the binary|one behavior|garbage|codegen regressions|Tag deleting|Restamp|Verify remaining'
R('b.storm', 'Storm', '3.3.5', LANE335, 1, 'Engine/Source/Storm/', r'Storm|stpl', '', 'Storm classes, SMem, SBig, SComp, SMsg, SEvt, SThread', 'BIN')
R('b.base', 'Base and BlizzardCore', '3.3.5', LANE335, 1, 'Engine/Source/Base/ Engine/Source/BlizzardCore/', r'^Base:|BlizzardCore|Engine/Source/Base|^SFile|Mopaq|SHA-1', '', 'strings, containers, files, threads, Mopaq', 'BIN')
R('b.os', 'Os and Event', '3.3.5', LANE335, 1, 'Engine/Source/Os/ Engine/Source/Event/', r'^Os |^Os:|^Event |^Event:|^Win32|cursor jumping|GxTest', '', 'window, input, time, events', 'BIN')
R('b.gx', 'Gx, D3D9, Gxu, Tempest, textures', '3.3.5', LANE335, 1, 'Engine/Source/Gx/ Engine/Source/Gxu/ Engine/Source/Tempest/ Engine/Source/ShaderEffect/ Engine/Source/FFX/ Engine/Source/BLPFile/', r'^Gx |^Gx:|^D3D |^ICursorDraw|^Tempest|^Gxu|^ShaderEffect|font cache|^DXT|^BLP|^Texture|ThirdParty|Third party|^ModelBlob|ImageWriter', '', 'device layer, math, fonts, shaders, textures', 'BIN')
R('b.fmod', 'FMOD and SoundEngine', '3.3.5', LANE335, 1, 'Engine/Source/fmodex/ Engine/Source/SoundEngine/ WoW/Source/SoundInterface/', r'fmodex|SoundEngine|SoundInterface|SPIRIT', '', 'sound engine as 12340 linked it', 'BIN')
R('b.lua', 'Lua 5.1, FrameScript, console', '3.3.5', LANE335, 1, 'Engine/Source/lua-5.1/ Engine/Source/FrameScript/ Engine/Source/FrameXML/ Engine/Source/Console/ Engine/Source/ConsoleBase/ WoW/Source/Console/', r'^lua-5|^FrameScript|^FrameXML|ConsoleBase|Lua stand-in|console being', '', 'Lua as 12340 matched, script and console', 'BIN')
R('b.frame', 'Frame engine', '3.3.5', LANE335, 1, 'Engine/Source/Frame/', r'^Frame:|^Frame ', '', '1,667 of 1,669 functions', 'BIN')
R('b.m2', 'Model2 and Services', '3.3.5', LANE335, 1, 'Engine/Source/Model2/ Engine/Source/Services/ WoW/Source/ObjectAlloc/', r'^Model2|^Services|^ObjectAlloc|^M2Shared|M2Viewer|Tools: drop|_Triage', '', 'M2, particles, ribbons', 'BIN')
R('b.world', 'World and map', '3.3.5', LANE335, 1, 'WoW/Source/WorldClient/ WoW/Source/LiquidSystem/', r'^World port|^Liquid|CWFrustum|phantom terrain|lighting effect|skies|WMO colours', '', 'terrain, WMO, liquids, fog, day and night', 'BIN')
R('b.db', 'Client DB and common', '3.3.5', LANE335, 1, 'WoW/Source/DB/ WoW/Common/', r'^DB:|^WoW/Common|DbcTest', '', '241 tables', 'BIN')
R('b.object', 'Objects, movement, spells', '3.3.5', LANE335, 1, 'WoW/Source/Object/ WoW/Source/ObjectMgrClient/ WoW/Source/Magic/', r'^Object port|^Spellbook|[Ss]tand-ins|stand-in|Spell effect|^Port ', '', 'object classes, input, spell code', 'BIN')
R('b.ui', 'Game UI modules', '3.3.5', LANE335, 1, 'WoW/Source/Ui/ WoW/Source/UIUtil/ WoW/Source/Glue/', r'^Tooltip:|^Glue:|^Gossip|^QuestLog|^WorldFrame|Client bring-up|Item tooltip|talent preview|portrait cache|UnitAttackPower|guild bank|^Fix |^Add ', '', 'the game\'s own scripts and frames', 'BIN')
R('b.net', 'Net and Battle.net', '3.3.5', LANE335, 1, 'WoW/Source/Net/ WoW/Source/Battlenet/ WoW/Source/WowServices/ WoW/Source/WowSvcs/', r'Battle\.net|anti-cheat|Streaming|deadlock|signature', '', 'connection, realm list, Battle.net tables', 'BIN')
R('b.naming', 'Enum and naming passes, merges', '3.3.5', LANE335, 5, '', NAMING, '', 'T1ti\'s and Saty\'s naming of 12340: no behaviour change intended', 'BIN')


# Rows nothing leads a lane to: no box or issue that claims the system, no status line, no retail address in its code. A story in
# AGENTS.md alone does not count: no lane takes its work from those. Each reason was read by hand against the hits build.py finds.
GAP = {
    'rn.light': 'AGENTS stories only: the boxes that match are portrait fixes',
    'rn.ffx': 'AGENTS story only; over every frame',
    'rn.fog': 'AGENTS stories only',
    'ui.cooldown': 'no box, no issue, no address; on every action button',
    'hd.aura': 'census 4.3: no evidence; boxes speak of frames, none of C_UnitAuras',
    'hd.cast': 'no box for C_Spell or C_SpellBook, named only in passing',
    'ui.msgframe': 'named in passing only; the chat box runs on it',
    'ui.scope': 'AGENTS stories only; every panel loads through it',
    'ui.frametypes': 'census 4.3: no evidence; stands in for natives, no box',
    'hd.gameui': 'plumbing of other rows; only its addressed lines are in a lane',
    'gl.login': 'stories only',
    'gl.addons': 'stories only (census 2: Glue, 0 done, 1 open)',
    'gl.select': 'stories only; the boxes and issues are crashes and open items',
    'gl.camps': 'stories only; the TASKS hits are camps on the map',
    'fn.db2': 'no lane has the data pipeline; every retail table goes through it',
    'fn.packs': 'not in git; no lane has the data pipeline',
    'fn.fileid': 'stories only; retail names every file through it',
    'fn.dbcappend': 'a line in a toy box, no claim of its own',
    'fn.mpq': 'AGENTS only',
    'st.defaults': 'no box; the changed defaults are spread over many files',
    'fn.perf': 'TASKS 11 is Batch 10, which has no lane',
    'rn.scene': 'plumbing of other rows, no claim of its own',
    'gl.ffx': 'stories only',
    'rn.terrain': 'AGENTS stories only',
    'rn.wmo': 'AGENTS stories only',
    'so.party': 'C_PartyInfo named only for the ping restriction',
    'fn.wxl': 'no lane; 55 engine files call it and WarcraftXL.dll ships',
    'sp.interface': 'AGENTS stories only',
    'ui.date': 'census 4.3: no evidence, no claim',
    'rn.liquid': 'no claim: the hits are about the Graphics page',
    'gl.social': 'no claim at all',
    'ui.encoding': 'no claim: 1,211 lines',
    'fn.cmd': 'Batch 12 has no lane',
    'tl.harness': 'tooling, no lane',
    'tl.bots': 'tooling, no lane',
    'tl.emu': 'tooling, no lane: an oracle older than the IDA rule, proofs stand on it',
    'tl.proofs': 'tooling, no lane',
    'tl.pipeline': 'tooling, no lane',
    'tl.third': 'tooling, no lane',
    'tl.org': 'tooling, no lane',
}


# Gaps a lane has taken, by the coordinator's word: out of the GAP count, kept in a list of their own until its proof rows land.
HANDED = {
    'rn.light': 'world', 'rn.ffx': 'world', 'rn.fog': 'world', 'rn.scene': 'world', 'rn.terrain': 'world', 'rn.wmo': 'world', 'rn.liquid': 'world',
    'gl.login': 'glue', 'gl.addons': 'glue', 'gl.select': 'glue', 'gl.camps': 'glue', 'gl.ffx': 'glue', 'gl.social': 'glue',
    'so.party': 'glue', 'st.defaults': 'glue',
    'hd.gameui': 'uigap', 'hd.cast': 'uigap', 'hd.aura': 'uigap', 'ui.cooldown': 'uigap', 'ui.msgframe': 'uigap', 'ui.scope': 'uigap',
    'ui.frametypes': 'uigap', 'ui.date': 'uigap', 'ui.encoding': 'uigap', 'sp.interface': 'uigap',
    'fn.db2': 'data', 'fn.fileid': 'data', 'fn.dbcappend': 'data', 'fn.mpq': 'data', 'fn.packs': 'data', 'fn.wxl': 'data', 'fn.cmd': 'data',
    'tl.harness': 'data', 'tl.bots': 'data', 'tl.emu': 'data', 'tl.proofs': 'data', 'tl.pipeline': 'data', 'tl.third': 'data',
    'fn.perf': 'move',
}

# The section at the end of the map, as the batch asked: what the map found, in words.
REPORT = r'''
## Report

Lane `history`, Batch 17, 2026-10-31. No IDA, no build, no client: read from git, the tree and the documents.

**What this page is sure of.** Every commit is in a row and every file of `client/WoW/Source/Retail`, `server/` and the tools is, or the build stops. Citations, tags, hunks and natives are counted from the tree. The comparison with Saty's source is by git object, file against file.

**What it is not sure of.** A row's level is what is cited, not what is true. Where a row's claim was thin its hits were read by hand; where it has many they were sampled, so a row given to a lane may be reached less than its hits suggest. A commit is in a row because it touched that row's files or its subject names it: `gl.addons` holds about a hundred because `GlueAddOns.cpp` held most natives in the first days. Reach, and so the order of the gaps, is a judgement.

### What escaped

The proof lanes take their work from ticked boxes, issues and addresses in code. What was built, written up only in the stories of AGENTS.md and never given an address has no road to them. That is most of the gaps. As first found (lanes have taken some since: the list at the top says which):

1. **Retail's shading of the world.** Light, fog, the full screen glow, terrain and map objects: stories, no box, no address. proof2's rows touch them only where a portrait went black.
2. **Interface systems with no box.** The Cooldown widget, `C_UnitAuras` (51 natives), `C_Spell` and `C_SpellBook` (95), the scrolling message frame, the retail interface's load order and scope, the frame types made in place of retail's natives.
3. **The glue.** Login, selection and the camps have stories only, as the census said: proof3 has glue in its topic and no address to start from.
4. **The data underneath.** The DB2 reader, the table appendices, FileDataID names, the archives in `Data\Atherion`. No lane has the data pipeline. "186 of 190 equal to wago" compares with a helper, by the project's own order of authorities. The archives are not in git: what a client loads can be traced only through the tools that wrote it.
5. **Retail defaults on 3.3.5's own CVars.** Changed at registration across many files, with no box.

### What else the map found

- **Two batches have no lane:** 10 (movement 1:1, leveling, performance, add-on set) and 12 (organisation). `fn.perf`, `fn.cmd` and the real add-on set of TASKS 22 wait on them.
- **The tag rule held about three times in four at this map's build; 0 of 2,401 untagged at F352, untagged hunks again since, from the streams' changes after it (the counts above, `organisation_scan.py tags`).** At the build 475 of 1,641 changed hunks of original code had no "Not in the original" or "Atherion" near them, led by `Tooltip.cpp`, `CSimpleRender.cpp`, `MinimapFrame.cpp`, `Movement.cpp`. A sample in `CSimpleFrame.cpp` holds plumbing and real changes of behaviour alike (`m_animAlpha` no longer reset, OnShow and OnHide held while reparenting). `ldo.c`, `lstate.c`, `lstate.h`, the Lua scopes everything runs in, say "Atherion", which the rule does not name.
- **The 3.3.5 base changed only where the map shows.** 2,293 of 2,578 files of Saty's tree at 20f9120e are byte for byte here. The other 285 hold WarcraftXL's seams and our changes, and each changed file is in a feature row. 43,721 `VERIFY` and `OFFSET` stamps cite 12340; their tool is not in the repository, so that level is Saty's word as far as this tree can show.
- **The realm's rows all have a lane,** and that lane's commits came in while the map was built. Second-hand stays second-hand: TrinityCore's tables in patches 06, 09, 10, TDB rows for toy creatures and gameobjects.
- **`Parity/RetailEmu` is no proof.** proof ruled it out (docs/verification/REPROOF.md); `sp.pos`'s 2,913 came from it.
- **`ours` rows are never finished by a read:** the D3D11 device, the shader pool, table appendices, the add-on scope, RealmLayout have no retail to answer to. They can only be measured and marked so. The add-on scope has been measured on our own test add-on alone.
- **Rows added on 2026-11-01:** `rn.post`, `rn.sky`, `rn.water`, `rn.shadow`, `rn.modellight`, `rn.sharptext`, `rn.luxvelum`, `rn.lumenveil`, `rn.reforged`, `rn.m3`, `fn.pacing`, `fn.exepatch`, `ui.helpers`, `tl.org`, for what came after this report and had no row; on 2026-11-02 `fn.player` and `fn.heap`, and stream files on the rows they belong to. On 2026-11-04 `rn.worldart` and `rn.collide`, and the night's stream files likewise. Each level comes from what ran: a system built and not run says UNVERIFIED, and a MEAS names its run in the row's note.
- **`hd.small`, `ui.natives` and `ui.absent` are one row each and many systems.** A lane that closes one should say which functions it read.

**For the owner to decide:** whether Batches 10 and 12 get lanes, and whether the `Data\Atherion` archives get a manifest in the repository.
'''
