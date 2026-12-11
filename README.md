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
- Options: output folder (empty = next to each file), level 1-22 (default 18), block mode,
  verify after compressing (on), overwrite, delete originals after success (off, asks first).
- Progress per file in the status bar; Stop kills nsz and removes the half-written file.
  Errors (missing keys, failed verification...) are listed with a hint at the end.
- .nsz / .xcz are now recognised as Nintendo Switch when scanning; NSP/XCI/NSZ/XCZ are also
  identified from their PFS0 / HEAD headers.
- nsz runs as a separate program (`--machine-readable` JSON lines), not imported, so the app
  still works without it. It finds `nsz` on PATH, in this Python's Scripts folder, or the
  installed Python package; you can also pick `nsz.exe` from nsz's GitHub releases.

## Tests
`python tests/test_<name>.py` — synthetic cards/libraries, each prints FAILURES: 0 when fine
(sc64, duo_sd2snes, subs, extract, maker, stop, nsz). Tk is stubbed, so they run headless.

## Known gaps
- GUI not exercised in automated tests. nsz is tested with a stand-in program that speaks its
  JSON protocol (real Switch files and keys can't be used in tests); real nsz only checks the
  missing-keys error. No Android build (Tkinter); see notes below.
- Folder names N64/NES/ChannelF/64DD (SC64) are my choice; stock names GBC, snes_rom, smsPlus64.
- Stock SD2SNES save location unverified: only saves beside the ROM are moved.
- PC Engine CD detection reads the first 4 files listed by a .cue; otherwise use Assign system.
- 64DD IPL installer and boxart/metadata packs are not handled. .rar extraction untested.
