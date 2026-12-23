"""Dungeon Data Manager - game RPG mini dengan penyimpanan data JSON.

Jalankan dengan: python main.py
Tidak membutuhkan library eksternal; semua modul berasal dari Python Standard Library.
"""

from __future__ import annotations

import json
import random
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk


APP_DIR = Path(__file__).resolve().parent
SAVE_FILE = APP_DIR / "game_data.json"


@dataclass
class Player:
    name: str = "Hero"
    level: int = 1
    xp: int = 0
    gold: int = 25
    hp: int = 100
    max_hp: int = 100
    potions: int = 2
    wins: int = 0
    losses: int = 0
    rooms: int = 0
    inventory: list[str] = field(default_factory=lambda: ["Pedang Kayu"])


@dataclass
class GameState:
    player: Player = field(default_factory=Player)
    difficulty: str = "Normal"
    last_saved: str = "Belum pernah"


class DataManager:
    """Satu pintu untuk semua operasi data game: save, load, export, dan reset."""

    @staticmethod
    def save(state: GameState) -> None:
        payload = asdict(state)
        payload["last_saved"] = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        SAVE_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        state.last_saved = payload["last_saved"]

    @staticmethod
    def load() -> GameState | None:
        if not SAVE_FILE.exists():
            return None
        try:
            payload = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
            player_data = payload.get("player", {})
            player_fields = {key: player_data[key] for key in asdict(Player()) if key in player_data}
            return GameState(
                player=Player(**player_fields),
                difficulty=payload.get("difficulty", "Normal"),
                last_saved=payload.get("last_saved", "Tidak diketahui"),
            )
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None

    @staticmethod
    def export_copy() -> Path:
        export_file = APP_DIR / f"game_data_backup_{datetime.now():%Y%m%d_%H%M%S}.json"
        shutil.copy2(SAVE_FILE, export_file)
        return export_file


class DungeonApp(tk.Tk):
    COLORS = {"bg": "#101827", "panel": "#182438", "card": "#22324b", "text": "#e8eef7", "muted": "#9fb0c6", "accent": "#56d6a6", "danger": "#ff6b6b", "gold": "#ffd166"}

    def __init__(self) -> None:
        super().__init__()
        self.title("Dungeon Data Manager")
        self.geometry("940x650")
        self.minsize(820, 560)
        self.configure(bg=self.COLORS["bg"])
        self.state = DataManager.load() or GameState()
        self.enemy: dict | None = None
        self.enemy_hp = 0
        self.log_lines: list[str] = []
        self._build_style()
        self._build_ui()
        self.refresh_all()
        self.add_log("Selamat datang di Dungeon Data Manager!")
        self.add_log("Klik 'Jelajah Ruangan' untuk mulai.")

    def _build_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook", background=self.COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=self.COLORS["panel"], foreground=self.COLORS["muted"], padding=(16, 9))
        style.map("TNotebook.Tab", background=[("selected", self.COLORS["accent"])], foreground=[("selected", "#102018")])
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=9)
        style.configure("Accent.TButton", background=self.COLORS["accent"], foreground="#102018")
        style.configure("Danger.TButton", background=self.COLORS["danger"], foreground="#ffffff")
        style.configure("TCombobox", fieldbackground=self.COLORS["card"], foreground=self.COLORS["text"])

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=self.COLORS["bg"])
        header.pack(fill="x", padx=22, pady=(18, 8))
        tk.Label(header, text="⚔  DUNGEON DATA MANAGER", font=("Segoe UI", 22, "bold"), fg=self.COLORS["text"], bg=self.COLORS["bg"]).pack(side="left")
        self.header_stats = tk.Label(header, font=("Segoe UI", 10), fg=self.COLORS["muted"], bg=self.COLORS["bg"])
        self.header_stats.pack(side="right", pady=8)

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        self.game_tab = tk.Frame(self.tabs, bg=self.COLORS["bg"])
        self.data_tab = tk.Frame(self.tabs, bg=self.COLORS["bg"])
        self.tabs.add(self.game_tab, text="  GAMEPLAY  ")
        self.tabs.add(self.data_tab, text="  DATA MANAGER  ")
        self._build_game_tab()
        self._build_data_tab()

    def _card(self, parent: tk.Widget) -> tk.Frame:
        return tk.Frame(parent, bg=self.COLORS["card"], bd=0, highlightthickness=0)

    def _build_game_tab(self) -> None:
        main = tk.Frame(self.game_tab, bg=self.COLORS["bg"])
        main.pack(fill="both", expand=True, padx=4, pady=4)
        left = tk.Frame(main, bg=self.COLORS["bg"], width=285)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)
        right = tk.Frame(main, bg=self.COLORS["bg"])
        right.pack(side="left", fill="both", expand=True)

        self.player_card = self._card(left)
        self.player_card.pack(fill="x", pady=(0, 12))
        self.avatar_canvas = tk.Canvas(
            self.player_card,
            width=128,
            height=128,
            bg=self.COLORS["card"],
            highlightthickness=0,
        )
        self.avatar_canvas.pack(pady=(14, 2))
        self._draw_2bit_avatar()
        self.player_label = tk.Label(self.player_card, justify="left", anchor="w", font=("Segoe UI", 11), fg=self.COLORS["text"], bg=self.COLORS["card"], padx=16, pady=14)
        self.player_label.pack(fill="x")
        self.hp_bar = ttk.Progressbar(self.player_card, maximum=100, length=240)
        self.hp_bar.pack(padx=16, pady=(0, 12), fill="x")

        actions = self._card(left)
        actions.pack(fill="x", pady=(0, 12))
        tk.Label(actions, text="AKSI", font=("Segoe UI", 10, "bold"), fg=self.COLORS["muted"], bg=self.COLORS["card"]).pack(anchor="w", padx=16, pady=(14, 8))
        self.explore_btn = ttk.Button(actions, text="🗺  Jelajah Ruangan", style="Accent.TButton", command=self.explore)
        self.explore_btn.pack(fill="x", padx=14, pady=4)
        self.attack_btn = ttk.Button(actions, text="⚔  Serang", command=self.attack, state="disabled")
        self.attack_btn.pack(fill="x", padx=14, pady=4)
        self.potion_btn = ttk.Button(actions, text="🧪  Pakai Potion", command=self.use_potion)
        self.potion_btn.pack(fill="x", padx=14, pady=(4, 14))

        enemy_card = self._card(right)
        enemy_card.pack(fill="x", pady=(0, 12))
        self.enemy_title = tk.Label(enemy_card, text="Belum ada musuh", font=("Segoe UI", 17, "bold"), fg=self.COLORS["text"], bg=self.COLORS["card"], anchor="w")
        self.enemy_title.pack(fill="x", padx=18, pady=(16, 4))
        self.enemy_info = tk.Label(enemy_card, text="Jelajahi ruangan untuk menemukan kejutan.", font=("Segoe UI", 10), fg=self.COLORS["muted"], bg=self.COLORS["card"], anchor="w")
        self.enemy_info.pack(fill="x", padx=18, pady=(0, 4))
        self.battle_canvas = tk.Canvas(enemy_card, height=170, bg="#101827", highlightthickness=0)
        self.battle_canvas.pack(fill="x", padx=18, pady=(8, 4))
        self._draw_battle_scene()
        self.enemy_bar = ttk.Progressbar(enemy_card, maximum=100, length=420)
        self.enemy_bar.pack(fill="x", padx=18, pady=(4, 16))

        log_card = self._card(right)
        log_card.pack(fill="both", expand=True)
        tk.Label(log_card, text="ACTIVITY LOG", font=("Segoe UI", 10, "bold"), fg=self.COLORS["muted"], bg=self.COLORS["card"], anchor="w").pack(fill="x", padx=16, pady=(14, 4))
        self.log = tk.Text(log_card, bg="#152238", fg=self.COLORS["text"], insertbackground=self.COLORS["text"], relief="flat", font=("Consolas", 10), state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def _draw_2bit_avatar(self) -> None:
        """Gambar karakter 2-bit sederhana dari kotak-kotak pixel."""
        palette = {
            "0": self.COLORS["card"],
            "1": "#101827",  # outline
            "2": "#56d6a6",  # armor
            "3": "#ffd166",  # wajah/aksen
        }
        pixels = (
            "000011110000",
            "000122112000",
            "001233221100",
            "001233221100",
            "001122112200",
            "000222220000",
            "001222222100",
            "012222222210",
            "012222222210",
            "001122112200",
            "001100110000",
            "011000011000",
        )
        self.avatar_canvas.delete("all")
        tile = 9
        offset_x = (128 - len(pixels[0]) * tile) // 2
        offset_y = (128 - len(pixels) * tile) // 2
        for row, line in enumerate(pixels):
            for column, value in enumerate(line):
                if value != "0":
                    x = offset_x + column * tile
                    y = offset_y + row * tile
                    self.avatar_canvas.create_rectangle(
                        x, y, x + tile, y + tile,
                        fill=palette[value], outline=palette[value],
                    )
        self.avatar_canvas.create_text(
            64, 119, text="2-BIT HERO", fill=self.COLORS["muted"],
            font=("Consolas", 8, "bold"),
        )

    def _draw_pixel_fighter(self, x: int, y: int, enemy: bool = False) -> None:
        """Gambar fighter 2-bit di arena menggunakan grid pixel sederhana."""
        palette = {"0": "", "1": "#0a0f18", "2": "#ff6b6b" if enemy else "#56d6a6", "3": "#ffd166"}
        pixels = ("011110", "123321", "123321", "112211", "022220", "122221", "122221", "012210", "011110")
        tile = 10
        for row, line in enumerate(pixels):
            for column, value in enumerate(line):
                if value != "0":
                    left, top = x + column * tile, y + row * tile
                    self.battle_canvas.create_rectangle(left, top, left + tile, top + tile, fill=palette[value], outline=palette[value])

    def _draw_battle_scene(self) -> None:
        """Render arena battle saat game mulai, musuh muncul, atau area aman."""
        self.battle_canvas.delete("all")
        width = max(420, self.battle_canvas.winfo_width())
        self.battle_canvas.create_rectangle(0, 0, width, 170, fill="#101827", outline="")
        self.battle_canvas.create_oval(26, 28, 138, 140, fill="#182438", outline="")
        self.battle_canvas.create_oval(width - 138, 28, width - 26, 140, fill="#182438", outline="")
        self.battle_canvas.create_line(24, 143, width - 24, 143, fill="#56d6a6", width=2)
        self._draw_pixel_fighter(61, 48)
        self.battle_canvas.create_text(86, 158, text="HERO", fill="#56d6a6", font=("Consolas", 9, "bold"))
        if self.enemy:
            self._draw_pixel_fighter(width - 121, 48, enemy=True)
            self.battle_canvas.create_text(width - 86, 158, text="MUSUH", fill="#ff6b6b", font=("Consolas", 9, "bold"))
            self.battle_canvas.create_text(width // 2, 78, text="VS", fill="#ffd166", font=("Consolas", 16, "bold"))
        else:
            self.battle_canvas.create_text(width - 86, 78, text="?", fill="#9fb0c6", font=("Consolas", 30, "bold"))
            self.battle_canvas.create_text(width - 86, 158, text="AREA AMAN", fill="#9fb0c6", font=("Consolas", 9, "bold"))

    def _build_data_tab(self) -> None:
        wrapper = tk.Frame(self.data_tab, bg=self.COLORS["bg"])
        wrapper.pack(fill="both", expand=True, padx=22, pady=22)
        tk.Label(wrapper, text="Pengaturan & Data Pemain", font=("Segoe UI", 18, "bold"), fg=self.COLORS["text"], bg=self.COLORS["bg"]).pack(anchor="w")
        tk.Label(wrapper, text="Semua data disimpan ke game_data.json di folder game.", font=("Segoe UI", 10), fg=self.COLORS["muted"], bg=self.COLORS["bg"]).pack(anchor="w", pady=(3, 18))

        form = self._card(wrapper)
        form.pack(fill="x", pady=(0, 14))
        tk.Label(form, text="Nama pemain", fg=self.COLORS["text"], bg=self.COLORS["card"], font=("Segoe UI", 10, "bold")).grid(row=0, column=0, padx=18, pady=18, sticky="w")
        self.name_var = tk.StringVar()
        tk.Entry(form, textvariable=self.name_var, bg="#152238", fg=self.COLORS["text"], insertbackground=self.COLORS["text"], relief="flat", font=("Segoe UI", 11), width=25).grid(row=0, column=1, padx=8, pady=18, sticky="w")
        tk.Label(form, text="Kesulitan", fg=self.COLORS["text"], bg=self.COLORS["card"], font=("Segoe UI", 10, "bold")).grid(row=1, column=0, padx=18, pady=(0, 18), sticky="w")
        self.difficulty_var = tk.StringVar()
        ttk.Combobox(form, textvariable=self.difficulty_var, values=("Mudah", "Normal", "Sulit"), state="readonly", width=22).grid(row=1, column=1, padx=8, pady=(0, 18), sticky="w")
        ttk.Button(form, text="💾  Simpan perubahan", style="Accent.TButton", command=self.save_data).grid(row=0, column=2, rowspan=2, padx=18, pady=18)

        stats = self._card(wrapper)
        stats.pack(fill="x", pady=(0, 14))
        self.data_stats = tk.Label(stats, justify="left", anchor="w", font=("Consolas", 10), fg=self.COLORS["text"], bg=self.COLORS["card"], padx=18, pady=14)
        self.data_stats.pack(fill="x")

        buttons = tk.Frame(wrapper, bg=self.COLORS["bg"])
        buttons.pack(fill="x")
        ttk.Button(buttons, text="📦  Backup JSON", command=self.export_data).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="🔄  Muat ulang", command=self.reload_data).pack(side="left", padx=8)
        ttk.Button(buttons, text="♻  Data baru", style="Danger.TButton", command=self.reset_data).pack(side="right")
        self.save_status = tk.Label(wrapper, text="", fg=self.COLORS["accent"], bg=self.COLORS["bg"], font=("Segoe UI", 9))
        self.save_status.pack(anchor="w", pady=14)

    def refresh_all(self) -> None:
        p = self.state.player
        self.header_stats.config(text=f"{p.name}   •   Lv {p.level}   •   {p.gold} gold")
        self.player_label.config(text=f"{p.name}\nLevel {p.level}  |  XP {p.xp}/{self.xp_goal()}\n❤️ {p.hp}/{p.max_hp} HP\n💰 {p.gold} gold\n🧪 {p.potions} potion   🏆 {p.wins} menang")
        self.hp_bar["value"] = max(0, p.hp / p.max_hp * 100)
        self.name_var.set(p.name)
        self.difficulty_var.set(self.state.difficulty)
        self.data_stats.config(text=f"Ruangan dijelajah : {p.rooms}\nMusuh dikalahkan   : {p.wins}\nKalah              : {p.losses}\nInventory           : {', '.join(p.inventory)}\nTerakhir disimpan  : {self.state.last_saved}")

    def xp_goal(self) -> int:
        return self.state.player.level * 100

    def add_log(self, text: str) -> None:
        self.log_lines.append(text)
        self.log_lines = self.log_lines[-14:]
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join(f"› {line}" for line in self.log_lines))
        self.log.config(state="disabled")
        self.log.see("end")

    def explore(self) -> None:
        if self.enemy:
            self.add_log("Kalahkan musuh dulu sebelum lanjut menjelajah.")
            return
        p = self.state.player
        p.rooms += 1
        event = random.choices(("enemy", "gold", "potion", "rest"), weights=(60, 16, 12, 12))[0]
        if event == "enemy":
            names = ("Slime Data", "Bug Merah", "Goblin Null", "Exception Beast")
            scale = {"Mudah": 0.8, "Normal": 1.0, "Sulit": 1.3}[self.state.difficulty]
            max_hp = int(random.randint(45, 75) * scale + p.level * 8)
            self.enemy = {"name": random.choice(names), "max_hp": max_hp, "damage": int(random.randint(8, 16) * scale)}
            self.enemy_hp = max_hp
            self.enemy_title.config(text=f"⚠  {self.enemy['name']}")
            self.enemy_info.config(text=f"HP musuh: {max_hp}  •  Serang untuk bertahan!")
            self.enemy_bar["maximum"] = max_hp
            self.enemy_bar["value"] = max_hp
            self._draw_battle_scene()
            self.attack_btn.config(state="normal")
            self.explore_btn.config(state="disabled")
            self.add_log(f"Musuh muncul: {self.enemy['name']} ({max_hp} HP).")
        elif event == "gold":
            amount = random.randint(10, 30)
            p.gold += amount
            self.add_log(f"Kamu menemukan {amount} gold.")
        elif event == "potion":
            p.potions += 1
            self.add_log("Kamu menemukan 1 potion.")
        else:
            p.hp = min(p.max_hp, p.hp + 20)
            self.add_log("Ruangan aman. HP pulih 20.")
        self.refresh_all()

    def attack(self) -> None:
        if not self.enemy:
            return
        p = self.state.player
        damage = random.randint(16, 27) + p.level * 3
        self.enemy_hp -= damage
        self.add_log(f"Seranganmu memberi {damage} damage.")
        if self.enemy_hp <= 0:
            name = self.enemy["name"]
            reward = random.randint(12, 28)
            p.wins += 1
            p.gold += reward
            p.xp += 45
            self.add_log(f"{name} dikalahkan! +{reward} gold, +45 XP.")
            self.enemy = None
            self.enemy_title.config(text="Area aman")
            self.enemy_info.config(text="Jelajahi lagi untuk tantangan berikutnya.")
            self.enemy_bar["value"] = 0
            self._draw_battle_scene()
            self.attack_btn.config(state="disabled")
            self.explore_btn.config(state="normal")
            self.check_level_up()
        else:
            self.enemy_bar["value"] = self.enemy_hp
            self.enemy_info.config(text=f"HP musuh: {self.enemy_hp}/{self.enemy['max_hp']}")
            damage_taken = random.randint(max(3, self.enemy["damage"] - 4), self.enemy["damage"] + 4)
            p.hp -= damage_taken
            self.add_log(f"Musuh membalas {damage_taken} damage.")
            if p.hp <= 0:
                p.hp = p.max_hp // 2
                p.losses += 1
                p.gold = max(0, p.gold - 10)
                self.enemy = None
                self.attack_btn.config(state="disabled")
                self.explore_btn.config(state="normal")
                self.enemy_title.config(text="Kamu tumbang, tapi bangkit lagi")
                self.enemy_info.config(text="-10 gold • HP dipulihkan setengah.")
                self.enemy_bar["value"] = 0
                self._draw_battle_scene()
                self.add_log("Kamu kalah. Data tetap aman dan permainan berlanjut.")
        self.refresh_all()

    def check_level_up(self) -> None:
        p = self.state.player
        while p.xp >= self.xp_goal():
            p.xp -= self.xp_goal()
            p.level += 1
            p.max_hp += 15
            p.hp = p.max_hp
            self.add_log(f"LEVEL UP! Sekarang level {p.level}, HP maksimum bertambah.")

    def use_potion(self) -> None:
        p = self.state.player
        if p.potions <= 0:
            self.add_log("Potion habis. Cari di ruangan lain.")
        elif p.hp >= p.max_hp:
            self.add_log("HP kamu sudah penuh.")
        else:
            p.potions -= 1
            healed = min(35, p.max_hp - p.hp)
            p.hp += healed
            self.add_log(f"Potion digunakan. HP pulih {healed}.")
        self.refresh_all()

    def save_data(self) -> None:
        name = self.name_var.get().strip() or "Hero"
        self.state.player.name = name[:24]
        self.state.difficulty = self.difficulty_var.get() or "Normal"
        try:
            DataManager.save(self.state)
            self.save_status.config(text=f"Data tersimpan: {SAVE_FILE.name} ({self.state.last_saved})")
            self.add_log("Progress berhasil disimpan ke file JSON.")
            self.refresh_all()
        except OSError as exc:
            messagebox.showerror("Gagal menyimpan", str(exc))

    def export_data(self) -> None:
        if not SAVE_FILE.exists():
            self.save_data()
        try:
            path = DataManager.export_copy()
            self.save_status.config(text=f"Backup dibuat: {path.name}")
        except OSError as exc:
            messagebox.showerror("Gagal backup", str(exc))

    def reload_data(self) -> None:
        loaded = DataManager.load()
        if loaded is None:
            self.save_status.config(text="Belum ada data save yang valid.")
            return
        self.state = loaded
        self.enemy = None
        self.attack_btn.config(state="disabled")
        self.explore_btn.config(state="normal")
        self._draw_battle_scene()
        self.refresh_all()
        self.save_status.config(text="Data berhasil dimuat ulang.")
        self.add_log("Save terakhir dimuat dari JSON.")

    def reset_data(self) -> None:
        if not messagebox.askyesno("Data baru", "Mulai game baru? Progress sekarang akan dihapus dari aplikasi."):
            return
        self.state = GameState()
        self.enemy = None
        self.attack_btn.config(state="disabled")
        self.explore_btn.config(state="normal")
        self._draw_battle_scene()
        self.refresh_all()
        self.save_status.config(text="Data baru dibuat. Klik Simpan perubahan untuk menyimpannya.")
        self.add_log("Game baru dimulai.")


if __name__ == "__main__":
    app = DungeonApp()
    app.mainloop()
