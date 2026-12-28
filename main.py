"""Mini top-down dungeon action game with JSON saves.

Run with: python main.py
"""

from __future__ import annotations

import json
import math
import random
import shutil
import time
import tkinter as tk
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TypedDict

import pandas as pd
import style as game_style


APP_DIR = Path(__file__).resolve().parent
SAVE_FILE = APP_DIR / "game_data.json"
SESSION_FILE = APP_DIR / "game_sessions.csv"
SESSION_COLUMNS = (
    "session_id",
    "started_at",
    "difficulty",
    "outcome",
    "duration_seconds",
    "enemies_killed",
    "shots_fired",
    "shots_hit",
    "damage_taken",
    "potions_used",
    "gold_earned",
    "xp_earned",
)

WIDTH = 760
HEIGHT = 520


class SessionMetrics(TypedDict):
    session_id: str
    started_at: str
    difficulty: str
    outcome: str
    duration_seconds: float
    enemies_killed: int
    shots_fired: int
    shots_hit: int
    damage_taken: int
    potions_used: int
    gold_earned: int
    xp_earned: int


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
    inventory: list[str] = field(default_factory=lambda: ["Pistol Pixel"])


@dataclass
class GameState:
    player: Player = field(default_factory=Player)
    difficulty: str = "Normal"
    last_saved: str = "Belum pernah"


class DataManager:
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

    @staticmethod
    def record_session(session: SessionMetrics) -> None:
        if SESSION_FILE.exists():
            DataManager.load_sessions()
        pd.DataFrame([session], columns=SESSION_COLUMNS).to_csv(
            SESSION_FILE,
            mode="a",
            header=not SESSION_FILE.exists(),
            index=False,
            encoding="utf-8",
        )

    @staticmethod
    def load_sessions() -> pd.DataFrame:
        if not SESSION_FILE.exists():
            return pd.DataFrame(columns=SESSION_COLUMNS)
        sessions = pd.read_csv(SESSION_FILE)
        missing_columns = set(SESSION_COLUMNS).difference(sessions.columns)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Kolom wajib tidak ditemukan di {SESSION_FILE.name}: {missing}")
        return sessions


class DungeonApp(tk.Tk):
    COLORS = game_style.COLORS

    def __init__(self) -> None:
        super().__init__()
        self.title("Pixel Dungeon - Action")
        self.geometry("1120x700")
        self.minsize(980, 620)
        self.configure(bg=self.COLORS["bg"])
        self.state = DataManager.load() or GameState()

        self.keys: set[str] = set()
        self.mouse_x = WIDTH // 2
        self.mouse_y = HEIGHT // 2
        self.player_x = WIDTH // 2
        self.player_y = HEIGHT // 2
        self.player_radius = 17
        self.invincible = 0
        self.shoot_cooldown = 0
        self.game_running = False
        self.paused = False
        self.wave = 1
        self.wave_timer = 0
        self.enemies: list[dict] = []
        self.bullets: list[dict] = []
        self.enemy_bullets: list[dict] = []
        self.particles: list[dict] = []
        self.log_lines: list[str] = []
        self.animation_frame = 0
        self.player_moving = False
        self.player_attacking = 0
        self.boss_spawned = False
        self.small_enemy_count = 0
        self._background_item_limit: int | None = None
        self.session_metrics: SessionMetrics | None = None
        self.session_started_at: float | None = None

        game_style.configure_styles(self)
        self._build_pixel_sprites()
        self._build_ui()
        self.refresh_all()
        self.refresh_analytics()
        self.add_log("WASD / panah untuk bergerak.")
        self.add_log("Arahkan mouse dan klik kiri atau tekan Space untuk menembak.")

        self.bind("<KeyPress>", self.on_key_press)
        self.bind("<KeyRelease>", self.on_key_release)
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self.after(16, self.game_loop)

    def _create_pixel_sprite(
        self,
        pixels: tuple[str, ...],
        palette: dict[str, str],
        tile: int,
        transparent_values: frozenset[str] = frozenset(),
        opaque_top_rows: int = 0,
    ) -> tk.PhotoImage:
        image = tk.PhotoImage(
            master=self,
            width=len(pixels[0]) * tile,
            height=len(pixels) * tile,
        )
        for row, line in enumerate(pixels):
            for column, value in enumerate(line):
                if value in transparent_values and row >= opaque_top_rows:
                    continue
                left, top = column * tile, row * tile
                image.put(
                    palette[value],
                    to=(left, top, left + tile, top + tile),
                )
        return image

    def _build_pixel_sprites(self) -> None:
        player_pixels = (
            "00111100",
            "01222210",
            "12333210",
            "11233110",
            "01133110",
            "00222200",
            "02222220",
            "12222221",
            "22022022",
            "22022022",
        )
        self.player_sprite = self._create_pixel_sprite(
            player_pixels,
            {"0": "#d8e0c8", "1": "#151c17", "2": "#56d6a6", "3": "#ffd166"},
            tile=5,
            transparent_values=frozenset(("0",)),
            opaque_top_rows=2,
        )

        enemy_pixels = (
            "00111100",
            "01222210",
            "12222221",
            "12222221",
            "11233211",
            "11233211",
            "01222210",
            "02200220",
        )
        self.enemy_sprites = {
            kind: self._create_pixel_sprite(
                enemy_pixels,
                {
                    "0": "#0d1420",
                    "1": "#24131a",
                    "2": "#9d7cff" if kind == "shooter" else "#ff6b6b",
                    "3": "#ffd166",
                },
                tile=5,
            )
            for kind in ("chaser", "shooter")
        }

        boss_pixels = (
            "00111111100",
            "01222222210",
            "12222222221",
            "12333333321",
            "12311111121",
            "12333333321",
            "12222222221",
            "11222222211",
            "11122222111",
            "11010010111",
        )
        self.boss_sprite = self._create_pixel_sprite(
            boss_pixels,
            {"0": "#0d1420", "1": "#301a24", "2": "#a8894a", "3": "#ff6b6b"},
            tile=7,
        )

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=self.COLORS["bg"])
        header.pack(fill="x", padx=18, pady=(14, 8))
        tk.Label(header, text="PIXEL DUNGEON", font=("Segoe UI", 20, "bold"), fg=self.COLORS["text"], bg=self.COLORS["bg"]).pack(side="left")
        self.header_stats = tk.Label(header, font=("Segoe UI", 10), fg=self.COLORS["muted"], bg=self.COLORS["bg"])
        self.header_stats.pack(side="right", pady=7)

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.game_tab = tk.Frame(self.tabs, bg=self.COLORS["bg"])
        self.data_tab = tk.Frame(self.tabs, bg=self.COLORS["bg"])
        self.tabs.add(self.game_tab, text="  ACTION  ")
        self.tabs.add(self.data_tab, text="  DATA  ")
        self.analytics_tab = tk.Frame(self.tabs, bg=self.COLORS["bg"])
        self.tabs.add(self.analytics_tab, text="  ANALYTICS  ")
        self._build_game_tab()
        self._build_data_tab()
        self._build_analytics_tab()

    def _build_game_tab(self) -> None:
        main = tk.Frame(self.game_tab, bg=self.COLORS["bg"])
        main.pack(fill="both", expand=True, padx=4, pady=4)

        left = tk.Frame(main, bg=self.COLORS["bg"], width=290)
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)

        player_card = game_style.card(left)
        player_card.pack(fill="x", pady=(0, 10))
        self.player_label = tk.Label(player_card, justify="left", anchor="w", font=("Segoe UI", 11), fg=self.COLORS["text"], bg=self.COLORS["card"], padx=14, pady=10)
        self.player_label.pack(fill="x")
        self.hp_bar = ttk.Progressbar(player_card, maximum=100)
        self.hp_bar.pack(fill="x", padx=14, pady=(0, 12))

        controls = game_style.card(left)
        controls.pack(fill="x", pady=(0, 10))
        tk.Label(controls, text="CONTROLS", font=("Segoe UI", 10, "bold"), fg=self.COLORS["muted"], bg=self.COLORS["card"]).pack(anchor="w", padx=14, pady=(12, 6))
        tk.Label(controls, text="WASD / Panah  Bergerak\nMouse / Aim      Bidik\nKlik kiri / Spasi Tembak\nE                Potion\nP                Pause", justify="left", font=("Consolas", 10), fg=self.COLORS["text"], bg=self.COLORS["card"]).pack(anchor="w", padx=14, pady=(0, 12))

        self.start_btn = ttk.Button(left, text="Mulai Wave", style="Accent.TButton", command=self.start_game)
        self.start_btn.pack(fill="x", pady=(0, 6))
        self.pause_btn = ttk.Button(left, text="Pause", command=self.toggle_pause, state="disabled")
        self.pause_btn.pack(fill="x", pady=(0, 6))
        ttk.Button(left, text="Gunakan Potion", command=self.use_potion).pack(fill="x", pady=(0, 6))
        ttk.Button(left, text="Simpan Progress", command=self.save_data).pack(fill="x")

        right = tk.Frame(main, bg=self.COLORS["bg"])
        right.pack(side="left", fill="both", expand=True)
        arena_card = game_style.card(right)
        arena_card.pack(fill="both", expand=True)
        self.wave_label = tk.Label(arena_card, text="ARENA  •  TEKAN MULAI WAVE", font=("Segoe UI", 11, "bold"), fg=self.COLORS["gold"], bg=self.COLORS["card"], anchor="w")
        self.wave_label.pack(fill="x", padx=10, pady=(8, 4))
        self.canvas = tk.Canvas(arena_card, width=WIDTH, height=HEIGHT, bg="#0d1420", highlightthickness=0)
        self.canvas.pack(padx=10, pady=(0, 8), fill="both", expand=True)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Button-1>", lambda _event: self.shoot())

        self.log_card = game_style.card(right)
        self.log_card.pack(fill="x", pady=(8, 0))
        self.log = tk.Text(self.log_card, height=4, bg="#152238", fg=self.COLORS["text"], relief="flat", font=("Consolas", 9), state="disabled", wrap="word")
        self.log.pack(fill="x", padx=8, pady=8)

        self._draw_arena()

    def _build_data_tab(self) -> None:
        wrapper = tk.Frame(self.data_tab, bg=self.COLORS["bg"])
        wrapper.pack(fill="both", expand=True, padx=22, pady=22)
        tk.Label(wrapper, text="Pengaturan & Data Pemain", font=("Segoe UI", 18, "bold"), fg=self.COLORS["text"], bg=self.COLORS["bg"]).pack(anchor="w")
        tk.Label(wrapper, text="Semua data disimpan ke game_data.json.", font=("Segoe UI", 10), fg=self.COLORS["muted"], bg=self.COLORS["bg"]).pack(anchor="w", pady=(3, 18))

        form = game_style.card(wrapper)
        form.pack(fill="x", pady=(0, 14))
        tk.Label(form, text="Nama pemain", fg=self.COLORS["text"], bg=self.COLORS["card"], font=("Segoe UI", 10, "bold")).grid(row=0, column=0, padx=18, pady=18, sticky="w")
        self.name_var = tk.StringVar()
        tk.Entry(form, textvariable=self.name_var, bg="#152238", fg=self.COLORS["text"], insertbackground=self.COLORS["text"], relief="flat", font=("Segoe UI", 11), width=25).grid(row=0, column=1, padx=8, pady=18, sticky="w")
        tk.Label(form, text="Kesulitan", fg=self.COLORS["text"], bg=self.COLORS["card"], font=("Segoe UI", 10, "bold")).grid(row=1, column=0, padx=18, pady=(0, 18, ), sticky="w")
        self.difficulty_var = tk.StringVar()
        ttk.Combobox(form, textvariable=self.difficulty_var, values=("Mudah", "Normal", "Sulit"), state="readonly", width=22).grid(row=1, column=1, padx=8, pady=(0, 18), sticky="w")
        ttk.Button(form, text="Simpan perubahan", style="Accent.TButton", command=self.save_data).grid(row=0, column=2, rowspan=2, padx=18, pady=18)

        stats = game_style.card(wrapper)
        stats.pack(fill="x", pady=(0, 14))
        self.data_stats = tk.Label(stats, justify="left", anchor="w", font=("Consolas", 10), fg=self.COLORS["text"], bg=self.COLORS["card"], padx=18, pady=14)
        self.data_stats.pack(fill="x")

        buttons = tk.Frame(wrapper, bg=self.COLORS["bg"])
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Backup JSON", command=self.export_data).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Muat ulang", command=self.reload_data).pack(side="left", padx=8)
        ttk.Button(buttons, text="Data baru", style="Danger.TButton", command=self.reset_data).pack(side="right")
        self.save_status = tk.Label(wrapper, text="", fg=self.COLORS["accent"], bg=self.COLORS["bg"], font=("Segoe UI", 9))
        self.save_status.pack(anchor="w", pady=14)

    def _build_analytics_tab(self) -> None:
        wrapper = tk.Frame(self.analytics_tab, bg=self.COLORS["bg"])
        wrapper.pack(fill="both", expand=True, padx=22, pady=22)
        header = tk.Frame(wrapper, bg=self.COLORS["bg"])
        header.pack(fill="x", pady=(0, 12))
        tk.Label(
            header,
            text="Analitik Permainan",
            font=("Segoe UI", 18, "bold"),
            fg=self.COLORS["text"],
            bg=self.COLORS["bg"],
        ).pack(side="left")
        ttk.Button(header, text="Perbarui analitik", command=self.refresh_analytics).pack(side="right")
        tk.Label(
            wrapper,
            text=f"Riwayat sesi dibaca dan diringkas dengan Pandas dari {SESSION_FILE.name}.",
            font=("Segoe UI", 10),
            fg=self.COLORS["muted"],
            bg=self.COLORS["bg"],
        ).pack(anchor="w", pady=(0, 12))
        self.analytics_output = tk.Text(
            wrapper,
            bg="#152238",
            fg=self.COLORS["text"],
            insertbackground=self.COLORS["text"],
            relief="flat",
            font=("Consolas", 11),
            state="disabled",
            wrap="word",
            padx=16,
            pady=14,
        )
        self.analytics_output.pack(fill="both", expand=True)

    def refresh_all(self) -> None:
        p = self.state.player
        goal = p.level * 100
        self.header_stats.config(text=f"{p.name}  •  Lv {p.level}  •  {p.gold} gold")
        self.player_label.config(text=f"{p.name}\nLevel {p.level}  |  XP {p.xp}/{goal}\nHP {p.hp}/{p.max_hp}\nGold {p.gold}  |  Potions {p.potions}\nWins {p.wins}")
        self.hp_bar["value"] = max(0, p.hp / p.max_hp * 100)
        self.name_var.set(p.name)
        self.difficulty_var.set(self.state.difficulty)
        self.data_stats.config(text=f"Ruangan dijelajah : {p.rooms}\nMusuh dikalahkan   : {p.wins}\nKalah              : {p.losses}\nInventory           : {', '.join(p.inventory)}\nTerakhir disimpan  : {self.state.last_saved}")

    def add_log(self, text: str) -> None:
        self.log_lines.append(text)
        self.log_lines = self.log_lines[-8:]
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join("› " + line for line in self.log_lines))
        self.log.config(state="disabled")
        self.log.see("end")

    def on_key_press(self, event: tk.Event) -> None:
        key = event.keysym.lower()
        was_down = key in self.keys
        self.keys.add(key)
        if was_down:
            return
        if key == "space":
            self.shoot()
        elif key == "e":
            self.use_potion()
        elif key == "p":
            self.toggle_pause()

    def on_key_release(self, event: tk.Event) -> None:
        self.keys.discard(event.keysym.lower())

    def on_mouse_move(self, event: tk.Event) -> None:
        self.mouse_x = event.x
        self.mouse_y = event.y

    def start_game(self) -> None:
        self._finish_session("ditinggalkan")
        if self.state.player.hp <= 0:
            self.state.player.hp = self.state.player.max_hp
        self.player_x = WIDTH // 2
        self.player_y = HEIGHT // 2
        self.keys.clear()
        self.game_running = True
        self.paused = False
        self.pause_btn.config(text="Pause", state="normal")
        self.wave = 1
        self.boss_spawned = False
        self.small_enemy_count = 7
        self.enemies.clear()
        self.bullets.clear()
        self.enemy_bullets.clear()
        self.particles.clear()
        self.state.player.rooms += 1
        self.session_metrics = {
            "session_id": uuid.uuid4().hex,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "difficulty": self.state.difficulty,
            "outcome": "",
            "duration_seconds": 0.0,
            "enemies_killed": 0,
            "shots_fired": 0,
            "shots_hit": 0,
            "damage_taken": 0,
            "potions_used": 0,
            "gold_earned": 0,
            "xp_earned": 0,
        }
        self.session_started_at = time.perf_counter()
        self.spawn_wave()
        self.start_btn.config(text="Mulai Ulang")
        self.add_log("Wave 1 dimulai!")
        self.refresh_all()

    def toggle_pause(self) -> None:
        if not self.game_running:
            return
        self.paused = not self.paused
        self.pause_btn.config(text="Lanjutkan" if self.paused else "Pause")
        if self.paused:
            self.keys.clear()
            self.wave_label.config(text="ARENA  •  PAUSED")
        else:
            phase_text = "RAJA MUSUH" if self.boss_spawned else f"MUSUH KECIL {len(self.enemies)} / 7"
            self.wave_label.config(text=f"ARENA  •  {phase_text}")

    def spawn_wave(self) -> None:
        difficulty = {"Mudah": 0.8, "Normal": 1.0, "Sulit": 1.25}[self.state.difficulty]
        for _ in range(7):
            side = random.choice(("left", "right", "top", "bottom"))
            if side == "left":
                x, y = 25, random.randint(40, HEIGHT - 40)
            elif side == "right":
                x, y = WIDTH - 25, random.randint(40, HEIGHT - 40)
            elif side == "top":
                x, y = random.randint(40, WIDTH - 40), 25
            else:
                x, y = random.randint(40, WIDTH - 40), HEIGHT - 25
            kind = random.choice(("chaser", "chaser", "shooter"))
            hp = int(random.randint(35, 55) * difficulty + self.wave * 4)
            speed = random.uniform(0.65, 1.15) * (1 + self.wave * 0.025)
            self.enemies.append({"x": x, "y": y, "hp": hp, "max_hp": hp, "radius": 15, "kind": kind, "speed": speed, "cooldown": random.randint(40, 90), "hit_flash": 0})
        self.small_enemy_count = 7
        self.boss_spawned = False

    def spawn_boss(self) -> None:
        difficulty = {"Mudah": 0.8, "Normal": 1.0, "Sulit": 1.25}[self.state.difficulty]
        boss_hp = int((320 + self.wave * 20) * difficulty)
        self.enemies.append({
            "x": WIDTH // 2,
            "y": 85,
            "hp": boss_hp,
            "max_hp": boss_hp,
            "radius": 38,
            "kind": "boss",
            "speed": 0.72,
            "cooldown": 55,
            "hit_flash": 0,
        })
        self.boss_spawned = True
        self.add_log("Raja musuh muncul! Habiskan dia.")

    def shoot(self) -> None:
        if not self.game_running or self.paused or self.shoot_cooldown > 0:
            return
        dx = self.mouse_x - self.player_x
        dy = self.mouse_y - self.player_y
        length = math.hypot(dx, dy)
        if length < 1:
            return
        dx, dy = dx / length, dy / length
        damage = 18 + self.state.player.level * 3
        self.bullets.append({"x": self.player_x + dx * 22, "y": self.player_y + dy * 22, "dx": dx * 8, "dy": dy * 8, "damage": damage, "life": 75})
        self.shoot_cooldown = 12
        self.player_attacking = 8
        if self.session_metrics is not None:
            self.session_metrics["shots_fired"] += 1

    def use_potion(self) -> None:
        if self.game_running and self.paused:
            return
        p = self.state.player
        if p.potions <= 0:
            self.add_log("Potion habis.")
        elif p.hp >= p.max_hp:
            self.add_log("HP sudah penuh.")
        else:
            p.potions -= 1
            healed = min(40, p.max_hp - p.hp)
            p.hp += healed
            if self.session_metrics is not None:
                self.session_metrics["potions_used"] += 1
            self.add_log(f"Potion digunakan: +{healed} HP.")
        self.refresh_all()

    def game_loop(self) -> None:
        if self.game_running and not self.paused:
            self.update_game()
        self._draw_arena()
        self.after(16, self.game_loop)

    def update_game(self) -> None:
        p = self.state.player
        self.animation_frame += 1
        dx = dy = 0
        if "w" in self.keys or "up" in self.keys:
            dy -= 1
        if "s" in self.keys or "down" in self.keys:
            dy += 1
        if "a" in self.keys or "left" in self.keys:
            dx -= 1
        if "d" in self.keys or "right" in self.keys:
            dx += 1
        length = math.hypot(dx, dy)
        if length:
            dx, dy = dx / length, dy / length
            speed = 4.2
            self.player_x = max(25, min(WIDTH - 25, self.player_x + dx * speed))
            self.player_y = max(25, min(HEIGHT - 25, self.player_y + dy * speed))
            self.player_moving = True
        else:
            self.player_moving = False

        if self.player_attacking > 0:
            self.player_attacking -= 1

        if "space" in self.keys:
            self.shoot()

        if self.shoot_cooldown > 0:
            self.shoot_cooldown -= 1
        if self.invincible > 0:
            self.invincible -= 1

        for bullet in self.bullets:
            bullet["x"] += bullet["dx"]
            bullet["y"] += bullet["dy"]
            bullet["life"] -= 1
        self.bullets = [b for b in self.bullets if 0 < b["x"] < WIDTH and 0 < b["y"] < HEIGHT and b["life"] > 0]

        for bullet in self.enemy_bullets:
            bullet["x"] += bullet["dx"]
            bullet["y"] += bullet["dy"]
            bullet["life"] -= 1
            if math.hypot(bullet["x"] - self.player_x, bullet["y"] - self.player_y) < self.player_radius:
                bullet["life"] = 0
                self.take_damage(bullet["damage"])
                if not self.game_running:
                    return
        self.enemy_bullets = [b for b in self.enemy_bullets if 0 < b["x"] < WIDTH and 0 < b["y"] < HEIGHT and b["life"] > 0]

        for enemy in self.enemies:
            ex, ey = enemy["x"], enemy["y"]
            if enemy["hit_flash"] > 0:
                enemy["hit_flash"] -= 1
            to_x, to_y = self.player_x - ex, self.player_y - ey
            distance = math.hypot(to_x, to_y)
            if distance:
                if enemy["kind"] in ("shooter", "boss") and distance < 230:
                    enemy["cooldown"] -= 1
                    if enemy["cooldown"] <= 0:
                        ux, uy = to_x / distance, to_y / distance
                        enemy["cooldown"] = max(35, 85 - self.wave * 3)
                        difficulty_damage = 7 if self.state.difficulty == "Mudah" else 10 if self.state.difficulty == "Normal" else 14
                        self.enemy_bullets.append({"x": ex, "y": ey, "dx": ux * 4, "dy": uy * 4, "damage": difficulty_damage, "life": 150})
                        if enemy["kind"] == "boss":
                            for angle in (-0.25, 0, 0.25):
                                cos_a, sin_a = math.cos(angle), math.sin(angle)
                                spread_x = ux * cos_a - uy * sin_a
                                spread_y = ux * sin_a + uy * cos_a
                                self.enemy_bullets.append({"x": ex, "y": ey, "dx": spread_x * 4.5, "dy": spread_y * 4.5, "damage": difficulty_damage, "life": 150})
                else:
                    ex += to_x / distance * enemy["speed"]
                    ey += to_y / distance * enemy["speed"]
            enemy["x"], enemy["y"] = ex, ey

            if math.hypot(ex - self.player_x, ey - self.player_y) < enemy["radius"] + self.player_radius:
                damage = 8 if self.state.difficulty == "Mudah" else 12 if self.state.difficulty == "Normal" else 16
                self.take_damage(damage)
                if not self.game_running:
                    return

            for bullet in self.bullets:
                if bullet["life"] > 0 and math.hypot(ex - bullet["x"], ey - bullet["y"]) < enemy["radius"] + 5:
                    enemy["hp"] -= bullet["damage"]
                    bullet["life"] = 0
                    enemy["hit_flash"] = 6
                    if self.session_metrics is not None:
                        self.session_metrics["shots_hit"] += 1
                    for _ in range(4):
                        self.particles.append({"x": bullet["x"], "y": bullet["y"], "dx": random.uniform(-2, 2), "dy": random.uniform(-2, 2), "life": 18, "color": self.COLORS["gold"]})
                    break

        defeated = [enemy for enemy in self.enemies if enemy["hp"] <= 0]
        for enemy in defeated:
            p.wins += 1
            gold_reward = random.randint(8, 14)
            p.gold += gold_reward
            p.xp += 25
            if self.session_metrics is not None:
                self.session_metrics["enemies_killed"] += 1
                self.session_metrics["gold_earned"] += gold_reward
                self.session_metrics["xp_earned"] += 25
            for _ in range(10):
                self.particles.append({"x": enemy["x"], "y": enemy["y"], "dx": random.uniform(-3, 3), "dy": random.uniform(-3, 3), "life": 25, "color": self.COLORS["danger"]})
        self.enemies = [enemy for enemy in self.enemies if enemy["hp"] > 0]

        for particle in self.particles:
            particle["x"] += particle["dx"]
            particle["y"] += particle["dy"]
            particle["life"] -= 1
        self.particles = [particle for particle in self.particles if particle["life"] > 0]

        if defeated:
            self.check_level_up()
            self.refresh_all()

        if not self.enemies:
            if not self.boss_spawned:
                self.spawn_boss()
                p.rooms += 1
                p.hp = min(p.max_hp, p.hp + 12)
                self.refresh_all()
            elif defeated:
                boss_defeated = any(enemy["kind"] == "boss" for enemy in defeated)
                if boss_defeated:
                    p.gold += 100
                    p.xp += 100
                    if self.session_metrics is not None:
                        self.session_metrics["gold_earned"] += 100
                        self.session_metrics["xp_earned"] += 100
                    self.check_level_up()
                    self.game_running = False
                    self.paused = False
                    self.keys.clear()
                    self.pause_btn.config(text="Pause", state="disabled")
                    self.start_btn.config(text="Main Lagi")
                    self.wave_label.config(text="ARENA  •  RAJA TERKALAHKAN")
                    self.add_log("Raja musuh dikalahkan! +100 gold, +100 XP.")
                    self._finish_session("menang")
                    self.refresh_all()

        if self.game_running:
            if self.boss_spawned:
                phase_text = "RAJA MUSUH"
            else:
                phase_text = f"MUSUH KECIL {len(self.enemies)} / 7"
            self.wave_label.config(text=f"ARENA  •  {phase_text}")

    def take_damage(self, damage: int) -> None:
        if self.invincible > 0:
            return
        p = self.state.player
        p.hp -= damage
        if self.session_metrics is not None:
            self.session_metrics["damage_taken"] += damage
        self.invincible = 38
        self.add_log(f"Damage diterima: -{damage} HP.")
        self.refresh_all()
        if p.hp <= 0:
            p.losses += 1
            p.hp = p.max_hp // 2
            p.gold = max(0, p.gold - 10)
            self.game_running = False
            self.paused = False
            self.pause_btn.config(text="Pause", state="disabled")
            self.enemies.clear()
            self.start_btn.config(text="Coba Lagi")
            self.wave_label.config(text="ARENA  •  GAME OVER")
            self.add_log("Kamu tumbang. -10 gold, bangkit dengan setengah HP.")
            self._finish_session("kalah")
            self.refresh_all()

    def check_level_up(self) -> None:
        p = self.state.player
        while p.xp >= p.level * 100:
            p.xp -= p.level * 100
            p.level += 1
            p.max_hp += 15
            p.hp = p.max_hp
            self.add_log(f"LEVEL UP! Sekarang level {p.level}.")

    def _draw_pixel_player(self, x: int, y: int) -> None:
        self.canvas.create_image(x, y, image=self.player_sprite)

    def _draw_pixel_enemy(self, x: int, y: int, kind: str) -> None:
        self.canvas.create_image(x, y, image=self.enemy_sprites[kind])

    def _draw_pixel_boss(self, x: int, y: int) -> None:
        self.canvas.create_image(x, y, image=self.boss_sprite)

    def _draw_bookshelf(self, x: int, width: int) -> None:
        c = self.canvas
        c.create_rectangle(x - 5, 25, x + width + 5, 164, fill="#241a1b", outline="#100f16", width=3)
        c.create_rectangle(x, 30, x + width, 116, fill="#382526", outline="#76503a", width=3)
        c.create_rectangle(x + 7, 37, x + width - 7, 109, fill="#211d25", outline="#4b302d", width=2)

        book_colors = ("#a44d39", "#d29a53", "#476b70", "#755177", "#c16d45", "#9b793e", "#48604d")
        for shelf_y, widths, start_offset in (
            (61, (10, 12, 8, 14, 9, 11, 13, 8, 12), 8),
            (89, (12, 9, 14, 8, 11, 13, 9, 12), 12),
        ):
            book_x = x + start_offset
            for index, book_width in enumerate(widths):
                height = 13 + (index * 7 + x // 10) % 8
                c.create_rectangle(
                    book_x, shelf_y - height, book_x + book_width, shelf_y,
                    fill=book_colors[(index + x // 10) % len(book_colors)],
                    outline="#17151b",
                )
                c.create_line(book_x + 3, shelf_y - height + 3, book_x + 3, shelf_y - 3, fill="#d0a96b")
                book_x += book_width + 4

        for shelf_y in (63, 91, 116):
            c.create_rectangle(x + 3, shelf_y, x + width - 3, shelf_y + 5, fill="#875837", outline="#20171a")
            c.create_line(x + 5, shelf_y + 1, x + width - 5, shelf_y + 1, fill="#bd8750")

        c.create_rectangle(x, 118, x + width, 161, fill="#49302a", outline="#17131a", width=2)
        c.create_line(x + width // 2, 120, x + width // 2, 160, fill="#21191c", width=3)
        for door_x in (x + 8, x + width // 2 + 5):
            c.create_rectangle(door_x, 124, door_x + width // 2 - 14, 154, fill="#573a2d", outline="#8d6240", width=2)
            c.create_rectangle(door_x + width // 4 - 3, 137, door_x + width // 4 + 1, 142, fill="#d5a45d", outline="")

    def _draw_dungeon_background(self) -> None:
        c = self.canvas
        c.create_rectangle(0, 0, WIDTH, HEIGHT, fill="#17151b", outline="")

        # Dark stone wall behind the room's furniture.
        c.create_rectangle(18, 18, WIDTH - 18, 179, fill="#39313a", outline="#100f16", width=4)
        for row, y in enumerate((31, 71, 111, 151)):
            offset = -18 if row % 2 else 0
            for x in range(24 + offset, WIDTH - 24, 62):
                c.create_rectangle(x, y, x + 59, y + 36, fill="#403640", outline="#302a34", width=2)
                c.create_line(x + 5, y + 5, x + 25, y + 5, fill="#51434a")

        self._draw_bookshelf(38, 177)
        self._draw_bookshelf(WIDTH - 215, 177)

        # A moonlit window breaks up the stone wall between the shelves.
        c.create_rectangle(289, 27, 471, 151, fill="#21181b", outline="#17121a", width=5)
        c.create_rectangle(298, 36, 462, 143, fill="#25364b", outline="#9b7048", width=5)
        c.create_rectangle(306, 44, 454, 135, fill="#182b43", outline="#30242a", width=2)
        c.create_rectangle(312, 50, 448, 129, fill="#263d59", outline="")
        c.create_oval(410, 59, 430, 79, fill="#ddc58d", outline="")
        for star_x, star_y in ((330, 64), (365, 87), (437, 99), (348, 111), (391, 55)):
            c.create_rectangle(star_x, star_y, star_x + 3, star_y + 3, fill="#d2c59b", outline="")
        c.create_rectangle(376, 46, 384, 133, fill="#705039", outline="#241c20")
        c.create_rectangle(306, 84, 454, 91, fill="#705039", outline="#241c20")
        c.create_rectangle(292, 142, 468, 154, fill="#795138", outline="#1e171b", width=2)

        # Potted, pixel-shaped plants decorate the wall-floor boundary.
        for plant_x in (250, WIDTH - 250):
            c.create_rectangle(plant_x - 12, 148, plant_x + 12, 166, fill="#a6653d", outline="#21171b", width=2)
            c.create_rectangle(plant_x - 16, 146, plant_x + 16, 151, fill="#d49a53", outline="#21171b")
            for leaf_x, leaf_y, leaf_color in (
                (-18, 133, "#496544"), (-10, 123, "#55754b"), (0, 128, "#66804e"),
                (9, 120, "#55754b"), (17, 135, "#496544"), (-3, 113, "#71804a"),
            ):
                lx = plant_x + leaf_x
                c.create_rectangle(lx, leaf_y, lx + 9, leaf_y + 17, fill=leaf_color, outline="#263329")
            c.create_rectangle(plant_x - 2, 136, plant_x + 3, 150, fill="#657344", outline="")

        # Warm sconces add light to the old stone wall.
        for torch_x in (270, WIDTH - 270):
            c.create_rectangle(torch_x - 8, 73, torch_x + 8, 102, fill="#54372c", outline="#21171b", width=2)
            c.create_rectangle(torch_x - 4, 61, torch_x + 4, 79, fill="#e98c43", outline="#9c4c32")
            c.create_rectangle(torch_x - 2, 63, torch_x + 2, 72, fill="#ffe29a", outline="")

        # Long, staggered wooden planks form the walkable floor.
        floor_top = 179
        c.create_rectangle(18, floor_top, WIDTH - 18, HEIGHT - 18, fill="#39251f", outline="")
        plank_colors = ("#57362a", "#603b2d", "#4b3028", "#67412f")
        row_height = 29
        for row, y in enumerate(range(floor_top, HEIGHT - 18, row_height)):
            c.create_rectangle(20, y, WIDTH - 20, y + row_height, fill=plank_colors[row % len(plank_colors)], outline="#2b1d1b", width=2)
            offset = -44 if row % 2 else 0
            for x in range(24 + offset, WIDTH - 20, 112):
                c.create_line(x, y + 2, x, y + row_height - 2, fill="#30201d", width=2)
                c.create_line(x + 8, y + 8, x + 31, y + 8, fill="#76503a")
                c.create_line(x + 45, y + 20, x + 70, y + 20, fill="#493027")

        c.create_rectangle(18, 169, WIDTH - 18, 184, fill="#765039", outline="#21171b", width=3)
        c.create_line(22, 172, WIDTH - 22, 172, fill="#b17a45", width=2)
        c.create_rectangle(18, 18, WIDTH - 18, HEIGHT - 18, outline="#17121a", width=5)

    def _draw_arena(self) -> None:
        c = self.canvas
        if self._background_item_limit is None:
            self._draw_dungeon_background()
            background_items = c.find_all()
            self._background_item_limit = background_items[-1] if background_items else 0
        else:
            c.delete("dynamic")

        if not self.game_running:
            c.create_rectangle(WIDTH // 2 - 150, HEIGHT // 2 - 55, WIDTH // 2 + 150, HEIGHT // 2 + 55, fill="#101611", outline="#71816f", width=3)
            c.create_text(WIDTH // 2, HEIGHT // 2 - 15, text="PIXEL DUNGEON", fill="#f1eee1", font=("Consolas", 24, "bold"))
            c.create_text(WIDTH // 2, HEIGHT // 2 + 25, text="Tekan MULAI WAVE", fill="#b9c5b2", font=("Consolas", 12))

        if self.game_running:
            px, py = self.player_x, self.player_y
            flash = self.invincible > 0 and (self.invincible // 4) % 2 == 0
            if not flash:
                walk_bob = -3 if self.player_moving and (self.animation_frame // 8) % 2 == 0 else 3 if self.player_moving else 0
                attack_recoil = 5 if self.player_attacking > 0 else 0
                c.create_oval(px - 22, py + 18 + abs(walk_bob), px + 22, py + 30 + abs(walk_bob), fill="#0b0d0b", outline="")
                self._draw_pixel_player(px - attack_recoil, py + walk_bob)
            dx, dy = self.mouse_x - px, self.mouse_y - py
            length = math.hypot(dx, dy)
            if length:
                ux, uy = dx / length, dy / length
                gun_end = 34 if self.player_attacking > 0 else 42
                c.create_line(px + ux * 10, py + uy * 10, px + ux * gun_end, py + uy * gun_end, fill="#ffd166" if self.player_attacking > 0 else "#b5c4b2", width=5)

        for bullet in self.bullets:
            c.create_oval(bullet["x"] - 4, bullet["y"] - 4, bullet["x"] + 4, bullet["y"] + 4, fill="#ffd166", outline="")
        for bullet in self.enemy_bullets:
            c.create_oval(bullet["x"] - 4, bullet["y"] - 4, bullet["x"] + 4, bullet["y"] + 4, fill="#ff6b6b", outline="")
        for enemy in self.enemies:
            x, y = enemy["x"], enemy["y"]
            c.create_oval(x - enemy["radius"], y + enemy["radius"] - 5, x + enemy["radius"], y + enemy["radius"] + 7, fill="#0b0d0b", outline="")
            if enemy["kind"] == "boss":
                boss_bob = -4 if (self.animation_frame // 10) % 2 == 0 else 4
                aura = 48 + (self.animation_frame // 4) % 8
                c.create_oval(x - aura, y - aura + boss_bob, x + aura, y + aura + boss_bob, outline="#a8894a", width=2)
                self._draw_pixel_boss(x, y + boss_bob)
                bar_width = 170
            else:
                enemy_bob = -2 if (self.animation_frame // 6 + int(x)) % 2 == 0 else 2
                self._draw_pixel_enemy(x, y + enemy_bob, enemy["kind"])
                bar_width = 30
            if enemy["hit_flash"] > 0:
                c.create_rectangle(x - enemy["radius"] - 5, y - enemy["radius"] - 5, x + enemy["radius"] + 5, y + enemy["radius"] + 5, outline="#ffffff", width=3)
            c.create_rectangle(x - bar_width // 2, y - 22, x + bar_width // 2, y - 18, fill="#4a1d28", outline="")
            c.create_rectangle(x - bar_width // 2, y - 22, x - bar_width // 2 + bar_width * enemy["hp"] / enemy["max_hp"], y - 18, fill="#ff6b6b", outline="")
        for particle in self.particles:
            c.create_rectangle(particle["x"] - 2, particle["y"] - 2, particle["x"] + 2, particle["y"] + 2, fill=particle["color"], outline="")

        if self.game_running and self.paused:
            c.create_rectangle(WIDTH // 2 - 105, HEIGHT // 2 - 34, WIDTH // 2 + 105, HEIGHT // 2 + 34, fill="#101611", outline="#d4a357", width=3)
            c.create_text(WIDTH // 2, HEIGHT // 2, text="PAUSED", fill="#f1eee1", font=("Consolas", 20, "bold"))

        background_limit = self._background_item_limit
        if background_limit is not None:
            for item_id in c.find_all():
                if item_id > background_limit:
                    c.addtag_withtag("dynamic", item_id)

    def refresh_analytics(self) -> None:
        try:
            sessions = DataManager.load_sessions()
        except (OSError, ValueError, UnicodeError, KeyError) as exc:
            messagebox.showerror("Gagal membaca analitik", str(exc))
            return

        if sessions.empty:
            summary = (
                "Belum ada riwayat sesi.\n\n"
                "Mulai game dan selesaikan satu ronde untuk menyimpan statistik "
                "ke game_sessions.csv."
            )
        else:
            completed = sessions[sessions["outcome"].isin(("menang", "kalah"))]
            wins = int((completed["outcome"] == "menang").sum())
            losses = int((completed["outcome"] == "kalah").sum())
            finished_count = wins + losses
            win_rate = wins / finished_count * 100 if finished_count else 0
            total_shots = int(sessions["shots_fired"].sum())
            total_hits = int(sessions["shots_hit"].sum())
            accuracy = total_hits / total_shots * 100 if total_shots else 0
            average_duration = float(sessions["duration_seconds"].mean())
            average_kills = float(sessions["enemies_killed"].mean())

            lines = [
                f"Total sesi tercatat       : {len(sessions)}",
                f"Sesi selesai              : {finished_count}",
                f"Menang / kalah             : {wins} / {losses}",
                f"Win rate                   : {win_rate:.1f}%",
                f"Rata-rata durasi           : {average_duration:.1f} detik",
                f"Rata-rata musuh dikalahkan : {average_kills:.1f}",
                f"Akurasi tembakan           : {accuracy:.1f}% ({total_hits}/{total_shots})",
                f"Total damage diterima      : {int(sessions['damage_taken'].sum())}",
                f"Total potion digunakan     : {int(sessions['potions_used'].sum())}",
                "",
                "Win rate berdasarkan kesulitan:",
            ]
            for difficulty in sorted(completed["difficulty"].dropna().unique()):
                group = completed[completed["difficulty"] == difficulty]
                group_wins = int((group["outcome"] == "menang").sum())
                group_total = len(group)
                group_rate = group_wins / group_total * 100 if group_total else 0
                lines.append(f"  {difficulty:<10} {group_rate:5.1f}% ({group_wins}/{group_total})")
            abandoned = int((sessions["outcome"] == "ditinggalkan").sum())
            lines.extend(("", f"Sesi ditinggalkan          : {abandoned}"))
            summary = "\n".join(lines)

        self.analytics_output.config(state="normal")
        self.analytics_output.delete("1.0", "end")
        self.analytics_output.insert("end", summary)
        self.analytics_output.config(state="disabled")

    def _finish_session(self, outcome: str) -> None:
        if self.session_metrics is None:
            return
        session = self.session_metrics
        session["outcome"] = outcome
        started_at = self.session_started_at if self.session_started_at is not None else time.perf_counter()
        session["duration_seconds"] = round(time.perf_counter() - started_at, 2)
        self.session_metrics = None
        self.session_started_at = None

        try:
            DataManager.record_session(session)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Gagal menyimpan statistik sesi", str(exc))
            return

        self.add_log(f"Statistik sesi ({outcome}) disimpan ke {SESSION_FILE.name}.")
        self.refresh_analytics()

    def close_app(self) -> None:
        self._finish_session("ditinggalkan")
        self.destroy()

    def save_data(self) -> None:
        name = self.name_var.get().strip() or "Hero"
        self.state.player.name = name[:24]
        self.state.difficulty = self.difficulty_var.get() or "Normal"
        try:
            DataManager.save(self.state)
            self.save_status.config(text=f"Data tersimpan: {SAVE_FILE.name} ({self.state.last_saved})")
            self.add_log("Progress berhasil disimpan.")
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
            self.save_status.config(text="Belum ada save valid.")
            return
        self._finish_session("ditinggalkan")
        self.state = loaded
        self.game_running = False
        self.paused = False
        self.keys.clear()
        self.pause_btn.config(text="Pause", state="disabled")
        self.enemies.clear()
        self.refresh_all()
        self._draw_arena()
        self.save_status.config(text="Data berhasil dimuat ulang.")
        self.add_log("Save terakhir dimuat.")

    def reset_data(self) -> None:
        if not messagebox.askyesno("Data baru", "Mulai game baru? Progress sekarang akan dihapus."):
            return
        self._finish_session("ditinggalkan")
        self.state = GameState()
        self.game_running = False
        self.paused = False
        self.keys.clear()
        self.pause_btn.config(text="Pause", state="disabled")
        self.enemies.clear()
        self.refresh_all()
        self._draw_arena()
        self.save_status.config(text="Data baru dibuat. Klik Simpan perubahan.")
        self.add_log("Game baru dimulai.")


if __name__ == "__main__":
    app = DungeonApp()
    app.mainloop()
