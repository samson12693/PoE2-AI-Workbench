import asyncio, glob, json, os, threading, webbrowser
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BUILD_DIR = r"C:\Users\Samson Lastinger\Documents\Path of Building (PoE2)\Builds"
HTML_FILE = r"C:\PoE2-AI\index.html"
MODEL = "qwen2.5:14b"
PORT = 8080

import re, xml.etree.ElementTree as ET

def classify_poe2_mod(line):
    low = line.lower()
    if "as extra" in low or "charges per second" in low or "if used while on low life" in low or "flask life recovery rate" in low or "flask mana recovery rate" in low:
        return "Prefix"
    suffix_hints = (
        "resistance", "to strength", "to dexterity", "to intelligence", "to all attributes",
        "attack speed", "cast speed", "critical", "accuracy", "stun threshold", "stun buildup",
        "stun duration", "rarity of items", "life regeneration", "mana regeneration",
        "reduced attribute", "charm", "flask", "per enemy killed", "on kill", "leech",
        "gain ", "blind", "maim", "bleed", "poison", "ignite", "chill", "shock", "freeze",
        "recovery rate", "to level of"
    )
    if any(k in low for k in suffix_hints):
        return "Suffix"
    return "Prefix"

def merge_hybrid_prefixes(prefs):
    merged = []
    i = 0
    while i < len(prefs):
        cur = prefs[i]
        nxt = prefs[i + 1] if i + 1 < len(prefs) else ""
        c_low = cur.lower()
        n_low = nxt.lower()

        is_flat_def_pair = (
            ("to armour" in c_low and ("to evasion rating" in n_low or "to maximum energy shield" in n_low)) or
            ("to evasion rating" in c_low and "to maximum energy shield" in n_low)
        )
        is_pct_def_hybrid = (
            ("increased armour" in c_low or "increased evasion" in c_low or "increased energy shield" in c_low) and
            ("stun threshold" in n_low or "to maximum life" in n_low or "to maximum mana" in n_low)
        )
        is_phys_acc_hybrid = (
            "increased physical damage" in c_low and "to accuracy rating" in n_low
        )

        if nxt and (is_flat_def_pair or is_pct_def_hybrid or is_phys_acc_hybrid):
            c_clean = cur.replace("  [P] ", "").strip()
            n_clean = nxt.replace("  [P] ", "").strip()
            merged.append(f"  [P] {c_clean} / {n_clean}")
            i += 2
        else:
            merged.append(cur)
            i += 1
    return merged

def load_gear_from_xml(xml_path):
    slots_out = []
    details = {}
    if not xml_path or not os.path.exists(xml_path):
        xml_path = find_default_build()
    if not xml_path or not os.path.exists(xml_path):
        return {"slots": json.dumps({"slots": []}), "details": {}}
    try:
        root = ET.parse(xml_path).getroot()
        names_by_id = {}
        for item in root.findall(".//Item"):
            iid = str(item.get("id", "")).strip()
            raw_lines = [l.strip() for l in (item.text or "").strip().splitlines() if l.strip()]
            if not iid or not raw_lines:
                continue

            rarity = "RARE"
            for l in raw_lines:
                if l.startswith("Rarity:"):
                    rarity = l.split(":", 1)[1].strip().upper()
                    break

            has_two_title_lines = rarity in ("RARE", "UNIQUE")
            granted_skills = {l.split(":", 1)[1].strip() for l in raw_lines if l.startswith("Grants Skill:")}

            title_lines = []
            base_stats = []
            rune_names = []
            rune_mods = []
            implicits = []
            prefixes = []
            suffixes = []
            unique_mods = []
            imp_remaining = 0
            in_mods = False

            skip_prefixes = ("Rarity:", "Unique ID:", "Item Level:", "Sockets:", "LevelReq:", "Variant:", "Selected Variant:")
            stat_prefixes = ("Armour:", "Evasion:", "Energy Shield:", "Ward:", "Physical Damage:", "Elemental Damage:", "Critical Strike Chance:", "Attacks per Second:", "Weapon Range:", "Block Chance:", "Spirit:", "Charm Slots:", "Recovers ", "Consumes ", "Lasts ", "Requires ")

            for line in raw_lines:
                if line.startswith("Implicits:"):
                    try:
                        imp_remaining = int(line.split(":", 1)[1].strip())
                    except Exception:
                        imp_remaining = 0
                    in_mods = True
                    continue

                if line.startswith("Rune:"):
                    rval = line.split(":", 1)[1].strip()
                    if rval and rval != "None" and rval not in granted_skills:
                        if rval not in rune_names:
                            rune_names.append(rval)
                    continue

                if line.startswith("Quality:"):
                    if not line.endswith(": 0"):
                        base_stats.append(line)
                    continue

                if line.startswith(skip_prefixes):
                    continue

                is_rune_mod = "{rune}" in line
                is_crafted = "{crafted}" in line
                clean_line = re.sub(r"\{[^}]*\}", "", line).strip()
                if not clean_line:
                    continue

                if imp_remaining > 0:
                    if is_rune_mod:
                        rune_mods.append(f"  {clean_line}")
                    else:
                        implicits.append(f"Implicit: {clean_line}")
                    imp_remaining -= 1
                    continue

                max_titles = 2 if has_two_title_lines else 1
                if not in_mods and len(title_lines) < max_titles and ":" not in clean_line and not clean_line.startswith(stat_prefixes):
                    title_lines.append(clean_line)
                    continue

                if not in_mods and clean_line.startswith(stat_prefixes):
                    base_stats.append(clean_line)
                    continue

                in_mods = True
                if rarity == "UNIQUE":
                    unique_mods.append(f"  {clean_line}")
                else:
                    tag = " (Crafted)" if is_crafted else ""
                    if classify_poe2_mod(clean_line) == "Suffix":
                        suffixes.append(f"  [S] {clean_line}{tag}")
                    else:
                        prefixes.append(f"  [P] {clean_line}{tag}")

            sections = []
            header_parts = []
            if len(title_lines) >= 2:
                header_parts.append(title_lines[1])
            header_parts.extend(base_stats)
            if rune_names:
                header_parts.append("Socketed: " + ", ".join(rune_names))
            if header_parts:
                sections.append(chr(10).join(header_parts))

            if rune_mods:
                sections.append("Rune Effects:" + chr(10) + chr(10).join(rune_mods))
            if implicits:
                sections.append(chr(10).join(implicits))
            if unique_mods:
                sections.append("Unique Modifiers:" + chr(10) + chr(10).join(unique_mods))
            if prefixes:
                prefixes = merge_hybrid_prefixes(prefixes)
                sections.append("Prefixes:" + chr(10) + chr(10).join(prefixes))
            if suffixes:
                sections.append("Suffixes:" + chr(10) + chr(10).join(suffixes))

            details[iid] = json.dumps({"raw": f"Rarity: {rarity}" + chr(10) + (chr(10) + "──────────────────────" + chr(10)).join(sections)})
            if len(title_lines) >= 2:
                names_by_id[iid] = f"{title_lines[0]}, {title_lines[1]}"
            elif title_lines:
                names_by_id[iid] = title_lines[0]

        item_set = root.find(".//ItemSet")
        if item_set is not None:
            for sl in item_set.findall(".//Slot"):
                sname = sl.get("name", "")
                iid_str = str(sl.get("itemId", "0")).strip()
                iid = int(iid_str) if iid_str.isdigit() else 0
                slots_out.append({
                    "slot": sname,
                    "itemId": iid,
                    "itemName": names_by_id.get(iid_str) if iid else None
                })
        return {"slots": json.dumps({"slots": slots_out}), "details": details}
    except Exception as e:
        return {"slots": json.dumps({"slots": []}), "details": {}, "error": str(e)}

def find_default_build():
    exact = os.path.join(BUILD_DIR, "mybuild.xml")
    if os.path.exists(exact):
        return exact
    xmls = glob.glob(os.path.join(BUILD_DIR, "**", "*.xml"), recursive=True)
    return max(xmls, key=os.path.getmtime) if xmls else ""

def ask_ollama(messages, tools):
    c = chr(58)
    url = f"http{c}//localhost{c}11434/api/chat"
    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "options": {"num_ctx": 12288, "temperature": 0.1}
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=None) as resp:
        return json.loads(resp.read().decode("utf-8"))

class PoBBridge:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.messages = []
        self.ollama_tools = []
        self.build_path = ""
        threading.Thread(target=self._run_loop, daemon=True).start()
        self.ready.wait()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._session_main())

    async def _session_main(self):
        env = dict(os.environ)
        env["POB_MCP_INSTALL_DIR"] = r"C:\PoE2-AI\pob2-runtime"
        env["POB_MCP_BUILDS_DIR"] = BUILD_DIR
        env["POB_MCP_LUAJIT"] = r"C:\Users\Samson Lastinger\AppData\Local\Programs\LuaJIT\bin\luajit.exe"
        params = StdioServerParameters(command="uv", args=["--directory", r"C:\PoE2-AI\pob-mcp", "run", "pob-mcp"], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                self.session = session
                await session.initialize()
                mcp_tools = await session.list_tools()
                self.ollama_tools = [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}} for t in mcp_tools.tools]
                self.build_path = find_default_build()
                self._reset_messages()
                if self.build_path:
                    await session.call_tool("load_build", {"source": self.build_path})
                self.ready.set()
                await asyncio.Future()

    def _reset_messages(self):
        sys_prompt = (
            f"You are an expert Path of Exile 2 build analyst connected directly to Path of Building 2. "
            f"Saved builds are in '{BUILD_DIR}'. Currently loaded build: '{self.build_path}'. "
            f"When summarizing stats or comparing items/nodes, call get_stats with fields=['TotalDPS', 'CombinedDPS', 'Life', 'EnergyShield', 'Mana', 'Spirit', 'SpiritReserved', 'SpiritUnreserved', 'FireResist', 'ColdResist', 'LightningResist', 'ChaosResist', 'Armour', 'Evasion', 'TotalEHP']. "
            f"IMPORTANT: Verify whether every mod line from an item was parsed by PoB2; if any stat line is unrecognized, explicitly list the unparsed stat(s) and estimate its value. NEVER claim there is a connection issue; quote exact error text if any. Reply concisely in English."
        )
        self.messages = [{"role": "system", "content": sys_prompt}]

    def _call_mcp(self, name, args=None):
        fut = asyncio.run_coroutine_threadsafe(self.session.call_tool(name, args or {}), self.loop)
        res = fut.result()
        return "\n".join(c.text for c in res.content if hasattr(c, "text"))

    def get_gear(self):
        return load_gear_from_xml(self.build_path)

    def chat(self, user_text):
        with self.lock:
            self.messages.append({"role": "user", "content": user_text})
            ran_tools = []
            while True:
                resp = ask_ollama(self.messages, self.ollama_tools)
                msg = resp["message"]
                self.messages.append(msg)
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    return msg.get("content", ""), ran_tools
                for tc in tool_calls:
                    fn = tc["function"]["name"]
                    args = tc["function"].get("arguments") or {}
                    ran_tools.append(fn)
                    out_text = self._call_mcp(fn, args)
                    self.messages.append({"role": "tool", "name": fn, "content": out_text})

    def reload(self):
        with self.lock:
            self.build_path = find_default_build()
            if self.build_path:
                self._call_mcp("load_build", {"source": self.build_path})
            return os.path.basename(self.build_path)

    def clear(self):
        with self.lock:
            self._reset_messages()

bridge = PoBBridge()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def _send_json(self, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path == "/api/status":
            self._send_json({"tools": len(bridge.ollama_tools), "build": os.path.basename(bridge.build_path)})
        elif self.path == "/api/gear":
            self._send_json(bridge.get_gear())
        else:
            with open(HTML_FILE, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    def do_POST(self):
        if self.path == "/api/chat":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            reply, tools = bridge.chat(body.get("message", ""))
            self._send_json({"reply": reply, "tools": tools})
        elif self.path == "/api/reload":
            name = bridge.reload()
            self._send_json({"status": f"Reloaded {name} from disk."})
        elif self.path == "/api/clear":
            bridge.clear()
            self._send_json({"status": "Chat history cleared."})

if __name__ == "__main__":
    print(f"PoE2 AI Web GUI running at http://localhost:{PORT}")
    webbrowser.open(f"http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()












