# PoE2 AI Workbench

A local, offline browser and terminal assistant for Path of Exile 2 theorycrafting, powered by Path of Building 2 and local Ollama (`qwen2.5:14b`).

## What It Does
- **Offline Build & Gear Analysis:** Evaluates copied items (`Ctrl + C`) against your saved build for DPS, EHP, Spirit, and Resistance changes without cloud APIs.
- **Crafting & Trade Checks:** Breaks down open modifier slots, item level viability, vendor actions, and trade search thresholds.
- **Character Paperdoll & Custom Tooltips:** Displays equipped gear across Weapon Set I and II with rarity colors, socketed rune effects, inline `Implicit:` lines, unique modifiers, and separated `[P]` Prefixes (merging two-line hybrids) and `[S]` Suffixes.
- **Silent Windowless Launch:** Starts invisibly in the background via `launch_silent.ps1` (`pythonw.exe`) and opens straight to `http://localhost:8080`.
- **Terminal Mode Included:** Run `poe2.py` for a fast command-line workflow with `/clip` and `/reload` commands.

## Setup & Launch
1. Install Path of Building Community (PoE 2), LuaJIT 2.1, `uv`, and Ollama with `qwen2.5:14b`.
2. Save your build XML inside `Documents\Path of Building (PoE2)\Builds`.
3. Run `launch_silent.ps1` (or double-click `Start_PoE2_AI.bat`) to open `http://localhost:8080`.
