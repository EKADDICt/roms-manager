# ROMs Manager (rom_organizer.py)

Single-file Python 3 / Tkinter app that scans a ROM library, identifies each game's console
(file header, extension, release-name tags, folder name) and sorts it for your device.
Run: `python rom_organizer.py`  (optional: `pip install py7zr` or install 7-Zip for .7z/.rar).

## Device profiles
Analogue Pocket, Analogue Duo (jailbreak), SummerCart64, SD2SNES / FXPAK Pro, Mega Sg,
Nt mini Noir v2, Super Nt (jailbreak layouts), and Generic folders (Manufacturer / System).

## Options
- Subfolders: none, A-Z (auto when large), A-Z letter groups, by region, region then A-Z,
  by release type (Official / Hacks / Homebrew / Betas / Demos / Unlicensed)
- Organize an existing library in place; extract archives (.zip .7z .rar), optionally delete them
- Move or copy, duplicate handling, saves follow ROMs (Pocket, SC64, SD2SNES sidecars)
- Stop button; Undo (JSON log); SD card check per device; sidebar grouped by manufacturer

## PlayStation packages (.pkg): PS4, PS5, PS3, PS Vita, PSP
- `.pkg` files are identified by their header, not the extension: `\x7FCNT` (PS4 / PS5),
  `\x7FFIH` (PS5 dev packages wrapping a CNT), `\x7FPKG` (PS3 / PSP / Vita). Other `.pkg`
  files (e.g. macOS installers) stay Unknown.
- Read in the clear only, nothing is decrypted: content ID, title ID (CUSA / PPSA / NPUB /
  PCSx...), type (Game / Update / DLC / App) from PARAM.SFO's CATEGORY, PS5 param.json or the
  header's content type, and title + version where PARAM.SFO / param.json is unencrypted
  (PS4 / PS5). PS3 / Vita PARAM.SFO is inside the encrypted body, so those show ID and type only.
- PS5 vs PS4: PPSA / CUSA title ID, then param.json vs PARAM.SFO, then content type 0x20.
- Region comes from the content ID (UP = USA, EP = Europe, JP = Japan, HP = Asia, KP = Korea).
- Generic folders: **System / Release type** sorts them into Games / Updates / DLC / Apps; A-Z
  uses the game title. Optional **Rename PlayStation .pkg files** (shown once packages are found)
  names them `Title [CUSA01234] [Update] [v01.05].pkg`; Undo restores the old names.
- Details bar and CSV export show title, title ID, content ID, type and version; search
  matches titles and IDs too.

## Nintendo Switch: NSZ / XCZ (via nsz)
Compress NSP/XCI to NSZ/XCZ and back, verify, and show info, using
[nsz](https://github.com/nicoboss/nsz) (`python -m pip install nsz`, or the **Install nsz** button).
- **Compress NSP/XCI** (above the list) compresses in one click with your saved settings; the
  first time it opens the settings. **Switch NSZ...** has all actions and options; right-click
  files -> *Switch: ...* works too. It works on the
  selected Switch files, or on every Switch file shown in the list when nothing is selected.
- Keys: your own `prod.keys` / `keys.txt` dumped from your Switch (Lockpick_RCM). Pick the file
  or folder, or leave it in `~/.switch/` or `~/.config/nsz/` where nsz looks by itself.
  Info works without keys; compress, decompress and verify need them.
- Compression (Switch NSZ... > Compression), all remembered: level 1-22 with Fast (3) /
  Balanced (12) / Default (18) / Max (22) buttons and a note on speed vs size; mode Auto
  (nsz's default: solid NSZ, block XCZ) / Solid (smallest) / Block (faster, random access)
  with block size 16 KB-4 GB (default 1 MB); threads (0 = auto); long distance (`-L`);
  keep everything (`-K`, bit-identical, verify becomes the full `-V`).
- Other options: output folder (empty = next to each file), verify after compressing (on),
  overwrite, delete originals after success (off, asks first).
- Progress per file in the status bar; Stop kills nsz and removes the half-written file.
  Errors (missing keys, failed verification...) are listed with a hint at the end.
- .nsz / .xcz are now recognised as Nintendo Switch when scanning; NSP/XCI/NSZ/XCZ are also
  identified from their PFS0 / HEAD headers.
- nsz runs as a separate program (`--machine-readable` JSON lines), not imported, so the app
  still works without it. It finds `nsz` on PATH, in this Python's Scripts folder, or the
  installed Python package; you can also pick `nsz.exe` from nsz's GitHub releases.

## Nintendo Switch: view contents (NxFileViewer)
Right-click NSP / NSZ / XCI / XCZ files > **Switch: view contents (NxFileViewer)** opens each one
in [NxFileViewer](https://github.com/Myster-Tee/NxFileViewer) (browse the content tree, export
files, verify hash/signature, see missing keys).
- NxFileViewer is a separate GPL-3.0 Windows app (needs the .NET 8 Desktop Runtime) that you
  download from its [releases page](https://github.com/Myster-Tee/NxFileViewer/releases). It is
  launched as `NxFileViewer.exe <file>`, never bundled or modified by this app.
- Found automatically on PATH, next to `rom_organizer.py` (also `NxFileViewer/`, `tools/`), or in
  `%LOCALAPPDATA%` / `Program Files` `\NxFileViewer`. Otherwise you're asked to locate it once
  and the path is saved in `~/.rom_organizer_config.json` (`"nxfv"`).
- It needs your own `prod.keys` (next to the exe or in `%UserProfile%\.switch`).
- macOS / Linux: launched through `wine` if it's on PATH (untested; .NET 8 must be set up in Wine).
  Up to 8 windows per click.

## Region and type filters
**Show: Region / Type** above the list hide or show games instantly (checkboxes with counts,
plus Show all / Hide all). Regions: USA, Europe, Japan, World, Asia, Korea, Brazil, Other,
Unknown (from the name tags and PS content IDs; a "USA, Europe" game stays visible while either
is on). Types: Games, Updates, DLC, Demos, Betas & Prototypes, Hacks & Translations, Homebrew,
Unlicensed, Apps & other (name tags, PS package type, Switch title ID / [UPD] / [DLC]).
They combine with the search and the system list, the sidebar counts follow them, and the
choice is saved. **Organize** and **Export CSV** only use the listed games: hidden games are
left where they are (the Organize confirmation says how many).

## Game covers
Select a game: its cover shows in the **Cover** panel on the right. Where it comes from, in order:
1. a cover you set yourself (**Set from file...**, PNG / JPG / GIF / BMP / WebP);
2. an image next to the ROM with the same name (`Game (USA).png`), or in a `covers`, `boxart`,
   `Named_Boxarts`, `images` or `media/covers` folder beside it;
3. PS4 / PS5 `.pkg`: the `icon0.png` stored in the clear in the package (nothing is decrypted;
   PS3 and Vita icons are encrypted, so those need 1, 2 or 4);
   Switch NSP / NSZ / XCI / XCZ: the game's own icon and title, read from its Control NCA with
   **your** `prod.keys` (the one set in *Switch NSZ...*, or `~/.switch/prod.keys`). nsz never
   compresses that small NCA, so .nsz / .xcz work without decompressing. Only that NCA is
   decrypted, in memory; only the icon is saved. eShop dumps need their `.tik` (common tickets
   only). Needs nsz installed (it brings pycryptodome); the .exe has it;
4. only if **Look up covers online** is ticked (off by default): box art from
   [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails), the free,
   community-made set RetroArch uses. Looked up by No-Intro name (`Title (Region)`, GoodTools
   `(U) [!]` names are converted); if the exact name isn't there, the list of names for that
   system is read once (GitHub API, or the thumbnails.libretro.com folder page; cached 30 days)
   and the closest title is used: tags, accents, "The", punctuation, `: ` vs ` - `, `&`, roman
   numerals and scene-style `Name_USA_SNES` names are ignored, sequel numbers must match.
   Files come from `raw.githubusercontent.com`, or `thumbnails.libretro.com` if GitHub can't be reached.
- Every cover is saved once in `~/.rom_organizer_covers` (shrunk to 512 px, PNG), so it works
  offline afterwards and survives moving / organizing the ROM. Misses aren't asked for again for 14 days.
- **Covers for list** fetches covers for everything listed (Stop works; stops at the first network
  error) and then lists the games still without one, by system, with the reason.
  **Find cover** looks again for one game; **Search cover...** shows the closest names in
  libretro-thumbnails to pick from (or tries a name you type); **Remove** forgets the cover (and
  stops automatic lookups for it). The panel always says why a game has no cover.
  Right-click has the same actions.
- No internet / timeouts (8 s): the panel says "offline" and nothing else is affected.
- No cover art is bundled with the app. PS4 / PS5 (besides the package icon), Switch (besides
  the icon in the file), Neo Geo and arcade have no online source here; use local images or Set from file.

## Windows .exe
A ready-to-run Windows build (no Python needed), made by GitHub Actions
(`.github/workflows/build-exe.yml`, PyInstaller `--onedir --windowed`) on every push / PR:
open the run under **Actions > Build Windows .exe**, download **ROMsManager-windows**, extract
the whole folder and run `ROMsManager.exe` inside it (keep the `_internal` folder next to it).
Pushing a tag like `v1.0` also attaches `ROMsManager-windows.zip` and `SHA256SUMS.txt` to a release.
- nsz, py7zr (for .7z) and Pillow (JPG covers, resizing) are bundled; the .exe runs its own nsz as
  `ROMsManager.exe --run-nsz <nsz args>`. An `nsz` on PATH or a picked nsz.exe still wins.
- NxFileViewer is not bundled (separate GPL app): put `NxFileViewer.exe` next to
  `ROMsManager.exe` (or in `NxFileViewer\` / `tools\` beside it) or pick it once.
- Icon: an original red "N" tile drawn by `tools/make_icon.py` (Pillow), which writes
  `assets/icon.ico` (the .exe) and the small PNG embedded in the app (window / taskbar).
  File properties (name, version, description) come from `assets/version_info.txt`.
- Build it yourself on Windows: `pip install --no-binary pyinstaller -r requirements-build.txt`
  (with `PYINSTALLER_COMPILE_BOOTLOADER=1` set and Visual Studio Build Tools installed), then the
  `pyinstaller` line from the workflow; `python tests/smoke_exe.py dist/ROMsManager/ROMsManager.exe` checks it.

### Antivirus warnings (false positives)
The .exe is not code-signed, and PyInstaller-built programs are often flagged by antivirus
heuristics (typical names: `Trojan:Win32/Wacatac`, `Win64/...Generic`, `ML.Attribute`). To make
that less likely the build uses a folder instead of a self-extracting single file, no UPX packing,
a bootloader compiled in the workflow, Windows version information and pinned tool versions.
What the app itself does that a scanner may notice, all on purpose: it starts itself again as a
hidden child process to run the bundled nsz (`--run-nsz`), stops those with `taskkill` when you
press Stop, starts 7-Zip / NxFileViewer when you ask, reads your Switch `prod.keys`, and downloads
covers only when you turn that on. It never installs anything when run as the .exe.
- Check the file: compare `certutil -hashfile ROMsManager.exe SHA256` with `SHA256SUMS.txt` (also
  shown in the run's summary page).
- Report a false positive to Microsoft: https://www.microsoft.com/en-us/wdsi/filesubmission
  (choose "Home customer", "Incorrectly detected as malware", upload the zip or ROMsManager.exe,
  and give the detection name from Windows Security > Protection history). Other antivirus
  vendors have similar forms.
- The real fix is code signing. Options: SignPath Foundation (free certificates for open-source
  projects, needs the repository to be public and an application), Microsoft's Azure Artifact
  Signing (formerly Trusted Signing; Basic tier about 10 USD / month, needs an identity check:
  https://azure.microsoft.com/pricing/details/artifact-signing/), or a regular OV / EV certificate from a CA.

## Tests
`python tests/test_<name>.py` — synthetic cards/libraries, each prints FAILURES: 0 when fine
(sc64, duo_sd2snes, subs, extract, maker, stop, nsz, nxfv, frozen, pkg, covers, switch_icon, filters). Tk is stubbed, so they run headless.

## Known gaps
- GUI not exercised in automated tests. nsz is tested with a stand-in program that speaks its
  JSON protocol (real Switch files and keys can't be used in tests); real nsz only checks the
  missing-keys error. No Android build (Tkinter); see notes below.
- Folder names N64/NES/ChannelF/64DD (SC64) are my choice; stock names GBC, snes_rom, smsPlus64.
- Stock SD2SNES save location unverified: only saves beside the ROM are moved.
- PC Engine CD detection reads the first 4 files listed by a .cue; otherwise use Assign system.
- PS4 / PS5 / PS3 / Vita packages are tested with synthetic headers only (no real packages);
  PS5 detection rules and the FIH layout come from public docs and are unverified on real files.
- Covers: the online lookup is tested against a fake server (plus one manual run that fetched a real
  SNES cover); the PS4 / PS5 icon0.png reader only against synthetic packages. A few libretro system
  names (Intellivision, Game Gear, GBC, TurboGrafx-CD, Amiga, Pokemon Mini, Supervision) weren't
  confirmed with a real download. The Switch icon reader is tested on synthetic NSP / NSZ / XCI
  files built with made-up keys (its AES-XTS and key derivation are checked against nsz's own
  code), not on real dumps. The GitHub name-list step is unauthenticated (60 requests / hour).
- 64DD IPL installer and metadata packs are not handled. .rar extraction untested.
