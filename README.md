# PoE2 AI Workbench (Local & Offline)

A dark-mode, local browser workbench for **Path of Exile 2** powered by **Path of Building 2** (`pob-mcp`) and local **Ollama** (`qwen2.5:14b`).

## Features
- **100% Local & Offline:** Zero API keys, zero cloud rate limits, and full privacy.
- **One-Click Item Evaluation (`Paste & Evaluate`):** Copy any item in PoE 2 (`Ctrl + C`) and calculate exact DPS, EHP, Spirit, and Resistance deltas against your saved PoB2 build.
- **Craft Check & Price Check:** Analyze open prefix/suffix tiers, `ilvl` viability, vendor actions, and PoE 2 Trade filter thresholds.
- **Interactive PoE2 Character Paperdoll (`Gear Grid`):** Inspect equipped slots with `I` / `II` weapon set toggles and hover tooltips.
- **Built-in Stock LuaJIT 2.1 Compatibility:** Includes an automatic on-load syntax pre-processor in `pob_bridge.lua` (`+=`, `-=`, `..=`, `?.`, arrow lambdas) so stock Windows LuaJIT runs `PathOfBuilding-PoE2` cleanly.

## Prerequisites
1. **Path of Building Community (PoE2)** installed with at least one saved `.xml` build in `Documents\Path of Building (PoE2)\Builds`.
2. **LuaJIT 2.1** (`winget install DEVCOM.LuaJIT` or installed in `%LOCALAPPDATA%\Programs\LuaJIT\bin\luajit.exe`).
3. **Ollama** installed with `qwen2.5:14b` pulled (`ollama pull qwen2.5:14b`).
4. **uv** Python package manager (`winget install astral-sh.uv`).

## Quick Start
1. Download or clone this repository.
2. Double-click **`Start_PoE2_AI.bat`**.
3. Your browser will automatically open **`http://localhost:8080`** with your newest PoB2 build loaded.

*(Credits: Built on top of the MIT-licensed `pob-mcp` bridge and `PathOfBuilding-PoE2` calculation engine.)*
