import asyncio
import websockets
import os
import subprocess
import requests
import json
import re
import threading
import time
from docx import Document 

# -------------------------
# EXTERNAL DEPENDENCIES
# -------------------------
try:
    import psutil
except ImportError:
    psutil = None
    print("Warning: 'psutil' not installed. Run 'pip install psutil' for telemetry.")

try:
    from PIL import Image, ImageFilter
except ImportError:
    Image = None
    print("Warning: 'Pillow' not installed. Run 'pip install Pillow' for image editing.")

try:
    from duckduckgo_search import DDGS
except ImportError:
    DDGS = None
    print("Warning: 'duckduckgo-search' not installed. Run 'pip install duckduckgo-search' for internet access.")

try:
    import cv2
    import mediapipe as mp
except ImportError:
    cv2 = None
    mp = None
    print("Warning: 'opencv-python' or 'mediapipe' not installed. Optic Protocol offline.")

# Global state trackers
active_connections = set()
current_core = "aether"  
optic_active = False # START WITH CAMERA OFF TO SAVE CPU

# ==========================================
# 1. AETHER'S MEMORY & PROTOCOLS
# ==========================================

DANGEROUS_KEYWORDS = ["del", "format", "rmdir", "rd", "diskpart", "reg", "taskkill", "netsh"]

BOOKMARKS = {
    "downloads": r"%USERPROFILE%\Downloads",
    "documents": r"%USERPROFILE%\Documents",
}

QUICK_APPS = {
    "calculator": "calc",
    "chrome": "start chrome",
    "notepad": "notepad",
    "minecraft": "start minecraft://",
    "yuzu": r'"D:\games\Pokemon Brilliant Diamond and Shining Pearl\yuzu.exe"',
    "instagram": "start chrome https://instagram.com",
    "whatsapp": "start whatsapp:",
    "discord": "start discord:",
    "spotify": "start spotify:",
}

# --- LIVELY WALLPAPER CONFIG ---
LIVELY_CLI_PATH = r"C:\Users\KHILESH\AppData\Local\Programs\Lively Wallpaper\Lively.exe"

WALLPAPERS = {
    "dual_core": r"C:\Users\KHILESH\AppData\Local\Lively Wallpaper\Library\SaveData\wptmp\nwwwnhme.mlh\dual_core.html", 
}

def change_wallpaper(theme):
    """Uses Lively Wallpaper's CLI to change the desktop background."""
    if theme in WALLPAPERS:
        path = WALLPAPERS[theme]
        
        if not os.path.exists(path):
            print(f" -> [System Error]: The wallpaper file for '{theme}' does not exist at {path}.")
            return
            
        if not os.path.exists(LIVELY_CLI_PATH):
            print(f" -> [System Error]: Cannot find Lively at: {LIVELY_CLI_PATH}")
            return
            
        try:
            subprocess.Popen([LIVELY_CLI_PATH, "setwp", "--file", path])
            print(f" -> [System]: Command dispatched. Visuals switched to {theme}")
        except Exception as e:
            print(f" -> [System Error]: Subprocess failed. {e}")
    else:
        print(f" -> [System]: Wallpaper '{theme}' not found in memory.")

# ==========================================
# 2. MEMORY CORTEX (THE JSON VAULT)
# ==========================================

MEMORY_FILE = r"D:\AI_project\memory_vault.json"

def get_memory_context(limit=5):
    """Retrieves recent conversation history to feed into the AI's prompt."""
    if not os.path.exists(MEMORY_FILE):
        return ""
    try:
        with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
            memory = json.load(f)
        
        if not memory: return ""
        
        context = "Recent Conversation History (For context):\n"
        for entry in memory[-limit:]:
            context += f"User: {entry['user']}\nMavis: {entry['mavis']}\n"
        return context + "\n"
    except Exception:
        return ""

def save_to_memory(user_input, ai_response):
    """Saves the interaction to the local JSON vault."""
    try:
        memory = []
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
                memory = json.load(f)
        
        memory.append({"user": user_input, "mavis": ai_response})
        memory = memory[-20:] # Anti-Bloat: Keep only the last 20 interactions
        
        os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
        with open(MEMORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(memory, f, indent=4)
    except Exception as e:
        print(f" -> [System Error]: Memory cortex fault. {e}")

# ==========================================
# 3. WEBSOCKET & DEEP SCANNER
# ==========================================

async def bridge_handler(websocket):
    active_connections.add(websocket)
    try: 
        async for message in websocket:
            data = json.loads(message)
            if "command" in data:
                await execute_task(data["command"])
    finally:
        active_connections.remove(websocket)

async def set_ui_state(persona, state):
    if not active_connections: return
    message = f"{persona}_{state}"
    tasks = [asyncio.create_task(ws.send(message)) for ws in active_connections]
    if tasks: await asyncio.wait(tasks)

def scan_drive(drive_letter, target_name):
    target_lower = target_name.lower()
    for root, dirs, files in os.walk(f"{drive_letter}:\\"):
        for d in dirs:
            if target_lower == d.lower() or target_lower in d.lower(): return os.path.join(root, d)
        for f in files:
            if target_lower in f.lower(): return os.path.join(root, f)
    return None

# ==========================================
# 4. OPTIC PROTOCOL (GESTURE SCANNER)
# ==========================================

def optic_thread_worker(main_loop):
    """Runs OpenCV in a background thread with a toggle switch."""
    global optic_active
    
    if not cv2 or not mp:
        return
        
    mp_hands = mp.solutions.hands
    hands = mp_hands.Hands(min_detection_confidence=0.7, min_tracking_confidence=0.7)
    
    cap = None
    last_gesture_time = time.time()
    prev_wrist_x = None
    palm_opened_time = None

    while True: 
        
        if not optic_active:
            if cap is not None and cap.isOpened():
                cap.release()
                cap = None
                palm_opened_time = None 
            time.sleep(0.5)
            continue
            
        if cap is None or not cap.isOpened():
            cap = cv2.VideoCapture(0)
            
        success, image = cap.read()
        if not success:
            continue

        image = cv2.flip(image, 1)
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        results = hands.process(image_rgb)

        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                current_time = time.time()
                
                if current_time - last_gesture_time > 2.5:
                    
                    tips = [mp_hands.HandLandmark.INDEX_FINGER_TIP, mp_hands.HandLandmark.MIDDLE_FINGER_TIP, 
                            mp_hands.HandLandmark.RING_FINGER_TIP, mp_hands.HandLandmark.PINKY_TIP]
                    pips = [mp_hands.HandLandmark.INDEX_FINGER_PIP, mp_hands.HandLandmark.MIDDLE_FINGER_PIP, 
                            mp_hands.HandLandmark.RING_FINGER_PIP, mp_hands.HandLandmark.PINKY_PIP]
                    
                    is_open_palm = all(hand_landmarks.landmark[tip].y < hand_landmarks.landmark[pip].y for tip, pip in zip(tips, pips))
                    is_closed_fist = all(hand_landmarks.landmark[tip].y > hand_landmarks.landmark[pip].y for tip, pip in zip(tips, pips))
                    
                    if is_open_palm:
                        if palm_opened_time is None:
                            print("\r[Aether]: Optic alert. Palm opened. Clench fist to secure...     ", end="", flush=True)
                        palm_opened_time = current_time 
                        
                    elif is_closed_fist and palm_opened_time is not None:
                        if current_time - palm_opened_time < 2.0:
                            print("\n[Aether]: Optic alert. Sequence confirmed. Locking workstation...")
                            asyncio.run_coroutine_threadsafe(execute_task("secure"), main_loop)
                            last_gesture_time = current_time
                            palm_opened_time = None 
                            continue 
                    
                    if palm_opened_time is not None and (current_time - palm_opened_time > 2.0):
                        palm_opened_time = None
                        print("\r[Aether]: Optic alert. Sequence aborted (timeout).                 ", end="", flush=True)
                    
                    wrist_x = hand_landmarks.landmark[mp_hands.HandLandmark.WRIST].x
                    if prev_wrist_x is not None:
                        if abs(wrist_x - prev_wrist_x) > 0.20: 
                            print("\n[Aether]: Optic alert. Swipe detected. Switching cores...")
                            asyncio.run_coroutine_threadsafe(execute_task("switch"), main_loop)
                            last_gesture_time = current_time
                            palm_opened_time = None 
                            
                    prev_wrist_x = wrist_x
        else:
            if palm_opened_time is not None:
                print("\r[Aether]: Optic alert. Sequence aborted (target lost).                 ", end="", flush=True)
                palm_opened_time = None

# ==========================================
# 5. TELEMETRY PROTOCOL (SYSTEM WATCHDOG)
# ==========================================

def telemetry_thread_worker():
    """Constantly monitors system health in the background."""
    if not psutil: return
    
    cpu_alert_triggered = False
    ram_alert_triggered = False
    
    while True:
        try:
            # Check CPU over a 2-second average to avoid false spikes
            cpu = psutil.cpu_percent(interval=2)
            ram = psutil.virtual_memory().percent
            
            # CPU Warning Loop (Triggers at 90%)
            if cpu > 90 and not cpu_alert_triggered:
                print(f"\n[Aether Alert]: CPU usage critical ({cpu}%). Recommend system check.\n> ", end="")
                cpu_alert_triggered = True
            elif cpu < 80:
                cpu_alert_triggered = False 
                
            # RAM Warning Loop (Triggers at 90%)
            if ram > 90 and not ram_alert_triggered:
                print(f"\n[Aether Alert]: Memory capacity critical ({ram}%).\n> ", end="")
                ram_alert_triggered = True
            elif ram < 80:
                ram_alert_triggered = False
                
            time.sleep(3) 
        except Exception:
            time.sleep(5)

# ==========================================
# 6. MAVIS: THE NEURAL ORCHESTRATOR
# ==========================================

async def analyze_intent(command):
    # Load recent memory so Mavis understands context like "what about the other one?"
    context = get_memory_context(limit=3)
    
    prompt = f"""You are Mavis, the Master Orchestrator AI. 
    {context}
    Analyze the user's NEW command: "{command}"
    Determine what needs to be done and reply ONLY with a valid JSON object matching this exact structure:
    {{
      "task_type": "action" or "knowledge" or "generate_file" or "wallpaper" or "edit_image" or "web_search",
      "target_app": "name of app/folder to open (if action)",
      "topic": "topic to explain or code to write (if knowledge/generate_file)",
      "file_name": "A short, 1-word name for the file (if generate_file)",
      "extension": ".txt" or ".docx" or ".py" or ".cpp" or ".html" (if generate_file),
      "folder": "Desktop" or "Documents" or "Downloads" (if generate_file),
      "theme": "name of wallpaper like eevee or dual_core (if wallpaper)",
      "image_path": "the absolute path to the image to edit (if edit_image)",
      "edit_action": "grayscale, blur, contour, or rotate (if edit_image)",
      "search_query": "the exact search term to look up online (if web_search)"
    }}
    Use "web_search" for current events, weather, or facts requiring live internet access.
    Do not include any outside text, markdown, or explanations. Just the JSON."""

    try:
        response = await asyncio.to_thread(
            requests.post, "http://localhost:11434/api/generate",
            json={"model": "mavis", "prompt": prompt, "stream": False}
        )
        if response.status_code == 200:
            raw_text = response.json().get("response", "")
            clean_json = re.search(r'\{.*\}', raw_text, re.DOTALL)
            if clean_json:
                return json.loads(clean_json.group())
            return json.loads(raw_text)
    except Exception as e:
        print(f"[System Error]: Neural Routing failed. {e}")
    
    return {"task_type": "knowledge", "topic": command}


async def execute_task(command):
    global current_core, optic_active
    cmd_lower = command.lower().strip()
    if not cmd_lower: return

    # --- INSTANT OVERRIDES ---
    if cmd_lower in ["clear", "wipe"]:
        os.system('cls' if os.name == 'nt' else 'clear')
        print("[System]: Terminal purged.")
        return
    if cmd_lower in ["lock", "secure"]:
        os.system("rundll32.exe user32.dll,LockWorkStation")
        return
        
    # --- TELEMETRY TOGGLES ---
    if cmd_lower in ["status", "report", "system status", "telemetry"]:
        if psutil:
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
            battery = psutil.sensors_battery()
            bat_str = f"BAT: {battery.percent}%" if battery else "AC POWER"
            print(f"\n[Aether]: System nominal. CPU: {cpu}% | RAM: {ram}% | {bat_str}")
        else:
            print("\n[Aether]: Telemetry module offline. 'psutil' is not installed.")
        return

    # --- OPTIC TOGGLES ---
    if cmd_lower in ["optic on", "eyes on", "camera on"]:
        optic_active = True
        print("\n[Aether]: Optic Protocol engaged. Visual sensors online.")
        return
    if cmd_lower in ["optic off", "eyes off", "camera off"]:
        optic_active = False
        print("\n[Aether]: Optic Protocol disengaged. Visual sensors offline.")
        return
        
    # --- CORE SWITCHING PROTOCOLS ---
    if cmd_lower in ["switch", "swap", "change core"]:
        current_core = "mavis" if current_core == "aether" else "aether"
        print(f"\n[System]: Switching visual interface to {current_core}...")
        await set_ui_state(current_core, "think")
        await asyncio.sleep(0.5)
        await set_ui_state(current_core, "idle")
        return
        
    if "mavis" in cmd_lower and any(w in cmd_lower for w in ["wake", "switch", "to"]):
        current_core = "mavis"
        print("\n[Mavis]: Strategist online and listening.")
        await set_ui_state("mavis", "think")
        await asyncio.sleep(1)
        await set_ui_state("mavis", "idle")
        return
        
    if "aether" in cmd_lower and any(w in cmd_lower for w in ["wake", "switch", "to"]):
        current_core = "aether"
        print("\n[Aether]: Sentinel online. Awaiting physical directives.")
        await set_ui_state("aether", "think")
        await asyncio.sleep(1)
        await set_ui_state("aether", "idle")
        return

    # --- CONVERSATIONAL FAST-PATH ---
    greetings = ["hey", "hi", "hello", "yo", "sup"]
    if any(cmd_lower == g for g in greetings) or (any(cmd_lower.startswith(g) for g in greetings) and len(cmd_lower.split()) <= 3):
        await set_ui_state(current_core, "think")
        name = "Mavis" if current_core == "mavis" else "Aether"
        print(f"\n[{name}]: Hello, Khilesh. Systems are online and awaiting your directive.")
        await asyncio.sleep(1) 
        await set_ui_state(current_core, "idle")
        return

    # --- INSTANT SEARCH FAST-PATH ---
    search_keywords = ["search for ", "look up ", "google ", "what is the weather ", "who is "]
    if any(cmd_lower.startswith(k) for k in search_keywords):
        current_core = "mavis"
        await set_ui_state("mavis", "think")
        
        query = command
        for k in search_keywords:
            if cmd_lower.startswith(k):
                query = command[len(k):].strip()
                break
                
        print(f"\n[Mavis]: Bypassing neural routing. Initiating live web search for '{query}'...")
        
        if DDGS:
            try:
                def do_search():
                    with DDGS() as ddgs:
                        results = list(ddgs.text(query, max_results=3))
                        return " ".join([r['body'] for r in results])
                search_results = await asyncio.to_thread(do_search)
                print(" -> [Mavis]: Data retrieved. Synthesizing response...")
                
                synthesis_prompt = f"Based on these live web search results: {search_results}\n\nAnswer the user's query concisely: {query}"
                response = await asyncio.to_thread(
                    requests.post, "http://localhost:11434/api/generate",
                    json={"model": "mavis", "prompt": synthesis_prompt, "stream": False}
                )
                if response.status_code == 200:
                    answer = response.json().get('response', '').strip()
                    print(f" -> [Mavis]: {answer}")
                    save_to_memory(command, answer) # Save fast-path search to memory
            except Exception as e:
                print(f" -> [Mavis Error]: Search protocol failed: {e}")
        else:
            print(" -> [Mavis Error]: Internet access module 'duckduckgo-search' is not installed.")
            
        await set_ui_state("mavis", "idle")
        return

    # --- STEP 1: MAVIS BUILDS THE BLUEPRINT ---
    await set_ui_state("mavis", "think")
    print(f"\n[Mavis]: Analyzing directive...")
    plan = await analyze_intent(command)
    task_type = plan.get("task_type", "knowledge")
    
    # --- STEP 2: EXECUTING THE BLUEPRINT ---

    if task_type == "web_search":
        await set_ui_state("mavis", "think")
        query = plan.get("search_query", command)
        print(f"\n[Mavis]: Searching the web for '{query}'...")
        
        search_results = ""
        if DDGS:
            try:
                def do_search():
                    with DDGS() as ddgs:
                        results = list(ddgs.text(query, max_results=3))
                        return " ".join([r['body'] for r in results])
                search_results = await asyncio.to_thread(do_search)
            except Exception as e:
                search_results = f"Search failed: {e}"
        else:
            search_results = "Internet access module 'duckduckgo-search' is not installed."
            
        print(f" -> [Mavis]: Analyzing web data...")
        synthesis_prompt = f"Based on these web search results: {search_results}\n\nAnswer the user's command concisely: {command}"
        try:
            response = await asyncio.to_thread(
                requests.post, "http://localhost:11434/api/generate",
                json={"model": "mavis", "prompt": synthesis_prompt, "stream": False}
            )
            if response.status_code == 200:
                answer = response.json().get('response', '').strip()
                print(f" -> [Mavis]: {answer}")
                save_to_memory(command, answer) # Save web search to memory
        except Exception:
            print(" -> [Mavis Error]: Local AI offline.")
            
        await set_ui_state("mavis", "idle")

    elif task_type == "generate_file":
        topic = plan.get("topic", "data")
        ext = plan.get("extension", ".txt")
        file_name = plan.get("file_name", "Neural_Data").replace(" ", "_")
        target_folder = plan.get("folder", "Desktop")

        print(f"[Mavis]: Generating {ext} content regarding '{topic}'...")
        try:
            response = await asyncio.to_thread(
                requests.post, "http://localhost:11434/api/generate",
                json={"model": "mavis", "prompt": f"Write the content for a {ext} file about: {topic}. Output ONLY the raw content/code. No markdown formatting or intro text.", "stream": False}
            )
            content = response.json().get("response", "Error generating data.")
            content = re.sub(r'^```[a-zA-Z]*\n', '', content)
            content = re.sub(r'\n```$', '', content)
        except: 
            content = "Neural link failed."
        await set_ui_state("mavis", "idle")
        
        await set_ui_state("aether", "think")
        user_profile = os.environ.get("USERPROFILE")
        save_dir = os.path.join(user_profile, target_folder)
        onedrive_dir = os.path.join(user_profile, "OneDrive", target_folder)
        if os.path.exists(onedrive_dir): save_dir = onedrive_dir 
            
        save_path = os.path.join(save_dir, f"{file_name}{ext}")
        print(f"\n[Aether]: Compiling data to {save_path}...")
        
        try:
            if ext == ".docx":
                doc = Document()
                doc.add_heading(file_name.replace("_", " "), 0)
                doc.add_paragraph(content)
                doc.save(save_path)
            else:
                with open(save_path, "w", encoding="utf-8") as file:
                    file.write(content)
                
            print(f" -> [Aether]: File secured. Launching...")
            os.startfile(save_path)
        except Exception as e:
            print(f" -> [System Error]: Aether could not save the file. {e}")
        await set_ui_state("aether", "idle")

    elif task_type == "wallpaper":
        await set_ui_state("aether", "think")
        theme = plan.get("theme", "dual_core")
        print(f"\n[Aether]: Accessing visual protocols. Switching to '{theme}'...")
        change_wallpaper(theme)
        await set_ui_state("aether", "idle")

    elif task_type == "edit_image":
        await set_ui_state("aether", "think")
        if not Image:
            print("\n[System Error]: 'Pillow' is not installed. Image editing offline.")
            await set_ui_state("aether", "idle")
            return

        img_path = plan.get("image_path", "").strip().strip('"').strip("'")
        action = plan.get("edit_action", "grayscale")

        if os.path.exists(img_path):
            print(f"\n[Aether]: Processing image manipulation directive: {action}")
            try:
                img = Image.open(img_path)
                if "grayscale" in action:
                    img = img.convert("L")
                elif "blur" in action:
                    img = img.filter(ImageFilter.GaussianBlur(radius=5))
                elif "contour" in action:
                    img = img.filter(ImageFilter.CONTOUR)
                elif "rotate" in action:
                    img = img.rotate(90, expand=True)

                user_profile = os.environ.get("USERPROFILE")
                save_dir = os.path.join(user_profile, "Desktop")
                if os.path.exists(os.path.join(user_profile, "OneDrive", "Desktop")):
                    save_dir = os.path.join(user_profile, "OneDrive", "Desktop")
                
                final_path = os.path.join(save_dir, f"Edited_{os.path.basename(img_path)}")
                img.save(final_path)
                
                print(f" -> [Aether]: Image edited and saved to {final_path}")
                os.startfile(final_path)
            except Exception as e:
                print(f" -> [System Error]: Image edit failed. {e}")
        else:
            print(f"\n[Aether]: I cannot locate the image at '{img_path}'.")
        await set_ui_state("aether", "idle")

    elif task_type == "action":
        await set_ui_state("mavis", "idle") 
        await set_ui_state("aether", "think") 
        target = plan.get("target_app", cmd_lower)
        print(f"\n[Aether]: Intercepting action directive for '{target}'...")
        
        for key, path in BOOKMARKS.items():
            if key in target.lower():
                subprocess.Popen(f'explorer "{path}"', shell=True)
                await set_ui_state("aether", "idle")
                return

        for key, system_cmd in QUICK_APPS.items():
            if key in target.lower():
                subprocess.Popen(system_cmd, shell=True)
                await set_ui_state("aether", "idle")
                return

        print(f" -> [Aether]: Target not in quick-cache. Scanning D: Drive for '{target}'...")
        found_path = await asyncio.to_thread(scan_drive, "D", target)
        if found_path:
            if os.path.isdir(found_path): subprocess.Popen(f'explorer "{found_path}"', shell=True)
            else: os.startfile(found_path) 
        else:
            print(f" -> [System]: Target not found.")
        await set_ui_state("aether", "idle") 

    else:
        topic = plan.get("topic", command)
        print(f"\n[Mavis]: Processing neural query...")
        
        # Pull the recent memory so Mavis knows what you are talking about
        context = get_memory_context(limit=5)
        
        try:
            response = await asyncio.to_thread(
                requests.post, "http://localhost:11434/api/generate",
                json={"model": "mavis", "prompt": f"You are Mavis, a highly efficient AI.\n{context}\nUser: {topic}\nAnswer concisely:", "stream": False}
            )
            if response.status_code == 200: 
                answer = response.json().get('response', '').strip()
                print(f" -> [Mavis]: {answer}")
                save_to_memory(command, answer) # Save standard knowledge queries to memory
        except Exception: 
            print(" -> [Mavis Error]: Local AI offline.")
        await set_ui_state("mavis", "idle")

# ==========================================
# 7. SERVER BOOT SEQUENCE
# ==========================================

async def terminal_listener():
    os.system('cls' if os.name == 'nt' else 'clear')
    print("=== DUAL-CORE COMMAND CENTER ONLINE ===")
    print("-> Type 'optic on' to enable gesture control.")
    print("-> Type 'status' to view system telemetry.")
    
    change_wallpaper("dual_core")
    
    while True:
        cmd = await asyncio.to_thread(input, "\n> ")
        if cmd and cmd.strip(): await execute_task(cmd)

async def main():
    # Capture the main asyncio loop so the background thread can send commands to it
    main_loop = asyncio.get_running_loop()
    
    # Start the Optic Scanner in a parallel thread
    if cv2 and mp:
        optic_thread = threading.Thread(target=optic_thread_worker, args=(main_loop,), daemon=True)
        optic_thread.start()
        print("[System]: Optic Protocol module loaded (Status: Standby).")
        
    # Start the Telemetry Watchdog in a parallel thread
    if psutil:
        telemetry_thread = threading.Thread(target=telemetry_thread_worker, daemon=True)
        telemetry_thread.start()
        print("[System]: Telemetry Watchdog loaded (Status: Active).")
        
    # Verify Memory Vault
    if os.path.exists(MEMORY_FILE):
        print("[System]: Memory Cortex linked. Vault data found.")
    else:
        print("[System]: Memory Cortex initialized. Vault is empty.")
    
    async with websockets.serve(bridge_handler, "localhost", 8765):
        await terminal_listener()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[System]: Shutting down...")