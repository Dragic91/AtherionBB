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

Then restore the particle emitters the converter drops (run once, on fresh converter output):

```
python -I fix_particles.py <retail .m2 (MD21)> <converted .m2>
```

- BfA login scene: FileDataID 2021650 (`interface/glues/models/ui_mainmenu_battleforazeroth/...`), theme 2146580
  (`sound/music/battleforazeroth/mus_80_beforethestorm_maintitle.mp3`, run without `convert`).
- Listfile: https://github.com/wowdev/wow-listfile/releases/latest/download/community-listfile.csv

## Known limits (2026-12-03)

- `fix_particles.py` re-adds the emitters as 3.3.5 structs (476 of retail's 492 bytes, appended at the end of the file):
  first of the packed multi-textures, compressed gravity vectors -> scalar, Cata+ flag bits cleared, zSource set to 0.
  Retail zSource (255 on BfA) makes the 3.3.5 client throw every particle off-screen; with 0 they emit along the
  bone-rotated emitter normal. Found by bisecting in the client (2026-12-03): empty visibility tracks are fine (the
  client defaults them to visible), and emitters must never share track arrays (the client relocates them in place).
- Converted in client tests: BfA, Cataclysm, Pandaria, Warlords, Legion, Shadowlands, The War Within, Midnight load;
  Legion, The War Within and Midnight render incompletely; Dragonflight corrupts the client's buffer pools
  (crash in CGxDevice::PoolCreate) and must not ship. Cataclysm needed the coa64 GetEffect hardening
  (fix/m2-effect-bounds 7eabbec) to load at all.
