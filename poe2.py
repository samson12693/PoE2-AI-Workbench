import asyncio, glob, json, os, tkinter as tk
import urllib.request
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BUILD_DIR = r"C:\Users\Samson Lastinger\Documents\Path of Building (PoE2)\Builds"
MODEL = "qwen2.5:14b"

def find_default_build():
    exact = os.path.join(BUILD_DIR, "mybuild.xml")
    if os.path.exists(exact):
        return exact
    xmls = glob.glob(os.path.join(BUILD_DIR, "**", "*.xml"), recursive=True)
    return max(xmls, key=os.path.getmtime) if xmls else ""

def get_clipboard_text():
    root = tk.Tk()
    root.withdraw()
    try:
        return root.clipboard_get().strip()
    except tk.TclError:
        return ""
    finally:
        root.destroy()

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

async def main():
    env = dict(os.environ)
    env["POB_MCP_INSTALL_DIR"] = r"C:\PoE2-AI\pob2-runtime"
    env["POB_MCP_BUILDS_DIR"] = BUILD_DIR
    env["POB_MCP_LUAJIT"] = r"C:\Users\Samson Lastinger\AppData\Local\Programs\LuaJIT\bin\luajit.exe"

    params = StdioServerParameters(
        command="uv",
        args=["--directory", r"C:\PoE2-AI\pob-mcp", "run", "pob-mcp"],
        env=env,
    )

    print("Starting Path of Building 2 AI Assistant...")
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_tools = await session.list_tools()
            ollama_tools = [{
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.input_schema,
                }
            } for t in mcp_tools.tools]

            default_build = find_default_build()
            sys_prompt = (
                f"You are an expert Path of Exile 2 build analyst connected directly to Path of Building 2. "
                f"Saved builds are in '{BUILD_DIR}'. Currently loaded build: '{default_build}'. "
                f"When the user says 'load <name>', pass '{BUILD_DIR}\\<name>.xml' as 'source' to load_build. "
                f"When summarizing stats or comparing items/nodes, call get_stats with fields=['TotalDPS', 'CombinedDPS', 'Life', 'EnergyShield', 'Mana', 'Spirit', 'SpiritReserved', 'SpiritUnreserved', 'FireResist', 'ColdResist', 'LightningResist', 'ChaosResist', 'Armour', 'Evasion', 'TotalEHP']. "
                f"NEVER claim there is a connection issue; if a tool returns an error message, quote the exact error text so the user can see it. Reply concisely in English."
            )
            messages = [{"role": "system", "content": sys_prompt}]

            if default_build:
                print(f"  [Auto-loading {os.path.basename(default_build)}...]")
                load_res = await session.call_tool("load_build", {"source": default_build})
                load_txt = "\n".join(c.text for c in load_res.content if hasattr(c, "text"))
                if getattr(load_res, "isError", False) or "error" in load_txt.lower():
                    print(f"  [Load warning: {load_txt}]")
            else:
                print(f"  [Warning: No .xml builds found in {BUILD_DIR}]")

            print(f"Ready! ({len(ollama_tools)} PoB2 tools active).")
            print("Commands: /clip [optional note] | /reload | /clear | exit\n")

            while True:
                try:
                    user_in = input("You > ").strip()
                except (EOFError, KeyboardInterrupt):
                    break
                if not user_in:
                    continue
                low = user_in.lower()
                if low in {"exit", "quit"}:
                    break
                if low == "/clear":
                    messages = [{"role": "system", "content": sys_prompt}]
                    print("  [Chat memory cleared]\n")
                    continue
                if low == "/reload":
                    default_build = find_default_build()
                    if default_build:
                        await session.call_tool("load_build", {"source": default_build})
                        print(f"  [Reloaded {os.path.basename(default_build)}]\n")
                    continue
                if low.startswith("/clip"):
                    clip = get_clipboard_text()
                    if not clip:
                        print("  [Clipboard is empty — hover over an item in PoE2 and press Ctrl+C first]\n")
                        continue
                    extra = user_in[5:].strip()
                    note = f" ({extra})" if extra else ""
                    user_in = f"Evaluate this copied item{note} against the currently loaded build and show exact DPS, EHP, Spirit, and Resistance deltas:\n\n{clip}"
                    print("  [Grabbed item from clipboard!]")

                messages.append({"role": "user", "content": user_in})

                while True:
                    resp = ask_ollama(messages, ollama_tools)
                    msg = resp["message"]
                    messages.append(msg)
                    tool_calls = msg.get("tool_calls") or []
                    if not tool_calls:
                        print(f"\nAI > {msg.get('content', '')}\n")
                        break
                    for tc in tool_calls:
                        fn = tc["function"]["name"]
                        args = tc["function"].get("arguments") or {}
                        print(f"  [Running {fn}...]")
                        result = await session.call_tool(fn, args)
                        out_text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
                        if getattr(result, "isError", False) or "error" in out_text.lower():
                            print(f"  [Tool error in {fn}: {out_text}]")
                        messages.append({"role": "tool", "name": fn, "content": out_text})

if __name__ == "__main__":
    asyncio.run(main())
