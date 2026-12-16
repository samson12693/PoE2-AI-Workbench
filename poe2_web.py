import asyncio, glob, json, os, shutil, threading, webbrowser
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HOME = os.path.expanduser("~")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(BASE_DIR, "index.html")
BUILD_DIR = os.environ.get("POB_MCP_BUILDS_DIR") or os.path.join(HOME, "Documents", "Path of Building (PoE2)", "Builds")
MODEL = os.environ.get("POE2_AI_MODEL", "qwen2.5:14b")
PORT = int(os.environ.get("POE2_AI_PORT", "8080"))

def detect_pob_install():
    if os.environ.get("POB_MCP_INSTALL_DIR"):
        return os.environ["POB_MCP_INSTALL_DIR"]
    candidates = [
        os.path.join(HOME, "AppData", "Roaming", "Path of Building Community (PoE2)"),
        os.path.join(HOME, "AppData", "Local", "Path of Building Community (PoE2)"),
        r"C:\Program Files\Path of Building Community (PoE2)",
    ]
    for c in candidates:
        if os.path.exists(os.path.join(c, "Launch.lua")):
            return c
    return candidates[0]

def detect_luajit():
    if os.environ.get("POB_MCP_LUAJIT"):
        return os.environ["POB_MCP_LUAJIT"]
    found = shutil.which("luajit")
    if found:
        return found
    default_win = os.path.join(HOME, "AppData", "Local", "Programs", "LuaJIT", "bin", "luajit.exe")
    return default_win if os.path.exists(default_win) else "luajit"

def find_default_build():
    if not os.path.exists(BUILD_DIR):
        return ""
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
        env["POB_MCP_INSTALL_DIR"] = detect_pob_install()
        env["POB_MCP_BUILDS_DIR"] = BUILD_DIR
        env["POB_MCP_LUAJIT"] = detect_luajit()
        mcp_dir = os.path.join(BASE_DIR, "pob-mcp")
        params = StdioServerParameters(command="uv", args=["--directory", mcp_dir, "run", "pob-mcp"], env=env)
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
        with self.lock:
            try:
                tool_names = [t["function"]["name"] for t in self.ollama_tools]
                items_raw = self._call_mcp("get_items") if "get_items" in tool_names else "{}"
                parsed = json.loads(items_raw)
                details = {}
                inspect_tool = "inspect_item" if "inspect_item" in tool_names else ("get_item" if "get_item" in tool_names else None)
                if inspect_tool:
                    for s in parsed.get("slots", []):
                        iid = s.get("itemId", 0)
                        if iid and iid != 0 and str(iid) not in details:
                            try:
                                details[str(iid)] = self._call_mcp(inspect_tool, {"itemId": iid})
                            except Exception:
                                pass
                return {"slots": items_raw, "details": details}
            except Exception as e:
                return {"slots": "{}", "details": {}, "error": str(e)}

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
    print(f"PoE2 AI Workbench running at http://localhost:{PORT}")
    webbrowser.open(f"http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
