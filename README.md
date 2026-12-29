# Neon Rom Manager — One App 4 All

A desktop app that sorts a ROM collection for the device you play it on. It works out which
console each file is for, sorts the files into the folders your flash cart, FPGA console or
Switch SD card expects, and can undo what it did. It also compresses and checks Nintendo Switch
NSP / XCI files, reads PlayStation `.pkg` files, sends packages to a jailbroken PS5, sorts
MAME / FBNeo arcade sets and shows game covers.

It is a single Python / Tkinter file (`rom_organizer.py`). A ready-to-run Windows build
(`NeonRomManager.exe`) is produced by GitHub Actions.

The app used to be called ROM Organizer (`ROMsManager.exe`). Settings, undo history and the
covers cache keep their old file names (`~/.rom_organizer_*`), so nothing is lost when you
switch to the renamed build.

---

## Contents
- [Features at a glance](#features-at-a-glance)
- [Supported consoles](#supported-consoles)
- [Supported file formats](#supported-file-formats)
- [Download (Windows)](#download-windows)
- [Android (APK)](#android-apk)
- [Run from source](#run-from-source)
- [What it does](#what-it-does)
- [Nintendo Switch](#nintendo-switch)
- [Arcade (MAME / FBNeo)](#arcade-mame--fbneo)
- [PlayStation packages](#playstation-packages)
- [Send to PS5 (PS5Upload)](#send-to-ps5-ps5upload)
- [PS4 / PS5 exploit host](#ps4--ps5-exploit-host)
- [PS4 controller status](#ps4-controller-status)
- [8BitDo controller status](#8bitdo-controller-status)
- [Game covers](#game-covers)
- [Settings and files it creates](#settings-and-files-it-creates)
- [Antivirus warnings and checksums](#antivirus-warnings-and-checksums)
- [Building the .exe yourself](#building-the-exe-yourself)
- [Tests](#tests)
- [Limitations and untested areas](#limitations-and-untested-areas)
- [Legal](#legal)
- [Credits and licenses](#credits-and-licenses)

---

## Features at a glance
- **Identifies every file.** The console comes from the file header, the extension, release-name
  tags or the folder name. The region comes from name tags, the header or the disc serial.
- **Sorts for your device.** Ready-made layouts for the Analogue Pocket, Analogue Duo,
  SummerCart64, SD2SNES / FXPAK Pro, Mega Sg, Nt mini Noir, Super Nt, a Switch Atmosphere SD
  card, or plain `Manufacturer / System` folders. **Undo last** puts everything back.
- **Maker tabs.** One tab per maker (All, Nintendo, Sony, Sega, Analogue, Atari, NEC, SNK,
  Commodore, Arcade, Other), each with its game count.
- **Filters and duplicates.** Show or hide games by region and type (games, updates, DLC, hacks,
  homebrew...), and find exact duplicates by MD5.
- **Rename while sorting.** Six name patterns such as `Title [Region]` or
  `[ID] Title [vVersion]`, or keep the original names.
- **Nintendo Switch tools.** Compress and decompress NSP / XCI to NSZ / XCZ (with nsz), verify,
  check NCA integrity and sort originals from modified or corrupted files, view contents in
  NxFileViewer, and sort to a `/Games` folder on an Atmosphere SD card.
- **PlayStation tools.** Read PS3 / PS4 / PS5 / PSP / Vita `.pkg` details, rename packages, send
  PS4 / PS5 packages to a jailbroken PS5 with PS5Upload, build a package from a game folder,
  launch a PS4 / PS5 exploit host, and see the PS4 controllers that are plugged in and their battery.
- **Controller status.** Every connected PS4 and 8BitDo controller at once, each with its own
  connection and battery. All of them on the **All** tab, and each on the tab of its system (PS4 on
  Sony, SN30 on Nintendo, M30 on Sega...).
- **Arcade sorting.** Sort MAME / FBNeo sets by category, working status, clones and non-games,
  using your own catver.ini and DAT.
- **Game covers.** Your own image, one next to the ROM, the icon inside a Switch or PS4 / PS5
  file, or (if you turn it on) box art from libretro-thumbnails.
- **Arcade Neon look**, with a **Settings** menu at the top right.
- **Windows .exe** built by GitHub Actions, with nsz, 7-Zip support, Pillow, pycryptodome and hidapi
  included.

## Supported consoles
Grouped by manufacturer, as in the app's `Manufacturer / System` folders.

| Manufacturer | Consoles |
|---|---|
| Nintendo | NES, Famicom Disk System, Super Nintendo, Game Boy, Game Boy Color, Game Boy Advance, Nintendo 64, 64DD, DS, 3DS, Virtual Boy, GameCube & Wii (one group), Switch, Pokémon Mini |
| Sega | Genesis / Mega Drive, 32X, Master System, Game Gear, SG-1000, Sega CD, Saturn, Dreamcast |
| Sony | PlayStation, PlayStation 2, PlayStation 3, PlayStation 4, PlayStation 5, PSP, PS Vita |
| NEC | TurboGrafx-16 (PC Engine), TurboGrafx-CD |
| Atari | 2600, 5200, 7800, Lynx, Jaguar |
| SNK | Neo Geo, Neo Geo Pocket, Neo Geo Pocket Color |
| Bandai | WonderSwan, WonderSwan Color |
| Commodore | Commodore 64, Amiga |
| Coleco | ColecoVision |
| Mattel | Intellivision |
| GCE | Vectrex |
| Fairchild | Channel F |
| Watara | Supervision |
| Welback | Megaduck |
| Arcade | MAME and FBNeo sets |

The tab bar groups these as **All**, **Nintendo**, **Sony**, **Sega**, **Analogue**, **Atari**,
**NEC**, **SNK**, **Commodore**, **Arcade** and **Other** (Bandai, Coleco, Mattel, GCE,
Fairchild, Watara, Welback, plus unidentified files). **Analogue** isn't a maker: that tab shows
the games Analogue devices can play.

## Supported file formats
### Nintendo

| Console | Extensions |
|---|---|
| NES | `.nes` |
| Famicom Disk System | `.fds` |
| Super Nintendo | `.sfc` `.smc` `.swc` `.fig` `.bs` `.mgd` (see [SNES .mgd files](#snes-mgd-files)) |
| Game Boy / Color / Advance | `.gb` `.gbc` `.gba` |
| Nintendo 64 / 64DD | `.n64` `.z64` `.v64` / `.ndd` |
| DS / 3DS | `.nds` / `.3ds` `.cia` |
| Virtual Boy | `.vb` |
| GameCube & Wii | `.gcm` `.gcz` `.rvz` `.wbfs` `.wad`, plus `.iso` disc images |
| Switch | `.nsp` `.xci`, and the compressed `.nsz` `.xcz` |
| Pokémon Mini | `.min` |

### Sega

| Console | Extensions |
|---|---|
| Genesis / Mega Drive | `.md` `.gen` `.smd` |
| 32X | `.32x` |
| Master System | `.sms` `.scm` `.skr` |
| Game Gear | `.gg` `.gkr` |
| SG-1000 | `.sg` |
| Sega CD, Saturn, Dreamcast | disc images (see generic formats) |

### Sony

| Console | Extensions |
|---|---|
| PlayStation, PlayStation 2 | disc images (see generic formats) |
| PSP | `.pbp` `.cso`, `.iso` |
| PS3, PS4, PS5, PSP, PS Vita | `.pkg`, told apart by the package header (see [PlayStation packages](#playstation-packages)) |

### NEC, Atari, SNK, Bandai, Commodore and others

| Console | Extensions |
|---|---|
| TurboGrafx-16 | `.pce` `.sgx` |
| TurboGrafx-CD | disc images (`.cue` / `.bin`, `.chd`) |
| Atari 2600 / 5200 / 7800 | `.a26` / `.a52` / `.a78` |
| Atari Lynx | `.lnx` |
| Atari Jaguar | `.j64` `.jag` |
| Neo Geo | arcade-style `.zip` sets, found by folder name |
| Neo Geo Pocket / Color | `.ngp` / `.ngc` |
| WonderSwan / Color | `.ws` / `.wsc` |
| Commodore 64 | `.d64` `.t64` `.prg` |
| Amiga | `.adf` |
| ColecoVision | `.col` `.ce0` `.ce1` `.cf0` |
| Intellivision | `.int` `.intv` |
| Vectrex | `.vec` |
| Channel F | `.chf` |
| Megaduck | `.md1` `.md2` |
| Watara Supervision | `.sv` |

### Generic formats
These don't name a console on their own. The app works out the console from
the file header, from tags in the file name, or from the folder name.
- Archives: `.zip` `.7z` `.rar`. The app also looks at the ROM inside a `.zip`, and can extract
  archives while organizing.
- Disc images: `.iso` `.bin` `.cue` `.chd` `.img` `.gdi` `.cdi`. Multi-file discs (`.cue` +
  `.bin` tracks, `.gdi`) stay together.
- Other: `.rom` `.dsk`.
- Arcade: MAME and FBNeo `.zip` sets (see [Arcade](#arcade-mame--fbneo)).

### SNES .mgd files
`.mgd` files are Multi Game Doctor 2 dumps. They have no copier header, and HiROM games in them
are stored interleaved (the two halves of each 64 KB bank swapped). Emulators undo that, but flash
carts and FPGA consoles don't. So when you copy or move SNES games to a device card (SD2SNES /
FXPAK Pro, Super Nt, SC64, Pocket):
- an interleaved game (any extension) is written as a plain `.sfc`, without a copier header;
- a plain (LoROM) `.mgd` is renamed to `.sfc`;
- the confirmation says how many files that is, and Undo after a move rebuilds the original files
  byte for byte.

The Generic profile keeps `.mgd` files as they are. An interleaved file of a size that can't be
converted gets a warning in the Status column.

### Identified from the header
Whatever the extension: Game Boy / Color / Advance, DS, 3DS,
N64, NES, FDS, SNES, Genesis, Master System, Game Gear, Lynx, Atari 7800, Neo Geo Pocket,
PlayStation 1 / 2 / PSP discs, Saturn, Sega CD, Dreamcast and GameCube / Wii discs, CHD images,
Switch NSP (PFS0) / XCI, and PlayStation packages.

## Download (Windows)
1. Open the [**Releases**](https://github.com/EKADDICt/roms-manager/releases) page and download
   `NeonRomManager-v<version>-win-x64.zip` from the latest release (v0.6.5 at the time of writing).
2. Extract the whole zip.
3. Run `NeonRomManager.exe` from the extracted folder. Keep the `_internal` folder next to it: the
   app is a folder build, not a single file.

For an untested build of the latest code, open **Actions > Build Windows .exe**, pick the latest
successful run and download the **NeonRomManager-windows** artifact.

**Publishing a release:** add `.github/release-notes/v<version>.md` and bump the version (see
[Building the .exe yourself](#building-the-exe-yourself)). Then open **Actions > Build Windows
.exe > Run workflow**, pick `main` and type the version, for example `0.3`. Pushing a `v0.3` tag
does the same. The run creates the tag and publishes the zip and `SHA256SUMS.txt`; v0.x
releases are marked pre-release. The build needs no Python, and it already includes nsz, py7zr,
Pillow and pycryptodome. Because the .exe is not code-signed, Windows SmartScreen may warn the
first time (click More info > Run anyway). See
[Antivirus warnings](#antivirus-warnings-and-checksums).

## Android (APK)
The Android app sorts games on the phone, tablet or handheld itself, including on its SD card. It
needs **Android 11 or newer, 64-bit**.

1. Open **Actions > Build Android .apk**, pick the latest successful run and download the
   **NeonRomManager-android** artifact (a zip), or take the `.apk` from a release that has one.
2. Open the `.apk` on the device and allow installing from that source.
3. Start the app, choose your ROMs folder and turn on **All files access** when it asks. Sorting
   can't work without it: Android otherwise hides ROM files from apps.

| Works on Android | Only in the Windows app |
|---|---|
| Scan and identify, tabs, search, filters, duplicates | NSZ / XCZ compression, decompression and verify |
| Organize for every device profile, SD card check, rename, saves, **Undo last** | `.7z` and `.rar` archives (`.zip` works) |
| Arcade sorting with catver.ini and a DAT | NxFileViewer |
| `.pkg` details and renaming | Send to PS5, PS4 / PS5 exploit host |
| Covers (local, in the file, online), Switch NCA integrity check, CSV export (to `Download`) | PS4 and 8BitDo controller status, picking a cover from a search list |

It is the same program: `android/` holds a phone interface (a web page inside the app) that drives
`rom_organizer.py` through `headless_tk.py`, a stand-in for Tkinter that draws nothing. A fix or a
new device profile in `rom_organizer.py` reaches both apps.

**Building it:** `cd android && gradle assembleRelease`, with JDK 17, the Android SDK, Gradle 8.14
and Python 3.13. GitHub Actions does this for every pull request and runs a sort, copy, move and
undo on an Android 14 emulator.

**Signing the APK:** Android only installs an update that is signed with the same key as the
installed copy. Without your own key, every build gets a different throwaway one, so uninstall the
old version first (your games stay; the app's settings, saved covers and undo history go). To
fix that, make a key once and keep it safe:

```
keytool -genkeypair -keystore release.jks -alias neon -keyalg RSA -keysize 4096 -validity 10000
```

Then add three repository secrets (**Settings > Secrets and variables > Actions**):
`ANDROID_KEYSTORE_BASE64` (the file, base64-encoded), `ANDROID_KEYSTORE_PASSWORD` and
`ANDROID_KEY_ALIAS` (`neon`).

**Adding it to a release:** after publishing with **Build Windows .exe**, run **Build Android
.apk** with the same version.

## Run from source
```
python rom_organizer.py
```
- Needs Python 3.8 or newer with Tkinter (included in the python.org installers). The .exe is built with 3.12.
- Optional extras:
  - `pip install nsz` for the Switch tools and Switch icons (it also installs pycryptodome).
  - `pip install pillow` for JPG covers and cover resizing (PNG and GIF covers work without it).
  - `pip install hidapi` for the controller status (PS4 controller on the Sony tab, 8BitDo controllers on the tab of their system).
  - `pip install py7zr`, or a 7-Zip install, for `.7z`. `.rar` needs 7-Zip or unrar.

---

## What it does
**Scan and identify.** Point it at a folder, with or without subfolders, and press **Scan**. It
works out the console for each file in this order of trust:
1. the file's header (magic bytes), including the ROM inside a `.zip`;
2. the file extension;
3. release-name tags such as `(GBA)`, `[SNES]` or `Title_USA_GBA-GROUP`;
4. the name of the parent folder.

Multi-file discs (`.cue` + `.bin` tracks, `.gdi`) stay together. **Assign system...** fixes
anything left Unknown. The region is found in this order:

1. the name tags: `(USA)`, `(Europe)`, `(USA, Europe)`, GoodTools `(UE)` / `(JUE)`, TOSEC `(US)` /
   `(EU)` / `(JP)`, `[USA]`, scene tags, `(PAL)` / `(NTSC-J)`, `(Region Free)`, a Sony serial
   (`SLUS-00594`, `ULES-00151`, `BLUS30001`, `PCSE00001`) or a PlayStation content ID;
2. the file itself (when "Identify by file contents" is on): the game code of GBA, DS, 3DS, N64,
   GameCube and Wii games, the SNES destination code, the Mega Drive / Sega CD region field,
   the Saturn and Dreamcast area symbols, the serial in a PS1 / PS2 `SYSTEM.CNF`, a PSP
   `UMD_DATA.BIN` or an `EBOOT.PBP`, and the content ID of a `.pkg`;
3. the console: games of region-free consoles (Switch, Game Boy / Color / Advance, DS, PSP,
   PS Vita, PS3, Game Gear, Lynx, Neo Geo Pocket...) show as **World**; Famicom Disk System,
   WonderSwan and 64DD games show as Japan.

A game sold in three or more regions, or tagged region-free, also shows as World. Export CSV has
a "Region from" column that says which of these gave the region.

**Organize** moves or copies the listed games into a tidy layout for the selected device:

| Device profile | Where ROMs go |
|---|---|
| Analogue Pocket (SD card) | `Assets/<platform>/common`, matched to the openFPGA cores on the card; warns about missing cores, BIOS files and unsupported extensions |
| Analogue Duo - jailbreak | `Assets/pce/common`; each CD game in its own folder |
| SummerCart64 | stock SD card layout (`N64`, `NES`, `snes_rom`, `GBC`, `smsPlus64` ...), optional one folder per game with a `saves` folder; N64 byte-order / size checks |
| SD2SNES / FXPAK Pro | one SNES folder in the card root; saves and MSU-1 files next to a ROM move with it |
| Mega Sg / Nt mini Noir v2 / Super Nt - jailbreak | the system folders already on your card; big folders are split to stay under the firmware's file limit |
| Nintendo Switch - Atmosphere | NSP / NSZ / XCI / XCZ in `/Games` (or a games folder already on the card, such as `/NSP`), ready for DBI, Tinfoil or Goldleaf to install; `/atmosphere`, `/bootloader`, `/switch`, `/emuMMC` and `/Nintendo` are never scanned or touched; warns about files over 4 GB on a FAT32 card |
| Generic folders | `Manufacturer / System / ...` anywhere, for a master archive |

Other options:
- **Subfolders:** none, A-Z (or A-Z only when a folder is large), A-Z letter groups, by region,
  region then A-Z, or by release type (Official / Hacks / Homebrew / Betas / Demos / Unlicensed).
- **Library:** move or copy, or organize an existing library in place.
- **Archives:** extract `.zip` / `.7z` / `.rar` while organizing, and optionally delete the archive.
- **Rename files:** keep the original names, or rename while sorting with one of six patterns:
  `Title [Region]`, `[Region] Title`, `Title [Region] [ID] [vVersion]`, `Title [ID] [vVersion]`,
  `[ID] Title [vVersion]` or `[ID] [Region] Title [vVersion]`. A part a file doesn't have is
  left out (the ID is the Switch title ID or the PlayStation package ID). Two files that would
  get the same name are numbered ` (2)`. Multi-file discs and arcade sets are never renamed.
- **Duplicates:** **Find duplicates** compares MD5 hashes; exact duplicates can be kept, skipped
  or moved to `_Duplicates`.
- **Saves:** save files follow moved ROMs on the Pocket, SC64 and SD2SNES.
- **Check SD card** checks the card against the selected device.
- **Undo last** reverses the last organize, and **Stop** interrupts any long task.
- **Export CSV** writes the listed games with their system, region, size, identification and
  package details.

**Maker tabs.** Tabs across the top split the list by maker: **All**, **Nintendo**, **Sony**,
**Sega**, **Analogue**, **Atari**, **NEC**, **SNK**, **Commodore**, **Arcade** and **Other**
(Bandai, Coleco, Mattel, Vectrex and the rest, plus unidentified files). **Analogue** lists the
games that Analogue devices can play: Pocket, Duo, Super Nt, Mega Sg and Nt mini Noir. Each tab
shows its game count; tabs with no games are greyed out. The sidebar, search, filters, covers
and the Switch buttons work inside the current tab, and the app reopens on the tab you used last.
**Organize and Export CSV use the current tab only.** Use **All** to organize everything at once.

**Systems sidebar.** Clicking an entry on the left (**All ROMs**, a maker or a system) lists its
games and also selects all of them, so Organize and the other actions work on exactly that set.
Click a game afterwards to narrow the selection, and click the sidebar entry again to select all
of its games again. When the app refreshes the list by itself (after a scan or **Assign system**),
it leaves your selection alone.

**Look and Settings.** The app uses one theme, **Arcade Neon**: a near-black cabinet with
neon magenta and cyan, inspired by arcade machines (original colours, no logos). **Settings** at
the top right holds: Look up covers online, Open covers folder, Open keys folder, Switch NSZ
settings..., Switch NCA integrity check..., PS5Upload (send to PS5)..., PS4 / PS5 exploit host
(jailbreak)..., Download PS4 / PS5 exploit host, and About.
Colours live in `THEMES` in `rom_organizer.py`, and `tests/test_themes.py` checks that text stays
readable.

**Filters.** The **Show: Region / Type** menus above the list hide or show games right away.
- **Region:** USA, Europe, Japan, World, Asia, Korea, Brazil, Other, Unknown. A
  "USA, Europe" game stays visible while either of those is on.
- **Type:** Games, Updates, DLC, Demos, Betas & Prototypes, Hacks & Translations, Homebrew,
  Unlicensed, Apps & other. The type comes from name tags, the PlayStation package type, and the
  Switch title ID or `[UPD]` / `[DLC]` tags.

The filters combine with the search box and the systems sidebar, the sidebar counts follow them,
and your choice is saved. **Organize and Export CSV only use the listed games.** Hidden games are
left where they are, and the Organize confirmation says how many are hidden.

---

## Nintendo Switch
The NSP/XCI tools below (the **Compress NSP/XCI**, **Switch NSZ...** and **Check NCAs...**
buttons, and the **Switch: ...** right-click entries) show only on the **Nintendo** tab.
The same windows stay in the Settings menu (top right) on every tab.

**Compress / decompress / verify / info (via nsz).**
- **Compress NSP/XCI** (above the list) compresses in one click with your saved settings. The
  first time, it opens the settings.
- **Switch NSZ...** has every action and option, and right-clicking a file shows the same
  actions. These work on the selected Switch files, or on every listed Switch file when nothing
  is selected.
- **Compression options** (all remembered):
  - Level 1-22, with Fast 3 / Balanced 12 / Default 18 / Max 22 buttons.
  - Mode: Auto (solid NSZ, block XCZ), Solid, or Block, with a block size from 16 KB to 4 GB.
  - Threads, long-distance mode (`-L`), and keep everything (`-K`, bit-identical).
- **Other options:** output folder, verify after compressing (on by default), overwrite, and
  delete originals after success (off; asks first).
- Progress is shown per file. **Stop** kills nsz and removes the half-written file. Errors are
  listed at the end with a hint.
- nsz runs as a separate program, so the app works without it. From source, it uses `nsz` on
  PATH or the installed package; you can also pick an `nsz.exe`. The Windows build runs its own
  bundled copy (`NeonRomManager.exe --run-nsz ...`).

**Keys.** Use your own `prod.keys` / `keys.txt`, dumped from your own console (for example with
Lockpick_RCM). Pick the file in **Switch NSZ...**, or leave it in `~/.switch/` or
`~/.config/nsz/`. Info works without keys; compress, decompress, verify and Switch icons need them.

**Check NCA integrity and sort (originals vs modified / corrupted).** Click **Check NCAs...**
(under the Switch buttons), right-click a file and choose **Switch: check NCA integrity / sort...**,
or use **Settings > Switch NCA integrity check...**. It works on the selected Switch files, or on
every listed one, with your `prod.keys`. For every NCA inside an NSP / XCI it checks:
- the NCA header signature against Nintendo's public key (the check the console and hactool do);
- the hash of each section header against the signed header;
- the Meta NCA: its hash table against the signed master hash, then the CNMT inside it, which
  lists the SHA-256 and size of every other NCA of the game; each NCA is hashed and compared;
- XCI: the secure partition's own hash of each entry.

Each file gets one result:
- **Original**: every signature and hash checks out, nothing is missing or extra.
- **Modified**: an NCA header doesn't match Nintendo's signature (edited: title rights removed,
  key generation lowered, re-keyed... or damaged in the header), or an NCA that no CNMT lists.
- **Corrupted**: a hash or size doesn't match, an NCA listed in the CNMT is missing, the file is
  cut short, or a header can't be decrypted.
- **Not fully checked**: missing keys (for example a newer `master_key_XX`), or NSZ / XCZ, whose
  compressed NCZ content can't be hashed (headers and the CNMT are still checked; use **Verify**
  in **Switch NSZ...** for the content).

Turn on **Sort after checking** to move (or copy) the files into `Original` and
`Modified or corrupted` folders, next to each file or inside a folder you choose. Files that
weren't fully checked stay where they are, and **Undo last** puts moved files back. A report
window lists every file with its reasons.

What it can't tell you: tickets (`.tik`), certificates and other non-NCA files aren't checked;
"modified" vs "corrupted" is a best guess (a damaged header also fails the signature); and a file
that passes is only proven to hold Nintendo's original NCAs - it can still be, for example, an NSP
rebuilt from a cartridge dump or carry a different ticket. NCA2 (very early) files only get the
signature and hash checks, not the section header check.

**View contents (NxFileViewer).** Right-click a file and choose **Switch: view contents** to open
it in [NxFileViewer](https://github.com/Myster-Tee/NxFileViewer), a separate Windows app you
download yourself (it needs the .NET 8 Desktop Runtime).
- The app looks for it on PATH, next to the app (also in `NxFileViewer\` or `tools\` beside
  it), and in `%LOCALAPPDATA%` / `Program Files`. Otherwise it asks you to locate it once.
- On macOS / Linux it is started through `wine` (untested).
- At most 8 windows are opened per click.

## Arcade (MAME / FBNeo)
Arcade zips (found in folders named `arcade`, `mame`, `fbneo`...) can be sorted with
**Generic folders**. An **Arcade** row appears under the options when the list has arcade sets.
It reads two files you choose (they are not bundled):
- **catver.ini** (or progettosnaps' `category.ini`): each game's category.
- **A MAME or FBNeo DAT**: a Logiqx XML DAT, a ClrMamePro DAT, or MAME's own `mame -listxml`
  output. It gives the working status, parent / clone links, BIOS and devices. Big files are
  read once and cached in `~/.rom_organizer_arcade.json`.

Each option is a toggle (defaults in brackets):
- **Not-working games apart** [on]: sets the DAT marks `preliminary`, or with unemulated
  protection, go to `_Not working`. `imperfect` counts as working, as in MAME. Sets the DAT
  doesn't list stay with the games.
- **Category** [Main category]: `Fighter`, `Shooter`, `Maze`... or `Fighter/Versus` with
  subcategories. "Mature" marks are dropped. Sets catver.ini doesn't list go to `_Uncategorized`.
- **Clones in a Clones subfolder** [on]: a clone goes to `<its parent's category>/Clones`.
  A clone whose parent isn't in the list stays with the games.
- **BIOS, devices, mahjong, gambling, quiz, mechanical in _Non-games** [on]:
  `_Non-games/BIOS`, `/Devices`, `/Mahjong`, `/Gambling`, `/Quiz`, `/Mechanical`.

Example: `Arcade/Fighter/sf2.zip`, `Arcade/Fighter/Clones/sf2ce.zip`,
`Arcade/_Not working/Platform/x.zip`, `Arcade/_Non-games/BIOS/neogeo.zip`.

Arcade zips are **never renamed or extracted**, whatever the rename and extract options say:
the emulator finds a game by its zip name. **MAME and FBNeo only look in their ROM folders**, so
add the new folders to MAME's `rompath`, and keep BIOS and parent zips where split or merged sets
can find them (non-merged sets are the easiest to sort).

---

## PlayStation packages
PS4, PS5, PS3, PSP and PS Vita `.pkg` files are identified by their header (`\x7FCNT`,
`\x7FFIH`, `\x7FPKG`), not by their extension. Only the parts stored in the clear are read;
nothing is decrypted.
- **What is read:**
  - content ID, title ID, type (Game / Update / DLC / App) and region;
  - title and version, where PARAM.SFO / param.json is unencrypted (PS4 / PS5);
  - PS3 / Vita packages show their ID and type only.
- **Release-type folders:** with Generic folders, **System / Release type** sorts packages into
  Games / Updates / DLC / Apps.
- **Optional renaming:** **Rename PlayStation .pkg files** names them
  `Title [CUSA01234] [Update] [v01.05].pkg`. Undo restores the old names.

## Send to PS5 (PS5Upload)
The **Sony** tab has the PS5 tools. Its **Send to PS5...** button (also in the right-click menu
and in Settings) hands the selected PS4 / PS5 packages, or every listed one, to [PS5Upload](https://github.com/phantomptr/ps5upload) by
phantomptr, which installs them on a jailbroken PS5.
- **What you need:** the PS5Upload app open on this computer, and the PS5 connected in its
  **Connection** page (helper sent, ELF loader on port 9021). Installing fake packages also
  needs kstuff on the PS5. Allow PS5Upload through the firewall: the PS5 fetches each package
  from this computer (port 19113).
- **How it works:** Neon Rom Manager adds one item per package to PS5Upload's own queue through
  its local API (`http://127.0.0.1:19113`, `POST /api/queue`, kind `install`, source
  `host_file`). PS5Upload streams and installs them one at a time; follow them in PS5Upload or
  with **Show queue**.
- **Only PS4 / PS5 `.pkg` files** are sent. PS3, PSP and Vita packages are skipped.
- **Open PS5Upload** starts the app (it is looked for on PATH, next to this app, and in
  `%LOCALAPPDATA%\PS5Upload`), or offers its download page. **Check** says whether it is running
  and fills in the PS5's address when PS5Upload has a default console.
- **Make a package from a game folder.** The same window can have PS5Upload's Workshop turn a
  decrypted game folder (the one with `eboot.bin` and `sce_sys`) into an installable fake
  package (`POST /api/fpkg/build`), then optionally queue its install on the PS5.
  **Compression** defaults to **Balanced**, PS5Upload's own default and the level its FAQ
  recommends: almost as small as **Smallest** and several times faster to make. **Fast** is a
  bit larger. The level only trades build time for size. **Stored** skips compression: try it
  if a compressed package installs but won't start. The package is built by PS5Upload on this
  computer and saved in **Save into** (or PS5Upload's own output folder).
- The PS5 address, engine address, app path and package options are saved in the settings file.

## PS4 / PS5 exploit host
The **Sony** tab also has an **Exploit Host...** button (also in the right-click menu and in
Settings). It starts `ps-exploit-host-full.exe` from
[soniciso1/poopicker](https://github.com/soniciso1/poopicker), a separate Windows app you
download yourself. It runs an offline DNS and web server on this computer that serves the PS4 /
PS5 jailbreak pages to the console's browser.
- **Download PS5 exploit host** (a link on the Sony tab, also in the right-click menu, Settings
  and the Exploit Host window) opens that project's latest release page.
- The app looks for the exe next to itself, in an `ExploitHost` folder, in your user folder and
  on PATH, or you pick it once.
- The window lets you set this computer's IP address, the guide site (**List sites** asks the
  exe which ones it has), whether firmware and game updates are allowed (both blocked by
  default, so an update can't remove the jailbreak), and extra command-line options.
- The exploit host needs administrator rights (ports 53, 80 and 443). Set the console's DNS to
  this computer's address.
- Neon Rom Manager only launches it with its documented options. None of its code is copied or
  bundled.

## PS4 controller status
The Sony tab shows whether a PS4 controller (DualShock 4, first or second model, or Sony's USB
wireless adapter) is connected to this computer, and its battery, for example
`PS4 controller: USB, 70% charging`.
- **USB and Bluetooth.** Over Bluetooth the controller must already be paired in Windows.
- **Battery** is shown in steps of 10%, as the controller reports it, with "charging" or "full"
  while the cable is plugged in.
- **Several at once:** each one is listed, numbered `#1`, `#2`... A paired controller that is also
  on its USB cable counts once. The **All** tab lists them next to the 8BitDo ones.
- **Refresh.** It is checked when you open the Sony tab and every 10 seconds while it stays open.
  Click the text to check right away.
- **"in use by another program"** means another app (DS4Windows, Steam, a game) has the
  controller open exclusively, so the battery can't be read.
- It reads the controller's own status report through [hidapi](https://github.com/trezor/cython-hidapi)
  and only reads: it never sends anything that changes the controller.

## 8BitDo controller status
Each 8BitDo controller shows on the tab of the system it is styled on, for example
`8BitDo SN30 Pro: Bluetooth, 81%`. The **All** tab shows any of them. It works like the PS4
controller status: checked when you open the tab and every 10 seconds, click the text to check
right away. It never changes a controller's settings.

| Tab | Controllers |
|---|---|
| Nintendo | N30, F30, SN30, SF30 and their Pro versions, SN30 Pro+, N30 Pro 2, 64, GC, the NES / SNES / N64 / GameCube mod kits, and the Switch / PC pads: Pro 2, Pro 3, Ultimate (all non-Xbox versions), Lite, Lite 2, Lite SE, Micro, Zero, Zero 2, FlipPad |
| Sega | M30 (including the Xbox version), Mega Drive and Saturn mod kits |
| Sony | PlayStation mod kit (P30) |
| NEC | PCE / TG16 |
| SNK | NEOGEO |
| Arcade | Arcade Stick, Arcade Controller, F30 / N30 Arcade |
| Other | Xbox versions of the Ultimate, Pro 2 and Lite SE, and any 8BitDo pad newer than this list |

8BitDo makes no Atari or Commodore controller, so those tabs show none.

- **Battery** is shown for these models only: SN30 Pro, SF30 Pro, Pro 2 and Pro 3 in D-input mode,
  Ultimate 2 and Ultimate 3C+ in D-input / Bluetooth mode, and Ultimate 3 for Xbox in Bluetooth
  mode. "needs newer controller firmware" means the pad's firmware doesn't send it yet (update it
  with 8BitDo's software). The other models show "battery not reported".
- **Battery of the original SN30 / SF30** (and any other 8BitDo pad) in **Switch mode over
  Bluetooth**: turn it on with **Start + Y** and pair it. It shows in steps of 25%, for example
  `8BitDo controller: Bluetooth, about 75%`: in that mode the pad speaks the Switch Pro Controller's
  protocol, which has five levels. "battery empty or not reported" means the pad sent a blank level.
  To get it, the app sends the pad a status request at each check. If that gives no level, it turns on
  the pad's full reports for a moment, as games do, then puts it back, at most once a minute and
  never while a game already uses them. No setting is saved in the pad.
- **In the other Bluetooth modes** the app shows what Windows knows: the percentage from Windows'
  Bluetooth settings, or in X-input mode `battery low / medium / full` when it is the only X-input
  controller connected. If Windows has nothing, the SN30 shows "battery only in Switch mode".
- **The 2.4G SN30 / SF30 can't show its battery:** its receiver plugs into the console, not a
  computer. Its light blinks red when the battery is low, blinks green while charging and stops
  blinking when full.
- **USB** also means a 2.4G receiver. A receiver left plugged in can show as connected while its
  controller is off.
- **Several at once:** each one is listed with its own connection and battery. Identical models are
  numbered: `8BitDo SN30 Pro #1`, `8BitDo SN30 Pro #2`.
- **Modes.** D-input mode (usually **B + Start**, or the mode switch) works best and is the only one
  that gives the SN30 Pro's exact battery. In the other modes the controller poses as another brand's:

  | Mode | Bluetooth (Windows) | USB |
  |---|---|---|
  | D-input | model and battery | model and battery |
  | X-input | model, from the name it was paired with | model only if its USB name says 8BitDo |
  | Switch | "8BitDo controller" and approximate battery, on the Nintendo tab | not recognised |
  | macOS | "8BitDo controller", on the Nintendo tab | shows as a PS4 controller |

  Over Bluetooth it is recognised by its address, which starts with 8BitDo's own prefix (E4:17:D8).
  A pad in Switch mode with another address shows as "Switch controller": it can be an 8BitDo pad or
  a real Switch Pro Controller.
- **Not listed, or under the wrong name?** Click **Copy details** at the right of the controller line
  and paste the text in an issue. It lists the ids and names of the connected game controllers,
  and for Bluetooth ones what the pad and Windows answer about the battery (takes a few seconds),
  without serial numbers or full Bluetooth addresses.
- Keyboards, mice, USB adapters and retro receivers are ignored.

## Game covers
Select a game and its cover appears in the **Cover** panel. The app looks for one in this order:
1. **A cover you set yourself.** Use **Set from file...** (PNG, JPG, GIF, BMP or WebP).
2. **An image next to the ROM** with the same name (`Game (USA).png`), or in a `covers`,
   `boxart`, `Named_Boxarts`, `images` or `media/covers` folder beside it.
3. **The icon inside the file:**
   - PS4 / PS5: the `icon0.png` stored in the clear in the package.
   - Switch NSP / NSZ / XCI / XCZ: the game's own icon and title, read from its Control NCA with
     your `prod.keys`. nsz never compresses that small part, so `.nsz` / `.xcz` need no
     decompression. eShop dumps need their `.tik`.
4. **Online, only if you turn on Settings > Look up covers online** (off by default): box art from
   [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails), the free
   community set that RetroArch uses.
   - Matching is by name. Tags, accents, "The", punctuation and scene-style names are ignored,
     and sequel numbers must match.
   - Images come from raw.githubusercontent.com, or from thumbnails.libretro.com when GitHub
     can't be reached.
   - Each request times out after 8 s. With no internet the panel says "offline".

Cover tools: **Find cover** under the picture, and the rest in the **More** menu beside it
(also in the list's right-click menu).
- **Find cover** looks again for one game.
- **Search cover...** lists the closest libretro names to pick from, or tries a name you type.
- **Set from file...** uses an image of your own.
- **Remove cover** forgets a cover.
- **Covers for the whole list** fetches covers for all listed games, then shows the games still missing
  one, grouped by system.
- The panel always says why a game has no cover.

There is no online source for arcade, Neo Geo, or PS4 / PS5 / Switch box art (only the icons
inside the files), so use local images or **Set from file** for those. **No cover art ships with
the app.**

---

## Settings and files it creates
| Path | What |
|---|---|
| `~/.rom_organizer_config.json` | All settings: folders, device, options, filters, last tab, theme, nsz options, keys path, NxFileViewer path, PS5Upload address and path, exploit host options, online covers on/off |
| `~/.rom_organizer_undo.json` | The last organize, for **Undo last** |
| `~/.rom_organizer_arcade.json` | catver.ini and DAT contents already read, so a big listxml is parsed once |
| `~/.rom_organizer_covers/` | Saved covers (PNG, at most 512 px), `index.json` (where each cover came from, recent misses), `lists/` (libretro name lists, kept 30 days) |

`~` is your user folder (`C:\Users\<you>` on Windows). Delete the covers folder to clear the cache.

## Antivirus warnings and checksums
The .exe is not code-signed, and programs built with PyInstaller are often flagged by antivirus
heuristics (typical names: `Trojan:Win32/Wacatac`, `Win64/...Generic`, `ML.Attribute`). To make
that less likely, the build:
- is a folder instead of a self-extracting single file;
- uses no UPX packing;
- compiles PyInstaller's bootloader in the workflow;
- carries Windows version information;
- uses pinned tool versions (`requirements-build.txt`).

What the app does that a scanner may notice, all on purpose:
- it starts itself again as a hidden child process to run the bundled nsz (`--run-nsz`), and
  stops those processes with `taskkill` when you press Stop;
- it starts 7-Zip, NxFileViewer or PS5Upload when you ask, and talks to PS5Upload's local API
  (127.0.0.1:19113) only from **Send to PS5...**;
- it reads your Switch `prod.keys`;
- it downloads covers only when you turn that on.

It never installs anything when run as the .exe.

- **Check the file.** Compare `certutil -hashfile NeonRomManager.exe SHA256` with
  `SHA256SUMS.txt`, which is in the download and on the run's summary page.
- **Report a false positive to Microsoft** at https://www.microsoft.com/en-us/wdsi/filesubmission.
  Choose "Home customer" and "Incorrectly detected as malware", upload the zip or
  `NeonRomManager.exe`, and give the detection name from Windows Security > Protection history.
  Other antivirus vendors have similar forms.
- **The real fix is code signing.** Options:
  - SignPath Foundation: free certificates for open-source projects; the repository must be
    public, and you apply for it.
  - Microsoft's Azure Artifact Signing (formerly Trusted Signing): Basic tier about 10 USD a
    month, with an identity check
    (https://azure.microsoft.com/pricing/details/artifact-signing/).
  - A regular OV / EV certificate from a certificate authority.

## Building the .exe yourself
On Windows, with Python 3.12 and Visual Studio Build Tools installed (needed to compile the
bootloader):
```
set PYINSTALLER_COMPILE_BOOTLOADER=1
python -m pip install --no-binary pyinstaller -r requirements-build.txt
```
Then run the `pyinstaller ... --onedir --noupx ...` command from
`.github/workflows/build-exe.yml`, and check the result:
```
python tests/smoke_exe.py dist/NeonRomManager/NeonRomManager.exe
```
- `assets/icon.ico` and the small window icon are drawn by `tools/make_icon.py`.
- File properties (name, version, description) come from `assets/version_info.txt`; bump the
  version there and `APP_VERSION` in `rom_organizer.py` for a release.

## Tests
```
python tests/test_<name>.py
```
Each test file prints `FAILURES: 0` when everything passes. Tk is stubbed, so the tests run
without a display. They cover SC64, Duo / SD2SNES, the Switch Atmosphere card, subfolders, archive extraction,
manufacturer grouping, Stop, nsz, NxFileViewer, the frozen .exe, PlayStation packages, covers,
Switch icons, the NCA integrity check, filters and PS5Upload (against a stand-in engine), all on synthetic files. CI runs every test file on Windows, builds the
app and runs `tests/smoke_exe.py` on the result.

## Limitations and untested areas
- **GUI.** The interface isn't covered by automated tests; it has been checked by hand under Xvfb.
- **No real console files or keys were used.** nsz is tested with a stand-in program that
  speaks its JSON protocol, plus the real bundled nsz's missing-keys error. PlayStation packages
  and the Switch icon reader and NCA check are tested on synthetic files with made-up keys
  (the NCA check's tests sign headers with their own RSA key, since Nintendo's private key isn't
  public; Nintendo's public modulus is taken from hactool and Atmosphere, which agree). The AES-XTS and key
  derivation are cross-checked against nsz's own code. The PS5 / FIH package rules come from
  public documentation.
- **PS4 controller status.** Not tested with a real controller. The battery and cable bits are
  read where Linux's hid-sony driver reads them, and the tests use made-up USB and Bluetooth
  reports. Bluetooth on Windows is the least certain part.
- **8BitDo controller status.** Not tested with any real controller. USB ids come from SDL, the
  Linux kernel, fwupd, SDL_GameControllerDB and game-devices-udev; they are second-hand, since 8BitDo
  publishes no list. The battery byte follows SDL's 8BitDo driver (`SDL_hidapi_8bitdo.c`). No id was
  found for the Arcade Controller, PCE / TG16, GC, Lite, FlipPad, Ultimate 3C, Ultimate 3E and Lite SE
  for Xbox: those are found only if the name they report matches. Recognising an SN30 in X-input, Switch and
  macOS mode relies on user reports of what Windows shows and on 8BitDo's registered address prefix.
  The Switch-mode battery follows SDL's and Linux's Switch drivers; whether the original SN30 fills
  that level in is not confirmed (a level that never changes would mean it doesn't). Reading it from
  full reports is reported to work with an 8BitDo Lite 2 on Windows 11
  ([switch-controller-battery-windows](https://github.com/gustavosousa2208/switch-controller-battery-windows)).
  Whether Windows gets a level from an SN30 in X-input mode is not confirmed either.
  The tests use made-up reports and device lists, also for several controllers at once.
- **PS5Upload.** Tested against a stand-in for its engine API (version 13.1.x routes), not a
  real PS5Upload or PS5. Its API has no version in the URL and may change between releases.
- **Online covers.** Fetching a real libretro-thumbnails cover was checked once, by hand. These
  libretro system folders weren't confirmed with a real download: Intellivision, Game Gear, GBC,
  TurboGrafx-CD, Amiga, Pokemon Mini, Supervision. The GitHub name list is read without an
  account (60 requests an hour).
- **Device layouts.**
  - The SC64 folder names `N64`, `NES`, `ChannelF` and `64DD` are this app's choice; `GBC`,
    `snes_rom` and `smsPlus64` are the stock names.
  - The stock SD2SNES save location is unverified, so only saves next to the ROM are moved.
  - Interleaved `.mgd` detection and conversion follow uCON64 (a valid header in the LoROM spot
    with a HiROM map byte; its 24 Mbit and Extended HiROM block orders) and were tested on
    synthetic files, not real Multi Game Doctor dumps.
  - Atmosphere has no standard games folder; `/Games` is this app's choice. The card's file
    system (for the FAT32 4 GB warning) is read on Windows and Linux only.
- **Arcade sorting.** Tested on small hand-written catver.ini, listxml, Logiqx and ClrMamePro
  samples, not on a full MAME or FBNeo release. The non-game folders follow current catver.ini
  category names; older or other category files may name them differently.
- **Other.**
  - PC Engine CD detection reads the first 4 files a `.cue` lists.
  - `.rar` extraction is untested.
  - The 64DD IPL installer and metadata packs are not handled.
  - Personalised Switch tickets can't be used for icons.

## Legal
This tool ships **no keys, no games, no firmware and no cover art**. It never decrypts anything
without keys: it uses only the keys you provide from your own console. PlayStation packages are
read only where they are unencrypted. Switch files are decrypted with your keys, in memory, only
to read the game's icon and title (only the icon is saved) and to check NCA integrity (nothing
is saved). Use it with games you own.

## Credits and licenses
- [nsz](https://github.com/nicoboss/nsz) by nicoboss and contributors (MIT license).
  - From source, it is run as a separate program.
  - The Windows build bundles it unmodified.
- [NxFileViewer](https://github.com/Myster-Tee/NxFileViewer) by Myster-Tee (GPL-3.0).
  - It is a separate program that you download yourself.
  - This app only launches it and never bundles or modifies it.
- [PS5Upload](https://github.com/phantomptr/ps5upload) by phantomptr (GPL-3.0).
  - It is a separate program that you download yourself.
  - This app only launches it and calls its local API; none of its code is copied or bundled.
- [poopicker / PS4 / PS5 exploit host](https://github.com/soniciso1/poopicker) by soniciso1
  (no license given).
  - It is a separate program that you download yourself.
  - This app only launches it and never bundles or modifies it.
- Box art: [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails),
  downloaded on demand when you turn it on, and never redistributed.
- The Windows build also bundles [py7zr](https://github.com/miurahr/py7zr) (LGPL-2.1+),
  [Pillow](https://python-pillow.org/) (MIT-CMU), [pycryptodome](https://www.pycryptodome.org/)
  (BSD-2-Clause / Unlicense / MIT), [hidapi](https://github.com/trezor/cython-hidapi) (used under
  its BSD license option) and Python itself (PSF license), all unmodified.
- This repository has no license file yet. Until one is added, all rights are reserved by the
  author.
