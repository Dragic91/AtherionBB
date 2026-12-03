# retail-login: retail login scene → 3.3.5 (decision D-045)

Extracts a retail login scene (M2 + skins + textures) from the owner's local retail install via CASC and converts the
model to M2 v264 for the 3.3.5a client. The output stays outside git (`E:\Bronzebeard\work\retail-extract\...`);
`client/patches/z03/build_stage.py` step 12 stages it into patch-ZYBB (private feed only, never git/GitHub/public).

## Build

Needs the .NET 8 SDK. Clone the two upstream libraries next to this tool (commits in `UPSTREAM.txt`) and apply the
patches:

- `MaxtorCoder/MultiConverter` (`multiconverter.patch`): net8.0; `Listfile.Initialize(path)` reads a local
  community listfile instead of the dead wow.tools / patch endpoints; M2Converter reserves the exact texture-name
  block and writes it at the current end of data (the stock code under-allocates and can overwrite model data).
- `WoW-Tools/CascLib` (`casclib.patch`): target net8.0 only.

```
dotnet build -c Release AthM2.csproj
```

## Run

```
AthM2.exe "C:\Program Files (x86)\World of Warcraft" <fileDataId> <outDir> <community-listfile.csv> convert
```

- BfA login scene: FileDataID 2021650 (`interface/glues/models/ui_mainmenu_battleforazeroth/...`), theme 2146580
  (`sound/music/battleforazeroth/mus_80_beforethestorm_maintitle.mp3`, run without `convert`).
- Listfile: https://github.com/wowdev/wow-listfile/releases/latest/download/community-listfile.csv

## Known limits (2026-12-03)

- Particle emitters are dropped by the converter (BfA has 4: no ash/smoke drift). Overlaying client ember models
  through glue Model frames (camera borrowed from the scene) only adds a full-screen orange haze (tested 2026-12-03),
  so the fix has to be real M2 particle conversion (v274 emitters carry 16 extra bytes and packed multi-texture ids).
- Converted in client tests: BfA, Cataclysm, Pandaria, Warlords, Legion, Shadowlands, The War Within, Midnight load;
  Legion, The War Within and Midnight render incompletely; Dragonflight corrupts the client's buffer pools
  (crash in CGxDevice::PoolCreate) and must not ship. Cataclysm needed the coa64 GetEffect hardening
  (fix/m2-effect-bounds 7eabbec) to load at all.
