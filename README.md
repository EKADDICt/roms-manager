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

## Tests
`python tests/test_<name>.py` — synthetic cards/libraries, each prints FAILURES: 0 when fine
(sc64, duo_sd2snes, subs, extract, maker, stop). Tk is stubbed, so they run headless.

## Known gaps
- GUI not exercised in automated tests. No Android build (Tkinter); see notes below.
- Folder names N64/NES/ChannelF/64DD (SC64) are my choice; stock names GBC, snes_rom, smsPlus64.
- Stock SD2SNES save location unverified: only saves beside the ROM are moved.
- PC Engine CD detection reads the first 4 files listed by a .cue; otherwise use Assign system.
- 64DD IPL installer and boxart/metadata packs are not handled. .rar extraction untested.
