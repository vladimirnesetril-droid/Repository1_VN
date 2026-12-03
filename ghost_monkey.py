import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import time
from pynput import mouse, keyboard

class GhostMonkeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("GhostMonkey Portable")
        self.root.geometry("380x290")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)

        self.events = []
        self.is_recording = False
        self.is_playing = False
        self.last_time = 0

        self.mouse_listener = None
        self.keyboard_listener = None
        self.hotkey_listener = None

        self.mouse_ctrl = mouse.Controller()
        self.kb_ctrl = keyboard.Controller()

        self._build_ui()
        self._start_global_killswitch()

    def _build_ui(self):
        self.status_var = tk.StringVar(value="Připraveno (Nouzové stop: F8)")
        lbl_status = tk.Label(self.root, textvariable=self.status_var, font=("Segoe UI", 10, "bold"), fg="#1a5fb4")
        lbl_status.pack(pady=(12, 8))

        self.count_var = tk.StringVar(value="Počet akcí v paměti: 0")
        lbl_count = tk.Label(self.root, textvariable=self.count_var, font=("Segoe UI", 9))
        lbl_count.pack(pady=(0, 10))

        frame_ctrl = tk.Frame(self.root)
        frame_ctrl.pack(pady=5)

        self.btn_rec = tk.Button(frame_ctrl, text="● Nahrávat", width=12, bg="#ffdddd", command=self.start_recording)
        self.btn_rec.grid(row=0, column=0, padx=5, pady=5)

        self.btn_stop = tk.Button(frame_ctrl, text="■ Stop (F8)", width=12, state=tk.DISABLED, command=self.stop_all)
        self.btn_stop.grid(row=0, column=1, padx=5, pady=5)

        self.btn_play = tk.Button(frame_ctrl, text="▶ Přehrát", width=12, bg="#ddffdd", command=self.start_playback)
        self.btn_play.grid(row=0, column=2, padx=5, pady=5)

        frame_opts = tk.Frame(self.root)
        frame_opts.pack(pady=10)

        tk.Label(frame_opts, text="Opakování (0 = nekonečno):").grid(row=0, column=0, padx=5)
        self.repeat_var = tk.StringVar(value="1")
        tk.Entry(frame_opts, textvariable=self.repeat_var, width=6, justify="center").grid(row=0, column=1, padx=5)

        tk.Label(frame_opts, text="Rychlost (násobek):").grid(row=1, column=0, padx=5, pady=5)
        self.speed_var = tk.StringVar(value="1.0")
        tk.Entry(frame_opts, textvariable=self.speed_var, width=6, justify="center").grid(row=1, column=1, padx=5, pady=5)

        frame_file = tk.Frame(self.root)
        frame_file.pack(pady=10)

        tk.Button(frame_file, text="Uložit do TXT", width=15, command=self.save_to_txt).grid(row=0, column=0, padx=8)
        tk.Button(frame_file, text="Načíst z TXT", width=15, command=self.load_from_txt).grid(row=0, column=1, padx=8)

    def _start_global_killswitch(self):
        def on_press(key):
            if key == keyboard.Key.f8:
                self.root.after(0, self.stop_all)

        self.hotkey_listener = keyboard.Listener(on_press=on_press)
        self.hotkey_listener.daemon = True
        self.hotkey_listener.start()

    def _record_delay(self):
        now = time.perf_counter()
        delay = now - self.last_time
        self.last_time = now
        if delay > 0.005:
            self.events.append(f"WAIT {delay:.3f}")

    # --- NAHRÁVÁNÍ ---
    def start_recording(self):
        if self.is_recording or self.is_playing:
            return
        self.events = []
        self.is_recording = True
        self.last_time = time.perf_counter()
        self._update_ui_state(recording=True)
        self.status_var.set("NAHRÁVÁM... (Stiskni F8 pro ukončení)")

        def on_click(x, y, button, pressed):
            if not self.is_recording:
                return False
            self._record_delay()
            btn_name = button.name
            action = "DOWN" if pressed else "UP"
            self.events.append(f"MOUSE_CLICK {btn_name} {action} {int(x)} {int(y)}")
            self.root.after(0, lambda: self.count_var.set(f"Počet akcí v paměti: {len(self.events)}"))

        def on_scroll(x, y, dx, dy):
            if not self.is_recording:
                return False
            self._record_delay()
            self.events.append(f"MOUSE_SCROLL {dx} {dy} {int(x)} {int(y)}")
            self.root.after(0, lambda: self.count_var.set(f"Počet akcí v paměti: {len(self.events)}"))

        def on_key_press(key):
            if not self.is_recording or key == keyboard.Key.f8:
                return
            self._record_delay()
            key_str = self._serialize_key(key)
            self.events.append(f"KEY_DOWN {key_str}")
            self.root.after(0, lambda: self.count_var.set(f"Počet akcí v paměti: {len(self.events)}"))

        def on_key_release(key):
            if not self.is_recording or key == keyboard.Key.f8:
                return
            self._record_delay()
            key_str = self._serialize_key(key)
            self.events.append(f"KEY_UP {key_str}")
            self.root.after(0, lambda: self.count_var.set(f"Počet akcí v paměti: {len(self.events)}"))

        self.mouse_listener = mouse.Listener(on_click=on_click, on_scroll=on_scroll)
        self.keyboard_listener = keyboard.Listener(on_press=on_key_press, on_release=on_key_release)
        self.mouse_listener.start()
        self.keyboard_listener.start()

    # --- PŘEHRÁVÁNÍ ---
    def start_playback(self):
        if self.is_recording or self.is_playing:
            return
        if not self.events:
            messagebox.showwarning("Prázdný záznam", "Nejprve nahraj nebo načti nějaké makro.")
            return

        try:
            repeats = int(self.repeat_var.get())
            speed = float(self.speed_var.get())
            if speed <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Chyba nastavení", "Opakování musí být celé číslo (0+) a rychlost kladné číslo.")
            return

        self.is_playing = True
        self._update_ui_state(playing=True)
        threading.Thread(target=self._playback_worker, args=(repeats, speed), daemon=True).start()

    def _playback_worker(self, repeats, speed):
        loop_count = 0
        while self.is_playing:
            if repeats > 0 and loop_count >= repeats:
                break
            loop_count += 1
            inf_txt = "∞" if repeats == 0 else str(repeats)
            self.root.after(0, lambda lc=loop_count: self.status_var.set(f"PŘEHRÁVÁM: Smyčka {lc} / {inf_txt} (Stop: F8)"))

            for line in self.events:
                if not self.is_playing:
                    break
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                parts = line.split(" ")
                cmd = parts[0]

                try:
                    if cmd == "WAIT":
                        delay = float(parts[1]) / speed
                        end_wait = time.perf_counter() + delay
                        while self.is_playing and time.perf_counter() < end_wait:
                            time.sleep(min(0.02, end_wait - time.perf_counter()))

                    elif cmd == "MOUSE_CLICK":
                        btn = getattr(mouse.Button, parts[1])
                        action = parts[2]
                        x, y = int(parts[3]), int(parts[4])
                        self.mouse_ctrl.position = (x, y)
                        if action == "DOWN":
                            self.mouse_ctrl.press(btn)
                        elif action == "UP":
                            self.mouse_ctrl.release(btn)

                    elif cmd == "MOUSE_SCROLL":
                        dx, dy = int(parts[1]), int(parts[2])
                        x, y = int(parts[3]), int(parts[4])
                        self.mouse_ctrl.position = (x, y)
                        self.mouse_ctrl.scroll(dx, dy)

                    elif cmd == "KEY_DOWN":
                        k = self._deserialize_key(parts[1])
                        self.kb_ctrl.press(k)

                    elif cmd == "KEY_UP":
                        k = self._deserialize_key(parts[1])
                        self.kb_ctrl.release(k)
                except Exception as e:
                    print(f"Chyba na řádku '{line}': {e}")

        self.root.after(0, self.stop_all)

    def stop_all(self):
        self.is_recording = False
        self.is_playing = False
        if self.mouse_listener:
            self.mouse_listener.stop()
            self.mouse_listener = None
        if self.keyboard_listener:
            self.keyboard_listener.stop()
            self.keyboard_listener = None

        # Pojistka: uvolní případně zaseknuté modifikátory (Ctrl, Shift, Alt)
        for mod in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.shift, keyboard.Key.alt_l):
            try:
                self.kb_ctrl.release(mod)
            except Exception:
                pass

        if self.events and "MOUSE_CLICK left DOWN" in self.events[-1]:
            self.events.pop()
            if self.events and self.events[-1].startswith("WAIT"):
                self.events.pop()

        self.count_var.set(f"Počet akcí v paměti: {len(self.events)}")
        self._update_ui_state(idle=True)
        self.status_var.set("Zastaveno / Připraveno (Stop: F8)")

    def _update_ui_state(self, recording=False, playing=False, idle=False):
        if recording or playing:
            self.btn_rec.config(state=tk.DISABLED)
            self.btn_play.config(state=tk.DISABLED)
            self.btn_stop.config(state=tk.NORMAL)
        elif idle:
            self.btn_rec.config(state=tk.NORMAL)
            self.btn_play.config(state=tk.NORMAL)
            self.btn_stop.config(state=tk.DISABLED)

    # --- VYLEPŠENÁ SERIALIZACE KLÁVES (podpora Ctrl+C, Ctrl+V apod.) ---
    def _serialize_key(self, key):
        if isinstance(key, keyboard.Key):
            return f"Key.{key.name}"
        # Pokud má klávesa virtuální kód (např. A-Z, 0-9), uložíme jej s čitelným popiskem
        if hasattr(key, 'vk') and key.vk is not None:
            if 65 <= key.vk <= 90 or 48 <= key.vk <= 57:
                return f"VK:{key.vk}:{chr(key.vk)}"
            return f"VK:{key.vk}"
        if hasattr(key, 'char') and key.char is not None and key.char.isprintable():
            if key.char == " ":
                return "Key.space"
            return f"CHAR:{key.char}"
        return f"CHAR:{repr(key)}"

    def _deserialize_key(self, key_str):
        if key_str.startswith("Key."):
            attr = key_str.split(".", 1)[1]
            return getattr(keyboard.Key, attr)
        elif key_str.startswith("VK:"):
            # Formát "VK:67:C" nebo "VK:67" -> vezme prostřední číslo 67
            vk_code = int(key_str.split(":")[1])
            return keyboard.KeyCode.from_vk(vk_code)
        elif key_str.startswith("CHAR:"):
            return key_str.split(":", 1)[1]
        return key_str

    # --- UKLÁDÁNÍ A NAČÍTÁNÍ TXT ---
    def save_to_txt(self):
        if not self.events:
            messagebox.showwarning("Prázdný záznam", "Není co uložit.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Textové soubory", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write("# GhostMonkey Makro - můžete libovolně upravovat\n")
                f.write("# Příkazy: WAIT <sekundy>, MOUSE_CLICK <left|right> <DOWN|UP> <X> <Y>, KEY_DOWN <klávesa>, KEY_UP <klávesa>\n\n")
                for line in self.events:
                    f.write(line + "\n")
            self.status_var.set("Uloženo do TXT")

    def load_from_txt(self):
        path = filedialog.askopenfilename(filetypes=[("Textové soubory", "*.txt")])
        if path:
            with open(path, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f.readlines() if l.strip() and not l.strip().startswith("#")]
            self.events = lines
            self.count_var.set(f"Počet akcí v paměti: {len(self.events)}")
            self.status_var.set("Načteno z TXT")

if __name__ == "__main__":
    root = tk.Tk()
    app = GhostMonkeyApp(root)
    root.mainloop()
