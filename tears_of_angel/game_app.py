"""
Tkinter 기반 게임 애플리케이션.
UI, 로그 출력, 상태창, 이동 명령, 전투 흐름, 이벤트 처리 담당.
"""

from __future__ import annotations

from collections import deque
import json
import random
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog
from typing import Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None

from .constants import ATTRIBUTES, BODY_PART_NAMES, DIRECTIONS, EQUIP_SLOTS, WEAK_PARTS
from .dungeon import DungeonMap
from .factories import (
    make_corrupt_part_item,
    make_enemy,
    make_enhance_item,
    make_relic_item,
    make_repair_item,
)
from .models import Angel, BodyPart, Enemy, Equipment, Item, Tile
from .combat import CombatMixin
from .events import EventsMixin
from .ui_panels import UiPanelsMixin
from .ending import EndingMixin


class AngelRoguelikeApp(UiPanelsMixin, EventsMixin, CombatMixin, EndingMixin):
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("천사는 눈물을 흘리지 않는다.")
        self.save_file_path = Path(__file__).resolve().parents[1] / "save_data.json"
        self.root.geometry("1620x980")
        self.root.configure(bg="#050505")

        self.game_ui_built = False
        self.title_frame: Optional[tk.Frame] = None
        self.title_background_image = None
        self.title_bg_source_image = None
        self.title_background_canvas: Optional[tk.Canvas] = None
        self.title_background_image_item = None
        self.title_button_window = None
        self.title_button_windows: List[int] = []
        self.title_buttons: List[tk.Button] = []

        self.reset_runtime_state()
        self.show_title_screen()

    def reset_runtime_state(self) -> None:
        """새 작전/작전 재개 전에 공통 런타임 상태를 초기화한다."""
        self.angel = Angel()
        self.dungeon = DungeonMap(self.angel.floor)
        self.initialize_stage6_floor_effects()
        self.initialize_stage7_floor_effects()
        self.angel_relationship: str = ""
        self.known_enemy_info: Dict[int, Dict[str, Dict[str, str]]] = {}
        self.observed_special_positions = set()
        self.observed_special_markers = {}
        self.observed_special_floor = None
        self.current_enemy: Optional[Enemy] = None
        self.current_tile = None
        self.game_finished = False
        self.auto_combat_active = False
        self.auto_progress_active = False
        self.auto_progress_button_cooldown = False
        self.in_pod_menu = False
        self.resist_counter_damage_multiplier = 1.0
        self.focus_guard_count = 0
        self.log_delay_base_ms = 500
        self.log_speed_multiplier = 1.0
        self.log_delay_ms = 500
        self.log_queue: List[Tuple[str, str]] = []
        self.log_processing = False
        self.log_idle_callbacks: List[callable] = []
        self.turn_count = 0
        self.hate_pulse_parity = random.choice([0, 1, 2])
        self.mob_hate_kill_count = 0
        self.mob_hate_threshold = 8
        self.mob_hate_level = 0
        self.floor_action_declaration_count = 0
        self.elite_chase_triggered = False
        self.elite_chase_pending = False
        self.elite_chase_thresholds_triggered = set()
        self.stage_disease_action_count = 0
        self.stage6_cauldron_destroyed_count = 0
        self.stage6_move_count = 0
        self.stage6_enemy_multiplier = 1.0
        self._stage6_saved_log_speed = None
        self.stage7_move_count = 0
        self.stage_gluttony_action_count = 0
        self.desire_corruption_event_used = False
        self.desire_corruption_spawned_floor: Optional[int] = None
        self.combat_attr_var: Optional[tk.StringVar] = None
        self.combat_part_var: Optional[tk.StringVar] = None
        self.combat_action_var: Optional[tk.StringVar] = None
        self.combat_bomb_var: Optional[tk.StringVar] = None
        self.focus_frame: Optional[tk.LabelFrame] = None
        self.move_buttons: List[tk.Button] = []
        self.action_buttons: Dict[str, tk.Button] = {}
        self.cheat_input_buffer: str = ""
        self.read_scattered_clues: set[str] = set()  # 구버전 세이브 호환용 이름 기반 단서 기록
        self.read_scattered_clue_ids: set[int] = set()
        self.read_memory_fragment_ids: set[int] = set()
        self.pod_enhance_purchase_count = 0
        self.pod_relic_purchase_count = 0
        self.pod_recovery_purchase_count = 0
        self.pod_suppressor_purchase_count = 0
        self.final_boundary_pod_used = False

    def clear_root_widgets(self) -> None:
        """타이틀/게임 화면 전환을 위해 루트 하위 위젯을 모두 제거한다."""
        for widget in list(self.root.winfo_children()):
            try:
                widget.destroy()
            except tk.TclError:
                pass

    def load_title_background_image(self, filename: str = "title1.png"):
        """타이틀 배경 원본 이미지를 불러온다."""
        path = Path(__file__).resolve().parents[1] / "assets" / filename
        if not path.exists():
            self.title_bg_source_image = None
            self.title_background_image = None
            return None

        try:
            if Image is not None:
                self.title_bg_source_image = Image.open(path)
            else:
                self.title_bg_source_image = str(path)
        except Exception:
            self.title_bg_source_image = None
            self.title_background_image = None
            return None
        return self.title_bg_source_image

    def render_title_background(self, event=None) -> None:
        """타이틀 배경 이미지를 창 크기에 맞춰 중앙 정렬로 다시 렌더링한다."""
        if not self.title_background_canvas:
            return

        canvas = self.title_background_canvas
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)
        canvas.delete("title_bg")

        if self.title_bg_source_image is None:
            canvas.configure(bg="#050505")
        else:
            try:
                if Image is not None and ImageTk is not None and not isinstance(self.title_bg_source_image, str):
                    source = self.title_bg_source_image
                    src_w, src_h = source.size
                    scale = max(width / src_w, height / src_h)
                    new_size = (max(1, int(src_w * scale)), max(1, int(src_h * scale)))
                    if hasattr(Image, "Resampling"):
                        resampling = Image.Resampling.LANCZOS
                    else:
                        resampling = Image.LANCZOS
                    display_image = source.resize(new_size, resampling)
                    self.title_background_image = ImageTk.PhotoImage(display_image)
                else:
                    self.title_background_image = tk.PhotoImage(file=self.title_bg_source_image)
            except Exception:
                self.title_background_image = None

        if self.title_background_image is not None:
            self.title_background_image_item = canvas.create_image(
                width // 2,
                height // 2,
                image=self.title_background_image,
                anchor=tk.CENTER,
                tags=("title_bg",),
            )

        if self.title_button_windows:
            button_count = len(self.title_button_windows)
            button_height = 52
            button_gap = 14
            bottom_margin = 50
            total_height = button_count * button_height + max(0, button_count - 1) * button_gap
            top_y = max(height - total_height - bottom_margin, height // 2)
            center_x = width // 2
            for index, window_id in enumerate(self.title_button_windows):
                y = top_y + index * (button_height + button_gap)
                canvas.coords(window_id, center_x, y)

    def show_title_screen(self) -> None:
        """프로그램 실행 시 표시되는 시작 타이틀 화면."""
        self.game_ui_built = False
        self.clear_root_widgets()
        self.root.configure(bg="#050505")
        self.root.update_idletasks()

        frame = tk.Frame(self.root, bg="#050505")
        frame.pack(fill=tk.BOTH, expand=True)
        self.title_frame = frame

        background_canvas = tk.Canvas(
            frame,
            bg="#050505",
            highlightthickness=0,
            bd=0,
            relief=tk.FLAT,
        )
        background_canvas.pack(fill=tk.BOTH, expand=True)
        self.title_background_canvas = background_canvas

        self.load_title_background_image("title1.png")

        self.title_buttons = [
            self.make_title_button(background_canvas, "새로운 구원을 시작한다.", self.show_difficulty_select_screen),
            self.make_title_button(background_canvas, "작전을 재개한다.", self.continue_operation_from_title),
            self.make_title_button(background_canvas, "종료한다.", self.root.destroy),
        ]
        self.title_button_windows = [
            background_canvas.create_window(0, 0, anchor=tk.N, window=button)
            for button in self.title_buttons
        ]
        self.title_button_window = None

        background_canvas.bind("<Configure>", self.render_title_background)
        self.render_title_background()

    def make_title_button(self, parent, text: str, command) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            width=34,
            height=2,
            command=command,
            bg="#101010",
            fg="#eeeeee",
            activebackground="#2a2a2a",
            activeforeground="#ffffff",
            relief=tk.RIDGE,
            bd=2,
            font=("바탕", 12, "bold"),
        )

    def show_difficulty_select_screen(self) -> None:
        """새로운 구원 시작 시 난이도 선택 화면."""
        self.clear_root_widgets()
        self.root.configure(bg="#050505")

        frame = tk.Frame(self.root, bg="#050505")
        frame.pack(fill=tk.BOTH, expand=True)
        self.title_frame = frame

        center = tk.Frame(frame, bg="#050505")
        center.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        tk.Label(
            center,
            text="새로운 구원을 시작합니다.",
            bg="#050505",
            fg="#eeeeee",
            font=("바탕", 24, "bold"),
        ).pack(pady=(0, 18))

        tk.Label(
            center,
            text="오퍼레이터. 이번 세계의 조건을 선택해주세요.",
            bg="#050505",
            fg="#aaaaaa",
            font=("바탕", 12),
        ).pack(pady=(0, 28))

        self.make_title_button(
            center,
            "아직 인류는 구원받을 수 있습니다.",
            lambda: self.start_new_operation_from_title("easy"),
        ).pack(fill=tk.X, pady=8)

        tk.Label(
            center,
            text="쉬움: 이형의 피 100, 침식 억제제 5개, 부위 강화 파츠 7개를 보유하고 시작합니다.",
            bg="#050505",
            fg="#888888",
            font=("바탕", 10),
        ).pack(pady=(0, 18))

        self.make_title_button(
            center,
            "인류가 구원받기엔 이미 늦은 걸까요?",
            lambda: self.start_new_operation_from_title("classic"),
        ).pack(fill=tk.X, pady=8)

        tk.Label(
            center,
            text="클래식: 기존 난이도 그대로 시작합니다.",
            bg="#050505",
            fg="#888888",
            font=("바탕", 10),
        ).pack(pady=(0, 24))

        self.make_title_button(center, "돌아간다.", self.show_title_screen).pack(fill=tk.X, pady=6)

    def enter_game_screen(self) -> None:
        """타이틀 화면을 제거하고 실제 게임 UI를 구성한다."""
        self.clear_root_widgets()
        self._build_ui()
        self.game_ui_built = True

    def grant_easy_start_bonus(self) -> None:
        """쉬움 난이도 시작 보너스 지급."""
        self.angel.aberrant_blood += 100
        suppressor = Item(
            "침식 억제제",
            "corruption_suppressor",
            "사용 시 침식도를 5% 낮춘다.",
            count=5,
        )
        self.angel.add_item(suppressor)
        for _ in range(7):
            self.angel.add_item(make_enhance_item(corrupted=False))

    def start_new_operation_from_title(self, difficulty: str) -> None:
        """타이틀 화면에서 난이도를 선택해 새 작전을 시작한다."""
        self.reset_runtime_state()
        if difficulty == "easy":
            self.grant_easy_start_bonus()

        self.enter_game_screen()
        self.play_opening_sequence()
        if difficulty == "easy":
            self.log("[난이도: 쉬움] 아직 인류는 구원받을 수 있습니다.", "system")
            self.log("초기 보급: 이형의 피 100, 침식 억제제 5개, 부위 강화 파츠 7개.", "system")
        else:
            self.log("[난이도: 클래식] 인류가 구원받기엔 이미 늦은 걸까요?", "system")
        self.run_after_logs(self.show_opening_illustration_then_relationship)
        self.update_status()
        self.refresh_focus_panel()

    def continue_operation_from_title(self) -> None:
        """타이틀 화면에서 저장된 작전을 재개한다."""
        if not self.save_file_path.exists():
            messagebox.showwarning("작전 재개 불가", "현재 저장되어있는 작전 상황이 존재하지 않습니다")
            return
        self.enter_game_screen()
        success = self.load_saved_operation()
        if not success:
            self.show_title_screen()


    def activate_naru_cheat_mode(self) -> None:
        """치트 모드: 세계의 구원자 나루시에 강림."""
        if self.angel.naru_mode:
            return

        self.log("심연을 밝히는 진정한 빛이 강림합니다. 천사는 그 빛 속에서 잠듭니다.", "system")
        self.log("[치트 모드] 플레이어 캐릭터가 세계의 구원자 나루시에로 변경됩니다.", "system")

        self.angel.naru_mode = True
        self.angel.character_name = "세계의 구원자 나루시에"
        self.angel.corruption = 0
        self.angel.statuses.clear()

        for part in self.angel.parts.values():
            part.base_max_hp = 9999
            part.max_hp = 9999
            part.hp = 9999

        self.update_status()
        self.refresh_focus_panel()


    def play_opening_sequence(self) -> None:
        """게임 시작 오프닝 로그."""
        opening_lines = [
            "깊고 어두운 창백한 심연 속으로 조용히 무언가가 가라앉는다.",
            "흡사 관처럼 생긴 기계장치이다.",
            "이윽고 그 기계장치가 완전히 내리앉고, 심연의 적막 속에서 조용히 열리기 시작한다.",
            "그 안에는 한 소녀가 잠들어있었다.",
            "그녀는 심연 깊숙한 곳에 잠들어 있는 천사의 눈물을 구하기 위해 심연 속으로 내려온 인류구원장치 「천사」이다.",
            "잠든 천사의 몸에 끈적한 심연의 어둠이 달라붙자, 그녀는 조용히 깨어나 기동한다.",
            '천사: "기동, 기동, 오퍼레이터, 본 천사는 천사의 눈물 탐색 작전을 실행합니다. 부디 지시를 내려주세요."',
        ]
        for line in opening_lines:
            self.log(line, "angel" if line.startswith("천사:") else "system")

    def start_initial_operation(self) -> None:
        """관계 입력 후 실제 작전 시작 로그."""
        self.log("작전 개시.", "system")
        self.log("천사형 유기소체가 가라앉는 허무의 심연 B01에 투입되었습니다.", "system")
        self.describe_current_area()
        self.update_status()

    def initialize_operator_relationship(self) -> None:
        """게임 시작 전, 플레이어에게 천사의 의미를 묻고 로그에 기록한다."""
        value = self.ask_string_top("관계 정의", "천사는 당신에게 어떤 존재입니까? (12글자까지 입력가능)")
        if value is None:
            value = "소중한 존재"
        value = value.strip()
        if not value:
            value = "소중한 존재"
        value = value[:12]
        self.angel_relationship = value

        self.log("그렇군요.", "system")
        self.log(f"천사는 당신에게 「{self.angel_relationship}」인 존재군요.", "system")
        self.log("그 관계를 기록하겠습니다.", "system")

    def initialize_operator_relationship_then_start(self) -> None:
        """
        오프닝 로그가 끝난 뒤 관계 입력을 받고,
        관계 기록 로그가 모두 출력된 뒤 작전 개시를 시작한다.
        """
        self.initialize_operator_relationship()
        self.run_after_logs(self.start_initial_operation)

    def reset_floor_action_declaration_state(self) -> None:
        """층 이동 시 행동선언/상위 이형체 추격/관측 상태 초기화."""
        self.floor_action_declaration_count = 0
        self.elite_chase_triggered = False
        self.elite_chase_pending = False
        self.elite_chase_thresholds_triggered = set()
        self.stage_disease_action_count = 0
        self.stage_gluttony_action_count = 0
        self.observed_special_positions = set()
        self.observed_special_markers = {}
        self.observed_special_floor = None

    def handle_stage_gluttony_gimmick(self) -> None:
        """16~20층 전용: 12번째 행동마다 이형의 피 5% 감소."""
        if not (16 <= self.angel.floor <= 20):
            return
        if self.game_finished:
            return
        if not hasattr(self, "stage_gluttony_action_count"):
            self.stage_gluttony_action_count = 0
        self.stage_gluttony_action_count += 1
        if self.stage_gluttony_action_count >= 12:
            self.stage_gluttony_action_count = 0
            lost = int(self.angel.aberrant_blood * 0.05)
            self.angel.aberrant_blood = max(0, self.angel.aberrant_blood - lost)
            self.log("심연의 탐식이 천사를 옥죄어옵니다. 천사가 모아온 피를 게걸스럽게 탐닉합니다.", "danger")
            self.log(f"이형의 피 -{lost}.", "danger")

    def handle_stage_disease_gimmick(self) -> None:
        """11~15층 전용: 8번째 행동마다 랜덤 일반 상태이상 부여."""
        if not (11 <= self.angel.floor <= 15):
            return
        if self.game_finished:
            return
        self.stage_disease_action_count += 1
        if self.stage_disease_action_count >= 8:
            self.stage_disease_action_count = 0
            self.log("부패와 질병의 기운이 폭주하며 천사를 오염시킵니다.", "danger")
            self.apply_random_general_status()

    def spawn_angel_shadow_remnant(self) -> None:
        """천사의 그림자 사망 시 잔해 오브젝트를 랜덤 빈 칸에 생성한다."""
        positions = self.dungeon._empty_positions()
        if not positions:
            return
        x, y = random.choice(positions)
        tile = self.dungeon.grid[y][x]
        tile.kind = "angel_shadow_remnant"
        tile.enemy = None
        tile.item = Item("쓸쓸하게 버려진 천사의 잔해", "angel_shadow_remnant", "허무에 물든 천사의 그림자가 남긴 잔해.")

    def remove_angel_shadow_from_map(self, shadow: Enemy) -> None:
        """맵에서 특정 천사의 그림자 객체를 제거한다."""
        for row in self.dungeon.grid:
            for tile in row:
                if tile.enemy is shadow:
                    tile.kind = "empty"
                    tile.enemy = None
                    tile.item = None

    def boost_enemy_after_shadow_victory(self, enemy: Enemy) -> None:
        """천사의 그림자를 처치한 상위/보스 이형체의 스펙을 15% 상승시킨다. 현재 HP 감소분은 유지한다."""
        old_max = enemy.max_hp
        lost_hp = max(0, old_max - enemy.hp)
        enemy.max_hp = max(1, int(enemy.max_hp * 1.15))
        enemy.attack = max(1, int(enemy.attack * 1.15))
        enemy.defense = max(0, int(enemy.defense * 1.15))
        enemy.crit_rate = min(0.95, enemy.crit_rate * 1.15)
        enemy.evasion = min(0.95, enemy.evasion * 1.15)
        enemy.status_chance = min(0.95, enemy.status_chance * 1.15)
        enemy.hp = max(1, enemy.max_hp - lost_hp)
        self.log(f"{enemy.name}이/가 천사의 그림자를 집어삼키고 더 강해졌습니다.", "danger")

    def shadow_fight_enemy(self, shadow: Enemy, enemy: Enemy, target_tile: Tile) -> None:
        """
        허무에 물든 천사의 그림자와 다른 이형체의 내부 자동전투.
        그림자의 공격/방어는 현재 천사의 공격력/방어력을 사용한다.
        """
        shadow_attack = max(1, self.angel.attack)
        shadow_defense = max(0, self.angel.defense)

        if enemy.rank in ("elite", "boss"):
            # 무속성 / 비약점 부위 공격. 간단화하여 약점부위 미적용 피해로 처리한다.
            shadow_damage = max(1, int(max(1, shadow_attack - enemy.defense) * 0.35))
        else:
            shadow_damage = max(1, shadow_attack - enemy.defense)

        enemy_damage = max(1, enemy.attack - shadow_defense)

        enemy.hp = max(0, enemy.hp - shadow_damage)
        shadow.hp = max(0, shadow.hp - enemy_damage)

        self.log(f"{shadow.name}이/가 {enemy.name}과 충돌했습니다. 그림자 피해 {shadow_damage}, 반격 피해 {enemy_damage}.", "system")

        if enemy.rank in ("mob",) and enemy.hp <= 0:
            if 31 <= self.angel.floor <= 35:
                self.log(f"{shadow.name}이/가 {enemy.name}을/를 쓰러뜨렸습니다. 폭주한 이형은 다시 일어나지 못합니다.", "system")
                target_tile.kind = "empty"
                target_tile.enemy = None
                target_tile.item = None
                return
            self.log(f"{shadow.name}이/가 {enemy.name}을/를 쓰러뜨렸습니다. 이형은 다른 빈 공간에서 다시 꿈틀거립니다.", "system")
            target_tile.kind = "empty"
            target_tile.enemy = None
            target_tile.item = None
            self.respawn_basic_mob_from_shadow()
            return

        if enemy.rank in ("elite", "boss") and enemy.hp <= 0:
            enemy.hp = 1
            self.log(f"{shadow.name}이/가 {enemy.name}을/를 쓰러트렸습니다. 그러나 강대한 이형은 살아남아 천사의 그림자를 집어삼킵니다.", "danger")
            shadow.hp = 0
            return

        if shadow.hp <= 0:
            self.log(f"{shadow.name}이/가 {enemy.name}과의 전투 끝에 허무 속으로 무너졌습니다.", "warning")
            if enemy.rank in ("elite", "boss"):
                self.boost_enemy_after_shadow_victory(enemy)
            self.spawn_angel_shadow_remnant()

    def respawn_basic_mob_from_shadow(self) -> None:
        """그림자가 일반/강화 이형을 처치했을 때 일반 이형을 다른 랜덤 위치에 재생성한다."""
        positions = self.dungeon._empty_positions()
        if not positions:
            return
        x, y = random.choice(positions)
        tile = self.dungeon.grid[y][x]
        tile.kind = "mob"
        tile.enemy = make_enemy("mob", self.angel.floor)
        if 26 <= self.angel.floor <= 30:
            self.apply_multiplier_to_enemy(tile.enemy, getattr(self, "stage6_enemy_multiplier", 1.0))
        tile.item = None

    def apply_shadow_hazard_damage(self, shadow: Enemy, source_name: str) -> bool:
        """그림자가 심연의 증오/함정을 파괴했을 때 최대 HP 15% 피해를 받는다."""
        damage = max(1, int(shadow.max_hp * 0.15))
        shadow.hp = max(0, shadow.hp - damage)
        if shadow.hp <= 0:
            self.log(f"{shadow.name}이/가 {source_name}의 반동을 견디지 못하고 허무 속으로 무너졌습니다.", "warning")
            self.spawn_angel_shadow_remnant()
            return True
        return False

    def move_angel_shadows(self) -> None:
        """천사 이동명령 후 천사의 그림자들이 랜덤하게 1칸 이동한다."""
        if self.current_enemy is not None or self.game_finished:
            return

        shadows = []
        for y, row in enumerate(self.dungeon.grid):
            for x, tile in enumerate(row):
                if tile.kind == "angel_shadow" and tile.enemy:
                    shadows.append((x, y, tile.enemy))

        for x, y, shadow in shadows:
            if self.current_enemy is not None or self.game_finished:
                return
            if not (0 <= x < self.dungeon.size and 0 <= y < self.dungeon.size):
                continue
            if self.dungeon.grid[y][x].enemy is not shadow:
                continue

            directions = list(DIRECTIONS.values())
            random.shuffle(directions)
            moved = False
            for dx, dy in directions:
                nx, ny = x + dx, y + dy
                if not (0 <= nx < self.dungeon.size and 0 <= ny < self.dungeon.size):
                    continue
                if not self.dungeon.has_passage_between(x, y, nx, ny):
                    continue

                target_tile = self.dungeon.grid[ny][nx]
                px, py = self.dungeon.player_pos

                # 플레이어와 조우.
                if (nx, ny) == (px, py):
                    old_tile = self.dungeon.grid[y][x]
                    old_tile.kind = "empty"
                    old_tile.enemy = None
                    old_tile.item = None
                    target_tile.kind = "angel_shadow"
                    target_tile.enemy = shadow
                    target_tile.item = None
                    target_tile.visited = True
                    self.current_enemy = shadow
                    self.current_tile = target_tile
                    self.stop_auto_progress_for_focus_combat()
                    self.log(f"{shadow.name}이/가 천사와 마주쳤습니다.", "danger")
                    self.refresh_focus_panel()
                    self.update_status()
                    return

                # 문을 향해 매달린 죄인은 그림자와 만나도 아무 일도 일어나지 않는다.
                if target_tile.kind == "gate_sinner":
                    continue

                # 적과 조우.
                if target_tile.enemy and target_tile.kind in ("mob", "enhanced_mob", "elite", "boss"):
                    if getattr(target_tile.enemy, "is_chasing_elite", False):
                        self.stop_auto_progress_for_focus_combat()
                    self.shadow_fight_enemy(shadow, target_tile.enemy, target_tile)
                    if shadow.hp <= 0:
                        self.remove_angel_shadow_from_map(shadow)
                    moved = True
                    break

                # 보호 오브젝트는 파괴하지 못한다.
                protected_kinds = {"gate", "stairs", "pod", "memory_fragment", "silent_judgement_blade", "scattered_clue", "gate_sinner"}
                if target_tile.kind in protected_kinds:
                    continue

                # 오브젝트 파괴.
                if target_tile.kind != "empty":
                    destroyed_name = target_tile.item.name if target_tile.item else target_tile.kind
                    self.log(f"{shadow.name}이/가 {destroyed_name}을/를 파괴했습니다.", "warning")
                    hazardous = target_tile.kind in ("trap", "hate_pulse")
                    target_tile.kind = "empty"
                    target_tile.item = None
                    target_tile.enemy = None
                    if hazardous and self.apply_shadow_hazard_damage(shadow, destroyed_name):
                        self.remove_angel_shadow_from_map(shadow)
                        moved = True
                        break

                old_tile = self.dungeon.grid[y][x]
                old_tile.kind = "empty"
                old_tile.enemy = None
                old_tile.item = None

                if shadow.hp > 0:
                    target_tile.kind = "angel_shadow"
                    target_tile.enemy = shadow
                    target_tile.item = None
                moved = True
                break

        self.update_status()


    def stop_auto_progress_for_focus_combat(self) -> None:
        """집중전투가 발생하면 자동 진행을 무조건 OFF 처리한다."""
        if getattr(self, "auto_progress_active", False):
            self.auto_progress_active = False
            self.log("[AUTO] 자동진행을 정지합니다.", "system")
            self.update_control_states()


    def register_player_action_declaration(self) -> None:
        """
        실제 행동 선언 공통 처리.
        상태이상/스테이지 기믹은 행동 선언 기준으로 처리한다.

        주의:
        포식모드 상위 이형체의 추격 이동은 여기서 처리하지 않는다.
        추격 이동은 플레이어가 실제 이동에 성공한 뒤에만 처리된다.
        """
        if self.game_finished:
            return
        self.handle_stage_disease_gimmick()
        self.handle_stage_gluttony_gimmick()

    def find_existing_non_chasing_elites(self) -> List[Tuple[int, int, Enemy]]:
        """현재 층에 남아 있는 비포식모드 상위 이형체들을 찾는다."""
        elites: List[Tuple[int, int, Enemy]] = []
        for y, row in enumerate(self.dungeon.grid):
            for x, tile in enumerate(row):
                if (
                    tile.kind == "elite"
                    and tile.enemy
                    and tile.enemy.rank == "elite"
                    and not getattr(tile.enemy, "is_chasing_elite", False)
                    and not getattr(tile.enemy, "is_angel_shadow", False)
                ):
                    elites.append((x, y, tile.enemy))
        return elites

    def trigger_existing_elite_chase_event(self, threshold: int) -> None:
        """8층 이후 전용. 이미 배치되어 살아 있는 상위 이형체 1개체를 포식모드로 전환한다."""
        elites = self.find_existing_non_chasing_elites()
        if not elites:
            self.elite_chase_thresholds_triggered.add(threshold)
            self.log("[WARNING] 포식모드로 변이할 상위 이형체가 더 이상 남아있지 않습니다.", "warning")
            return

        x, y, enemy = random.choice(elites)
        enemy.is_chasing_elite = True
        self.elite_chase_triggered = True
        self.elite_chase_pending = False
        self.elite_chase_thresholds_triggered.add(threshold)
        self.log("[WARNING] 심연 내 탐식수치가 비정상적으로 높아지고 있습니다. 남아 있던 상위 이형체가 포식모드로 변이했습니다. 대처해야합니다.", "danger")
        self.update_status()


    def register_player_movement_for_elite_chase(self) -> None:
        """
        8층부터 실제 이동이 일정 횟수 진행되면 기존 상위 이형체를 포식모드로 전환한다.
        새 상위 이형체를 생성하지 않는다.
        """
        if self.game_finished:
            return
        if self.angel.floor < 8:
            return

        self.floor_action_declaration_count += 1
        triggered = getattr(self, "elite_chase_thresholds_triggered", set())

        if self.floor_action_declaration_count >= 24 and 24 not in triggered:
            self.trigger_existing_elite_chase_event(24)
            return

        # 21층 이후는 기본 상위 이형체가 2개이므로 40회 이동 시 남은 개체도 포식모드화한다.
        if 21 <= self.angel.floor <= 35 and self.floor_action_declaration_count >= 40 and 40 not in triggered:
            self.trigger_existing_elite_chase_event(40)
            return

    def trigger_elite_chase_event(self) -> None:
        """
        구버전 호환용 포식모드 트리거.
        더 이상 신규 상위 이형체를 생성하지 않고, 기존 상위 이형체 1개를 포식모드로 전환한다.
        """
        self.trigger_existing_elite_chase_event(24)

    def resolve_pending_elite_chase(self) -> None:
        """전투 등으로 미뤄진 상위 이형체 추격 전환을 처리한다."""
        if getattr(self, "elite_chase_pending", False):
            self.elite_chase_pending = False
            self.trigger_existing_elite_chase_event(24)


    def remove_enemy_from_map(self, enemy: Enemy) -> int:
        """맵 전체에서 같은 enemy 객체를 모두 제거한다."""
        removed = 0
        for row in self.dungeon.grid:
            for tile in row:
                if tile.enemy is enemy:
                    tile.kind = "empty"
                    tile.enemy = None
                    tile.item = None
                    removed += 1
        return removed

    def find_far_empty_position_from(self, source_x: int, source_y: int) -> Optional[Tuple[int, int]]:
        """지정 좌표에서 가장 먼 빈 칸 하나를 찾는다."""
        candidates = []
        for y, row in enumerate(self.dungeon.grid):
            for x, tile in enumerate(row):
                if tile.kind != "empty":
                    continue
                if [x, y] == self.dungeon.player_pos:
                    continue
                distance = abs(source_x - x) + abs(source_y - y)
                candidates.append((distance, x, y))

        if not candidates:
            return None

        max_distance = max(item[0] for item in candidates)
        farthest = [(x, y) for distance, x, y in candidates if distance == max_distance]
        return random.choice(farthest)

    def escape_from_chasing_elite_if_needed(self, enemy: Enemy) -> bool:
        """
        포식모드 상위 이형체에게서 도주/굴복에 성공했을 때,
        천사를 해당 이형체와 멀리 떨어진 빈 칸으로 강제 이동시킨다.
        """
        if not getattr(enemy, "is_chasing_elite", False):
            return False

        px, py = self.dungeon.player_pos

        # 현재 칸에 추격 엘리트를 남긴 뒤, 천사만 먼 빈 칸으로 이탈시킨다.
        current_tile = self.dungeon.grid[py][px]
        current_tile.kind = "elite"
        current_tile.enemy = enemy
        current_tile.item = None
        current_tile.visited = True

        target = self.find_far_empty_position_from(px, py)
        if target is None:
            self.log("[WARNING] 도주할 빈 공간이 없습니다. 천사는 가까스로 전투만 이탈합니다.", "warning")
            return True

        nx, ny = target
        self.dungeon.player_pos = [nx, ny]
        self.dungeon.grid[ny][nx].visited = True
        self.log("포식모드 상위 이형체에게서 이탈했습니다. 천사는 이형체와 멀리 떨어진 빈 구역으로 강제 이동됩니다.", "system")
        return True


    def move_chasing_elites(self) -> None:
        """포식모드 상위 이형체가 천사를 향해 1턴에 1칸 이동한다."""
        if self.current_enemy is not None or self.auto_combat_active or self.game_finished:
            return

        px, py = self.dungeon.player_pos
        chasers = []
        for y, row in enumerate(self.dungeon.grid):
            for x, tile in enumerate(row):
                if (
                    tile.kind == "elite"
                    and tile.enemy
                    and getattr(tile.enemy, "is_chasing_elite", False)
                ):
                    chasers.append((x, y, tile.enemy))

        for x, y, enemy in chasers:
            # 이미 이동한 추격자가 있을 수 있으므로 현재 위치 재확인.
            if not (0 <= x < self.dungeon.size and 0 <= y < self.dungeon.size):
                continue
            if self.dungeon.grid[y][x].enemy is not enemy:
                continue

            cx, cy = x, y
            for _ in range(1):
                px, py = self.dungeon.player_pos
                if (cx, cy) == (px, py):
                    break

                options = []
                for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                    nx, ny = cx + dx, cy + dy
                    if not (0 <= nx < self.dungeon.size and 0 <= ny < self.dungeon.size):
                        continue
                    if not self.dungeon.has_passage_between(cx, cy, nx, ny):
                        continue
                    dist = abs(px - nx) + abs(py - ny)
                    options.append((dist, nx, ny))

                if not options:
                    break

                options.sort(key=lambda item: item[0])
                moved = False
                for _, nx, ny in options:
                    target_tile = self.dungeon.grid[ny][nx]
                    if target_tile.kind == "void":
                        continue

                    # 천사 위치로 들어오면 즉시 집중전투 인게이지.
                    if (nx, ny) == (px, py):
                        old_tile = self.dungeon.grid[cy][cx]
                        old_tile.kind = "empty"
                        old_tile.enemy = None
                        old_tile.item = None

                        target_tile.kind = "elite"
                        target_tile.enemy = enemy
                        target_tile.item = None
                        target_tile.visited = True
                        self.current_enemy = enemy
                        self.current_tile = target_tile
                        self.stop_auto_progress_for_focus_combat()
                        self.log(f"[WARNING] {enemy.name}이/가 천사를 따라잡았습니다.", "danger")
                        self.log("포식모드 상위 이형체와 인게이지했습니다. 집중전투 패널에서 지시하십시오.", "danger")
                        self.refresh_focus_panel()
                        self.update_status()
                        return

                    if target_tile.kind == "empty":
                        old_tile = self.dungeon.grid[cy][cx]
                        old_tile.kind = "empty"
                        old_tile.enemy = None
                        old_tile.item = None

                        target_tile.kind = "elite"
                        target_tile.enemy = enemy
                        target_tile.item = None
                        # 포식모드 추격자는 미방문 칸에 있어도 지도에 표시된다.
                        cx, cy = nx, ny
                        moved = True
                        break

                if not moved:
                    break

        self.update_status()

    def find_nearest_unvisited_direction(self) -> Optional[str]:
        """현재 위치에서 가장 가까운 미탐색 칸으로 향하는 첫 방향을 BFS로 찾는다."""
        px, py = self.dungeon.player_pos
        size = self.dungeon.size
        visited = {(px, py)}
        queue = deque([(px, py, None)])

        while queue:
            x, y, first_dir = queue.popleft()
            if (x, y) != (px, py) and not self.dungeon.grid[y][x].visited:
                return first_dir

            for direction, (dx, dy) in DIRECTIONS.items():
                nx, ny = x + dx, y + dy
                if not (0 <= nx < size and 0 <= ny < size):
                    continue
                if (nx, ny) in visited:
                    continue
                if not self.dungeon.has_passage_between(x, y, nx, ny):
                    continue
                visited.add((nx, ny))
                queue.append((nx, ny, first_dir or direction))

        return None


    def toggle_auto_progress(self) -> None:
        """자동 진행 ON/OFF. 누른 뒤 5초 동안 다시 누를 수 없다."""
        if getattr(self, "auto_progress_button_cooldown", False):
            return
        if self.game_finished or self.angel.parts["코어"].destroyed:
            self.auto_progress_active = False
            self.update_control_states()
            return

        self.auto_progress_active = not getattr(self, "auto_progress_active", False)
        self.auto_progress_button_cooldown = True
        self.update_control_states()
        self.root.after(5000, self.release_auto_progress_button_cooldown)

        if self.auto_progress_active:
            self.log("[AUTO] 자동 진행을 시작합니다.", "system")
            self.run_after_logs(self.auto_progress_step)
        else:
            self.log("[AUTO] 자동 진행을 정지합니다.", "system")

    def release_auto_progress_button_cooldown(self) -> None:
        self.auto_progress_button_cooldown = False
        self.update_control_states()

    def auto_progress_step(self) -> None:
        """
        로그 출력이 전부 끝난 뒤 1회 자동 행동한다.
        세밀한 함정감지/패턴 대응은 하지 않는다.
        """
        if not getattr(self, "auto_progress_active", False):
            self.update_control_states()
            return
        if self.game_finished:
            self.auto_progress_active = False
            self.update_control_states()
            return
        if self.in_pod_menu or self.auto_combat_active:
            self.run_after_logs(self.auto_progress_step)
            return

        try:
            if self.current_enemy is not None:
                self.auto_focus_combat_step()
            else:
                self.auto_explore_step()
        except Exception as exc:
            self.auto_progress_active = False
            self.log(f"[AUTO ERROR] 자동 진행 중 오류가 발생하여 정지합니다: {exc}", "danger")
            self.update_control_states()
            return

        if self.auto_progress_active:
            self.run_after_logs(self.auto_progress_step)
        self.update_control_states()

    def auto_focus_combat_step(self) -> None:
        """자동 집중전투: 무속성 / 머리 / 공격만 선언한다."""
        if not self.current_enemy:
            return
        self.log("[AUTO] 집중전투: 무속성 / 머리 공격을 선언합니다.", "system")
        if self.combat_attr_var is not None:
            self.combat_attr_var.set("무속성")
        if self.combat_part_var is not None:
            self.combat_part_var.set("머리")
        if self.combat_action_var is not None:
            self.combat_action_var.set("공격")
        self.focus_attack_command()

    def auto_choose_explore_direction(self) -> Optional[str]:
        """가장 가까운 미탐색 칸을 우선 추적하는 자동 탐색 방향 선택."""
        nearest = self.find_nearest_unvisited_direction()
        if nearest:
            return nearest

        adjacent = self.dungeon.get_adjacent_tiles()
        passable = [direction for direction in DIRECTIONS.keys() if direction in adjacent]
        if passable:
            return random.choice(passable)
        return None

    def auto_explore_step(self) -> None:
        direction = self.auto_choose_explore_direction()
        if not direction:
            self.log("[AUTO] 이동 가능한 방향이 없습니다. 자동 진행을 정지합니다.", "warning")
            self.auto_progress_active = False
            return
        self.log(f"[AUTO] 미확인 구역 탐색을 위해 {direction} 방향으로 이동합니다.", "system")
        self.move(direction)


    def item_to_save_dict(self, item: Item) -> Dict:
        """아이템 저장 직렬화."""
        return {
            "name": item.name,
            "kind": item.kind,
            "description": item.description,
            "count": item.count,
            "allowed_parts": list(item.allowed_parts),
            "repair_amount": item.repair_amount,
            "max_hp_bonus": item.max_hp_bonus,
            "stat_bonus": dict(item.stat_bonus),
            "corruption_bonus": item.corruption_bonus,
            "cures": list(item.cures),
            "attribute": item.attribute,
            "fixed_damage": item.fixed_damage,
            "special_effect": item.special_effect,
        }

    def item_from_save_dict(self, data: Dict) -> Item:
        """아이템 로드 역직렬화. 구버전 누락 필드는 기본값으로 보정한다."""
        return Item(
            name=str(data.get("name", "알 수 없는 아이템")),
            kind=str(data.get("kind", "unknown")),
            description=str(data.get("description", "")),
            count=int(data.get("count", 1) or 1),
            allowed_parts=list(data.get("allowed_parts", []) or []),
            repair_amount=int(data.get("repair_amount", 0) or 0),
            max_hp_bonus=int(data.get("max_hp_bonus", 0) or 0),
            stat_bonus=dict(data.get("stat_bonus", {}) or {}),
            corruption_bonus=int(data.get("corruption_bonus", 0) or 0),
            cures=list(data.get("cures", []) or []),
            attribute=str(data.get("attribute", "무속성")),
            fixed_damage=int(data.get("fixed_damage", 0) or 0),
            special_effect=str(data.get("special_effect", "")),
        )

    def equipment_to_save_dict(self, eq: Equipment) -> Dict:
        """장비 저장 직렬화."""
        return {
            "name": eq.name,
            "slot": eq.slot,
            "attribute": eq.attribute,
            "attack": eq.attack,
            "defense": eq.defense,
            "accuracy": eq.accuracy,
            "evasion": eq.evasion,
            "crit_rate": eq.crit_rate,
            "crit_damage": eq.crit_damage,
            "status_resist": eq.status_resist,
            "description": eq.description,
        }

    def equipment_from_save_dict(self, data: Dict) -> Equipment:
        """장비 로드 역직렬화."""
        return Equipment(
            name=str(data.get("name", "이름 없는 장비")),
            slot=str(data.get("slot", "")),
            attribute=str(data.get("attribute", "무속성")),
            attack=int(data.get("attack", 0) or 0),
            defense=int(data.get("defense", 0) or 0),
            accuracy=float(data.get("accuracy", 0.0) or 0.0),
            evasion=float(data.get("evasion", 0.0) or 0.0),
            crit_rate=float(data.get("crit_rate", 0.0) or 0.0),
            crit_damage=float(data.get("crit_damage", 0.0) or 0.0),
            status_resist=float(data.get("status_resist", 0.0) or 0.0),
            description=str(data.get("description", "")),
        )

    def angel_to_save_dict(self) -> Dict:
        """현재 천사 상태를 저장 가능한 dict로 변환한다."""
        a = self.angel
        return {
            "floor": a.floor,
            "corruption": a.corruption,
            "parts": {
                name: {
                    "name": part.name,
                    "hp": part.hp,
                    "max_hp": part.max_hp,
                    "base_max_hp": part.base_max_hp,
                }
                for name, part in a.parts.items()
            },
            "items": {name: self.item_to_save_dict(item) for name, item in a.items.items()},
            "equipment": {slot: self.equipment_to_save_dict(eq) for slot, eq in a.equipment.items()},
            "statuses": dict(a.statuses),
            "base_attack": a.base_attack,
            "base_defense": a.base_defense,
            "base_evasion": a.base_evasion,
            "base_accuracy": a.base_accuracy,
            "base_crit_rate": a.base_crit_rate,
            "base_crit_damage": a.base_crit_damage,
            "base_status_resist": a.base_status_resist,
            "bonus_attack": a.bonus_attack,
            "bonus_defense": a.bonus_defense,
            "bonus_evasion": a.bonus_evasion,
            "bonus_accuracy": a.bonus_accuracy,
            "bonus_crit_rate": a.bonus_crit_rate,
            "bonus_crit_damage": a.bonus_crit_damage,
            "bonus_status_resist": a.bonus_status_resist,
            "move_count_for_corruption": a.move_count_for_corruption,
            "aberrant_blood": a.aberrant_blood,
            "character_name": a.character_name,
            "naru_mode": a.naru_mode,
            "pod_enhance_purchase_count": getattr(self, "pod_enhance_purchase_count", 0),
            "pod_relic_purchase_count": getattr(self, "pod_relic_purchase_count", 0),
            "pod_recovery_purchase_count": getattr(self, "pod_recovery_purchase_count", 0),
            "pod_suppressor_purchase_count": getattr(self, "pod_suppressor_purchase_count", 0),
            "read_scattered_clues": sorted(list(getattr(self, "read_scattered_clues", set()))),  # 구버전 호환용
            "read_scattered_clue_ids": sorted(int(clue_id) for clue_id in getattr(self, "read_scattered_clue_ids", set())),
            "read_memory_fragment_ids": sorted(int(fragment_id) for fragment_id in getattr(self, "read_memory_fragment_ids", set())),
            "final_boundary_pod_used": bool(getattr(self, "final_boundary_pod_used", False)),
        }

    def restore_angel_from_save_dict(self, data: Dict) -> Angel:
        """저장 데이터를 천사 객체로 복원한다. 구버전 세이브와의 호환성을 위해 누락값은 기본값을 사용한다."""
        a = Angel()
        a.floor = int(data.get("floor", 1) or 1)
        a.corruption = int(data.get("corruption", 0) or 0)

        part_data = data.get("parts", {}) or {}
        for name, part in a.parts.items():
            saved = part_data.get(name, {}) or {}
            part.base_max_hp = int(saved.get("base_max_hp", part.base_max_hp) or part.base_max_hp)
            part.max_hp = int(saved.get("max_hp", part.max_hp) or part.max_hp)
            part.hp = max(0, int(saved.get("hp", part.hp) or 0))
            part.name = str(saved.get("name", part.name))

        items = {}
        for key, item_data in (data.get("items", {}) or {}).items():
            try:
                item = self.item_from_save_dict(item_data)
                items[item.name] = item
            except Exception:
                continue
        a.items = items

        equipment = {}
        for slot, eq_data in (data.get("equipment", {}) or {}).items():
            try:
                equipment[slot] = self.equipment_from_save_dict(eq_data)
            except Exception:
                continue
        if equipment:
            a.equipment = equipment

        a.statuses = {str(k): int(v) for k, v in (data.get("statuses", {}) or {}).items() if int(v) > 0}

        for attr, default in [
            ("base_attack", a.base_attack),
            ("base_defense", a.base_defense),
            ("base_evasion", a.base_evasion),
            ("base_accuracy", a.base_accuracy),
            ("base_crit_rate", a.base_crit_rate),
            ("base_crit_damage", a.base_crit_damage),
            ("base_status_resist", a.base_status_resist),
            ("bonus_attack", a.bonus_attack),
            ("bonus_defense", a.bonus_defense),
            ("bonus_evasion", a.bonus_evasion),
            ("bonus_accuracy", a.bonus_accuracy),
            ("bonus_crit_rate", a.bonus_crit_rate),
            ("bonus_crit_damage", a.bonus_crit_damage),
            ("bonus_status_resist", a.bonus_status_resist),
        ]:
            value = data.get(attr, default)
            setattr(a, attr, type(default)(value))

        a.move_count_for_corruption = int(data.get("move_count_for_corruption", 0) or 0)
        a.aberrant_blood = int(data.get("aberrant_blood", 0) or 0)
        a.character_name = str(data.get("character_name", "천사"))
        a.naru_mode = bool(data.get("naru_mode", False))
        return a

    def save_operation_state(self) -> None:
        """5층 단위 보스 클리어 후 다음 스테이지 진입 시 강제 세이브."""
        payload = {
            "save_version": 1,
            "angel": self.angel_to_save_dict(),
        }
        try:
            self.save_file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            self.log("현재 진행중인 작전 상황을 기록했습니다.", "system")
        except Exception as exc:
            self.log(f"[저장 실패] 작전 상황 저장 중 오류가 발생했습니다: {exc}", "warning")

    def reset_log_speed_after_loading(self) -> None:
        """
        작전 재개 시 텍스트 속도를 기본값으로 되돌린다.

        이유:
        엔딩 연출에서는 의도적으로 텍스트 출력 속도를 매우 느리게 만든다.
        이 연출용 속도값이 저장/로드 이후까지 남아 있으면, 작전 재개 후 일반 플레이 로그도 비정상적으로 느려진다.
        따라서 세이브 로드 시점에는 항상 기본 속도 x1.0으로 복구한다.
        """
        self.log_speed_multiplier = 1.0
        if hasattr(self, "log_speed_var"):
            self.log_speed_var.set("1.0")


    def clear_operation_log_view(self) -> None:
        """관리 명령의 작전 재개/작전 폐기 시 플레이 로그 화면과 로그 대기열을 비운다."""
        self.log_queue = []
        self.log_processing = False
        self.log_idle_callbacks = []
        if hasattr(self, "log_text"):
            try:
                self.log_text.config(state=tk.NORMAL)
                self.log_text.delete("1.0", tk.END)
                self.log_text.config(state=tk.DISABLED)
            except tk.TclError:
                pass


    def load_saved_operation(self) -> bool:
        """작전 재개. 저장된 세이브파일을 읽어 천사 상태를 복원하고 해당 층 새 맵을 생성한다."""
        if not self.save_file_path.exists():
            self.show_warning_top("작전 재개 불가", "현재 저장되어있는 작전 상황이 존재하지 않습니다")
            return False

        try:
            payload = json.loads(self.save_file_path.read_text(encoding="utf-8"))
            angel_data = payload.get("angel", payload) if isinstance(payload, dict) else {}
            loaded_angel = self.restore_angel_from_save_dict(angel_data)
        except Exception as exc:
            self.show_warning_top("작전 재개 실패", f"세이브파일을 읽는 중 오류가 발생했습니다.\n{exc}")
            return False

        self.angel = loaded_angel
        self.pod_enhance_purchase_count = int(angel_data.get("pod_enhance_purchase_count", 0) or 0)
        self.pod_relic_purchase_count = int(angel_data.get("pod_relic_purchase_count", 0) or 0)
        self.pod_recovery_purchase_count = int(angel_data.get("pod_recovery_purchase_count", 0) or 0)
        self.pod_suppressor_purchase_count = int(angel_data.get("pod_suppressor_purchase_count", 0) or 0)
        self.read_scattered_clues = set(angel_data.get("read_scattered_clues", []) or [])  # 구버전 호환용
        self.read_scattered_clue_ids = {
            int(clue_id)
            for clue_id in (angel_data.get("read_scattered_clue_ids", []) or [])
            if str(clue_id).isdigit()
        }
        if not self.read_scattered_clue_ids and self.read_scattered_clues:
            name_to_id = self.scattered_clue_name_to_id()
            self.read_scattered_clue_ids = {
                name_to_id[name]
                for name in self.read_scattered_clues
                if name in name_to_id
            }

        self.read_memory_fragment_ids = {
            int(fragment_id)
            for fragment_id in (angel_data.get("read_memory_fragment_ids", []) or [])
            if str(fragment_id).isdigit()
        }
        self.final_boundary_pod_used = bool(angel_data.get("final_boundary_pod_used", False))
        self.dungeon = DungeonMap(self.angel.floor)
        if self.angel.floor == 37:
            self.replace_final_pod_with_gate_if_used()
        self.initialize_stage6_floor_effects()
        self.initialize_stage7_floor_effects()
        self.known_enemy_info = {}
        self.observed_special_positions = set()
        self.observed_special_markers = {}
        self.observed_special_floor = None
        self.current_enemy = None
        self.current_tile = None
        self.game_finished = False
        self.auto_combat_active = False
        self.auto_progress_active = False
        self.auto_progress_button_cooldown = False
        self.in_pod_menu = False
        self.log_queue = []
        self.log_processing = False
        self.log_idle_callbacks = []
        self.turn_count = 0
        self.hate_pulse_parity = random.choice([0, 1, 2])
        self.mob_hate_kill_count = 0
        self.mob_hate_level = 0
        self.reset_floor_action_declaration_state()

        self.reset_log_speed_after_loading()

        self.clear_operation_log_view()

        self.log(f"[작전 재개] 저장된 작전 상황을 불러왔습니다. B{self.angel.floor:02d}부터 재개합니다. 텍스트 속도는 기본값으로 복구되었습니다.", "system")
        self.announce_new_floor_after_generation()
        self.update_status()
        self.refresh_focus_panel()
        return True


    def new_game(self) -> None:
        confirm = self.ask_yesno_top(
            "작전 폐기",
            "현재 작전을 폐기하고 새로운 작전을 시작합니다.\n\n"
            "진행 중인 천사의 기록은 소실됩니다.\n"
            "정말 작전을 폐기하시겠습니까?"
        )
        if not confirm:
            self.log("오퍼레이터가 작전 폐기 명령을 취소했습니다.", "system")
            return

        self.reset_runtime_state()
        self.dungeon = DungeonMap(self.angel.floor)
        self.enter_game_screen()
        self.clear_operation_log_view()
        self.play_opening_sequence()
        self.run_after_logs(self.show_opening_illustration_then_relationship)
        self.update_status()
        self.refresh_focus_panel()

    def fail_operation(self, title: str, message: str) -> bool:
        """작전 실패 공통 처리. 전투/자동진행을 즉시 정지하고 조작 상태를 정리한다."""
        if self.game_finished:
            return True

        self.game_finished = True
        self.auto_progress_active = False
        self.auto_combat_active = False
        self.current_enemy = None
        self.current_tile = None
        self.resist_counter_damage_multiplier = 1.0

        self.log("")
        self.log("[작전 실패]")
        self.log(title)
        self.log(message)

        self.update_status()
        self.update_control_states()
        self.show_info_top("게임 오버", title + chr(10) + chr(10) + message)
        return True


    def check_game_over(self) -> bool:
        if self.game_finished:
            return True

        if self.angel.parts["코어"].destroyed:
            return self.fail_operation(
                "코어가 파괴되었습니다.",
                "천사형 유기소체가 정지했습니다.\n인간이 만든 구원 장치가 심연에 의해 기능을 잃어간다..... 이번에도 인류는 구원받지 못하는 건가.....",
            )

        if self.angel.corruption >= 100:
            return self.fail_operation(
                "침식도 100%. 천사가 폭주했습니다.",
                "오퍼레이터 권한이 상실되었습니다.\n천사는 죽지 않았습니다. 그러나 더 이상 천사가 아닙니다.\n인간이 만든 구원 장치가 심연에 의해 기능을 잃어간다..... 이번에도 인류는 구원받지 못하는 건가.....",
            )

        return False

    def apply_action_status_tick(self) -> None:
        a = self.angel
        if "독" in a.statuses:
            part = a.parts["코어"]
            dmg = max(1, int(part.max_hp * 0.05))
            actual = part.damage(dmg)
            self.log(f"[독] 코어가 최대 내구도의 5%에 해당하는 {actual} 손상을 받았습니다.")
        if "부식" in a.statuses:
            candidates = [
                name for name in ["왼팔", "오른팔", "왼쪽다리", "오른쪽다리", "날개"]
                if not a.parts[name].destroyed
            ]
            if not candidates:
                candidates = ["코어"]
            target_count = min(2 if a.corruption >= 50 else 1, len(candidates))
            targets = random.sample(candidates, k=target_count)
            for part_name in targets:
                part = a.parts[part_name]
                dmg = max(1, int(part.max_hp * 0.10))
                actual = part.damage(dmg)
                self.log(f"[부식] {part_name} 부위가 최대 내구도의 10%에 해당하는 {actual} 손상을 받았습니다.")
        expired = []
        for status in list(a.statuses.keys()):
            if status == "공격 실패":
                continue
            a.statuses[status] -= 1
            if a.statuses[status] <= 0:
                expired.append(status)
        for status in expired:
            del a.statuses[status]
            self.log(f"[상태 회복] {status} 상태가 해제되었습니다.")

    def paralysis_blocks_action(self) -> bool:
        if "마비" not in self.angel.statuses:
            return False
        if random.random() < 0.33:
            self.log("[마비] 천사의 관절 신호가 끊겼습니다. 행동이 실패했습니다.")
            return True
        return False

    def iter_map_enemies(self):
        """현재 맵에 존재하는 적 객체들을 중복 없이 순회한다."""
        seen = set()
        for row in self.dungeon.grid:
            for tile in row:
                enemy = tile.enemy
                if enemy is not None and id(enemy) not in seen:
                    seen.add(id(enemy))
                    yield enemy

    def apply_multiplier_to_enemy(self, enemy: Enemy, ratio: float) -> None:
        """적 능력치에 비율을 적용한다."""
        enemy.max_hp = max(1, int(enemy.max_hp * ratio))
        enemy.hp = max(1 if enemy.rank in ("elite", "boss") else 0, int(enemy.hp * ratio))
        enemy.hp = min(enemy.hp, enemy.max_hp)
        enemy.attack = max(0, int(enemy.attack * ratio))
        enemy.defense = max(0, int(enemy.defense * ratio))
        enemy.accuracy = max(0.0, round(enemy.accuracy * ratio, 3))
        enemy.evasion = max(0.0, min(0.95, round(enemy.evasion * ratio, 3)))
        enemy.crit_rate = max(0.0, min(0.95, round(enemy.crit_rate * ratio, 3)))
        enemy.status_chance = max(0.0, min(0.95, round(enemy.status_chance * ratio, 3)))

    def apply_stage6_enemy_multiplier(self, target_multiplier: float) -> None:
        """26~30층 전용 분노/오만 능력치 변동을 현재 맵 적들에게 적용한다."""
        if not (26 <= self.angel.floor <= 30):
            self.stage6_enemy_multiplier = 1.0
            return
        current = getattr(self, "stage6_enemy_multiplier", 1.0) or 1.0
        ratio = target_multiplier / current
        if abs(ratio - 1.0) < 0.001:
            return
        for enemy in self.iter_map_enemies():
            self.apply_multiplier_to_enemy(enemy, ratio)
        self.stage6_enemy_multiplier = target_multiplier

    def initialize_stage6_floor_effects(self) -> None:
        """층 진입 시 26~30층 전용 분노/오만 상태를 초기화한다."""
        self.stage6_cauldron_destroyed_count = 0
        self.stage6_move_count = 0
        self.stage6_enemy_multiplier = 1.0
        self._stage6_saved_log_speed = None
        if 26 <= self.angel.floor <= 30:
            self.apply_stage6_enemy_multiplier(1.2)

    def initialize_stage7_floor_effects(self) -> None:
        """31~35층 전용 혼돈의 회랑 상태 초기화 및 침묵하는 단죄의 칼날 반환."""
        self.stage7_move_count = 0
        if 31 <= self.angel.floor <= 35:
            relic = self.angel.items.get("단죄하는 침묵의 칼날")
            if relic is None:
                relic = Item(
                    "단죄하는 침묵의 칼날",
                    "relic",
                    "고유 성자의 잔재. 이 회랑에서 0스택으로 되돌아왔다.",
                    count=0,
                    stat_bonus={"relic_tier": 1},
                    special_effect="relic_silent_judgement_blade",
                )
                self.angel.add_item(relic)
            else:
                relic.count = 0
            self.log("침묵하는 단죄의 칼날이 0스택 상태로 천사에게 되돌아왔습니다.", "system")

    def trigger_stage7_movement_effect_if_needed(self) -> None:
        """31~35층 전용. 실제 이동명령 10회마다 혼돈 효과 발생."""
        if not (31 <= self.angel.floor <= 35):
            return
        self.stage7_move_count = getattr(self, "stage7_move_count", 0) + 1
        if self.stage7_move_count % 10 != 0:
            return

        if random.random() < 0.5:
            self.log("뒤틀린 회랑의 혼돈이 천사의 신체 신호를 오염시킵니다.", "danger")
            self.apply_random_general_status()
        else:
            blood = max(0, getattr(self.angel, "aberrant_blood", 0))
            loss = max(1, int(blood * 0.05)) if blood > 0 else 0
            self.angel.aberrant_blood = max(0, blood - loss)
            self.log(f"뒤틀린 회랑의 혼돈이 천사가 모은 이형의 피를 흩어버립니다. 이형의 피 -{loss}.", "danger")


    def restore_stage6_log_speed(self) -> None:
        """침식 폭발 강제 속도 처리 이후 기존 로그 속도를 복구한다."""
        saved = getattr(self, "_stage6_saved_log_speed", None)
        if not saved:
            return
        self.log_speed_multiplier, self.log_delay_ms = saved
        if hasattr(self, "log_speed_var"):
            self.log_speed_var.set(f"{self.log_speed_multiplier:.1f}")
        self._stage6_saved_log_speed = None

    def trigger_stage6_movement_bursts_if_needed(self) -> None:
        """26~30층 전용. 8회 이동마다 침식 폭발 6회 발생."""
        if not (26 <= self.angel.floor <= 30):
            return
        self.stage6_move_count = getattr(self, "stage6_move_count", 0) + 1
        if self.stage6_move_count % 8 != 0:
            return

        self.log("분노와 오만의 심연이 폭주하며 침식 폭발을 일으킵니다.", "danger")
        if getattr(self, "_stage6_saved_log_speed", None) is None:
            self._stage6_saved_log_speed = (self.log_speed_multiplier, self.log_delay_ms)
        self.log_speed_multiplier = 0.2
        self.log_delay_ms = 100
        if hasattr(self, "log_speed_var"):
            self.log_speed_var.set("0.2")
        for index in range(1, 7):
            self.resolve_corrosion_blast_once(index)
        self.run_after_logs(self.restore_stage6_log_speed)


    def move(self, direction: str) -> None:
        self.start_log_turn()
        if self.game_finished:
            return
        if self.auto_combat_active:
            self.log("자동전투가 진행 중입니다. 잠시 기다려 주십시오.")
            return

        if self.current_enemy is not None:
            self.log("현재 인게이지 상태입니다. 집중전투 패널에서 지시하십시오.")
            self.refresh_focus_panel()
            return

        self.log(f"오퍼레이터 명령 : {direction}으로 이동")
        self.register_player_action_declaration()

        self.apply_action_status_tick()
        if self.check_game_over():
            self.update_status()
            return

        if self.paralysis_blocks_action():
            self.update_status()
            return

        if random.random() < self.angel.mobility_blocked_chance():
            self.log("다리 손상으로 정상 이동에 실패했습니다.")
            self.update_status()
            return

        intended_direction = direction
        actual_direction = intended_direction

        # 날개 부위가 완전히 파괴된 경우에만 방향 오류가 발생한다.
        # wing_failure_chance()는 날개가 정상일 때 반드시 0.0을 반환한다.
        if random.random() < self.angel.wing_failure_chance():
            actual_direction = random.choice([d for d in DIRECTIONS if d != intended_direction])
            self.log(f"[방향 오류] 지시 방향 : {intended_direction} / 실제 이동 방향 : {actual_direction}", "warning")
            self.log("날개 파괴로 방향 감각이 흐려졌습니다.", "warning")

        kind, tile = self.dungeon.move(actual_direction)
        if kind == "wall":
            self.log("공간의 벽에 막혔습니다. 복도는 그곳에 존재하지 않았습니다.")
        else:
            self.log(f"천사는 {actual_direction} 방향으로 이동했습니다.")
            self.log("천사는 절망으로 가득찬 끔찍한 심연을 헤치고 나아갑니다.....")
            self.apply_movement_corruption()
            self.apply_relic_move_regen()
            self.register_player_movement_for_elite_chase()
            self.resolve_tile(tile)
            if not self.current_enemy and not self.game_finished and not self.auto_combat_active:
                self.trigger_stage6_movement_bursts_if_needed()
            if not self.current_enemy and not self.game_finished and not self.auto_combat_active:
                self.trigger_stage7_movement_effect_if_needed()

            # 이동 행동 후 처리 우선순위:
            # 1순위 플레이어 이동/칸 이벤트, 2순위 천사의 그림자 1칸 이동, 3순위 포식모드 상위 이형체 2칸 추격.
            if not self.current_enemy and not self.game_finished and not self.auto_combat_active:
                self.move_angel_shadows()
            if not self.current_enemy and not self.game_finished and not self.auto_combat_active:
                self.move_chasing_elites()

            # 칸 이벤트/추격 처리 후, 현재 위치 기준 주변 위험을 보고한다.
            # 단, mob 자동전투가 시작된 경우에는 전투 종료 후 마지막에 보고한다.
            if not self.current_enemy and not self.game_finished and not self.auto_combat_active:
                self.describe_nearby_dangers()

        self.update_status()
        self.check_game_over()

    def abyss_empty_message(self) -> str:
        if 36 <= self.angel.floor <= 38:
            messages = [
                "차갑고, 쓸쓸하고도 고요한 공간입니다.",
                "침식된 세계의 근간이 조용하게 흔들립니다.",
            ]
            return random.choice(messages)

        if 26 <= self.angel.floor <= 30:
            messages = [
                "분노가 핏빛 열기처럼 바닥에서 솟구칩니다.",
                "오만한 이형들의 왕관 없는 포효가 심연을 뒤흔듭니다.",
                "끓어오르는 도가니의 열기가 천사의 관절을 할퀵니다.",
                "심연은 자신을 왕이라 믿는 괴물들의 분노로 가득합니다.",
                "금빛 교만과 붉은 살기가 서로를 집어삼키며 폭주합니다.",
                "천사는 오만의 왕좌가 녹아내리는 소리를 듣습니다.",
            ]
            return random.choice(messages)

        if 21 <= self.angel.floor <= 25:
            messages = [
                "검은 침묵이 천사의 발걸음을 집어삼킵니다.",
                "누구도 고해하지 못한 죄업들이 바닥 아래에서 조용히 꿈틀거립니다.",
                "무너진 고해실의 문짝 같은 잔해가 심연 속으로 가라앉습니다.",
                "말을 잃은 죄인들의 손이 벽면에서 솟아났다가 다시 침묵 속으로 사라집니다.",
                "천사는 들리지 않는 판결문이 자신을 스쳐 지나가는 것을 느낍니다.",
                "침묵은 용서가 아닙니다. 이 심연은 아무 말 없이 죄를 보존하고 있습니다.",
            ]
            return random.choice(messages)

        if 16 <= self.angel.floor <= 20:
            messages = [
                "짙은 욕망이 꿈틀거리며 홀로 오염되지 않은 천사의 신체를 원하고 있다.",
                "먹어도 먹어도 사라지지 않는 허기가 이 공간을 지배하고 있다.",
                "욕망에게는 '끝이 난다'는 개념이 과연 존재하는 것인가?",
                "탐식의 주둥이가 바닥에서부터 솟아나와 주변의 모든 것을 게걸스럽게 씹어먹고 있다.",
                "끝없는 욕망으로 미쳐가는 자들의 과오가 이 공간에 메아리치고 있다.",
                "탄식과 허기의 굴레에 벗어나지 못하는 자들의 비탄이 느껴진다.",
            ]
            return random.choice(messages)

        if 11 <= self.angel.floor <= 15:
            messages = [
                "짙은 심연의 오염된 독기가 휘몰아칩니다.",
                "역겨운 종양덩어리가 바닥에 꿈틀대며 터지고, 그것을 다시 심연이 집어 삼킵니다.",
                "질병과 오염에 고통받은 존재들의 저주와 회한이 메아리칩니다.",
                "질병과 부패 앞에서는 어떠한 강인한 존재도 견뎌내지 못하고 무너지리.",
                "부패하여 녹아내린 살점과 창자가 천장에 매달려 흘러내립니다.",
                "부패의 손아귀가 바닥에서 기어올라와 천사의 몸을 더럽히려 합니다.",
            ]
            return random.choice(messages)

        if 6 <= self.angel.floor <= 10:
            messages = [
                "검붉은 살덩이들이 무언가 웅얼거립니다.",
                "단지 누군가를 무의미하게 저주하는 어리석음만이 느껴진다.",
                "기도의 흔적이 벽에 말라붙어 있지만, 그 안에는 아무 응답도 남아 있지 않습니다.",
                "붉은 심연이 낮게 맥동하고, 그 박동은 오래전에 포기한 심장처럼 느리게 울립니다.",
                "천사는 자신의 염원을 잃지 않고 홀로 나아갑니다.",
            ]
            return random.choice(messages)

        messages = [
            "어둠 속에서, 오래된 피 냄새가 흘러나온다.",
            "정체불명의 이형이 이따금씩 꿈틀거린다.",
            "벽이라고 생각한 것이 천천히 숨을 쉰다.",
            "검은 바닥 아래에서 누군가 손톱으로 긁는 소리가 들린다.",
            "멀리서 젖은 기도문 같은 소리가 끊어졌다 이어진다.",
            "천사의 발밑에서 말라붙은 피가 가루처럼 부서진다.",
            "어둠은 비어 있지 않다. 단지 아직 모습을 고르지 못했을 뿐이다.",
            "천장에 매달린 이빨들이 아주 천천히 흔들린다.",
        ]
        return random.choice(messages)

    def use_pure_hostility_item(self, item: Item) -> None:
        """사용 아이템: 순수한 자의 적의."""
        direction = self.select_direction()
        if not direction:
            return

        dx, dy = DIRECTIONS[direction]
        x, y = self.dungeon.player_pos
        affected = []

        for distance in range(1, 4):
            nx = x + dx * distance
            ny = y + dy * distance
            if not (0 <= nx < self.dungeon.size and 0 <= ny < self.dungeon.size):
                break

            tile = self.dungeon.grid[ny][nx]
            enemy = tile.enemy
            if enemy and tile.kind in ("mob", "elite", "boss"):
                ratio = 0.15 if enemy.rank in ("elite", "boss") else 0.30
                damage = max(1, int(enemy.hp * ratio))
                enemy.hp = max(0, enemy.hp - damage)
                affected.append((enemy, damage, distance, tile))

        self.angel.consume_item(item.name)
        self.angel.corruption += 5

        self.log(f"{item.name} 사용. {direction} 방향으로 순수한 적의를 흘려보냈습니다.", "danger")
        if not affected:
            self.log("그러나 적의가 붙잡을 이형은 그 방향에 없었습니다.")
        else:
            for enemy, damage, distance, tile in affected:
                self.log(f"{distance}칸 앞 {enemy.name}의 HP가 {damage} 감소했습니다. 현재 HP {enemy.hp}/{enemy.max_hp}", "danger")
                if enemy.hp <= 0:
                    self.log(f"{enemy.name}이/가 적의에 짓눌려 무너졌습니다.", "danger")
                    tile.kind = "empty"
                    tile.enemy = None
                    tile.item = None
                    tile.visited = True

        self.log("침식도 +5%.", "danger")
        self.apply_action_status_tick()
        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()


    def use_guide_fairy_shard(self, item: Item) -> None:
        """길잡이 요정의 편린: 심연 관측장치 위치로 이동한다. 집중전투 중 사용 불가."""
        if self.current_enemy is not None:
            self.show_info_top("사용 불가", "길잡이 요정의 편린은 집중전투 중에는 사용할 수 없습니다.")
            return

        target = None
        for y, row in enumerate(self.dungeon.grid):
            for x, tile in enumerate(row):
                if tile.kind == "abyss_observer":
                    target = (x, y)
                    break
            if target:
                break

        self.angel.consume_item(item.name)
        if target is None:
            self.log("길잡의 요정의 편린은 희미한 빛을 발하고 사라졌다.", "system")
            self.update_status()
            self.refresh_focus_panel()
            return

        x, y = target
        self.dungeon.player_pos = [x, y]
        self.dungeon.grid[y][x].visited = True
        self.log("길잡이 요정의 편린이 희미한 빛을 남기며 천사를 이끕니다.", "system")
        self.log("천사는 심연 관측장치의 위치로 이동했습니다.", "system")
        self.resolve_tile(self.dungeon.grid[y][x])
        self.update_status()
        self.refresh_focus_panel()


    def use_item_menu(self) -> None:
        self.start_log_turn()
        if self.game_finished:
            return

        in_focus_combat = self.current_enemy is not None
        item = self.select_item_by_kind(["cure_all", "corruption_suppressor", "direction_attack", "guide_fairy_shard"])
        if not item:
            return

        if item.kind == "direction_attack":
            self.use_pure_hostility_item(item)
            return

        if item.kind == "guide_fairy_shard":
            self.use_guide_fairy_shard(item)
            return

        action_done = False

        if item.kind == "corruption_suppressor":
            reduction = min(5, self.angel.corruption)
            self.angel.corruption -= reduction
            self.angel.consume_item(item.name)
            action_done = True
            self.log(f"{item.name} 사용. 침식도 -{reduction}%.", "system")

        elif item.kind == "cure_all":
            if self.angel.statuses:
                self.angel.statuses.clear()
                self.log(f"{item.name} 사용. 현재 걸려있는 모든 상태이상이 제거되었습니다.", "system")
            else:
                self.log(f"{item.name}을/를 사용했지만 제거할 상태이상이 없습니다.")
            self.angel.consume_item(item.name)
            action_done = True

        if action_done:
            self.apply_action_status_tick()

        if in_focus_combat and action_done and self.current_enemy and not self.check_game_over():
            self.log("아이템 사용 후, 상위 이형체가 반격합니다.", "warning")
            self.enemy_attack(self.current_enemy)

        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()

    def repair_menu(self) -> None:
        self.start_log_turn()
        if self.game_finished:
            return

        in_focus_combat = self.current_enemy is not None
        action_done = False

        item = self.select_item_by_kind(["repair", "revive"])
        if not item:
            return

        # 일반 수복액은 파괴되지 않은 부위만 선택 가능.
        # 재활성 수복핵은 파괴된 부위만 사용 가능.
        if item.kind == "repair":
            allowed = [
                name for name in BODY_PART_NAMES
                if not self.angel.parts[name].destroyed
            ]
            if not allowed:
                self.show_info_top("수복 불가", "수복 가능한 비파괴 부위가 없습니다.")
                return

            part_name = self.select_part(allowed)
            if not part_name:
                return

            part = self.angel.parts[part_name]
            if part.destroyed:
                self.show_warning_top("수복 불가", "파괴된 부위는 일반 수복액으로 수복할 수 없습니다. 재활성 수복핵이 필요합니다.")
                return

            repair_percent = int(item.repair_amount or 40)
            amount = max(1, int(part.max_hp * (repair_percent / 100)))
            repaired = part.repair(amount)
            self.angel.consume_item(item.name)
            action_done = True
            self.log(f"{item.name} 사용. {part_name} 부위가 최대 내구도 {repair_percent}%에 해당하는 {repaired}만큼 수복되었습니다.")

        elif item.kind == "revive":
            allowed = [
                name for name in BODY_PART_NAMES
                if self.angel.parts[name].destroyed and name != "코어"
            ]
            if not allowed:
                self.show_info_top("재활성 불가", "재활성할 수 있는 파괴 부위가 없습니다.")
                return

            part_name = self.select_part(allowed)
            if not part_name:
                return

            part = self.angel.parts[part_name]
            if not part.destroyed:
                self.show_warning_top("재활성 불가", "파괴되지 않은 부위에는 재활성 수복핵을 사용할 수 없습니다.")
                return

            amount = max(1, int(part.max_hp * 0.10))
            repaired = part.repair(amount)
            self.angel.consume_item(item.name)
            action_done = True
            self.log(f"{item.name} 사용. {part_name} 부위가 다시 활성화되었습니다.")
            self.log(f"{part_name} 내구도 최대 내구도 10%에 해당하는 {repaired}만큼 회복. 아직 매우 취약합니다.")
            self.log('천사: "다시 움직입니다. 하지만... 아직 아픕니다."')

        self.apply_action_status_tick()

        if in_focus_combat and action_done and self.current_enemy and not self.check_game_over():
            self.log("수복 지시 후, 상위 이형체가 반격합니다.", "warning")
            self.enemy_attack(self.current_enemy)

        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()

    def enhance_menu(self) -> None:
        self.start_log_turn()
        if self.game_finished:
            return

        item = self.select_item_by_kind(["enhance", "corrupt_enhance", "corrupt_part"])
        if not item:
            return

        if item.kind == "corrupt_part":
            # 침식 파츠는 파괴된 팔/다리/날개에만 장착 가능.
            selectable_parts = [
                name for name in item.allowed_parts
                if self.angel.parts[name].destroyed
            ]

            if not selectable_parts:
                self.show_info_top("장착 불가", "이 침식 파츠를 장착할 수 있는 파괴 부위가 없습니다.")
                return

            part_name = self.select_part(selectable_parts)
            if not part_name:
                return

            part = self.angel.parts[part_name]
            part.max_hp = item.max_hp_bonus
            part.hp = item.max_hp_bonus

            for stat, value in item.stat_bonus.items():
                if stat == "attack":
                    self.angel.bonus_attack += int(value)
                elif stat == "defense":
                    self.angel.bonus_defense += int(value)
                elif stat == "evasion":
                    self.angel.bonus_evasion += float(value)
                elif stat == "accuracy":
                    self.angel.bonus_accuracy += float(value)
                elif stat == "crit_rate":
                    self.angel.bonus_crit_rate += float(value)
                elif stat == "crit_damage":
                    self.angel.bonus_crit_damage += float(value)
                elif stat == "status_resist":
                    self.angel.bonus_status_resist += float(value)

            self.angel.corruption += item.corruption_bonus
            self.angel.consume_item(item.name)

            self.log(f"{item.name}을/를 {part_name}에 장착했습니다.")
            self.log(f"{part_name} 최대 내구도/현재 내구도: {part.max_hp}/{part.hp}")
            self.log(f"침식도 +{item.corruption_bonus}%.")
            self.log('천사: "아하... 다시 움직입니다. 전보다 더 세게 부술 수 있을 것 같습니다."')
            self.apply_action_status_tick()
            self.update_status()
            self.check_game_over()
            return

        # 일반 강화/침식 강화는 파괴되지 않은 부위에만 가능.
        selectable_parts = [
            name for name in item.allowed_parts
            if not self.angel.parts[name].destroyed
        ]

        if not selectable_parts:
            self.show_info_top("강화 불가", "이 강화 자원을 사용할 수 있는 비파괴 부위가 없습니다. 먼저 재활성 수복핵으로 부위를 활성화해야 합니다.")
            return

        part_name = self.select_part(selectable_parts)
        if not part_name:
            return

        if self.angel.parts[part_name].destroyed:
            self.show_warning_top("강화 불가", "파괴된 부위에는 강화 아이템을 사용할 수 없습니다.")
            return

        self.angel.parts[part_name].increase_max_hp(item.max_hp_bonus)

        for stat, value in item.stat_bonus.items():
            if stat == "attack":
                self.angel.bonus_attack += int(value)
            elif stat == "defense":
                self.angel.bonus_defense += int(value)
            elif stat == "evasion":
                self.angel.bonus_evasion += float(value)
            elif stat == "accuracy":
                self.angel.bonus_accuracy += float(value)
            elif stat == "crit_rate":
                self.angel.bonus_crit_rate += float(value)
            elif stat == "crit_damage":
                self.angel.bonus_crit_damage += float(value)
            elif stat == "status_resist":
                self.angel.bonus_status_resist += float(value)

        if item.corruption_bonus:
            self.angel.corruption += item.corruption_bonus
            self.log(f"{item.name}을/를 {part_name}에 접합했습니다. 침식도 +{item.corruption_bonus}%.")
            self.log("검은 조직이 천사의 빈 부분을 대신 채웁니다.")
        else:
            self.log(f"{item.name}을/를 {part_name}에 접합했습니다.")

        if item.max_hp_bonus:
            self.log(f"{part_name} 최대 내구도 +{item.max_hp_bonus}.")

        self.angel.consume_item(item.name)
        self.apply_action_status_tick()
        self.update_status()
        self.check_game_over()

    def amputate_menu(self) -> None:
        self.start_log_turn()
        if self.game_finished: return
        allowed = ["왼팔", "오른팔", "왼쪽다리", "오른쪽다리", "날개"]
        part_name = self.select_part(allowed)
        if not part_name: return
        if part_name == "날개":
            confirm = self.ask_yesno_top("날개 절단 경고", "날개를 절단하면 방향감각 기관을 영구 상실합니다.\n귀환과 탐색이 극도로 불안정해집니다.\n\n정말 명령하시겠습니까?")
            if not confirm:
                self.log("오퍼레이터가 날개 절단 명령을 취소했습니다."); return
        self.log("\n" + f"오퍼레이터 명령: {part_name} 절단.")
        self.log('천사: "명령 확인. 지시된 부위를 즉시 파기합니다."')
        self.log(f"천사는 고통을 이겨내며, 자신의 {part_name}를 잘라냅니다.")

        if part_name == "날개":
            self.log("스스로 자신의 아름다운 날개를 뜯어내 짓이겨버리고 허무 속으로 내던집니다.")
            self.log("뜯겨진 날개가 파르르 떨리며 허무 속으로 서서히 가라앉습니다.")
            self.log('천사: "아.... 윽....."')
            self.log('천사: "날개는 전투 기능에 영향을 주지 않습니다. 그러나..."')
            self.log("응답이 3.8초 지연되었습니다.")
        else:
            self.log("스스로의 손으로 자신의 신경과 뼈, 근육을 짓이기고 끊어버립니다.")
            self.log(f"스스로 자신의 신경과 뼈, 근육을 짓이기고 끊어버립니다. 뜯겨진 {part_name}가 경련을 일으키더니 허무 속으로 서서히 가라앉습니다.")
            self.log('천사: "아.... 윽....."')
        self.angel.parts[part_name].destroy()
        if "부식" in self.angel.statuses:
            del self.angel.statuses["부식"]
            self.log("부식 확산이 중단되었습니다.")
        self.log(f"{part_name} 부위가 절단되었습니다.")
        self.apply_action_status_tick()
        self.update_status(); self.check_game_over()

