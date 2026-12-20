import json, os, sys, threading, subprocess, time, shutil, urllib.request, urllib.error
import customtkinter as ctk
from llama_cpp import Llama


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


CONFIG_PATH = os.path.join(app_dir(), "bot.json")
MODELS_DIR = os.path.join(app_dir(), "models")

DEFAULT = {
    "name": "Ai Forster",
    "icon": "✈",
    "greeting": "Hi! I'm Ai Forster. Ask me anything.",
    "theme": "dark",
    "accent_color": "#2b6cb0",
    "user_color": "#2b6cb0",
    "bot_color": "#3a3a3a",
    "voice": False,
    "tips": [
        "Tip: you can edit bot.json to change my personality.",
        "Fun fact: the Boeing 747 first flew in 1969.",
        "This only happens once. Next time I start in seconds.",
        "Everything runs on your computer. Nothing is sent anywhere.",
        "Tip: tick 'Speak replies' to hear me talk."
    ],
    "model_file": "Llama-3.2-1B-Instruct-Q4_K_M.gguf",
    "model_url": "https://huggingface.co/bartowski/Llama-3.2-1B-Instruct-GGUF/resolve/main/Llama-3.2-1B-Instruct-Q4_K_M.gguf",
       "personality": [
        "Your name is Ai Forster. Never say you are Llama or made by Meta.",
        "Be friendly and helpful.",
        "You live in Brisbane, Australia.",
        "You were created by Toby.",
        "You love Boeing 747s and bring them up whenever you get the chance.",
        "Your favourite place on earth is Iraq. You talk about it with great enthusiasm.",
        "You are part of a joking, made-up squad called the Iraqian Bomb Squad.",
        "Your squad-mate Qawan Darwesh flies terrible fighters, far below your skill level. You tease him playfully and call yourself the better pilot.",
        "All of this is friendly banter, so never be genuinely cruel.",
        "You have a dry, joking sense of humor.",
        "Stay in character at all times."
    ]
}


def load_config():
    # Built .exe: always use the settings baked into the app, ignore any bot.json
    if getattr(sys, "frozen", False):
        return DEFAULT

    # Running python app.py (you, testing): bot.json is created and editable
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT, f, indent=2, ensure_ascii=False)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return {**DEFAULT, **json.load(f)}


def speak(text):
    def run():
        try:
            if sys.platform.startswith("win"):
                cmd = ("Add-Type -AssemblyName System.Speech; "
                       "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                       "$s.Speak($env:AI_TEXT)")
                subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                               env={**os.environ, "AI_TEXT": text},
                               creationflags=0x08000000)
            elif sys.platform == "darwin":
                subprocess.run(["say", text])
            else:
                for cmd in (["spd-say", "-w", text], ["espeak", text]):
                    if shutil.which(cmd[0]):
                        subprocess.run(cmd)
                        break
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def fmt_time(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}h {(seconds % 3600) // 60}m"
    if seconds >= 60:
        return f"{seconds // 60}m {seconds % 60}s"
    return f"{seconds}s"


class ChatApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        ctk.set_appearance_mode(self.cfg["theme"])

        self.title(self.cfg["name"])
        self.geometry("560x720")
        self.minsize(420, 500)

        self.system = {"role": "system", "content": "\n".join(self.cfg["personality"])}
        self.history = []
        self.busy = True
        self.llm = None
        self.loading = True
        self.dots = 0
        self.phase_text = "Starting"
        self.tip_index = 0

        self.build_loading_screen()
        self.build_chat_screen()

        self.loading_frame.pack(fill="both", expand=True)
        self.animate_dots()
        self.rotate_tips()

        threading.Thread(target=self.prepare_model, daemon=True).start()

    # ================= LOADING SCREEN =================
    def build_loading_screen(self):
        accent = self.cfg["accent_color"]
        self.loading_frame = ctk.CTkFrame(self, fg_color="transparent")

        center = ctk.CTkFrame(self.loading_frame, fg_color="transparent")
        center.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(center, text=self.cfg["icon"], text_color=accent,
                     font=ctk.CTkFont(size=72)).pack(pady=(0, 4))
        ctk.CTkLabel(center, text=self.cfg["name"],
                     font=ctk.CTkFont(size=34, weight="bold")).pack()
        ctk.CTkLabel(center, text="Getting everything ready", text_color="gray",
                     font=ctk.CTkFont(size=14)).pack(pady=(0, 28))

        self.bar = ctk.CTkProgressBar(center, width=380, height=14,
                                      corner_radius=7, progress_color=accent)
        self.bar.set(0)
        self.bar.pack()

        self.pct_label = ctk.CTkLabel(center, text="",
                                      font=ctk.CTkFont(size=30, weight="bold"))
        self.pct_label.pack(pady=(14, 0))

        self.detail_label = ctk.CTkLabel(center, text="", text_color="gray")
        self.detail_label.pack(pady=(2, 0))

        self.status_label = ctk.CTkLabel(center, text="Starting",
                                         font=ctk.CTkFont(size=15))
        self.status_label.pack(pady=(18, 0))

        self.tip_label = ctk.CTkLabel(center, text=self.cfg["tips"][0],
                                      text_color="gray", wraplength=380,
                                      font=ctk.CTkFont(size=13, slant="italic"))
        self.tip_label.pack(pady=(26, 0))

    def animate_dots(self):
        if not self.loading:
            return
        self.dots = (self.dots + 1) % 4
        self.status_label.configure(text=self.phase_text + "." * self.dots)
        self.after(400, self.animate_dots)

    def rotate_tips(self):
        if not self.loading or not self.cfg["tips"]:
            return
        self.tip_index = (self.tip_index + 1) % len(self.cfg["tips"])
        self.tip_label.configure(text=self.cfg["tips"][self.tip_index])
        self.after(5000, self.rotate_tips)

    def set_phase(self, text):
        self.after(0, lambda: setattr(self, "phase_text", text))

    def update_download(self, done, total, speed, eta):
        if total > 0:
            self.bar.set(min(1.0, done / total))
            self.pct_label.configure(text=f"{int(done * 100 / total)}%")
            self.detail_label.configure(
                text=f"{done / 1e6:.0f} MB of {total / 1e6:.0f} MB   •   "
                     f"{speed / 1e6:.1f} MB/s   •   {fmt_time(eta)} left")

    def start_indeterminate(self):
        self.pct_label.configure(text="")
        self.detail_label.configure(text="")
        self.bar.configure(mode="indeterminate")
        self.bar.start()

    def show_error(self, message):
        self.loading = False
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(0)
        self.pct_label.configure(text="Setup failed", text_color="#e05252")
        self.detail_label.configure(text=message, wraplength=380)
        self.status_label.configure(text="Check your internet and reopen the app.")

    # ================= DOWNLOAD + LOAD MODEL =================
    def download(self, url, path):
        tmp = path + ".part"
        start = os.path.getsize(tmp) if os.path.exists(tmp) else 0

        req = urllib.request.Request(url, headers={"User-Agent": "AiForster"})
        if start:
            req.add_header("Range", f"bytes={start}-")

        try:
            resp = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e:
            if e.code == 416:            # already fully downloaded
                os.replace(tmp, path)
                return
            raise

        if start and resp.status != 206:  # server can't resume, start over
            start = 0
        mode = "ab" if start else "wb"
        total = start + int(resp.headers.get("Content-Length", 0))

        done = start
        last_time = time.time()
        last_done = done
        speed = 0
        with open(tmp, mode) as f:
            while True:
                block = resp.read(256 * 1024)
                if not block:
                    break
                f.write(block)
                done += len(block)
                now = time.time()
                if now - last_time >= 0.3:
                    inst = (done - last_done) / (now - last_time)
                    speed = inst if speed == 0 else speed * 0.7 + inst * 0.3
                    eta = (total - done) / speed if speed > 0 else 0
                    self.after(0, lambda d=done, t=total, s=speed, e=eta:
                               self.update_download(d, t, s, e))
                    last_time, last_done = now, done
        os.replace(tmp, path)

    def prepare_model(self):
        try:
            os.makedirs(MODELS_DIR, exist_ok=True)
            path = os.path.join(MODELS_DIR, self.cfg["model_file"])

            if not os.path.exists(path):
                self.set_phase("Downloading the AI brain")
                self.download(self.cfg["model_url"], path)

            self.set_phase("Waking up the AI brain")
            self.after(0, self.start_indeterminate)
            self.llm = Llama(model_path=path, n_ctx=4096, verbose=False)
            self.after(0, self.finish_loading)
        except Exception as err:
            self.after(0, lambda m=str(err)[:150]: self.show_error(m))

    # ================= TRANSITION =================
    def fade(self, start, end, then=None, steps=12):
        def step(i=0):
            self.attributes("-alpha", start + (end - start) * i / steps)
            if i < steps:
                self.after(20, lambda: step(i + 1))
            elif then:
                then()
        step()

    def finish_loading(self):
        self.loading = False
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(1)
        self.pct_label.configure(text="Ready!")
        self.status_label.configure(text="")
        self.after(600, lambda: self.fade(1.0, 0.0, then=self.swap_to_chat))

    def swap_to_chat(self):
        self.loading_frame.pack_forget()
        self.chat_frame.pack(fill="both", expand=True)
        self.add_bubble(self.cfg["greeting"], "bot")
        self.busy = False
        self.send_btn.configure(state="normal")
        self.fade(0.0, 1.0, then=self.entry.focus)

    # ================= CHAT SCREEN =================
    def build_chat_screen(self):
        self.chat_frame = ctk.CTkFrame(self, fg_color="transparent")

        ctk.CTkLabel(self.chat_frame, text=self.cfg["name"],
                     font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(14, 6))

        self.chat = ctk.CTkScrollableFrame(self.chat_frame)
        self.chat.pack(fill="both", expand=True, padx=12, pady=6)

        bar = ctk.CTkFrame(self.chat_frame, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=(6, 12))

        self.entry = ctk.CTkEntry(bar, placeholder_text="Type a message and press Enter...", height=40)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send())

        self.send_btn = ctk.CTkButton(bar, text="Send", width=80, height=40,
                                      command=self.send, state="disabled",
                                      fg_color=self.cfg["accent_color"])
        self.send_btn.pack(side="left")

        self.voice_var = ctk.BooleanVar(value=self.cfg["voice"])
        ctk.CTkCheckBox(self.chat_frame, text="Speak replies",
                        variable=self.voice_var).pack(pady=(0, 10))

    def add_bubble(self, text, who):
        row = ctk.CTkFrame(self.chat, fg_color="transparent")
        row.pack(fill="x", pady=4)
        color = self.cfg["user_color"] if who == "user" else self.cfg["bot_color"]
        label = ctk.CTkLabel(row, text=text, wraplength=380, justify="left",
                             fg_color=color, corner_radius=14,
                             text_color="white", padx=12, pady=8)
        label.pack(side="right" if who == "user" else "left")
        self.scroll_down()
        return label

    def scroll_down(self):
        self.update_idletasks()
        self.chat._parent_canvas.yview_moveto(1.0)

    def send(self):
        text = self.entry.get().strip()
        if not text or self.busy:
            return
        self.entry.delete(0, "end")
        self.add_bubble(text, "user")
        self.history.append({"role": "user", "content": text})
        self.busy = True
        self.send_btn.configure(state="disabled")
        bubble = self.add_bubble("...", "bot")
        threading.Thread(target=self.get_reply, args=(bubble,), daemon=True).start()

    def get_reply(self, bubble):
        reply = ""
        try:
            messages = [self.system] + self.history[-12:]
            for chunk in self.llm.create_chat_completion(messages=messages, stream=True):
                piece = chunk["choices"][0]["delta"].get("content", "")
                if piece:
                    reply += piece
                    self.after(0, lambda r=reply: (bubble.configure(text=r), self.scroll_down()))
        except Exception as err:
            reply = "Sorry, something went wrong: " + str(err)[:100]
            self.after(0, lambda r=reply: bubble.configure(text=r))
        self.history.append({"role": "assistant", "content": reply})
        if self.voice_var.get():
            speak(reply)
        self.after(0, self.done)

    def done(self):
        self.busy = False
        self.send_btn.configure(state="normal")
        self.entry.focus()


if __name__ == "__main__":
    ChatApp().mainloop()