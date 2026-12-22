#!/usr/bin/env python3
"""
Neon Rom Manager (formerly ROM Organizer) - a simple desktop app that sorts ROM collections,
with first-class support for Analogue devices.

Requirements: Python 3.8+ (tkinter is included with the standard installers).
Run:          python rom_organizer.py

Analogue support
  * Analogue Pocket: writes to  <SD>/Assets/<platform>/common  (openFPGA layout),
    reads the installed cores on the card to pick platform folders, warns about
    missing cores / BIOS files / unsupported extensions, splits huge folders
    A-Z, and moves matching save files so progress isn't orphaned.
  * SummerCart64 (N64FlashcartMenu): stock-card layout from the SC64 SD Card
    Builder - N64, 64DD, NES, snes_rom, GBC, smsPlus64, Channel F folders,
    optional one-folder-per-game with a saves/ folder, saves follow moved ROMs,
    N64 byte-order / size checks, and emulator / 64DD IPL checks in /menu.
  * Mega Sg / Nt mini Noir v2 / Super Nt jailbreak firmware: ROMs go into the
    system folders already on your card (extract the firmware ZIP first), big
    folders are split to stay under the firmware's per-folder file limit, and
    BIOS files / ROM formats are checked per core.
  * Generic mode: plain System/Region folders for a master archive.

Nintendo Switch
  * NSP/XCI <-> NSZ/XCZ compression, verify and info through nsz
    (github.com/nicoboss/nsz, `pip install nsz`), with your own prod.keys.

Console identification (in order of trust)
  * File format: header / magic-byte sniffing (GB, GBC, GBA, NDS, 3DS, N64, NES,
    FDS, SNES, Genesis, SMS, Game Gear, Lynx, 7800, NGP ... plus PS1/PS2/PSP,
    Saturn, Sega CD, Dreamcast and GameCube/Wii discs, CHD GD-ROMs, and the
    ROM inside a .zip)
  * File extension
  * Release name tags: (GBA), [SNES], Title_USA_GBA-GROUP ...
  * Parent folder name

What it does
  * Scans a folder (and optionally subfolders) for ROMs / disc images
  * Detects the system from the file extension, or from the folder name
    for ambiguous files (.zip, .7z, .iso, .bin, .chd ...)
  * Reads the region from the file name tags: (USA), (Europe), (Japan) ..., then from
    the ROM header / disc serial; games of region-free consoles show as World
  * Finds exact duplicates (MD5) and lets you skip them or set them aside
  * Moves or copies everything into a tidy library:
        System/            System/Region/            System/A-Z/
  * Keeps multi-file discs (.cue + .bin tracks, .gdi) together
  * Remembers your last operation so you can UNDO it
  * Shows a cover for the selected game: your own image, one next to the ROM,
    the icon in a PS4/PS5 .pkg, or (opt-in) box art from libretro-thumbnails,
    saved once on disk so it works offline afterwards
  * Opens Switch files (NSP/NSZ/XCI/XCZ) in NxFileViewer to browse their
    contents (right-click > Switch: view contents). NxFileViewer is a separate
    GPL-3.0 Windows app you download yourself; it is launched, not bundled.
  * Sony tab: sends PS4/PS5 .pkg files to a jailbroken PS5 through PS5Upload
    (github.com/phantomptr/ps5upload, GPL-3.0), via its local API on port
    19113. PS5Upload is a separate app; it is called, not bundled.
  * Sony tab: launches the PS4/PS5 exploit host (ps-exploit-host-full.exe,
    github.com/soniciso1/poopicker) - an offline DNS + HTTP/HTTPS host that
    serves the jailbreak sites to the console. It is a separate app you supply;
    roms-manager only starts it with its documented options, bundling no code.
  * Sony tab: shows every PS4 controller (DualShock 4) plugged in over USB or
    paired over Bluetooth, and its battery %, read through hidapi.
  * The same for 8BitDo controllers, each on the tab of the system it is styled on
    (battery on the Pro and newer Ultimate models that report it, and on any model
    in Switch mode over Bluetooth; connection only otherwise).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import queue
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
import zipfile
import tkinter as tk
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_NAME = "Neon Rom Manager"
APP_VERSION = "0.7.2"  # keep in step with assets/version_info.txt
CONFIG_FILE = Path.home() / ".rom_organizer_config.json"
UNDO_FILE = Path.home() / ".rom_organizer_undo.json"

# --------------------------------------------------------------------------
# Data tables
# --------------------------------------------------------------------------
EXT_TO_SYSTEM = {
    ".nes": "Nintendo NES", ".fds": "Famicom Disk System",
    ".sfc": "Super Nintendo", ".smc": "Super Nintendo", ".swc": "Super Nintendo",
    ".fig": "Super Nintendo", ".bs": "Super Nintendo",
    ".mgd": "Super Nintendo",  # Multi Game Doctor 2: headerless, HiROM games interleaved
    ".gb": "Game Boy", ".gbc": "Game Boy Color", ".gba": "Game Boy Advance",
    ".n64": "Nintendo 64", ".z64": "Nintendo 64", ".v64": "Nintendo 64",
    ".nds": "Nintendo DS", ".3ds": "Nintendo 3DS", ".cia": "Nintendo 3DS",
    ".vb": "Virtual Boy",
    ".gcm": "Nintendo GameCube & Wii", ".gcz": "Nintendo GameCube & Wii",
    ".rvz": "Nintendo GameCube & Wii", ".wbfs": "Nintendo GameCube & Wii",
    ".wad": "Nintendo GameCube & Wii",
    ".nsp": "Nintendo Switch", ".xci": "Nintendo Switch",
    ".nsz": "Nintendo Switch", ".xcz": "Nintendo Switch",  # nsz-compressed NSP / XCI
    ".md": "Sega Genesis", ".gen": "Sega Genesis", ".smd": "Sega Genesis",
    ".32x": "Sega 32X", ".sms": "Sega Master System",
    ".gg": "Sega Game Gear", ".sg": "Sega SG-1000",
    ".pce": "TurboGrafx-16", ".sgx": "TurboGrafx-16",
    ".a26": "Atari 2600", ".a52": "Atari 5200", ".a78": "Atari 7800",
    ".lnx": "Atari Lynx", ".j64": "Atari Jaguar", ".jag": "Atari Jaguar",
    ".ngp": "Neo Geo Pocket", ".ngc": "Neo Geo Pocket Color",
    ".ws": "WonderSwan", ".wsc": "WonderSwan Color",
    ".col": "ColecoVision", ".int": "Intellivision", ".vec": "Vectrex",
    ".min": "Pokemon Mini",
    ".ndd": "Nintendo 64DD", ".chf": "Fairchild Channel F",
    ".pbp": "Sony PSP", ".cso": "Sony PSP",
    ".d64": "Commodore 64", ".t64": "Commodore 64", ".prg": "Commodore 64",
    ".adf": "Commodore Amiga",
    # jailbreak mapper / format extensions
    ".scm": "Sega Master System", ".skr": "Sega Master System",
    ".gkr": "Sega Game Gear",
    ".ce0": "ColecoVision", ".ce1": "ColecoVision", ".cf0": "ColecoVision",
    ".md1": "Megaduck", ".md2": "Megaduck",
    ".sv": "Watara Supervision", ".intv": "Intellivision",
}
# Extensions that don't identify a system on their own.
AMBIGUOUS_EXT = {".zip", ".7z", ".rar", ".iso", ".bin", ".cue", ".chd",
                 ".img", ".gdi", ".cdi", ".rom", ".dsk",
                 ".pkg"}  # PS3 / PS4 / PS5 / Vita / PSP packages: told apart by header

_ALIAS_SOURCES = {
    "Nintendo NES": ["nes", "famicom", "nintendoentertainmentsystem"],
    "Super Nintendo": ["snes", "sfc", "supernes", "superfamicom", "supernintendo"],
    "Game Boy": ["gb", "gameboy"],
    "Game Boy Color": ["gbc", "gameboycolor"],
    "Game Boy Advance": ["gba", "gameboyadvance"],
    "Nintendo 64": ["n64", "nintendo64"],
    "Nintendo 64DD": ["64dd", "n64dd", "nintendo64dd"],
    "Fairchild Channel F": ["channelf", "fairchildchannelf", "chf"],
    "Nintendo DS": ["nds", "nintendods", "ds"],
    "Nintendo 3DS": ["3ds", "nintendo3ds"],
    "Nintendo GameCube & Wii": ["gc", "gamecube", "ngc", "wii", "nintendowii",
                                "nintendogamecube"],
    "Nintendo Switch": ["switch", "nintendoswitch", "nsw"],
    "Sega Genesis": ["genesis", "megadrive", "segagenesis", "segamegadrive", "md"],
    "Sega Master System": ["mastersystem", "sms", "segamastersystem"],
    "Sega Game Gear": ["gamegear", "gg", "segagamegear"],
    "Sega CD": ["segacd", "megacd"],
    "Sega Saturn": ["saturn", "segasaturn"],
    "Sega Dreamcast": ["dreamcast", "dc", "segadreamcast"],
    "Sony PlayStation": ["psx", "ps1", "psone", "playstation", "sonyplaystation"],
    "Sony PlayStation 2": ["ps2", "playstation2", "sonyplaystation2"],
    "Sony PSP": ["psp", "playstationportable", "sonypsp"],
    "Sony PlayStation 3": ["ps3", "playstation3", "sonyplaystation3"],
    "Sony PlayStation 4": ["ps4", "playstation4", "sonyplaystation4", "orbis"],
    "Sony PlayStation 5": ["ps5", "playstation5", "sonyplaystation5", "prospero"],
    "Sony PS Vita": ["psvita", "vita", "psv", "playstationvita", "sonypsvita"],
    "TurboGrafx-16": ["pcengine", "turbografx16", "turbografx", "tg16", "pce"],
    "TurboGrafx-CD": ["pcenginecd", "turbografxcd", "turbografx16cd", "tgcd", "pcecd",
                      "supercdrom2", "cdrom2", "pcenginecdrom2", "tg16cd"],
    "Atari 2600": ["atari2600", "a2600"],
    "Atari 7800": ["atari7800"],
    "Atari Lynx": ["lynx", "atarilynx"],
    "Neo Geo": ["neogeo", "neogeoaes", "neogeomvs"],
    "Neo Geo Pocket": ["ngp", "neogeopocket"],
    "Neo Geo Pocket Color": ["ngpc", "neogeopocketcolor"],
    "WonderSwan": ["wonderswan", "ws"],
    "WonderSwan Color": ["wonderswancolor", "wsc"],
    "Sega SG-1000": ["sg1000", "segasg1000"],
    "ColecoVision": ["coleco", "colecovision"],
    "Intellivision": ["intv", "intellivision"],
    "Atari Jaguar": ["jaguar", "atarijaguar"],
    "Pokemon Mini": ["pokemini", "pokemonmini"],
    "Megaduck": ["megaduck", "duck"],
    "Watara Supervision": ["supervision", "watarasupervision", "sv"],
    "Famicom Disk System": ["fds", "famicomdisksystem"],
    "Arcade": ["arcade", "mame", "fba", "fbneo", "fbalpha"],
    "Commodore 64": ["c64", "commodore64"],
    "Commodore Amiga": ["amiga"],
}
FOLDER_ALIASES = {alias: system for system, names in _ALIAS_SOURCES.items()
                  for alias in names}
ALL_SYSTEMS = sorted(set(EXT_TO_SYSTEM.values()) | set(_ALIAS_SOURCES))

_MAKER_SOURCES = {
    "Nintendo": ["Nintendo NES", "Famicom Disk System", "Super Nintendo", "Game Boy",
                 "Game Boy Color", "Game Boy Advance", "Nintendo 64", "Nintendo 64DD",
                 "Nintendo DS", "Nintendo 3DS", "Virtual Boy", "Nintendo GameCube & Wii",
                 "Nintendo Switch", "Pokemon Mini"],
    "Sega": ["Sega Genesis", "Sega 32X", "Sega Master System", "Sega Game Gear",
             "Sega SG-1000", "Sega CD", "Sega Saturn", "Sega Dreamcast"],
    "Sony": ["Sony PlayStation", "Sony PlayStation 2", "Sony PlayStation 3",
             "Sony PlayStation 4", "Sony PlayStation 5", "Sony PSP", "Sony PS Vita"],
    "NEC": ["TurboGrafx-16", "TurboGrafx-CD"],
    "Atari": ["Atari 2600", "Atari 5200", "Atari 7800", "Atari Lynx", "Atari Jaguar"],
    "SNK": ["Neo Geo", "Neo Geo Pocket", "Neo Geo Pocket Color"],
    "Bandai": ["WonderSwan", "WonderSwan Color"],
    "Coleco": ["ColecoVision"],
    "Mattel": ["Intellivision"],
    "GCE": ["Vectrex"],
    "Fairchild": ["Fairchild Channel F"],
    "Commodore": ["Commodore 64", "Commodore Amiga"],
    "Watara": ["Watara Supervision"],
    "Welback": ["Megaduck"],
    "Arcade": ["Arcade"],
}
MAKER_OF = {system: maker for maker, systems in _MAKER_SOURCES.items() for system in systems}


def maker_of(system: str) -> str:
    """Manufacturer folder for a console ('Super Nintendo' -> 'Nintendo')."""
    if system == "Unknown":
        return "_Unknown"
    return MAKER_OF.get(system, "Other")

REGION_MAP = {
    "usa": "USA", "u": "USA", "us": "USA", "europe": "Europe", "e": "Europe",
    "eur": "Europe", "japan": "Japan", "j": "Japan", "jp": "Japan",
    "jpn": "Japan", "world": "World", "w": "World", "korea": "Korea",
    "brazil": "Brazil", "australia": "Australia", "asia": "Asia",
    "china": "China", "germany": "Germany", "france": "France",
    "spain": "Spain", "italy": "Italy", "netherlands": "Netherlands",
    "sweden": "Sweden", "canada": "Canada", "taiwan": "Taiwan",
    "russia": "Russia", "uk": "UK", "hong kong": "Hong Kong",
    "scandinavia": "Scandinavia",
}

# Device profiles
PROFILE_POCKET = "Analogue Pocket (SD card)"
PROFILE_SC64 = "SummerCart64 (SD card)"
PROFILE_DUO = "Analogue Duo - jailbreak (SD card)"
PROFILE_SD2SNES = "SD2SNES / FXPAK Pro (SD card)"
PROFILE_MEGASG = "Mega Sg - jailbreak (SD card)"
PROFILE_NTMINI = "Nt mini Noir v2 - jailbreak (SD card)"
PROFILE_SUPERNT = "Super Nt - jailbreak (SD card)"
PROFILE_SWITCH = "Nintendo Switch - Atmosphere (SD card)"
PROFILE_GENERIC = "Generic folders"
PROFILES = [PROFILE_POCKET, PROFILE_DUO, PROFILE_SC64, PROFILE_SD2SNES, PROFILE_MEGASG,
            PROFILE_NTMINI, PROFILE_SUPERNT, PROFILE_SWITCH, PROFILE_GENERIC]
DEVICE_NOTES = {
    PROFILE_POCKET: "Choose the SD card root as the library. ROMs go to Assets/<platform>/common, "
                    "where each openFPGA core looks for them.",
    PROFILE_DUO: "Duo jailbreak + SD card. HuCard ROMs (.pce/.sgx) go in Assets/pce/common; each "
                 "CD game gets its own subfolder holding its .cue and .bin files.",
    PROFILE_SD2SNES: "SNES ROMs go in one folder in the card root (not inside /sd2snes). "
                     "Saves and MSU-1 files that sit next to a ROM move with it.",
    PROFILE_SC64: "Put sc64menu.n64 in the card root. ROMs go in folders like N64, NES, snes_rom, "
                  "GBC and smsPlus64 (the stock layout). FAT32 or exFAT.",
    PROFILE_MEGASG: "Jailbreak firmware + FAT32 card. Genesis, Master System/SG-1000, Game Gear "
                    "and ColecoVision. Folders are matched to your card.",
    PROFILE_NTMINI: "Noir v2 jailbreak + FAT32 card. NES/FDS, GB/GBC, Genesis, SMS, Game Gear, "
                    "Coleco, Atari 2600/7800, Intellivision... Folders are matched to your card.",
    PROFILE_SUPERNT: "Jailbreak firmware + FAT32 card. Only SNES ROMs are used; they go in /SNES.",
    PROFILE_SWITCH: "Atmosphere card. NSP/NSZ/XCI/XCZ go in /Games, ready to install with DBI or "
                    "Tinfoil. /atmosphere, /switch and /Nintendo are left alone.",
    PROFILE_GENERIC: "Sort into System folders anywhere - handy for a master archive.",
}

# Pocket platform folder ids, in order of preference. When a card is available
# the first id that matches an installed core wins.
POCKET_PLATFORMS = {
    "Game Boy": ["gb"], "Game Boy Color": ["gbc"], "Game Boy Advance": ["gba"],
    "Nintendo NES": ["nes"], "Super Nintendo": ["snes"],
    "Sega Genesis": ["genesis"], "Sega Master System": ["sms"],
    "Sega Game Gear": ["gg"], "Sega SG-1000": ["sg1000", "sms"],
    "TurboGrafx-16": ["pce"], "Atari Lynx": ["lynx"],
    "Atari 2600": ["a2600", "atari2600"], "Atari 7800": ["a7800"],
    "ColecoVision": ["coleco"], "Intellivision": ["intv"],
    "Neo Geo Pocket": ["ngp", "ngpc"], "Neo Geo Pocket Color": ["ngpc", "ngp"],
    "WonderSwan": ["wonderswan", "ws"],
    "WonderSwan Color": ["wonderswancolor", "wonderswan"],
    "Pokemon Mini": ["poke_mini"], "Watara Supervision": ["supervision"],
}
# BIOS files the Pocket cores need inside Assets/<platform>/common
PLATFORM_BIOS = {
    "gb": ["dmg_bios.bin"], "gbc": ["gbc_bios.bin"], "gba": ["gba_bios.bin"],
    "lynx": ["lynxboot.img"],
}
ARCHIVE_EXT = {".zip", ".7z", ".rar"}
# Extensions that are never ROMs (skipped even when identifying by file contents)
IGNORE_EXT = {".txt", ".nfo", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".ico",
              ".pdf", ".xml", ".json", ".csv", ".ini", ".cfg", ".log", ".md5", ".sha1",
              ".crc", ".sav", ".srm", ".state", ".mp3", ".wav", ".ogg", ".flac", ".mp4",
              ".mkv", ".avi", ".exe", ".dll", ".db", ".html", ".htm", ".lnk", ".url",
              ".py", ".js", ".css", ".7z", ".rar", ".eep", ".sra", ".fla", ".mpk", ".cht"}
SUPPORT_FILES = {"dmg_bios.bin", "gbc_bios.bin", "gba_bios.bin", "lynxboot.img",
                 "sc64menu.n64", "n64flashcartmenu.n64", "menu.bin", "neon64bu.rom",
                 "sodium64.z64", "gb.v64", "gbc.v64", "smsplus64.z64", "press-f.z64",
                 "fds.bin", "grom.bin", "intvexec1.bin", "012.bin",
                 "syscard1.pce", "syscard2.pce", "syscard3.pce"}
# Jailbreak SD layouts. Each system maps to (folder aliases to look for on the card,
# fallback folder name). Real folder names ship inside the firmware ZIP, so the
# planner reuses whatever matching folder already exists on the card.
JB_LAYOUTS = {
    # SummerCart64 stock card (SC64 SD Card Builder): GBC/, snes_rom/ and smsPlus64/
    # match the official card; the menu shows any folder except /menu.
    PROFILE_SC64: {"limit": None, "folders": {
        "Nintendo 64": (["n64", "nintendo64"], "N64"),
        "Nintendo 64DD": (["64dd", "n64dd", "nintendo64dd"], "64DD"),
        "Nintendo NES": (["nes", "famicom", "fc"], "NES"),
        "Super Nintendo": (["snesrom", "snes", "supernintendo", "sfc", "superfamicom"], "snes_rom"),
        "Game Boy": (["gbc", "gameboy", "gb", "gameboycolor"], "GBC"),
        "Game Boy Color": (["gbc", "gameboycolor", "gameboy", "gb"], "GBC"),
        "Sega Master System": (["smsplus64", "mastersystem", "sms"], "smsPlus64"),
        "Sega Game Gear": (["smsplus64", "gamegear", "gg"], "smsPlus64"),
        "Sega SG-1000": (["smsplus64", "sg1000", "sg"], "smsPlus64"),
        "Fairchild Channel F": (["channelf", "fairchildchannelf", "chf"], "ChannelF"),
    }},
    # SD2SNES / FXPAK Pro: any folder in the card root works except /sd2snes (firmware)
    PROFILE_SD2SNES: {"limit": None, "folders": {
        "Super Nintendo": (["snes", "supernintendo", "sfc", "superfamicom", "roms", "games"], "SNES"),
    }},
    PROFILE_SUPERNT: {"limit": 300, "folders": {
        "Super Nintendo": (["snes", "supernintendo", "sfc", "superfamicom"], "SNES"),
    }},
    PROFILE_MEGASG: {"limit": 300, "folders": {
        "Sega Genesis": (["genesis", "megadrive", "segagenesis", "md"], "GENESIS"),
        "Sega Master System": (["mastersystem", "sms", "segamastersystem"], "SMS"),
        "Sega SG-1000": (["sg1000", "sg", "segasg1000", "mastersystem", "sms"], "SMS"),
        "Sega Game Gear": (["gamegear", "gg", "segagamegear"], "GG"),
        "ColecoVision": (["colecovision", "coleco"], "COLECO"),
    }},
    PROFILE_NTMINI: {"limit": 800, "folders": {
        "Nintendo NES": (["nes", "famicom", "fc"], "NES"),
        "Famicom Disk System": (["fds", "famicomdisksystem", "disksystem", "nes", "famicom"], "NES"),
        "Game Boy": (["gb", "gameboy"], "GB"),
        "Game Boy Color": (["gbc", "gameboycolor"], "GBC"),
        "Sega Genesis": (["genesis", "megadrive", "segagenesis", "md"], "GENESIS"),
        "Sega Master System": (["mastersystem", "sms", "segamastersystem"], "SMS"),
        "Sega SG-1000": (["sg1000", "sg", "segasg1000", "mastersystem", "sms"], "SMS"),
        "Sega Game Gear": (["gamegear", "gg", "segagamegear"], "GG"),
        "ColecoVision": (["colecovision", "coleco"], "COLECO"),
        "Atari 2600": (["atari2600", "a2600", "2600"], "A2600"),
        "Atari 7800": (["atari7800", "a7800", "7800"], "A7800"),
        "Intellivision": (["intellivision", "intv"], "INTV"),
        "Watara Supervision": (["supervision", "watarasupervision", "sv"], "SUPERVISION"),
        "Megaduck": (["megaduck", "duck"], "MEGADUCK"),
    }},
    # Nintendo Switch running Atmosphere: installable game files sit in a plain folder in the
    # card root that the installer (DBI, Tinfoil, Goldleaf, Awoo) browses. Never /switch -
    # that is the homebrew (.nro) folder - and never the console's own /Nintendo folder.
    PROFILE_SWITCH: {"limit": None, "folders": {
        "Nintendo Switch": (["games", "nsp", "nsps", "xci", "nsz", "switchgames", "install",
                             "installs"], "Games"),
    }},
}
ANALOGUE_SYSTEMS = (set(POCKET_PLATFORMS) | {"TurboGrafx-16", "TurboGrafx-CD"}
                    | {sys_ for prof in (PROFILE_MEGASG, PROFILE_NTMINI, PROFILE_SUPERNT)
                       for sys_ in JB_LAYOUTS[prof]["folders"]})
# ---- maker tabs ----------------------------------------------------------------
# One tab per maker across the top of the window. "Analogue" is a hardware maker with no
# games of its own: its tab lists the games its devices (Pocket, Duo, Super Nt, Mega Sg,
# Nt mini Noir) can play. Makers without a tab of their own share "Other".
# The Sony tab also carries the PS5Upload tools (Send to PS5, Make a package) for the PS5 and
# PS4 games a PS5 can install. (v0.6 had them on a separate "PS5" tab.)
TAB_ALL, TAB_ANALOGUE, TAB_OTHER = "All", "Analogue", "Other"
TAB_PS5_TOOLS = "Sony"
TAB_SWITCH_TOOLS = "Nintendo"  # the only tab with the NSP/XCI tools (nsz, NxFileViewer, NCA check)


def switch_tools_on(tab):
    """True on the tab that shows the NSP/XCI (Switch) buttons and right-click entries."""
    return tab == TAB_SWITCH_TOOLS


TAB_PS5_SYSTEMS = ("Sony PlayStation 5", "Sony PlayStation 4")
MAKER_TABS = ["Nintendo", "Sony", "Sega", "Atari", "NEC", "SNK", "Commodore", "Arcade"]
TABS = [TAB_ALL, "Nintendo", "Sony", "Sega", TAB_ANALOGUE, "Atari", "NEC", "SNK",
        "Commodore", "Arcade", TAB_OTHER]
TAB_TIPS = {TAB_ALL: "every game", TAB_ANALOGUE: "games Analogue devices can play",
            TAB_OTHER: "Bandai, Coleco, Mattel, Vectrex and other makers, plus unidentified files"}


def tab_of(system: str) -> str:
    """Maker tab a system belongs to ('Super Nintendo' -> 'Nintendo', 'Vectrex' -> 'Other')."""
    mk = maker_of(system)
    return mk if mk in MAKER_TABS else TAB_OTHER


def in_tab(system: str, tab: str) -> bool:
    if tab == TAB_ALL:
        return True
    if tab == TAB_ANALOGUE:
        return system in ANALOGUE_SYSTEMS
    return tab_of(system) == tab


def tab_counts(systems) -> Counter:
    """Games per tab for an iterable of system names (one entry per game)."""
    c = Counter()
    for system in systems:
        c[TAB_ALL] += 1
        c[tab_of(system)] += 1
        if system in ANALOGUE_SYSTEMS:
            c[TAB_ANALOGUE] += 1
    return c


# BIOS files (inside /BIOS on the card) that the Nt mini Noir cores require
NTMINI_BIOS = {
    "Game Boy": ["dmgbios.bin"], "Game Boy Color": ["gbcbios.bin"],
    "Atari 7800": ["7800bios.bin"], "ColecoVision": ["colbios.bin"],
    "Intellivision": ["grom.bin", "intvexec1.bin"], "Famicom Disk System": ["fds.bin"],
}
# Folders in the root of a Switch (Atmosphere) SD card that hold the CFW, homebrew and the
# console's own encrypted data - never scanned for games, never written to.
SWITCH_SKIP_DIRS = {"atmosphere", "bootloader", "switch", "emummc", "nintendo", "config",
                    "sxos", "tinfoil", "themes", "payloads", "warmboot_mariko"}
SWITCH_INSTALLERS = {"dbi.nro": "DBI", "tinfoil.nro": "Tinfoil", "goldleaf.nro": "Goldleaf",
                     "awoo-installer.nro": "Awoo Installer"}
SWITCH_ROOT_SKIP_EXT = {".bin", ".dat", ".ini", ".nro", ".bmp", ".txt", ".json"}
FAT32_MAX = 4 * 1024 ** 3 - 1  # largest file a FAT32 card can hold
JB_SKIP_DIRS = {"bios", "font", "fonts", "saves", "copysnes", "copynes", "system", "menu",
                "sd2snes"}
# Emulator file (in /menu/emulators) the N64FlashcartMenu needs for each system
SC64_EMULATORS = {
    "Nintendo NES": "neon64bu.rom", "Super Nintendo": "sodium64.z64",
    "Game Boy": "gb.v64", "Game Boy Color": "gbc.v64",
    "Sega Master System": "smsPlus64.z64", "Sega Game Gear": "smsPlus64.z64",
    "Sega SG-1000": "smsPlus64.z64", "Fairchild Channel F": "Press-F.z64",
}
# File extensions the menu / its emulators recognise
SC64_EXTS = {
    "Nintendo 64": {".z64", ".v64", ".n64"}, "Nintendo 64DD": {".ndd"},
    "Nintendo NES": {".nes"}, "Super Nintendo": {".sfc", ".smc"},
    "Game Boy": {".gb"}, "Game Boy Color": {".gbc"},
    "Sega Master System": {".sms"}, "Sega Game Gear": {".gg"}, "Sega SG-1000": {".sg"},
    "Fairchild Channel F": {".chf"},
}
SAVE_EXTS = {".sav", ".eep", ".sra", ".fla", ".srm", ".mpk"}
SD2SNES_EXTS = {".sfc", ".smc", ".swc", ".fig", ".bs"}
# Files the FXPAK / SD2SNES looks for next to a ROM (same base name)
SD2SNES_SIDECARS = {".srm", ".msu", ".cht", ".bml", ".ips", ".bps", ".rtc"}
PROFILE_LIMITS = {p: v["limit"] for p, v in JB_LAYOUTS.items()}

SUB_NONE, SUB_REGION, SUB_AZ, SUB_AUTO = (
    "No subfolders", "By region", "A-Z", "A-Z when a folder is large")
SUB_REGION_AZ = "By region, then A-Z"
SUB_GROUPS = "A-Z in letter groups (A-D, E-H...)"
SUB_TYPE = "By release type (Official, Hacks, Betas...)"
DEVICE_SUBS = [SUB_AUTO, SUB_NONE, SUB_AZ, SUB_GROUPS, SUB_REGION, SUB_REGION_AZ, SUB_TYPE]
LETTER_GROUPS = ["A-D", "E-H", "I-L", "M-P", "Q-T", "U-Z"]
SPLIT_LIMIT = 1000  # Pocket's file browser gets slow with huge folders


def limit_for(profile):
    """Max sensible files per folder for a device (None = unlimited)."""
    return SPLIT_LIMIT if profile == PROFILE_POCKET else PROFILE_LIMITS.get(profile)

SCENE_REGIONS = {
    "usa": "USA", "ntscu": "USA", "eur": "Europe", "pal": "Europe", "pale": "Europe",
    "europe": "Europe", "jpn": "Japan", "jap": "Japan", "ntscj": "Japan",
    "japan": "Japan", "kor": "Korea", "aus": "Australia", "ger": "Germany",
    "fra": "France", "spa": "Spain", "ita": "Italy", "multi": "World", "world": "World",
}

STRUCT_SYSTEM, STRUCT_REGION, STRUCT_AZ = "System", "System / Region", "System / A-Z"
STRUCT_REGION_AZ, STRUCT_GROUPS, STRUCT_TYPE = (
    "System / Region / A-Z", "System / A-Z groups", "System / Release type")
STRUCTURES = [STRUCT_SYSTEM, STRUCT_REGION, STRUCT_REGION_AZ, STRUCT_AZ, STRUCT_GROUPS, STRUCT_TYPE]
DUP_KEEP, DUP_SKIP, DUP_FOLDER = "Keep with the rest", "Skip them", "Move to _Duplicates"
DUP_OPTIONS = [DUP_KEEP, DUP_SKIP, DUP_FOLDER]


# --------------------------------------------------------------------------
# Model + helpers (no GUI code here)
# --------------------------------------------------------------------------
@dataclass
class Rom:
    path: Path
    system: str
    size: int
    region: str
    companions: list = field(default_factory=list)  # extra files of a disc set
    dup_of: str = ""
    uid: int = 0
    hdr: str = ""   # NES: "nes2"/"ines"/"bad"; N64: byte order; SNES: "interleaved" or ""
    how: str = ""   # how the system was identified (Header, Extension, ...)
    note: str = ""  # detail about the identification
    pkg: dict = None  # PlayStation .pkg metadata (read_pkg), None for other files
    region_how: str = ""  # where the region came from (Name, Header, Region-free console...)


def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip().rstrip(".") or "_"


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


# Codes found in release names beside the full region words of REGION_MAP.
_NAME_REGION_CODES = {
    # TOSEC / scene country codes (none of them is a No-Intro language code)
    "us": "USA", "eu": "Europe", "jp": "Japan", "kr": "Korea", "cn": "China",
    "br": "Brazil", "au": "Australia", "tw": "Taiwan", "hk": "Hong Kong",
    "pal": "Europe", "ntsc-u": "USA", "ntscu": "USA", "ntsc-us": "USA", "ntsc-j": "Japan",
    "ntscj": "Japan", "ntsc-k": "Korea",
    # region-free releases
    "region free": "World", "region-free": "World", "regionfree": "World", "rf": "World",
    "all regions": "World", "all": "World", "international": "World", "int": "World",
}
# GoodTools packs several one-letter codes in one tag: (UE), (JU), (JUE).
_GOODTOOLS_LETTERS = {"J": "Japan", "U": "USA", "E": "Europe"}


def join_regions(found: list) -> str:
    """['USA', 'Europe'] -> 'USA/Europe'; three or more regions, or any 'World' -> 'World'."""
    found = list(dict.fromkeys(r for r in found if r))
    if not found:
        return "Unknown"
    if "World" in found or len(found) > 2:
        return "World"
    return "/".join(found)


def _tag_regions(part: str) -> list:
    key = part.strip().lower()
    hit = REGION_MAP.get(key) or _NAME_REGION_CODES.get(key)
    if hit:
        return [hit]
    s = part.strip()
    if 2 <= len(s) <= 4 and s.isupper() and len(set(s)) == len(s) \
            and all(c in _GOODTOOLS_LETTERS for c in s):
        return [_GOODTOOLS_LETTERS[c] for c in s]
    if "-" in s:  # TOSEC: (US-EU), (EU-JP)
        bits = [REGION_MAP.get(b.lower()) or _NAME_REGION_CODES.get(b.lower())
                for b in s.split("-")]
        if all(bits):
            return bits
    return []


def parse_region(name: str) -> str:
    found = []
    for tag in re.findall(r"\(([^)]*)\)", name):
        if tag.strip().lower() in _NAME_REGION_CODES or "region free" in tag.lower():
            found += _tag_regions(tag) or ["World"]
            continue
        for part in re.split(r"[,/+]|\s-\s", tag):
            found += _tag_regions(part)
    if not found:  # [USA], [EU], [Region Free]: square brackets (no one-letter codes, those are flags)
        for tag in re.findall(r"\[([^\]]*)\]", name):
            for part in re.split(r"[,/+]", tag):
                if len(part.strip()) >= 2:
                    found += _tag_regions(part)
    if not found and " " not in name:  # scene style: Title_USA_GBA-GROUP
        toks = [t.lower() for t in re.split(r"[._-]+", name)]
        for i, t in enumerate(toks):
            if t == "ntsc" and i + 1 < len(toks):
                t += toks[i + 1]
            region = SCENE_REGIONS.get(t)
            if region:
                found.append(region)
        if any(r != "World" for r in found):  # Super_Mario_World_USA: 'World' is the title
            found = [r for r in found if r != "World"]
    if not found:
        found = [serial_region(m.group(1)) for m in _SERIAL_RE.finditer(name)]
        found += [_CID_REGIONS.get(m.group(0)[0], "") for m in _CID_RE.finditer(name)]
    return join_regions(found)


# ---- region from product codes and headers --------------------------------
_SERIAL_RE = re.compile(r"(?<![A-Za-z])([A-Z]{4})[-_ ]?\d{3}\.?\d{2}(?!\d)")
_DISC_SERIALS = {  # PS1 / PS2 disc serial prefixes
    "SLUS": "USA", "SCUS": "USA", "PAPX": "Japan",
    "SLES": "Europe", "SCES": "Europe", "SCED": "Europe", "SLED": "Europe",
    "SLPS": "Japan", "SLPM": "Japan", "SCPS": "Japan", "SCPM": "Japan", "SIPS": "Japan",
    "SCAJ": "Asia", "SLAJ": "Asia", "SCKA": "Korea", "SLKA": "Korea",
}
_SERIAL_LETTER = {"U": "USA", "E": "Europe", "J": "Japan", "A": "Asia", "H": "Asia",
                  "K": "Korea"}
_VITA_SERIAL = {"A": "USA", "E": "USA", "B": "Europe", "F": "Europe", "C": "Japan",
                "G": "Japan", "D": "Asia", "H": "Asia"}


def serial_region(code: str) -> str:
    """Region of a Sony product code prefix: SLUS -> USA, ULES -> Europe, BLJM -> Japan,
    NPUB -> USA, PCSE -> USA. '' when it isn't one."""
    code = code.upper()
    if code in _DISC_SERIALS:
        return _DISC_SERIALS[code]
    if len(code) == 4 and code[0] in "BU" and code[1] in "LC":  # PSP UMD / PS3 Blu-ray
        return _SERIAL_LETTER.get(code[2], "")
    if len(code) == 4 and code[:2] == "NP" and code[3].isalpha():  # PSN (PSP / PS3)
        return _SERIAL_LETTER.get(code[2], "")
    if code[:3] == "PCS":  # PS Vita
        return _VITA_SERIAL.get(code[3:4], "")
    return ""


# The last letter of a Nintendo game code (AGB-AXVE, NTR-ADME, DOL-GALE, CTR-P-AXCE).
_GAMECODE_REGIONS = {
    "E": "USA", "J": "Japan", "P": "Europe", "D": "Germany", "F": "France", "I": "Italy",
    "S": "Spain", "H": "Netherlands", "K": "Korea", "C": "China", "U": "Australia",
    "X": "Europe", "Y": "Europe", "Z": "Europe", "W": "Taiwan", "R": "Russia",
    "O": "World", "T": "USA", "V": "Europe", "N": "Canada", "B": "Brazil", "A": "World",
}
_N64_REGIONS = {"E": "USA", "J": "Japan", "P": "Europe", "D": "Germany", "F": "France",
                "I": "Italy", "S": "Spain", "U": "Australia", "X": "Europe", "Y": "Europe",
                "A": "Asia", "B": "Brazil", "C": "China", "K": "Korea", "N": "Canada",
                "H": "Netherlands", "W": "Scandinavia"}
_SNES_REGIONS = {0: "Japan", 1: "USA", 2: "Europe", 3: "Scandinavia", 4: "Europe",
                 5: "Europe", 6: "France", 7: "Netherlands", 8: "Spain", 9: "Germany",
                 10: "Italy", 11: "China", 13: "Korea", 15: "Canada", 16: "Brazil",
                 17: "Australia"}
# Sega disc area symbols (Saturn, Dreamcast): J Japan, T Taiwan/Asia, U USA, E Europe ...
_REGION_ORDER = ("USA", "Europe", "Japan")
_SEGA_AREAS = {"J": "Japan", "T": "Asia", "U": "USA", "E": "Europe", "B": "Brazil",
               "K": "Korea", "A": "Asia", "L": "Brazil"}


def _game_code_region(code: bytes, table=None) -> str:
    """Region from the last letter of a 4-character game code, '' if it doesn't look like one."""
    try:
        s = code.decode("ascii")
    except UnicodeDecodeError:
        return ""
    if len(s) != 4 or not all(c.isupper() or c.isdigit() for c in s):
        return ""
    return (table or _GAMECODE_REGIONS).get(s[3], "")


def _genesis_region(field: bytes) -> str:
    """Mega Drive region field at 0x1F0: 'JUE' letters or one hex digit of flags."""
    s = field.decode("ascii", "ignore").strip(" \x00")
    if not s:
        return ""
    if len(s) == 1 and s in "123456789ABCDEF":  # new style: bit 0 Japan, 2 USA, 3 Europe
        v = int(s, 16)
        return join_regions([r for bit, r in ((4, "USA"), (8, "Europe"), (1, "Japan"))
                             if v & bit]) if v & 0xD else ""
    found = [{"U": "USA", "E": "Europe", "J": "Japan"}.get(c, "") for c in s.upper()]
    return join_regions(found) if any(found) else ""


def _sega_area(symbols: bytes) -> str:
    found = [_SEGA_AREAS.get(c, "") for c in symbols.decode("ascii", "ignore").strip()]
    if any(r in _REGION_ORDER for r in found):  # 'JT' is a Japanese disc, not Japan/Asia
        found = [r for r in found if r in _REGION_ORDER]
    return join_regions(found) if any(found) else ""


def _n64_z64(head: bytes) -> bytes:
    """First bytes of an N64 ROM in big-endian (z64) order."""
    magic = head[:4]
    if magic == b"\x37\x80\x40\x12":  # v64: byte-swapped pairs
        return bytes(b for i in range(0, len(head) - 1, 2) for b in (head[i + 1], head[i]))
    if magic == b"\x40\x12\x37\x80":  # n64: little-endian words
        return b"".join(head[i:i + 4][::-1] for i in range(0, len(head) - 3, 4))
    return head


def head_region(head: bytes, system: str, size: int = 0) -> str:
    """Region written in a cartridge ROM header -> region text, '' if none or unclear."""
    n = len(head)
    if system == "Game Boy Advance" and n > 0xB3 and head[0xB2] == 0x96:
        return _game_code_region(head[0xAC:0xB0])
    if system == "Nintendo DS" and n > 0xC4 and head[0xC0:0xC4] == b"\x24\xff\xae\x51":
        return _game_code_region(head[0x0C:0x10])
    if system == "Nintendo 64" and n >= 0x40 and head[:4] in (
            b"\x80\x37\x12\x40", b"\x37\x80\x40\x12", b"\x40\x12\x37\x80"):
        z = _n64_z64(head[:0x40])
        return _N64_REGIONS.get(chr(z[0x3E]), "") if z[0x3E] else ""
    if system == "Nintendo 3DS" and n > 0x160:
        base = 0
        if head[0x100:0x104] == b"NCSD":
            base = int.from_bytes(head[0x120:0x124], "little") * 0x200
        if base + 0x160 <= n and head[base + 0x100:base + 0x104] == b"NCCH":
            code = head[base + 0x150:base + 0x160].split(b"\x00", 1)[0]
            m = re.fullmatch(rb"(?:CTR|KTR)-[A-Z]-([A-Z0-9]{4})", code)
            if m:
                return _game_code_region(m.group(1))
        return ""
    if system in ("Game Boy", "Game Boy Color") and n > 0x14A and head[0x104:0x10C] == _GB_LOGO:
        # 0 = sold in Japan (trusted only with a licensee code); 1 just means "not Japan"
        return "Japan" if head[0x14A] == 0 and head[0x14B] not in (0, 0xFF) else ""
    if system in ("Sega Genesis", "Sega 32X") and n > 0x1F3 and head[0x100:0x104] == b"SEGA":
        return _genesis_region(head[0x1F0:0x1F3])
    if system in ("Sega Master System", "Sega Game Gear"):
        for off in (0x7FF0, 0x3FF0, 0x1FF0):
            for pad in (0, 512):
                o = off + pad
                if head[o:o + 8] == b"TMR SEGA" and o + 15 < n:
                    code = head[o + 15] >> 4
                    return {3: "Japan", 4: "USA/Europe", 5: "Japan", 7: "World"}.get(code, "")
        return ""
    if system == "Super Nintendo":
        hdr = 512 if size % 1024 == 512 else 0
        for base in (0x7FC0, 0xFFC0, 0x40FFC0):
            o = base + hdr
            if o + 0x20 > n:
                continue
            comp = head[o + 0x1C] | (head[o + 0x1D] << 8)
            chk = head[o + 0x1E] | (head[o + 0x1F] << 8)
            if comp ^ chk == 0xFFFF and comp not in (0, 0xFFFF):
                return _SNES_REGIONS.get(head[o + 0x19], "")
        return ""
    if system == "Nintendo GameCube & Wii":
        if head[:4] == b"WBFS" and n > 0x206:
            return _game_code_region(head[0x200:0x204])
        if head[:4] in (b"RVZ\x01", b"WIA\x01") and n > 0x5C:
            return _game_code_region(head[0x58:0x5C])
        if head[0x1C:0x20] == b"\xc2\x33\x9f\x3d" or head[0x18:0x1C] == b"\x5d\x1c\x9e\xa3":
            return _game_code_region(head[0:4])
    return ""


def _disc_region(f, system: str) -> str:
    """Region of a CD/DVD image: Sega area symbols, Sony serial in SYSTEM.CNF / UMD_DATA.BIN."""
    layout = _disc_layout(f)
    s0 = _read_user(f, 0, layout, 0x200)
    if s0[:15] == b"SEGA SEGASATURN":
        return _sega_area(s0[0x40:0x50])
    if s0[:15] == b"SEGA SEGAKATANA":
        return _sega_area(s0[0x30:0x38])
    if s0[:14] == b"SEGADISCSYSTEM":
        return _genesis_region(s0[0x1F0:0x1F3])
    pvd = _read_user(f, 16, layout)
    if pvd[:6] != b"\x01CD001":
        return ""
    for name, (extent, fsize) in _iso_root(f, pvd, layout).items():
        if name.startswith("SYSTEM.CNF") or name.startswith("UMD_DATA.BIN"):
            txt = _read_user(f, extent, layout)[:max(min(fsize, 2048), 1)]
            m = _SERIAL_RE.search(txt.decode("ascii", "ignore").upper())
            if m and serial_region(m.group(1)):
                return serial_region(m.group(1))
    return ""


def _pbp_region(f) -> str:
    """PSP / PS1 classics EBOOT.PBP: DISC_ID in its PARAM.SFO."""
    f.seek(0)
    h = f.read(0x28)
    if h[:4] != b"\x00PBP":
        return ""
    start, end = int.from_bytes(h[8:12], "little"), int.from_bytes(h[12:16], "little")
    if not 0 < end - start <= 0x10000:
        return ""
    f.seek(start)
    disc_id = str(parse_sfo(f.read(end - start)).get("DISC_ID", ""))
    return serial_region(disc_id[:4]) if re.fullmatch(r"[A-Z]{4}\d{5}", disc_id) else ""


def content_region(path: Path, system: str) -> str:
    """Region read from the file itself (header, game code, disc serial), '' if none."""
    ext = path.suffix.lower()
    try:
        if ext == ".zip":
            with zipfile.ZipFile(path) as zf:
                infos = sorted((i for i in zf.infolist() if not i.is_dir()),
                               key=lambda i: -i.file_size)
                for info in infos[:4]:
                    with zf.open(info) as fh:
                        region = head_region(fh.read(0x10200), system, info.file_size)
                    if region:
                        return region
            return ""
        targets = [path]
        if ext in (".cue", ".gdi"):
            targets = read_refs(path)[:3]
        for target in targets:
            with open(target, "rb") as f:
                head = f.read(0x10200)
                region = head_region(head, system, target.stat().st_size)
                if not region and head[:4] == b"\x00PBP":
                    region = _pbp_region(f)
                if not region and target.stat().st_size >= 0x8800 and (
                        target.suffix.lower() in _DISC_EXTS or ext in (".cue", ".gdi")):
                    region = _disc_region(f, system)
            if region:
                return region
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        pass
    return ""


# Consoles whose games play on every console of the family, whatever their region:
# with no region in the name or header the game is shown as World.
REGION_FREE_SYSTEMS = {
    "Nintendo Switch", "Game Boy", "Game Boy Color", "Game Boy Advance", "Nintendo DS",
    "Pokemon Mini", "Sega Game Gear", "Atari Lynx", "Neo Geo Pocket", "Neo Geo Pocket Color",
    "Sony PSP", "Sony PS Vita", "Sony PlayStation 3", "Megaduck", "Watara Supervision",
    "Vectrex",
}
# Consoles only ever sold in Japan.
JAPAN_ONLY_SYSTEMS = {"Famicom Disk System", "WonderSwan", "WonderSwan Color",
                      "Nintendo 64DD"}


def detect_region(path: Path, system: str, deep: bool = True) -> tuple:
    """Region of a game -> (region, how). Release name first, then the file's header or
    serial (deep scans), then the console: region-free consoles give World."""
    region = parse_region(path.name)
    if region != "Unknown":
        return region, "Name"
    if deep:
        region = content_region(path, system)
        if region:
            return region, "Header"
    if system in REGION_FREE_SYSTEMS:
        return "World", "Region-free console"
    if system in JAPAN_ONLY_SYSTEMS:
        return "Japan", "Japan-only console"
    return "Unknown", ""


def letter_group(name: str) -> str:
    """'A-D', 'E-H', ... for the first letter of a title ('#' for digits and symbols)."""
    ch = letter_of(name)
    for g in LETTER_GROUPS:
        if g[0] <= ch <= g[-1]:
            return g
    return "#"


_TYPE_RULES = [  # (folder, regex over the bracketed tags of a release name)
    ("Hacks & Translations", r"\bhack\b|\btranslat|\bt[+-][a-z]{2,3}\b|\bfan[ -]?(patch|trans)|\bpatched\b"),
    ("Homebrew", r"\bhomebrew\b|\baftermarket\b|\bhb\b"),
    ("Betas & Prototypes", r"\bbeta\b|\bproto(type)?\b|\bsample\b|\bkiosk\b|\bpre-?release\b"),
    ("Demos", r"\bdemo\b|\bpromo\b|\bpreview\b"),
    ("Unlicensed", r"\bunl\b|\bunlicensed\b|\bpirate\b"),
]


def release_type(stem: str) -> str:
    """Official / Hacks / Homebrew / Betas... guessed from tags like (Beta) or [T+Eng]."""
    tags = " ".join(re.findall(r"[\(\[]([^\)\]]*)[\)\]]", stem)).lower()
    for folder, pat in _TYPE_RULES:
        if re.search(pat, tags):
            return folder
    return "Official"


def letter_of(name: str) -> str:
    for ch in name:
        if ch.isdigit():
            return "#"
        if ch.isalpha():
            return ch.upper() if ch.isascii() else "#"
    return "#"


def guess_from_folders(path: Path, root: Path):
    for parent in path.parents:
        key = re.sub(r"[^a-z0-9]", "", parent.name.lower())
        if key in FOLDER_ALIASES:
            return FOLDER_ALIASES[key]
        if parent == root:
            break
        hit = system_from_name(parent.name)  # e.g. "Game (USA) (TurboGrafx-CD)/"
        if hit:
            return hit[0]
    return None


def read_refs(path: Path) -> list:
    """Files referenced by a .cue or .gdi sheet."""
    names = []
    try:
        text = path.read_text(errors="ignore")
        if path.suffix.lower() == ".cue":
            for m in re.finditer(r'FILE\s+(?:"([^"]+)"|(\S+))', text, re.I):
                names.append(m.group(1) or m.group(2))
        else:  # .gdi
            for line in text.splitlines()[1:]:
                parts = shlex.split(line)
                if len(parts) >= 5:
                    names.append(parts[4])
    except (OSError, ValueError):
        pass
    out = []
    for n in names:
        p = path.parent / n
        if p != path and p.is_file() and p not in out:
            out.append(p)
    return out


# --------------------------------------------------------------------------
# Console identification: release-name tags + file-format (header) sniffing
# --------------------------------------------------------------------------
NAME_TOKENS = dict(FOLDER_ALIASES)
NAME_TOKENS.update({
    "gen": "Sega Genesis", "scd": "Sega CD", "sat": "Sega Saturn", "32x": "Sega 32X",
    "ndsi": "Nintendo DS",
    "dsi": "Nintendo DS", "gcn": "Nintendo GameCube & Wii", "nsw": "Nintendo Switch",
    "virtualboy": "Virtual Boy", "vb": "Virtual Boy",
})
# Tags that mention a console without meaning the ROM is for it
_SKIP_TAG_WORDS = ("compat", "enhanc", "sgb", "virtual console", "switch online",
                   "classic mini", "collection", "pocket", "wii u", "e-reader")
_VENDORS = {"nintendo", "sega", "sony", "atari", "nec", "snk", "bandai", "coleco", "mattel"}


def system_from_name(stem: str):
    """Console hinted by the release name -> (system, matched text) or None."""
    for tag in re.findall(r"[\(\[]([^\)\]]*)[\)\]]", stem):
        low = tag.lower()
        if any(w in low for w in _SKIP_TAG_WORDS):
            continue
        whole = re.sub(r"[^a-z0-9]", "", low)
        if whole in NAME_TOKENS:
            return NAME_TOKENS[whole], tag.strip()
        for part in re.split(r"[,/;+&]", tag):
            k = re.sub(r"[^a-z0-9]", "", part.lower())
            if k in NAME_TOKENS:
                return NAME_TOKENS[k], part.strip()
    if " " not in stem:  # scene style: Title_USA_GBA-GROUP
        m = re.fullmatch(r"(.+)-([A-Za-z0-9]{2,20})", stem)
        if m:
            for t in reversed(re.split(r"[._-]+", m.group(1))[-4:]):
                if t.lower() in NAME_TOKENS:
                    return NAME_TOKENS[t.lower()], t
    segs = [x.strip() for x in stem.split(" - ")]
    if len(segs) >= 2:  # "GBA - Title" or "Nintendo - Game Boy Advance - Title"
        cands = [segs[0], segs[0] + segs[1]]
        if segs[0].lower() in _VENDORS:
            cands.append(segs[1])
        for cand in cands:
            k = re.sub(r"[^a-z0-9]", "", cand.lower())
            if k in NAME_TOKENS and (len(k) >= 3 or cand.isupper()):
                return NAME_TOKENS[k], cand
    return None


_GB_LOGO = bytes.fromhex("CEED6666CC0D000B")
_SNES_EXTS = {".sfc", ".smc", ".swc", ".fig", ".mgd", ".bin", ".rom", ".img", ".dat", ""}
# Map mode bytes of HiROM boards (HiROM, ExHiROM, fast HiROM, fast ExHiROM, SPC7110)
_SNES_HIROM_MAPS = {0x21, 0x25, 0x31, 0x35, 0x3A}
_DISC_EXTS = {".iso", ".bin", ".img"}
_PCECD_SIG = b"PC Engine CD-ROM SYSTEM"


def _pcecd_in_refs(files):
    """PC Engine CD boot sector signature in the data track of a cue sheet."""
    for p in files:
        try:
            with open(p, "rb") as fh:
                if _PCECD_SIG in fh.read(0x10200):
                    return (["TurboGrafx-CD"], "PC Engine CD-ROM system header")
        except OSError:
            pass
    return None


def _looks_snes(head: bytes, size: int) -> bool:
    hdr = 512 if size % 1024 == 512 else 0
    for off in (0x7FDC, 0xFFDC, 0x40FFDC):
        o = off + hdr
        if o + 4 <= len(head):
            comp = head[o] | (head[o + 1] << 8)
            chk = head[o + 2] | (head[o + 3] << 8)
            if comp ^ chk == 0xFFFF and comp not in (0, 0xFFFF):
                return True
    return False


def snes_interleaved(head: bytes, size: int) -> bool:
    """HiROM game stored in Game Doctor / MGD order (each 64 KB bank's halves swapped).

    The HiROM header then sits in the LoROM spot (0x7FC0) with a HiROM map mode byte,
    which is the same test uCON64 uses. Emulators undo this; flash carts and FPGA
    consoles (SD2SNES / FXPAK, Super Nt) need a plain .sfc.
    """
    if size < 0x10000:
        return False
    o = 0x7FC0 + (512 if size % 1024 == 512 else 0)
    if o + 0x20 > len(head):
        return False
    comp = head[o + 0x1C] | (head[o + 0x1D] << 8)
    chk = head[o + 0x1E] | (head[o + 0x1F] << 8)
    return comp ^ chk == 0xFFFF and comp not in (0, 0xFFFF) and head[o + 0x15] in _SNES_HIROM_MAPS


def snes_layout(path: Path) -> str:
    """'interleaved' for a HiROM game in MGD / Game Doctor order, '' otherwise."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            head = f.read(0x8200)
    except OSError:
        return ""
    return "interleaved" if snes_interleaved(head, size) else ""


_MBIT = 0x20000  # 1 Mbit in bytes


def snes_can_deinterleave(size: int) -> bool:
    """Sizes the Game Doctor / MGD interleave schemes cover (whole 64 KB banks, <= 16 MB)."""
    data = size - (512 if size % 1024 == 512 else 0)
    return 0 < data <= 16 * 1024 * 1024 and data % 0x10000 == 0


def _snes_deinterleave_map(size: int) -> list:
    """For each 32 KB block of the plain ROM, the 32 KB block of the interleaved file
    it comes from. Same schemes as uCON64's snes_deinterleave() for files without a
    copier header: 24 Mbit and Extended HiROM (> 32 Mbit) have their own orders."""
    n = size >> 16  # 64 KB banks
    blocks = [0] * (n * 2)
    if size == 24 * _MBIT:
        for i in range(n):
            blocks[i * 2] = i + (16 if i < (16 * _MBIT >> 16) else 4) * (_MBIT >> 15)
            blocks[i * 2 + 1] = i
    elif size > 32 * _MBIT:
        size2 = size - 32 * _MBIT  # the second ROM chip
        j = 32 * _MBIT >> 16
        for i in range(j):
            blocks[i * 2] = i + j + (size2 >> 15)
            blocks[i * 2 + 1] = i + (size2 >> 15)
        j2 = size2 >> 16
        for i in range(j, j + j2):
            blocks[i * 2] = i + j2 - j
            blocks[i * 2 + 1] = i - j
    else:
        for i in range(n):
            blocks[i * 2] = i + n
            blocks[i * 2 + 1] = i
    return blocks


def snes_deinterleave(data: bytes) -> bytes:
    """Plain (.sfc) ROM from an MGD / Game Doctor interleaved HiROM file. A 512-byte
    copier header, if any, is dropped."""
    if len(data) % 1024 == 512:
        data = data[512:]
    if not snes_can_deinterleave(len(data)):
        raise ValueError("size isn't a whole number of 64 KB banks")
    return b"".join(data[b * 0x8000:(b + 1) * 0x8000]
                    for b in _snes_deinterleave_map(len(data)))


def snes_reinterleave(plain: bytes) -> bytes:
    """Undo snes_deinterleave (same size, no copier header)."""
    out = bytearray(len(plain))
    for k, b in enumerate(_snes_deinterleave_map(len(plain))):
        out[b * 0x8000:(b + 1) * 0x8000] = plain[k * 0x8000:(k + 1) * 0x8000]
    return bytes(out)


def sniff_bytes(head: bytes, size: int, ext: str):
    """Identify a cartridge-style ROM from its header -> ([systems], note) or None."""
    n = len(head)
    if head[:4] == b"NES\x1a":
        return ["Nintendo NES"], "iNES header"
    if head[:4] == b"UNIF":
        return ["Nintendo NES"], "UNIF header"
    if head[:4] == b"FDS\x1a" or head[1:15] == b"*NINTENDO-HVC*":
        return ["Famicom Disk System"], "FDS disk header"
    if head[:4] == b"LYNX":
        return ["Atari Lynx"], "Lynx header"
    if head[1:10] == b"ATARI7800":
        return ["Atari 7800"], "A78 header"
    if head[:16] in (b"COPYRIGHT BY SNK", b" LICENSED BY SNK"):
        color = n > 0x23 and head[0x23] == 0x10
        return (["Neo Geo Pocket Color"] if color else ["Neo Geo Pocket"]), "SNK header"
    n64 = {b"\x80\x37\x12\x40": "z64", b"\x37\x80\x40\x12": "v64",
           b"\x40\x12\x37\x80": "n64"}.get(head[:4])
    if n64:
        return ["Nintendo 64"], f"N64 header ({n64} byte order)"
    if n > 0xB3 and head[4:8] == b"\x24\xff\xae\x51" and head[0xB2] == 0x96:
        return ["Game Boy Advance"], "GBA header"
    if n > 0xC4 and head[0xC0:0xC4] == b"\x24\xff\xae\x51":
        return ["Nintendo DS"], "NDS header"
    if head[0x100:0x104] in (b"NCSD", b"NCCH"):
        return ["Nintendo 3DS"], "3DS header"
    if n > 0x144 and head[0x104:0x10C] == _GB_LOGO:
        flag = head[0x143]
        if flag == 0xC0:
            return ["Game Boy Color"], "CGB-only header"
        if flag == 0x80:
            return ["Game Boy Color", "Game Boy"], "GB/GBC header"
        return ["Game Boy", "Game Boy Color"], "DMG header"
    if head[0x100:0x104] == b"SEGA":
        tag = head[0x100:0x120]
        if b"32X" in tag:
            return ["Sega 32X"], "Sega 32X header"
        if b"MEGA DRIVE" in tag or b"GENESIS" in tag or b"PICO" in tag:
            return ["Sega Genesis"], "Mega Drive header"
    if n >= 512 and head[8:10] == b"\xaa\xbb":
        return ["Sega Genesis"], "SMD header"
    for off in (0x7FF0, 0x3FF0, 0x1FF0):
        for pad in (0, 512):
            o = off + pad
            if head[o:o + 8] == b"TMR SEGA":
                region = head[o + 15] >> 4
                return (["Sega Game Gear"] if region >= 5 else ["Sega Master System"]), \
                    f"Sega header (region code {region})"
    if ext in _SNES_EXTS and size >= 0x8000 and _looks_snes(head, size):
        return ["Super Nintendo"], "SNES header checksum"
    return None


def sniff_container(head: bytes):
    if head[:4] == b"PFS0":
        return ["Nintendo Switch"], "NSP/NSZ package (PFS0)"
    if head[0x100:0x104] == b"HEAD":
        return ["Nintendo Switch"], "XCI/XCZ card image"
    if head[:4] == b"CISO":
        return ["Sony PSP"], "CSO image"
    if head[:4] == b"\x00PBP":
        return ["Sony PSP"], "PBP package"
    if head[:4] in (b"WBFS", b"RVZ\x01", b"WIA\x01", b"\x01\xc0\x0b\xb1"):
        return ["Nintendo GameCube & Wii"], "GameCube/Wii image"
    if head[0x1C:0x20] == b"\xc2\x33\x9f\x3d" or head[0x18:0x1C] == b"\x5d\x1c\x9e\xa3":
        return ["Nintendo GameCube & Wii"], "GameCube/Wii disc header"
    return None


# --------------------------------------------------------------------------
# PlayStation packages (.pkg): PS4 / PS5 and PS3 / PSP / PS Vita
# Only what is stored in the clear is read (header, entry table, PARAM.SFO,
# param.json). Nothing is decrypted.
# --------------------------------------------------------------------------
PKG_MAGIC_CNT = b"\x7fCNT"  # PS4 and PS5 packages
PKG_MAGIC_FIH = b"\x7fFIH"  # PS5 package with an outer image header (debug / dev builds)
PKG_MAGIC_PS3 = b"\x7fPKG"  # PS3, PSP and PS Vita packages
PKG_MAGICS = (PKG_MAGIC_CNT, PKG_MAGIC_FIH, PKG_MAGIC_PS3)
PS3, PS4, PS5, VITA, PSP = ("Sony PlayStation 3", "Sony PlayStation 4", "Sony PlayStation 5",
                            "Sony PS Vita", "Sony PSP")
PKG_SYSTEMS = (PS3, PS4, PS5, VITA)
_PKG_SFO_ID, _PKG_JSON_ID = 0x1000, 0x2000      # entry ids of PARAM.SFO and param.json
_PKG_ENC = 0x80000000                           # entry flag: data is encrypted
_PKG_MAX_ENTRIES, _PKG_MAX_BLOB = 4096, 1 << 20
_CNT_TYPES = {0x1A: "Game", 0x1B: "DLC", 0x1C: "DLC", 0x1E: "Update", 0x20: "Game"}
_CNT_PS5_TYPES = {0x20}
_CNT_PATCH_FLAGS = 0x00100000 | 0x01000000 | 0x20000000 | 0x40000000
# PS3 / PSP / Vita header content types (metadata id 2) -> (kind, system or None)
_PS3_TYPES = {
    0x04: ("Game data", None), 0x05: ("Game", None), 0x06: ("Game", None),
    0x07: ("Game", None), 0x09: ("Theme", None), 0x0A: ("App", None),
    0x0B: ("License", None), 0x0C: ("App", None), 0x0D: ("Other", None),
    0x0E: ("Game", PSP), 0x0F: ("Game", None), 0x10: ("Game", None),
    0x12: ("Game", PS3), 0x14: ("Game", None),
    0x15: ("Game", VITA), 0x16: ("DLC", VITA), 0x17: ("Other", VITA),
    0x18: ("App", VITA), 0x1D: ("App", VITA), 0x1F: ("Theme", VITA),
}
PKG_KIND_FOLDERS = {"Game": "Games", "Update": "Updates", "DLC": "DLC", "App": "Apps",
                    "Theme": "Themes", "License": "Licenses", "Game data": "Game data",
                    "Other": "Other"}
_CID_REGIONS = {"U": "USA", "E": "Europe", "J": "Japan", "H": "Asia", "K": "Korea"}
_CID_RE = re.compile(r"[A-Z]{2}\d{4}-([A-Z]{4}\d{5})_\d{2}-[A-Z0-9]{16}")


def _be(b: bytes, off: int, n: int) -> int:
    return int.from_bytes(b[off:off + n], "big")


def _read_at(f, off: int, n: int) -> bytes:
    f.seek(off)
    return f.read(n)


def parse_sfo(data: bytes) -> dict:
    """PARAM.SFO key/value pairs (strings and integers). Returns {} if malformed."""
    if len(data) < 20 or data[:4] != b"\x00PSF":
        return {}
    keys = int.from_bytes(data[8:12], "little")
    vals = int.from_bytes(data[12:16], "little")
    count = min(int.from_bytes(data[16:20], "little"), 256)
    out = {}
    for i in range(count):
        e = 20 + i * 16
        if e + 16 > len(data):
            break
        k_off = int.from_bytes(data[e:e + 2], "little")
        fmt = int.from_bytes(data[e + 2:e + 4], "little")
        length = int.from_bytes(data[e + 4:e + 8], "little")
        d_off = int.from_bytes(data[e + 12:e + 16], "little")
        k_end = data.find(b"\x00", keys + k_off)
        if k_end < 0:
            continue
        key = data[keys + k_off:k_end].decode("ascii", "ignore")
        raw = data[vals + d_off:vals + d_off + length]
        if fmt == 0x0404:
            out[key] = int.from_bytes(raw[:4], "little")
        elif fmt in (0x0004, 0x0204):
            out[key] = raw.split(b"\x00", 1)[0].decode("utf-8", "replace").strip()
    return out


def _clean_cid(raw: bytes) -> str:
    cid = raw.split(b"\x00", 1)[0].decode("ascii", "ignore").strip()
    return cid if _CID_RE.fullmatch(cid) else ""


def _kind_from_category(cat: str) -> str:
    cat = cat.strip()
    if cat.startswith("gp"):
        return "Update"
    if cat == "ac":
        return "DLC"
    if cat in ("gd", "gdO", "gd0", "gc"):
        return "Game"
    if cat.startswith("gd"):
        return "App"
    return ""


def _title_from_json(js: dict) -> str:
    loc = js.get("localizedParameters") or {}
    if not isinstance(loc, dict):
        return ""
    for lang in (loc.get("defaultLanguage"), "en-US", "en-GB"):
        v = loc.get(lang) if isinstance(lang, str) else None
        if isinstance(v, dict) and v.get("titleName"):
            return str(v["titleName"]).strip()
    for v in loc.values():
        if isinstance(v, dict) and v.get("titleName"):
            return str(v["titleName"]).strip()
    return ""


def _parse_cnt(f, base: int, size: int, info: dict):
    """PS4 / PS5 metadata container at `base`: header + clear entries."""
    h = _read_at(f, base, 0x80)
    if len(h) < 0x80 or h[:4] != PKG_MAGIC_CNT:
        return
    info["content_id"] = info.get("content_id") or _clean_cid(h[0x40:0x64])
    ctype, flags = _be(h, 0x74, 4), _be(h, 0x78, 4)
    info["content_type"] = ctype
    count, table = min(_be(h, 0x10, 4), _PKG_MAX_ENTRIES), _be(h, 0x18, 4)
    entries = {}
    raw = _read_at(f, base + table, count * 32) if table else b""
    for i in range(len(raw) // 32):
        e = raw[i * 32:(i + 1) * 32]
        eid, flags1, off, length = _be(e, 0, 4), _be(e, 8, 4), _be(e, 16, 4), _be(e, 20, 4)
        if eid in (_PKG_SFO_ID, _PKG_JSON_ID) and not flags1 & _PKG_ENC:
            entries[eid] = (off, length)
    sfo, js = {}, {}
    if _PKG_SFO_ID in entries:
        off, length = entries[_PKG_SFO_ID]
        if 0 < length <= _PKG_MAX_BLOB and base + off + length <= size:
            sfo = parse_sfo(_read_at(f, base + off, length))
    if _PKG_JSON_ID in entries:
        off, length = entries[_PKG_JSON_ID]
        if 0 < length <= _PKG_MAX_BLOB and base + off + length <= size:
            try:
                js = json.loads(_read_at(f, base + off, length).rstrip(b"\x00").decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                js = {}
            if not isinstance(js, dict):
                js = {}
    if sfo:
        info["title"] = sfo.get("TITLE", "") or info.get("title", "")
        info["title_id"] = sfo.get("TITLE_ID", "") or info.get("title_id", "")
        info["content_id"] = _clean_cid(sfo.get("CONTENT_ID", "").encode()) or info["content_id"]
        info["version"] = sfo.get("APP_VER", "") or sfo.get("VERSION", "")
        info["category"] = sfo.get("CATEGORY", "")
        info["kind"] = _kind_from_category(info["category"])
        info["param"] = "PARAM.SFO"
    if js:
        info["title"] = info.get("title") or _title_from_json(js)
        info["title_id"] = info.get("title_id") or str(js.get("titleId", "")).strip()
        cid = _clean_cid(str(js.get("contentId", "")).encode())
        info["content_id"] = info.get("content_id") or cid
        info["version"] = info.get("version") or str(js.get("contentVersion", "")
                                                      or js.get("masterVersion", "")).strip()
        cat = js.get("applicationCategoryType")
        if not info.get("kind") and isinstance(cat, int) and cat != 0:
            info["kind"] = "App"
        info["param"] = "param.json"
    if not info.get("kind"):
        kind = _CNT_TYPES.get(ctype, "")
        if kind == "Game" and flags & _CNT_PATCH_FLAGS:
            kind = "Update"
        info["kind"] = kind
    # PS5 or PS4: title id prefix first, then the param file, then the content type
    tid = info.get("title_id", "")
    if tid.startswith("PPSA"):
        info["system"] = PS5
    elif tid.startswith("CUSA"):
        info["system"] = PS4
    elif js and not sfo:
        info["system"] = PS5
    elif ctype in _CNT_PS5_TYPES:
        info["system"] = PS5


def _parse_ps3(f, h: bytes, info: dict):
    """PS3 / PSP / PS Vita package: header and the clear metadata block."""
    info["content_id"] = _clean_cid(h[0x30:0x54])
    pkg_type = _be(h, 6, 2)
    info["system"] = PS3 if pkg_type == 1 else PSP
    m_off, m_count = _be(h, 8, 4), min(_be(h, 0x0C, 4), 64)
    data = _read_at(f, m_off, 0x400) if m_off else b""
    pos = 0
    for _ in range(m_count):
        if pos + 8 > len(data):
            break
        mid, msize = _be(data, pos, 4), _be(data, pos + 4, 4)
        if mid == 2 and msize >= 4:
            ctype = _be(data, pos + 8, 4)
            info["content_type"] = ctype
            kind, system = _PS3_TYPES.get(ctype, ("", None))
            info["kind"] = kind
            if system and not (system == PS3 and pkg_type != 1):
                info["system"] = system
            break
        pos += 8 + msize
    tid = info.get("title_id", "")
    if pkg_type != 1 and tid.startswith("PCS"):
        info["system"] = VITA


def read_pkg(path: Path):
    """Metadata of a PlayStation .pkg -> dict or None if it isn't one.

    Keys: system, format, content_id, title_id, kind, title, version, region.
    """
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            return read_pkg_file(f, size)
    except OSError:
        return None


def read_pkg_file(f, size: int):
    h = _read_at(f, 0, 0x100)
    magic = h[:4]
    if magic not in PKG_MAGICS or len(h) < 0x80:
        return None
    info = {"system": PS4, "content_id": "", "title_id": "", "kind": "", "title": "",
            "version": "", "region": ""}
    try:
        if magic == PKG_MAGIC_PS3:
            m = _CID_RE.fullmatch(_clean_cid(h[0x30:0x54]))
            info["title_id"] = m.group(1) if m else ""
            _parse_ps3(f, h, info)
        elif magic == PKG_MAGIC_FIH:
            cnt = int.from_bytes(h[0x58:0x60], "little")
            if 0 < cnt < size:
                _parse_cnt(f, cnt, size, info)
            info["system"] = PS5
        else:
            _parse_cnt(f, 0, size, info)
    except (OSError, ValueError, OverflowError):
        pass
    m = _CID_RE.fullmatch(info.get("content_id") or "")
    if m and not info.get("title_id"):
        info["title_id"] = m.group(1)
    if m:
        info["region"] = _CID_REGIONS.get(m.group(0)[0], "")
    short = {PS3: "PS3", PS4: "PS4", PS5: "PS5", VITA: "PS Vita", PSP: "PSP"}[info["system"]]
    info["format"] = f"{short} package"
    return info


def pkg_note(info: dict) -> str:
    """One line for the details bar: 'PS4 package: Game, CUSA00001, v01.00, "Title"'."""
    bits = [b for b in (info.get("kind"), info.get("title_id"),
                        f"v{info['version']}" if info.get("version") else "") if b]
    note = info["format"] + (": " + ", ".join(bits) if bits else "")
    if info.get("title"):
        note += f' - "{info["title"]}"'
    return note


def pkg_file_name(info: dict, ext: str = ".pkg") -> str:
    """'Title [CUSA00001] [Update] [v01.05].pkg' or "" when the title isn't readable."""
    title = re.sub(r"\s+", " ", info.get("title") or "").strip()
    if not title:
        return ""
    tags = [info.get("title_id")]
    if info.get("kind") and info["kind"] != "Game":
        tags.append(info["kind"])
    if info.get("version"):
        tags.append("v" + info["version"])
    name = title + "".join(f" [{t}]" for t in tags if t)
    return safe(name)[:180] + ext


def sniff_chd(f):
    """CHD metadata: GD-ROM => Dreamcast, DVD => PS2 / GameCube / Wii."""
    f.seek(0)
    h = f.read(124)
    if h[:8] != b"MComprHD":
        return None
    version = int.from_bytes(h[12:16], "big")
    off = int.from_bytes(h[48:56], "big") if version == 5 else int.from_bytes(h[36:44], "big")
    for _ in range(64):
        if not off:
            break
        f.seek(off)
        m = f.read(16)
        if len(m) < 16:
            break
        tag = m[:4]
        if tag in (b"CHGD", b"CHGT"):
            return ["Sega Dreamcast"], "CHD GD-ROM"
        if tag == b"DVD ":
            return ["Sony PlayStation 2", "Nintendo GameCube & Wii"], "CHD DVD image"
        off = int.from_bytes(m[8:16], "big")
    return None


def _disc_layout(f):
    f.seek(0)
    h = f.read(24)
    if h[:12] == b"\x00" + b"\xff" * 10 + b"\x00":  # raw 2352-byte sectors
        return (2352, 16 if h[15] == 1 else 24)
    return (2048, 0)


def _read_user(f, lba, layout, n=2048):
    ss, uo = layout
    f.seek(lba * ss + uo)
    return f.read(n)


def _iso_root(f, pvd, layout):
    rec = pvd[156:190]
    extent = int.from_bytes(rec[2:6], "little")
    dsize = int.from_bytes(rec[10:14], "little")
    out = {}
    for sec in range(min(max(math.ceil(dsize / 2048), 1), 32)):
        data = _read_user(f, extent + sec, layout)
        pos = 0
        while pos + 34 <= len(data) and data[pos]:
            nl = data[pos + 32]
            name = data[pos + 33:pos + 33 + nl].decode("ascii", "ignore").upper()
            out[name] = (int.from_bytes(data[pos + 2:pos + 6], "little"),
                         int.from_bytes(data[pos + 10:pos + 14], "little"))
            pos += data[pos]
    return out


def sniff_disc(f, size):
    layout = _disc_layout(f)
    s0 = _read_user(f, 0, layout, 0x20)
    if s0[:15] == b"SEGA SEGASATURN":
        return ["Sega Saturn"], "Saturn disc header"
    if s0[:14] == b"SEGADISCSYSTEM":
        return ["Sega CD"], "Sega CD disc header"
    if s0[:15] == b"SEGA SEGAKATANA":
        return ["Sega Dreamcast"], "Dreamcast disc header"
    pvd = _read_user(f, 16, layout)
    if pvd[:6] != b"\x01CD001":
        return None
    entries = _iso_root(f, pvd, layout)
    if "PSP_GAME" in entries or "UMD_DATA.BIN" in entries:
        return ["Sony PSP"], "UMD disc (PSP_GAME)"
    for name, (extent, fsize) in entries.items():
        if name.startswith("SYSTEM.CNF"):
            txt = _read_user(f, extent, layout)[:max(fsize, 1)]
            if re.search(rb"BOOT2\s*=", txt):
                return ["Sony PlayStation 2"], "SYSTEM.CNF (BOOT2)"
            if re.search(rb"BOOT\s*=", txt):
                return ["Sony PlayStation"], "SYSTEM.CNF (BOOT)"
    if pvd[8:40].decode("ascii", "ignore").strip().upper().startswith("PLAYSTATION"):
        return ["Sony PlayStation"], "PlayStation disc header"
    return None


def sniff_zip(path: Path):
    try:
        with zipfile.ZipFile(path) as zf:
            infos = sorted((i for i in zf.infolist() if not i.is_dir()),
                           key=lambda i: -i.file_size)
            for info in infos[:8]:
                ext = Path(info.filename).suffix.lower()
                if ext not in EXT_TO_SYSTEM and ext not in {".bin", ".rom", ".img", ".iso"}:
                    continue
                with zf.open(info) as fh:
                    head = fh.read(0x10200)
                inner = Path(info.filename).name
                res = sniff_bytes(head, info.file_size, ext) or sniff_container(head)
                if res:
                    return res[0], f"{res[1]} inside {inner}", "Archive"
                if ext in EXT_TO_SYSTEM:
                    return [EXT_TO_SYSTEM[ext]], f"{ext} file inside {inner}", "Archive"
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, ValueError):
        pass
    return None


def sniff_path(path: Path):
    """Identify by file contents -> ([systems], note, how) or None."""
    ext = path.suffix.lower()
    try:
        if ext == ".zip":
            return sniff_zip(path)
        if ext in (".7z", ".rar"):
            return sniff_archive(path)
        target = path
        if ext in (".cue", ".gdi"):
            refs = read_refs(path)
            if not refs:
                return None
            target = refs[0]
        tsize = target.stat().st_size
        with open(target, "rb") as f:
            head = f.read(0x10200)
            if head[:4] in PKG_MAGICS:
                info = read_pkg_file(f, tsize)
                return ([info["system"]], pkg_note(info), "Header") if info else None
            res = None
            if (ext == ".cue" or target.suffix.lower() in _DISC_EXTS) and _PCECD_SIG in head:
                res = (["TurboGrafx-CD"], "PC Engine CD-ROM system header")
            if not res and ext == ".cue":
                res = _pcecd_in_refs(refs[1:4])  # data track may be in a later file
            res = res or sniff_bytes(head, tsize, target.suffix.lower()) or sniff_container(head)
            if not res and head[:8] == b"MComprHD":
                res = sniff_chd(f)
            if not res and tsize >= 0x8800 and (
                    target.suffix.lower() in _DISC_EXTS or ext in (".cue", ".gdi")):
                res = sniff_disc(f, tsize)
        if res:
            return res[0], res[1], "Header"
    except (OSError, ValueError):
        pass
    return None


def identify(path: Path, root: Path, size: int, deep: bool = True):
    """Work out the console -> (system, how, note)."""
    ext = path.suffix.lower()
    ext_sys = EXT_TO_SYSTEM.get(ext)
    if ext == ".gcm" and size < 4 * 1024 * 1024:
        ext_sys = "Sega Game Gear"  # Codemasters-mapper Game Gear ROM, not a GameCube image
    name_hit = system_from_name(path.stem)
    name_sys = name_hit[0] if name_hit else None
    folder_sys = guess_from_folders(path, root)
    if deep:
        found = sniff_path(path)
        if found:
            cands, note, how = found
            for pref in (ext_sys, name_sys, folder_sys):
                if pref and pref in cands:
                    return pref, how, note
            if ext_sys and ext_sys != cands[0]:
                note += f" (extension says {ext_sys})"
            return cands[0], how, note
    if ext_sys:
        return ext_sys, "Extension", ext
    if name_sys:
        return name_sys, "Name tag", f"'{name_hit[1]}' in the release name"
    if folder_sys:
        return folder_sys, "Folder", "parent folder name"
    return "Unknown", "", ""


def is_support_file(name: str) -> bool:
    n = name.lower()
    return (n in SUPPORT_FILES or bool(re.fullmatch(r".*bios\w*\.(bin|rom|img)", n))
            or bool(re.fullmatch(r".*_firmware_ver.*\.bin", n)))


def nes_header(path: Path) -> str:
    try:
        with open(path, "rb") as f:
            h = f.read(16)
    except OSError:
        return ""
    if len(h) < 8 or h[:4] != b"NES\x1a":
        return "bad"
    return "nes2" if (h[7] & 0x0C) == 0x08 else "ines"


def n64_order(path: Path) -> str:
    """N64 ROM byte order from its first word: z64 / v64 / n64, or "bad"."""
    try:
        with open(path, "rb") as f:
            h = f.read(4)
    except OSError:
        return ""
    return {b"\x80\x37\x12\x40": "z64", b"\x37\x80\x40\x12": "v64",
            b"\x40\x12\x37\x80": "n64"}.get(h, "bad")


def is_pocket_card(root: Path) -> bool:
    return (root / "Assets").is_dir() and (root / "Cores").is_dir()


def _ls_files(p) -> list:
    try:
        return sorted(x.name.lower() for x in Path(p).iterdir() if x.is_file())
    except OSError:
        return []


def _sole_pce_bios(cue: Path) -> list:
    """Analogue Duo: a lone .pce next to a lone .cue is that game's own BIOS override."""
    try:
        names = list(cue.parent.iterdir())
    except OSError:
        return []
    cues = [x for x in names if x.is_file() and x.suffix.lower() == ".cue"]
    pces = [x for x in names if x.is_file() and x.suffix.lower() == ".pce"]
    return pces if len(cues) == 1 and len(pces) == 1 else []


class Cancelled(Exception):
    """Raised inside a worker when the user pressed Stop."""


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def scan_folder(root: Path, recursive: bool, progress=lambda n: None, deep: bool = True,
                stage=lambda i, t: None, cancel=None) -> list:
    candidates = []
    card_mode = is_pocket_card(root)  # only look at Assets/<platform>/common/**
    duo_mode = not card_mode and (root / "Assets" / "pce" / "common").is_dir()  # Analogue Duo card
    if recursive or card_mode or duo_mode:
        for dirpath, dirnames, filenames in os.walk(root):
            _check(cancel)
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            if (Path(dirpath) == root and not card_mode
                    and (any(d.lower() in ("bios", "saves", "sd2snes") for d in dirnames)
                         or (root / "sc64menu.n64").exists())):
                # root of a jailbreak / SC64 SD card: leave BIOS, saves, fonts, /menu alone
                dirnames[:] = [d for d in dirnames if d.lower() not in JB_SKIP_DIRS]
            if Path(dirpath) == root and any(d.lower() == "atmosphere" for d in dirnames):
                # root of a Switch Atmosphere card: skip CFW, homebrew and /Nintendo, and the
                # payloads / boot files (payload.bin, hekate_ctcaer_*.bin, boot.dat...) beside them
                dirnames[:] = [d for d in dirnames if d.lower() not in SWITCH_SKIP_DIRS]
                filenames = [fn for fn in filenames
                             if Path(fn).suffix.lower() not in SWITCH_ROOT_SKIP_EXT]
            if card_mode or duo_mode:
                rel = Path(dirpath).relative_to(root).parts
                if len(rel) == 0:
                    dirnames[:] = [d for d in dirnames if d == "Assets"]
                elif rel == ("Assets",):
                    dirnames[:] = [d for d in dirnames if d != "_none" and (card_mode or d == "pce")]
                elif len(rel) == 2:
                    dirnames[:] = [d for d in dirnames if d == "common"]
                if len(rel) < 3:
                    continue
                dirnames[:] = [d for d in dirnames if d.lower() != "bios"]  # System Card BIOS files
            for fn in filenames:
                if not fn.startswith("."):
                    candidates.append(Path(dirpath) / fn)
            progress(len(candidates))
    else:
        candidates = [p for p in root.iterdir()
                      if p.is_file() and not p.name.startswith(".")]

    known = set(EXT_TO_SYSTEM) | AMBIGUOUS_EXT
    # With content identification on, files with an unknown / missing extension are
    # also checked - they are kept only if their header positively identifies them.
    candidates = [p for p in candidates
                  if not is_support_file(p.name)
                  and (p.suffix.lower() in known
                       or (deep and p.suffix.lower() not in IGNORE_EXT))]

    # Pass 1: disc sheets and the track files they own
    sets, consumed = {}, set()
    for p in candidates:
        if p.suffix.lower() in (".cue", ".gdi"):
            comps = read_refs(p)
            if p.suffix.lower() == ".cue":
                comps = comps + [b for b in _sole_pce_bios(p) if b not in comps]
            sets[p] = comps
            consumed.update(comps)

    # Pass 2: build the ROM list and identify each console
    roms = []
    todo = [p for p in candidates if p not in consumed]
    for i, p in enumerate(todo, 1):
        _check(cancel)
        comps = sets.get(p, [])
        try:
            size = p.stat().st_size + sum(c.stat().st_size for c in comps)
        except OSError:
            continue
        system, how, note = identify(p, root, size, deep)
        if p.suffix.lower() not in known and how not in ("Header", "Archive"):
            continue
        region, region_how = detect_region(p, system, deep)
        rom = Rom(p, system, size, region, comps, how=how, note=note, region_how=region_how)
        if deep and how == "Header" and p.suffix.lower() == ".pkg":
            rom.pkg = read_pkg(p)
            if rom.pkg and rom.pkg.get("region"):  # the content ID's region is authoritative
                rom.region, rom.region_how = rom.pkg["region"], "Content ID"
        if p.suffix.lower() == ".nes":
            rom.hdr = nes_header(p)
        elif system == "Nintendo 64" and p.suffix.lower() not in ARCHIVE_EXT:
            rom.hdr = n64_order(p)
        elif system == "Super Nintendo" and deep and p.suffix.lower() not in ARCHIVE_EXT:
            rom.hdr = snes_layout(p)
        roms.append(rom)
        if i % 25 == 0:
            stage(i, len(todo))
    return roms


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(roms: list, progress=lambda d, t: None, cancel=None) -> bool:
    """Mark exact duplicates. Returns False when stopped early."""
    for r in roms:
        r.dup_of = ""
    by_size = {}
    for r in roms:
        if not r.companions and r.size > 0:
            by_size.setdefault(r.size, []).append(r)
    groups = [g for g in by_size.values() if len(g) > 1]
    total, done, seen = sum(len(g) for g in groups), 0, {}
    for g in groups:
        for r in g:
            if cancel is not None and cancel.is_set():
                return False
            try:
                key = (r.size, md5_file(r.path))
                if key in seen:
                    r.dup_of = str(seen[key].path)
                else:
                    seen[key] = r
            except OSError:
                pass
            done += 1
            progress(done, total)
    return True


def volume_fs(path) -> str:
    """File system of the drive holding path, lower-case ('fat32', 'exfat', 'ntfs'...), or ''."""
    try:
        path = os.path.abspath(str(path))
        if os.name == "nt":
            import ctypes
            drive = os.path.splitdrive(path)[0] + "\\"
            buf = ctypes.create_unicode_buffer(64)
            if ctypes.windll.kernel32.GetVolumeInformationW(
                    ctypes.c_wchar_p(drive), None, 0, None, None, None, buf, len(buf)):
                return buf.value.lower()
            return ""
        best, fs = "", ""
        with open("/proc/mounts", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mnt = parts[1].replace("\\040", " ")
                if (path == mnt or path.startswith(mnt.rstrip("/") + "/")) and len(mnt) > len(best):
                    best, fs = mnt, parts[2].lower()
        return {"vfat": "fat32", "msdos": "fat32"}.get(fs, fs)
    except Exception:
        return ""


def _sub_ci(root: Path, dirs, name):
    """Child folder of root matching name case-insensitively (FAT cards keep any case)."""
    d = next((x for x in dirs if x.lower() == name), None)
    return root / d if d else None


def switch_card_info(root: Path, dirs, root_files) -> dict:
    """What a Switch SD card holds: Atmosphere, hekate, homebrew installers, emuMMC."""
    atmo = _sub_ci(root, dirs, "atmosphere")
    boot = _sub_ci(root, dirs, "bootloader")
    hb = _sub_ci(root, dirs, "switch")
    hb_files = set()
    if hb:
        try:
            for x in hb.iterdir():
                if x.is_file():
                    hb_files.add(x.name.lower())
                elif x.is_dir():  # most homebrew lives in /switch/<App>/<App>.nro
                    hb_files.update(n for n in _ls_files(x) if n.endswith(".nro"))
        except OSError:
            pass
    lower_root = {f.lower() for f in root_files}
    return {
        "atmosphere": bool(atmo),
        "package3": bool(atmo) and any(n in ("package3", "fusee-secondary.bin")
                                       for n in _ls_files(atmo)),
        "hekate": bool(boot) and "hekate_ipl.ini" in _ls_files(boot),
        "payload": "payload.bin" in lower_root or any(
            f.startswith("hekate_ctcaer") and f.endswith(".bin") for f in lower_root),
        "emummc": bool(_sub_ci(root, dirs, "emummc")),
        "homebrew": sum(1 for n in hb_files if n.endswith(".nro")),
        "installers": sorted(v for k, v in SWITCH_INSTALLERS.items() if k in hb_files),
    }


def read_card(root):
    """Inspect a Pocket SD card: installed cores, their platform ids and extensions."""
    info = {"is_card": False, "platforms": set(), "exts": {}, "cores": [],
            "dirs": [], "exists": False, "root_files": [], "has_menu": False,
            "emulators": [], "emulators_ini": False, "ipl": [],
            "sd2snes": None, "duo_ready": False, "duo_bios": [], "switch": None, "fs": ""}
    if not root or not Path(root).is_dir():
        return info
    root = Path(root)
    info["exists"] = True
    try:
        info["dirs"] = sorted(d.name for d in root.iterdir() if d.is_dir())
    except OSError:
        pass
    try:
        info["root_files"] = sorted(f.name for f in root.iterdir() if f.is_file())
    except OSError:
        pass
    menu = next((root / d for d in info["dirs"] if d.lower() == "menu"), None)
    if menu:  # SummerCart64: /menu/emulators, /menu/64ddipl, /menu/emulators.ini
        info["has_menu"] = True

        def ls(p):
            try:
                return sorted(x.name.lower() for x in p.iterdir() if x.is_file())
            except OSError:
                return []
        for sub in ("emulators", "64ddipl"):
            d = next((menu / x.name for x in menu.iterdir()
                      if x.is_dir() and x.name.lower() == sub), None) if menu.is_dir() else None
            info["emulators" if sub == "emulators" else "ipl"] = ls(d) if d else []
        info["emulators_ini"] = "emulators.ini" in ls(menu)
    sd = next((root / d for d in info["dirs"] if d.lower() == "sd2snes"), None)
    if sd:  # SD2SNES / FXPAK Pro firmware folder
        info["sd2snes"] = _ls_files(sd)
    if any(d.lower() == "atmosphere" for d in info["dirs"]):  # Switch running Atmosphere
        info["switch"] = switch_card_info(root, info["dirs"], info["root_files"])
    info["fs"] = volume_fs(root)
    common = root / "Assets" / "pce" / "common"
    if common.is_dir():  # Analogue Duo
        info["duo_ready"] = True
        try:
            bios = next((x for x in common.iterdir() if x.is_dir() and x.name.lower() == "bios"), None)
        except OSError:
            bios = None
        info["duo_bios"] = [n for n in _ls_files(bios) if n.endswith(".pce")] if bios else []
    info["is_card"] = (root / "Assets").is_dir() or (root / "Cores").is_dir()
    cores_dir = root / "Cores"
    if not cores_dir.is_dir():
        return info
    for core in sorted(cores_dir.iterdir()):
        try:
            meta = json.loads((core / "core.json").read_text(encoding="utf-8-sig"))["core"]["metadata"]
            ids = list(meta.get("platform_ids") or [])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        exts = set()
        try:
            slots = json.loads((core / "data.json").read_text(encoding="utf-8-sig"))["data"]["data_slots"]
            for slot in slots:
                if "bios" in str(slot.get("name", "")).lower():
                    continue
                for e in slot.get("extensions") or []:
                    exts.add("." + str(e).lower().lstrip("."))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        info["cores"].append(core.name)
        for pid in ids:
            info["platforms"].add(pid)
            info["exts"].setdefault(pid, set()).update(exts)
    return info


def sort_name(rom) -> str:
    """Name used for A-Z folders: a package's own title, else the file name."""
    info = getattr(rom, "pkg", None)
    return (info or {}).get("title") or rom.path.stem


def rom_release_type(rom) -> str:
    """Release-type folder: Games / Updates / DLC... for packages, else from the name tags."""
    info = getattr(rom, "pkg", None)
    if info and info.get("kind"):
        return PKG_KIND_FOLDERS.get(info["kind"], "Other")
    return release_type(rom.path.stem)


# ---- arcade (MAME / FBNeo) sorting --------------------------------------
# Arcade zips are named after the emulator's short name (sf2.zip, mslug.zip): the emulator
# finds a game by that name, so they are never renamed or extracted, only their folder
# changes. What a game is (working? category? clone of what?) comes from files the user
# picks: catver.ini (categories) and a MAME / FBNeo DAT (status, parent / clone, BIOS).
ARCADE = "Arcade"
ARCADE_CACHE = Path.home() / ".rom_organizer_arcade.json"
ARCADE_CACHE_VERSION = 1
ARC_CAT_OFF, ARC_CAT_MAIN, ARC_CAT_FULL = "Off", "Main category", "Category / subcategory"
ARC_CAT_OPTIONS = [ARC_CAT_OFF, ARC_CAT_MAIN, ARC_CAT_FULL]
ARCADE_DEFAULTS = {"working": True, "category": ARC_CAT_MAIN, "clones": True, "nongames": True,
                   "catver": "", "dat": ""}
ARC_NOT_WORKING = "_Not working"
ARC_NON_GAMES = "_Non-games"
ARC_CLONES = "Clones"
ARC_UNCATEGORIZED = "_Uncategorized"
# BIOS sets, for when no DAT says so (a DAT's isbios wins)
ARCADE_BIOS = {"neogeo", "pgm", "naomi", "naomi2", "naomigd", "awbios", "hod2bios", "f355bios",
               "airlbios", "stvbios", "skns", "cpzn1", "cpzn2", "tps", "taitofx1", "taitogn",
               "nss", "playch10", "decocass", "megatech", "megaplay", "hikaru", "chihiro",
               "triforce", "segasp", "sys573", "konamigv", "coh1000c", "coh1000a", "coh1000t",
               "coh3002c", "coh3002t", "atarisy1", "isgsm", "crysbios", "konendev", "ar_bios",
               "aleck64", "macsbios", "galgbios", "bubsys", "hng64", "lindbios", "pgm3",
               "sammymdl", "cdibios", "neocdz", "3dobios", "gq863"}


def _arc_nongame_kind(category: str):
    """Non-game folder for a catver.ini category, or None for a game."""
    c = (category or "").lower()
    if not c:
        return None
    if c.startswith("system / bios") or c == "bios":
        return "BIOS"
    if c.startswith("system / device") or c.startswith("device"):
        return "Devices"
    if "mahjong" in c:
        return "Mahjong"
    if c.startswith(("casino", "slot machine", "gambling", "medal game", "pachinko",
                     "pachislot", "lottery", "bingo")):
        return "Gambling"
    if c.startswith("quiz"):
        return "Quiz"
    if c.startswith("electromechanical"):
        return "Mechanical"
    return None


def _arc_clean_category(category: str) -> str:
    """'Fighter / Versus * Mature *' -> 'Fighter / Versus'."""
    return re.sub(r"\s*\*\s*mature\s*\*\s*", " ", category or "", flags=re.I).strip()


def parse_catver(text: str) -> dict:
    """short name -> category from a catver.ini (only its [Category] section).

    Also reads the per-category layout of progettosnaps' category.ini ([Fighter / Versus]
    followed by one short name per line)."""
    cats, section, any_section = {}, "", False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section, any_section = line[1:-1].strip(), True
            continue
        if "=" in line:
            if section.lower() == "category" or not any_section:
                name, _, cat = line.partition("=")
                name, cat = name.strip().lower(), _arc_clean_category(cat)
                if name and cat:
                    cats[name] = cat
        elif section and section.lower() not in ("folder_settings", "root_folder", "veradded",
                                                 "category", "version"):
            cats.setdefault(line.lower(), _arc_clean_category(section))
    return cats


def _arc_entry(attrs: dict, status: str = "", protection: bool = False) -> dict:
    e = {}
    clone = (attrs.get("cloneof") or "").strip().lower()
    if clone:
        e["parent"] = clone
    if attrs.get("isbios") == "yes":
        e["bios"] = 1
    if attrs.get("isdevice") == "yes" or attrs.get("runnable") == "no":
        e["device"] = 1
    if attrs.get("ismechanical") == "yes":
        e["mech"] = 1
    if status:
        e["status"] = status
    if protection:
        e["prot"] = 1
    return e


def parse_dat_xml(source) -> dict:
    """short name -> {parent, status, bios, device, mech, prot} from a MAME -listxml file or
    a Logiqx XML DAT (MAME, FBNeo). Streams, so a 250 MB listxml is fine."""
    import xml.etree.ElementTree as ET
    out = {}
    for _, el in ET.iterparse(source, events=("end",)):
        tag = el.tag.rsplit("}", 1)[-1]
        if tag not in ("machine", "game"):
            continue
        name = (el.get("name") or "").strip().lower()
        if name:
            status, prot = "", False
            drv = next((c for c in el if c.tag.rsplit("}", 1)[-1] == "driver"), None)
            if drv is not None:
                status = (drv.get("status") or "").lower()
                if (drv.get("protection") or "").lower() == "preliminary":
                    prot = True
            for c in el:
                if c.tag.rsplit("}", 1)[-1] == "feature" and c.get("type") == "protection" \
                        and (c.get("status") or "").lower() == "unemulated":
                    prot = True
            out[name] = _arc_entry(dict(el.attrib), status, prot)
        el.clear()
    return out


_CMP_BLOCK = re.compile(r"^\s*(game|machine|resource)\s*\(", re.M)


def parse_dat_cmp(text: str) -> dict:
    """Same as parse_dat_xml for a ClrMamePro text DAT: game ( name x cloneof y ... )."""
    out = {}
    starts = [m for m in _CMP_BLOCK.finditer(text)]
    for i, m in enumerate(starts):
        body = text[m.end():starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        body = re.sub(r"\b(rom|disk|sample|biosset|chip|display|sound|input|dipswitch)\s*\("
                      r"[^()]*\)", " ", body)  # drop file lists, keep header fields
        def field_(key):
            mm = re.search(r"(?<![\w])" + key + r"\s+(\"[^\"]*\"|\S+)", body)
            return mm.group(1).strip('"') if mm else ""
        name = field_("name").lower()
        if not name:
            continue
        attrs = {"cloneof": field_("cloneof")}
        if m.group(1) == "resource":
            attrs["isbios"] = "yes"
        drv = re.search(r"driver\s*\(([^()]*)\)", body)
        status = ""
        if drv:
            sm = re.search(r"status\s+(\w+)", drv.group(1))
            status = sm.group(1).lower() if sm else ""
        out[name] = _arc_entry(attrs, status)
    return out


def parse_dat_file(path: Path) -> dict:
    with open(path, "rb") as f:
        head = f.read(4096).lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"<"):
        return parse_dat_xml(str(path))
    return parse_dat_cmp(Path(path).read_text(encoding="utf-8", errors="replace"))


class ArcadeInfo:
    """What the user's catver.ini and DAT say about arcade sets (all keys lower-case)."""

    def __init__(self, cats=None, dat=None):
        self.cats = cats or {}
        self.dat = dat or {}

    def __bool__(self):
        return bool(self.cats or self.dat)

    @staticmethod
    def key(rom) -> str:
        return rom.path.stem.strip().lower()

    def parent(self, name: str) -> str:
        return self.dat.get(name, {}).get("parent", "")

    def category(self, name: str) -> str:
        """A clone files under its parent's category, so the family stays together."""
        par = self.parent(name)
        return (self.cats.get(par) if par else "") or self.cats.get(name, "")

    def non_game(self, name: str):
        """BIOS / Devices / Mahjong / Gambling / Quiz / Mechanical, or None for a game."""
        e = self.dat.get(name, {})
        if e.get("bios") or (not self.dat and name in ARCADE_BIOS):
            return "BIOS"
        if e.get("device"):
            return "Devices"
        kind = _arc_nongame_kind(self.cats.get(name, ""))
        if kind:
            return kind
        if e.get("mech"):
            return "Mechanical"
        return None

    def working(self, name: str):
        """True / False from the DAT's driver status, None when the DAT doesn't say.
        'imperfect' counts as working (MAME's own meaning: playable with flaws);
        'preliminary' or unemulated protection is not working."""
        e = self.dat.get(name)
        if not e:
            return None
        if e.get("prot"):
            return False
        st = e.get("status", "")
        if st in ("good", "imperfect"):
            return True
        if st == "preliminary":
            return False
        return None


def _arc_cache_load() -> dict:
    try:
        data = json.loads(ARCADE_CACHE.read_text())
        return data if data.get("v") == ARCADE_CACHE_VERSION else {}
    except (OSError, ValueError, AttributeError):
        return {}


def _arc_file_key(path: Path) -> str:
    st = path.stat()
    return f"{path.resolve()}|{st.st_size}|{int(st.st_mtime)}"


def load_arcade_info(catver: str = "", dat: str = "", use_cache: bool = True):
    """ArcadeInfo from the chosen files, plus a list of problems to show. Parsed files are
    cached (keyed by path, size and date) so a big listxml is only read once."""
    cache = _arc_cache_load() if use_cache else {}
    out, problems, changed = {}, [], False
    for kind, p, parse in (("catver", catver, lambda q: parse_catver(
            q.read_text(encoding="utf-8", errors="replace"))), ("dat", dat, parse_dat_file)):
        out[kind] = {}
        if not p:
            continue
        path = Path(p).expanduser()
        try:
            k = _arc_file_key(path)
            hit = cache.get(kind)
            if hit and hit.get("key") == k:
                out[kind] = hit["data"]
                continue
            data = parse(path)
            if not data:
                problems.append(f"{path.name}: no games found in it")
            out[kind] = data
            cache[kind] = {"key": k, "data": data}
            changed = True
        except Exception as e:  # unreadable / not XML / missing: say so, keep going
            problems.append(f"{path.name}: {e.__class__.__name__}: {e}")
    if changed and use_cache:
        cache["v"] = ARCADE_CACHE_VERSION
        try:
            ARCADE_CACHE.write_text(json.dumps(cache))
        except OSError:
            pass
    return ArcadeInfo(out["catver"], out["dat"]), problems


def arcade_rel(rom, info: ArcadeInfo, opts: dict, present: set):
    """Folder under the Arcade folder for one set, or None to leave the normal layout.

    present: short names in the list, so a clone whose parent isn't there stays with
    the games instead of hiding in Clones."""
    if rom.system != ARCADE or not info:
        return None
    if not (opts.get("nongames", True) or opts.get("working", True) or opts.get("clones", True)
            or opts.get("category", ARC_CAT_MAIN) != ARC_CAT_OFF):
        return None  # every arcade option off: the normal folders apply
    name = ArcadeInfo.key(rom)
    parts = []
    if opts.get("nongames", True):
        kind = info.non_game(name)
        if kind:
            return Path(ARC_NON_GAMES) / kind
    if opts.get("working", True) and info.working(name) is False:
        parts.append(ARC_NOT_WORKING)
    mode = opts.get("category", ARC_CAT_MAIN)
    if mode != ARC_CAT_OFF and info.cats:
        cat = info.category(name)
        if not cat:
            parts.append(ARC_UNCATEGORIZED)
        else:
            bits = [safe(b.strip()) for b in cat.split("/") if b.strip()]
            parts.extend(bits[:1] if mode == ARC_CAT_MAIN else bits)
    par = info.parent(name)
    if opts.get("clones", True) and par and par in present:
        parts.append(ARC_CLONES)
    return Path(*parts) if parts else Path(".")


# ---- list filters: region and type --------------------------------------
FILTER_REGIONS = ["USA", "Europe", "Japan", "World", "Asia", "Korea", "Brazil", "Other", "Unknown"]
_REGION_BUCKET = {
    "USA": "USA", "Canada": "USA", "Europe": "Europe", "Germany": "Europe", "France": "Europe",
    "Spain": "Europe", "Italy": "Europe", "Netherlands": "Europe", "Sweden": "Europe",
    "UK": "Europe", "Scandinavia": "Europe", "Japan": "Japan", "World": "World",
    "Asia": "Asia", "China": "Asia", "Hong Kong": "Asia", "Taiwan": "Asia",
    "Korea": "Korea", "Brazil": "Brazil", "Unknown": "Unknown", "": "Unknown",
}
FILTER_TYPES = ["Games", "Updates", "DLC", "Demos", "Betas & Prototypes", "Hacks & Translations",
                "Homebrew", "Unlicensed", "Apps & other"]
_SWITCH_TID = re.compile(r"\[(0100[0-9A-F]{12})\]", re.I)


def region_buckets(region: str) -> set:
    """Filter buckets of a region text: 'USA/Europe' -> {'USA', 'Europe'}, 'Australia' -> {'Other'}."""
    parts = [p.strip() for p in (region or "Unknown").split("/")]
    return {_REGION_BUCKET.get(p, "Other") for p in parts} or {"Unknown"}


def switch_kind(name: str) -> str:
    """Game / Update / DLC of a Switch file from its [TitleID] or [UPD] / [DLC] tags."""
    tags = " ".join(re.findall(r"[\(\[]([^\)\]]*)[\)\]]", name)).lower()
    if re.search(r"\b(upd|update|patch)\b", tags):
        return "Updates"
    if re.search(r"\b(dlc|addon|add-on)\b", tags):
        return "DLC"
    m = _SWITCH_TID.search(name)
    if m:
        tail = m.group(1).upper()[-3:]
        if tail == "800":
            return "Updates"
        if tail != "000":
            return "DLC"
    return "Games"


def rom_type(rom) -> str:
    """Type shown by the Type filter (one of FILTER_TYPES)."""
    info = getattr(rom, "pkg", None)
    if info and info.get("kind"):
        return {"Game": "Games", "Update": "Updates", "DLC": "DLC"}.get(info["kind"],
                                                                        "Apps & other")
    if rom.path.suffix.lower() in (".nsp", ".nsz", ".xci", ".xcz"):
        kind = switch_kind(rom.path.name)
        if kind != "Games":
            return kind
    rt = release_type(rom.path.stem)
    return "Games" if rt == "Official" else rt


def passes_filters(rom, hidden_regions=(), hidden_types=()) -> bool:
    """True when the ROM isn't hidden: some region of it is shown, and its type is shown."""
    if hidden_regions and not (region_buckets(rom.region) - set(hidden_regions)):
        return False
    return not (hidden_types and rom_type(rom) in hidden_types)


def name_prefix(rom: Rom, n: int = 3) -> str:
    t = re.sub(r"[^A-Za-z0-9]", "", sort_name(rom))[:n]
    return (t[:1].upper() + t[1:].lower()) or "_"


# ---- rename while sorting: same parts, different orders -----------------
RENAME_KEEP = "Keep original names"
RENAME_PATTERNS = {  # menu text: order of the parts; a part a file doesn't have is left out
    "Title [Region]": ("title", "region"),
    "[Region] Title": ("region", "title"),
    "Title [Region] [ID] [vVersion]": ("title", "region", "id", "version"),
    "Title [ID] [vVersion]": ("title", "id", "version"),
    "[ID] Title [vVersion]": ("id", "title", "version"),
    "[ID] [Region] Title [vVersion]": ("id", "region", "title", "version"),
}
RENAME_OPTIONS = [RENAME_KEEP] + list(RENAME_PATTERNS)
_VERSION_TAG = re.compile(r"^(?:v\s?\d[\w.\-]*|rev\s*[\w.]+|version\s*\d[\w.]*)$", re.I)
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                   *(f"LPT{i}" for i in range(1, 10))}
RENAME_MAX = 180  # characters before the extension, well under Windows' 255


def _is_region_tag(tag: str) -> bool:
    parts = [p.strip().lower() for p in re.split(r"[,/]", tag) if p.strip()]
    return bool(parts) and all(p in REGION_MAP for p in parts)


def rename_parts(rom) -> dict:
    """Title / region / ID / version of a file, for the rename patterns.

    The title keeps every name tag that isn't the region, ID or version (Disc 1, Beta,
    languages, [UPD]...), so renamed files stay apart and nothing useful is lost."""
    region = "" if rom.region in ("", "Unknown") else ", ".join(
        p.strip() for p in rom.region.split("/") if p.strip())
    info = getattr(rom, "pkg", None)
    if info and (info.get("title") or "").strip():
        title = re.sub(r"\s+", " ", info["title"]).strip()
        if info.get("kind") and info["kind"] != "Game":
            title += f" [{info['kind']}]"
        version = info.get("version") or ""
        return {"title": title, "region": region, "id": info.get("title_id") or "",
                "version": ("v" + version) if version else ""}
    stem = rom.path.stem
    m = re.search(r"[\(\[]", stem)
    title = (stem[:m.start()] if m else stem).strip(" _-.")
    tid, version, extras = "", "", []
    for whole, inner in re.findall(r"([\(\[]([^\)\]]*)[\)\]])", stem):
        t = inner.strip()
        if not tid and re.fullmatch(r"0100[0-9A-Fa-f]{12}", t):
            tid = t.upper()
        elif not version and _VERSION_TAG.match(t):
            version = t if t[:1].lower() == "v" else t[:1].upper() + t[1:]
            version = re.sub(r"^v\s+", "v", version, flags=re.I)
        elif _is_region_tag(t):
            continue  # the detected region is used instead
        else:
            extras.append(whole)
    if rom.path.suffix.lower() in (".nsp", ".nsz", ".xci", ".xcz"):
        kind = switch_kind(rom.path.name)
        if kind != "Games" and not re.search(r"upd|update|patch|dlc|add-?on",
                                             " ".join(extras), re.I):
            extras.append("[Update]" if kind == "Updates" else "[DLC]")
    if title:
        title = " ".join([title] + extras)
    return {"title": title, "region": region, "id": tid, "version": version}


def renamed_file(rom, pattern: str) -> str:
    """New file name for a rename pattern, or "" to keep the current name."""
    order = RENAME_PATTERNS.get(pattern)
    if not order or rom.companions:  # disc sets: the .cue names its .bin files
        return ""
    parts = rename_parts(rom)
    if not parts["title"]:
        return ""
    bits = []
    for key in order:
        val = parts[key]
        if val:
            bits.append(val if key == "title" else f"[{val}]")
    stem = safe(re.sub(r"\s+", " ", " ".join(bits)))
    if len(stem) > RENAME_MAX:
        stem = stem[:RENAME_MAX].rstrip(" .")
    if stem.split(".")[0].upper() in _RESERVED_NAMES:
        stem += "_"
    return stem + rom.path.suffix.lower()


class _PlainSnes:
    """A Rom as it will be once written to the card as a plain .sfc (for warnings)."""

    def __init__(self, rom):
        self._rom = rom
        self.hdr = ""
        self.size = rom.size - (512 if rom.size % 1024 == 512 else 0) \
            if rom.hdr == "interleaved" else rom.size

    def __getattr__(self, k):
        return getattr(self._rom, k)


class Planner:
    """Decides where every ROM goes for the chosen device profile."""

    def __init__(self, profile, structure, dup_policy, card, roms, game_folders=False,
                 extract=False, by_maker=False, rename_pkg=False, rename=RENAME_KEEP,
                 arcade=None):
        self.profile, self.structure, self.dup_policy = profile, structure, dup_policy
        self.rename = rename if rename in RENAME_PATTERNS else RENAME_KEEP
        self.roms = roms
        self._names = None  # id(rom) -> new file name, collisions already numbered
        # arcade: (ArcadeInfo, options) for MAME / FBNeo sorting (Generic folders only)
        self.arcade = arcade if arcade and arcade[0] else None
        self.arcade_present = ({ArcadeInfo.key(r) for r in roms if r.system == ARCADE}
                               if self.arcade else set())
        self.game_folders = game_folders
        self.extract = extract  # archives get unpacked, so they are not a problem
        self.by_maker = by_maker  # Generic profile: Manufacturer / System / ...
        self.rename_pkg = rename_pkg  # PlayStation .pkg -> 'Title [ID] [Type] [vX].pkg'
        self.card = card or {"is_card": False, "platforms": set(), "exts": {}, "cores": [],
                             "dirs": [], "exists": False}
        self.limit = limit_for(profile)
        self.counts = Counter()
        self.chunk_label = {}  # id(rom) -> sub-range folder name for oversized folders
        if profile == PROFILE_GENERIC:
            return
        placed = []
        for r in roms:
            if r.dup_of and dup_policy != DUP_KEEP:
                continue
            pid = self.platform_id(r.system)
            if pid:
                self.counts[pid] += 1
                placed.append((r, pid))
        if self.limit:
            groups = defaultdict(list)
            for r, pid in placed:
                groups[(pid, self._base_sub(r, pid))].append(r)
            for items in groups.values():
                if len(items) <= self.limit:
                    continue
                items.sort(key=lambda r: sort_name(r).lower())
                parts = math.ceil(len(items) / self.limit)
                size = math.ceil(len(items) / parts)
                chunks = [items[i:i + size] for i in range(0, len(items), size)]
                for n in range(3, 13):  # one prefix width for the whole folder
                    labels = [f"{name_prefix(c[0], n)}-{name_prefix(c[-1], n)}" for c in chunks]
                    if len(set(labels)) == len(labels) and all(
                            name_prefix(c[0], n) != name_prefix(c[-1], n) for c in chunks):
                        break
                else:
                    labels = [f"{name_prefix(c[0], 12)}-{name_prefix(c[-1], 12)}" for c in chunks]
                    if len(set(labels)) != len(labels):
                        labels = [f"{lab} {i + 1}" for i, lab in enumerate(labels)]
                for chunk, label in zip(chunks, labels):
                    for r in chunk:
                        self.chunk_label[id(r)] = label

    def platform_id(self, system):
        """Pocket platform id, or the device folder name for jailbreak profiles."""
        if self.profile == PROFILE_DUO:
            return "pce" if system in ("TurboGrafx-16", "TurboGrafx-CD") else None
        if self.profile == PROFILE_POCKET:
            cands = POCKET_PLATFORMS.get(system)
            if not cands:
                return None
            for c in cands:
                if c in self.card["platforms"]:
                    return c
            return cands[0]
        layout = JB_LAYOUTS.get(self.profile)
        if layout:
            spec = layout["folders"].get(system)
            if not spec:
                return None
            aliases, default = spec
            for alias in aliases:  # reuse a folder that already exists on the card
                for d in self.card["dirs"]:
                    if re.sub(r"[^a-z0-9]", "", d.lower()) == alias:
                        return d
            return default
        return None

    def _region_dir(self, rom):
        region = rom.region.replace("/", "-")
        return "Unknown Region" if region == "Unknown" else safe(region)

    def _base_sub(self, rom, key):
        s = self.structure
        if s in (SUB_REGION_AZ, STRUCT_REGION_AZ):
            return f"{self._region_dir(rom)}/{letter_of(sort_name(rom))}"
        if s in (SUB_GROUPS, STRUCT_GROUPS):
            return letter_group(sort_name(rom))
        if s in (SUB_TYPE, STRUCT_TYPE):
            return rom_release_type(rom)
        if s in (SUB_REGION, STRUCT_REGION):
            return self._region_dir(rom)
        if s in (SUB_AZ, STRUCT_AZ) or (
                s == SUB_AUTO and self.limit and self.counts[key] > self.limit):
            return letter_of(sort_name(rom))
        return None

    def snes_fix(self, rom) -> str:
        """What a device card needs done to a SNES file on the way:
        'deinterleave' (MGD / Game Doctor HiROM -> plain .sfc), 'rename' (.mgd -> .sfc)
        or ''. The Generic profile (emulators) keeps files as they are."""
        if self.profile == PROFILE_GENERIC or rom.system != "Super Nintendo" or rom.companions:
            return ""
        if rom.hdr == "interleaved" and snes_can_deinterleave(rom.size):
            return "deinterleave"
        if rom.path.suffix.lower() == ".mgd" and rom.hdr != "interleaved":
            return "rename"
        return ""

    def file_name(self, rom):
        """Name the file gets at its destination."""
        name = self._file_name(rom)
        if self.snes_fix(rom):
            name = str(Path(name).with_suffix(".sfc"))
        return name

    def _file_name(self, rom):
        if rom.system == ARCADE:
            return rom.path.name  # MAME / FBNeo find a set by its zip name: never rename
        if self.rename != RENAME_KEEP:
            if self._names is None:
                self._names = self._plan_names()
            return self._names.get(id(rom), rom.path.name)
        return self._pkg_or_own_name(rom)

    def _pkg_or_own_name(self, rom):
        info = getattr(rom, "pkg", None)
        if self.rename_pkg and info and not rom.companions:
            return pkg_file_name(info, rom.path.suffix.lower()) or rom.path.name
        return rom.path.name

    def _plan_names(self):
        """Pattern names for every ROM; two that would land on the same name in the same
        folder get ' (2)', ' (3)'... (files already on disk are numbered when moved)."""
        names, used, renamed = {}, set(), []
        for r in self.roms:
            rel = self.rel_dir(r)
            if rel is None or r.companions:
                continue
            new = "" if r.system == ARCADE else renamed_file(r, self.rename)
            if new:
                renamed.append((r, rel, new))
            else:
                used.add((rel.as_posix().lower(), r.path.name.lower()))
        for r, rel, new in renamed:
            folder, stem, ext = rel.as_posix().lower(), new[:-len(r.path.suffix) or None], \
                r.path.suffix.lower()
            cand, n = new, 1
            while (folder, cand.lower()) in used:
                n += 1
                cand = f"{stem} ({n}){ext}"
            used.add((folder, cand.lower()))
            names[id(r)] = cand
        return names

    def rel_dir(self, rom):
        """Folder (relative to the library / SD root) or None to skip."""
        sysname = "_Unknown" if rom.system == "Unknown" else safe(rom.system)
        if rom.dup_of:
            if self.dup_policy == DUP_SKIP:
                return None
            if self.dup_policy == DUP_FOLDER:
                return Path("_Duplicates") / sysname
        if self.profile == PROFILE_GENERIC:
            base, key = Path(sysname), sysname
            if self.by_maker and rom.system != "Unknown":
                base = Path(safe(maker_of(rom.system))) / sysname
        else:
            pid = self.platform_id(rom.system)
            if pid is None:
                return None
            base = (Path("Assets") / pid / "common"
                    if self.profile in (PROFILE_POCKET, PROFILE_DUO) else Path(pid))
            key = pid
        arc = (arcade_rel(rom, self.arcade[0], self.arcade[1], self.arcade_present)
               if self.arcade and self.profile == PROFILE_GENERIC else None)
        sub = arc if arc is not None else self._base_sub(rom, key)
        if sub:
            base = base / sub
        label = self.chunk_label.get(id(rom))
        out = base / label if label else base
        if self.game_folders and self.profile == PROFILE_SC64:
            out = out / safe(rom.path.stem)  # stock layout: one folder per game
        return out

    def _sc64_warning(self, rom, ext):
        if ext in (".7z", ".rar"):
            return "Extract first - the menu only opens .zip"
        if ext == ".zip":
            return ""  # the menu browses and extracts zip archives itself
        system = rom.system
        if system == "Nintendo 64":
            if rom.hdr == "bad":
                return "Not a valid N64 ROM header"
            if rom.hdr in ("z64", "v64", "n64") and ext in (".z64", ".v64", ".n64") \
                    and ext != "." + rom.hdr:
                return f"Extension {ext} but the data is .{rom.hdr} byte order"
            if rom.size % 4:
                return "Size isn't a multiple of 4 - bad dump?"
            if rom.size > 64 * 1024 * 1024:
                return "Larger than 64 MiB"
        if system == "Nintendo NES" and rom.hdr == "bad":
            return "No iNES header (Neon64 needs one)"
        if system == "Super Nintendo" and rom.hdr == "interleaved":
            return "Interleaved HiROM (MGD layout) of an odd size - convert it with uCON64"
        exts = SC64_EXTS.get(system)
        if exts and ext not in exts:
            return "Menu expects " + "/".join(sorted(exts))
        card = self.card
        if card.get("has_menu"):
            emu = SC64_EMULATORS.get(system)
            if emu and not card.get("emulators_ini") and emu.lower() not in card.get("emulators", []):
                return f"{emu} missing from menu/emulators"
            if system == "Nintendo 64DD" and not card.get("ipl"):
                return "No 64DD IPL in menu/64ddipl"
        return ""

    def _duo_warning(self, rom, ext):
        if ext in ARCHIVE_EXT:
            return "Unzip first - the Duo reads loose files"
        if rom.system == "TurboGrafx-CD":
            if ext != ".cue":
                return "Duo needs a .cue + .bin set (one folder per game)"
            return ""
        if ext not in (".pce", ".sgx"):
            return "Rename to .pce (.sgx forces SuperGrafx)"
        if rom.size % 8192 == 512:
            return "Has a 512-byte copier header - headerless is safer"
        return ""

    def _sd2snes_warning(self, rom, ext):
        if ext in ARCHIVE_EXT:
            return "Extract first - the cart reads loose ROM files"
        if rom.system == "Super Nintendo":
            if rom.hdr == "interleaved":
                return "Interleaved HiROM (MGD layout) of an odd size - convert it with uCON64"
            if ext not in SD2SNES_EXTS:
                return "Unusual extension - rename to .sfc"
            if rom.size > 16 * 1024 * 1024:
                return "Larger than 128 Mbit"
            files = self.card.get("sd2snes")
            if ext == ".bs" and files is not None and "bsxbios.bin" not in files:
                return "Satellaview needs sd2snes/bsxbios.bin"
            if rom.size % 1024 == 512:
                return "Has a 512-byte copier header"
        pid = self.platform_id(rom.system)
        if self.card.get("exists") and pid and pid not in self.card["dirs"]:
            return f"Folder '{pid}' will be created"
        return ""

    def warning(self, rom):
        if self.profile == PROFILE_GENERIC:
            return ""
        ext = rom.path.suffix.lower()
        if self.extract and ext in ARCHIVE_EXT:
            return ""
        if self.snes_fix(rom):  # written as a plain .sfc on the way (see snes_fix)
            ext, rom = ".sfc", _PlainSnes(rom)
        if self.profile == PROFILE_DUO:
            return self._duo_warning(rom, ext)
        if self.profile == PROFILE_SD2SNES:
            return self._sd2snes_warning(rom, ext)
        if self.profile == PROFILE_SC64:
            return self._sc64_warning(rom, ext)
        if ext in ARCHIVE_EXT:
            return "Unzip first - device can't read archives"
        if self.profile == PROFILE_SWITCH and rom.size > FAT32_MAX \
                and self.card.get("fs") == "fat32":
            return "Over 4 GB - a FAT32 card can't hold it (use exFAT or compress to NSZ)"
        pid = self.platform_id(rom.system)
        if self.profile == PROFILE_POCKET:
            if self.card["is_card"]:
                if pid and self.card["platforms"] and pid not in self.card["platforms"]:
                    return f"No '{pid}' core installed"
                exts = self.card["exts"].get(pid)
                if exts and ext not in exts and not rom.companions:
                    return f"Core doesn't list {ext}"
            return ""
        if self.profile == PROFILE_SUPERNT and rom.system == "Super Nintendo" \
                and rom.hdr == "interleaved":
            return "Interleaved HiROM (MGD layout) of an odd size - convert it with uCON64"
        if self.card.get("exists") and pid and pid not in self.card["dirs"]:
            return f"Folder '{pid}' will be created"
        if self.profile == PROFILE_NTMINI:
            if rom.system == "Intellivision" and ext != ".intv":
                return "Needs INTV2 (.intv) format"
            if rom.system == "Famicom Disk System" and rom.size % 65500:
                return "FDS image has a header (needs N x 65500 bytes)"
            if rom.system == "Nintendo NES":
                if rom.hdr == "bad":
                    return "No iNES header"
                if rom.hdr == "ines":
                    return "iNES 1.0 header - NES 2.0 advised"
        return ""

    def skip_text(self, rom):
        if rom.dup_of and self.dup_policy == DUP_SKIP:
            return "Duplicate - skipped"
        if rom.system == "Unknown":
            return "Needs a system"
        return "Not supported on this device"


def unique_file(p: Path) -> Path:
    if not p.exists():
        return p
    n = 1
    while True:
        cand = p.with_name(f"{p.stem} ({n}){p.suffix}")
        if not cand.exists():
            return cand
        n += 1


def unique_dir(p: Path) -> Path:
    cand, n = p, 0
    while cand.exists():
        n += 1
        cand = p.with_name(f"{p.name} ({n})")
    return cand


def prune_empty(start: Path, stop: Path):
    """Remove empty folders from `start` upward, never touching `stop`."""
    try:
        stop = stop.resolve()
    except OSError:
        return
    cur = start
    while True:
        try:
            resolved = cur.resolve()
            if resolved == stop or stop not in resolved.parents:
                break
            cur.rmdir()  # only succeeds when empty
        except OSError:
            break
        cur = cur.parent


def prune_limit(src: Path, root: Path, protect_top: bool = False) -> Path:
    """Never prune a Pocket platform's 'common' folder (or, on jailbreak cards,
    the top-level system folders the firmware looks for)."""
    if protect_top:
        try:
            rel = src.relative_to(root)
            if len(rel.parts) >= 2:
                return root / rel.parts[0]
        except ValueError:
            pass
    try:
        rel = src.relative_to(root / "Assets")
        if len(rel.parts) >= 3 and rel.parts[1] == "common":
            return root / "Assets" / rel.parts[0] / "common"
    except ValueError:
        pass
    return root


def migrate_saves(src: Path, dst: Path, root: Path, log: list):
    """The Pocket mirrors Assets/ in Saves/, so saves must follow moved ROMs."""
    try:
        old = src.relative_to(root / "Assets")
        new = dst.relative_to(root / "Assets")
    except ValueError:
        return
    if len(old.parts) < 3 or old.parts[1] != "common" or len(new.parts) < 3 or new.parts[1] != "common":
        return
    old_dir, new_dir = root / "Saves" / old.parent, root / "Saves" / new.parent
    if not old_dir.is_dir():
        return
    try:
        for f in list(old_dir.iterdir()):
            if f.is_file() and f.stem == src.stem:
                target = new_dir / (dst.stem + f.suffix)
                if target == f or target.exists():
                    continue
                new_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(target))
                log.append({"op": "move", "src": str(f), "dst": str(target)})
        prune_empty(old_dir, root / "Saves" / old.parts[0] / "common")
    except OSError:
        pass


def migrate_saves_sc64(src: Path, dst: Path, log: list):
    """N64FlashcartMenu keeps <ROM name>.sav in a 'saves' folder next to the ROM
    (or beside it when that setting is off). Move saves along with the ROM."""
    try:
        for folder, in_saves in ((src.parent / "saves", True), (src.parent, False)):
            if not folder.is_dir():
                continue
            target_dir = dst.parent / "saves" if in_saves else dst.parent
            for f in list(folder.iterdir()):
                if f.is_file() and f.stem == src.stem and f.suffix.lower() in SAVE_EXTS:
                    target = target_dir / (dst.stem + f.suffix)
                    if target == f or target.exists():
                        continue
                    target_dir.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), str(target))
                    log.append({"op": "move", "src": str(f), "dst": str(target)})
    except OSError:
        pass


ARCHIVE_JUNK = IGNORE_EXT | {".diz", ".sfv"}
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FROZEN = bool(getattr(sys, "frozen", False))  # running as the PyInstaller .exe
RUN_NSZ_FLAG = "--run-nsz"  # `<exe> --run-nsz <nsz args>` runs the bundled nsz
# Folder of the app: the .exe's folder when frozen (__file__ is a temp dir there)
APP_DIR = Path(sys.executable if FROZEN else __file__).resolve().parent
_7Z_PATHS = (r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe",
             "/usr/local/bin/7zz", "/opt/homebrew/bin/7zz", "/opt/homebrew/bin/7z")


def _py7zr():
    try:
        import py7zr
        return py7zr
    except Exception:
        return None


def _archive_tool(ext: str):
    """(kind, executable) of something that can read .7z / .rar, or (None, None)."""
    for n in ("7z", "7zz", "7za", "7zr"):
        p = shutil.which(n)
        if p:
            return "7z", p
    for p in _7Z_PATHS:
        if os.path.isfile(p):
            return "7z", p
    if ext == ".rar":
        for n in ("unrar", "rar"):
            p = shutil.which(n)
            if p:
                return "rar", p
    p = shutil.which("bsdtar")
    return ("tar", p) if p else (None, None)


def _run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          timeout=timeout, creationflags=_NO_WINDOW)


def archive_members(path: Path):
    """File names inside a .zip / .7z / .rar, or None when it can't be listed."""
    ext = path.suffix.lower()
    try:
        if ext == ".zip":
            with zipfile.ZipFile(path) as zf:
                return [i.filename for i in zf.infolist() if not i.is_dir()]
        if ext == ".7z" and _py7zr():
            with _py7zr().SevenZipFile(path) as z:
                return [i.filename for i in z.list() if not i.is_directory]
        kind, tool = _archive_tool(ext)
        if not tool:
            return None
        if kind == "7z":
            out = _run([tool, "l", "-slt", "-ba", str(path)]).stdout
            names = []
            for block in out.split("\n\n"):
                kv = dict(line.split(" = ", 1) for line in block.splitlines() if " = " in line)
                if "Path" in kv and kv.get("Folder", "-") != "+":
                    names.append(kv["Path"])
            return names
        cmd = [tool, "lb", str(path)] if kind == "rar" else [tool, "-tf", str(path)]
        return [n for n in _run(cmd).stdout.splitlines() if n and not n.endswith("/")]
    except Exception:  # corrupt / encrypted / unsupported archive: just can't be listed
        return None


def sniff_archive(path: Path):
    for n in archive_members(path) or []:
        e = Path(n).suffix.lower()
        if e in EXT_TO_SYSTEM:
            return [EXT_TO_SYSTEM[e]], f"{e} file inside {Path(n).name}", "Archive"
    return None


def extract_to_temp(path: Path, tmp: Path):
    ext = path.suffix.lower()
    if ext == ".zip":
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                name = Path(info.filename.replace("\\", "/")).name  # never trust stored folders
                if info.is_dir() or not name:
                    continue
                dst = unique_file(tmp / name)
                with zf.open(info) as src, open(dst, "wb") as out:
                    shutil.copyfileobj(src, out)
        return
    if ext == ".7z" and _py7zr():
        with _py7zr().SevenZipFile(path) as z:
            z.extractall(tmp)
        return
    kind, tool = _archive_tool(ext)
    if not tool:
        raise RuntimeError("No extractor for " + ext + " files - install 7-Zip "
                           "(or run: pip install py7zr for .7z)")
    if kind == "7z":
        cmd = [tool, "x", "-y", f"-o{tmp}", str(path)]
    elif kind == "rar":
        cmd = [tool, "x", "-y", "-inul", str(path), str(tmp) + os.sep]
    else:
        cmd = [tool, "-xf", str(path), "-C", str(tmp)]
    r = _run(cmd, timeout=3600)
    if r.returncode not in (0, 1):
        raise RuntimeError((r.stderr or r.stdout or "extractor failed").strip().splitlines()[-1])


def extract_rom(path: Path, target_dir: Path, dest_root: Path, log: list) -> int:
    """Extract the ROM files of an archive into target_dir (disc sets get their own
    folder). Every extracted file is logged as a 'copy' so Undo removes it again."""
    dest_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".rom_extract_", dir=str(dest_root)))
    try:
        extract_to_temp(path, tmp)
        files = sorted(p for p in tmp.rglob("*")
                       if p.is_file() and p.suffix.lower() not in ARCHIVE_JUNK)
        if not files:
            raise RuntimeError("no ROM files inside the archive")
        out_dir = target_dir
        if any(f.suffix.lower() in (".cue", ".gdi") for f in files) \
                and target_dir.name not in (path.stem, safe(path.stem)):
            out_dir = unique_dir(target_dir / safe(path.stem))
        out_dir.mkdir(parents=True, exist_ok=True)
        for f in files:
            dst = unique_file(out_dir / f.name)
            shutil.move(str(f), str(dst))
            log.append({"op": "copy", "src": str(path), "dst": str(dst)})
        return len(files)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sd2snes_sidecars(src: Path) -> list:
    """Saves, MSU-1 data/audio, cheats and patches that sit next to an SD2SNES ROM."""
    out = []
    pcm = re.compile(re.escape(src.stem) + r"-\d+\.pcm", re.I)
    try:
        for f in src.parent.iterdir():
            if not f.is_file() or f == src:
                continue
            if (f.stem == src.stem and f.suffix.lower() in SD2SNES_SIDECARS) or pcm.fullmatch(f.name):
                out.append(f)
    except OSError:
        pass
    return out


def write_deinterleaved(src: Path, dst: Path, mode: str, log: list):
    """Write an MGD / Game Doctor HiROM as a plain .sfc. On a move the original goes
    away and Undo rebuilds it byte for byte (copier header included)."""
    data = src.read_bytes()
    plain = snes_deinterleave(data)
    tmp = dst.with_name(dst.name + ".part")
    tmp.write_bytes(plain)
    os.replace(tmp, dst)
    shutil.copystat(src, dst)
    if mode == "move":
        hdr = data[:512] if len(data) % 1024 == 512 else b""
        log.append({"op": "unmgd", "src": str(src), "dst": str(dst), "hdr": hdr.hex()})
        src.unlink()
    else:
        log.append({"op": "copy", "src": str(src), "dst": str(dst)})


def organize_worker(plan, mode, dest_root: Path, source_root: Path, prune, move_saves, q,
                    protect_top=False, saves_dirs=False, extract=False, delete_archive=False,
                    cancel=None):
    log, errors, skipped, total, stopped = [], [], 0, len(plan), False
    for i, (rom, rel, *rest) in enumerate(plan, 1):
        name = rest[0] if rest else rom.path.name  # (rom, rel[, new file name[, snes fix]])
        fix = rest[1] if len(rest) > 1 else ""
        if cancel is not None and cancel.is_set():
            stopped = True  # finish cleanly: everything done so far stays undoable
            break
        try:
            target_dir = dest_root / rel
            if extract and rom.path.suffix.lower() in ARCHIVE_EXT and rom.system != ARCADE:
                extract_rom(rom.path, target_dir, dest_root, log)
                if delete_archive and mode == "move":
                    rom.path.unlink()
                    if prune:
                        prune_empty(rom.path.parent, prune_limit(rom.path, source_root, protect_top))
                if i % 3 == 0 or i == total:
                    q.put(("org_progress", i, total))
                continue
            if rom.companions:
                same = target_dir.name in (rom.path.stem, safe(rom.path.stem))
                folder = target_dir if same else target_dir / rom.path.stem
                if rom.path.parent == folder:
                    skipped += 1
                    continue
                folder = unique_dir(folder)
                pairs = [(f, folder / f.name) for f in [rom.path] + rom.companions]
            else:
                dst = target_dir / name
                if dst == rom.path:
                    skipped += 1
                    continue
                pairs = [(rom.path, unique_file(dst))]
            for src, dst in pairs:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if fix == "deinterleave":
                    write_deinterleaved(src, dst, mode, log)
                elif mode == "move":
                    shutil.move(str(src), str(dst))
                else:
                    shutil.copy2(src, dst)
                if fix != "deinterleave":
                    log.append({"op": mode, "src": str(src), "dst": str(dst)})
                if move_saves == "sd2snes" and not rom.companions:
                    for f in sd2snes_sidecars(src):
                        t = dst.parent / (dst.stem + f.name[len(src.stem):])
                        if t.exists():
                            continue
                        if mode == "move":
                            shutil.move(str(f), str(t))
                        else:
                            shutil.copy2(f, t)
                        log.append({"op": mode, "src": str(f), "dst": str(t)})
                elif mode == "move" and move_saves and not rom.companions:
                    if move_saves == "sc64":
                        migrate_saves_sc64(src, dst, log)
                        if prune:
                            try:
                                (src.parent / "saves").rmdir()  # only if it is now empty
                            except OSError:
                                pass
                    else:
                        migrate_saves(src, dst, dest_root, log)
                if saves_dirs and not rom.companions:
                    (dst.parent / "saves").mkdir(exist_ok=True)
                if mode == "move" and prune:
                    prune_empty(src.parent, prune_limit(src, source_root, protect_top))
        except Exception as e:  # keep going, report at the end
            errors.append(f"{rom.path.name}: {e}")
        if i % 3 == 0 or i == total:
            q.put(("org_progress", i, total))
    q.put(("org_done", log, errors, skipped, str(dest_root), mode, stopped))


def undo_worker(data, q, cancel=None):
    entries, errors = data.get("entries", []), []
    dest_root = Path(data.get("dest_root", ""))
    total, remaining = len(entries), None
    for i, e in enumerate(reversed(entries), 1):
        if cancel is not None and cancel.is_set():
            remaining = entries[:total - (i - 1)]  # not undone yet, keep for another try
            break
        src, dst = Path(e["src"]), Path(e["dst"])
        try:
            if dst.exists():
                if e["op"] == "move":
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(src))
                elif e["op"] == "unmgd":  # moved + deinterleaved: rebuild the original
                    src.parent.mkdir(parents=True, exist_ok=True)
                    orig = bytes.fromhex(e.get("hdr", "")) + snes_reinterleave(dst.read_bytes())
                    unique = unique_file(src)
                    unique.write_bytes(orig)
                    shutil.copystat(dst, unique)
                    dst.unlink()
                else:
                    dst.unlink()
                try:
                    (dst.parent / "saves").rmdir()  # empty saves/ folder made by the organizer
                except OSError:
                    pass
                prune_empty(dst.parent, dest_root)
        except Exception as ex:
            errors.append(f"{dst.name}: {ex}")
        if i % 5 == 0 or i == total:
            q.put(("org_progress", i, total))
    q.put(("undo_done", errors, remaining))


# --------------------------------------------------------------------------
# Nintendo Switch: NSZ / XCZ compression through nsz (github.com/nicoboss/nsz)
# --------------------------------------------------------------------------
# nsz is run as a separate program with --machine-readable, which prints one JSON
# object per line ({"type": "progress" | "info" | "warning" | "error" | "complete" |
# "summary" | "heartbeat", ...}). Nothing here imports nsz itself, so the app keeps
# working without it, and an nsz update can't break the organizer.
NSZ_PLAIN = {".nsp": ".nsz", ".xci": ".xcz"}           # compress: in -> out
NSZ_PACKED = {v: k for k, v in NSZ_PLAIN.items()}       # decompress: in -> out
SWITCH_EXT = set(NSZ_PLAIN) | set(NSZ_PACKED)
NSZ_ACTIONS = {  # action: (nsz flags, verb shown in the status bar)
    "compress": (["-C"], "Compressing"),
    "decompress": (["-D"], "Decompressing"),
    "verify": (["-V"], "Verifying"),
    "quick_verify": (["-Q"], "Quick-verifying"),
    "info": (["-i"], "Reading"),
}
NSZ_KEY_NAMES = ("prod.keys", "keys.txt")
NSZ_INSTALL_HINT = ("nsz isn't installed. Install it with:\n\n"
                    "    python -m pip install nsz\n\n"
                    "or pick the nsz program (nsz.exe from its GitHub releases) in the Switch window.")
_NSZ_ERROR_HELP = {  # nsz error code -> what to tell the user
    700: "Your keys file is missing a key nsz needs. Dump a fresh prod.keys from your Switch "
         "(Lockpick_RCM) that matches its firmware.",
    702: "Your keys file couldn't be read. Dump a fresh prod.keys from your Switch.",
    703: "No usable keys file was found. Pick your prod.keys in the Switch window.",
    100: "Verification failed: the data doesn't match its hashes.",
    300: "nsz couldn't read the title ID / version (often outdated keys).",
}


def nsz_command(custom: str = ""):
    """The command that starts nsz, as a list, or None when it isn't installed.

    Order: a program the user picked, `nsz` on PATH, the Scripts folder of this Python
    (pip often puts it there without adding it to PATH on Windows), then this Python
    importing the nsz package directly."""
    if custom:
        p = Path(custom).expanduser()
        if p.is_file():
            if p.suffix.lower() != ".py":
                return [str(p)]
            py = (shutil.which("python") or shutil.which("python3")) if FROZEN else sys.executable
            if py:
                return [py, str(p)]
    found = shutil.which("nsz")
    if found:
        return [found]
    if FROZEN:  # the .exe build carries nsz inside and runs it as `<exe> --run-nsz ...`
        try:
            import importlib.util
            if importlib.util.find_spec("nsz"):
                return [sys.executable, RUN_NSZ_FLAG]
        except (ImportError, ValueError):
            pass
        return None  # sys.executable is this app, not Python: nothing else can work
    try:
        import sysconfig
        dirs = {sysconfig.get_path("scripts")}
        try:
            dirs.add(sysconfig.get_path("scripts", f"{os.name}_user"))
        except KeyError:
            pass
        for d in filter(None, dirs):
            for n in ("nsz.exe", "nsz"):
                if (Path(d) / n).is_file():
                    return [str(Path(d) / n)]
    except Exception:
        pass
    try:
        import importlib.util
        if importlib.util.find_spec("nsz"):
            return [sys.executable, "-c",
                    "import sys; from nsz import main; sys.argv[0] = 'nsz'; main()"]
    except (ImportError, ValueError):
        pass
    return None


class _SafeStream:
    """Text stream that never raises: writing to a missing or broken console is dropped."""

    def __init__(self, raw=None):
        self._raw = raw
        self.encoding = getattr(raw, "encoding", None) or "utf-8"
        self.errors = "replace"

    def write(self, s):
        if self._raw is not None:
            try:
                return self._raw.write(s)
            except (OSError, ValueError):
                self._raw = None  # the handle is gone: drop output from now on
        return len(s)

    def flush(self):
        if self._raw is not None:
            try:
                self._raw.flush()
            except (OSError, ValueError):
                self._raw = None

    def isatty(self):
        return False

    def writable(self):
        return True

    def fileno(self):
        if self._raw is None:
            raise OSError("no console")
        return self._raw.fileno()


def ensure_stdio():
    """Give the windowed .exe a usable sys.stdout / sys.stderr.

    PyInstaller --windowed starts the app, and every multiprocessing worker nsz spawns,
    with sys.stdout / sys.stderr = None, and nsz print()s from those workers. Use the
    real handle when the parent passed one (a pipe: `--run-nsz` started by the app),
    otherwise a sink that swallows output."""
    for name, fd in (("stdout", 1), ("stderr", 2)):
        if getattr(sys, name) is not None:
            continue
        raw = None
        try:
            raw = open(fd, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
        except (OSError, ValueError):
            pass
        setattr(sys, name, _SafeStream(raw))


def _selftest_worker():
    print("worker stdout ok")
    sys.stderr.write("worker stderr ok\n")
    sys.stdout.flush()


def run_selftest_worker() -> int:
    """`<exe> --selftest-worker`: start one multiprocessing worker that prints, the way
    nsz's compression workers do. Exit 0 when it didn't crash (used by the build check)."""
    import multiprocessing
    p = multiprocessing.Process(target=_selftest_worker)
    p.start()
    p.join(120)
    print(f"worker exit code: {p.exitcode}")
    return 0 if p.exitcode == 0 else 1


def run_bundled_nsz(args: list) -> int:
    """Run the nsz bundled into the .exe as if it were the `nsz` program."""
    sys.argv[:] = ["nsz"] + list(args)
    from nsz import main  # noqa: PyInstaller picks this up and bundles nsz
    try:
        main()
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:  # nsz re-raises after reporting (e.g. missing keys). Print it
        import traceback   # like the nsz program would: in the windowed .exe an uncaught
        traceback.print_exc()  # exception opens a blocking error box instead
        return 1
    return 0


def nsz_key_dirs() -> list:
    """Folders nsz searches for prod.keys / keys.txt on its own."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return [Path.home() / ".switch",
            (Path(xdg) / "nsz") if xdg else Path.home() / ".config" / "nsz"]


def find_keys(custom: str = ""):
    """Path of the user's prod.keys / keys.txt, or None. A folder may be given."""
    places = []
    if custom:
        p = Path(custom).expanduser()
        places += [p / n for n in NSZ_KEY_NAMES] if p.is_dir() else [p]
    places += [d / n for d in nsz_key_dirs() for n in NSZ_KEY_NAMES]
    for p in places:
        if p.is_file():
            return p
    return None


def keys_folder(custom: str = "") -> Path:
    """Folder that holds (or should hold) the user's Switch keys: the folder picked in
    Switch NSZ settings, else the folder of keys found where nsz looks, else ~/.switch
    (nsz's first search folder)."""
    if custom:
        p = Path(custom).expanduser()
        return p if p.is_dir() or not p.suffix else p.parent
    found = find_keys()
    return found.parent if found else nsz_key_dirs()[0]


def nsz_output(path: Path, action: str, out_dir=None):
    """File that compress / decompress will write for `path`, or None."""
    ext = path.suffix.lower()
    table = NSZ_PLAIN if action == "compress" else NSZ_PACKED if action == "decompress" else {}
    if ext not in table:
        return None
    return (Path(out_dir) if out_dir else path.parent) / (path.stem + table[ext])


def nsz_applies(path: Path, action: str) -> bool:
    """Can `action` be run on this file? (compress takes NSP/XCI, decompress NSZ/XCZ.)"""
    ext = path.suffix.lower()
    if action == "compress":
        return ext in NSZ_PLAIN
    if action == "decompress":
        return ext in NSZ_PACKED
    return ext in SWITCH_EXT


NSZ_LEVEL_PRESETS = (  # (label, level) shown as buttons; nsz accepts 1-22
    ("Fast", 3), ("Balanced", 12), ("Default", 18), ("Max", 22))
NSZ_MODES = {"auto": "Auto (solid NSZ, block XCZ)", "solid": "Solid (smallest)",
             "block": "Block (faster, random access)"}
NSZ_BLOCK_SIZES = {e: (f"{2 ** e // 1024} KB" if e < 20 else
                       f"{2 ** (e - 20)} MB" if e < 30 else f"{2 ** (e - 30)} GB")
                   for e in range(14, 33)}  # nsz -s: 2^x bytes, 14..32, default 20 (1 MB)


def nsz_mode(opts: dict) -> str:
    """auto / solid / block. Older settings only had a 'block' checkbox."""
    mode = opts.get("mode")
    if mode in NSZ_MODES:
        return mode
    return "block" if opts.get("block") else "auto"


def nsz_level_note(level: int) -> str:
    """One line on what a compression level means for speed and size."""
    if level <= 5:
        return "Fast: compresses quickly, files a bit bigger."
    if level <= 14:
        return "Balanced: good speed, close to the default size."
    if level <= 18:
        return "nsz's default: good size, moderate speed."
    return "Max: smallest files, much slower and uses more RAM (more with Long distance)."


def nsz_args(action: str, path: Path, opts: dict) -> list:
    """nsz command-line arguments (without the program) for one file."""
    flags, _verb = NSZ_ACTIONS[action]
    args = ["--machine-readable"] + flags
    if opts.get("keys"):
        args += ["--keys", str(opts["keys"])]
    if action == "compress":
        args += ["-l", str(max(1, min(22, int(opts.get("level", 18)))))]
        mode = nsz_mode(opts)
        if mode == "block":
            args.append("-B")
        elif mode == "solid":
            args.append("-S")
        bs = int(opts.get("block_size", 20) or 20)
        if mode != "solid" and bs != 20:  # block size only matters for block compression
            args += ["-s", str(max(14, min(32, bs)))]
        if opts.get("long"):
            args.append("-L")
        if opts.get("keep"):
            args.append("-K")
        if opts.get("verify", True):
            # nsz re-reads what it wrote and checks every NCA hash. Full -V needs --keep
            # during compression (nsz turns it into -Q otherwise, with a warning)
            args.append("-V" if opts.get("keep") else "-Q")
        if opts.get("threads"):
            args += ["-t", str(int(opts["threads"]))]
    if action in ("compress", "decompress"):
        if opts.get("out_dir"):
            args += ["-o", str(opts["out_dir"])]
        if opts.get("overwrite"):
            args.append("-w")
        if opts.get("fix_padding"):
            args.append("-F")
    args.append(str(path))
    return args


def parse_nsz_line(line: str) -> dict:
    """One line of nsz output -> event dict. Non-JSON lines (tracebacks, banners)
    become {"type": "text"}."""
    line = line.rstrip("\r\n")
    if line.startswith("{"):
        try:
            ev = json.loads(line)
            if isinstance(ev, dict) and "type" in ev:
                return ev
        except ValueError:
            pass
    return {"type": "text", "message": line}


def nsz_error_text(ev: dict) -> str:
    """Readable text for an nsz error event (first line + advice for known codes)."""
    msg = str(ev.get("message", "")).strip()
    first = msg.splitlines()[0] if msg else "unknown error"
    help_ = _NSZ_ERROR_HELP.get(ev.get("code"))
    return f"{first} - {help_}" if help_ else first


@dataclass
class NszResult:
    path: Path
    ok: bool = False
    skipped: bool = False
    output: Path = None
    message: str = ""
    in_size: int = 0
    lines: list = field(default_factory=list)  # info text (action "info")


def run_nsz(cmd: list, on_event=lambda ev: None, cancel=None, timeout=None):
    """Run nsz, calling on_event for every output line.
    -> (exit code or None when stopped, [events])."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, env=env, creationflags=_NO_WINDOW)
    events, stopped = [], threading.Event()

    def watchdog():  # a blocked readline can't see the Stop button, so kill from here
        while proc.poll() is None:
            if cancel is not None and cancel.wait(0.2):
                stopped.set()
                _kill_tree(proc)
                return

    if cancel is not None:
        threading.Thread(target=watchdog, daemon=True).start()
    try:
        for line in proc.stdout:
            ev = parse_nsz_line(line)
            if ev["type"] == "heartbeat":
                continue
            events.append(ev)
            on_event(ev)
        code = proc.wait(timeout=timeout)
    finally:
        if proc.poll() is None:
            _kill_tree(proc)
        proc.stdout.close()
    return (None if stopped.is_set() else code), events


def _kill_tree(proc):
    """Stop nsz and the worker processes it starts for compression."""
    try:
        if sys.platform.startswith("win"):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=_NO_WINDOW)
        else:
            proc.kill()
        proc.wait(timeout=10)
    except Exception:
        pass


def _partial_outputs(out: Path, before: set):
    """Leftovers of a stopped / failed run: the output file and nsz temp files."""
    if not out:
        return []
    cands = [out] + list(out.parent.glob(out.name + ".*"))
    return [p for p in cands if p.exists() and str(p) not in before]


def nsz_one(cmd: list, action: str, path: Path, opts: dict, on_event=lambda ev: None,
            cancel=None) -> NszResult:
    """Run one nsz action on one file and work out what happened."""
    res = NszResult(path)
    try:
        res.in_size = path.stat().st_size
    except OSError:
        pass
    out = nsz_output(path, action, opts.get("out_dir"))
    if out and out.exists() and not opts.get("overwrite"):
        res.skipped, res.output, res.message = True, out, f"{out.name} already exists"
        return res
    if out and opts.get("out_dir"):
        Path(opts["out_dir"]).mkdir(parents=True, exist_ok=True)
    before = {str(p) for p in _partial_outputs(out, set())} if out else set()
    try:
        code, events = run_nsz(cmd + nsz_args(action, path, opts), on_event, cancel)
    except OSError as e:
        res.message = f"couldn't start nsz: {e}"
        return res
    errors = [nsz_error_text(e) for e in events if e["type"] == "error"]
    warnings = [str(e.get("message", "")) for e in events if e["type"] == "warning"]
    summary = next((e for e in reversed(events) if e["type"] == "summary"), None)
    if summary and summary.get("errors") and not errors:
        errors = [str(e.get("message", "")).strip().splitlines()[-1]
                  for e in summary["errors"] if e.get("message")]
    if action == "info":
        res.lines = [str(e.get("message", "")) for e in events if e["type"] in ("info", "text")]
    if code is None:  # stopped: don't leave a half-written NSZ / NSP behind
        for p in _partial_outputs(out, before):
            try:
                p.unlink()
            except OSError:
                pass
        res.message = "stopped"
        return res
    if code != 0 or errors:
        tail = [e["message"] for e in events if e["type"] == "text" and e["message"].strip()]
        res.message = (errors[0] if errors else
                       (tail[-1] if tail else f"nsz exited with code {code}"))
        if out and code != 0:
            for p in _partial_outputs(out, before):
                try:
                    p.unlink()
                except OSError:
                    pass
        return res
    if out:
        if not out.exists():  # nsz skipped it (e.g. same title/version already in the folder)
            res.skipped = True
            res.message = warnings[-1] if warnings else f"nsz didn't write {out.name}"
            return res
        res.output = out
    res.ok = True
    res.message = {"compress": "compressed" + (" and verified" if opts.get("verify", True) else ""),
                   "decompress": "decompressed", "verify": "verified OK",
                   "quick_verify": "NCA hashes OK", "info": "read"}[action]
    return res


def nsz_worker(action: str, paths: list, opts: dict, q, cancel=None, cmd=None):
    """Background job for the GUI: run `action` on every file, reporting through q:
      ("nsz_progress", index, total, file name, step, percent or None)
      ("nsz_done", action, [NszResult], stopped, [deleted originals])"""
    cmd = cmd or nsz_command(opts.get("nsz_path", ""))
    results, deleted = [], []
    todo = [p for p in paths if nsz_applies(p, action)]
    if cmd is None:
        q.put(("nsz_done", action, [NszResult(p, message="nsz isn't installed") for p in todo],
               False, []))
        return
    stopped = False
    for i, p in enumerate(todo, 1):
        if cancel is not None and cancel.is_set():
            stopped = True
            break
        q.put(("nsz_progress", i, len(todo), p.name, NSZ_ACTIONS[action][1], None))

        def on_event(ev, i=i, p=p):
            if ev["type"] == "progress":
                q.put(("nsz_progress", i, len(todo), p.name,
                       ev.get("step") or NSZ_ACTIONS[action][1], ev.get("percent")))

        r = nsz_one(cmd, action, p, opts, on_event, cancel)
        results.append(r)
        if r.message == "stopped":
            stopped = True
            break
        if (r.ok and r.output and opts.get("delete_source") and action in ("compress", "decompress")
                and r.output.exists() and r.output.stat().st_size > 0):
            try:
                p.unlink()
                deleted.append(str(p))
            except OSError as e:
                r.message += f" (couldn't delete the original: {e})"
    q.put(("nsz_done", action, results, stopped, deleted))


# --------------------------------------------------------------------------
# NxFileViewer (github.com/Myster-Tee/NxFileViewer, GPL-3.0, Windows / .NET 8)
# --------------------------------------------------------------------------
# A GUI viewer for Switch files with no command-line output, so we only launch
# the user's own copy as a separate program:  NxFileViewer.exe <file>
# (it opens its first argument at startup; each launch is a new window).
NXFV_EXT = {".nsp", ".nsz", ".xci", ".xcz"}
NXFV_URL = "https://github.com/Myster-Tee/NxFileViewer/releases"
NXFV_MAX_WINDOWS = 8


def nxfv_candidates() -> list:
    """Usual places for NxFileViewer.exe (no installer, so these are guesses)."""
    here = APP_DIR
    dirs = [here, here / "NxFileViewer", here / "tools", here / "tools" / "NxFileViewer"]
    for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        v = os.environ.get(var)
        if v:
            dirs += [Path(v) / "NxFileViewer", Path(v) / "Programs" / "NxFileViewer"]
    dirs.append(Path.home() / "NxFileViewer")
    return [d / "NxFileViewer.exe" for d in dirs]


def find_nxfv(custom: str = ""):
    """Path of the NxFileViewer executable, or None. A saved/picked path wins."""
    if custom:
        p = Path(custom).expanduser()
        return str(p) if p.is_file() else None
    for n in ("NxFileViewer", "NxFileViewer.exe"):
        found = shutil.which(n)
        if found:
            return found
    for p in nxfv_candidates():
        if p.is_file():
            return str(p)
    return None


def nxfv_command(exe: str, file: Path, platform: str = sys.platform, wine=None):
    """Command line that opens `file` in NxFileViewer, or None if it can't run here.
    It's a Windows-only app: elsewhere a .exe needs wine (with .NET 8 inside it);
    a non-.exe path (e.g. the user's own wrapper script) is run as is."""
    if platform.startswith("win") or not exe.lower().endswith(".exe"):
        return [exe, str(file)]
    wine = wine if wine is not None else shutil.which("wine")
    return [wine, exe, str(file)] if wine else None


def switch_files(paths) -> list:
    return [Path(p) for p in paths if Path(p).suffix.lower() in NXFV_EXT]


# --------------------------------------------------------------------------
# PS5Upload (github.com/phantomptr/ps5upload, GPL-3.0)
# --------------------------------------------------------------------------
# PS5Upload sends games to a jailbroken PS5. Its desktop app runs an "engine",
# a local HTTP API (no password, this computer only) at http://127.0.0.1:19113
# while the app is open. We only call that API - no PS5Upload code is copied
# or bundled - so the user's own PS5Upload does the upload and install, and its
# queue shows the progress. Routes used (engine 13.x, see its API.md):
#   GET  /api/version            -> {"version", "default_console", ...}
#   POST /api/queue              {"console", "kind": "install",
#                                 "request": {"source": {"host_file": path}}, "label"}
#                                -> 201 with the queued item {"id", "status", ...}
#   GET  /api/queue?console=     -> the console's line of work
# The PS5 itself needs PS5Upload's helper payload running (the app's Connection
# page sends it) and fake-package support (kstuff) to install .pkg files.
PS5U_URL = "https://github.com/phantomptr/ps5upload/releases"
PS5U_ENGINE = "http://127.0.0.1:19113"
PS5U_SYSTEMS = TAB_PS5_SYSTEMS  # what a PS5 can install


def ps5u_candidates() -> list:
    """Usual places for PS5Upload.exe (setup.exe installs per user; the .zip is portable)."""
    dirs = [APP_DIR, APP_DIR / "PS5Upload", APP_DIR / "tools" / "PS5Upload"]
    for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        v = os.environ.get(var)
        if v:
            dirs += [Path(v) / "PS5Upload", Path(v) / "Programs" / "PS5Upload"]
    dirs.append(Path.home() / "PS5Upload")
    return [d / "PS5Upload.exe" for d in dirs]


def find_ps5upload(custom: str = ""):
    """Path of the PS5Upload app, or None. A saved/picked path wins."""
    if custom:
        p = Path(custom).expanduser()
        return str(p) if p.exists() else None
    for n in ("PS5Upload", "ps5upload", "ps5-upload"):
        found = shutil.which(n)
        if found:
            return found
    for p in ps5u_candidates():
        if p.is_file():
            return str(p)
    return None


def ps5u_engine_url(url: str = "") -> str:
    url = (url or PS5U_ENGINE).strip().rstrip("/")
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    return url


def ps5u_call(engine: str, method: str, path: str, body=None, timeout: float = 10):
    """One call to the PS5Upload engine: (HTTP status, decoded JSON or None).
    Status 0 means the engine couldn't be reached (the app isn't open)."""
    import urllib.error
    import urllib.request
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(ps5u_engine_url(engine) + path, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "Accept": "application/json"})
    # the engine is on this computer / the LAN: never through a system proxy
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except (urllib.error.URLError, OSError, ValueError):
        return 0, None
    try:
        return status, json.loads(raw.decode("utf-8", "replace")) if raw else None
    except ValueError:
        return status, None


def ps5u_error(status: int, reply) -> str:
    """Words for a failed engine call."""
    if status == 0:
        return "PS5Upload isn't running (its engine didn't answer)"
    msg = (reply or {}).get("error") if isinstance(reply, dict) else None
    return f"{msg or 'error'} (HTTP {status})"


def ps5u_installable(rom) -> bool:
    """A PS4 / PS5 .pkg - what PS5Upload can install on a PS5."""
    return (rom.path.suffix.lower() == ".pkg" and bool(rom.pkg)
            and rom.system in PS5U_SYSTEMS)


def ps5u_queue_item(console: str, rom) -> dict:
    """Body of POST /api/queue that installs one package from this computer."""
    pkg = rom.pkg or {}
    label = pkg.get("title") or rom.path.stem
    if pkg.get("title_id"):
        label += f" [{pkg['title_id']}]"
    return {"console": console.strip(), "kind": "install", "label": label[:200],
            "request": {"source": {"host_file": str(Path(rom.path).resolve())}}}


def ps5u_send_worker(engine: str, console: str, roms, q, cancel):
    """Adds each package to the engine's queue. Messages:
      ("ps5u_progress", i, total, name)
      ("ps5u_done", [(name, ok, detail)], stopped)"""
    results, stopped = [], False
    for i, r in enumerate(roms, 1):
        if cancel.is_set():
            stopped = True
            break
        q.put(("ps5u_progress", i, len(roms), r.path.name))
        status, reply = ps5u_call(engine, "POST", "/api/queue", ps5u_queue_item(console, r))
        ok = status in (200, 201) and isinstance(reply, dict) and bool(reply.get("id"))
        results.append((r.path.name, ok, reply.get("status", "queued") if ok
                        else ps5u_error(status, reply)))
        if status == 0:  # engine gone: the rest would fail the same way
            break
    q.put(("ps5u_done", results, stopped))


# PS5Upload's Workshop also makes an installable (fake) PS5 / PS4 package from a decrypted game
# folder: POST /api/fpkg/build {"source", "output_dir", "compression"} -> 202 {"job_id"}, then
# GET /api/jobs/{id} -> {"status": "running" (with "stage": {id, index, count, done, total}) |
# "done" (with "dest", the package) | "failed" (with "error")}; POST /api/jobs/{id}/cancel stops
# it. Compression levels (Kraken, like Sony's packages): fast, balanced, smallest, or stored
# (none). "balanced" is PS5Upload's default and the one its FAQ recommends: almost as small as
# smallest and several times faster to make. The level only trades build time for size; only
# "stored" changes what the console reads (try it if a compressed package won't start).
PS5U_PKG_LEVELS = {"fast": "Fast", "balanced": "Balanced (recommended)",
                   "smallest": "Smallest", "stored": "Stored (no compression)"}
PS5U_PKG_LEVEL = "balanced"
PS5U_STAGES = {"check": "Checking the game", "plan": "Laying out", "compress": "Compressing",
               "write": "Writing", "verify": "Verifying"}


def ps5u_level(level: str) -> str:
    return level if level in PS5U_PKG_LEVELS else PS5U_PKG_LEVEL


def ps5u_build_body(source, out_dir, level: str) -> dict:
    body = {"source": str(Path(source).resolve()), "compression": ps5u_level(level)}
    if out_dir:
        body["output_dir"] = str(Path(out_dir).resolve())
    return body


def ps5u_game_folder_problem(folder) -> str:
    """Why `folder` isn't a decrypted game folder PS5Upload can package ('' if it looks fine)."""
    p = Path(folder)
    if not p.is_dir():
        return "not a folder"
    if not (p / "eboot.bin").is_file():
        return "no eboot.bin in it (pick the folder with eboot.bin and sce_sys)"
    if not (p / "sce_sys").is_dir():
        return "no sce_sys folder in it"
    return ""


def ps5u_build_worker(engine: str, source, out_dir, level: str, console: str, q, cancel,
                      poll: float = 1.0):
    """Makes a package with PS5Upload, then (with a console) queues its install. Messages:
      ("ps5u_build_progress", stage words, done, total)
      ("ps5u_build_done", ok, package path or error, install note, stopped)"""
    import time
    status, reply = ps5u_call(engine, "POST", "/api/fpkg/build",
                              ps5u_build_body(source, out_dir, level))
    job = reply.get("job_id") if isinstance(reply, dict) else None
    if status not in (200, 202) or not job:
        q.put(("ps5u_build_done", False, ps5u_error(status, reply), "", False))
        return
    misses = 0
    while True:
        if cancel.is_set():
            ps5u_call(engine, "POST", f"/api/jobs/{job}/cancel", {})
            q.put(("ps5u_build_done", False, "stopped", "", True))
            return
        status, st = ps5u_call(engine, "GET", f"/api/jobs/{job}")
        if status != 200 or not isinstance(st, dict):
            misses += 1
            if misses >= 5:
                q.put(("ps5u_build_done", False, ps5u_error(status, st), "", False))
                return
            time.sleep(poll)
            continue
        misses = 0
        state = st.get("status")
        if state == "done":
            break
        if state in ("failed", "cancelled"):
            q.put(("ps5u_build_done", False, st.get("error") or state, "", state == "cancelled"))
            return
        stage = st.get("stage") or {}
        q.put(("ps5u_build_progress", PS5U_STAGES.get(stage.get("id"), "Working"),
               stage.get("done", 0), stage.get("total", 0)))
        time.sleep(poll)
    pkg = st.get("dest", "")
    note = ""
    if console and pkg:
        item = {"console": console.strip(), "kind": "install", "label": Path(pkg).stem[:200],
                "request": {"source": {"host_file": pkg}}}
        status, reply = ps5u_call(engine, "POST", "/api/queue", item)
        note = ("Queued its install on " + console.strip() + "."
                if status in (200, 201) else "Couldn't queue its install: "
                + ps5u_error(status, reply))
    q.put(("ps5u_build_done", True, pkg, note, False))


def ps5u_queue_report(items) -> str:
    """The engine's queue (GET /api/queue) as text."""
    if isinstance(items, dict):
        items = items.get("items", [])
    lines = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        line = f"[{it.get('status', '?')}] {it.get('label', it.get('id', ''))}"
        if it.get("verdict"):
            line += f" - {it['verdict']}"
        if it.get("error"):
            line += f"\n    {it['error']}"
        lines.append(line)
    return "\n".join(lines) or "The queue is empty."


# --------------------------------------------------------------------------
# Exploit Host (github.com/soniciso1/poopicker -> ps-exploit-host-full.exe)
# --------------------------------------------------------------------------
# The exploit host is a standalone Windows app (C99/Win32; no license is given,
# so it is only launched - never bundled, copied or rebuilt here). It runs an
# offline DNS spoofer + HTTP/HTTPS server on this PC with the PS4 / PS5 exploit
# sites baked into the exe. You point the console's DNS at this PC and open the
# User's Guide in the console browser; it serves the chosen jailbreak chain and
# blocks firmware-update hosts so an update can't wipe the jailbreak. We only
# start the user's own exe with the command-line options it documents, so the
# user's own tool does the hosting and roms-manager touches none of its code.
EXPLOIT_HOST_URL = "https://github.com/soniciso1/poopicker"
# Where the exe is downloaded: the project's newest GitHub release
# (GitHub falls back to the releases list if there is no "latest" one).
EXPLOIT_HOST_DOWNLOAD_URL = EXPLOIT_HOST_URL + "/releases/latest"
# exe base names we recognise (ps-exploit-host-full.exe is the packed full build)
EXPLOIT_HOST_NAMES = ("ps-exploit-host-full", "ps-exploit-host", "poopicker-host",
                      "exploit-host")
# Sites documented as bundled in the exe. The exe's own --list-sites is the
# authoritative, up-to-date list; this is only a fallback for the dropdown.
EXPLOIT_HOST_SITES = ("poopicker", "p2jb", "p2jb-dev", "poopsploit", "poopsploit-dev",
                      "luasauce", "luasaucedev")


def exploit_host_candidates() -> list:
    """Usual places for the exploit-host exe (it is portable - often just
    dropped on a drive next to nothing else)."""
    dirs = [APP_DIR, APP_DIR / "ExploitHost", APP_DIR / "tools" / "ExploitHost",
            Path.home(), Path.home() / "ExploitHost"]
    for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        v = os.environ.get(var)
        if v:
            dirs.append(Path(v))
    return [d / (n + ".exe") for d in dirs for n in EXPLOIT_HOST_NAMES]


def find_exploit_host(custom: str = ""):
    """Path of the exploit-host exe, or None. A saved / picked path wins."""
    if custom:
        p = Path(custom).expanduser()
        return str(p) if p.exists() else None
    for n in EXPLOIT_HOST_NAMES:
        found = shutil.which(n)
        if found:
            return found
    for p in exploit_host_candidates():
        if p.is_file():
            return str(p)
    return None


def exploit_host_cmd(exe: str, opts: dict) -> list:
    """Command line to start the exploit host from the saved options."""
    cmd = [exe]
    ip = (opts.get("ip") or "").strip()
    if ip:
        cmd += ["--ip", ip]
    site = (opts.get("guide_site") or "").strip()
    if site:
        cmd += ["--guide-site", site]
    if opts.get("allow_updates"):          # off by default: keep update-blocking on
        cmd.append("--allow-updates")
    if opts.get("allow_game_updates"):
        cmd.append("--allow-game-updates")
    extra = (opts.get("extra") or "").strip()
    if extra:
        try:
            cmd += shlex.split(extra, posix=False)
        except ValueError:
            cmd += extra.split()
    return cmd


def exploit_host_sites(exe: str) -> list:
    """The exe's bundled site list via `--list-sites`, or the documented
    fallback. Best effort: the exe is a GUI-subsystem build, so its stdout may
    not reach a pipe - we try, with a short timeout, and never block the UI."""
    try:
        out = subprocess.run([exe, "--list-sites", "--console"], capture_output=True,
                             text=True, timeout=8, cwd=str(Path(exe).parent))
        names = [ln.strip() for ln in (out.stdout or "").splitlines()
                 if ln.strip() and " " not in ln.strip()]
        if names:
            return names
    except (OSError, subprocess.SubprocessError):
        pass
    return list(EXPLOIT_HOST_SITES)


# --------------------------------------------------------------------------
# Game covers
# Sources, in order: a cover you set yourself, an image next to the ROM
# (same name, or in a covers / boxart folder), the icon stored in the clear in
# a PS4 / PS5 .pkg (icon0.png), then - only if you turn it on - an online
# lookup in libretro-thumbnails (the free box-art set RetroArch uses).
# Every cover is saved once in COVERS_DIR, so the app works offline after that.
# No cover art ships with the app.
# --------------------------------------------------------------------------
COVERS_DIR = Path.home() / ".rom_organizer_covers"
COVER_MAX = 512                      # longest side of a cached cover, in pixels
COVER_TIMEOUT = 8                    # seconds per online request
COVER_MAX_BYTES = 8 << 20            # ignore anything bigger than this
COVER_MISS_DAYS = 14                 # don't ask online again for a miss before this
COVER_LIST_DAYS = 30                 # how long a downloaded list of box-art names is used
COVER_IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
COVER_DIRS = ("covers", "cover", "boxart", "boxarts", "Named_Boxarts", "box", "images",
              "media/covers", "media/boxart", "media/box2dfront")
LIBRETRO_RAW = "https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/Named_Boxarts/{name}.png"
LIBRETRO_SITE = "https://thumbnails.libretro.com/{system}/Named_Boxarts/{name}.png"
LIBRETRO_TREE = "https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/{sha}"
LIBRETRO_SITE_DIR = "https://thumbnails.libretro.com/{system}/Named_Boxarts/"
COVER_MATCH_VERSION = 2              # bump when matching improves: older misses are retried
COVER_FUZZY_MIN = 0.86               # closest-title score needed to use a listed name
LIBRETRO_URL = "https://github.com/libretro-thumbnails/libretro-thumbnails"
# our system name -> libretro playlist name(s) (one GitHub repo each)
LIBRETRO_SYSTEMS = {
    "Atari 2600": ["Atari - 2600"], "Atari 5200": ["Atari - 5200"],
    "Atari 7800": ["Atari - 7800"], "Atari Jaguar": ["Atari - Jaguar"],
    "Atari Lynx": ["Atari - Lynx"], "ColecoVision": ["Coleco - ColecoVision"],
    "Commodore 64": ["Commodore - 64"], "Commodore Amiga": ["Commodore - Amiga"],
    "Fairchild Channel F": ["Fairchild - Channel F"],
    "Famicom Disk System": ["Nintendo - Family Computer Disk System"],
    "Game Boy": ["Nintendo - Game Boy"], "Game Boy Color": ["Nintendo - Game Boy Color"],
    "Game Boy Advance": ["Nintendo - Game Boy Advance"],
    "Intellivision": ["Mattel - Intellivision"],
    "Neo Geo Pocket": ["SNK - Neo Geo Pocket"],
    "Neo Geo Pocket Color": ["SNK - Neo Geo Pocket Color"],
    "Nintendo 3DS": ["Nintendo - Nintendo 3DS"], "Nintendo 64": ["Nintendo - Nintendo 64"],
    "Nintendo 64DD": ["Nintendo - Nintendo 64DD"], "Nintendo DS": ["Nintendo - Nintendo DS"],
    "Nintendo GameCube & Wii": ["Nintendo - GameCube", "Nintendo - Wii"],
    "Nintendo NES": ["Nintendo - Nintendo Entertainment System"],
    "Pokemon Mini": ["Nintendo - Pokemon Mini"],
    "Sega 32X": ["Sega - 32X"], "Sega CD": ["Sega - Mega-CD - Sega CD"],
    "Sega Dreamcast": ["Sega - Dreamcast"], "Sega Game Gear": ["Sega - Game Gear"],
    "Sega Genesis": ["Sega - Mega Drive - Genesis"],
    "Sega Master System": ["Sega - Master System - Mark III"],
    "Sega SG-1000": ["Sega - SG-1000"], "Sega Saturn": ["Sega - Saturn"],
    "Sony PS Vita": ["Sony - PlayStation Vita"], "Sony PSP": ["Sony - PlayStation Portable"],
    "Sony PlayStation": ["Sony - PlayStation"], "Sony PlayStation 2": ["Sony - PlayStation 2"],
    "Sony PlayStation 3": ["Sony - PlayStation 3"],
    "Super Nintendo": ["Nintendo - Super Nintendo Entertainment System"],
    "TurboGrafx-16": ["NEC - PC Engine - TurboGrafx 16"],
    "TurboGrafx-CD": ["NEC - PC Engine CD - TurboGrafx-CD"],
    "Vectrex": ["GCE - Vectrex"], "Virtual Boy": ["Nintendo - Virtual Boy"],
    "Watara Supervision": ["Watara - Supervision"],
    "WonderSwan": ["Bandai - WonderSwan"], "WonderSwan Color": ["Bandai - WonderSwan Color"],
}
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_PKG_ICON_ID = 0x1200                # icon0.png in a PS4 / PS5 package
_GOODTOOLS_REGIONS = {"U": "USA", "E": "Europe", "J": "Japan", "W": "World",
                      "UE": "USA, Europe", "JU": "Japan, USA", "JUE": "Japan, USA, Europe",
                      "F": "France", "G": "Germany", "S": "Spain", "I": "Italy",
                      "K": "Korea", "A": "Australia", "B": "Brazil"}
_REGION_PREF = ("USA", "World", "Europe", "Japan")


class CoverOffline(Exception):
    """The online lookup can't reach the server (no network, timeout ...)."""


def image_kind(data: bytes) -> str:
    """'png', 'jpeg', 'gif', 'bmp', 'webp' or '' from the first bytes."""
    if data[:8] == _PNG_MAGIC:
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:2] == b"BM":
        return "bmp"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return ""


def _pil():
    """Pillow's Image module, or None (covers then need to be PNG or GIF)."""
    try:
        from PIL import Image  # bundled in the .exe
        return Image
    except Exception:
        return None


def normalize_cover(data: bytes, max_side: int = COVER_MAX):
    """Image bytes -> (bytes, ext) ready for the cache, or (None, why).

    With Pillow: any common format, shrunk to max_side and saved as PNG.
    Without it: PNG and GIF are kept as they are (Tk shows those)."""
    kind = image_kind(data)
    if not kind:
        return None, "not an image (PNG, JPG, GIF, BMP or WebP)"
    Image = _pil()
    if Image is None:
        if kind in ("png", "gif"):
            return data, "." + kind
        return None, f"{kind.upper()} covers need Pillow (pip install pillow)"
    try:
        import io
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "transparency" in im.info or im.mode in ("LA", "P")
                            else "RGB")
        im.thumbnail((max_side, max_side))
        out = io.BytesIO()
        im.save(out, "PNG", optimize=True)
        return out.getvalue(), ".png"
    except Exception as e:
        return None, f"couldn't read the image ({e.__class__.__name__})"


def libretro_name(name: str) -> str:
    """libretro-thumbnails file name: &*/:`<>?\\| become _."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", name)


def _split_tags(stem: str):
    """'Title (USA) (Rev 1) [!]' -> ('Title', ['USA', 'Rev 1'])."""
    stem = re.sub(r"\s*\[[^\]]*\]", "", stem).strip()
    m = re.search(r"\s*\(", stem)
    title = stem[:m.start()].strip() if m else stem
    return title, re.findall(r"\(([^)]*)\)", stem)


def _the_variants(title: str) -> list:
    """'The Legend of Zelda - X' <-> 'Legend of Zelda, The - X' (No-Intro style)."""
    out = [title]
    head, sep, rest = title.partition(" - ")
    if head.lower().startswith("the "):
        out.append(f"{head[4:]}, The" + sep + rest)
    elif head.lower().endswith(", the"):
        out.append("The " + head[:-5] + sep + rest)
    return out


def cover_title(rom) -> str:
    """The name used to look a game up: the .pkg title when there is one, else the file name."""
    if rom.pkg and rom.pkg.get("title"):
        return rom.pkg["title"]
    return rom.path.stem if rom.path.suffix else rom.path.name


def cover_names(stem: str, region: str = "") -> list:
    """Box-art names to try for a file name, best first (No-Intro naming)."""
    names = [stem]
    title, tags = _split_tags(stem)
    tags = [_GOODTOOLS_REGIONS.get(t, t) for t in tags]
    if tags:
        names.append(f"{title} ({tags[0]})")
        names.append(f"{title} " + " ".join(f"({t})" for t in tags))
    regions = []
    if region and region not in ("Unknown", "Other"):
        regions.append(region)
    regions += [r for r in _REGION_PREF if r not in regions]
    for t in _the_variants(title):
        if not tags:
            names += [f"{t} ({r})" for r in regions[:3]]
        names.append(t)
    seen, out = set(), []
    for n in names:
        n = re.sub(r"\s+", " ", n).strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out[:8]


_REGION_WORDS = {"usa", "us", "europe", "eu", "eur", "japan", "jp", "jpn", "world", "pal",
                 "ntsc", "en", "fr", "de", "es", "it", "rev", "v1", "v10", "v11", "proto", "beta"}
_ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8",
          "ix": "9", "x": "10", "xi": "11", "xii": "12", "xiii": "13"}


def _title_words(name: str) -> list:
    """Words of a game's title for matching: tags, accents, punctuation, 'The', '&' and
    roman numerals normalised. 'Legend of Zelda, The - A Link...' == 'The Legend of Zelda: A Link...'"""
    import unicodedata
    title, tags = _split_tags(name)
    scene = not tags and re.search(r"[_.]", title) and " " not in title.strip()
    if scene:
        title = re.sub(r"[_.]+", " ", title)          # scene style: Super_Mario_World_USA
    title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    title = title.lower().replace("&", " and ")
    title = re.sub(r",\s*the\b", " ", title)
    words = re.findall(r"[a-z0-9]+", title)
    if words and words[0] == "the":
        words = words[1:]
    words = [_ROMAN.get(w, w) for w in words]
    if scene:  # 'Super_Mario_World_USA_SNES': drop trailing platform words, one region word
        while len(words) > 1 and words[-1] in ("snes", "nes", "gba", "gb", "gbc", "n64", "nds",
                                               "md", "sms", "gen", "psx", "ps1", "ps2", "psp"):
            words.pop()
        if len(words) > 1 and words[-1] in _REGION_WORDS:
            words.pop()
    return words


def _base_key(name: str) -> str:
    return "".join(_title_words(name))


def title_score(a: str, b: str) -> float:
    """0..1 similarity of two game names (titles only)."""
    import difflib
    ka, kb = _base_key(a), _base_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    wa, wb = set(_title_words(a)), set(_title_words(b))
    jac = len(wa & wb) / len(wa | wb) if wa | wb else 0.0
    score = max(difflib.SequenceMatcher(None, ka, kb).ratio(), jac)
    if {w for w in wa if w.isdigit()} != {w for w in wb if w.isdigit()}:
        score *= 0.5  # 'Final Fantasy 2' is a different game from 'Final Fantasy 3'
    return score


def _region_rank(name: str, region: str = "") -> int:
    tags = " ".join(_split_tags(name)[1])
    pref = ([region] if region and region not in ("Unknown", "Other") else []) + list(_REGION_PREF)
    for i, r in enumerate(pref):
        if r in tags:
            return i
    return len(pref)


def rank_listed(names: list, query: str, region: str = "", limit: int = 30) -> list:
    """Listed box-art names closest to query -> [(score, name)], best first."""
    if not _base_key(query):
        return []
    want = _base_key(query)
    out = []
    for n in names:
        k = _base_key(n)
        if not k:
            continue
        # cheap filter before the slower ratio: share a word or a prefix
        if k != want and not (set(_title_words(n)) & set(_title_words(query))) \
                and k[:4] != want[:4]:
            continue
        out.append((round(title_score(query, n), 3), n))
    out.sort(key=lambda t: (-t[0], _region_rank(t[1], region), len(t[1])))
    return out[:limit]


def best_listed(names: list, stem: str, region: str = ""):
    """Closest box-art name from a list of available names, or None. Same title ignoring
    tags, punctuation, accents and 'The' first (your region preferred), else a close one."""
    ranked = rank_listed(names, stem, region, limit=50)
    if not ranked or ranked[0][0] < COVER_FUZZY_MIN:
        return None
    return ranked[0][1]


def http_get(url: str, timeout: float = COVER_TIMEOUT):
    """Bytes of url, None for 404/410, raises CoverOffline when the server can't be reached."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME.replace(' ', '')}/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(COVER_MAX_BYTES + 1)
            return None if len(data) > COVER_MAX_BYTES else data
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return None
        raise CoverOffline(f"HTTP {e.code}")
    except Exception as e:  # URLError, timeout, SSL, connection reset ...
        raise CoverOffline(str(getattr(e, "reason", e)) or e.__class__.__name__)


def read_pkg_icon(path: Path):
    """icon0.png stored in the clear in a PS4 / PS5 package, or None."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            h = _read_at(f, 0, 0x80)
            base = 0
            if h[:4] == PKG_MAGIC_FIH and len(h) >= 0x60:
                base = int.from_bytes(h[0x58:0x60], "little")
                if not 0 < base < size:
                    return None
                h = _read_at(f, base, 0x80)
            if len(h) < 0x80 or h[:4] != PKG_MAGIC_CNT:
                return None
            count, table = min(_be(h, 0x10, 4), _PKG_MAX_ENTRIES), _be(h, 0x18, 4)
            raw = _read_at(f, base + table, count * 32) if table else b""
            for i in range(len(raw) // 32):
                e = raw[i * 32:(i + 1) * 32]
                if _be(e, 0, 4) != _PKG_ICON_ID or _be(e, 8, 4) & _PKG_ENC:
                    continue
                off, length = _be(e, 16, 4), _be(e, 20, 4)
                if 0 < length <= COVER_MAX_BYTES and base + off + length <= size:
                    data = _read_at(f, base + off, length)
                    return data if image_kind(data) else None
    except (OSError, ValueError, OverflowError):
        pass
    return None


# ---- Nintendo Switch: icon + title from the game's Control NCA ----------------
# NSP / NSZ (PFS0) and XCI / XCZ (HFS0 'secure' partition). nsz never compresses
# the small Control NCA, so the same code reads .nsz / .xcz without decompressing
# anything. The NCA is decrypted in memory with the user's own prod.keys; only the
# icon (a JPEG) is ever written to disk, in the cover cache.
SWITCH_ICON_LANGS = ("AmericanEnglish", "BritishEnglish", "CanadianFrench", "French", "German",
                     "LatinAmericanSpanish", "Spanish", "Italian", "Dutch", "Portuguese",
                     "BrazilianPortuguese", "Russian", "Japanese", "Korean",
                     "TraditionalChinese", "SimplifiedChinese")
NACP_LANGS = ("AmericanEnglish", "BritishEnglish", "Japanese", "French", "German",
              "LatinAmericanSpanish", "Spanish", "Italian", "Dutch", "CanadianFrench",
              "Portuguese", "Russian", "Korean", "TraditionalChinese", "SimplifiedChinese",
              "BrazilianPortuguese")
_NCA_CONTROL = 2
_SW_MAX_ENTRIES = 4096


class SwitchIconError(Exception):
    """Why a Switch file's icon couldn't be read (shown in the cover panel)."""


def _aes():
    try:
        from Crypto.Cipher import AES  # pycryptodome, installed with nsz (bundled in the .exe)
        return AES
    except Exception:
        try:
            from Cryptodome.Cipher import AES
            return AES
        except Exception:
            raise SwitchIconError("Switch icons need nsz installed (pip install nsz)")


def load_switch_keys(path) -> dict:
    """prod.keys / keys.txt -> {name: bytes}."""
    keys = {}
    try:
        for line in Path(path).read_text("utf-8", "replace").splitlines():
            m = re.match(r"\s*([a-z0-9_]+)\s*=\s*([0-9a-f]+)\s*$", line, re.I)
            if m and len(m.group(2)) % 2 == 0:
                keys[m.group(1).lower()] = bytes.fromhex(m.group(2))
    except (OSError, ValueError):
        pass
    return keys


def _ecb_dec(key: bytes, data: bytes) -> bytes:
    return _aes().new(key, _aes().MODE_ECB).decrypt(data)


def _derived_key(keys: dict, name: str, gen: int):
    """key_area_key_<kind>_XX or titlekek_XX: from prod.keys, or derived from master_key_XX
    and the *_source keys the same way nsz / hactool do."""
    direct = keys.get(f"{name}_{gen:02x}")
    if direct and len(direct) == 16:
        return direct
    master = keys.get(f"master_key_{gen:02x}")
    if not master:
        return None
    try:
        if name == "titlekek":
            return _ecb_dec(master, keys["titlekek_source"])
        kek = _ecb_dec(master, keys["aes_kek_generation_source"])
        src_kek = _ecb_dec(kek, keys[name + "_source"])
        return _ecb_dec(src_kek, keys["aes_key_generation_source"])
    except (KeyError, ValueError):
        return None


def _xts_decrypt(key: bytes, data: bytes, sector: int = 0, sector_size: int = 0x200) -> bytes:
    """AES-128-XTS with Nintendo's tweak (sector number stored big-endian)."""
    AES = _aes()
    k1 = AES.new(key[:16], AES.MODE_ECB)
    k2 = AES.new(key[16:32], AES.MODE_ECB)
    out = bytearray()
    for s in range(0, len(data), sector_size):
        t = int.from_bytes(k2.encrypt(sector.to_bytes(16, "big")), "little")
        chunk = data[s:s + sector_size]
        for b in range(0, len(chunk), 16):
            tb = t.to_bytes(16, "little")
            blk = bytes(x ^ y for x, y in zip(chunk[b:b + 16], tb))
            out += bytes(x ^ y for x, y in zip(k1.decrypt(blk), tb))
            t <<= 1
            if t >> 128:
                t = (t & ((1 << 128) - 1)) ^ 0x87
        sector += 1
    return bytes(out)


def _ctr_read(f, key: bytes, ctr_hi: bytes, base: int, off: int, n: int) -> bytes:
    """Read n bytes at NCA offset `off` (file position base + off), AES-CTR decrypted."""
    AES = _aes()
    start = off & ~0xF
    f.seek(base + start)
    data = f.read(n + (off - start))
    iv = ctr_hi + (start >> 4).to_bytes(8, "big")
    plain = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv).decrypt(data)
    return plain[off - start:off - start + n]


def _pfs0_entries(f, base: int) -> dict:
    """PFS0 at file offset base -> {name: (absolute offset, size)}."""
    f.seek(base)
    h = f.read(16)
    if h[:4] != b"PFS0":
        return {}
    count, strsz = int.from_bytes(h[4:8], "little"), int.from_bytes(h[8:12], "little")
    if count > _SW_MAX_ENTRIES or strsz > 1 << 20:
        return {}
    table = f.read(count * 0x18)
    strings = f.read(strsz)
    data = base + 16 + count * 0x18 + strsz
    out = {}
    for i in range(count):
        e = table[i * 0x18:(i + 1) * 0x18]
        off, size = int.from_bytes(e[0:8], "little"), int.from_bytes(e[8:16], "little")
        no = int.from_bytes(e[16:20], "little")
        name = strings[no:strings.find(b"\0", no)].decode("utf-8", "replace")
        out[name] = (data + off, size)
    return out


def _hfs0_entries(f, base: int) -> dict:
    f.seek(base)
    h = f.read(16)
    if h[:4] != b"HFS0":
        return {}
    count, strsz = int.from_bytes(h[4:8], "little"), int.from_bytes(h[8:12], "little")
    if count > _SW_MAX_ENTRIES or strsz > 1 << 20:
        return {}
    table = f.read(count * 0x40)
    strings = f.read(strsz)
    data = base + 16 + count * 0x40 + strsz
    out = {}
    for i in range(count):
        e = table[i * 0x40:(i + 1) * 0x40]
        off, size = int.from_bytes(e[0:8], "little"), int.from_bytes(e[8:16], "little")
        no = int.from_bytes(e[16:20], "little")
        name = strings[no:strings.find(b"\0", no)].decode("utf-8", "replace")
        out[name] = (data + off, size)
    return out


def switch_container(f) -> dict:
    """{name: (offset, size)} of the files in an NSP/NSZ, or of an XCI/XCZ's secure partition."""
    f.seek(0)
    head = f.read(0x200)
    if head[:4] == b"PFS0":
        return _pfs0_entries(f, 0)
    for start in (0, 0x1000):  # some XCI dumps carry a 0x1000-byte key area in front
        f.seek(start + 0x100)
        h = f.read(0x40)
        if h[:4] == b"HEAD":
            root = start + int.from_bytes(h[0x30:0x38], "little")
            parts = _hfs0_entries(f, root)
            if "secure" in parts:
                return _hfs0_entries(f, parts["secure"][0])
    return {}


def _ticket_titlekey(f, off: int, size: int):
    """Encrypted common title key of a .tik (None for personalised tickets)."""
    f.seek(off)
    t = f.read(min(size, 0x400))
    sig = int.from_bytes(t[0:4], "little")
    pad = {0x10000: 0x23C, 0x10001: 0x13C, 0x10002: 0x7C, 0x10003: 0x23C,
           0x10004: 0x13C, 0x10005: 0x7C}.get(sig)
    if pad is None or len(t) < pad + 0x180:
        return None
    body = t[4 + pad:]
    if body[0x141] != 0:  # title key type: 0 common, 1 personalised (RSA, console-bound)
        return None
    return body[0x40:0x50]


def read_switch_control(path: Path, keys_path) -> dict:
    """Icon and title of a Switch NSP/NSZ/XCI/XCZ -> {"icon": jpeg bytes, "title": str,
    "publisher": str, "lang": str}. Raises SwitchIconError with a readable reason."""
    if not keys_path:
        raise SwitchIconError("needs your prod.keys (set it in Switch NSZ... settings)")
    keys = load_switch_keys(keys_path)
    hk = keys.get("header_key")
    if not hk or len(hk) != 32:
        raise SwitchIconError(f"header_key missing from {Path(keys_path).name}")
    AES = _aes()
    try:
        with open(path, "rb") as f:
            files = switch_container(f)
            if not files:
                raise SwitchIconError("not a readable NSP / NSZ / XCI / XCZ")
            tickets = {n[:-4].lower(): v for n, v in files.items() if n.lower().endswith(".tik")}
            control = None
            for name, (off, size) in files.items():
                if not name.lower().endswith(".nca") or name.lower().endswith(".cnmt.nca") \
                        or size < 0xC00:
                    continue
                f.seek(off)
                hdr = _xts_decrypt(hk, f.read(0xC00))
                if hdr[0x200:0x204] not in (b"NCA3", b"NCA2"):
                    raise SwitchIconError("couldn't decrypt the file with your header_key")
                if hdr[0x205] == _NCA_CONTROL:
                    control = (off, size, hdr)
                    break
            if not control:
                raise SwitchIconError("no Control NCA in this file (DLC or a broken dump?)")
            off, size, hdr = control
            gen = max(hdr[0x206], hdr[0x220])
            gen = gen - 1 if gen > 0 else 0
            rights = hdr[0x230:0x240]
            if any(rights):
                tik = tickets.get(rights.hex())
                if not tik:
                    raise SwitchIconError("title key ticket (.tik) missing from the file")
                enc = _ticket_titlekey(f, *tik)
                kek = _derived_key(keys, "titlekek", gen)
                if enc is None:
                    raise SwitchIconError("personalised ticket: the title key can't be read")
                if not kek:
                    raise SwitchIconError(f"master_key_{gen:02x} missing from your keys "
                                          "(update prod.keys)")
                key = _ecb_dec(kek, enc)
            else:
                kind = ("key_area_key_application", "key_area_key_ocean",
                        "key_area_key_system")[min(hdr[0x207], 2)]
                kak = _derived_key(keys, kind, gen)
                if not kak:
                    raise SwitchIconError(f"master_key_{gen:02x} missing from your keys "
                                          "(update prod.keys)")
                key = _ecb_dec(kak, hdr[0x300:0x340])[0x20:0x30]
            # section 0 of a Control NCA: RomFS (IVFC), AES-CTR
            fsh = hdr[0x400:0x600]
            # FS type 0 = RomFS, hash type 3 = hierarchical integrity (IVFC), crypto 3 = CTR
            if fsh[0x2] != 0 or fsh[0x3] != 3 or fsh[0x4] != 3 or fsh[0x8:0xC] != b"IVFC":
                raise SwitchIconError("unexpected Control NCA layout")
            sec_start = int.from_bytes(hdr[0x240:0x244], "little") * 0x200
            romfs = sec_start + int.from_bytes(fsh[0x18 + 5 * 0x18:0x20 + 5 * 0x18], "little")
            ctr_hi = fsh[0x140:0x148][::-1]
            rd = lambda o, n: _ctr_read(f, key, ctr_hi, off, o, n)
            rh = rd(romfs, 0x50)
            q = [int.from_bytes(rh[i:i + 8], "little") for i in range(0, 0x50, 8)]
            if q[0] != 0x50:
                raise SwitchIconError("couldn't decrypt the icon (wrong keys?)")
            meta_off, meta_size, data_off = q[7], q[8], q[9]
            if meta_size > 1 << 20:
                raise SwitchIconError("unexpected Control NCA layout")
            meta = rd(romfs + meta_off, meta_size)
            found, pos = {}, 0
            while pos + 0x20 <= len(meta):
                d_off = int.from_bytes(meta[pos + 8:pos + 16], "little")
                d_size = int.from_bytes(meta[pos + 16:pos + 24], "little")
                n_len = int.from_bytes(meta[pos + 28:pos + 32], "little")
                name = meta[pos + 32:pos + 32 + n_len].decode("utf-8", "replace")
                found[name] = (d_off, d_size)
                pos += 0x20 + ((n_len + 3) & ~3)
            out = {"icon": None, "title": "", "publisher": "", "lang": ""}
            for lang in SWITCH_ICON_LANGS:
                ent = found.get(f"icon_{lang}.dat")
                if ent and 0 < ent[1] <= COVER_MAX_BYTES:
                    data = rd(romfs + data_off + ent[0], ent[1])
                    if image_kind(data):
                        out["icon"], out["lang"] = data, lang
                        break
            nacp = found.get("control.nacp")
            if nacp and nacp[1] >= 0x3000:
                raw = rd(romfs + data_off + nacp[0], 0x3000)
                for i in range(16):
                    name = raw[i * 0x300:i * 0x300 + 0x200].split(b"\0", 1)[0]
                    if name:
                        out["title"] = name.decode("utf-8", "replace").strip()
                        out["publisher"] = raw[i * 0x300 + 0x200:i * 0x300 + 0x300] \
                            .split(b"\0", 1)[0].decode("utf-8", "replace").strip()
                        break
            if not out["icon"]:
                raise SwitchIconError("no icon inside the file")
            return out
    except SwitchIconError:
        raise
    except (OSError, ValueError, IndexError, KeyError) as e:
        raise SwitchIconError(f"couldn't read the file ({e.__class__.__name__})")


# ---- Nintendo Switch: NCA integrity check (originals vs modified / corrupted) ------
# What is checked, for every NCA in an NSP / XCI (and NSZ / XCZ where possible):
#  1. the NCA header signature (RSA-2048-PSS, SHA-256) against Nintendo's public
#     "fixed key" - the same check the console and hactool do. Any edit to the
#     header (title rights removed, key generation lowered, re-keyed...) breaks it.
#  2. the SHA-256 of each section's FS header against the hash in the signed header.
#  3. the Meta NCA's CNMT: its section is decrypted and its hash table checked
#     against the signed master hash, then the CNMT lists the SHA-256 and size of
#     every other NCA of the title, which are compared with the files.
#  4. XCI only: the HFS0 'secure' partition's own hashes of each entry.
# Signatures + hashes chain up to Nintendo's key, so a file that passes everything
# has every NCA exactly as Nintendo built it. What it can't prove: tickets and
# certificates aren't checked, NCZ (compressed) content can't be hashed without
# decompressing it, and a dump can pass while still being a "modified" release in
# a looser sense (e.g. an NSP rebuilt from an XCI, extra non-NCA files, a different
# ticket). The public moduli below come from hactool and Atmosphere (they match).
NCA_HDR_MODULI = (  # NCA header "fixed key" signature, retail, generations 0 and 1
    bytes.fromhex(
        "bfbe406cf4a780e9f07d0c99611d772f96bc4b9e58381b03abb175499f2b4d58"
        "34b005a37522be1a3f0373ac7068d116b904465eb707912f078b26def60007b2"
        "b451f80d0a5e58adebbc9ad649b964efa782b5cf6d7013b00f85f6a908aa4d67"
        "6687fa89ff7590181e6b3de98a68c92604d980ce3f5e92ce01ff063bf2c1a90c"
        "ce026f16bc92420a4164cd52b6344daec02edea4df27683cc1a060ad43f3fc86"
        "c13e6c46f77c299ffafdf0e3ce64e735f2f656566f6df1e242b08340a5c3202b"
        "cc9aaecaed4d7030a8701c70fd1363290279ead2a7af3528321c7be62f1aaa40"
        "7e328c2742fe8278ec0debe6834b6d8104401a9e9a67f67229fa04f09de4f403"),
    bytes.fromhex(
        "ade3e1fa0435e5b6dd49ea8929b1ffb643dfca96a04a13df43d9949796436548"
        "705833a27d357b96745e0b5c32181424c258b36c227aa1b7cb90a7a3f97d4516"
        "a5c8ed8fad395e9e4b51687df80c35c63f91ae44a592300d46f840ffd0ff06d2"
        "1c7f9618dcb71d663ed173bc158a2f94f300c183f1cdd78188abdf8cef97dd1b"
        "175f58f69ae9e8c22f3815f52107f837905d2e024024150d25b7265d09cc4cf4"
        "f21b94705a9eeeed7777d45199f5dc761ee36c8cd112d457d1b683e4e4fedae9"
        "b43b33e5378adfb57f89f19b9eb015b23afeea61845b7d4b23120b8312f2226b"
        "b922964b260b635e965752a3676422cad0563e74b5981f0df8b334e698685aad"),
)
NCA_ORIGINAL, NCA_MODIFIED, NCA_CORRUPTED, NCA_UNCHECKED = (
    "Original", "Modified", "Corrupted", "Not fully checked")
NCA_SORT_DIRS = {NCA_ORIGINAL: "Original", NCA_MODIFIED: "Modified or corrupted",
                 NCA_CORRUPTED: "Modified or corrupted"}
NCA_CHECK_EXT = {".nsp", ".xci", ".nsz", ".xcz"}
_NCA_META = 1
_CNMT_DELTA = 6           # delta fragments: listed in update CNMTs, usually left out of NSPs
_NCA_META_MAX = 32 << 20  # a Meta NCA section is a few KB; refuse anything absurd
NCA_TYPE_NAMES = {0: "Program", 1: "Meta", 2: "Control", 3: "Manual", 4: "Data",
                  5: "PublicData"}
CNMT_TYPE_NAMES = {0: "Meta", 1: "Program", 2: "Data", 3: "Control", 4: "HtmlDocument",
                   5: "LegalInformation", 6: "DeltaFragment"}


@dataclass
class NcaCheck:
    """Result of check_switch_file for one Switch file."""
    path: Path
    verdict: str = NCA_UNCHECKED
    modified: list = field(default_factory=list)   # reasons it was changed on purpose
    corrupted: list = field(default_factory=list)  # reasons the data is damaged
    unchecked: list = field(default_factory=list)  # what couldn't be verified, and why
    notes: list = field(default_factory=list)      # harmless remarks
    ncas: list = field(default_factory=list)       # one line per NCA for the report

    def finish(self):
        self.verdict = (NCA_MODIFIED if self.modified else NCA_CORRUPTED if self.corrupted
                        else NCA_UNCHECKED if self.unchecked else NCA_ORIGINAL)
        return self

    def report(self) -> str:
        out = [f"== {self.path.name} ==", f"Result: {self.verdict}"]
        for title, items in (("Modified", self.modified), ("Corrupted", self.corrupted),
                             ("Not checked", self.unchecked), ("Notes", self.notes)):
            out += [f"  {title}: {x}" for x in items]
        out += [f"  {x}" for x in self.ncas]
        return "\n".join(out)


def nca_header_signature_ok(hdr: bytes, moduli=None) -> bool:
    """RSA-2048-PSS (SHA-256, MGF1-SHA-256, 32-byte salt) over header bytes 0x200-0x3FF,
    with the fixed-key modulus picked by the header's signature key generation (0x221)."""
    moduli = NCA_HDR_MODULI if moduli is None else moduli
    gen = hdr[0x221]
    if gen >= len(moduli):
        return False
    try:
        from Crypto.PublicKey import RSA
        from Crypto.Signature import pss
        from Crypto.Hash import SHA256
    except ImportError:
        from Cryptodome.PublicKey import RSA
        from Cryptodome.Signature import pss
        from Cryptodome.Hash import SHA256
    key = RSA.construct((int.from_bytes(moduli[gen], "big"), 65537))
    try:
        pss.new(key, salt_bytes=32).verify(SHA256.new(bytes(hdr[0x200:0x400])),
                                           bytes(hdr[0:0x100]))
        return True
    except (ValueError, TypeError):
        return False


def _xci_secure(f):
    """(offset of the secure HFS0, {name: (offset, size, hashed size, sha256)}) or (None, {})."""
    for start in (0, 0x1000):
        f.seek(start + 0x100)
        h = f.read(0x40)
        if h[:4] != b"HEAD":
            continue
        root = start + int.from_bytes(h[0x30:0x38], "little")
        parts = _hfs0_entries(f, root)
        if "secure" not in parts:
            continue
        base = parts["secure"][0]
        f.seek(base)
        hh = f.read(16)
        count, strsz = int.from_bytes(hh[4:8], "little"), int.from_bytes(hh[8:12], "little")
        if hh[:4] != b"HFS0" or count > _SW_MAX_ENTRIES or strsz > 1 << 20:
            return base, {}
        table, strings = f.read(count * 0x40), f.read(strsz)
        data = base + 16 + count * 0x40 + strsz
        out = {}
        for i in range(count):
            e = table[i * 0x40:(i + 1) * 0x40]
            no = int.from_bytes(e[16:20], "little")
            name = strings[no:strings.find(b"\0", no)].decode("utf-8", "replace")
            out[name] = (data + int.from_bytes(e[0:8], "little"), int.from_bytes(e[8:16], "little"),
                         int.from_bytes(e[20:24], "little"), e[32:64])
        return base, out
    return None, {}


def _nca_section_key(hdr: bytes, keys: dict):
    """AES-CTR key of a key-area NCA (no rights ID), or raise SwitchIconError."""
    gen = max(hdr[0x206], hdr[0x220])
    gen = gen - 1 if gen > 0 else 0
    kind = ("key_area_key_application", "key_area_key_ocean",
            "key_area_key_system")[min(hdr[0x207], 2)]
    kak = _derived_key(keys, kind, gen)
    if not kak:
        raise SwitchIconError(f"master_key_{gen:02x} missing from your keys (update prod.keys)")
    return _ecb_dec(kak, hdr[0x300:0x340])[0x20:0x30]


def _parse_cnmt(data: bytes) -> dict:
    """CNMT -> {"title_id", "version", "records": {nca id hex: (sha256, size, type)}}."""
    if len(data) < 0x20:
        raise ValueError("CNMT too short")
    ext = int.from_bytes(data[0xE:0x10], "little")
    count = int.from_bytes(data[0x10:0x12], "little")
    pos, recs = 0x20 + ext, {}
    for _ in range(count):
        r = data[pos:pos + 0x38]
        if len(r) < 0x38:
            raise ValueError("CNMT cut short")
        recs[r[0x20:0x30].hex()] = (r[0:0x20], int.from_bytes(r[0x30:0x36], "little"), r[0x36])
        pos += 0x38
    return {"title_id": int.from_bytes(data[0:8], "little"),
            "version": int.from_bytes(data[8:12], "little"), "records": recs}


def _read_meta_cnmt(f, off: int, hdr: bytes, keys: dict) -> dict:
    """Decrypt section 0 of a Meta NCA, check its hash table against the signed master
    hash, and parse the .cnmt inside. Raises ValueError (damaged) / SwitchIconError (keys)."""
    fsh = hdr[0x400:0x600]
    if fsh[2] != 1 or fsh[3] != 2 or fsh[4] not in (1, 3):
        raise ValueError("unexpected Meta NCA layout")
    master, block = fsh[0x08:0x28], int.from_bytes(fsh[0x28:0x2C], "little")
    ht_off, ht_size, p_off, p_size = (int.from_bytes(fsh[i:i + 8], "little")
                                      for i in (0x30, 0x38, 0x40, 0x48))
    sec_start = int.from_bytes(hdr[0x240:0x244], "little") * 0x200
    if block == 0 or ht_size > _NCA_META_MAX or p_size > _NCA_META_MAX \
            or ht_size < 32 * ((p_size + block - 1) // block):
        raise ValueError("unexpected Meta NCA layout")
    if fsh[4] == 3:
        key, ctr_hi = _nca_section_key(hdr, keys), fsh[0x140:0x148][::-1]
        rd = lambda o, n: _ctr_read(f, key, ctr_hi, off, o, n)
    else:
        def rd(o, n):
            f.seek(off + o)
            return f.read(n)
    table = rd(sec_start + ht_off, ht_size)
    if hashlib.sha256(table).digest() != master:
        raise ValueError("Meta NCA hash table doesn't match its signed master hash")
    pfs = rd(sec_start + p_off, p_size)
    if len(pfs) != p_size:
        raise ValueError("Meta NCA is cut short")
    for i in range(0, p_size, block):
        if hashlib.sha256(pfs[i:i + block]).digest() != table[(i // block) * 32:(i // block + 1) * 32]:
            raise ValueError("Meta NCA data doesn't match its hash table")
    import io
    entries = _pfs0_entries(io.BytesIO(pfs), 0)
    cnmt = [v for n, v in entries.items() if n.lower().endswith(".cnmt")]
    if not cnmt:
        raise ValueError("no .cnmt inside the Meta NCA")
    o, n = cnmt[0]
    return _parse_cnmt(pfs[o:o + n])


def _hash_range(f, off: int, size: int, progress=None, cancel=None, chunk=8 << 20):
    """SHA-256 of size bytes at off; None if stopped. progress(bytes done)."""
    h = hashlib.sha256()
    f.seek(off)
    done = 0
    while done < size:
        if cancel is not None and cancel.is_set():
            return None
        b = f.read(min(chunk, size - done))
        if not b:
            break
        h.update(b)
        done += len(b)
        if progress:
            progress(len(b))
    return h.digest()


def check_switch_file(path: Path, keys_path, progress=None, cancel=None, moduli=None) -> NcaCheck:
    """Check every NCA of an NSP / NSZ / XCI / XCZ against Nintendo's signatures and
    hashes (see the comment above). progress(fraction 0..1). Returns an NcaCheck; its
    verdict is "Stopped" when cancel was set."""
    res = NcaCheck(Path(path))
    if not keys_path:
        res.unchecked.append("needs your prod.keys (set it in Switch NSZ settings)")
        return res.finish()
    keys = load_switch_keys(keys_path)
    hk = keys.get("header_key")
    if not hk or len(hk) != 32:
        res.unchecked.append(f"header_key missing from {Path(keys_path).name}")
        return res.finish()
    try:
        _aes()
        nca_header_signature_ok(bytes(0x400), moduli)  # pycryptodome's RSA is there
    except (SwitchIconError, ImportError) as e:
        res.unchecked.append(str(e) if isinstance(e, SwitchIconError)
                             else "needs nsz installed (pip install nsz)")
        return res.finish()
    try:
        fsize = os.path.getsize(path)
        with open(path, "rb") as f:
            _check_switch(f, fsize, res, keys, hk, progress, cancel, moduli)
    except OSError as e:
        res.corrupted.append(f"couldn't read the file ({e.strerror or e.__class__.__name__})")
    except (ValueError, IndexError, KeyError) as e:
        res.corrupted.append(f"unreadable structure ({e})")
    if cancel is not None and cancel.is_set():
        res.verdict = "Stopped"
        return res
    return res.finish()


def _check_switch(f, fsize, res, keys, hk, progress, cancel, moduli):
    f.seek(0)
    is_pfs = f.read(4) == b"PFS0"
    hfs_hashes = {}
    if is_pfs:
        files = _pfs0_entries(f, 0)
    else:
        _base, hfs_hashes = _xci_secure(f)
        files = {n: (v[0], v[1]) for n, v in hfs_hashes.items()}
    if not files:
        res.corrupted.append("not a readable NSP / NSZ / XCI / XCZ (container header damaged?)")
        return
    for name, (off, size) in files.items():
        if off + size > fsize:
            res.corrupted.append(f"{name}: cut short (file truncated, "
                                 f"{human(off + size - fsize)} missing)")
    ncas = {n: v for n, v in files.items()
            if n.lower().endswith((".nca", ".ncz")) and v[0] + v[1] <= fsize}
    if not ncas:
        res.corrupted.append("no NCA inside")
        return
    total = sum(v[1] for n, v in ncas.items() if n.lower().endswith(".nca")) or 1
    done = [0]

    def tick(n):
        done[0] += n
        if progress:
            progress(min(done[0] / total, 1.0))

    # XCI: the secure partition's own hash of the start of each entry (not for XCZ,
    # where nsz rewrote the entries)
    if any(n.lower().endswith(".ncz") for n in ncas):
        hfs_hashes = {}
    for name, (off, size, hsize, digest) in hfs_hashes.items():
        if name in ncas and 0 < hsize <= size and not name.lower().endswith(".ncz"):
            f.seek(off)
            if hashlib.sha256(f.read(hsize)).digest() != digest:
                res.corrupted.append(f"{name}: doesn't match the XCI partition hash")

    headers, cnmts, meta_failed = {}, [], False
    for name, (off, size) in sorted(ncas.items()):
        if size < 0xC00:
            res.corrupted.append(f"{name}: too small to be an NCA")
            continue
        f.seek(off)
        hdr = _xts_decrypt(hk, f.read(0xC00))
        if hdr[0x200:0x204] not in (b"NCA3", b"NCA2"):
            res.corrupted.append(f"{name}: header can't be decrypted (damaged, or not "
                                 "made with your header_key)")
            continue
        headers[name] = hdr
        ctype = hdr[0x205]
        line = f"{name}: {NCA_TYPE_NAMES.get(ctype, f'type {ctype}')} NCA"
        if nca_header_signature_ok(hdr, moduli):
            line += ", signature OK"
        else:
            line += ", signature FAILED"
            res.modified.append(f"{name}: header signature doesn't match Nintendo's key "
                                "(header edited - e.g. title rights removed or key generation "
                                "changed - or damaged)")
        if hdr[0x200:0x204] == b"NCA3":
            for i in range(4):
                start, end = struct.unpack_from("<II", hdr, 0x240 + i * 0x10)
                if not end:
                    continue
                want = hdr[0x280 + i * 0x20:0x2A0 + i * 0x20]
                if hashlib.sha256(hdr[0x400 + i * 0x200:0x600 + i * 0x200]).digest() != want:
                    res.corrupted.append(f"{name}: section {i} header doesn't match its "
                                         "signed hash")
        else:
            res.notes.append(f"{name}: old NCA2 format, section headers not checked")
        if name.lower().endswith(".nca"):
            declared = int.from_bytes(hdr[0x208:0x210], "little")
            if declared != size:
                res.corrupted.append(f"{name}: is {human(size)} but its header says "
                                     f"{human(declared)}")
        res.ncas.append(line)
        if ctype == _NCA_META:
            try:
                cnmts.append((name, _read_meta_cnmt(f, off, hdr, keys)))
            except SwitchIconError as e:
                meta_failed = True
                res.unchecked.append(f"{name}: CNMT not read: {e}")
            except (ValueError, IndexError) as e:
                meta_failed = True
                res.corrupted.append(f"{name}: {e}")
        if cancel is not None and cancel.is_set():
            return
    if not cnmts:
        if not any(h[0x205] == _NCA_META for h in headers.values()):
            res.corrupted.append("no Meta NCA (.cnmt.nca): the dump is incomplete")
        if not res.unchecked:
            res.unchecked.append("NCA contents not hashed (no readable CNMT)")
        return

    listed = {}
    for meta_name, c in cnmts:
        for nid, rec in c["records"].items():
            listed[nid] = rec
    metas = {n for n, _c in cnmts}
    present = {}
    for name in ncas:
        stem = name.rsplit("/", 1)[-1].lower()
        for suf in (".cnmt.nca", ".nca", ".ncz"):
            if stem.endswith(suf):
                stem = stem[:-len(suf)]
                break
        present[stem] = name
    for nid, (digest, rsize, rtype) in listed.items():
        name = present.get(nid)
        if name is None:
            if rtype != _CNMT_DELTA:
                res.corrupted.append(f"{nid}.nca ({CNMT_TYPE_NAMES.get(rtype, rtype)}) is "
                                     "listed in the CNMT but missing")
            continue
        off, size = ncas[name]
        if name.lower().endswith(".ncz"):
            res.unchecked.append(f"{name}: compressed (NCZ), content not hashed - use "
                                 "Verify (nsz) for that")
            continue
        if size != rsize:
            res.corrupted.append(f"{name}: is {human(size)}, the CNMT says {human(rsize)}")
            tick(size)
            continue
        got = _hash_range(f, off, size, tick, cancel)
        if got is None:
            return
        if got != digest:
            res.corrupted.append(f"{name}: content doesn't match the SHA-256 in the CNMT")
    for stem, name in present.items():
        if name in metas or stem in listed:
            continue
        if name in headers and headers[name][0x205] == _NCA_META:
            continue  # its CNMT couldn't be read: already reported
        if meta_failed:  # it may belong to the title whose CNMT couldn't be read
            res.unchecked.append(f"{name}: not hashed (its CNMT may be the unreadable one)")
            continue
        res.modified.append(f"{name}: not listed in any CNMT (extra NCA added)")
    for name in metas:  # a Meta NCA is named after the start of its own SHA-256
        off, size = ncas[name]
        got = _hash_range(f, off, size, tick, cancel)
        if got is None:
            return
        stem = name.rsplit("/", 1)[-1].lower().split(".")[0]
        if re.fullmatch(r"[0-9a-f]{32}", stem) and got[:16].hex() != stem:
            res.notes.append(f"{name}: file name isn't its hash (renamed; harmless)")


def nca_check_worker(paths: list, keys_path, q, cancel=None, moduli=None):
    """Background job for the GUI:
      ("nca_progress", index, total, file name, percent)
      ("nca_done", [NcaCheck], stopped)"""
    results, stopped = [], False
    for i, p in enumerate(paths, 1):
        if cancel is not None and cancel.is_set():
            stopped = True
            break
        q.put(("nca_progress", i, len(paths), p.name, 0.0))
        last = [0.0]

        def prog(frac, i=i, p=p):
            if frac - last[0] >= 0.01 or frac >= 1.0:
                last[0] = frac
                q.put(("nca_progress", i, len(paths), p.name, frac * 100))

        try:
            r = check_switch_file(p, keys_path, prog, cancel, moduli)
        except Exception as e:  # never kill the worker on one bad file
            r = NcaCheck(p)
            r.unchecked.append(f"check failed ({e.__class__.__name__}: {e})")
            r.finish()
        if r.verdict == "Stopped":
            stopped = True
            break
        results.append(r)
    q.put(("nca_done", results, stopped))


def nca_sort_plan(results: list, dest=None) -> list:
    """[(source, target)] moving each checked file into "Original" or "Modified or
    corrupted" - inside `dest`, or next to the file when dest is None. Files that
    weren't fully checked stay where they are."""
    plan = []
    for r in results:
        sub = NCA_SORT_DIRS.get(r.verdict)
        if not sub:
            continue
        base = Path(dest) if dest else r.path.parent
        if r.path.parent.name in NCA_SORT_DIRS.values() and not dest:
            base = r.path.parent.parent  # re-checking an already sorted file
        target = base / sub / r.path.name
        if target != r.path:
            plan.append((r.path, target))
    return plan


def nca_sort_worker(plan: list, mode: str, q, cancel=None):
    """Move / copy per plan, reporting like organize_worker so Undo works:
    ("org_progress", i, total) then ("org_done", log, errors, skipped, root, mode, stopped)."""
    log, errors, stopped, total = [], [], False, len(plan)
    for i, (src, dst) in enumerate(plan, 1):
        if cancel is not None and cancel.is_set():
            stopped = True
            break
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst = unique_file(dst)
            if mode == "move":
                shutil.move(str(src), str(dst))
            else:
                shutil.copy2(src, dst)
            log.append({"op": mode, "src": str(src), "dst": str(dst)})
        except Exception as e:
            errors.append(f"{src.name}: {e}")
        q.put(("org_progress", i, total))
    try:
        root = os.path.commonpath([str(p) for s, d in plan for p in (s.parent, d.parent.parent)])
    except ValueError:  # different drives
        root = str(plan[0][1].parent.parent) if plan else ""
    q.put(("org_done", log, errors, 0, root, mode, stopped))


def local_cover_file(path: Path):
    """An image next to the ROM with the same name, or in a covers / boxart folder."""
    stem = path.stem if path.suffix else path.name
    dirs = [path.parent] + [path.parent / d for d in COVER_DIRS]
    for d in dirs:
        for ext in COVER_IMG_EXT:
            for name in (stem + ext, stem + ext.upper()):
                p = d / name
                if p.is_file():
                    return p
    return None


class CoverCache:
    """Covers on disk: <root>/<key>.png plus index.json (where each came from, and
    online misses so they aren't asked for again every time)."""

    def __init__(self, root: Path = None):
        self.root = Path(root) if root else COVERS_DIR
        self.lock = threading.Lock()
        self._index = None

    # -- index --------------------------------------------------------------
    def _load(self) -> dict:
        if self._index is None:
            try:
                self._index = json.loads((self.root / "index.json").read_text("utf-8"))
                if not isinstance(self._index, dict):
                    self._index = {}
            except (OSError, ValueError):
                self._index = {}
        return self._index

    def _save(self):
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp = self.root / "index.json.tmp"
            tmp.write_text(json.dumps(self._index, indent=0), "utf-8")
            os.replace(tmp, self.root / "index.json")
        except OSError:
            pass

    def entry(self, key: str) -> dict:
        with self.lock:
            return dict(self._load().get(key) or {})

    def _set(self, key, value):
        with self.lock:
            idx = self._load()
            if value is None:
                idx.pop(key, None)
            else:
                idx[key] = value
            self._save()

    # -- keys / files -------------------------------------------------------
    @staticmethod
    def key(rom) -> str:
        """Stable across moves and renames by this app: the .pkg title ID, else system +
        file name (without extension)."""
        if rom.pkg and (rom.pkg.get("title_id") or rom.pkg.get("content_id")):
            raw = "pkg|" + (rom.pkg.get("content_id") or rom.pkg["title_id"])
        else:
            stem = rom.path.stem if rom.path.suffix else rom.path.name
            raw = f"{rom.system}|{stem.lower()}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]

    def path(self, key: str):
        for ext in (".png", ".gif"):
            p = self.root / (key + ext)
            if p.is_file():
                return p
        return None

    def store(self, key: str, data: bytes, source: str, extra: dict = None):
        """Save image bytes as this key's cover. Returns (path, "") or (None, why)."""
        blob, ext = normalize_cover(data)
        if blob is None:
            return None, ext
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            for old in (".png", ".gif"):
                (self.root / (key + old)).unlink(missing_ok=True)
            p = self.root / (key + ext)
            p.write_bytes(blob)
        except OSError as e:
            return None, f"couldn't save the cover: {e}"
        self._set(key, dict(extra or {}, source=source, time=int(__import__("time").time())))
        return p, ""

    def remove(self, key: str):
        """Forget a cover; automatic lookups skip this game until you ask again."""
        for ext in (".png", ".gif"):
            try:
                (self.root / (key + ext)).unlink(missing_ok=True)
            except OSError:
                pass
        self._set(key, {"source": "removed"})

    def note_miss(self, key: str, why: str = ""):
        self._set(key, {"source": "miss", "time": int(__import__("time").time()),
                        "v": COVER_MATCH_VERSION, "why": why})

    def recent_miss(self, key: str) -> bool:
        e = self.entry(key)
        if e.get("source") == "removed":
            return True
        return (e.get("source") == "miss" and e.get("v") == COVER_MATCH_VERSION
                and __import__("time").time() - e.get("time", 0) < COVER_MISS_DAYS * 86400)

    # -- box-art name lists (cached) -----------------------------------------
    def listing(self, system: str, fetch=http_get):
        """Names in libretro-thumbnails for a libretro system ('Nintendo - Game Boy'),
        cached for COVER_LIST_DAYS. Read from the GitHub API, else from the directory page
        of thumbnails.libretro.com. Returns [] when neither can be read (an empty answer
        is cached only when a server really said the folder is empty / missing)."""
        import time
        from urllib.parse import quote, unquote
        f = self.root / "lists" / (re.sub(r"[^\w.-]", "_", system.replace(" ", "_")) + ".json")
        try:
            data = json.loads(f.read_text("utf-8"))
            if time.time() - data.get("time", 0) < COVER_LIST_DAYS * 86400:
                return data.get("names", [])
        except (OSError, ValueError, AttributeError):
            pass
        names, answered = [], False
        repo = system.replace(" ", "_")
        try:  # GitHub trees API (60 requests / hour without an account)
            top = fetch(LIBRETRO_TREE.format(repo=repo, sha="master"))
            answered = True
            sha = None
            for t in (json.loads(top).get("tree", []) if top else []):
                if t.get("path") == "Named_Boxarts" and t.get("type") == "tree":
                    sha = t.get("sha")
            sub = fetch(LIBRETRO_TREE.format(repo=repo, sha=sha)) if sha else None
            for t in (json.loads(sub).get("tree", []) if sub else []):
                p = t.get("path", "")
                if t.get("type") == "blob" and p.lower().endswith(".png"):
                    names.append(p[:-4])
        except (CoverOffline, ValueError, AttributeError, TypeError):
            answered = False
        if not names:  # directory listing of the libretro server
            try:
                page = fetch(LIBRETRO_SITE_DIR.format(system=quote(system)))
                answered = answered or page is not None
                text = (page or b"").decode("utf-8", "replace")
                for href in re.findall(r'href="([^"?#]+?\.png)"', text, re.I):
                    n = unquote(href.rsplit("/", 1)[-1])[:-4]
                    if n and n not in names:
                        names.append(n)
            except CoverOffline:
                pass
        if names or answered:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"time": int(time.time()), "names": names}), "utf-8")
            except OSError:
                pass
        return names


def libretro_fetch(lr: str, name: str, fetch=http_get, state=None):
    """Box-art PNG bytes of an exact libretro name, or None. GitHub first, then the
    libretro server (from then on, if GitHub can't be reached). Raises CoverOffline
    when neither answers."""
    from urllib.parse import quote
    state = state if state is not None else {"github": True}
    fname = quote(libretro_name(name))
    if state.get("github", True):
        try:
            data = fetch(LIBRETRO_RAW.format(repo=lr.replace(" ", "_"), name=fname))
            return data if data and image_kind(data) else None
        except CoverOffline:
            state["github"] = False
    data = fetch(LIBRETRO_SITE.format(system=quote(lr), name=fname))
    return data if data and image_kind(data) else None


def search_covers(system: str, query: str, region: str = "", cache: CoverCache = None,
                  fetch=http_get, limit: int = 30):
    """Candidates for the Search cover window -> ([(libretro system, name, score)], message)."""
    repos = LIBRETRO_SYSTEMS.get(system)
    if not repos:
        return [], f"No free online box art for {system}."
    out, offline = [], ""
    for lr in repos:
        try:
            names = (cache or CoverCache()).listing(lr, fetch)
        except CoverOffline as e:
            names, offline = [], str(e)
        out += [(lr, n, sc) for sc, n in rank_listed(names, query, region, limit)]
    out.sort(key=lambda t: (-t[2], _region_rank(t[1], region)))
    if out:
        return out[:limit], ""
    if offline:
        return [], "Offline: couldn't read the list of covers."
    return [], ("Nothing close in libretro-thumbnails (or its list couldn't be read). "
                "You can still try the exact name you typed.")


def libretro_lookup(system: str, stem: str, region: str = "", fetch=http_get,
                    cache: CoverCache = None):
    """Box art from libretro-thumbnails -> (bytes, "libretro: <name>") or (None, why).
    Tries likely exact names, then the closest title in that system's list of names.
    Raises CoverOffline when no server answers at all."""
    repos = LIBRETRO_SYSTEMS.get(system)
    if not repos:
        return None, f"no free online box art for {system} - use Set from file"
    tried, state = set(), {"github": True}

    def get(lr, name):
        if (lr, name) in tried:
            return None
        tried.add((lr, name))
        return libretro_fetch(lr, name, fetch, state)

    for lr in repos:
        for name in cover_names(stem, region):
            data = get(lr, name)
            if data:
                return data, f"libretro: {name}"
    if cache is not None:  # no exact name: pick from the list of what exists
        best = None
        for lr in repos:
            try:
                names = cache.listing(lr, fetch)
            except CoverOffline:
                names = []
            ranked = rank_listed(names, stem, region, limit=5)
            if ranked and (best is None or ranked[0][0] > best[0]):
                best = (ranked[0][0], lr, ranked[0][1])
        if best and best[0] >= COVER_FUZZY_MIN:
            data = get(best[1], best[2])
            if data:
                return data, f"libretro: {best[2]}"
        if best:
            return None, (f"no match in libretro-thumbnails (closest: {best[2]}) - "
                          "try Search cover...")
    return None, "no match in libretro-thumbnails - try Search cover..."


def find_cover(rom, cache: CoverCache, online: bool = False, fetch=http_get,
               force: bool = False, keys=None):
    """Cover for a ROM -> (path or None, message). Looks in the cache first, then the
    local sources, then online (only if `online`). `force` retries after a miss/removal."""
    key = cache.key(rom)
    p = cache.path(key)
    if p:
        return p, "saved cover (" + (cache.entry(key).get("source") or "cache") + ")"
    if cache.recent_miss(key) and not force:
        e = cache.entry(key)
        return None, ("cover removed - use Find cover to look again"
                      if e.get("source") == "removed" else
                      (e.get("why") or "no cover found earlier") + " (checked recently)")
    local = local_cover_file(rom.path)
    if local:
        try:
            p, why = cache.store(key, local.read_bytes(), f"file: {local.name}")
            if p:
                return p, f"from {local.name}"
        except OSError:
            pass
    if rom.path.suffix.lower() == ".pkg":
        icon = read_pkg_icon(rom.path)
        if icon:
            p, why = cache.store(key, icon, "package icon")
            if p:
                return p, "icon stored in the package"
    if rom.path.suffix.lower() in SWITCH_EXT:
        try:
            ctl = read_switch_control(rom.path, keys if keys is not None else find_keys())
        except SwitchIconError as e:
            return None, f"Switch icon: {e}"
        p, why = cache.store(key, ctl["icon"], "icon inside the file",
                             {"title": ctl["title"], "publisher": ctl["publisher"]})
        return (p, "icon inside the file") if p else (None, why)
    if not online:
        return None, ("online lookup is off - turn on Settings > Look up covers online, "
                      "or use Set from file")
    try:
        data, how = libretro_lookup(rom.system, cover_title(rom), rom.region, fetch, cache)
    except CoverOffline as e:
        return None, f"offline - couldn't reach the cover servers ({e})"
    if data:
        p, why = cache.store(key, data, how)
        return (p, how) if p else (None, why)
    cache.note_miss(key, how)
    return None, how


def cover_worker(roms, cache: CoverCache, online: bool, q, cancel=None, fetch=http_get,
                 keys=None):
    """Find covers for many ROMs in the background. Posts ("cover_progress", i, n) and
    finally ("cover_bulk_done", found, total, stopped, offline_message, missing) where
    missing = [(system, file name, why)] for the games still without a cover."""
    found, offline, stopped, missing = 0, "", False, []
    for i, rom in enumerate(roms, 1):
        if cancel is not None and cancel.is_set():
            stopped = True
            break
        try:
            p, msg = find_cover(rom, cache, online, fetch, keys=keys)
        except Exception as e:  # never let one odd file stop the run
            p, msg = None, str(e)
        if p:
            found += 1
        elif msg.startswith("offline"):
            offline = msg
            break
        else:
            missing.append((rom.system, rom.path.name, msg))
        q.put(("cover_progress", i, len(roms)))
    q.put(("cover_bulk_done", found, len(roms), stopped, offline, missing))


def missing_report(missing: list) -> str:
    """Text listing the games without a cover, grouped by system."""
    by = defaultdict(list)
    for system, name, why in missing:
        by[system].append((name, why))
    lines = [f"{len(missing):,} game(s) without a cover", ""]
    for system in sorted(by, key=lambda s: (-len(by[s]), s)):
        items = by[system]
        note = ("  (no free online box art: use Set from file or images next to the ROMs)"
                if system not in LIBRETRO_SYSTEMS and system != "Nintendo Switch" else "")
        lines.append(f"{system}: {len(items):,}{note}")
        for name, why in sorted(items):
            lines.append(f"    {name}" + (f"  -  {why}" if why and not note else ""))
        lines.append("")
    return "\n".join(lines)


# ---- PS4 controller (DualShock 4) status ---------------------------------------------------
# Is a DualShock 4 plugged in (USB) or paired (Bluetooth), and how full is its battery? Read
# straight from the controller's HID input report through the `hidapi` package (module `hid`).
# No hidapi, no controller, or a controller another program holds: a plain status, never a crash.
SONY_VID = 0x054C
DS4_PRODUCTS = {0x05C4: "DualShock 4", 0x09CC: "DualShock 4 (v2)",
                0x0BA0: "DualShock 4 USB wireless adapter"}
DS4_USB_REPORT, DS4_BT_REPORT = 0x01, 0x11
DS4_USB_BATTERY, DS4_BT_BATTERY = 30, 32  # byte holding the battery level + cable bit
DS4_REFRESH_MS = 10_000  # Sony tab: check again every 10 s


@dataclass
class ControllerStatus:
    """What one controller check found; label() is the text shown on the maker tab."""
    connected: bool = False
    name: str = ""
    connection: str = ""          # "USB" / "Bluetooth" / "" (unknown)
    battery: int | None = None    # percent, None = unknown
    charging: bool = False
    full: bool = False
    note: str = ""                # why the battery is unknown, or why nothing was found
    title: str = "Controller"     # label prefix: "PS4 controller", "8BitDo SN30 Pro"
    approx: bool = False          # the pad only reports coarse steps: "about 75%"
    level: str = ""               # "low" / "medium"... when that is all Windows says (X-input)

    def label(self) -> str:
        t = self.title
        if not self.connected:
            return f"{t}: {self.note or 'not connected'}"
        via = f" ({self.connection})" if self.connection else ""
        if self.battery is None and self.level:
            return f"{t}: connected{via}, battery {self.level}"
        if self.battery is None:
            return f"{t}: connected{via}, battery unknown" + (
                f" - {self.note}" if self.note else "")
        state = " - full" if self.full else " - charging" if self.charging else ""
        about = "about " if self.approx else ""
        return f"{t}: connected{via}, battery {about}{self.battery}%{state}"

    def short(self) -> str:
        """The label on the maker tab, which has little room: "8BitDo SN30 Pro: USB,
        55% charging", "PS4 controller: Bluetooth, in use by another program"."""
        t = self.title
        if not self.connected:
            return f"{t}: {self.note or 'not connected'}"
        via = self.connection or "connected"
        if self.battery is None and self.level:
            return f"{t}: {via}, battery {self.level}"
        if self.battery is None:
            return f"{t}: {via}, {self.note or 'battery unknown'}"
        state = " full" if self.full else " charging" if self.charging else ""
        about = "about " if self.approx else ""
        return f"{t}: {via}, {about}{self.battery}%{state}"


@dataclass
class DS4Status(ControllerStatus):
    title: str = "PS4 controller"


def _hid():
    try:
        import hid  # the `hidapi` package
        return hid if hasattr(hid, "enumerate") else None
    except Exception:
        return None


def ds4_battery_from_report(report) -> tuple[str, int, bool, bool] | None:
    """(connection, percent, charging, full) from one DS4 input report, report id first (as
    hidapi hands it over): 0x01 = USB (64 bytes), 0x11 = Bluetooth full report (78 bytes).
    The battery byte: low nibble = level, bit 4 = cable plugged in. On battery the level goes
    0-9 (+1 => 10 steps), on cable 0-10, and 11 means charged (Linux hid-sony does the same).
    None for a report without battery data (the short Bluetooth 0x01 report, a too-short read)."""
    data = bytes(report or b"")
    if len(data) >= 64 and data[0] == DS4_USB_REPORT:
        conn, off = "USB", DS4_USB_BATTERY
    elif len(data) >= DS4_BT_BATTERY + 1 and data[0] == DS4_BT_REPORT:
        conn, off = "Bluetooth", DS4_BT_BATTERY
    else:
        return None
    b = data[off]
    cable, level = bool(b & 0x10), b & 0x0F
    full = cable and level > 10
    charging = cable and not full
    if not cable:
        level += 1
    return conn, min(level, 10) * 10, charging, full


# What the paired-device list and the USB descriptor say about a pad, whatever ids it shows:
#   mac       = its Bluetooth address, 12 lower-case hex digits
#   real_name = the name it paired with, or its own USB product name
# In X-input mode Windows calls every pad "Bluetooth XINPUT compatible input device" (045E:02E0)
# or "Controller (XBOX 360 For Windows)" (045E:028E), so product_string alone can't tell an SN30.
def _win_ancestors(path):
    """(cfgmgr32, node, device id in capitals) of a HID device path on Windows and of up to four
    devices above it: its Bluetooth or USB device is one of those."""
    import ctypes
    from ctypes import byref, wintypes
    path = path.decode("utf-8", "replace") if isinstance(path, bytes) else str(path)
    # \\?\hid#vid_045e&pid_028e&ig_00#8&1a2b&0&0000#{class guid} -> HID\VID_045E&PID_028E&IG_00\8&...
    inst = re.sub(r"^\\\\[?.]\\", "", path).rsplit("#{", 1)[0].replace("#", "\\")
    cfg = ctypes.WinDLL("cfgmgr32")
    node = wintypes.DWORD()
    if cfg.CM_Locate_DevNodeW(byref(node), ctypes.c_wchar_p(inst), 0):
        return
    for _ in range(5):
        buf = ctypes.create_unicode_buffer(400)
        if cfg.CM_Get_Device_IDW(node, buf, 400, 0):
            return
        yield cfg, node, buf.value.upper()
        if cfg.CM_Get_Parent(byref(node), node, 0):
            return


def _win_pad_identity(path) -> tuple[str, str]:
    """(mac, real name) of a HID device path on Windows, "" for what isn't known. Walks up the
    device tree to the Bluetooth / USB device itself (cfgmgr32), then looks up the paired name."""
    for cfg, node, dev_id in _win_ancestors(path):
        m = re.search(r"&([0-9A-F]{12})_C|DEV_([0-9A-F]{12})", dev_id)
        if dev_id.startswith("BTH") and m:
            mac = (m[1] or m[2]).lower()
            return mac, _win_paired_name(mac)
        if dev_id.startswith("USB\\") and not re.search(r"&(MI|IG)_", dev_id):
            return "", _win_bus_name(cfg, node)
    return "", ""


def _win_battery(path) -> int | None:
    """The battery percent Windows itself keeps for a Bluetooth device (the one its Bluetooth
    settings page shows), None when it has none."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import byref, wintypes
    # the Bluetooth battery property: a byte, 0-100
    key = (ctypes.c_ubyte * 20)(*uuid.UUID("104ea319-6ee2-4701-bd47-8ddbf425bbe5").bytes_le,
                                2, 0, 0, 0)
    try:
        for cfg, node, dev_id in _win_ancestors(path):
            if not dev_id.startswith(("HID\\", "BTH")):
                break  # past the pad: the PC's own Bluetooth adapter or USB bus
            buf, size, kind = ctypes.c_ubyte(), wintypes.ULONG(1), wintypes.ULONG()
            failed = cfg.CM_Get_DevNode_PropertyW(node, byref(key), byref(kind), byref(buf),
                                                  byref(size), 0)
            if not failed and kind.value == 3 and 0 < buf.value <= 100:  # 3 = DEVPROP_TYPE_BYTE
                return buf.value
    except Exception:
        pass
    return None


def _xinput_batteries() -> list[tuple[int, int]]:
    """(battery type, level 0-3) of every connected X-input controller, from Windows."""
    if sys.platform != "win32":
        return []
    import ctypes
    try:
        dll = ctypes.WinDLL("xinput1_4")
        out = []
        for slot in range(4):
            info, state = (ctypes.c_ubyte * 2)(), (ctypes.c_uint32 * 4)()  # XINPUT_STATE: 16 bytes
            if dll.XInputGetState(slot, state) == 0:
                failed = dll.XInputGetBatteryInformation(slot, 0, info)  # 0 = the pad itself
                out.append((255, 0) if failed else (info[0], info[1]))
        return out
    except Exception:
        return []


def _win_bus_name(cfg, node) -> str:
    """The name a device gave itself on its bus (a USB pad's product name), "" if none."""
    import ctypes
    from ctypes import byref, wintypes
    # DEVPKEY_Device_BusReportedDeviceDesc {540b947e-8b40-45bc-a8a2-6a0b894cbda2}, 4
    key = (ctypes.c_ubyte * 20)(*uuid.UUID("540b947e-8b40-45bc-a8a2-6a0b894cbda2").bytes_le,
                                4, 0, 0, 0)
    buf, size, kind = ctypes.create_unicode_buffer(400), wintypes.ULONG(800), wintypes.ULONG()
    failed = cfg.CM_Get_DevNode_PropertyW(node, byref(key), byref(kind), buf, byref(size), 0)
    return "" if failed else buf.value.strip()


def _win_paired_name(mac: str) -> str:
    """The name a Bluetooth device had when it was paired with this PC (Windows registry)."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services"
                            rf"\BTHPORT\Parameters\Devices\{mac}") as k:
            for value in ("Name", "LEName", "FriendlyName"):
                try:
                    raw = winreg.QueryValueEx(k, value)[0]
                except OSError:
                    continue
                name = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
                name = name.strip("\0 ")
                if name:
                    return name
    except OSError:
        pass
    return ""


def _pad_identity(info) -> tuple[str, str]:
    """(mac, real name) of one enumerated device, "" for what isn't known."""
    mac = name = ""
    if sys.platform == "win32":
        try:
            mac, name = _win_pad_identity(info["path"])
        except Exception:
            pass
    if not mac:  # hidapi's serial number of a Bluetooth pad is its address
        digits = re.sub(r"[:\-\s]", "", info.get("serial_number") or "").lower()
        if re.fullmatch(r"[0-9a-f]{12}", digits) and (
                info.get("bus_type") != 1 or digits.startswith(EIGHTBITDO_OUI)):
            mac = digits
    return mac, name


def _is_gamepad(info) -> bool:
    return info.get("usage_page") == 1 and info.get("usage") in (4, 5)  # joystick, game pad


def _pad_infos(hid) -> list[dict]:
    """Every connected HID device once, with its `mac` and `real_name` when it is a game pad."""
    try:
        infos = hid.enumerate(0, 0)  # all of them: some pads use other makers' ids
    except Exception:
        return []
    by_path = {}
    for d in infos or []:
        path = d.get("path")
        # Linux lists one path once per usage: the game pad one says what it is
        if path and (path not in by_path or
                     (_is_gamepad(d) and not _is_gamepad(by_path[path]))):
            by_path[path] = d
    out = []
    for d in by_path.values():
        d = dict(d, mac="", real_name="")
        if _is_gamepad(d) or not d.get("usage_page"):
            d["mac"], d["real_name"] = _pad_identity(d)
        out.append(d)
    return out


def _one_per_pad(infos: list[dict]) -> list[dict]:
    """Windows lists each part of a pad (game pad, keyboard, vendor data) as its own device: keep
    one per physical pad, the game pad part where there is one. Sorted, so that two identical
    pads keep their order from one check to the next."""
    ids = lambda d: (d.get("vendor_id"), d.get("product_id"))
    pads = {ids(d) for d in infos if _is_gamepad(d)}
    out = {}
    for d in sorted(infos, key=lambda d: str(d["path"])):
        if ids(d) in pads and not _is_gamepad(d):
            continue
        path = d["path"]
        path = path.decode("utf-8", "replace") if isinstance(path, bytes) else str(path)
        # ...&col02#8&1a2b3c&0&0001#{guid}: parts of one interface differ only in these two numbers
        part = re.sub(r"&col[0-9a-f]+|&[0-9a-f]{4}(?=#\{)", "", path.lower())
        out.setdefault(d["mac"] or part, d)
    return list(out.values())


def ds4_statuses(hid, infos=None, reads: int = 6, timeout_ms: int = 250) -> list[DS4Status]:
    """Every connected DualShock 4 with its battery. `hid` is the hidapi module (or a stand-in in
    the tests). Takes at most about reads * timeout_ms per controller: run it off the UI thread."""
    infos = _pad_infos(hid) if infos is None else infos
    devs = _one_per_pad([d for d in infos if d.get("vendor_id") == SONY_VID
                         and d.get("product_id") in DS4_PRODUCTS
                         and not eightbitdo_model(d)])  # an 8BitDo pad in macOS mode poses as one
    found = []  # (mac, status)
    for info in devs:
        name = DS4_PRODUCTS[info["product_id"]]
        bus = info.get("bus_type")  # hidapi >= 0.14: 1 = USB, 2 = Bluetooth
        conn = {1: "USB", 2: "Bluetooth"}.get(bus, "")
        st, mac = DS4Status(connected=True, name=name, connection=conn), info["mac"]
        found.append([mac, st])
        try:
            dev = hid.device()
            dev.open_path(info["path"])
        except Exception:
            st.note = "in use by another program"
            continue
        try:
            if conn != "USB":
                # Bluetooth: the pad sends short reports (no battery) until feature report
                # 0x05 is read; afterwards it sends the full 0x11 report.
                try:
                    dev.get_feature_report(0x05, 41)
                except Exception:
                    pass
            elif len(devs) > 1 and not mac:
                try:  # its Bluetooth address, to see that a paired pad on its cable is one pad
                    addr = bytes(dev.get_feature_report(0x12, 64) or b"")[1:7]
                    if len(addr) == 6 and any(addr):
                        found[-1][0] = addr[::-1].hex()
                except Exception:
                    pass
            for _ in range(reads):
                try:
                    rep = dev.read(100, timeout_ms)
                except TypeError:  # very old hidapi: read(n) only
                    rep = dev.read(100)
                got = ds4_battery_from_report(rep)
                if got:
                    st.connection, st.battery, st.charging, st.full = got
                    break
            else:
                st.note = "no battery report"
        except Exception as e:
            st.note = f"read failed ({e.__class__.__name__})"
        finally:
            try:
                dev.close()
            except Exception:
                pass
    wired = {mac for mac, st in found if mac and st.connection == "USB"}
    return [st for mac, st in found if st.connection == "USB" or mac not in wired]


# ---- 8BitDo controllers, by system ---------------------------------------------------------
# Every 8BitDo pad goes on the tab of the system it is styled on (M30 = Sega, NEOGEO = SNK...);
# the modern Switch / PC pads (Pro, Ultimate, Lite, Micro, Zero) go on Nintendo and the
# Xbox-licensed ones on Other (there is no Xbox tab). A pad is recognised by the name it
# reports first, because 8BitDo reuses ids between models (2DC8:3106 is several of them), then by
# its USB / Bluetooth id. Ids: SDL (usb_ids.h, controller_list.h), Linux xpad.c, fwupd's ebitdo
# plugin, SDL_GameControllerDB and game-devices-udev. Models without ids here (Arcade Controller,
# PCE / TG16, Lite, FlipPad...) have none published: found by name only.
EIGHTBITDO_VID = 0x2DC8
EIGHTBITDO_OUI = "e417d8"  # Bluetooth addresses of 8BitDo pads start with this, in every mode
# The controllers an 8BitDo pad poses as in its other modes: (vendor, product) -> mode
EIGHTBITDO_POSES = {(0x045E, 0x028E): "X-input", (0x045E, 0x02E0): "X-input",
                    (0x057E, 0x2009): "Switch", (0x054C, 0x05C4): "macOS"}
# (tab, name, pattern in the reported name, product ids under 2DC8); the first pattern wins.
EIGHTBITDO_MODELS = [
    # styled on one system
    ("SNK", "NEOGEO", r"neo ?geo", (0x9025, 0x9026)),
    ("NEC", "PCE / TG16", r"pce|tg-?16|turbografx|pc engine", ()),
    ("Arcade", "N30 Arcade", r"\bn(es)?30 arcade", ()),
    ("Arcade", "F30 Arcade", r"\bfc?30 arcade|^joy$", (0x1002,)),
    ("Arcade", "Arcade Stick", r"arcade (stick|joystick)", (0x3207,)),
    ("Arcade", "Arcade Controller", r"arcade", ()),
    ("Sega", "M30", r"\bm30\b", (0x0651, 0x200A, 0x5001, 0x5006, 0x5101)),
    ("Sega", "S30 (Saturn mod kit)", r"\bs30\b|saturn", (0x6728,)),
    ("Sony", "P30 (PlayStation mod kit)", r"\bp30\b", (0x5107, 0x5108)),
    ("Nintendo", "SN30 Pro+", r"\bsn30 ?pro ?(\+|plus)", (0x6002, 0x6102)),
    ("Nintendo", "SN30 Pro", r"\bsn30 ?pro", (0x2100, 0x2101, 0x6001, 0x6101)),
    ("Nintendo", "SF30 Pro", r"\bsf30 ?pro", (0x6000, 0x6100)),
    ("Nintendo", "N30 Pro 2", r"\bn30 pro ?2", (0x2865, 0x9015)),
    ("Nintendo", "N30 Pro", r"\bn(es)?30 pro", (0x3820, 0x9001)),
    ("Nintendo", "F30 Pro", r"\bfc?30 pro", (0x3810, 0x9000)),
    ("Nintendo", "SN30", r"\bsn(es)?30", (0x2840, 0x2862, 0x3000, 0x5103, 0x9012, 0xAB20)),
    ("Nintendo", "SF30", r"\bsfc?30", (0x2830, 0x3001, 0xAB21)),
    ("Nintendo", "N30", r"\bn(es)?30", (0x02E0, 0x1003, 0x1080, 0x2820, 0x5104, 0xAB12)),
    ("Nintendo", "F30", r"\bfc?30", (0x2810, 0xAB11)),
    ("Nintendo", "Dogbone (NES mod kit)", r"dogbone", (0x5109,)),
    ("Nintendo", "N64 (mod kit)", r"\bn64\b", (0x2869, 0x3830, 0x9002)),
    ("Nintendo", "64", r"^64\b", (0x3019,)),
    ("Nintendo", "GameCube (mod kit)", r"\bngc\b|gamecube", (0x286A,)),
    ("Nintendo", "GC", r"^gc\b", ()),
    # Xbox-licensed
    ("Other", "Ultimate 3-mode for Xbox", r"ultimate 3-mode", (0x200F, 0x201B)),
    ("Other", "Ultimate 3E for Xbox", r"ultimate 3e", ()),
    ("Other", "Ultimate 3 for Xbox", r"ultimate 3(?!c)", (0x202F, 0x901B)),
    ("Other", "Ultimate Mini for Xbox", r"ultimate mini", (0x2019,)),
    ("Other", "Ultimate C for Xbox", r"ultimate c\b.*xbox", (0x2025,)),
    ("Other", "Ultimate 3C+ for Xbox", r"ultimate 3c ?(\+|plus).*xbox", ()),
    ("Other", "Ultimate for Xbox", r"ultimate\b.*xbox", (0x2002, 0x2003)),
    ("Other", "Pro 2 for Xbox", r"pro ?2\b.*xbox", (0x2000, 0x201E)),
    ("Other", "Lite SE for Xbox", r"lite se\b.*xbox", ()),
    # modern Switch / PC / phone pads
    ("Nintendo", "Ultimate 3C+", r"ultimate 3c ?(\+|plus)", (0x2067,)),
    ("Nintendo", "Ultimate 3C", r"ultimate 3c", ()),
    ("Nintendo", "Ultimate 2C", r"ultimate 2c", (0x301B, 0x301C, 0x301D, 0x310A)),
    ("Nintendo", "Ultimate 2", r"ultimate 2(?!\.)", (0x310B, 0x6011, 0x6012)),
    ("Nintendo", "Ultimate C", r"ultimate c\b", (0x3015, 0x3016, 0x3017)),
    ("Nintendo", "Ultimate Mobile", r"ultimate mobile", ()),
    ("Nintendo", "Ultimate", r"ultimate", (0x3011, 0x3012, 0x3013, 0x3109, 0x6007)),
    ("Nintendo", "Pro 3", r"\bpro ?3", (0x6009,)),
    ("Nintendo", "Pro 2", r"\bpro ?2", (0x3010, 0x6003, 0x6006, 0x6103)),
    ("Nintendo", "Lite SE", r"lite se", (0x5111,)),
    ("Nintendo", "Lite 2", r"lite ?2", (0x5112,)),
    ("Nintendo", "Lite", r"\blite\b", ()),
    ("Nintendo", "Micro", r"\bmicro\b", (0x9020,)),
    ("Nintendo", "Zero 2", r"zero ?2", (0x3230, 0x9018)),
    ("Nintendo", "Zero", r"\bzero\b", ()),
    ("Nintendo", "FlipPad", r"flip ?pad", ()),
    # one id shared by the Ultimate, the Pro 2 Wired and others in X-input mode
    ("Nintendo", "Ultimate / Pro 2 Wired", r"(?!)", (0x3106,)),
]
EIGHTBITDO_UNKNOWN = ("Other", "controller")  # an 8BitDo pad that is newer than this list
# ...or one whose address is 8BitDo's but whose mode hides the model: most are Nintendo-style
EIGHTBITDO_HIDDEN = ("Nintendo", "controller")
# ...or one in Switch mode over Bluetooth whose address isn't 8BitDo's: that, or a real Switch
# Pro Controller. Nothing tells them apart, and the battery is read the same way.
SWITCH_PAD = ("Nintendo", "Switch controller")
EIGHTBITDO_IDS = {(EIGHTBITDO_VID, pid): (tab, name)
                  for tab, name, _rx, pids in EIGHTBITDO_MODELS for pid in pids}
# The first pads (2013-2017) used other companies' vendor numbers: exact id pairs only.
EIGHTBITDO_IDS.update({
    (0x1235, 0xAB11): ("Nintendo", "F30"), (0x1235, 0xAB12): ("Nintendo", "N30"),
    (0x1235, 0xAB20): ("Nintendo", "SN30"), (0x1235, 0xAB21): ("Nintendo", "SF30"),
    (0x2810, 0x0009): ("Nintendo", "SF30"), (0x2820, 0x0009): ("Nintendo", "SN30"),
    (0x1002, 0x9000): ("Nintendo", "F30 Pro"), (0x2002, 0x9000): ("Nintendo", "N30 Pro"),
    (0x3820, 0x0009): ("Nintendo", "N30 Pro"), (0x05A0, 0x3232): ("Nintendo", "Zero"),
    (0x8000, 0x1002): ("Arcade", "F30 Arcade"), (0x1080, 0x0009): ("Arcade", "F30 Arcade")})
# 8BitDo things that aren't pads: retro receivers, USB adapters, and a pad in firmware-update mode.
EIGHTBITDO_NOT_PADS = {0x3100, 0x3101, 0x3102, 0x3103, 0x3104, 0x3105, 0x5750}

# Battery, read the way SDL's hidapi_8bitdo driver does: input report byte 14 = bit 7 charging +
# 7-bit percent (100 = charged). These are D-input / Bluetooth mode ids. How each says it has it:
#   "feature": feature report 0x06 answers (current firmware); input report 0x04 USB / 0x01 BT
#   "size":    input reports are 34 bytes (current firmware) rather than 12
#   "always":  every firmware has it
EIGHTBITDO_BATTERY = {
    0x6000: "feature", 0x6100: "feature",                     # SF30 Pro
    0x6001: "feature", 0x6101: "feature",                     # SN30 Pro
    0x6003: "feature", 0x6006: "feature", 0x6009: "feature",  # Pro 2, Pro 3
    0x6011: "size", 0x6012: "size",                           # Ultimate 2
    0x202F: "always", 0x2067: "always"}                       # Ultimate 3, Ultimate 3C+
EIGHTBITDO_BATTERY_MODELS = {EIGHTBITDO_IDS[EIGHTBITDO_VID, pid][1] for pid in EIGHTBITDO_BATTERY}
EIGHTBITDO_FEATURE = 0x06
EIGHTBITDO_USB_REPORT, EIGHTBITDO_BT_REPORT, EIGHTBITDO_PLAIN_REPORT = 0x04, 0x01, 0x03
EIGHTBITDO_BATTERY_BYTE = 14
EIGHTBITDO_FULL_REPORT = 34

# In Switch mode over Bluetooth a pad speaks the Switch Pro Controller's protocol, whose full
# (0x30, 0x31) and command-reply (0x21) reports hold the battery in byte 2: bits 5-7 = level 0-4,
# bit 4 = charging (Linux hid-nintendo, SDL_hidapi_switch.c). The only battery route found for pads
# such as the original SN30. By default the pad sends short 0x3F reports without it, so ask for its
# device info (command 0x02), whose reply has it. A pad that doesn't answer that, or leaves the
# level blank, is switched to full reports (command 0x03, what games do; the way that is known to
# work with an 8BitDo Lite 2 on Windows) for a moment and then put back.
SWITCH_BATTERY_REPORTS = {0x21, 0x30, 0x31}
SWITCH_BATTERY_BYTE = 2
SWITCH_NO_RUMBLE = bytes((0x00, 0x01, 0x40, 0x40)) * 2
# output report 0x01, packet number, rumble, command; 49 bytes over Bluetooth
def _switch_request(*command) -> bytes:
    return (bytes((0x01, 0x00)) + SWITCH_NO_RUMBLE + bytes(command)).ljust(49, b"\0")


SWITCH_INFO_REQUEST = _switch_request(0x02)
SWITCH_FULL_REPORTS = _switch_request(0x03, 0x30)
SWITCH_SHORT_REPORTS = _switch_request(0x03, 0x3F)
SWITCH_RECHECK_S = 60  # after a switch to full reports: not again for this long
_switch_last = {}  # device path -> (time, battery or None) of the last such switch


@dataclass
class EightBitDoStatus(ControllerStatus):
    title: str = "8BitDo controller"


def eightbitdo_battery_from_report(report, how="feature") -> tuple[int, bool, bool] | None:
    """(percent, charging, full) from one input report, report id first; `how` is the pad's
    EIGHTBITDO_BATTERY value. None for a report without battery data (old firmware, too short)."""
    data = bytes(report or b"")
    ids = {EIGHTBITDO_USB_REPORT, EIGHTBITDO_BT_REPORT}
    if how != "feature":
        ids.add(EIGHTBITDO_PLAIN_REPORT)
    need = EIGHTBITDO_FULL_REPORT if how == "size" else EIGHTBITDO_BATTERY_BYTE + 1
    if len(data) < need or data[0] not in ids:
        return None
    b = data[EIGHTBITDO_BATTERY_BYTE]
    charging, level = bool(b & 0x80), b & 0x7F
    if level > 100:  # not a battery value: treat the report as unreadable
        return None
    full = level == 100
    return level, charging and not full, full


def switch_battery_from_report(report) -> tuple[int, bool, bool] | None:
    """(percent in steps of 25, charging, full) from a Switch-protocol input report, report id
    first. None for a report without battery data."""
    data = bytes(report or b"")
    if len(data) <= SWITCH_BATTERY_BYTE or data[0] not in SWITCH_BATTERY_REPORTS:
        return None
    b = data[SWITCH_BATTERY_BYTE]
    level, plugged = b >> 5, bool(b & 0x10)
    if level > 4:
        return None
    full = plugged and level == 4
    return level * 25, plugged and not full, full


def eightbitdo_model(info) -> tuple[str, str] | None:
    """(tab, model name) of a HID device from hidapi's enumerate, None when it isn't an 8BitDo
    pad (another maker's, or an 8BitDo keyboard, mouse, adapter or receiver). SWITCH_PAD for one
    that may be."""
    vid, pid = info.get("vendor_id", 0), info.get("product_id", 0)
    prod = (info.get("product_string") or "").strip().lower()
    maker = (info.get("manufacturer_string") or "").lower()
    real = (info.get("real_name") or "").lower()
    by_mac = (info.get("mac") or "").startswith(EIGHTBITDO_OUI)
    if real and ("8bitdo" in real or by_mac):
        prod = real  # see _win_pad_identity: the reported name may be a stand-in
    ours = vid == EIGHTBITDO_VID or by_mac or "8bitdo" in prod or "8bitdo" in maker
    if ours:
        if re.search(r"keyboard|mouse|numpad|speaker|remote|\bdock\b|adapter|retro receiver",
                     prod):
            return None
        # "Controller (8BitDo Pro 2)", "8Bitdo SF30 Pro   8BitDo SN30 Pro+": the last name counts
        name = re.sub(r"[\s()_]+", " ", prod.split("8bitdo")[-1]).strip()
        for tab, model, rx, _pids in EIGHTBITDO_MODELS:
            if re.search(rx, name):
                return tab, model
    known = EIGHTBITDO_IDS.get((vid, pid))
    if known:
        return known
    if not ours and (vid, pid) == (0x057E, 0x2009) and info.get("bus_type") == 2:
        return SWITCH_PAD
    if not ours or (vid == EIGHTBITDO_VID and pid in EIGHTBITDO_NOT_PADS) or re.search(
            r"rece?ie?ver", prod):
        return None
    if info.get("usage_page") and not _is_gamepad(info):
        return None  # a keyboard, mouse or vendor interface
    return EIGHTBITDO_HIDDEN if (vid, pid) in EIGHTBITDO_POSES else EIGHTBITDO_UNKNOWN


def _eightbitdo_read_battery(hid, info, st, how, reads, timeout_ms):
    """Fill in the battery of `st`, or its note when it can't be read."""
    try:
        dev = hid.device()
        dev.open_path(info["path"])
    except Exception:
        st.note = "in use by another program"
        return
    try:
        if how == "feature":
            feat = None
            for attempt in range(5):  # the first tries can fail, as SDL allows for
                try:
                    feat = dev.get_feature_report(EIGHTBITDO_FEATURE, 64)
                except Exception:
                    pass
                if feat:
                    break
                time.sleep(0.01)
            if not feat:
                st.note = "needs newer controller firmware"
                return
        st.note = "no battery report"
        for _ in range(reads):
            try:
                rep = dev.read(64, timeout_ms)
            except TypeError:  # very old hidapi: read(n) only
                rep = dev.read(64)
            got = eightbitdo_battery_from_report(rep, how)
            if got:
                st.battery, st.charging, st.full = got
                st.note = ""
                if not st.connection and how == "feature":
                    st.connection = "USB" if rep[0] == EIGHTBITDO_USB_REPORT else "Bluetooth"
                return
            if how == "size" and rep and len(rep) < EIGHTBITDO_FULL_REPORT:
                st.note = "needs newer controller firmware"
    except Exception as e:
        st.note = f"read failed ({e.__class__.__name__})"
    finally:
        try:
            dev.close()
        except Exception:
            pass


def _switch_send(dev, request) -> bool:
    """Send a request; False when the computer refuses it."""
    if dev.write(request) >= 0:
        return True
    # Windows wants exactly the length the pad declares, which a copy of the Switch pad may set
    # lower than 49: hidapi fills a short packet up to it
    return dev.write(request.rstrip(b"\0")) >= 0


def _switch_wait_battery(dev, timeout_ms, max_reads=60):
    """The first battery level that arrives within timeout_ms, or None. A blank one (0, not
    charging: also what a pad that doesn't fill it in sends) only if no other comes."""
    end, blank = time.monotonic() + timeout_ms / 1000, None
    for _ in range(max_reads):  # short reports can come in between while buttons are used
        left = int((end - time.monotonic()) * 1000)
        rep = dev.read(64, left) if left > 0 else None
        if not rep:
            break
        got = switch_battery_from_report(rep)
        if got and (got[0] or got[1]):
            return got
        blank = blank or got
    return blank


def _switch_read_battery(hid, info, st, timeout_ms):
    """Fill in the battery of `st`, a pad in Switch mode over Bluetooth, or its note. Takes at
    most about 5 * timeout_ms."""
    try:
        dev = hid.device()
        dev.open_path(info["path"])
    except Exception:
        st.note = "in use by another program"
        return
    got, switched, streaming = None, False, False
    known = lambda: bool(got and (got[0] or got[1]))
    try:
        # first only listen: a game may have full reports on already
        for request in (None, SWITCH_INFO_REQUEST, SWITCH_INFO_REQUEST):
            if request:
                _switch_send(dev, request)
            got = _switch_wait_battery(dev, timeout_ms)
            if got:
                streaming = request is None
                break
        if not known() and not streaming:  # never touch the mode of a pad that a game is using
            when, last = _switch_last.get(info["path"], (None, None))
            if when is not None and time.monotonic() - when < SWITCH_RECHECK_S:
                got = last or got
            else:
                for _ in range(2):
                    switched = _switch_send(dev, SWITCH_FULL_REPORTS) or switched
                    got = _switch_wait_battery(dev, timeout_ms) or got
                    if known():
                        break
                _switch_last[info["path"]] = time.monotonic(), got
        if known():
            st.battery, st.charging, st.full = got
            st.approx = True
        elif got:
            st.note = "battery empty or not reported"
        else:
            st.note = "no battery report"
    except Exception as e:
        st.note = f"read failed ({e.__class__.__name__})"
    finally:
        try:
            if switched:
                _switch_send(dev, SWITCH_SHORT_REPORTS)
        except Exception:
            pass
        try:
            dev.close()
        except Exception:
            pass


XINPUT_LEVELS = ("empty", "low", "medium", "full")


def _windows_battery(info, infos, st, mode):
    """Fill in the battery of `st`, a Bluetooth pad that couldn't be asked directly, from what
    Windows knows about it."""
    percent = _win_battery(info["path"])
    if percent is not None:
        st.battery, st.note = percent, ""
        return
    if mode != "X-input":
        return
    # Windows doesn't say which X-input controller is which pad: only sure when there is one
    pads = _xinput_batteries()
    if len(pads) == 1 and pads[0][0] in (2, 3) and pads[0][1] < 4:  # 2, 3 = runs on batteries
        others = [d for d in _one_per_pad([d for d in infos if _is_gamepad(d)])
                  if d["path"] != info["path"] and d.get("vendor_id") == 0x045E]
        if not others:
            st.level, st.note = XINPUT_LEVELS[pads[0][1]], ""


def eightbitdo_statuses(hid, tab=None, infos=None, reads: int = 6,
                        timeout_ms: int = 250) -> list[EightBitDoStatus]:
    """Every connected 8BitDo pad made for `tab`'s systems (None = any), with its battery where
    the pad reports it. `hid` is the hidapi module (or a stand-in in the tests). Run it off the
    UI thread."""
    infos = _pad_infos(hid) if infos is None else infos
    out = []
    for info in _one_per_pad([d for d in infos if eightbitdo_model(d)]):
        model_tab, name = eightbitdo_model(info)
        if tab not in (None, model_tab):
            continue
        ids = info.get("vendor_id"), info.get("product_id")
        bus = info.get("bus_type")  # hidapi >= 0.14: 1 = USB, 2 = Bluetooth
        st = EightBitDoStatus(connected=True, name=name,
                              title=name if (model_tab, name) == SWITCH_PAD else f"8BitDo {name}",
                              connection={1: "USB", 2: "Bluetooth"}.get(bus, ""))
        how = EIGHTBITDO_BATTERY.get(ids[1]) if ids[0] == EIGHTBITDO_VID else None
        mode = EIGHTBITDO_POSES.get(ids)
        if how:
            _eightbitdo_read_battery(hid, info, st, how, reads, timeout_ms)
        elif mode == "Switch" and bus != 1:
            _switch_read_battery(hid, info, st, timeout_ms)
        elif name in ("SN30", "SF30") and bus == 2:
            st.note = "battery only in Switch mode (Start + Y)"
        elif mode:
            st.note = f"no battery info in {mode} mode"
        elif name in EIGHTBITDO_BATTERY_MODELS:
            st.note = "no battery info in this mode"
        else:
            st.note = "battery not reported"
        if st.battery is None and bus == 2:
            _windows_battery(info, infos, st, mode)
        out.append(st)
    return out


# Controller status on the maker tabs: tab -> what it looks for. The All tab shows every
# controller, since a tab without games can't be opened.
PAD_TABS = {t: "PS4 / 8BitDo controllers" if t in (TAB_ALL, TAB_PS5_TOOLS)
            else "8BitDo controllers"
            for t in TABS if t in {TAB_ALL, TAB_PS5_TOOLS} | {m[0] for m in EIGHTBITDO_MODELS}}
PAD_REFRESH_MS = DS4_REFRESH_MS


def controller_statuses(tab=TAB_ALL, hid=None, reads: int = 6,
                        timeout_ms: int = 250) -> list[ControllerStatus]:
    """Every connected controller to show on a maker tab, one status each; identical ones are
    numbered ("PS4 controller #1", "#2"). Empty when there is none."""
    hid = hid if hid is not None else _hid()
    if hid is None:
        return [ControllerStatus(title=PAD_TABS[tab],
                                 note="controller support (hidapi) not available")]
    infos, out = _pad_infos(hid), []
    if tab in (TAB_ALL, TAB_PS5_TOOLS):
        out += ds4_statuses(hid, infos, reads, timeout_ms)
    out += eightbitdo_statuses(hid, None if tab == TAB_ALL else tab, infos, reads, timeout_ms)
    out.sort(key=lambda st: st.title)
    same, nth = Counter(st.title for st in out), Counter()
    for st in out:
        title = st.title
        if same[title] > 1:
            nth[title] += 1
            st.title = f"{title} #{nth[title]}"
    return out


def _battery_trace(hid, info) -> str:
    """What a Bluetooth pad and Windows answer when asked for the battery, for controller_report.
    Report types, lengths and first bytes only: nothing in them identifies the pad."""
    out = [f"Windows level {_win_battery(info['path'])}",
           f"X-input (type, level) {_xinput_batteries()}"]
    dev = None
    try:
        dev = hid.device()
        dev.open_path(info["path"])

        def heard(label):
            seen, end = {}, time.monotonic() + 0.4
            while len(seen) < 6 and (left := int((end - time.monotonic()) * 1000)) > 0:
                rep = bytes(dev.read(64, left) or b"")
                if not rep:
                    break
                seen.setdefault((rep[0], len(rep)), rep[1:3].hex())
            out.append(f"{label}: " + (", ".join(
                f"report {rid:02X} ({n} bytes) {head}" for (rid, n), head in seen.items())
                or "nothing"))
            return {rid for rid, _n in seen}

        streaming = heard("listening") & SWITCH_BATTERY_REPORTS  # a game is using the pad
        if (info.get("vendor_id"), info.get("product_id")) == (0x057E, 0x2009) and not streaming:
            ask = lambda request: "sent" if _switch_send(dev, request) else "not sent"
            heard(f"device info ({ask(SWITCH_INFO_REQUEST)})")
            try:
                heard(f"full reports ({ask(SWITCH_FULL_REPORTS)})")
            finally:
                _switch_send(dev, SWITCH_SHORT_REPORTS)
        try:
            described = b"\x05\x06\x09\x20" in bytes(dev.get_report_descriptor())
            out.append(f"declares a battery: {'yes' if described else 'no'}")
        except Exception:
            pass
    except Exception as e:
        out.append(f"failed ({e.__class__.__name__}: {e})")
    finally:
        try:
            dev.close()
        except Exception:
            pass
    return "; ".join(out)


def controller_report(hid=None) -> str:
    """What this computer says about each connected game pad, to report one that isn't
    recognised. No serial number or full Bluetooth address: only the maker part of it."""
    hid = hid if hid is not None else _hid()
    if hid is None:
        return "Controller support (hidapi) not available"
    lines = []
    for d in _pad_infos(hid):
        model = eightbitdo_model(d)
        if not (model or _is_gamepad(d)):
            continue
        what = (model[1] if model == SWITCH_PAD else f"8BitDo {model[1]}" if model else
                DS4_PRODUCTS.get(d.get("product_id")) if d.get("vendor_id") == SONY_VID else None)
        bus = {1: "USB", 2: "Bluetooth"}.get(d.get("bus_type"), "unknown connection")
        lines.append(f"{d.get('vendor_id', 0):04X}:{d.get('product_id', 0):04X}, {bus}, "
                     f"usage {d.get('usage_page', 0)}/{d.get('usage', 0)}, "
                     f"name \"{d.get('product_string') or ''}\", "
                     f"maker \"{d.get('manufacturer_string') or ''}\", "
                     f"own name \"{d['real_name']}\", address {d['mac'][:6] or 'unknown'}, "
                     f"recognised as: {what or 'nothing'}")
        if d.get("bus_type") == 2:
            lines.append("    battery check: " + _battery_trace(hid, d))
    return "\n".join(lines) or "No game controller found"


def run_selftest_covers() -> int:
    """`<exe> --selftest-covers`: Pillow is bundled and can read, shrink and show a cover
    (used by the build check). Exit 0 when it works."""
    try:
        import io
        Image = _pil()
        if Image is None:
            print("covers: Pillow missing")
            return 1
        jpg = io.BytesIO()
        Image.new("RGB", (900, 1200), (40, 90, 200)).save(jpg, "JPEG")
        data, ext = normalize_cover(jpg.getvalue())
        if not data or ext != ".png":
            print(f"covers: normalize failed ({ext})")
            return 1
        cache = CoverCache(Path(tempfile.mkdtemp()))
        p, why = cache.store("selftest", jpg.getvalue(), "selftest")
        from PIL import ImageTk
        root = tk.Tk()
        root.withdraw()
        im = Image.open(p)
        im.thumbnail((226, 296))
        photo = ImageTk.PhotoImage(im, master=root)
        size = (photo.width(), photo.height())
        root.destroy()
        _aes()  # Switch icons: pycryptodome must be bundled too
        nca_header_signature_ok(bytes(0x400))  # NCA check: pycryptodome's RSA-PSS too
        if _hid() is None:  # PS4 controller status: hidapi must be bundled
            print("covers: hidapi (hid) missing")
            return 1
        controller_statuses(reads=1, timeout_ms=50)  # no controller on the build machine: must not raise
        controller_report()
        print(f"covers ok {size[0]}x{size[1]}")
        return 0 if size == (222, 296) else 1
    except Exception as e:
        print(f"covers: {e.__class__.__name__}: {e}")
        return 1


def load_config() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return {}


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
FONT = BASE_FONT = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"

# ---- themes -------------------------------------------------------------------
# A theme is one entry here: colours (and optionally fonts) for every part of the window.
# The app uses Arcade Neon only (no theme picker); a theme added later only needs the
# colours it changes, the rest come from the default.
# "stripe" is the thin colour bar under the title; "fonts" are tried in order.
THEME_DEFAULT = "Arcade Neon"
THEMES = {
    "Arcade Neon": {
        "about": "Inspired by arcade cabinets: a near-black cabinet with neon magenta "
                 "and cyan marquee lights.",
        "bg": "#0a0a14", "panel": "#14142a", "text": "#f2f0ff", "muted": "#a19fc8",
        "border": "#2c2a55", "accent": "#c21b8c", "accent_dk": "#a01574", "accent_fg": "#ffffff",
        "accent_off": "#4a1d44", "button": "#26244a", "button_hi": "#34315f",
        "button_off": "#1b1a36", "text_off": "#58568a", "field": "#0f0f20",
        "select": "#0d5d70", "select_fg": "#ffffff", "heading": "#1e1d3c", "heading_hi": "#2c2a55",
        "tab": "#1b1a36", "tab_off": "#101022", "odd": "#1a1934", "cover_bg": "#0f0f20",
        "trough": "#1e1d3c", "warn": "#ffd23f", "bad": "#ff5c7a", "good": "#3ff0b0",
        "stripe": ["#ff2fb3", "#2fe6ff", "#ffd23f", "#2fe6ff", "#ff2fb3"],
        "fonts": ["Verdana", "Segoe UI", "DejaVu Sans", "Helvetica"],
        "title_fonts": ["Impact", "Arial Black", "DejaVu Sans"],
    },
}


def theme_colors(name: str) -> dict:
    """Full colour set of a theme: the default's values for anything it leaves out."""
    t = dict(THEMES[THEME_DEFAULT])
    t.update(THEMES.get(name, {}))
    return t


def pick_font(candidates, available, default: str = None) -> str:
    """First installed font of a theme's list (case-insensitive), else the app's default."""
    have = {f.lower(): f for f in available}
    for c in candidates or ():
        if c.lower() in have:
            return have[c.lower()]
    return default or FONT


_default = theme_colors(THEME_DEFAULT)
BG, PANEL, ACCENT, ACCENT_DK = (_default[k] for k in ("bg", "panel", "accent", "accent_dk"))
TEXT, MUTED, BORDER = _default["text"], _default["muted"], _default["border"]

APP_ICON_PNG = (  # 64x64 PNG, base64; regenerate with tools/make_icon.py
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAJb0lEQVR42uWbaYxkVRXHf+fe96r3qqK7h54eBlmc"
    "AOoMw2YENTJCQKMkoqElMGSYSYiiH1BwgsaEzS2iCCqBgLiA4CAMYEj8IEZlEiAiYsBhTViku2ehl+mlqrqnu+q9"
    "e/zwXnXX9Fbd9Ex1TXOS96HTr+6753/P/9xz7j1HWKAomB1gNgD/AaEK5HTQHcAGcAIaTfMgioI8CR6HiTwJns5z"
    "cWQeyluBsPh3L00nKGadwjEhJB1glkjR4rcFch50GsKXW8m9NtvcFwRAjKAIuE5SR9TBZgeXKqyvR3xLldh/bO8O"
    "yKGhQV4S3ENZwt+uYaRXI4xUZqGFzKZ88Qd7SW2xcFMDcvQYMCbgjIQiRqvJ7FVVxDlbp1ALjKA9Afq9VWTuBLgB"
    "zE0RTnMDUFT+ZUi0krqnEdk0gpIXCTDWEOYFRkXntqyKi2CBOsXWKC50vqrXhJDFPdpPzea19OVmAkGmKr8dzCng"
    "NZF6PI18ph8XiPEMrmAcWWxDG/4Zp+Kv/Qi2tWVyCFki20dxA4MUXnmV/PMvEGb2YGhETUJxQdCC8YfRZwyJzx5J"
    "3+hcdEDBAnSRvH+MtHaTHN9lW7QbX3c1tOrw9T/Q4H+dWq0SdO/SzI9+qrvT7dqNp7tti3aRzI9GujxequM0Cyh6"
    "zE7Sm1rhvkFcAev7Lhwise40mrfdh7/2Q7H7ddFTTWJM9ADBm28zcNkWxv/1FMY2o2Gh0Irx+3BXfYDM7aW7g5R4"
    "fN4hlfLh9QSsyBuLupzx157Min/8BbOiBQoF8LzIS1SjqEIQgO+jmRx9511A/rlnEJN0ngsJ0Vye4MRjGe2Jldfi"
    "Fm4F1IMtRyBt4yIOCkYammh55MFI+XjgqlWeeNP2fQhCJNlIy6PbMEe0AXlTEHFpTNLD/1rsAywlMUyoIIpuGgMV"
    "a8W5LE3XfAvvxDWTK3+4iGehEGBXryJ53XdxLocYa0ZRBTYq+EQUEFEwAq6L5BqLvIaI5zRU01AvbW+8iF3ZFpmW"
    "MRxWopGjd8MZej64nnCgH8RXX1UCOG01wy88DNbsiK1AkFMaEc8ZE8KIJM44Hdu+srzyzkX0mPN5DzFDGJYfN3Rz"
    "08E5TDpF4pNnoYwixoQNCAKnAXSAmA2T28GxFhARVRz++rWR8uW8vTERPeZ87MSKzFusLT+uNeWtQBV//bqJEM9E"
    "YfNxxNmsV0xpBZpK3ZtpaZ7b4TkHxpB/+lkKb76OmBpwOj3O1BBpSFLX8YVoQuWcaPzO2BN/J9y7C5HEdPBEUB3H"
    "O+Z4aj79qbnHFYl0KYmdBG0qptHe1LhqKofKAZC7/S6yD9+HwTJz4iUoSuvvtlG/+ZLItK0tC0D2+h+y/7knmViz"
    "A80Oh6Px/AsjAJwrP+YMMSQchBxfGhsxnofxmmfguoIY0HGGrt5KzXlnY1e1T4A357ipFMZLIDYdgTaVHuEAkmxa"
    "fPy0+KTcTTq6mZxfoQCaIBzaw9CV10w4p0PuBCsGwLw8eoDxWhj980OM3vtg5MDC6sgmK7e5uxBjGhm6eivh7j0R"
    "Baogn6ggAApSs3AqLBsAqpQKlY9vS6mwa+mpsAQAFKmwl6ErroqpoO8jACao0MzoE48ycs/vo1A5CN9HAMT7vDGN"
    "DG+9lrCzO4rrl4AKSweAxlTI9DL01W9OUkGXJQCzJCsTVHhsggpa4V2hMgBYDzSYBYQDqSC+t4wAMAYlR+LMj1L3"
    "pQtxOhSBUY4KqssEgOKZsxHSd/4Mm2pHdSw6hJuNCnfdG4FQCJYLBQyayWHajiR92y2oGwFjZ6fCtd/G9fQiySYU"
    "tzx8gPgeqFK/5VLqP38xLtg3OxWyvQx9fWscIh/66VXO48TcTt91K+PrnkIzGTDegVFgGGAkzf7H/oT4tRgaD3mu"
    "UOFkKMSuXkX6tltwLjczFVRBPLSQpxI3rpUFwFoIAuo3X0L9BbNQoQhCha6bKx8JGjNBBZteBTo+fVdY1qFwnP7a"
    "o8pQYVnnAvOlwrJOhopU+NXP8VqOnjlAWvYAOIdtX0nqF7fOHiAtWwBKqbDxIhq+eNmSUGHp77xjS0jdecuSUKE6"
    "AFDFrmxbEipUR9XDElJh8QDYedQHWLtgKiB5SCQWP+6hToY0k8UFAQR9TLvGDuI63oHB+QEQhhNU6L+sAyE787uB"
    "4FB0ePigAiDTsrdyEwYarrgc/+OnIqZu+qmuEXB5bNuq+Y1po0qS+o0X0Rpsww32g/jTT4iMoG4Mf81JB8xlzkx0"
    "hqMaAO/0iYJTcqWfcYNDcx9NxR+tOf8cas4/56CnzfWXX7Kw38xqoooODh2guUFyEJfI7Jh8s9MhUdU1hsLOV6OB"
    "y6EbOlBXfoIL4atIfFGiixtXBEQo7Hw5Ul0VBULohLhEZsMEcfW/OTQU56xSr/l/Py+utw+zojU6tJhtb7bm0Gwm"
    "3iIdXFzd5rI5xp9+FqEOdc6Ooij6AsB2UBNfR8hRZN8I0dfqFBWvxoXZPYz85oEIxbAyB5QH+/AFEfY/8DBB31uI"
    "rXO1qoyhnWNkdgJ0gCstlXXAH2pBNAzVmEayN/8kuraKy08PK+U9D9fXT+am72NMPaqhq0fEIH88AcYVvNJa4TAq"
    "Z3K/HkIHEqoGEs4N97OvYyOaycXlp4WKntm/J7MvBGAtOp5n4OJNBD3dKLXqOTUZdBTMHQpy49Q9u1hH30nyyri+"
    "Pr/LtmgXoj1nnq2Ft98pKcwPVQuF6nqCYHJ6u/dq3zmf0y7Q3bZFu0nm95PWTpLfKdV1OoDxP7pJPraftHaRzEcD"
    "WN3dslqzt/5Sw97eqm2YCPcNaPaOu3VP+/HahZlomBiJFvRvCibWUWYMfoqdYu/SVgdjT6SQT+zDFTCeJ25cHCN4"
    "rceQOOtj+OvWRmX0S947FrfMvPQK+X8+R9DzFoZ61NYqYRA0Y/ws7sU8nHs0mcEbQUr7hqbNvthY1MOKRkfh/hRc"
    "OIwSiARijNFw3CijVPweu3zwgFCH2Fqnzjmr6qURMuhfB3CXfpjsvmJlPLOGv1NAAHiX9DcMel0D0jKKMiaCGBNU"
    "XeOEKuqcrVGVBoQRdDhEb24n8+NiVCDzaZsrpUPRXLpoPqqG8CvAlxVOaogreLVq1j7SbH90m/imgUdG4O7jGH5H"
    "J4vB5984OdUxFhuMFLw+UicDp4RwbAjJpYbBICjkLHRa9MVBMjtPgPGpc1+kmzn8mqdvmGd8LgsFYjuYjuppGz5A"
    "toN2TLbQz0v+D04Rg8khU7ZxAAAAAElFTkSuQmCC"
)

COLUMNS = {  # id: (heading, width, stretch, anchor)
    "name": ("File", 300, True, "w"),
    "system": ("System", 150, False, "w"),
    "region": ("Region", 90, False, "w"),
    "size": ("Size", 80, False, "e"),
    "dest": ("Output", 260, True, "w"),
    "status": ("Status", 230, False, "w"),
}


def side_filter(iid):
    """The list filter for a systems-sidebar entry: None for "All", "@Maker" for a maker,
    else the system name."""
    if iid == "__all__":
        return None
    return "@" + iid[3:] if iid.startswith("mk:") else iid[4:]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} {APP_VERSION}")
        try:  # window / taskbar icon (the .exe file icon comes from assets/icon.ico)
            self._icon = tk.PhotoImage(data="".join(APP_ICON_PNG))
            self.iconphoto(True, self._icon)
        except Exception:
            pass
        self.geometry("1440x860")
        self.minsize(1000, 600)
        self.cfg = load_config()
        self.q = queue.Queue()
        self.roms, self.by_uid = [], {}
        self.busy = False
        self.cancel = threading.Event()  # set by the Stop button
        self.system_filter = None
        self.tab = self.cfg.get("tab", TAB_ALL)  # maker tab the user last picked
        if self.tab == "PS5":  # v0.6's PS5 tab is now part of Sony
            self.tab = self.cfg["tab"] = TAB_PS5_TOOLS
        if self.tab not in TABS:
            self.tab = TAB_ALL
        self.sort_col, self.sort_rev = "name", False
        self._search_job = None
        self._last_mode = "move"
        self._card_key, self._card_cache = None, None
        self.covers = CoverCache()
        self._cover_gen, self._cover_job, self._cover_img = 0, None, None
        self._setup_style()
        self._build_ui()
        self._restyle_widgets()
        self._on_profile_change(initial=True)
        self._on_extract()
        self._on_inplace(initial=True)
        self._refresh_undo_button()
        self.after(80, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---- styling ----------------------------------------------------------
    def _setup_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        try:  # crisp text on Windows high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.theme = self.cfg.get("theme", THEME_DEFAULT)
        if self.theme not in THEMES:
            self.theme = THEME_DEFAULT
        self._apply_style(self.theme)

    def _apply_style(self, name):
        """Restyle every widget for a theme. Safe to call again at any time (live switch)."""
        global BG, PANEL, ACCENT, ACCENT_DK, TEXT, MUTED, BORDER, FONT
        t = theme_colors(name)
        try:
            from tkinter import font as tkfont
            families = tkfont.families(self)
        except Exception:
            families = ()
        FONT = pick_font(t["fonts"], families, BASE_FONT)
        title_font = pick_font(t["title_fonts"], families, FONT)
        BG, PANEL, ACCENT, ACCENT_DK = t["bg"], t["panel"], t["accent"], t["accent_dk"]
        TEXT, MUTED, BORDER = t["text"], t["muted"], t["border"]
        self.colors = t
        self.configure(bg=BG)
        s = ttk.Style(self)
        s.configure(".", background=BG, foreground=TEXT, font=(FONT, 10), bordercolor=BORDER,
                    lightcolor=t["panel"], darkcolor=t["border"], troughcolor=t["trough"],
                    selectbackground=t["select"], selectforeground=t["select_fg"],
                    fieldbackground=t["field"], insertcolor=TEXT, arrowcolor=TEXT)
        s.map(".", foreground=[("disabled", t["text_off"])])
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Card.TLabel", background=PANEL, foreground=TEXT)
        s.configure("Title.TLabel", background=BG, foreground=TEXT, font=(title_font, 20, "bold"))
        s.configure("Muted.TLabel", background=BG, foreground=MUTED)
        s.configure("CardMuted.TLabel", background=PANEL, foreground=MUTED)
        s.configure("CardLink.TLabel", background=PANEL, foreground=ACCENT,
                    font=(FONT, 10, "underline"))
        s.configure("Link.TLabel", background=BG, foreground=ACCENT, font=(FONT, 10, "underline"))
        s.configure("Section.TLabel", background=PANEL, foreground=TEXT,
                    font=(title_font, 10, "bold"))
        for w in ("Checkbutton", "Radiobutton"):
            s.configure(f"T{w}", background=BG, foreground=TEXT,
                        indicatorbackground=t["field"], indicatorforeground=TEXT)
            s.configure(f"Card.T{w}", background=PANEL, foreground=TEXT,
                        indicatorbackground=t["field"], indicatorforeground=TEXT)
            for st in (f"T{w}", f"Card.T{w}"):
                s.map(st, background=[("active", PANEL if st.startswith("Card") else BG)],
                      indicatorbackground=[("disabled", t["button_off"]),
                                           ("pressed", t["button_hi"])],
                      foreground=[("disabled", t["text_off"])])
        s.configure("TEntry", padding=6, fieldbackground=t["field"], foreground=TEXT,
                    insertcolor=TEXT)
        s.map("TEntry", fieldbackground=[("disabled", t["button_off"])],
              foreground=[("disabled", t["text_off"])])
        s.configure("TCombobox", padding=5, fieldbackground=t["field"], foreground=TEXT,
                    background=t["button"], arrowcolor=TEXT)
        s.map("TCombobox", fieldbackground=[("readonly", t["field"]), ("disabled", t["button_off"])],
              foreground=[("readonly", TEXT), ("disabled", t["text_off"])],
              selectbackground=[("readonly", t["field"])], selectforeground=[("readonly", TEXT)],
              background=[("active", t["button_hi"])])
        s.configure("TButton", padding=(14, 7), background=t["button"], foreground=TEXT,
                    borderwidth=0, focusthickness=0, font=(FONT, 10))
        s.map("TButton", background=[("active", t["button_hi"]), ("disabled", t["button_off"])],
              foreground=[("disabled", t["text_off"])])
        s.configure("TMenubutton", background=t["button"], foreground=TEXT, arrowcolor=TEXT)
        s.map("TMenubutton", background=[("active", t["button_hi"])])
        s.configure("Accent.TButton", background=ACCENT, foreground=t["accent_fg"],
                    padding=(20, 8), font=(FONT, 10, "bold"))
        s.map("Accent.TButton", background=[("active", ACCENT_DK), ("disabled", t["accent_off"])],
              foreground=[("disabled", t["accent_fg"])])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                    foreground=TEXT, rowheight=28, borderwidth=0, font=(FONT, 10))
        s.map("Treeview", background=[("selected", t["select"])],
              foreground=[("selected", t["select_fg"])])
        s.configure("Treeview.Heading", background=t["heading"], foreground=TEXT,
                    relief="flat", padding=(8, 6), font=(FONT, 10, "bold"))
        s.map("Treeview.Heading", background=[("active", t["heading_hi"])])
        s.configure("Side.Treeview", rowheight=32)
        s.configure("Tabs.TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
        s.configure("Tabs.TNotebook.Tab", padding=(12, 6), font=(FONT, 10),
                    background=t["tab"], foreground=TEXT, borderwidth=0)
        s.map("Tabs.TNotebook.Tab",
              background=[("selected", PANEL), ("disabled", t["tab_off"]), ("active", t["button_hi"])],
              foreground=[("disabled", t["text_off"])],
              font=[("selected", (FONT, 10, "bold"))])
        s.configure("TabBody.TFrame", background=PANEL)
        s.configure("Horizontal.TProgressbar", troughcolor=t["trough"],
                    background=ACCENT, borderwidth=0, thickness=8)
        for o in ("Vertical", "Horizontal"):
            s.configure(f"{o}.TScrollbar", background=t["button"], troughcolor=t["trough"],
                        arrowcolor=TEXT, bordercolor=t["border"])
            s.map(f"{o}.TScrollbar", background=[("active", t["button_hi"])])
        s.configure("TPanedwindow", background=BG)
        s.configure("Sash", sashthickness=6, gripcount=0, background=BG)
        # classic Tk widgets (menus, list boxes, text) made from now on
        for pat, val in (("*Menu.background", PANEL), ("*Menu.foreground", TEXT),
                         ("*Menu.activeBackground", t["select"]),
                         ("*Menu.activeForeground", t["select_fg"]),
                         ("*Menu.selectColor", TEXT),
                         ("*Listbox.background", t["field"]), ("*Listbox.foreground", TEXT),
                         ("*Listbox.selectBackground", t["select"]),
                         ("*Listbox.selectForeground", t["select_fg"]),
                         ("*Text.background", t["field"]), ("*Text.foreground", TEXT),
                         ("*Text.insertBackground", TEXT),
                         ("*TCombobox*Listbox.background", t["field"]),
                         ("*TCombobox*Listbox.foreground", TEXT),
                         ("*TCombobox*Listbox.selectBackground", t["select"]),
                         ("*TCombobox*Listbox.selectForeground", t["select_fg"])):
            self.option_add(pat, val)
        if getattr(self, "tree", None) is not None:
            self._restyle_widgets()

    def _restyle_widgets(self):
        """Colours that live on widgets rather than in ttk styles."""
        t = self.colors
        self.tree.tag_configure("odd", background=t["odd"])
        self.tree.tag_configure("dup", foreground=t["warn"])
        self.tree.tag_configure("unknown", foreground=t["bad"])
        self.tree.tag_configure("done", foreground=t["good"])
        self.cover_box.configure(bg=t["cover_bg"], highlightbackground=BORDER)
        self.cover_label.configure(bg=t["cover_bg"], fg=MUTED, font=(FONT, 10))
        for m in (self.menu, self.region_menu, self.type_menu):
            m.configure(background=PANEL, foreground=TEXT, activebackground=t["select"],
                        activeforeground=t["select_fg"], selectcolor=TEXT)
        self._draw_stripe()

    def _draw_stripe(self, _e=None):
        c = self.stripe
        c.delete("all")
        cols = self.colors["stripe"] or []
        c.configure(bg=BG, height=4 if cols else 0)
        if not cols:
            return
        w = max(c.winfo_width(), 1)
        for i, col in enumerate(cols):  # equal segments with rounded-looking gaps
            x0, x1 = w * i / len(cols), w * (i + 1) / len(cols) - 3
            c.create_rectangle(x0, 0, x1, 4, fill=col, outline="")

    def set_theme(self, name):
        if name not in THEMES:
            return
        self.theme = name
        self.cfg["theme"] = name
        self._apply_style(name)

    # ---- layout -----------------------------------------------------------
    def _build_ui(self):
        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)

        head = ttk.Frame(outer)
        head.pack(fill="x")
        ttk.Label(head, text="ROM Organizer", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="One App 4 All",
                  style="Muted.TLabel").pack(side="left", padx=14, pady=(8, 0))
        self.covers_online_var = tk.BooleanVar(value=self.cfg.get("covers_online", False))
        self._build_settings_menu(head)
        self.stripe = tk.Canvas(outer, height=4, highlightthickness=0, bg=BG)
        self.stripe.pack(fill="x", pady=(8, 0))
        self.stripe.bind("<Configure>", self._draw_stripe)

        # folders card
        card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        card.pack(fill="x", pady=(14, 10))
        card.columnconfigure(1, weight=1)
        self.src_var = tk.StringVar(value=self.cfg.get("source", ""))
        self.dst_var = tk.StringVar(value=self.cfg.get("dest", ""))
        self.recursive_var = tk.BooleanVar(value=self.cfg.get("recursive", True))
        self.deep_var = tk.BooleanVar(value=self.cfg.get("deep", True))
        self.inplace_var = tk.BooleanVar(value=self.cfg.get("inplace", False))
        self.extract_var = tk.BooleanVar(value=self.cfg.get("extract", False))
        self.delarch_var = tk.BooleanVar(value=self.cfg.get("delarch", False))
        self.profile_var = tk.StringVar(value=self.cfg.get("profile", PROFILE_POCKET))
        if self.profile_var.get() not in PROFILES:
            self.profile_var.set(PROFILE_POCKET)
        self.note_var = tk.StringVar()
        self.dst_label_var = tk.StringVar()

        ttk.Label(card, text="Device", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 14))
        dev = ttk.Frame(card, style="Card.TFrame")
        dev.grid(row=0, column=1, columnspan=3, sticky="ew")
        self.profile_combo = ttk.Combobox(dev, textvariable=self.profile_var, values=PROFILES,
                                          state="readonly", width=30)
        self.profile_combo.pack(side="left")
        self.profile_combo.bind("<<ComboboxSelected>>", lambda e: self._on_profile_change())
        ttk.Label(dev, textvariable=self.note_var, style="CardMuted.TLabel").pack(side="left", padx=12)

        ttk.Label(card, text="ROMs folder", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 14), pady=(10, 0))
        ttk.Entry(card, textvariable=self.src_var).grid(row=1, column=1, sticky="ew", pady=(10, 0))
        ttk.Button(card, text="Browse...", command=lambda: self._browse(self.src_var)
                   ).grid(row=1, column=2, padx=8, pady=(10, 0))
        ttk.Checkbutton(card, text="Include subfolders", variable=self.recursive_var,
                        style="Card.TCheckbutton").grid(row=1, column=3, padx=8, pady=(10, 0))
        ttk.Label(card, textvariable=self.dst_label_var, style="Card.TLabel").grid(
            row=2, column=0, sticky="w", padx=(0, 14), pady=(10, 0))
        self.dst_entry = ttk.Entry(card, textvariable=self.dst_var)
        self.dst_entry.grid(row=2, column=1, sticky="ew", pady=(10, 0))
        self.dst_browse = ttk.Button(card, text="Browse...", command=self._browse_dest)
        self.dst_browse.grid(row=2, column=2, padx=8, pady=(10, 0))
        ttk.Checkbutton(card, text="Identify by file contents", variable=self.deep_var,
                        style="Card.TCheckbutton").grid(row=2, column=3, padx=8, pady=(10, 0))
        self.scan_btn = ttk.Button(card, text="Scan", style="Accent.TButton", command=self.scan)
        self.scan_btn.grid(row=0, column=4, rowspan=4, sticky="ns", padx=(12, 0))
        extra = ttk.Frame(card, style="Card.TFrame")
        extra.grid(row=3, column=1, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Checkbutton(extra, text="Organize this folder in place (existing library)",
                        variable=self.inplace_var, command=self._on_inplace,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(extra, text="Extract archives (.zip .7z .rar)",
                        variable=self.extract_var, command=self._on_extract,
                        style="Card.TCheckbutton").pack(side="left", padx=(20, 0))
        self.delarch_check = ttk.Checkbutton(extra, text="Delete archive after extracting",
                                             variable=self.delarch_var,
                                             style="Card.TCheckbutton")
        self.delarch_check.pack(side="left", padx=(12, 0))
        self.src_var.trace_add("write", lambda *a: self.inplace_var.get() and self._schedule_refresh())
        self.dst_var.trace_add("write", lambda *a: self._schedule_refresh())

        # maker tabs: the tabs only pick what the list below shows; the list itself is shared
        self.tabs = ttk.Notebook(outer, style="Tabs.TNotebook")
        self.tabs.pack(fill="x")
        self._tab_frames = {}
        for name in TABS:
            fr = ttk.Frame(self.tabs, style="TabBody.TFrame", height=4)
            self.tabs.add(fr, text=name)
            self._tab_frames[name] = fr
        self.tabs.select(self._tab_frames[self.tab])
        self.tabs.bind("<<NotebookTabChanged>>", self._on_tab_change)

        # main area
        paned = self.panels = ttk.PanedWindow(outer, orient="horizontal")
        paned.pack(fill="both", expand=True)

        side = ttk.Frame(paned, style="Card.TFrame", padding=(10, 10, 4, 10))
        self.side_title = ttk.Label(side, text="Systems", style="Section.TLabel")
        self.side_title.pack(anchor="w", padx=6, pady=(0, 6))
        self.side = ttk.Treeview(side, show="tree", selectmode="browse", style="Side.Treeview")
        self.side.pack(fill="both", expand=True)
        self.side.bind("<<TreeviewSelect>>", self._on_side_select)
        # A click or key in the sidebar marks the next selection change as the user's, so
        # it also selects that entry's games (the app's own re-selection after a rescan
        # only filters).
        self._side_user = False
        self.side.bind("<ButtonPress-1>", self._mark_side_user, add="+")
        self.side.bind("<KeyPress>", self._mark_side_user, add="+")
        self.side.bind("<ButtonRelease-1>", self._on_side_release, add="+")
        paned.add(side, weight=0)

        main = ttk.Frame(paned, style="Card.TFrame", padding=10)
        paned.add(main, weight=1)
        bar = ttk.Frame(main, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search", style="Card.TLabel").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._schedule_refresh())
        ttk.Entry(bar, textvariable=self.search_var, width=30).pack(side="left", padx=8)
        self.hidden_regions = set(self.cfg.get("hide_regions", [])) & set(FILTER_REGIONS)
        self.hidden_types = set(self.cfg.get("hide_types", [])) & set(FILTER_TYPES)
        fbar = ttk.Frame(main, style="Card.TFrame")  # second row: filters + count
        fbar.pack(fill="x", pady=(0, 8))
        ttk.Label(fbar, text="Show", style="Card.TLabel").pack(side="left")
        self.region_btn = ttk.Menubutton(fbar, width=14)
        self.region_btn.pack(side="left", padx=(8, 6))
        self.region_menu = tk.Menu(self.region_btn, tearoff=0,
                                   postcommand=lambda: self._fill_filter_menu("region"))
        self.region_btn["menu"] = self.region_menu
        self.type_btn = ttk.Menubutton(fbar, width=14)
        self.type_btn.pack(side="left")
        self.type_menu = tk.Menu(self.type_btn, tearoff=0,
                                 postcommand=lambda: self._fill_filter_menu("type"))
        self.type_btn["menu"] = self.type_menu
        self._filter_vars = {}
        self._update_filter_labels()
        ttk.Button(bar, text="Assign system...", command=self.assign_system).pack(side="left")
        # Switch: one click compresses the selected NSP/XCI (or all listed) with the saved
        # settings; the first time (no nsz or keys yet) it opens the settings window instead
        self.compress_btn = ttk.Button(bar, text="Compress NSP/XCI",
                                       style="Accent.TButton",
                                       command=lambda: self.open_switch_tools("compress"))
        self.compress_btn.pack(side="left", padx=(16, 0))
        self.nsz_btn = ttk.Button(bar, text="Switch NSZ...", command=self.open_switch_tools)
        self.nsz_btn.pack(side="left", padx=(8, 0))
        self.count_var = tk.StringVar()
        ttk.Label(fbar, textvariable=self.count_var, style="CardMuted.TLabel").pack(side="right")
        # second row, under the other Switch buttons (the first row is full)
        self.nca_btn = ttk.Button(fbar, text="Check NCAs...", command=self.open_nca_check)
        self.nca_btn.pack(side="right", padx=(0, 16))
        self._switch_btns = (self.compress_btn, self.nsz_btn, self.nca_btn)
        # Sony tab: PS5Upload (phantomptr/ps5upload) installs the PS4 / PS5 packages on a PS5.
        # Packed only while the Sony tab is open (see _on_tab_change).
        self.ps5u_btn = ttk.Button(bar, text="Send to PS5...", style="Accent.TButton",
                                   command=self.open_ps5upload)
        # Sony tab: exploit host (soniciso1/poopicker) jailbreaks the PS4 / PS5 itself.
        self.exploit_btn = ttk.Button(bar, text="Exploit Host...",
                                      command=self.open_exploit_host)
        # ...and a link to where that exploit host is downloaded (on the filter row,
        # which has room to spare; the button row is full on a normal-size window).
        self.exploit_dl_btn = ttk.Label(fbar, text="Download PS5 exploit host",
                                        style="CardLink.TLabel", cursor="hand2")
        self.exploit_dl_btn.bind("<Button-1>", lambda e: self.open_exploit_download())
        # Controller status (PAD_TABS): one label per connected controller, PS4 ones on the Sony
        # tab, 8BitDo ones on the tab of their system, all of them on All. Checked in the
        # background every PAD_REFRESH_MS while such a tab is open; click one to check now.
        # They get a line of their own, as wide as the window, so that several fit next to each
        # other instead of pushing the list down.
        self.pad_row = ttk.Frame(outer, style="Card.TFrame", padding=(16, 8, 16, 0))
        self.pad_copy = ttk.Label(self.pad_row, text="Copy details", style="CardLink.TLabel",
                                  cursor="hand2")
        self.pad_copy.bind("<Button-1>", lambda e: self.copy_pad_details())
        self.pad_copy.pack(side="right", anchor="n")
        self.pad_box = ttk.Frame(self.pad_row, style="Card.TFrame")
        self.pad_box.pack(side="left", fill="x", expand=True)
        self.pad_box.bind("<Configure>", lambda e: self._layout_pads())
        self.pad_lbls, self._pad_tab, self._pad_busy, self._pad_job = [], None, False, None

        wrap = ttk.Frame(main, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=list(COLUMNS), show="headings", selectmode="extended")
        for cid, (title, width, stretch, anchor) in COLUMNS.items():
            self.tree.heading(cid, text=title, command=lambda c=cid: self.sort_by(c))
            self.tree.column(cid, width=width, stretch=stretch, anchor=anchor, minwidth=60)
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.detail_var = tk.StringVar()
        ttk.Label(main, textvariable=self.detail_var, style="CardMuted.TLabel").pack(
            fill="x", pady=(8, 0))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        cov = ttk.Frame(paned, style="Card.TFrame", padding=10)
        paned.add(cov, weight=0)
        self._build_cover_panel(cov)

        self.menu = tk.Menu(self, tearoff=0)
        self._fill_row_menu(TAB_SWITCH_TOOLS)
        for ev in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
            self.tree.bind(ev, self._on_right_click)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        self.tree.bind("<Control-a>", lambda e: (self.select_all_listed(), "break")[1])

        # options + actions
        bottom = ttk.Frame(outer, style="Card.TFrame", padding=14)
        # packed before the list so a short window shrinks the list, not the Organize bar
        bottom.pack(side="bottom", fill="x", pady=(10, 0), before=paned)
        opts = ttk.Frame(bottom, style="Card.TFrame")
        opts.pack(fill="x")
        self.mode_var = tk.StringVar(value=self.cfg.get("mode", "move"))
        self.structure_var = tk.StringVar(value=self.cfg.get("structure", STRUCT_SYSTEM))
        self.dup_var = tk.StringVar(value=self.cfg.get("dups", DUP_KEEP))
        self.prune_var = tk.BooleanVar(value=self.cfg.get("prune", False))
        self.saves_var = tk.BooleanVar(value=self.cfg.get("saves", True))
        self.pergame_var = tk.BooleanVar(value=self.cfg.get("pergame", False))
        self.maker_var = tk.BooleanVar(value=self.cfg.get("maker", True))
        self.savedirs_var = tk.BooleanVar(value=self.cfg.get("savedirs", False))
        self.pkgname_var = tk.BooleanVar(value=self.cfg.get("pkgname", False))
        self.rename_var = tk.StringVar(value=self.cfg.get("rename", RENAME_KEEP))
        if self.rename_var.get() not in RENAME_OPTIONS:
            self.rename_var.set(RENAME_KEEP)
        if self.dup_var.get() not in DUP_OPTIONS:
            self.dup_var.set(DUP_KEEP)
        ttk.Label(opts, text="Action", style="Card.TLabel").pack(side="left")
        self.rb_move = ttk.Radiobutton(opts, text="Move", value="move", variable=self.mode_var,
                                       style="Card.TRadiobutton")
        self.rb_move.pack(side="left", padx=(8, 2))
        self.rb_copy = ttk.Radiobutton(opts, text="Copy", value="copy", variable=self.mode_var,
                                       style="Card.TRadiobutton")
        self.rb_copy.pack(side="left", padx=2)
        self.folders_label = ttk.Label(opts, text="Subfolders", style="Card.TLabel")
        self.folders_label.pack(side="left", padx=(24, 8))
        self.structure_combo = ttk.Combobox(opts, textvariable=self.structure_var,
                                            values=DEVICE_SUBS, state="readonly", width=40)
        self.structure_combo.pack(side="left")
        ttk.Label(opts, text="Duplicates", style="Card.TLabel").pack(side="left", padx=(24, 8))
        ttk.Combobox(opts, textvariable=self.dup_var, values=DUP_OPTIONS,
                     state="readonly", width=20).pack(side="left")
        ttk.Checkbutton(opts, text="Remove empty folders", variable=self.prune_var,
                        style="Card.TCheckbutton").pack(side="left", padx=(24, 0))
        self.maker_check = ttk.Checkbutton(opts, text="Group by manufacturer (Nintendo / SNES)",
                                           variable=self.maker_var, style="Card.TCheckbutton")
        self.maker_check.pack(side="left", padx=(16, 0))
        self.maker_var.trace_add("write", lambda *a: self._schedule_refresh())
        self.pkgname_var.trace_add("write", lambda *a: self._schedule_refresh())
        self.saves_check = ttk.Checkbutton(opts, text="Keep saves with moved ROMs",
                                           variable=self.saves_var, style="Card.TCheckbutton")
        self.saves_check.pack(side="left", padx=(16, 0))
        self.structure_var.trace_add("write", lambda *a: self._schedule_refresh())
        self.dup_var.trace_add("write", lambda *a: self._schedule_refresh())
        self.pergame_var.trace_add("write", lambda *a: self._schedule_refresh())
        # rename while sorting: the same parts (title, region, ID, version) in a chosen order
        rename_row = ttk.Frame(bottom, style="Card.TFrame")
        rename_row.pack(fill="x", pady=(8, 0))
        ttk.Label(rename_row, text="Rename files", style="Card.TLabel").pack(side="left")
        ttk.Combobox(rename_row, textvariable=self.rename_var, values=RENAME_OPTIONS,
                     state="readonly", width=34).pack(side="left", padx=(8, 0))
        ttk.Label(rename_row, text="Parts a file doesn't have are left out; other name tags "
                  "(Disc 1, Beta...) stay with the title. Disc sets keep their names.",
                  style="CardMuted.TLabel").pack(side="left", padx=(16, 0))
        self.rename_var.trace_add("write", lambda *a: self._schedule_refresh())
        # PlayStation package options (shown when .pkg files were found, Generic folders)
        self.ps_row = ttk.Frame(bottom, style="Card.TFrame")
        ttk.Checkbutton(self.ps_row, text="Rename PlayStation .pkg files to "
                        "'Title [Title ID] [Type] [vVersion].pkg'", variable=self.pkgname_var,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Label(self.ps_row, text="Uses the title, ID, type and version stored in each "
                  "package. 'System / Release type' sorts them into Games, Updates and DLC. "
                  "A 'Rename files' pattern takes over when one is picked.",
                  style="CardMuted.TLabel").pack(side="left", padx=(16, 0))
        # SummerCart64-only options (shown when that device is selected)
        self.sc64_row = ttk.Frame(bottom, style="Card.TFrame")
        ttk.Checkbutton(self.sc64_row, text="One folder per game", variable=self.pergame_var,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(self.sc64_row, text="Create a saves folder next to each ROM",
                        variable=self.savedirs_var, style="Card.TCheckbutton"
                        ).pack(side="left", padx=(16, 0))
        ttk.Label(self.sc64_row, text="Matches the stock SC64 card; the menu keeps saves in "
                  "a 'saves' folder beside each ROM.", style="CardMuted.TLabel"
                  ).pack(side="left", padx=(16, 0))
        self._build_arcade_row(bottom)

        self.progress = ttk.Progressbar(bottom, mode="determinate")
        self.progress.pack(fill="x", pady=(12, 8))
        foot = ttk.Frame(bottom, style="Card.TFrame")
        foot.pack(fill="x")
        self.status_var = tk.StringVar(value="Pick your ROMs folder and press Scan.")
        ttk.Label(foot, textvariable=self.status_var, style="CardMuted.TLabel").pack(side="left")
        self.org_btn = ttk.Button(foot, text="Organize", style="Accent.TButton", command=self.organize)
        self.org_btn.pack(side="right")
        self.stop_btn = ttk.Button(foot, text="Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="right", padx=(0, 8))
        self.undo_btn = ttk.Button(foot, text="Undo last", command=self.undo)
        self.undo_btn.pack(side="right", padx=8)
        ttk.Button(foot, text="Export CSV", command=self.export_csv).pack(side="right")
        self.dup_btn = ttk.Button(foot, text="Find duplicates", command=self.start_dup_scan)
        self.dup_btn.pack(side="right", padx=8)
        ttk.Button(foot, text="Check SD card", command=self.check_card).pack(side="right")

    COVER_W = 230  # width of the cover panel; the picture uses the height that's free

    def _build_cover_panel(self, cov):
        # the header shows the selected game's name; online lookup lives in Settings
        self.cover_title_var = tk.StringVar(value="Cover")
        self.cover_src_var = tk.StringVar()
        ttk.Label(cov, textvariable=self.cover_title_var, style="Section.TLabel",
                  wraplength=self.COVER_W).pack(side="top", anchor="w", pady=(0, 6))
        # packed bottom-up so the buttons always show and the picture takes what's left
        # one row of buttons so the picture keeps as much height as possible
        btns = ttk.Frame(cov, style="Card.TFrame")
        btns.pack(side="bottom", fill="x", pady=(6, 0))
        btns.columnconfigure((0, 1), weight=1, uniform="cov")
        ttk.Button(btns, text="Find cover", command=self.find_cover_now).grid(
            row=0, column=0, sticky="ew", padx=(0, 3))
        more = ttk.Menubutton(btns, text="More")
        more.grid(row=0, column=1, sticky="ew", padx=(3, 0))
        m = tk.Menu(more, tearoff=0)
        more["menu"] = m
        m.add_command(label="Search cover...", command=self.search_cover)
        m.add_command(label="Set from file...", command=self.set_cover_from_file)
        m.add_command(label="Remove cover", command=self.remove_cover)
        m.add_separator()
        m.add_command(label="Covers for the whole list", command=self.get_all_covers)
        self.covers_more_btn, self.covers_menu = more, m
        ttk.Label(cov, textvariable=self.cover_src_var, style="CardMuted.TLabel",
                  wraplength=self.COVER_W).pack(side="bottom", anchor="w", pady=(4, 0))
        self.cover_box = tk.Frame(cov, width=self.COVER_W, height=120, bg=self.colors["cover_bg"],
                                  highlightthickness=1, highlightbackground=BORDER)
        self.cover_box.pack(side="top", fill="both", expand=True)
        self.cover_box.pack_propagate(False)
        self.cover_label = tk.Label(self.cover_box, bg=self.colors["cover_bg"], fg=MUTED, font=(FONT, 10),
                                    text="Select a game", wraplength=self.COVER_W - 20)
        self.cover_label.pack(fill="both", expand=True)
        self._cover_path, self._cover_size, self._resize_job = None, None, None
        self.cover_box.bind("<Configure>", self._on_cover_resize)

    def _build_settings_menu(self, head):
        """Settings drop-down at the top right (replaces the old theme picker)."""
        btn = self.settings_btn = ttk.Menubutton(head, text="Settings")
        btn.pack(side="right")
        m = self.settings_menu = tk.Menu(btn, tearoff=0)
        btn["menu"] = m
        m.add_checkbutton(label="Look up covers online (libretro-thumbnails)",
                          variable=self.covers_online_var)
        m.add_command(label="Open covers folder", command=self.open_covers_folder)
        m.add_command(label="Open keys folder", command=self.open_keys_folder)
        m.add_separator()
        m.add_command(label="Switch NSZ settings...", command=self.open_switch_tools)
        m.add_command(label="Switch NCA integrity check...", command=self.open_nca_check)
        m.add_command(label="PS5Upload (send to PS5)...", command=self.open_ps5upload)
        m.add_command(label="PS4 / PS5 exploit host (jailbreak)...",
                      command=self.open_exploit_host)
        m.add_command(label="Download PS4 / PS5 exploit host",
                      command=self.open_exploit_download)
        m.add_separator()
        m.add_command(label=f"About {APP_NAME}", command=self.show_about)

    def open_covers_folder(self):
        try:
            self.covers.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self._open_folder(self.covers.root)

    def open_keys_folder(self):
        """Folder where the app (and nsz) look for prod.keys / title.keys; made if missing."""
        folder = keys_folder(self._nsz_opts().get("keys", ""))
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't create the keys folder:\n{folder}\n\n{e}")
            return
        self._open_folder(folder)

    def show_about(self):
        messagebox.showinfo(APP_NAME, f"{APP_NAME} {APP_VERSION}\nOne App 4 All\n\n"
                            "Source: https://github.com/EKADDICt/roms-manager\n\n"
                            "Online covers come from libretro-thumbnails and are saved "
                            "on this PC.")

    def _on_cover_resize(self, e):
        size = (e.width, e.height)
        if self._cover_path and size != self._cover_size:
            if self._resize_job:
                self.after_cancel(self._resize_job)
            self._resize_job = self.after(120, lambda: self._display_cover(
                self._cover_path, self.cover_src_var.get()))

    # ---- covers -----------------------------------------------------------
    def _cover_rom(self, quiet=False):
        sel = self._selected_roms()
        if len(sel) != 1:
            if not quiet:
                messagebox.showinfo(APP_NAME, "Select one game first.")
            return None
        return sel[0]

    def _display_cover(self, path, text=""):
        self._cover_img, self._cover_path, self._resize_job = None, path, None
        if path:
            try:
                self._cover_img = self._load_cover_image(path)
            except Exception as e:
                text = f"couldn't show the cover ({e.__class__.__name__})"
        if self._cover_img is not None:
            self.cover_label.config(image=self._cover_img, text="")
        else:
            self.cover_label.config(image="", text="No cover")
        self.cover_src_var.set(text)

    def _load_cover_image(self, path):
        self.cover_box.update_idletasks()
        self._cover_size = (self.cover_box.winfo_width(), self.cover_box.winfo_height())
        w, h = max(self._cover_size[0] - 6, 60), max(self._cover_size[1] - 6, 60)
        Image = _pil()
        try:
            from PIL import ImageTk
        except ImportError:  # Pillow without its Tk part: fall back to Tk's own PNG reader
            Image = None
        if Image is not None:
            im = Image.open(path)
            im.thumbnail((w, h))
            return ImageTk.PhotoImage(im)
        img = tk.PhotoImage(file=str(path))  # PNG / GIF without Pillow
        f = max(1, math.ceil(max(img.width() / w, img.height() / h)))
        return img.subsample(f) if f > 1 else img

    def _show_cover(self, rom=None, force=False):
        """Show the selected game's cover; looks it up in the background if needed."""
        self._cover_gen += 1
        gen = self._cover_gen
        if self._cover_job:
            self.after_cancel(self._cover_job)
            self._cover_job = None
        if rom is None:
            self.cover_title_var.set("Cover")
            self._display_cover(None, "")
            self.cover_label.config(text="Select a game")
            return
        self.cover_title_var.set(self._cover_name(rom))
        key = self.covers.key(rom)
        p = self.covers.path(key)
        if p and not force:
            self._display_cover(p, "Saved cover (" + (self.covers.entry(key).get("source")
                                                       or "cache") + ")")
            return
        self.cover_label.config(image="", text="Looking for a cover...")
        self.cover_src_var.set("")
        online = self.covers_online_var.get()
        keys = self._switch_keys()

        def work():
            try:
                p, msg = find_cover(rom, self.covers, online, force=force, keys=keys)
            except Exception as e:
                p, msg = None, f"cover lookup failed: {e}"
            self.q.put(("cover_found", gen, p, msg))

        # wait a moment so arrowing through the list doesn't start a lookup per row
        self._cover_job = self.after(
            150, lambda: threading.Thread(target=work, daemon=True).start())

    def set_cover_from_file(self):
        rom = self._cover_rom()
        if not rom:
            return
        f = filedialog.askopenfilename(
            title="Choose a cover image", initialdir=str(rom.path.parent),
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*.*")])
        if not f:
            return
        try:
            data = Path(f).read_bytes()
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't read the image:\n{e}")
            return
        p, why = self.covers.store(self.covers.key(rom), data, "set by you")
        if not p:
            messagebox.showerror(APP_NAME, f"Couldn't use that image: {why}")
            return
        self._show_cover(rom)

    def remove_cover(self):
        rom = self._cover_rom()
        if rom:
            self.covers.remove(self.covers.key(rom))
            self._show_cover(rom)

    def find_cover_now(self):
        rom = self._cover_rom()
        if not rom:
            return
        if not self.covers_online_var.get():
            if messagebox.askyesno(APP_NAME, "Online covers are off.\n\nTurn them on and look "
                                   "this game up in libretro-thumbnails?\n(Covers are saved on "
                                   "this PC, so each one is downloaded only once.)"):
                self.covers_online_var.set(True)
        key = self.covers.key(rom)
        if self.covers.path(key):
            self._show_cover(rom)
            self.cover_src_var.set(self.cover_src_var.get() + " - use More > Remove cover first "
                                   "to look for a different one")
            return
        self._show_cover(rom, force=True)

    def _switch_keys(self):
        return find_keys(self._nsz_opts().get("keys", ""))

    def _cover_name(self, rom):
        return self.covers.entry(self.covers.key(rom)).get("title") or cover_title(rom)

    def search_cover(self):
        """Pick a cover from the closest libretro-thumbnails names, or type a name."""
        rom = self._cover_rom()
        if not rom:
            return
        dlg = tk.Toplevel(self)
        dlg.title("Search cover")
        dlg.transient(self)
        dlg.configure(bg=BG)
        dlg.geometry("620x440")
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"{rom.system}: {rom.path.name}", style="Muted.TLabel").pack(anchor="w")
        top = ttk.Frame(frm)
        top.pack(fill="x", pady=(8, 8))
        query = tk.StringVar(value=_split_tags(cover_title(rom))[0])
        ent = ttk.Entry(top, textvariable=query)
        ent.pack(side="left", fill="x", expand=True)
        box = tk.Listbox(frm, activestyle="none", font=(FONT, 10), height=12)
        box.pack(fill="both", expand=True)
        status = tk.StringVar(value="")
        ttk.Label(frm, textvariable=status, style="Muted.TLabel", wraplength=580).pack(
            anchor="w", pady=(6, 0))
        bottom = ttk.Frame(frm)
        bottom.pack(fill="x", pady=(8, 0))
        results, local_q = [], queue.Queue()
        online_note = ("" if self.covers_online_var.get() else
                       "Online lookup is off; searching anyway for this one game. ")

        def run(target):
            def work():
                try:
                    local_q.put(target())
                except Exception as e:
                    local_q.put(("error", str(e)))
            threading.Thread(target=work, daemon=True).start()
            poll()

        def poll():
            try:
                res = local_q.get_nowait()
            except queue.Empty:
                if dlg.winfo_exists():
                    dlg.after(100, poll)
                return
            if not dlg.winfo_exists():
                return
            if res[0] == "found":
                results[:] = res[1]
                box.delete(0, "end")
                for lr, name, sc in results:
                    box.insert("end", f"{name}    ({sc:.0%} match)")
                status.set(online_note + (res[2] or f"{len(results)} match(es). "
                                          "Double-click one to use it."))
                if results:
                    box.selection_set(0)
            elif res[0] == "stored":
                dlg.destroy()
                self._show_cover(rom)
            else:
                status.set(res[1])

        def do_search(_e=None):
            status.set("Searching...")
            q_text = query.get().strip()
            run(lambda: ("found",) + search_covers(rom.system, q_text, rom.region, self.covers))

        def use(lr, name):
            def target():
                try:
                    data = libretro_fetch(lr, name)
                except CoverOffline as e:
                    return ("error", f"Offline: {e}")
                if not data:
                    return ("error", f"No cover named '{name}' in libretro-thumbnails.")
                p, why = self.covers.store(self.covers.key(rom), data, f"libretro: {name}")
                return ("stored",) if p else ("error", why)
            status.set("Downloading...")
            run(target)

        def use_selected(_e=None):
            sel = box.curselection()
            if sel:
                lr, name, _ = results[sel[0]]
                use(lr, name)

        def use_typed():
            repos = LIBRETRO_SYSTEMS.get(rom.system)
            if not repos:
                status.set(f"No free online box art for {rom.system}.")
                return
            use(repos[0], query.get().strip())

        ttk.Button(top, text="Search", command=do_search).pack(side="left", padx=(8, 0))
        ttk.Button(bottom, text="Use selected", style="Accent.TButton",
                   command=use_selected).pack(side="right")
        ttk.Button(bottom, text="Try the exact name typed", command=use_typed
                   ).pack(side="right", padx=8)
        ttk.Button(bottom, text="Close", command=dlg.destroy).pack(side="left")
        box.bind("<Double-Button-1>", use_selected)
        ent.bind("<Return>", do_search)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        ent.focus_set()
        do_search()

    def get_all_covers(self):
        if self.busy:
            return
        roms = [self.by_uid[int(i)] for i in self.tree.get_children() if int(i) in self.by_uid]
        if not roms:
            messagebox.showinfo(APP_NAME, "Scan a folder first.")
            return
        online = self.covers_online_var.get()
        if not online and not messagebox.askyesno(
                APP_NAME, "Online covers are off, so only covers next to your ROMs and icons "
                "inside PS4 / PS5 packages will be found.\n\nContinue?"):
            return
        self._set_busy(True, f"Looking for covers for {len(roms):,} game(s)...")
        threading.Thread(target=cover_worker, args=(roms, self.covers, online, self.q, self.cancel),
                         kwargs={"keys": self._switch_keys()}, daemon=True).start()

    # ---- small helpers ----------------------------------------------------
    def _browse(self, var):
        d = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        if d:
            var.set(d)

    def _dest_path(self):
        t = (self.src_var if self.inplace_var.get() else self.dst_var).get().strip()
        return Path(t).expanduser() if t else None

    def _schedule_refresh(self):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self.refresh)

    def stop(self):
        if self.busy:
            self.cancel.set()
            self.stop_btn.config(state="disabled")
            self.status_var.set("Stopping... finishing the current file")

    def _set_busy(self, busy, text="", indeterminate=False):
        self.busy = busy
        if busy:
            self.cancel.clear()
        self.stop_btn.config(state="normal" if busy else "disabled")
        state = "disabled" if busy else "normal"
        for b in (self.scan_btn, self.org_btn, self.dup_btn, self.nsz_btn, self.compress_btn,
                  self.nca_btn):
            b.config(state=state)
        self.covers_menu.entryconfigure("Covers for the whole list", state=state)
        self.progress.stop()
        self.progress.config(mode="indeterminate" if (busy and indeterminate) else "determinate",
                             value=0)
        if busy and indeterminate:
            self.progress.start(12)
        if text:
            self.status_var.set(text)
        self._refresh_undo_button()

    def _refresh_undo_button(self):
        ok = UNDO_FILE.exists() and not self.busy
        self.undo_btn.config(state="normal" if ok else "disabled")

    def _set_progress(self, done, total, label):
        self.progress.config(mode="determinate", maximum=max(total, 1), value=done)
        self.status_var.set(f"{label} {done:,} / {total:,}")

    # ---- device profile ---------------------------------------------------
    def _on_profile_change(self, initial=False):
        prof = self.profile_var.get()
        device = prof != PROFILE_GENERIC
        values = DEVICE_SUBS if device else STRUCTURES
        self.structure_combo.config(values=values)
        if self.structure_var.get() not in values:
            self.structure_var.set(SUB_AUTO if device else STRUCT_SYSTEM)
        self.folders_label.config(text="Subfolders" if device else "Folders")
        self._update_dst_label()
        self.note_var.set(DEVICE_NOTES[prof])
        self.saves_check.config(
            state="normal" if prof in (PROFILE_POCKET, PROFILE_SC64) else "disabled")
        self.maker_check.config(state="normal" if prof == PROFILE_GENERIC else "disabled")
        if prof == PROFILE_SC64:
            self.sc64_row.pack(fill="x", pady=(8, 0), before=self.progress)
        else:
            self.sc64_row.pack_forget()
        self._update_ps_row()
        self._card_key = None
        if not initial:
            self.refresh()

    def _update_ps_row(self):
        if hasattr(self, "arcade_row"):
            self._update_arcade_row()
        show = (self.profile_var.get() == PROFILE_GENERIC
                and any(r.pkg for r in getattr(self, "roms", [])))
        if show and not self.ps_row.winfo_manager():
            self.ps_row.pack(fill="x", pady=(8, 0), before=self.progress)
        elif not show and self.ps_row.winfo_manager():
            self.ps_row.pack_forget()

    # ---- arcade (MAME / FBNeo) sorting -------------------------------------
    def _build_arcade_row(self, bottom):
        opts = dict(ARCADE_DEFAULTS, **(self.cfg.get("arcade") or {}))
        self.arc_working_var = tk.BooleanVar(value=bool(opts["working"]))
        self.arc_category_var = tk.StringVar(
            value=opts["category"] if opts["category"] in ARC_CAT_OPTIONS else ARC_CAT_MAIN)
        self.arc_clones_var = tk.BooleanVar(value=bool(opts["clones"]))
        self.arc_nongames_var = tk.BooleanVar(value=bool(opts["nongames"]))
        self.arc_catver, self.arc_dat = opts["catver"] or "", opts["dat"] or ""
        self.arc_info, self.arc_loading = ArcadeInfo(), False
        self.arcade_row = ttk.Frame(bottom, style="Card.TFrame")
        top = ttk.Frame(self.arcade_row, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Arcade", style="Card.TLabel").pack(side="left")
        ttk.Checkbutton(top, text="Not-working games apart", variable=self.arc_working_var,
                        style="Card.TCheckbutton").pack(side="left", padx=(8, 0))
        ttk.Label(top, text="Category", style="Card.TLabel").pack(side="left", padx=(16, 6))
        ttk.Combobox(top, textvariable=self.arc_category_var, values=ARC_CAT_OPTIONS,
                     state="readonly", width=22).pack(side="left")
        ttk.Checkbutton(top, text="Clones in a Clones subfolder", variable=self.arc_clones_var,
                        style="Card.TCheckbutton").pack(side="left", padx=(16, 0))
        ttk.Checkbutton(top, text="BIOS, devices, mahjong, gambling, quiz, mechanical "
                        "in _Non-games", variable=self.arc_nongames_var,
                        style="Card.TCheckbutton").pack(side="left", padx=(16, 0))
        files = ttk.Frame(self.arcade_row, style="Card.TFrame")
        files.pack(fill="x", pady=(6, 0))
        ttk.Button(files, text="catver.ini...", command=lambda: self._pick_arcade_file("catver")
                   ).pack(side="left")
        ttk.Button(files, text="MAME / FBNeo DAT...",
                   command=lambda: self._pick_arcade_file("dat")).pack(side="left", padx=(8, 0))
        ttk.Button(files, text="Clear", command=self._clear_arcade_files
                   ).pack(side="left", padx=(8, 0))
        self.arc_status_var = tk.StringVar()
        ttk.Label(files, textvariable=self.arc_status_var, style="CardMuted.TLabel"
                  ).pack(side="left", padx=(16, 0))
        for v in (self.arc_working_var, self.arc_category_var, self.arc_clones_var,
                  self.arc_nongames_var):
            v.trace_add("write", lambda *a: self._schedule_refresh())
        self._load_arcade_files()

    def _arcade_opts(self) -> dict:
        return {"working": self.arc_working_var.get(), "category": self.arc_category_var.get(),
                "clones": self.arc_clones_var.get(), "nongames": self.arc_nongames_var.get(),
                "catver": self.arc_catver, "dat": self.arc_dat}

    def _update_arcade_row(self):
        show = (self.profile_var.get() == PROFILE_GENERIC
                and any(r.system == ARCADE for r in getattr(self, "roms", [])))
        if show and not self.arcade_row.winfo_manager():
            self.arcade_row.pack(fill="x", pady=(8, 0), before=self.progress)
        elif not show and self.arcade_row.winfo_manager():
            self.arcade_row.pack_forget()

    def _arcade_status_text(self, problems=()):
        if self.arc_loading:
            return "Reading the arcade files..."
        info, bits = self.arc_info, []
        if self.arc_catver:
            bits.append(f"{Path(self.arc_catver).name}: {len(info.cats):,} categories")
        if self.arc_dat:
            clones = sum(1 for e in info.dat.values() if e.get("parent"))
            bits.append(f"{Path(self.arc_dat).name}: {len(info.dat):,} sets, {clones:,} clones")
        text = ("  |  ".join(bits) if bits else
                "Pick catver.ini (categories) and a DAT (working status, clones, BIOS).")
        if problems:
            text += "  |  Problem: " + "; ".join(problems)
        return text + ".  Arcade zips are never renamed or extracted."

    def _load_arcade_files(self):
        if not (self.arc_catver or self.arc_dat):
            self.arc_info = ArcadeInfo()
            self.arc_status_var.set(self._arcade_status_text())
            return
        self.arc_loading = True
        self.arc_status_var.set(self._arcade_status_text())
        catver, dat = self.arc_catver, self.arc_dat

        def work():
            try:
                info, problems = load_arcade_info(catver, dat)
            except Exception as e:
                info, problems = ArcadeInfo(), [f"{e.__class__.__name__}: {e}"]
            self.q.put(("arcade_loaded", catver, dat, info, problems))
        threading.Thread(target=work, daemon=True).start()

    def _arcade_loaded(self, catver, dat, info, problems):
        if (catver, dat) != (self.arc_catver, self.arc_dat):
            return  # the user picked another file meanwhile; that load is on its way
        self.arc_loading = False
        self.arc_info = info
        self.arc_status_var.set(self._arcade_status_text(problems))
        if hasattr(self, "tree"):
            self._schedule_refresh()

    def _pick_arcade_file(self, kind):
        if kind == "catver":
            types = [("catver.ini / category.ini", "*.ini"), ("All files", "*.*")]
            title = "Choose catver.ini (arcade categories)"
        else:
            types = [("DAT / listxml", "*.dat *.xml"), ("All files", "*.*")]
            title = "Choose a MAME or FBNeo DAT (or mame -listxml output)"
        f = filedialog.askopenfilename(title=title, filetypes=types)
        if not f:
            return
        if kind == "catver":
            self.arc_catver = f
        else:
            self.arc_dat = f
        self._load_arcade_files()

    def _clear_arcade_files(self):
        self.arc_catver = self.arc_dat = ""
        self._load_arcade_files()
        if hasattr(self, "tree"):
            self._schedule_refresh()

    def _update_dst_label(self):
        if self.inplace_var.get():
            self.dst_label_var.set("Same folder")
        else:
            self.dst_label_var.set("SD card" if self.profile_var.get() != PROFILE_GENERIC
                                   else "Library folder")

    def _on_inplace(self, initial=False):
        on = self.inplace_var.get()
        state = "disabled" if on else "normal"
        self.dst_entry.config(state=state)
        self.dst_browse.config(state=state)
        if on:
            self.mode_var.set("move")  # organizing in place only makes sense as a move
        for rb in (self.rb_move, self.rb_copy):
            rb.config(state=state)
        self._update_dst_label()
        self._card_key = None
        if not initial:
            self.refresh()

    def _on_extract(self):
        self.delarch_check.config(state="normal" if self.extract_var.get() else "disabled")
        self._card_key = None
        if hasattr(self, "tree"):
            self._schedule_refresh()

    def _browse_dest(self):
        self._browse(self.dst_var)
        if self.dst_var.get().strip() and not self.src_var.get().strip():
            self.src_var.set(self.dst_var.get())

    def _card_info(self):
        dest = self._dest_path()
        key = (str(dest) if dest else "", self.profile_var.get())
        if key != self._card_key:
            self._card_key = key
            self._card_cache = read_card(dest) if key[1] != PROFILE_GENERIC else None
        return self._card_cache

    def _make_planner(self):
        return Planner(self.profile_var.get(), self.structure_var.get(), self.dup_var.get(),
                       self._card_info(), self.roms, game_folders=self.pergame_var.get(),
                       extract=self.extract_var.get(), by_maker=self.maker_var.get(),
                       rename_pkg=self.pkgname_var.get(), rename=self.rename_var.get(),
                       arcade=(self.arc_info, self._arcade_opts()) if not self.arc_loading else None)

    def check_card(self):
        prof = self.profile_var.get()
        if prof == PROFILE_GENERIC:
            messagebox.showinfo(APP_NAME, DEVICE_NOTES[prof])
            return
        dest = self._dest_path()
        if not dest or not dest.is_dir():
            messagebox.showinfo(APP_NAME, "Choose your SD card folder first.")
            return
        self._card_key = None
        planner = self._make_planner()
        card = planner.card
        if prof != PROFILE_POCKET:
            self._check_jailbreak_card(prof, dest, planner)
            return
        lines = []
        if not card["is_card"]:
            lines.append("This doesn't look like a Pocket SD card (no Assets or Cores folder).")
        elif not card["cores"]:
            lines.append("No openFPGA cores found in /Cores yet.")
        else:
            lines.append(f"{len(card['cores'])} core(s) installed:")
            lines.append("  " + ", ".join(card["cores"][:12]) + (" ..." if len(card["cores"]) > 12 else ""))
        used = Counter()
        for r in self.roms:
            pid = planner.platform_id(r.system)
            if pid:
                used[pid] += 1
        if used:
            missing_core = [p for p in sorted(used) if card["platforms"] and p not in card["platforms"]]
            if missing_core:
                lines.append("\nYour ROMs need cores for: " + ", ".join(missing_core))
            missing_bios = [f"Assets/{p}/common/{f}" for p in sorted(used)
                            for f in PLATFORM_BIOS.get(p, []) if not (dest / "Assets" / p / "common" / f).exists()]
            if missing_bios:
                lines.append("\nMissing BIOS files:\n  " + "\n  ".join(missing_bios))
            if not missing_core and not missing_bios and card["is_card"]:
                lines.append("\nEverything your scanned ROMs need appears to be in place.")
            big = [p for p, n in sorted(used.items()) if n > SPLIT_LIMIT]
            if big:
                lines.append(f"\nLarge libraries (over {SPLIT_LIMIT:,}): {', '.join(big)} "
                             "- A-Z subfolders keep the Pocket's browser fast.")
        else:
            lines.append("\nScan a ROM folder to check BIOS files and cores for your games.")
        messagebox.showinfo("SD card check", "\n".join(lines))

    def _check_sc64_card(self, dest, planner):
        card = planner.card
        lines = []
        if "sc64menu.n64" in [f.lower() for f in card["root_files"]]:
            lines.append("sc64menu.n64 found in the card root.")
        else:
            lines.append("sc64menu.n64 is not in the card root - download it from the "
                         "N64FlashcartMenu releases and copy it there.")
        if not card["has_menu"]:
            lines.append("No /menu folder yet (emulators, boxart and the 64DD IPL live there).")
        used = Counter(r.system for r in self.roms if planner.platform_id(r.system))
        if used:
            lines.append("")
            for system, n in sorted(used.items()):
                pid = planner.platform_id(system)
                lines.append(f"{system}: {n:,} ROM(s) -> /{pid}")
        need = {}
        for system in used:
            emu = SC64_EMULATORS.get(system)
            if emu:
                need.setdefault(emu, []).append(system)
        if need and card["has_menu"]:
            if card["emulators_ini"]:
                lines.append("\nmenu/emulators.ini is present - custom emulator names aren't checked.")
            else:
                lines.append("")
                for emu, systems in sorted(need.items()):
                    found = emu.lower() in card["emulators"]
                    lines.append(f"{emu} ({', '.join(sorted(systems))}): "
                                 + ("found" if found else "MISSING from menu/emulators"))
        if "Nintendo 64DD" in used and card["has_menu"]:
            lines.append("\n64DD IPL: " + (f"{len(card['ipl'])} file(s) in menu/64ddipl"
                                           if card["ipl"] else "none in menu/64ddipl - 64DD games need one"))
        skipped = Counter(r.system for r in self.roms
                          if r.system != "Unknown" and not planner.platform_id(r.system))
        if skipped:
            lines.append("\nNot usable on the SC64 (will be skipped): "
                         + ", ".join(f"{k} ({v})" for k, v in sorted(skipped.items())[:6]))
        lines.append("\nThe card must be formatted FAT32 or exFAT.")
        messagebox.showinfo("SD card check", "\n".join(lines))

    def _check_duo_card(self, dest, planner):
        card = planner.card
        lines = []
        if card["duo_ready"]:
            lines.append("Assets/pce/common found.")
        else:
            lines.append("No Assets/pce/common yet - extract the Duo jailbreak release to the "
                         "card root first (games go in Assets/pce/common).")
        lines.append("System Card BIOS in Assets/pce/common/BIOS: "
                     + (", ".join(card["duo_bios"]) if card["duo_bios"]
                        else "none (optional - the Duo has its own)"))
        hu = sum(1 for r in self.roms if r.system == "TurboGrafx-16")
        cd = [r for r in self.roms if r.system == "TurboGrafx-CD"]
        lines.append(f"\nHuCard ROMs: {hu:,}   CD games: {len(cd):,}")
        bad = [r for r in cd if r.path.suffix.lower() != ".cue"]
        if bad:
            lines.append(f"{len(bad):,} CD image(s) aren't .cue/.bin sets (.chd/.iso) - the Duo "
                         "jailbreak documents .cue + .bin only.")
        lines.append("\nEach CD game is placed in its own subfolder; a lone .pce next to a "
                     "game's .cue (its BIOS override) moves with it.")
        skipped = Counter(r.system for r in self.roms
                          if r.system != "Unknown" and not planner.platform_id(r.system))
        if skipped:
            lines.append("\nNot usable on the Duo (will be skipped): "
                         + ", ".join(f"{k} ({v})" for k, v in sorted(skipped.items())[:6]))
        messagebox.showinfo("SD card check", "\n".join(lines))

    def _check_sd2snes_card(self, dest, planner):
        card = planner.card
        files = card["sd2snes"]
        lines = []
        if files is None:
            lines.append("No /sd2snes folder - extract the FXPAK Pro / SD2SNES firmware there first.")
        else:
            lines.append("/sd2snes folder found"
                         + ("" if "m3nu.bin" in files else " - but m3nu.bin (the menu) is missing")
                         + ".")
        used = [r for r in self.roms if r.system == "Super Nintendo"]
        if used:
            pid = planner.platform_id("Super Nintendo")
            state = "found" if pid in card["dirs"] else "will be created"
            lines.append(f"\n{len(used):,} SNES ROM(s) -> /{pid} ({state})")
            if any(r.path.suffix.lower() == ".bs" for r in used) and files is not None \
                    and "bsxbios.bin" not in files:
                lines.append("Satellaview (.bs) games need sd2snes/bsxbios.bin.")
        skipped = Counter(r.system for r in self.roms
                          if r.system != "Unknown" and not planner.platform_id(r.system))
        if skipped:
            lines.append("\nNot used by this cart (will be skipped): "
                         + ", ".join(f"{k} ({v})" for k, v in sorted(skipped.items())[:6]))
        lines.append("\nSaves (.srm), MSU-1 files (.msu / -N.pcm), cheats and patches beside a ROM "
                     "move with it. Anything kept inside /sd2snes is left alone.")
        lines.append("\nThe card must be formatted FAT32.")
        messagebox.showinfo("SD card check", "\n".join(lines))

    def _check_switch_card(self, dest, planner):
        card = planner.card
        sw = card.get("switch")
        lines = []
        if not sw:
            lines.append("No /atmosphere folder - this doesn't look like an Atmosphere SD card yet. "
                         "Copy Atmosphere (and hekate) to the card root first.")
        else:
            lines.append("Atmosphere: /atmosphere found"
                         + ("" if sw["package3"] else " - but package3 is missing (incomplete copy?)")
                         + ".")
            lines.append("hekate: " + ("bootloader/hekate_ipl.ini found" if sw["hekate"]
                                       else "no bootloader/hekate_ipl.ini (fine if you boot fusee)"))
            if sw["emummc"]:
                lines.append("emuMMC: /emuMMC found.")
            lines.append(f"Homebrew in /switch: {sw['homebrew']:,} app(s)")
            lines.append("Installer: " + (", ".join(sw["installers"]) if sw["installers"]
                                          else "none found - add DBI, Tinfoil or Goldleaf to /switch "
                                               "to install the games"))
        used = [r for r in self.roms if r.system == "Nintendo Switch"]
        if used:
            pid = planner.platform_id("Nintendo Switch")
            state = "found" if pid in card["dirs"] else "will be created"
            lines.append(f"\n{len(used):,} Switch game file(s) -> /{pid} ({state})")
            big = [r for r in used if r.size > FAT32_MAX]
            if big:
                fs = card.get("fs")
                lines.append(f"{len(big):,} file(s) are over 4 GB"
                             + (" and the card is FAT32 - they won't fit. Use exFAT, or compress "
                                "them to NSZ first." if fs == "fat32" else
                                " - fine on exFAT, too big for FAT32."))
        skipped = Counter(r.system for r in self.roms
                          if r.system != "Unknown" and not planner.platform_id(r.system))
        if skipped:
            lines.append("\nNot Switch games (will be skipped): "
                         + ", ".join(f"{k} ({v})" for k, v in sorted(skipped.items())[:6]))
        lines.append("\n/atmosphere, /bootloader, /switch, /emuMMC and /Nintendo are never touched. "
                     "The games still need installing on the console with your installer.")
        messagebox.showinfo("SD card check", "\n".join(lines))

    def _check_jailbreak_card(self, prof, dest, planner):
        if prof == PROFILE_DUO:
            self._check_duo_card(dest, planner)
            return
        if prof == PROFILE_SD2SNES:
            self._check_sd2snes_card(dest, planner)
            return
        if prof == PROFILE_SC64:
            self._check_sc64_card(dest, planner)
            return
        if prof == PROFILE_SWITCH:
            self._check_switch_card(dest, planner)
            return
        card = planner.card
        lines = []
        if not card["dirs"]:
            lines.append("The card is empty - extract the jailbreak firmware ZIP to its root "
                         "first so the system folders exist.")
        else:
            lines.append("Folders on the card: " + ", ".join(card["dirs"][:14])
                         + (" ..." if len(card["dirs"]) > 14 else ""))
        used = Counter(r.system for r in self.roms if planner.platform_id(r.system))
        if used:
            lines.append("")
            for system, n in sorted(used.items()):
                pid = planner.platform_id(system)
                state = "found" if pid in card["dirs"] else "will be created"
                lines.append(f"{system}: {n:,} ROM(s) -> /{pid} ({state})")
        if planner.chunk_label:
            lines.append(f"\nFolders are capped at about {planner.limit} files, so big sets "
                         "are split into ranges.")
        if prof == PROFILE_NTMINI:
            bios_dir = next((d for d in card["dirs"] if d.lower() == "bios"), None)
            missing = [f"{fn}  ({system})" for system in sorted(used)
                       for fn in NTMINI_BIOS.get(system, [])
                       if not bios_dir or not (dest / bios_dir / fn).exists()]
            if missing:
                lines.append("\nMissing BIOS files in /BIOS:\n  " + "\n  ".join(missing))
            elif used:
                lines.append("\nRequired BIOS files look present.")
        if prof == PROFILE_MEGASG and "ColecoVision" in used:
            lines.append("\nColecoVision needs a BIOS in the card's /BIOS folder.")
        lines.append("\nThe card must be formatted FAT32.")
        messagebox.showinfo("SD card check", "\n".join(lines))

    # ---- table ------------------------------------------------------------
    def refresh(self):
        self._search_job = None
        planner = self._make_planner()
        dest_root = self._dest_path()
        query = self.search_var.get().strip().lower()
        rows = [r for r in self.roms
                if in_tab(r.system, self.tab) and self._in_filter(r.system)
                and self._visible_by_filters(r)
                and (not query or query in r.path.name.lower()
                     or (r.pkg and query in " ".join((r.pkg.get("title", ""), r.pkg.get(
                         "title_id", ""), r.pkg.get("content_id", ""))).lower()))]

        info = {}
        for r in rows:
            rel = planner.rel_dir(r)
            if rel is None:
                dest_text = "(skipped)"
            else:
                full = (rel / r.path.stem / r.path.name if r.companions
                        else rel / planner.file_name(r))
                dest_text = full.as_posix()
            status, tag = "", ""
            if rel is None:
                status = planner.skip_text(r)
                tag = "dup" if r.dup_of else "unknown"
            elif r.dup_of:
                status, tag = "Duplicate of " + Path(r.dup_of).name, "dup"
            elif r.system == "Unknown":
                status, tag = "Needs a system", "unknown"
            else:
                warn = planner.warning(r)
                if warn:
                    status, tag = warn, "unknown"
                elif dest_root:
                    target = dest_root / rel / (r.path.stem if r.companions else "")
                    if r.path.parent == target:
                        status, tag = "Organized", "done"
            info[r.uid] = (dest_text, status, tag)

        keys = {
            "name": lambda r: r.path.name.lower(),
            "system": lambda r: (r.system.lower(), r.path.name.lower()),
            "region": lambda r: r.region,
            "size": lambda r: r.size,
            "dest": lambda r: info[r.uid][0].lower(),
            "status": lambda r: info[r.uid][1].lower(),
        }
        rows.sort(key=keys[self.sort_col], reverse=self.sort_rev)

        selected = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for n, r in enumerate(rows):
            dest_text, status, tag = info[r.uid]
            tags = ("odd",) if n % 2 else ()
            if tag:
                tags += (tag,)
            self.tree.insert("", "end", iid=str(r.uid), tags=tags,
                             values=(r.path.name, r.system, r.region,
                                     human(r.size), dest_text, status))
        keep = [i for i in selected if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)

        for cid, (title, *_rest) in COLUMNS.items():
            arrow = (" v" if self.sort_rev else " ^") if cid == self.sort_col else ""
            self.tree.heading(cid, text=title + arrow)
        total = sum(r.size for r in rows)
        hidden = sum(1 for r in self.roms
                     if in_tab(r.system, self.tab) and not self._visible_by_filters(r))
        self.count_var.set((f"{len(rows):,} shown  -  {human(total)}"
                            + (f"  ({hidden:,} hidden by filters)" if hidden else ""))
                           if self.roms else "")

    def sort_by(self, col):
        self.sort_rev = (not self.sort_rev) if col == self.sort_col else False
        self.sort_col = col
        self.refresh()

    # ---- region / type filters ---------------------------------------------
    def _visible_by_filters(self, r):
        return passes_filters(r, self.hidden_regions, self.hidden_types)

    def _update_filter_labels(self):
        for btn, hidden, total, name in ((self.region_btn, self.hidden_regions, FILTER_REGIONS,
                                          "Region"), (self.type_btn, self.hidden_types,
                                                      FILTER_TYPES, "Type")):
            shown = len(total) - len(hidden)
            btn.config(text=f"{name}: " + ("All" if not hidden else f"{shown} of {len(total)}"))

    def _fill_filter_menu(self, which):
        menu = self.region_menu if which == "region" else self.type_menu
        values = FILTER_REGIONS if which == "region" else FILTER_TYPES
        hidden = self.hidden_regions if which == "region" else self.hidden_types
        counts = Counter()
        for r in self.roms:
            if not in_tab(r.system, self.tab):
                continue
            if which == "region":
                counts.update(region_buckets(r.region))
            else:
                counts[rom_type(r)] += 1
        menu.delete(0, "end")
        menu.add_command(label="Show all", command=lambda: self._set_filter(which, set()))
        menu.add_command(label="Hide all", command=lambda: self._set_filter(which, set(values)))
        menu.add_separator()
        for v in values:
            var = tk.BooleanVar(value=v not in hidden)
            self._filter_vars[(which, v)] = var
            menu.add_checkbutton(label=f"{v}   ({counts[v]:,})" if self.roms else v,
                                 variable=var, command=lambda v=v: self._toggle_filter(which, v))

    def _toggle_filter(self, which, value):
        hidden = set(self.hidden_regions if which == "region" else self.hidden_types)
        hidden ^= {value}
        self._set_filter(which, hidden)

    def _set_filter(self, which, hidden):
        if which == "region":
            self.hidden_regions = set(hidden)
        else:
            self.hidden_types = set(hidden)
        self._update_filter_labels()
        self._update_sidebar()
        self.refresh()

    def _in_filter(self, system):
        f = self.system_filter
        return not f or (maker_of(system) == f[1:] if f.startswith("@") else system == f)

    def _update_tabs(self):
        """Game counts in the tab labels; tabs without games are greyed out."""
        counts = tab_counts(r.system for r in self.roms if self._visible_by_filters(r))
        # after a new scan, go back to the tab the user picked last if it has games now
        want = self.cfg.get("tab", TAB_ALL)
        if self.roms and self.tab != want and counts[want]:
            self._select_tab(want)
        elif self.roms and self.tab != TAB_ALL and not counts[self.tab]:
            self._select_tab(TAB_ALL)
        for name, fr in self._tab_frames.items():
            if not self.roms:
                self.tabs.tab(fr, text=name, state="normal")
                continue
            empty = name != TAB_ALL and not counts[name]
            self.tabs.tab(fr, text=f"{name}  ({counts[name]:,})",
                          state="disabled" if empty and name != self.tab else "normal")

    def _select_tab(self, name):
        self.tab = name
        self.system_filter = None
        self.tabs.select(self._tab_frames[name])

    def _on_tab_change(self, _e=None):
        try:
            name = self.tabs.tab(self.tabs.select(), "text").split("  (")[0]
        except tk.TclError:
            return
        if name not in TABS:
            return
        self._show_tab_tools(name)
        if name == self.tab and getattr(self, "_tabs_ready", False):
            return
        self._tabs_ready = True
        if name != self.tab:
            self.tab = name
            self.cfg["tab"] = name
            self.system_filter = None
        self._update_tabs()
        self._update_sidebar(tabs=False)
        self.refresh()

    def _show_tab_tools(self, name):
        """Maker-specific buttons: the NSP/XCI (Switch) tools only on the Nintendo tab, the
        PS5 tools (Send to PS5, Exploit Host) only on the Sony tab. Other tabs show neither."""
        want_sw, want_ps = switch_tools_on(name), name == TAB_PS5_TOOLS
        if want_sw != bool(self.compress_btn.winfo_manager()):
            if want_sw:
                self.compress_btn.pack(side="left", padx=(16, 0))
                self.nsz_btn.pack(side="left", padx=(8, 0))
                self.nca_btn.pack(side="right", padx=(0, 16))
            else:
                for b in self._switch_btns:
                    b.pack_forget()
        if want_ps != bool(self.ps5u_btn.winfo_manager()):
            if want_ps:
                self.ps5u_btn.pack(side="left", padx=(16, 0))
                self.exploit_btn.pack(side="left", padx=(8, 0))
                self.exploit_dl_btn.pack(side="left", padx=(16, 0))
            else:
                self.ps5u_btn.pack_forget()
                self.exploit_btn.pack_forget()
                self.exploit_dl_btn.pack_forget()
        tab = name if name in PAD_TABS else None
        if tab != self._pad_tab:
            self._pad_tab = tab
            if tab:
                self.pad_row.pack(fill="x", before=self.panels)
                self._show_pads([f"{PAD_TABS[tab]}: checking..."])
                self.refresh_pads()
            else:
                self.pad_row.pack_forget()

    def _update_sidebar(self, tabs=True):
        self._side_user = False  # the re-selection below is the app's, not a click
        self._update_ps_row()
        if tabs:
            self._update_tabs()
        counts = Counter(r.system for r in self.roms
                         if in_tab(r.system, self.tab) and self._visible_by_filters(r))
        makers = defaultdict(list)
        for name in counts:
            makers[maker_of(name)].append(name)
        f = self.system_filter
        if f and not (f[1:] in makers if f.startswith("@") else f in counts):
            self.system_filter = f = None
        self.side.delete(*self.side.get_children())
        self.side_title.config(text="Systems" if self.tab == TAB_ALL else f"{self.tab} systems")
        everything = ("All ROMs" if self.tab == TAB_ALL else f"All {self.tab}")
        self.side.insert("", "end", iid="__all__", text=f"{everything}   ({sum(counts.values()):,})")
        flat = len(makers) == 1 and self.tab in MAKER_TABS  # one maker: no maker level needed
        for mk in sorted(makers, key=lambda m: (m == "_Unknown", m.lower())):
            parent = ""
            if not flat:
                total = sum(counts[n] for n in makers[mk])
                label = "Unknown" if mk == "_Unknown" else mk
                parent = "mk:" + mk
                self.side.insert("", "end", iid=parent, text=f"{label}   ({total:,})", open=True)
            for name in sorted(makers[mk], key=str.lower):
                self.side.insert(parent, "end", iid="sys:" + name,
                                 text=f"{name}   ({counts[name]:,})")
        if not f or (f.startswith("@") and not self.side.exists("mk:" + f[1:])):
            self.system_filter = None
            self.side.selection_set("__all__")
        else:
            self.side.selection_set("mk:" + f[1:] if f.startswith("@") else "sys:" + f)

    def _on_side_select(self, _e=None):
        sel = self.side.selection()
        if not sel:
            return
        new = side_filter(sel[0])
        if new != self.system_filter:
            self.system_filter = new
            self.refresh()
        if self._side_user:
            # Picking "All", a maker or a system selects every game it lists, so Organize
            # and the other actions work on exactly that set.
            self._side_user = False
            self.select_all_listed()

    def _mark_side_user(self, _e=None):
        self._side_user = True

    def _on_side_release(self, e):
        """Clicking the entry that is already picked changes nothing, so Tk sends no select
        event: select its games again here (handy after picking a few by hand)."""
        if not self._side_user:
            return
        iid = self.side.identify_row(e.y)
        if (iid and iid in self.side.selection() and side_filter(iid) == self.system_filter
                and "indicator" not in self.side.identify_element(e.x, e.y)):
            self._side_user = False
            self.select_all_listed()

    def select_all_listed(self):
        """Select every game in the list (what the sidebar, tab, search and filters show)."""
        rows = self.tree.get_children()
        self.tree.selection_set(rows)
        if rows:
            self.tree.see(rows[0])

    def _fill_row_menu(self, tab):
        """(Re)build the right-click menu. The NSP/XCI (Switch) entries only show on the
        Nintendo tab, like the Switch buttons."""
        m = self.menu
        m.delete(0, "end")
        m.add_command(label="Assign system...", command=self.assign_system)
        m.add_command(label="Show in folder", command=self.show_in_folder)
        if switch_tools_on(tab):
            m.add_command(label="Switch: view contents (NxFileViewer)",
                          command=self.view_switch_contents)
            m.add_separator()
            for act, text in (("compress", "Switch: compress to NSZ / XCZ"),
                              ("decompress", "Switch: decompress to NSP / XCI"),
                              ("verify", "Switch: verify"), ("info", "Switch: show info")):
                m.add_command(label=text, command=lambda a=act: self.open_switch_tools(a))
            m.add_command(label="Switch: check NCA integrity / sort...",
                          command=self.open_nca_check)
        m.add_separator()
        m.add_command(label="PS5: send to PS5 (PS5Upload)...", command=self.open_ps5upload)
        m.add_command(label="PS4 / PS5: exploit host (jailbreak)...",
                      command=self.open_exploit_host)
        m.add_command(label="PS4 / PS5: download exploit host",
                      command=self.open_exploit_download)
        m.add_separator()
        m.add_command(label="Set cover from image file...", command=self.set_cover_from_file)
        m.add_command(label="Find cover", command=self.find_cover_now)
        m.add_command(label="Search cover...", command=self.search_cover)
        m.add_command(label="Remove cover", command=self.remove_cover)
        m.add_separator()
        m.add_command(label="Remove from list", command=self.remove_selected)

    def _on_right_click(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self._fill_row_menu(self.tab)
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _selected_roms(self):
        return [self.by_uid[int(i)] for i in self.tree.selection() if int(i) in self.by_uid]

    def _on_select(self, _e=None):
        sel = self._selected_roms()
        if len(sel) == 1:
            r = sel[0]
            text = r.system + (f": {r.note}" if r.note else "")
            if r.pkg and r.pkg.get("content_id"):
                text += f"  (content ID {r.pkg['content_id']})"
            self.detail_var.set(text)
            self._show_cover(r)
        else:
            self.detail_var.set(f"{len(sel)} ROMs selected" if sel else "")
            self._show_cover(None)

    # ---- actions: list editing -------------------------------------------
    def assign_system(self):
        sel = self._selected_roms()
        if not sel:
            messagebox.showinfo(APP_NAME, "Select one or more ROMs first.")
            return
        dlg = tk.Toplevel(self)
        dlg.title("Assign system")
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg.configure(bg=BG)
        frm = ttk.Frame(dlg, padding=18)
        frm.pack()
        ttk.Label(frm, text=f"Set the system for {len(sel)} ROM(s):").pack(anchor="w")
        combo = ttk.Combobox(frm, values=ALL_SYSTEMS, width=36)
        combo.pack(pady=10)
        combo.focus_set()
        result = {}

        def ok(_e=None):
            v = combo.get().strip()
            if v:
                result["v"] = v
                dlg.destroy()

        row = ttk.Frame(frm)
        row.pack(anchor="e")
        ttk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        ttk.Button(row, text="Apply", style="Accent.TButton", command=ok).pack(side="left")
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.wait_visibility()
        dlg.grab_set()
        self.wait_window(dlg)
        if "v" in result:
            for r in sel:
                r.system, r.how, r.note = result["v"], "Manual", "set by you"
            self._update_sidebar()
            self.refresh()

    def remove_selected(self):
        sel = {r.uid for r in self._selected_roms()}
        if not sel:
            return
        self.roms = [r for r in self.roms if r.uid not in sel]
        for u in sel:
            self.by_uid.pop(u, None)
        self._update_sidebar()
        self.refresh()

    def show_in_folder(self):
        sel = self._selected_roms()
        if sel:
            self._open_folder(sel[0].path.parent)

    def _open_folder(self, folder):
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Couldn't open the folder:\n{e}")

    def _nxfv_path(self) -> str:
        return (self.cfg.get("nxfv") or {}).get("path", "")

    def _locate_nxfv(self):
        """Ask where NxFileViewer.exe is (or open its download page). Returns a path or None."""
        ans = messagebox.askyesnocancel(
            APP_NAME,
            "NxFileViewer wasn't found.\n\n"
            "It's a free Windows app (GPL-3.0, needs the .NET 8 Desktop Runtime) that "
            "browses NSP / NSZ / XCI / XCZ contents. It also needs your own prod.keys "
            "(next to the .exe or in %UserProfile%\\.switch).\n\n"
            "Yes: locate NxFileViewer.exe\nNo: open the download page")
        if ans is None:
            return None
        if ans is False:
            webbrowser.open(NXFV_URL)
            return None
        exe = filedialog.askopenfilename(
            title="Locate NxFileViewer.exe",
            filetypes=[("NxFileViewer", "NxFileViewer*"), ("Programs", "*.exe"), ("All files", "*")])
        if not exe:
            return None
        self.cfg["nxfv"] = {"path": exe}
        self._save_config()
        return exe

    def view_switch_contents(self):
        files = switch_files(r.path for r in self._selected_roms())
        if not files:
            messagebox.showinfo(APP_NAME, "Select one or more Switch files (.nsp .nsz .xci .xcz) first.")
            return
        saved = self._nxfv_path()
        exe = find_nxfv(saved)
        if not exe:
            if saved:  # remembered path went away: forget it and look again
                self.cfg.pop("nxfv", None)
                exe = find_nxfv()
            exe = exe or self._locate_nxfv()
            if not exe:
                return
        if len(files) > NXFV_MAX_WINDOWS and not messagebox.askyesno(
                APP_NAME, f"Open the first {NXFV_MAX_WINDOWS} of {len(files)} files "
                          "(one NxFileViewer window each)?"):
            return
        for f in files[:NXFV_MAX_WINDOWS]:
            cmd = nxfv_command(exe, f)
            if cmd is None:
                messagebox.showerror(
                    APP_NAME, "NxFileViewer is a Windows program. On this system it needs Wine "
                              "(with the .NET 8 Desktop Runtime installed in it), and 'wine' "
                              "wasn't found on PATH.")
                return
            try:
                subprocess.Popen(cmd, cwd=str(Path(exe).parent))
            except OSError as e:
                messagebox.showerror(APP_NAME, f"Couldn't start NxFileViewer:\n{e}")
                return

    # ---- actions: scan ----------------------------------------------------
    def scan(self):
        if self.busy:
            return
        text = self.src_var.get().strip()
        root = Path(text).expanduser() if text else None
        if not root or not root.is_dir():
            messagebox.showwarning(APP_NAME, "Please choose a valid ROMs folder first.")
            return
        self._save_config()
        self._set_busy(True, "Scanning...", indeterminate=True)
        recursive, deep = self.recursive_var.get(), self.deep_var.get()

        def work():
            try:
                roms = scan_folder(root, recursive,
                                   lambda n: self.q.put(("scan_progress", n)), deep,
                                   lambda i, t: self.q.put(("scan_stage", i, t)), self.cancel)
                self.q.put(("scan_done", roms, None))
            except Cancelled:
                self.q.put(("scan_stopped",))
            except Exception as e:
                self.q.put(("scan_done", [], str(e)))

        threading.Thread(target=work, daemon=True).start()

    def start_dup_scan(self):
        if self.busy or not self.roms:
            if not self.roms:
                messagebox.showinfo(APP_NAME, "Scan a folder first.")
            return
        self._set_busy(True, "Looking for duplicates...")

        def work():
            ok = find_duplicates(self.roms, lambda d, t: self.q.put(("dup_progress", d, t)),
                                 self.cancel)
            self.q.put(("dup_done",) if ok else ("dup_stopped",))

        threading.Thread(target=work, daemon=True).start()

    # ---- actions: organize / undo ----------------------------------------
    def organize(self):
        if self.busy:
            return
        dest = self._dest_path()
        if not self.roms:
            messagebox.showinfo(APP_NAME, "Scan a folder first.")
            return
        if not dest:
            messagebox.showwarning(APP_NAME, "Please choose a library folder (where sorted ROMs will go).")
            return
        src_text = self.src_var.get().strip()
        source_root = Path(src_text).expanduser() if src_text else dest

        selected = self._selected_roms()
        visible = [self.by_uid[int(i)] for i in self.tree.get_children()]
        targets, scope = (selected, "selected") if selected else (visible, "listed")
        planner = self._make_planner()
        prof = self.profile_var.get()
        plan, skipped = [], 0
        for r in targets:
            rel = planner.rel_dir(r)
            if rel is None:
                skipped += 1
            else:
                plan.append((r, rel, planner.file_name(r), planner.snes_fix(r)))
        if not plan:
            messagebox.showinfo(APP_NAME, "Nothing to organize for this device and these options.")
            return
        if prof != PROFILE_GENERIC and not dest.is_dir():
            messagebox.showwarning(APP_NAME, "The SD card folder wasn't found. Is the card inserted?")
            return

        mode = self.mode_var.get()
        msg = f"{mode.capitalize()} {len(plan):,} {scope} ROM(s) into:\n{dest}\n"
        hidden = sum(1 for r in self.roms
                     if in_tab(r.system, self.tab) and not self._visible_by_filters(r))
        if hidden and scope == "listed":
            msg += f"\n{hidden:,} ROM(s) hidden by the region / type filters are left as they are.\n"
        others = sum(1 for r in self.roms if not in_tab(r.system, self.tab))
        if others and scope == "listed":
            msg += (f"\nOnly the {self.tab} tab is organized: {others:,} ROM(s) on other tabs "
                    "are left as they are (use the All tab for everything).\n")
        unknown = sum(1 for r, *_ in plan if r.system == "Unknown")
        if unknown:
            msg += f"\n{unknown} with an unknown system will go to '_Unknown'."
        if skipped:
            msg += f"\n{skipped} will be skipped (duplicates, unknown or unsupported)."
        if planner.arcade and prof == PROFILE_GENERIC and any(
                r.system == ARCADE for r, *_ in plan):
            msg += ("\n\nArcade sets keep their zip names. MAME and FBNeo only look in their "
                    "ROM folders: add the new subfolders to MAME's rompath, and keep BIOS and "
                    "parent zips where a split / merged set can find them.")
        if prof != PROFILE_GENERIC:
            warned = sum(1 for r, *_ in plan if planner.warning(r))
            if warned:
                msg += f"\n{warned} have a warning (see the Status column) and may not load."
        if prof == PROFILE_POCKET and not planner.card["is_card"]:
            msg += "\n\nNote: no Assets/ or Cores/ folder was found there - is that the root of the Pocket's SD card?"
        if prof == PROFILE_SC64 and mode == "move" and self.saves_var.get() and \
                (dest == source_root or dest in source_root.parents):
            msg += "\n\nSaves in 'saves' folders next to the ROMs will be moved along with them."
        if prof == PROFILE_DUO and not (dest / "Assets").is_dir():
            msg += ("\n\nNote: no Assets folder found there - is that the root of the Duo's SD card? "
                    "Assets/pce/common will be created.")
        if prof == PROFILE_SD2SNES and mode == "move" and (dest == source_root or dest in source_root.parents):
            msg += "\n\nSaves, MSU-1 files and cheats next to the ROMs will be moved along with them."
        if prof == PROFILE_SWITCH and not planner.card.get("switch"):
            msg += ("\n\nNote: no /atmosphere folder there - is that the root of the Switch's "
                    "SD card?")
        if prof in JB_LAYOUTS and prof not in (PROFILE_SC64, PROFILE_SD2SNES, PROFILE_SWITCH):
            if planner.card.get("exists"):
                missing = sorted({rel.parts[0] for _r, rel, *_ in plan
                                  if rel.parts[0] not in planner.card["dirs"]
                                  and rel.parts[0] != "_Duplicates"})
                if missing:
                    msg += ("\n\nFolders not on the card yet (they'll be created): "
                            + ", ".join(missing) + ". If they should come from the jailbreak "
                            "ZIP, extract it to the card first so the names match.")
            if mode == "move" and (dest == source_root or dest in source_root.parents):
                msg += ("\n\nBack up your saves first - I couldn't verify how this firmware "
                        "keeps saves with moved ROMs.")
        n_deint = sum(1 for p in plan if p[3] == "deinterleave")
        n_ren = sum(1 for p in plan if p[3] == "rename")
        if n_deint or n_ren:
            parts = ([f"{n_deint:,} interleaved (MGD) SNES file(s) will be written as plain .sfc"]
                     if n_deint else []) + \
                    ([f"{n_ren:,} .mgd file(s) will be renamed to .sfc"] if n_ren else [])
            msg += "\n\n" + "; ".join(parts) + "."
        n_arch = sum(1 for r, *_ in plan if r.path.suffix.lower() in ARCHIVE_EXT)
        if self.extract_var.get() and n_arch:
            msg += f"\n\n{n_arch:,} archive(s) will be extracted into their folders"
            if self.delarch_var.get() and mode == "move":
                msg += " and then DELETED (Undo removes the extracted files but can't bring the archives back)"
            msg += "."
        if self.inplace_var.get():
            msg += "\n\nThe library is being reorganized in place."
        msg += "\n\nYou can undo this afterwards. Continue?"
        if not messagebox.askyesno(APP_NAME, msg):
            return

        self._save_config()
        self._last_mode = mode
        self._set_busy(True, "Organizing...")
        threading.Thread(
            target=organize_worker,
            args=(plan, mode, dest, source_root, self.prune_var.get(),
                  "sd2snes" if prof == PROFILE_SD2SNES else
                  (("sc64" if prof == PROFILE_SC64 else prof == PROFILE_POCKET)
                   if self.saves_var.get() else False),
                  self.q, prof in JB_LAYOUTS,
                  self.savedirs_var.get() and prof == PROFILE_SC64,
                  self.extract_var.get(), self.extract_var.get() and self.delarch_var.get(),
                  self.cancel),
            daemon=True).start()

    def undo(self):
        if self.busy or not UNDO_FILE.exists():
            return
        try:
            data = json.loads(UNDO_FILE.read_text())
        except (OSError, ValueError):
            messagebox.showerror(APP_NAME, "The undo history is unreadable.")
            return
        n = len(data.get("entries", []))
        if not messagebox.askyesno(APP_NAME, f"Undo the last operation ({n:,} file(s))?"):
            return
        self._set_busy(True, "Undoing...")
        threading.Thread(target=undo_worker, args=(data, self.q, self.cancel), daemon=True).start()

    def export_csv(self):
        rows = [self.by_uid[int(i)] for i in self.tree.get_children() if int(i) in self.by_uid]
        if not rows:
            messagebox.showinfo(APP_NAME, "Nothing to export yet." if not self.roms else
                                "Nothing is listed: check the search, system, region and "
                                "type filters.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="roms.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["File", "Path", "System", "Identified by", "Note", "Region",
                            "Region from", "Size (bytes)", "Duplicate of", "Title", "Title ID", "Content ID",
                            "Package type", "Version", "Type"])
                for r in sorted(rows, key=lambda r: (r.system, r.path.name.lower())):
                    pk = r.pkg or {}
                    w.writerow([r.path.name, str(r.path), r.system, r.how, r.note, r.region,
                                getattr(r, "region_how", ""), r.size, r.dup_of, pk.get("title", ""), pk.get("title_id", ""),
                                pk.get("content_id", ""), pk.get("kind", ""),
                                pk.get("version", ""), rom_type(r)])
            self.status_var.set(f"Exported {len(rows):,} listed row(s) to {path}")
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't write the file:\n{e}")

    # ---- Nintendo Switch: NSZ / XCZ (nsz) ----------------------------------
    def _nsz_opts(self) -> dict:
        o = {"nsz_path": "", "keys": "", "out_dir": "", "level": 18, "mode": "auto",
             "block_size": 20, "long": False, "threads": 0, "keep": False,
             "verify": True, "overwrite": False, "delete_source": False}
        saved = dict(self.cfg.get("nsz", {}))
        if "mode" not in saved and "block" in saved:  # settings from before the mode menu
            saved["mode"] = "block" if saved["block"] else "auto"
        saved.pop("block", None)
        o.update(saved)
        return o

    def _switch_targets(self, action=None):
        """Selected Switch files, or every Switch file shown in the list."""
        sel = self._selected_roms()
        pool = sel or [self.by_uid[int(i)] for i in self.tree.get_children()
                       if int(i) in self.by_uid]
        paths = [r.path for r in pool if r.path.suffix.lower() in SWITCH_EXT]
        if action:
            paths = [p for p in paths if nsz_applies(p, action)]
        return paths, bool(sel)

    def open_switch_tools(self, action=None):
        """Settings + actions for nsz. With an action (right-click menu) and everything
        already set up, run it straight away."""
        if self.busy:
            return
        opts = self._nsz_opts()
        if action and nsz_command(opts["nsz_path"]) and (
                action == "info" or find_keys(opts["keys"])):
            self.run_nsz_action(action, opts)
            return
        dlg = tk.Toplevel(self)
        dlg.title("Nintendo Switch - NSZ / XCZ")
        dlg.transient(self)
        dlg.configure(bg=BG)
        frm = ttk.Frame(dlg, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Compress NSP/XCI to NSZ/XCZ and back with nsz (nicoboss/nsz). "
                  "Uses your own prod.keys dumped from your Switch.",
                  style="Muted.TLabel", wraplength=560).grid(row=0, column=0, columnspan=3,
                                                             sticky="w", pady=(0, 12))
        v = {k: tk.StringVar(value=str(opts[k])) for k in ("nsz_path", "keys", "out_dir")}
        level = tk.IntVar(value=int(opts["level"]))
        flags = {k: tk.BooleanVar(value=bool(opts[k]))
                 for k in ("long", "keep", "verify", "overwrite", "delete_source")}
        status = {k: tk.StringVar() for k in ("nsz", "keys", "files")}

        def update(*_a):
            cmd = nsz_command(v["nsz_path"].get().strip())
            status["nsz"].set(("Found: " + " ".join(cmd[-1:] if len(cmd) < 3 else ["Python package"]))
                              if cmd else "Not found - install it or pick the nsz program")
            k = find_keys(v["keys"].get().strip())
            status["keys"].set(f"Using {k}" if k else
                               "Not found - needed for everything except Info")
            paths, sel = self._switch_targets()
            status["files"].set(
                f"{len(paths):,} {'selected' if sel else 'listed'} Switch file(s): "
                f"{sum(p.suffix.lower() in NSZ_PLAIN for p in paths):,} NSP/XCI, "
                f"{sum(p.suffix.lower() in NSZ_PACKED for p in paths):,} NSZ/XCZ"
                if paths else "No Switch files in the list - scan a folder with .nsp/.xci/.nsz/.xcz")

        def pick_file(var, title, types):
            f = filedialog.askopenfilename(parent=dlg, title=title, filetypes=types)
            if f:
                var.set(f)

        def pick_dir(var):
            d = filedialog.askdirectory(parent=dlg, initialdir=var.get() or str(Path.home()))
            if d:
                var.set(d)

        rows = [
            ("nsz program", "nsz_path", lambda: pick_file(
                v["nsz_path"], "Pick nsz", [("nsz", "nsz*"), ("All files", "*")]), "nsz"),
            ("Keys file", "keys", lambda: pick_file(
                v["keys"], "Pick prod.keys", [("Keys", "*.keys *.txt"), ("All files", "*")]), "keys"),
            ("Output folder", "out_dir", lambda: pick_dir(v["out_dir"]), None),
        ]
        r = 1
        for label, key, browse, st in rows:
            ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w", padx=(0, 12), pady=(6, 0))
            ttk.Entry(frm, textvariable=v[key], width=50).grid(row=r, column=1, sticky="ew", pady=(6, 0))
            ttk.Button(frm, text="Browse...", command=browse).grid(row=r, column=2, padx=(8, 0), pady=(6, 0))
            r += 1
            text = status[st] if st else None
            if text is not None:
                ttk.Label(frm, textvariable=text, style="Muted.TLabel").grid(
                    row=r, column=1, sticky="w")
            else:
                ttk.Label(frm, text="Empty = next to each file", style="Muted.TLabel").grid(
                    row=r, column=1, sticky="w")
            r += 1
            v[key].trace_add("write", update)
        install = ttk.Button(frm, text="Install nsz (pip)", command=lambda: (
            dlg.destroy(), self.install_nsz()))
        install.grid(row=2, column=2, padx=(8, 0))

        # -- compression settings (what nsz offers: level, solid/block, block size,
        #    long distance, threads, keep)
        comp = ttk.LabelFrame(frm, text="Compression", padding=10)
        comp.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        comp.columnconfigure(1, weight=1)
        ttk.Label(comp, text="Level").grid(row=0, column=0, sticky="w", padx=(0, 10))
        lrow = ttk.Frame(comp)
        lrow.grid(row=0, column=1, sticky="w")
        ttk.Spinbox(lrow, from_=1, to=22, textvariable=level, width=4).pack(side="left")
        for name, lv in NSZ_LEVEL_PRESETS:
            ttk.Button(lrow, text=f"{name} ({lv})", command=lambda lv=lv: level.set(lv)
                       ).pack(side="left", padx=(8, 0))
        level_note = tk.StringVar()
        ttk.Label(comp, textvariable=level_note, style="Muted.TLabel").grid(
            row=1, column=1, sticky="w", pady=(2, 6))

        def on_level(*_a):
            try:
                level_note.set(f"Level {int(level.get())}: "
                               + nsz_level_note(max(1, min(22, int(level.get())))))
            except (tk.TclError, ValueError):
                level_note.set("Pick a level from 1 to 22.")
        level.trace_add("write", on_level)
        on_level()

        ttk.Label(comp, text="Mode").grid(row=2, column=0, sticky="w", padx=(0, 10))
        mrow = ttk.Frame(comp)
        mrow.grid(row=2, column=1, sticky="w")
        mode_var = tk.StringVar(value=NSZ_MODES[nsz_mode(opts)])
        mode_box = ttk.Combobox(mrow, textvariable=mode_var, values=list(NSZ_MODES.values()),
                                state="readonly", width=30)
        mode_box.pack(side="left")
        ttk.Label(mrow, text="Block size").pack(side="left", padx=(14, 6))
        bs_var = tk.StringVar(value=NSZ_BLOCK_SIZES.get(int(opts.get("block_size") or 20), "1 MB"))
        bs_box = ttk.Combobox(mrow, textvariable=bs_var, values=list(NSZ_BLOCK_SIZES.values()),
                              state="readonly", width=8)
        bs_box.pack(side="left")

        def on_mode(*_a):
            bs_box.configure(state="disabled" if mode_var.get() == NSZ_MODES["solid"]
                             else "readonly")
        mode_var.trace_add("write", on_mode)
        on_mode()

        ttk.Label(comp, text="Threads").grid(row=3, column=0, sticky="w", padx=(0, 10), pady=(6, 0))
        trow = ttk.Frame(comp)
        trow.grid(row=3, column=1, sticky="w", pady=(6, 0))
        threads = tk.IntVar(value=int(opts.get("threads") or 0))
        ttk.Spinbox(trow, from_=0, to=max(64, os.cpu_count() or 1), textvariable=threads,
                    width=4).pack(side="left")
        ttk.Label(trow, text="0 = auto (all cores for block, 3 for solid)",
                  style="Muted.TLabel").pack(side="left", padx=(8, 0))
        crow = ttk.Frame(comp)
        crow.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        for key, text in (("long", "Long distance (smaller, more RAM)"),
                          ("keep", "Keep everything (bit-identical, full verify)")):
            ttk.Checkbutton(crow, text=text, variable=flags[key]).pack(side="left", padx=(0, 14))
        ttk.Label(comp, text="Solid gives the smallest NSZ. Block is a bit bigger but uses all "
                  "cores and can be read without decompressing; nsz uses it for XCZ by default.",
                  style="Muted.TLabel", wraplength=540).grid(row=5, column=0, columnspan=2,
                                                             sticky="w", pady=(6, 0))
        r += 1

        opt = ttk.Frame(frm)
        opt.grid(row=r, column=0, columnspan=3, sticky="w", pady=(10, 0))
        for key, text in (("verify", "Verify after compressing"),
                          ("overwrite", "Overwrite existing"),
                          ("delete_source", "Delete originals after success")):
            ttk.Checkbutton(opt, text=text, variable=flags[key]).pack(side="left", padx=(0, 14))
        r += 1
        ttk.Label(frm, textvariable=status["files"]).grid(row=r, column=0, columnspan=3,
                                                          sticky="w", pady=(12, 0))
        r += 1
        update()

        def go(act):
            try:
                lvl = max(1, min(22, int(level.get())))
            except (tk.TclError, ValueError):
                lvl = 18
            try:
                thr = max(0, int(threads.get()))
            except (tk.TclError, ValueError):
                thr = 0
            mode = next((k for k, t in NSZ_MODES.items() if t == mode_var.get()), "auto")
            bs = next((e for e, t in NSZ_BLOCK_SIZES.items() if t == bs_var.get()), 20)
            new = {k: var.get().strip() for k, var in v.items()}
            new.update({k: var.get() for k, var in flags.items()}, level=lvl, mode=mode,
                       block_size=bs, threads=thr)
            self.cfg["nsz"] = new
            self._save_config()
            dlg.destroy()
            if act:
                self.run_nsz_action(act, self._nsz_opts())

        btns = ttk.Frame(frm)
        btns.grid(row=r, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(btns, text="Close", command=lambda: go(None)).pack(side="right")
        for act, text in (("info", "Info"), ("quick_verify", "Quick verify"),
                          ("verify", "Verify"), ("decompress", "Decompress"),
                          ("compress", "Compress")):
            ttk.Button(btns, text=text, command=lambda a=act: go(a),
                       style="Accent.TButton" if act == "compress" else "TButton"
                       ).pack(side="right", padx=(0, 8))
        dlg.bind("<Escape>", lambda e: go(None))
        dlg.protocol("WM_DELETE_WINDOW", lambda: go(None))

    def run_nsz_action(self, action, opts):
        if self.busy:
            return
        cmd = nsz_command(opts.get("nsz_path", ""))
        if not cmd:
            messagebox.showwarning(APP_NAME, NSZ_INSTALL_HINT)
            return
        paths, _sel = self._switch_targets(action)
        if not paths:
            want = {"compress": "NSP/XCI", "decompress": "NSZ/XCZ"}.get(action, "Switch")
            messagebox.showinfo(APP_NAME, f"No {want} files to work on. Scan a folder, "
                                "then select files (or show them all).")
            return
        keys = find_keys(opts.get("keys", ""))
        if not keys and action != "info":
            messagebox.showwarning(APP_NAME, "nsz needs your Switch keys (prod.keys, dumped "
                                   "from your own console with Lockpick_RCM).\nPick the file "
                                   "in the Switch window, or put it in ~/.switch/.")
            return
        if action != "info" and opts.get("delete_source") and action in ("compress", "decompress"):
            if not messagebox.askyesno(APP_NAME, f"Delete the {len(paths):,} original file(s) "
                                       "after each one is written successfully?\nThis can't be undone."):
                return
        run = dict(opts, keys=str(keys) if keys else "")
        self._set_busy(True, f"{NSZ_ACTIONS[action][1]} {len(paths):,} file(s) with nsz...")
        threading.Thread(target=nsz_worker, args=(action, paths, run, self.q, self.cancel, cmd),
                         daemon=True).start()

    # ---- Nintendo Switch: NCA integrity check + sort -------------------------
    def _nca_opts(self) -> dict:
        o = {"sort": False, "mode": "move", "dest": ""}
        o.update(self.cfg.get("nca_check", {}))
        return o

    def open_nca_check(self):
        """Check NSP / XCI (and NSZ / XCZ headers) for modified or corrupted NCAs, then
        optionally sort them into Original / Modified or corrupted folders."""
        if self.busy:
            return
        opts = self._nca_opts()
        dlg = tk.Toplevel(self)
        dlg.title("Nintendo Switch - NCA integrity")
        dlg.transient(self)
        dlg.configure(bg=BG)
        frm = ttk.Frame(dlg, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Checks every NCA against Nintendo's signature and the hashes "
                  "in the game's own metadata (CNMT), with your prod.keys. Files that pass "
                  "everything are Original; an edited header or an extra NCA is Modified; "
                  "a wrong hash, a wrong size, a missing NCA or a cut-short file is "
                  "Corrupted. NSZ / XCZ: only headers and the CNMT can be checked (use "
                  "Verify in Switch NSZ... for their contents).",
                  style="Muted.TLabel", wraplength=560, justify="left").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        paths, sel = self._switch_targets()
        paths = [p for p in paths if p.suffix.lower() in NCA_CHECK_EXT]
        keys = find_keys(self._nsz_opts()["keys"])
        ttk.Label(frm, text=(f"{len(paths):,} {'selected' if sel else 'listed'} Switch file(s)"
                             if paths else "No Switch files in the list - scan a folder with "
                             ".nsp/.xci/.nsz/.xcz"), style="Muted.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(frm, text=f"Keys: {keys}" if keys else "Keys: not found - pick prod.keys in "
                  "Switch NSZ settings", style="Muted.TLabel").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(0, 10))
        sort_var = tk.BooleanVar(value=bool(opts["sort"]))
        mode_var = tk.StringVar(value=opts["mode"] if opts["mode"] in ("move", "copy") else "move")
        dest_var = tk.StringVar(value=opts["dest"])
        box = ttk.LabelFrame(frm, text="Sort after checking", padding=10)
        box.grid(row=3, column=0, columnspan=3, sticky="ew")
        box.columnconfigure(1, weight=1)
        ttk.Checkbutton(box, text=f"Put originals in \"{NCA_SORT_DIRS[NCA_ORIGINAL]}\" and the "
                        f"rest in \"{NCA_SORT_DIRS[NCA_MODIFIED]}\"", variable=sort_var).grid(
            row=0, column=0, columnspan=3, sticky="w")
        mrow = ttk.Frame(box)
        mrow.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Radiobutton(mrow, text="Move", value="move", variable=mode_var).pack(side="left")
        ttk.Radiobutton(mrow, text="Copy", value="copy", variable=mode_var).pack(
            side="left", padx=(12, 0))
        ttk.Label(box, text="Into").grid(row=2, column=0, sticky="w", pady=(6, 0), padx=(0, 10))
        ttk.Entry(box, textvariable=dest_var, width=46).grid(row=2, column=1, sticky="ew",
                                                             pady=(6, 0))

        def pick():
            d = filedialog.askdirectory(parent=dlg, initialdir=dest_var.get() or str(Path.home()))
            if d:
                dest_var.set(d)
        ttk.Button(box, text="Browse...", command=pick).grid(row=2, column=2, padx=(8, 0),
                                                            pady=(6, 0))
        ttk.Label(box, text="Empty = next to each file. Files that couldn't be fully checked "
                  "stay where they are. Undo puts moved files back.",
                  style="Muted.TLabel", wraplength=520, justify="left").grid(
            row=3, column=1, columnspan=2, sticky="w")

        def go(start):
            self.cfg["nca_check"] = {"sort": sort_var.get(), "mode": mode_var.get(),
                                     "dest": dest_var.get().strip()}
            self._save_config()
            dlg.destroy()
            if start:
                self.run_nca_check(paths, keys, self.cfg["nca_check"])

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=3, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="Close", command=lambda: go(False)).pack(side="right")
        ttk.Button(btns, text="Check", style="Accent.TButton", command=lambda: go(True),
                   state="normal" if paths else "disabled").pack(side="right", padx=(0, 8))
        dlg.bind("<Escape>", lambda e: go(False))
        dlg.protocol("WM_DELETE_WINDOW", lambda: go(False))

    def run_nca_check(self, paths, keys, opts):
        if self.busy or not paths:
            return
        if not keys:
            messagebox.showwarning(APP_NAME, "The NCA check needs your Switch keys (prod.keys, "
                                   "dumped from your own console with Lockpick_RCM).\nPick the "
                                   "file in Switch NSZ settings, or put it in ~/.switch/.")
            return
        self._nca_run = dict(opts)
        self._set_busy(True, f"Checking NCAs in {len(paths):,} file(s)...")
        threading.Thread(target=nca_check_worker, args=(paths, str(keys), self.q, self.cancel),
                         daemon=True).start()

    def _nca_done(self, results, stopped):
        counts = Counter(r.verdict for r in results)
        summary = (("Stopped. " if stopped else "") + f"Checked {len(results):,} file(s): "
                   + ", ".join(f"{counts[v]:,} {v.lower()}" for v in
                               (NCA_ORIGINAL, NCA_MODIFIED, NCA_CORRUPTED, NCA_UNCHECKED)
                               if counts[v]) + ".")
        self._set_busy(False, summary)
        if results:
            order = {NCA_MODIFIED: 0, NCA_CORRUPTED: 1, NCA_UNCHECKED: 2, NCA_ORIGINAL: 3}
            self._show_text("NCA integrity", summary + "\n\nOriginal = every NCA signature and "
                            "hash checks out against Nintendo's data.\nIt can't prove the "
                            "ticket, certificate or non-NCA files are untouched.\n\n" +
                            "\n\n".join(r.report() for r in sorted(
                                results, key=lambda r: (order.get(r.verdict, 9),
                                                        r.path.name.lower()))),
                            wrap="word")
        opts = getattr(self, "_nca_run", {}) or {}
        if stopped or not opts.get("sort"):
            return
        plan = nca_sort_plan(results, opts.get("dest") or None)
        if not plan:
            messagebox.showinfo(APP_NAME, summary + "\n\nNothing to sort.")
            return
        verb = "Moving" if opts.get("mode") == "move" else "Copying"
        self._set_busy(True, f"{verb} {len(plan):,} checked file(s)...")
        threading.Thread(target=nca_sort_worker,
                         args=(plan, opts.get("mode", "move"), self.q, self.cancel),
                         daemon=True).start()

    # ---- Controller status (maker tabs) ----------------------------------------------------
    def _show_pads(self, texts):
        """One label per text."""
        while len(self.pad_lbls) > len(texts):
            self.pad_lbls.pop().destroy()
        while len(self.pad_lbls) < len(texts):
            lbl = ttk.Label(self.pad_box, style="CardMuted.TLabel", cursor="hand2")
            lbl.bind("<Button-1>", lambda e: self.refresh_pads())
            self.pad_lbls.append(lbl)
        for lbl, text in zip(self.pad_lbls, texts):
            lbl.config(text=text)
        self._layout_pads()

    def _layout_pads(self):
        """As many controllers side by side as fit, the others on the next lines."""
        if not self.pad_lbls:
            return
        widest = max(lbl.winfo_reqwidth() for lbl in self.pad_lbls) + 24
        cols = max(1, self.pad_box.winfo_width() // widest)
        for i, lbl in enumerate(self.pad_lbls):
            lbl.grid(row=i // cols, column=i % cols, sticky="w", padx=(0, 24))

    def _in_background(self, fn, done):
        """Run fn() in a thread, then done(result) on the UI thread."""
        box = []
        threading.Thread(target=lambda: box.append(fn()), daemon=True).start()

        def wait():
            if box:
                done(box[0])
            else:
                self.after(150, wait)

        self.after(150, wait)

    def refresh_pads(self):
        """Look for the open tab's controllers in a worker thread (opening HID devices can take
        a moment) and show them; repeats every PAD_REFRESH_MS while such a tab is open."""
        if self._pad_job is not None:
            self.after_cancel(self._pad_job)
            self._pad_job = None
        tab = self._pad_tab
        if tab is None or self._pad_busy:
            return  # no such tab open: stop checking
        self._pad_busy = True

        def work():
            try:
                return controller_statuses(tab)
            except Exception as e:  # never let the check take the app down
                return [ControllerStatus(title=PAD_TABS[tab],
                                         note=f"check failed ({e.__class__.__name__})")]

        def done(pads):
            self._pad_busy = False
            if tab != self._pad_tab:  # another tab was opened meanwhile: check that one
                self.refresh_pads()
                return
            self._show_pads([p.short() for p in pads] or [f"{PAD_TABS[tab]}: none connected"])
            self._pad_job = self.after(PAD_REFRESH_MS, self.refresh_pads)

        self._in_background(work, done)

    def copy_pad_details(self):
        """Put controller_report() on the clipboard."""
        def work():
            try:
                return controller_report()
            except Exception as e:
                return f"Controller check failed: {e!r}"

        def done(text):
            self.clipboard_clear()
            self.clipboard_append(text)
            self.pad_copy.config(text="Copied")
            self.after(2000, lambda: self.pad_copy.config(text="Copy details"))

        self._in_background(work, done)

    # ---- PS5Upload (Sony tab) ------------------------------------------------------------
    def _ps5u_opts(self) -> dict:
        o = {"engine": PS5U_ENGINE, "console": "", "app": "", "pkg_level": PS5U_PKG_LEVEL,
             "pkg_out": "", "pkg_install": True}
        o.update({k: v for k, v in dict(self.cfg.get("ps5upload", {})).items() if k in o})
        return o

    def _ps5u_targets(self):
        """Selected PS4 / PS5 packages, or every one shown in the list.
        Returns (packages, from_selection, other_files_skipped)."""
        sel = self._selected_roms()
        pool = sel or [self.by_uid[int(i)] for i in self.tree.get_children()
                       if int(i) in self.by_uid]
        roms = [r for r in pool if ps5u_installable(r)]
        return roms, bool(sel), len(pool) - len(roms)

    def _launch_ps5upload(self, saved: str):
        exe = find_ps5upload(saved) or find_ps5upload()
        if not exe:
            if messagebox.askyesno(APP_NAME, "PS5Upload wasn't found.\n\nIt's a free app "
                                   "(GPL-3.0) by phantomptr. Open its download page?"):
                webbrowser.open(PS5U_URL)
            return None
        cmd = (["open", exe] if sys.platform == "darwin" and exe.endswith(".app") else [exe])
        try:
            subprocess.Popen(cmd, cwd=str(Path(exe).parent))
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't start PS5Upload:\n{e}")
            return None
        return exe

    def _exploit_opts(self) -> dict:
        o = {"app": "", "ip": "", "guide_site": "", "allow_updates": False,
             "allow_game_updates": False, "extra": ""}
        o.update({k: v for k, v in dict(self.cfg.get("exploithost", {})).items() if k in o})
        return o

    def _launch_exploit_host(self, saved: str, opts: dict):
        exe = find_exploit_host(saved) or find_exploit_host()
        if not exe:
            if messagebox.askyesno(APP_NAME, "The exploit host wasn't found.\n\nIt's "
                                   "ps-exploit-host-full.exe, the offline PS4 / PS5 exploit "
                                   "host by soniciso1 (github.com/soniciso1/poopicker). Open "
                                   "its download page?"):
                webbrowser.open(EXPLOIT_HOST_DOWNLOAD_URL)
            return None
        try:
            subprocess.Popen(exploit_host_cmd(exe, opts), cwd=str(Path(exe).parent))
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't start the exploit host:\n{e}")
            return None
        return exe

    def open_exploit_download(self):
        """Open the exploit host's download page (its GitHub releases) in the browser."""
        webbrowser.open(EXPLOIT_HOST_DOWNLOAD_URL)

    def open_exploit_host(self):
        """Launch the user's own PS4 / PS5 exploit host (soniciso1/poopicker)."""
        if self.busy:
            return
        opts = self._exploit_opts()
        dlg = tk.Toplevel(self)
        dlg.title("Sony - PS4 / PS5 Exploit Host")
        dlg.transient(self)
        dlg.configure(bg=BG)
        frm = ttk.Frame(dlg, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        intro = ttk.Frame(frm)
        intro.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 12))
        ttk.Label(intro, text="The exploit host (ps-exploit-host-full.exe, "
                  "github.com/soniciso1/poopicker) jailbreaks a PS4 / PS5 you own. It runs an "
                  "offline DNS + HTTP/HTTPS server on this PC with the exploit sites built in, "
                  "and blocks firmware-update hosts so an update can't wipe the jailbreak. "
                  "roms-manager only starts your own copy - it bundles none of it.\n\n"
                  "To use it: start the host here (run it as administrator so it can use "
                  "ports 53/80/443), set the console's DNS - primary and secondary - to this "
                  "PC's IP, then open the console's User's Guide. Pick the chain for your "
                  "firmware (e.g. poopsploit on PS5 FW 12.00 and below, p2jb above).",
                  style="Muted.TLabel", wraplength=560, justify="left").pack(anchor="w")
        dl_link = ttk.Label(intro, text="Download the exploit host: " + EXPLOIT_HOST_DOWNLOAD_URL,
                            style="Link.TLabel", cursor="hand2")
        dl_link.pack(anchor="w", pady=(6, 0))
        dl_link.bind("<Button-1>", lambda e: self.open_exploit_download())

        app_var = tk.StringVar(value=opts["app"] or find_exploit_host() or "")
        ip_var = tk.StringVar(value=opts["ip"])
        site_var = tk.StringVar(value=opts["guide_site"])
        allow_var = tk.BooleanVar(value=bool(opts["allow_updates"]))
        gallow_var = tk.BooleanVar(value=bool(opts["allow_game_updates"]))
        extra_var = tk.StringVar(value=opts["extra"])

        ttk.Label(frm, text="Exploit host app").grid(row=1, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(frm, textvariable=app_var, width=40).grid(row=1, column=1, sticky="ew")

        def pick_app():
            f = filedialog.askopenfilename(
                parent=dlg, title="Locate the exploit host",
                filetypes=[("Exploit host", "*exploit-host*"), ("Exploit host", "*poopicker*"),
                           ("Programs", "*.exe"), ("All files", "*")])
            if f:
                app_var.set(f)
        ttk.Button(frm, text="Browse...", command=pick_app).grid(row=1, column=2, padx=(8, 0))

        ttk.Label(frm, text="This PC's IP").grid(row=2, column=0, sticky="w", padx=(0, 10),
                                                 pady=(6, 0))
        ttk.Entry(frm, textvariable=ip_var, width=40).grid(row=2, column=1, sticky="ew",
                                                           pady=(6, 0))
        ttk.Label(frm, text="(blank = auto-detect)", style="Muted.TLabel").grid(
            row=2, column=2, sticky="w", padx=(8, 0), pady=(6, 0))

        ttk.Label(frm, text="User's Guide site").grid(row=3, column=0, sticky="w", padx=(0, 10),
                                                      pady=(6, 0))
        site_combo = ttk.Combobox(frm, textvariable=site_var, values=list(EXPLOIT_HOST_SITES),
                                  width=38)
        site_combo.grid(row=3, column=1, sticky="ew", pady=(6, 0))

        status_var = tk.StringVar(value="")

        def refresh_sites():
            exe = find_exploit_host(app_var.get().strip())
            if not exe:
                status_var.set("Exploit host not found - pick it with Browse.")
                return
            status_var.set("Reading the host's site list...")

            def work():
                sites = exploit_host_sites(exe)

                def done():
                    if not dlg.winfo_exists():
                        return
                    site_combo.configure(values=sites)
                    status_var.set("Sites: " + ", ".join(sites))
                dlg.after(0, done)
            threading.Thread(target=work, daemon=True).start()
        ttk.Button(frm, text="List sites", command=refresh_sites).grid(
            row=3, column=2, padx=(8, 0), pady=(6, 0))

        ttk.Checkbutton(frm, text="Allow console firmware updates (don't block them)",
                        variable=allow_var, style="Card.TCheckbutton").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Checkbutton(frm, text="Allow game / title patch updates",
                        variable=gallow_var, style="Card.TCheckbutton").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(2, 0))

        ttk.Label(frm, text="Extra options").grid(row=6, column=0, sticky="w", padx=(0, 10),
                                                  pady=(8, 0))
        ttk.Entry(frm, textvariable=extra_var, width=40).grid(row=6, column=1, columnspan=2,
                                                             sticky="ew", pady=(8, 0))
        ttk.Label(frm, textvariable=status_var, style="Muted.TLabel", wraplength=560,
                  justify="left").grid(row=7, column=0, columnspan=3, sticky="w", pady=(10, 0))

        def collect():
            return {"app": app_var.get().strip(), "ip": ip_var.get().strip(),
                    "guide_site": site_var.get().strip(),
                    "allow_updates": allow_var.get(),
                    "allow_game_updates": gallow_var.get(),
                    "extra": extra_var.get().strip()}

        def save():
            self.cfg["exploithost"] = collect()
            self._save_config()

        def launch():
            save()
            exe = self._launch_exploit_host(app_var.get().strip(), self.cfg["exploithost"])
            if exe:
                app_var.set(exe)
                save()
                status_var.set("Starting the exploit host... run it as administrator, then "
                               "set the console's DNS to this PC and open the User's Guide.")

        def close():
            save()
            dlg.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        ttk.Button(btns, text="Download",
                   command=self.open_exploit_download).pack(side="left")
        ttk.Button(btns, text="Close", command=close).pack(side="right")
        ttk.Button(btns, text="Start exploit host", style="Accent.TButton",
                   command=launch).pack(side="right", padx=(0, 8))
        dlg.bind("<Escape>", lambda e: close())
        dlg.protocol("WM_DELETE_WINDOW", close)

    def open_ps5upload(self):
        """Send PS4 / PS5 packages to a PS5 through the user's own PS5Upload app."""
        if self.busy:
            return
        opts = self._ps5u_opts()
        roms, sel, skipped = self._ps5u_targets()
        dlg = tk.Toplevel(self)
        dlg.title("PS5 - send with PS5Upload")
        dlg.transient(self)
        dlg.configure(bg=BG)
        frm = ttk.Frame(dlg, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="PS5Upload (github.com/phantomptr/ps5upload) installs PS4 and PS5 "
                  ".pkg files on a jailbroken PS5. Keep the PS5Upload app open on this "
                  "computer, with the PS5 connected in its Connection page (helper sent). "
                  "Each package is added to PS5Upload's queue and streamed from this "
                  "computer to the PS5; follow the install in PS5Upload. Fake packages need "
                  "kstuff on the PS5.",
                  style="Muted.TLabel", wraplength=560, justify="left").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        what = (f"{len(roms):,} {'selected' if sel else 'listed'} PS4 / PS5 package(s)"
                if roms else "No PS4 / PS5 .pkg files " + ("selected" if sel else "in the list"))
        if skipped:
            what += f" ({skipped:,} other file(s) skipped)"
        ttk.Label(frm, text=what, style="Muted.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(0, 10))
        engine_var = tk.StringVar(value=opts["engine"])
        console_var = tk.StringVar(value=opts["console"])
        app_var = tk.StringVar(value=opts["app"] or find_ps5upload() or "")
        ttk.Label(frm, text="PS5 address").grid(row=2, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(frm, textvariable=console_var, width=40).grid(row=2, column=1, sticky="ew")
        ttk.Label(frm, text="PS5Upload engine").grid(row=3, column=0, sticky="w", padx=(0, 10),
                                                    pady=(6, 0))
        ttk.Entry(frm, textvariable=engine_var, width=40).grid(row=3, column=1, sticky="ew",
                                                              pady=(6, 0))
        ttk.Label(frm, text="PS5Upload app").grid(row=4, column=0, sticky="w", padx=(0, 10),
                                                 pady=(6, 0))
        ttk.Entry(frm, textvariable=app_var, width=40).grid(row=4, column=1, sticky="ew",
                                                           pady=(6, 0))

        def pick_app():
            f = filedialog.askopenfilename(
                parent=dlg, title="Locate PS5Upload",
                filetypes=[("PS5Upload", "PS5Upload*"), ("Programs", "*.exe"), ("All files", "*")])
            if f:
                app_var.set(f)
        ttk.Button(frm, text="Browse...", command=pick_app).grid(row=4, column=2, padx=(8, 0),
                                                                pady=(6, 0))
        status_var = tk.StringVar(value="Checking PS5Upload...")
        ttk.Label(frm, textvariable=status_var, style="Muted.TLabel", wraplength=560,
                  justify="left").grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))

        def in_background(call, done):
            """Run `call` off the UI thread, then `done(result)` on it (if the window's open)."""
            box = []
            threading.Thread(target=lambda: box.append(call()), daemon=True).start()

            def wait():
                if not dlg.winfo_exists():
                    return
                if box:
                    done(box[0])
                else:
                    dlg.after(100, wait)
            dlg.after(100, wait)

        def check():
            status_var.set("Checking PS5Upload...")
            eng = engine_var.get()

            def done(res):
                status, reply = res
                if status == 200 and isinstance(reply, dict):
                    dc = reply.get("default_console") or ""
                    if dc and not console_var.get().strip():
                        console_var.set(dc)
                    status_var.set(f"PS5Upload {reply.get('version', '?')} is running.")
                else:
                    status_var.set(ps5u_error(status, reply)
                                   + ". Open PS5Upload, then press Check.")
            in_background(lambda: ps5u_call(eng, "GET", "/api/version", timeout=4), done)

        def show_queue():
            eng, con = engine_var.get(), console_var.get().strip()
            from urllib.parse import quote
            path = "/api/queue" + (f"?console={quote(con)}" if con else "")

            def done(res):
                status, reply = res
                if status == 200:
                    self._show_text("PS5Upload queue", ps5u_queue_report(reply), wrap="word")
                else:
                    status_var.set(ps5u_error(status, reply))
            in_background(lambda: ps5u_call(eng, "GET", path), done)

        # Make a package (PS5Upload Workshop): decrypted game folder -> installable .pkg
        mk = ttk.LabelFrame(frm, text="Make a package from a game folder (PS5Upload Workshop)",
                            padding=10)
        mk.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        mk.columnconfigure(1, weight=1)
        game_var = tk.StringVar()
        out_var = tk.StringVar(value=opts["pkg_out"])
        level_names = list(PS5U_PKG_LEVELS.values())
        level_var = tk.StringVar(value=PS5U_PKG_LEVELS[ps5u_level(opts["pkg_level"])])
        inst_var = tk.BooleanVar(value=bool(opts["pkg_install"]))

        def pick_dir(var, title):
            d = filedialog.askdirectory(parent=dlg, title=title,
                                        initialdir=var.get() or str(Path.home()))
            if d:
                var.set(d)
        for row, (label, var, title) in enumerate((
                ("Game folder", game_var, "Decrypted game folder (eboot.bin + sce_sys)"),
                ("Save into", out_var, "Folder for the package"))):
            ttk.Label(mk, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10),
                                           pady=(0 if row == 0 else 6, 0))
            ttk.Entry(mk, textvariable=var, width=40).grid(row=row, column=1, sticky="ew",
                                                          pady=(0 if row == 0 else 6, 0))
            ttk.Button(mk, text="Browse...", command=lambda v=var, t=title: pick_dir(v, t)).grid(
                row=row, column=2, padx=(8, 0), pady=(0 if row == 0 else 6, 0))
        ttk.Label(mk, text="Compression").grid(row=2, column=0, sticky="w", padx=(0, 10),
                                               pady=(6, 0))
        ttk.Combobox(mk, textvariable=level_var, values=level_names, state="readonly",
                     width=26).grid(row=2, column=1, sticky="w", pady=(6, 0))
        ttk.Checkbutton(mk, text="Install it on the PS5 when it's made", variable=inst_var).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(mk, text="Balanced is PS5Upload's default: almost as small as Smallest and "
                  "several times faster. The level only trades time for size; Stored skips "
                  "compression (try it if a package installs but won't start). Empty "
                  "\"Save into\" = PS5Upload's own output folder.",
                  style="Muted.TLabel", wraplength=540, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def level_key():
            return next((k for k, v in PS5U_PKG_LEVELS.items() if v == level_var.get()),
                        PS5U_PKG_LEVEL)

        def save():
            self.cfg["ps5upload"] = {"engine": ps5u_engine_url(engine_var.get()),
                                     "console": console_var.get().strip(),
                                     "app": app_var.get().strip(),
                                     "pkg_level": level_key(),
                                     "pkg_out": out_var.get().strip(),
                                     "pkg_install": inst_var.get()}
            self._save_config()

        def make():
            save()
            problem = ps5u_game_folder_problem(game_var.get().strip())
            if problem:
                messagebox.showwarning(APP_NAME, f"Pick a decrypted game folder: {problem}.",
                                       parent=dlg)
                return
            if inst_var.get() and not console_var.get().strip():
                messagebox.showwarning(APP_NAME, "Type the PS5's IP address to install it, or "
                                       "untick the install box.", parent=dlg)
                return
            dlg.destroy()
            self.run_ps5u_build(game_var.get().strip(), self.cfg["ps5upload"])
        ttk.Button(mk, text="Make package", command=make).grid(row=5, column=2, sticky="e",
                                                               pady=(8, 0))

        def launch():
            save()
            exe = self._launch_ps5upload(app_var.get().strip())
            if exe:
                app_var.set(exe)
                save()
                status_var.set("Starting PS5Upload... press Check once it's open.")

        def go(start):
            save()
            if start and not console_var.get().strip():
                messagebox.showwarning(APP_NAME, "Type the PS5's IP address (the one in "
                                       "PS5Upload's Connection page).", parent=dlg)
                return
            dlg.destroy()
            if start:
                self.run_ps5upload(roms, self.cfg["ps5upload"])

        btns = ttk.Frame(frm)
        btns.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        ttk.Button(btns, text="Open PS5Upload", command=launch).pack(side="left")
        ttk.Button(btns, text="Check", command=check).pack(side="left", padx=(8, 0))
        ttk.Button(btns, text="Show queue", command=show_queue).pack(side="left", padx=(8, 0))
        ttk.Button(btns, text="Close", command=lambda: go(False)).pack(side="right")
        ttk.Button(btns, text=f"Send {len(roms):,} to PS5", style="Accent.TButton",
                   command=lambda: go(True),
                   state="normal" if roms else "disabled").pack(side="right", padx=(0, 8))
        dlg.bind("<Escape>", lambda e: go(False))
        dlg.protocol("WM_DELETE_WINDOW", lambda: go(False))
        check()

    def run_ps5upload(self, roms, opts):
        if self.busy or not roms:
            return
        self._ps5u_run = dict(opts)
        self._set_busy(True, f"Sending {len(roms):,} package(s) to PS5Upload...")
        threading.Thread(target=ps5u_send_worker,
                         args=(opts["engine"], opts["console"], list(roms), self.q, self.cancel),
                         daemon=True).start()

    def run_ps5u_build(self, folder, opts):
        if self.busy:
            return
        console = opts["console"] if opts.get("pkg_install") else ""
        self._set_busy(True, f"PS5Upload is making a package of {Path(folder).name} "
                       f"({PS5U_PKG_LEVELS[ps5u_level(opts.get('pkg_level'))]})...")
        threading.Thread(target=ps5u_build_worker,
                         args=(opts["engine"], folder, opts.get("pkg_out", ""),
                               opts.get("pkg_level", PS5U_PKG_LEVEL), console, self.q,
                               self.cancel), daemon=True).start()

    def _ps5u_build_done(self, ok, detail, note, stopped):
        if ok:
            self._set_busy(False, f"Package made: {detail}" + (f" {note}" if note else ""))
            messagebox.showinfo(APP_NAME, f"PS5Upload made the package:\n{detail}"
                                + (f"\n\n{note}" if note else ""))
        else:
            self._set_busy(False, "Stopped." if stopped else "Making the package failed.")
            if not stopped:
                messagebox.showerror(APP_NAME, f"PS5Upload couldn't make the package:\n{detail}")

    def _ps5u_done(self, results, stopped):
        ok = [r for r in results if r[1]]
        bad = [r for r in results if not r[1]]
        console = (getattr(self, "_ps5u_run", {}) or {}).get("console", "the PS5")
        summary = (("Stopped. " if stopped else "") + f"Queued {len(ok):,} package(s) in "
                   f"PS5Upload for {console}" + (f", {len(bad):,} failed" if bad else "") + ".")
        self._set_busy(False, summary)
        if not results:
            return
        self._show_text("Send to PS5", summary + "\n\nPS5Upload installs them one at a time; "
                        "follow them in its queue (or Show queue in Send to PS5...).\n\n" +
                        "\n".join(f"{'OK  ' if good else 'FAIL'} {name}: {detail}"
                                  for name, good, detail in results), wrap="word")

    def install_nsz(self):
        if self.busy:
            return
        if getattr(sys, "frozen", False):
            messagebox.showinfo(APP_NAME, NSZ_INSTALL_HINT)
            return
        if not messagebox.askyesno(APP_NAME, "Install nsz from PyPI now?\n\n"
                                   f"{sys.executable} -m pip install --upgrade nsz"):
            return
        self._set_busy(True, "Installing nsz...", indeterminate=True)

        def work():
            try:
                p = _run([sys.executable, "-m", "pip", "install", "--upgrade", "nsz"], timeout=900)
                self.q.put(("nsz_installed", p.returncode == 0, (p.stdout + p.stderr)[-1500:]))
            except Exception as e:
                self.q.put(("nsz_installed", False, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _nsz_done(self, action, results, stopped, deleted):
        ok = [r for r in results if r.ok]
        skipped = [r for r in results if r.skipped]
        bad = [r for r in results if not r.ok and not r.skipped and r.message != "stopped"]
        verb = {"compress": "Compressed", "decompress": "Decompressed", "verify": "Verified",
                "quick_verify": "Quick-verified", "info": "Read"}[action]
        summary = (("Stopped. " if stopped else "") + f"{verb} {len(ok):,} file(s)"
                   + (f", {len(skipped):,} skipped" if skipped else "")
                   + (f", {len(bad):,} failed" if bad else "") + ".")
        if action == "compress" and ok:
            before = sum(r.in_size for r in ok)
            after = sum(r.output.stat().st_size for r in ok if r.output and r.output.exists())
            if before and after:
                summary += f" {human(before)} -> {human(after)} ({after * 100 / before:.0f}%)."
        if deleted:
            summary += f" Deleted {len(deleted):,} original(s)."
        self._set_busy(False, summary)
        if action == "info" and ok:
            self._show_text("nsz info", "\n\n".join(
                f"== {r.path.name} ==\n" + "\n".join(r.lines) for r in results if r.lines))
        problems = [f"{r.path.name}: {r.message}" for r in bad + skipped]
        if problems:
            shown = "\n".join(problems[:8]) + ("\n..." if len(problems) > 8 else "")
            (messagebox.showwarning if bad else messagebox.showinfo)(
                APP_NAME, f"{summary}\n\n{shown}")
        elif action != "info":
            messagebox.showinfo(APP_NAME, summary)
        if action in ("compress", "decompress") and ok and self.src_var.get().strip():
            self.scan()  # show the new files

    def _show_text(self, title, text, wrap="none"):
        win = tk.Toplevel(self)
        win.title(title)
        win.geometry("760x520")
        box = tk.Text(win, wrap=wrap, font=("Courier", 10))
        sb = ttk.Scrollbar(win, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        box.insert("1.0", text)
        box.config(state="disabled")

    # ---- worker messages --------------------------------------------------
    def _poll(self):
        try:
            while True:
                self._handle(self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _handle(self, msg):
        kind = msg[0]
        if kind == "scan_progress":
            self.status_var.set(f"Scanning... {msg[1]:,} files seen")
        elif kind == "scan_stage":
            self.status_var.set(f"Identifying consoles... {msg[1]:,} / {msg[2]:,}")
        elif kind == "scan_done":
            _, roms, err = msg
            if err:
                self._set_busy(False, "Scan failed.")
                messagebox.showerror(APP_NAME, f"Scan failed:\n{err}")
                return
            for i, r in enumerate(roms):
                r.uid = i
            self._card_key = None
            self.roms, self.by_uid = roms, {r.uid: r for r in roms}
            self._update_sidebar()
            self.refresh()
            systems = len({r.system for r in roms if r.system != "Unknown"})
            from_files = sum(1 for r in roms if r.how in ("Header", "Archive"))
            self._set_busy(False, f"Found {len(roms):,} ROMs across {systems} system(s) "
                                  f"({human(sum(r.size for r in roms))}); "
                                  f"{from_files:,} identified from file contents.")
        elif kind == "scan_stopped":
            self._set_busy(False, "Scan stopped - the list is unchanged.")
        elif kind == "dup_stopped":
            for r in self.roms:
                r.dup_of = ""
            self.refresh()
            self._set_busy(False, "Duplicate check stopped.")
        elif kind == "dup_progress":
            self._set_progress(msg[1], msg[2], "Hashing")
        elif kind == "dup_done":
            n = sum(1 for r in self.roms if r.dup_of)
            self.refresh()
            self._set_busy(False, f"Found {n:,} exact duplicate(s)." if n else "No exact duplicates found.")
        elif kind == "org_progress":
            self._set_progress(msg[1], msg[2], "Working:")
        elif kind == "org_done":
            _, log, errors, skipped, dest_root, mode = msg[:6]
            stopped = len(msg) > 6 and msg[6]
            if log:
                try:
                    UNDO_FILE.write_text(json.dumps(
                        {"dest_root": dest_root, "mode": mode, "entries": log}))
                except OSError:
                    pass
            done_files = len(log)
            summary = (("Stopped. " if stopped else "")
                       + f"{'Moved' if mode == 'move' else 'Copied'} {done_files:,} file(s). "
                       f"{skipped:,} already in place.")
            self._set_busy(False, summary)
            if errors:
                shown = "\n".join(errors[:6]) + ("\n..." if len(errors) > 6 else "")
                messagebox.showwarning(APP_NAME, f"{summary}\n\n{len(errors)} problem(s):\n{shown}")
            else:
                messagebox.showinfo(APP_NAME, summary)
            self.scan()  # reflect the new reality
        elif kind == "nsz_progress":
            _, i, total, name, step, pct = msg
            self.progress.config(mode="determinate", maximum=max(total, 1) * 100,
                                 value=(i - 1) * 100 + (pct or 0))
            self.status_var.set(f"{step} {i:,}/{total:,}: {name}"
                                + (f" - {pct:.0f}%" if pct is not None else ""))
        elif kind == "cover_found":
            _, gen, p, msg = msg
            if gen == self._cover_gen:
                self._display_cover(p, msg[:1].upper() + msg[1:])
                rom = self._cover_rom(quiet=True)
                if rom:
                    self.cover_title_var.set(self._cover_name(rom))
        elif kind == "cover_progress":
            self._set_progress(msg[1], msg[2], "Covers:")
        elif kind == "cover_bulk_done":
            _, found, total, stopped, offline = msg[:5]
            missing = msg[5] if len(msg) > 5 else []
            text = (("Stopped. " if stopped else "") + f"Covers: {found:,} of {total:,} game(s) "
                    "have one.")
            self._set_busy(False, text + (" " + offline[:1].upper() + offline[1:]
                                          if offline else ""))
            rom = self._cover_rom(quiet=True)
            if rom:
                self._show_cover(rom)
            if missing and not offline:
                self._show_text("Games without a cover", missing_report(missing))
        elif kind == "nsz_done":
            self._nsz_done(*msg[1:])
        elif kind == "arcade_loaded":
            self._arcade_loaded(*msg[1:])
        elif kind == "nca_progress":
            _, i, total, name, pct = msg
            self.progress.config(mode="determinate", maximum=max(total, 1) * 100,
                                 value=(i - 1) * 100 + (pct or 0))
            self.status_var.set(f"Checking NCAs {i:,}/{total:,}: {name} - {pct:.0f}%")
        elif kind == "nca_done":
            self._nca_done(*msg[1:])
        elif kind == "ps5u_progress":
            _, i, total, name = msg
            self.progress.config(mode="determinate", maximum=max(total, 1), value=i - 1)
            self.status_var.set(f"Sending to PS5Upload {i:,}/{total:,}: {name}")
        elif kind == "ps5u_done":
            self._ps5u_done(*msg[1:])
        elif kind == "ps5u_build_progress":
            _, stage, done, total = msg
            self.progress.config(mode="determinate", maximum=max(total, 1), value=done)
            pct = f" - {done * 100 / total:.0f}%" if total else ""
            self.status_var.set(f"PS5Upload: {stage}{pct}")
        elif kind == "ps5u_build_done":
            self._ps5u_build_done(*msg[1:])
        elif kind == "nsz_installed":
            _, ok, out = msg
            self._set_busy(False, "nsz installed." if ok else "Installing nsz failed.")
            if ok and nsz_command(self._nsz_opts()["nsz_path"]):
                messagebox.showinfo(APP_NAME, "nsz is installed. Open Switch NSZ... to use it.")
            else:
                messagebox.showwarning(APP_NAME, ("pip finished, but nsz still can't be found.\n\n"
                                       if ok else "pip failed:\n\n") + out)
        elif kind == "undo_done":
            errors = msg[1]
            remaining = msg[2] if len(msg) > 2 else None
            try:
                if remaining:  # stopped early: keep what's left so Undo can be pressed again
                    data = json.loads(UNDO_FILE.read_text())
                    data["entries"] = remaining
                    UNDO_FILE.write_text(json.dumps(data))
                else:
                    UNDO_FILE.unlink()
            except (OSError, ValueError):
                pass
            self._set_busy(False, "Undo stopped - press Undo again to finish." if remaining else
                           "Undo complete." if not errors else f"Undo finished with {len(errors)} problem(s).")
            if errors:
                messagebox.showwarning(APP_NAME, "Some files couldn't be restored:\n" + "\n".join(errors[:6]))
            if self.src_var.get().strip():
                self.scan()

    # ---- config / exit ----------------------------------------------------
    def _save_config(self):
        cfg = {"source": self.src_var.get().strip(), "dest": self.dst_var.get().strip(),
               "recursive": self.recursive_var.get(), "mode": self.mode_var.get(),
               "structure": self.structure_var.get(), "dups": self.dup_var.get(),
               "prune": self.prune_var.get(), "profile": self.profile_var.get(),
               "saves": self.saves_var.get(), "deep": self.deep_var.get(),
               "pergame": self.pergame_var.get(), "savedirs": self.savedirs_var.get(),
               "maker": self.maker_var.get(), "inplace": self.inplace_var.get(), "extract": self.extract_var.get(),
               "delarch": self.delarch_var.get(), "pkgname": self.pkgname_var.get(),
               "rename": self.rename_var.get(),
               "covers_online": self.covers_online_var.get(),
               "hide_regions": sorted(self.hidden_regions), "hide_types": sorted(self.hidden_types),
               "tab": self.cfg.get("tab", TAB_ALL), "theme": self.theme}
        if "nsz" in self.cfg:
            cfg["nsz"] = self.cfg["nsz"]
        if hasattr(self, "arc_working_var"):
            cfg["arcade"] = self._arcade_opts()
        if self.cfg.get("nxfv"):
            cfg["nxfv"] = self.cfg["nxfv"]
        try:
            CONFIG_FILE.write_text(json.dumps(cfg, indent=2))
        except OSError:
            pass

    def _on_close(self):
        self._save_config()
        self.destroy()


if __name__ == "__main__":
    import multiprocessing
    ensure_stdio()  # before freeze_support: in the .exe, nsz's workers run from there
    multiprocessing.freeze_support()  # nsz starts worker processes; needed in the .exe
    if len(sys.argv) > 1 and sys.argv[1] == RUN_NSZ_FLAG:
        sys.exit(run_bundled_nsz(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest-worker":
        sys.exit(run_selftest_worker())
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest-covers":
        sys.exit(run_selftest_covers())
    App().mainloop()
