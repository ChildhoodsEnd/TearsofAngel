"""
UI 패널 처리 모듈. Tkinter UI 구성, 로그 큐, 상태창, 지도, 인벤토리, 대화 메뉴를 담당한다.
"""

from __future__ import annotations

import random
import re
import tkinter as tk
from pathlib import Path

try:
    from PIL import Image, ImageTk
except ImportError:  # Pillow가 없는 환경에서는 Tk PhotoImage로 대체한다.
    Image = None
    ImageTk = None
from tkinter import messagebox, simpledialog
from typing import Dict, List, Optional, Tuple

from .constants import ATTRIBUTES, BODY_PART_NAMES, DIRECTIONS, EQUIP_SLOTS, WEAK_PARTS
from .dungeon import DungeonMap
from .factories import (
    make_bomb_item,
    make_corrupt_part_item,
    make_enemy,
    make_enhance_item,
    make_relic_item,
    make_repair_item,
)
from .models import Angel, Enemy, Item, Tile

class UiPanelsMixin:
    def _build_ui(self) -> None:
        # 전체 UI를 PanedWindow로 구성해 사용자가 x/y축 크기를 직접 조절할 수 있게 한다.
        main = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashwidth=6, sashrelief=tk.RAISED)
        main.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        left = tk.Frame(main)
        right = tk.Frame(main)
        main.add(left, minsize=300, width=380)
        main.add(right, minsize=820)

        self.angel_face_panel_width = 360
        self.angel_face_panel_height = 220
        self.angel_face_label = tk.Label(left, bg="#050505", bd=1, relief=tk.SUNKEN)
        self.angel_face_label.pack(fill=tk.X, padx=0, pady=(0, 6))
        self.angel_face_images = {}

        self.status_text = tk.Text(left, width=46, height=30, bg="#111111", fg="#eeeeee", font=("바탕", 9))
        # 상태창 행간을 약 50% 늘려 가독성을 높인다.
        self.status_text.tag_configure("statusline", spacing3=5)
        self.status_text.pack(fill=tk.BOTH, expand=True)

        # 오른쪽은 상단 로그/지도 영역과 하단 명령 영역을 세로로 나눈다.
        # 사용자가 sash를 드래그해 y축 크기를 조절할 수 있다.
        right_pane = tk.PanedWindow(right, orient=tk.VERTICAL, sashwidth=6, sashrelief=tk.RAISED)
        right_pane.pack(fill=tk.BOTH, expand=True)

        top_area = tk.Frame(right_pane)
        controls = tk.Frame(right_pane)
        right_pane.add(top_area, minsize=390, height=600)
        right_pane.add(controls, minsize=235, height=260)

        controls.grid_columnconfigure(0, weight=0)
        controls.grid_columnconfigure(1, weight=0)
        controls.grid_columnconfigure(2, weight=0)
        controls.grid_columnconfigure(3, weight=1)
        controls.grid_rowconfigure(0, weight=1)
        controls.grid_rowconfigure(1, weight=1)

        # 상단 영역은 플레이 로그와 우측 지도/아이템 패널을 가로로 나눈다.
        # 사용자가 sash를 드래그해 x축 크기를 조절할 수 있다.
        top_pane = tk.PanedWindow(top_area, orient=tk.HORIZONTAL, sashwidth=6, sashrelief=tk.RAISED)
        top_pane.pack(fill=tk.BOTH, expand=True)

        log_left = tk.Frame(top_pane)
        map_right = tk.Frame(top_pane, bg="#0b0b0b")
        top_pane.add(log_left, minsize=520, width=880)
        top_pane.add(map_right, minsize=250, width=300)

        self.log_text = tk.Text(log_left, width=92, height=26, bg="#050505", fg="#dddddd", font=("바탕", 9), wrap=tk.WORD)
        # 로그 행간과 색상 태그. 현재 행동 로그와 지난 로그를 구분한다.
        self.log_text.tag_configure("logline", spacing3=5)
        self.log_text.tag_configure("log_old", foreground="#666666")
        self.log_text.tag_configure("log_current", foreground="#EAEAEA")
        self.log_text.tag_configure("log_warning", foreground="#E6B85C")
        self.log_text.tag_configure("log_danger", foreground="#D96B6B")
        self.log_text.tag_configure("log_system", foreground="#8FB8D8")
        self.log_text.tag_configure("log_angel", foreground="#D8C7FF")
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.map_view_radius = 2
        self.map_cell_size = 30
        self.map_info_label = tk.Label(
            map_right,
            text="[심연 지도]\n층수: B01",
            bg="#0b0b0b",
            fg="#eeeeee",
            font=("바탕", 9),
            justify=tk.LEFT,
            anchor="w",
        )
        self.map_info_label.pack(side=tk.TOP, fill=tk.X, expand=False)
        self.map_canvas = tk.Canvas(
            map_right,
            width=210,
            height=210,
            bg="#0b0b0b",
            highlightthickness=1,
            highlightbackground="#444444",
        )
        self.map_canvas.pack(side=tk.TOP, fill=tk.NONE, expand=False, pady=(4, 0), anchor=tk.CENTER)

        self.inventory_text = tk.Text(map_right, width=34, height=18, bg="#101010", fg="#eeeeee", font=("바탕", 9), wrap=tk.WORD)
        self.inventory_text.tag_configure("inventoryline", spacing3=4)
        self.inventory_text.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(6, 0))

        speed_frame = tk.LabelFrame(controls, text="텍스트/폰트")
        speed_frame.grid(row=0, column=0, rowspan=2, padx=4, pady=4, sticky="nw")

        self.log_speed_var = tk.StringVar(value="1.0")
        tk.Label(speed_frame, text="속도 x").grid(row=0, column=0, padx=2, pady=2)
        self.log_speed_entry = tk.Entry(speed_frame, width=6, textvariable=self.log_speed_var)
        self.log_speed_entry.grid(row=0, column=1, padx=2, pady=2)
        self.log_speed_button = tk.Button(speed_frame, text="적용", width=8, command=self.apply_log_speed_setting)
        self.log_speed_button.grid(row=1, column=0, columnspan=2, padx=2, pady=2)

        self.font_scale_var = tk.StringVar(value="1.0")
        tk.Label(speed_frame, text="폰트 크기 x").grid(row=3, column=0, padx=2, pady=(8, 2))
        self.font_scale_entry = tk.Entry(speed_frame, width=6, textvariable=self.font_scale_var)
        self.font_scale_entry.grid(row=3, column=1, padx=2, pady=(8, 2))
        self.font_scale_button = tk.Button(speed_frame, text="폰트 적용", width=8, command=self.apply_font_scale_setting)
        self.font_scale_button.grid(row=4, column=0, columnspan=2, padx=2, pady=2)

        move_frame = tk.LabelFrame(controls, text="이동 명령")
        move_frame.grid(row=0, column=1, padx=4, pady=4, sticky="nw")
        # 이동 버튼은 실제 DIRECTIONS 키와 1:1로 연결한다.
        # UI 배치:
        #        북쪽
        # 서쪽          동쪽
        #        남쪽
        btn_north = tk.Button(move_frame, text="북 W", width=10, command=lambda d="북쪽": self.move(d))
        btn_west = tk.Button(move_frame, text="서 A", width=10, command=lambda d="서쪽": self.move(d))
        btn_east = tk.Button(move_frame, text="동 D", width=10, command=lambda d="동쪽": self.move(d))
        btn_south = tk.Button(move_frame, text="남 S", width=10, command=lambda d="남쪽": self.move(d))
        btn_north.grid(row=0, column=1, padx=2, pady=2)
        btn_west.grid(row=1, column=0, padx=2, pady=2)
        tk.Label(move_frame, text="").grid(row=1, column=1, padx=2, pady=2)
        btn_east.grid(row=1, column=2, padx=2, pady=2)
        btn_south.grid(row=2, column=1, padx=2, pady=2)
        self.move_buttons = [btn_north, btn_west, btn_east, btn_south]
        self.move_button_by_direction = {
            "북쪽": btn_north,
            "서쪽": btn_west,
            "동쪽": btn_east,
            "남쪽": btn_south,
        }

        self.bind_keyboard_movement()

        action_frame = tk.LabelFrame(controls, text="관리 명령")
        action_frame.grid(row=0, column=2, rowspan=2, padx=6, pady=4, sticky="nw")
        btn_item = tk.Button(action_frame, text="아이템 사용", width=12, command=self.use_item_menu)
        btn_repair = tk.Button(action_frame, text="부위 수복", width=12, command=self.repair_menu)
        btn_enhance = tk.Button(action_frame, text="부위 강화", width=12, command=self.enhance_menu)
        btn_amputate = tk.Button(action_frame, text="자가절단", width=12, command=self.amputate_menu)
        btn_talk = tk.Button(action_frame, text="천사와의 대화", width=12, command=self.talk_with_angel)
        btn_clue = tk.Button(action_frame, text="심연의 단서", width=12, command=self.show_scattered_clue_archive_menu)
        btn_memory = tk.Button(action_frame, text="기억의 단편", width=12, command=self.show_memory_fragment_archive_menu)
        btn_area = tk.Button(action_frame, text="현재 지역 분석", width=12, command=self.describe_current_area)
        btn_full_map = tk.Button(action_frame, text="심연지도 확인", width=12, command=self.show_full_map_window)
        btn_continue = tk.Button(action_frame, text="작전 재개", width=12, command=self.load_saved_operation)
        btn_new = tk.Button(action_frame, text="작전을 폐기한다", width=12, command=self.new_game)
        self.auto_progress_button = tk.Button(action_frame, text="AUTO OFF", width=12, command=self.toggle_auto_progress)

        btn_item.grid(row=0, column=0, padx=2, pady=2)
        btn_repair.grid(row=0, column=1, padx=2, pady=2)
        btn_enhance.grid(row=0, column=2, padx=2, pady=2)
        btn_amputate.grid(row=1, column=0, padx=2, pady=2)
        btn_talk.grid(row=1, column=1, padx=2, pady=2)
        self.auto_progress_button.grid(row=1, column=2, padx=2, pady=2)
        btn_clue.grid(row=2, column=0, padx=2, pady=2)
        btn_memory.grid(row=2, column=1, padx=2, pady=2)
        btn_area.grid(row=2, column=2, padx=2, pady=2)
        btn_continue.grid(row=3, column=0, padx=2, pady=2)
        btn_new.grid(row=3, column=1, padx=2, pady=2)
        btn_full_map.grid(row=3, column=2, padx=2, pady=2)

        self.action_buttons = {
            "item": btn_item,
            "repair": btn_repair,
            "enhance": btn_enhance,
            "amputate": btn_amputate,
            "talk": btn_talk,
            "clue": btn_clue,
            "memory": btn_memory,
            "auto": self.auto_progress_button,
            "area": btn_area,
            "full_map": btn_full_map,
            "continue": btn_continue,
            "new": btn_new,
        }

        self.focus_frame = tk.LabelFrame(controls, text="집중전투")
        self.focus_frame.grid(row=0, column=3, rowspan=2, padx=6, pady=4, sticky="nsew")
        self.refresh_focus_panel()


    def enable_log_speed_button(self) -> None:
        """텍스트 속도 적용 버튼의 5초 쿨다운을 해제한다."""
        if hasattr(self, "log_speed_button"):
            if self.log_processing or bool(self.log_queue) or getattr(self, "in_pod_menu", False):
                self.log_speed_button.config(state=tk.DISABLED)
            else:
                self.log_speed_button.config(state=tk.NORMAL)

    def enable_font_scale_button(self) -> None:
        """폰트 크기 적용 버튼의 5초 쿨다운을 해제한다."""
        if hasattr(self, "font_scale_button"):
            if self.log_processing or bool(self.log_queue) or getattr(self, "in_pod_menu", False):
                self.font_scale_button.config(state=tk.DISABLED)
            else:
                self.font_scale_button.config(state=tk.NORMAL)

    def apply_font_scale_setting(self) -> None:
        """
        상태창/로그/지도/인벤토리 폰트 크기 배율을 적용한다.
        x1.0 = 9pt, 최대 x6.0.
        """
        try:
            self.root.focus_set()
        except tk.TclError:
            pass
        if hasattr(self, "font_scale_button"):
            self.font_scale_button.config(state=tk.DISABLED)
            self.root.after(5000, self.enable_font_scale_button)

        raw_value = self.font_scale_var.get().strip() if hasattr(self, "font_scale_var") else "1.0"
        try:
            multiplier = float(raw_value)
        except ValueError:
            multiplier = 1.0
            if hasattr(self, "font_scale_var"):
                self.font_scale_var.set("1.0")

        multiplier = max(0.5, min(6.0, multiplier))
        self.font_scale_multiplier = multiplier
        font_size = max(6, int(round(9 * multiplier)))

        for widget_name in ("status_text", "log_text", "inventory_text"):
            widget = getattr(self, widget_name, None)
            if widget is not None:
                try:
                    widget.config(font=("바탕", font_size))
                except tk.TclError:
                    pass

        if hasattr(self, "font_scale_var"):
            self.font_scale_var.set(f"{multiplier:.1f}")

        self.log(f"폰트 크기 배율을 x{multiplier:.1f}로 설정했습니다. 현재 폰트 크기는 {font_size}pt입니다. 심연 지도 폰트는 고정됩니다.", "system")

    def bind_keyboard_movement(self) -> None:
        """WASD 키보드 이동 입력을 등록한다. 한글 입력 상태의 물리 키 입력도 일부 대응한다."""
        self.root.bind("<KeyPress>", self.handle_keyboard_keypress)

    def handle_keyboard_keypress(self, event) -> None:
        """
        키보드 입력을 이동 명령으로 변환한다.
        영문 WASD와 한글 입력 상태에서 같은 물리 키에 해당하는 문자도 처리한다.
        """
        key = getattr(event, "keysym", "")
        char = getattr(event, "char", "")

        if key in ("Return", "KP_Enter"):
            if getattr(self, "cheat_input_buffer", "").strip() == "이나루입니다.":
                self.cheat_input_buffer = ""
                self.activate_naru_cheat_mode()
                return
            self.cheat_input_buffer = ""
            return

        if char and char.isprintable():
            self.cheat_input_buffer = (getattr(self, "cheat_input_buffer", "") + char)[-30:]

        # 한글 두벌식 기준:
        # w -> ㅈ, a -> ㅁ, s -> ㄴ, d -> ㅇ
        key_map = {
            "w": "북쪽", "W": "북쪽", "ㅈ": "북쪽",
            "s": "남쪽", "S": "남쪽", "ㄴ": "남쪽",
            "a": "서쪽", "A": "서쪽", "ㅁ": "서쪽",
            "d": "동쪽", "D": "동쪽", "ㅇ": "동쪽",
        }

        direction = key_map.get(char) or key_map.get(key)
        if direction:
            self.handle_keyboard_move(direction)

    def handle_keyboard_move(self, direction: str) -> None:
        """
        키보드 이동 입력.
        이동 명령 버튼이 비활성화되어 있으면 키 입력도 무시한다.
        """
        button = getattr(self, "move_button_by_direction", {}).get(direction)
        if not button:
            return

        try:
            if str(button.cget("state")) == tk.DISABLED:
                return
        except tk.TclError:
            return

        self.move(direction)

    def apply_log_speed_setting(self) -> None:
        """
        텍스트 로그 출력 속도 배율을 적용한다.
        x1.0 = 0.5초, x2.0 = 1.0초, x0.5 = 0.25초.
        """
        try:
            self.root.focus_set()
        except tk.TclError:
            pass
        if hasattr(self, "log_speed_button"):
            self.log_speed_button.config(state=tk.DISABLED)
            self.root.after(5000, self.enable_log_speed_button)

        raw_value = self.log_speed_var.get().strip() if hasattr(self, "log_speed_var") else "1.0"
        try:
            multiplier = float(raw_value)
        except ValueError:
            multiplier = 1.0
            if hasattr(self, "log_speed_var"):
                self.log_speed_var.set("1.0")

        # 속도 배율은 직관적으로 높을수록 빨라진다.
        # 기본 간격 0.5초 기준:
        # x0.1 = 5.0초, x1.0 = 0.5초, x5.0 = 0.1초.
        multiplier = max(0.1, min(5.0, multiplier))
        self.log_speed_multiplier = multiplier
        self.log_delay_ms = max(100, int(self.log_delay_base_ms / multiplier))

        if hasattr(self, "log_speed_var"):
            self.log_speed_var.set(f"{multiplier:.1f}")

        self.log(f"텍스트 출력 속도를 x{multiplier:.1f}로 설정했습니다. 현재 로그 간격은 {self.log_delay_ms / 1000:.2f}초입니다.", "system")


    def start_log_turn(self) -> None:
        """
        이전 행동의 로그를 흐리게 만들고,
        새 행동에서 출력되는 로그를 현재 로그 색으로 표시한다.
        """
        self.turn_count += 1
        for tag in ("log_current", "log_warning", "log_danger", "log_system", "log_angel"):
            self.log_text.tag_remove(tag, "1.0", tk.END)
        self.log_text.tag_add("log_old", "1.0", "end-1c")


    def guess_log_level(self, message: str) -> str:
        if any(key in message for key in ["함정", "부위 파괴", "피해", "파괴", "굴복", "게임 오버", "작전 실패", "심연의 증오"]):
            return "danger"
        if any(key in message for key in ["경고", "위험", "날개가", "날갯깃", "인게이지"]):
            return "warning"
        if any(key in message for key in ["천사:", "천사 :"]):
            return "angel"
        if any(key in message for key in ["요람", "게이트", "지역 분석", "성자의 잔재", "작전 개시", "하강", "오프닝"]):
            return "system"
        return "current"


    def log(self, message: str = "", level: Optional[str] = None) -> None:
        """
        모든 텍스트 로그는 큐에 들어간 뒤 0.5초 간격으로 순차 출력된다.
        """
        tag = "log_" + (level if level else self.guess_log_level(message))
        if tag not in {"log_current", "log_warning", "log_danger", "log_system", "log_angel"}:
            tag = "log_current"
        self.log_queue.append((message, tag))
        self.update_control_states()
        if not self.log_processing:
            self.log_processing = True
            self.update_control_states()
            self.root.after(0, self.process_log_queue)


    def process_log_queue(self) -> None:
        if not self.log_queue:
            self.log_processing = False
            self.update_control_states()
            callbacks = self.log_idle_callbacks
            self.log_idle_callbacks = []
            for callback in callbacks:
                self.root.after(0, callback)
            return

        message, tag = self.log_queue.pop(0)
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n\n", ("logline", tag))
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        self.root.after(self.log_delay_ms, self.process_log_queue)


    def insert_log_image(self, filename: str, *, missing_label: str = "이미지", ref_attr: str = "_log_image_refs", scale: float = 0.7) -> bool:
        """
        assets 폴더의 이미지를 플레이 로그에 삽입한다.

        엔딩/오프닝처럼 장면 전환용 이미지는 이 함수를 통해 삽입해
        항상 가운데 정렬하고, 이미지 상단이 보이도록 스크롤을 고정한다.
        """
        if not hasattr(self, "log_text"):
            return False

        path = Path(__file__).resolve().parents[1] / "assets" / filename
        if not path.exists():
            self.log(f"[{missing_label} 없음] {filename}", "warning")
            return False

        try:
            if scale != 1.0 and Image is not None and ImageTk is not None:
                source_image = Image.open(path)
                width, height = source_image.size
                resized_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                image = ImageTk.PhotoImage(source_image.resize(resized_size, resampling))
            else:
                image = tk.PhotoImage(file=str(path))
                # Pillow가 없는 환경에서도 70% 배율은 최대한 유지한다.
                if scale == 0.7:
                    image = image.zoom(7, 7).subsample(10, 10)
        except (tk.TclError, OSError, ValueError) as exc:
            self.log(f"[{missing_label} 로딩 실패] {filename}: {exc}", "warning")
            return False

        if not hasattr(self, ref_attr):
            setattr(self, ref_attr, [])
        getattr(self, ref_attr).append(image)

        self.log_text.config(state=tk.NORMAL)
        self.log_text.tag_configure("image_center", justify=tk.CENTER)
        self.log_text.insert(tk.END, "\n\n")
        image_line_start = self.log_text.index("end-1c linestart")
        image_index = self.log_text.index(tk.END)
        self.log_text.image_create(tk.END, image=image)
        self.log_text.insert(tk.END, "\n")
        image_line_end = self.log_text.index(f"{image_index} lineend")
        self.log_text.tag_add("image_center", image_line_start, image_line_end)
        self.log_text.see(image_line_start)
        self.log_text.config(state=tk.DISABLED)
        self.root.update_idletasks()
        return True


    def show_opening_illustration_then_relationship(self) -> None:
        """오프닝 로그 이후 오프닝 일러스트를 출력하고 관계 입력 단계로 넘어간다."""
        self.insert_log_image("opening1.png", missing_label="오프닝 이미지", ref_attr="_opening_image_refs")
        self.initialize_operator_relationship_then_start()


    def run_after_logs(self, callback) -> None:
        """현재 로그 큐가 모두 출력된 뒤 callback을 실행한다."""
        if self.log_queue or self.log_processing:
            self.log_idle_callbacks.append(callback)
        else:
            self.root.after(0, callback)


    def close_toplevel_safely(self, win: tk.Toplevel) -> None:
        """grab_set이 걸린 Toplevel을 안전하게 닫는다."""
        try:
            win.grab_release()
        except tk.TclError:
            pass
        try:
            win.destroy()
        except tk.TclError:
            pass


    def set_widget_state(self, widget, state: str) -> None:
        try:
            widget.config(state=state)
        except tk.TclError:
            pass


    def update_control_states(self) -> None:
        """로그 출력/집중전투/자동진행 상태에 따라 버튼 상태를 갱신한다."""
        logging_busy = self.log_processing or bool(self.log_queue)
        in_focus_combat = self.current_enemy is not None
        in_pod_menu = getattr(self, "in_pod_menu", False)
        auto_active = getattr(self, "auto_progress_active", False)
        auto_cooldown = getattr(self, "auto_progress_button_cooldown", False)

        if self.game_finished:
            if hasattr(self, "auto_progress_button"):
                self.auto_progress_button.config(text="AUTO OFF")
                self.set_widget_state(self.auto_progress_button, tk.DISABLED)
            for button in self.move_buttons:
                self.set_widget_state(button, tk.DISABLED)
            for key, button in self.action_buttons.items():
                self.set_widget_state(button, tk.NORMAL if key in ("new", "continue") else tk.DISABLED)
            if hasattr(self, "log_speed_button"):
                self.set_widget_state(self.log_speed_button, tk.DISABLED)
            if hasattr(self, "font_scale_button"):
                self.set_widget_state(self.font_scale_button, tk.DISABLED)
            return

        if hasattr(self, "auto_progress_button"):
            self.auto_progress_button.config(text="AUTO ON" if auto_active else "AUTO OFF")
            self.set_widget_state(self.auto_progress_button, tk.DISABLED if auto_cooldown else tk.NORMAL)

        def set_action_buttons_except_auto(state: str) -> None:
            for key, button in self.action_buttons.items():
                if key == "auto":
                    continue
                self.set_widget_state(button, state)

        if auto_active:
            for button in self.move_buttons:
                self.set_widget_state(button, tk.DISABLED)
            set_action_buttons_except_auto(tk.DISABLED)
            if hasattr(self, "log_speed_button"):
                self.set_widget_state(self.log_speed_button, tk.DISABLED)
            if hasattr(self, "font_scale_button"):
                self.set_widget_state(self.font_scale_button, tk.DISABLED)
            return

        if in_pod_menu:
            for button in self.move_buttons:
                self.set_widget_state(button, tk.DISABLED)
            set_action_buttons_except_auto(tk.DISABLED)
            if hasattr(self, "log_speed_button"):
                self.set_widget_state(self.log_speed_button, tk.DISABLED)
            if hasattr(self, "font_scale_button"):
                self.set_widget_state(self.font_scale_button, tk.DISABLED)
            return

        if logging_busy:
            for button in self.move_buttons:
                self.set_widget_state(button, tk.DISABLED)
            set_action_buttons_except_auto(tk.DISABLED)
            if hasattr(self, "log_speed_button"):
                self.set_widget_state(self.log_speed_button, tk.DISABLED)
            if hasattr(self, "font_scale_button"):
                self.set_widget_state(self.font_scale_button, tk.DISABLED)
            return

        if in_focus_combat:
            for button in self.move_buttons:
                self.set_widget_state(button, tk.DISABLED)
            for key, button in self.action_buttons.items():
                if key == "auto":
                    continue
                allowed = key in ("item", "repair", "new")
                self.set_widget_state(button, tk.NORMAL if allowed else tk.DISABLED)
            if hasattr(self, "log_speed_button"):
                self.set_widget_state(self.log_speed_button, tk.NORMAL)
            if hasattr(self, "font_scale_button"):
                self.set_widget_state(self.font_scale_button, tk.NORMAL)
            return

        for button in self.move_buttons:
            self.set_widget_state(button, tk.NORMAL)
        set_action_buttons_except_auto(tk.NORMAL)
        if hasattr(self, "log_speed_button"):
            self.set_widget_state(self.log_speed_button, tk.NORMAL)
        if hasattr(self, "font_scale_button"):
            self.set_widget_state(self.font_scale_button, tk.NORMAL)


    def center_window(self, win: tk.Toplevel, width: Optional[int] = None, height: Optional[int] = None) -> None:
        """Toplevel 창을 현재 게임 창 중앙에 배치한다."""
        self.root.update_idletasks()
        win.update_idletasks()

        if width is None:
            width = max(win.winfo_width(), win.winfo_reqwidth())
        if height is None:
            height = max(win.winfo_height(), win.winfo_reqheight())

        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        root_w = max(self.root.winfo_width(), self.root.winfo_reqwidth())
        root_h = max(self.root.winfo_height(), self.root.winfo_reqheight())

        x = root_x + max(0, (root_w - width) // 2)
        y = root_y + max(0, (root_h - height) // 2)

        # 화면 밖으로 나가지 않도록 보정한다.
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, min(x, max(0, screen_w - width)))
        y = max(0, min(y, max(0, screen_h - height)))

        win.geometry(f"{width}x{height}+{x}+{y}")
        win.update_idletasks()


    def show_info_top(self, title: str, message: str) -> None:
        self.root.lift()
        self.root.attributes("-topmost", True)
        messagebox.showinfo(title, message, parent=self.root)
        self.root.attributes("-topmost", False)


    def show_warning_top(self, title: str, message: str) -> None:
        self.root.lift()
        self.root.attributes("-topmost", True)
        messagebox.showwarning(title, message, parent=self.root)
        self.root.attributes("-topmost", False)


    def ask_yesno_top(self, title: str, message: str) -> bool:
        self.root.lift()
        self.root.attributes("-topmost", True)
        result = messagebox.askyesno(title, message, parent=self.root)
        self.root.attributes("-topmost", False)
        return result


    def ask_integer_top(self, title: str, prompt: str) -> Optional[int]:
        self.root.lift()
        self.root.attributes("-topmost", True)
        result = simpledialog.askinteger(title, prompt, parent=self.root)
        self.root.attributes("-topmost", False)
        return result


    def ask_string_top(self, title: str, prompt: str) -> Optional[str]:
        self.root.lift()
        self.root.attributes("-topmost", True)
        result = simpledialog.askstring(title, prompt, parent=self.root)
        self.root.attributes("-topmost", False)
        return result


    def ask_pod_choice(self, menu_text: str, allow_cancel: bool = False, width: int = 720) -> Optional[int]:
        """
        천사의 요람 전용 버튼 선택창.
        기존의 하단 숫자 버튼 대신, '1. 내용' 줄 자체를 큰 버튼으로 보여준다.
        """
        win = tk.Toplevel(self.root)
        win.title("천사의 요람")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(True, True)
        win.protocol("WM_DELETE_WINDOW", lambda: self.close_toplevel_safely(win) if allow_cancel else None)

        result = tk.IntVar(value=0)

        raw_lines = menu_text.splitlines()
        header_lines = []
        option_lines = []

        option_pattern = re.compile(r"^\s*(\d+)\.\s*(.+?)\s*$")
        for line in raw_lines:
            match = option_pattern.match(line)
            if match:
                option_lines.append((int(match.group(1)), match.group(2)))
            else:
                # "번호를 입력하세요."는 버튼 UI에서는 불필요하므로 표시하지 않는다.
                if line.strip() == "번호를 입력하세요.":
                    continue
                header_lines.append(line)

        header_text = "\n".join(header_lines).strip()

        outer = tk.Frame(win)
        outer.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)

        if header_text:
            tk.Label(
                outer,
                text=header_text,
                justify=tk.LEFT,
                anchor="w",
                padx=4,
                pady=4,
                wraplength=width - 60,
            ).pack(fill=tk.X)

        btn_container = tk.Frame(outer)
        btn_container.pack(fill=tk.BOTH, expand=True, pady=(8, 8))

        def choose(value: int) -> None:
            result.set(value)
            self.close_toplevel_safely(win)

        for number, label in option_lines:
            btn = tk.Button(
                btn_container,
                text=f"{number}. {label}",
                anchor="w",
                justify=tk.LEFT,
                wraplength=width - 70,
                command=lambda v=number: choose(v),
                padx=10,
                pady=8,
            )
            btn.pack(fill=tk.X, pady=3)

        if allow_cancel:
            bottom = tk.Frame(outer)
            bottom.pack(fill=tk.X, pady=(4, 0))

            def cancel() -> None:
                result.set(0)
                self.close_toplevel_safely(win)

            tk.Button(bottom, text="취소", width=14, command=cancel).pack(side=tk.RIGHT)

        self.center_window(win, width=width, height=max(360, min(760, 150 + len(option_lines) * 52)))
        win.after_idle(lambda: self.center_window(win, width=width, height=max(360, min(760, 150 + len(option_lines) * 52))))
        win.lift()
        win.focus_force()
        self.root.wait_window(win)

        value = result.get()
        if value == 0:
            return None
        return value


    def render_minimap(self) -> str:
        """
        현재 층의 맵을 간단한 그리드로 표시한다.
        36~38층은 최종 경계 구간이므로 주요 위치를 의도적으로 표기한다.

        A: 천사 현재 위치
        ·: 미방문 칸
        □: 방문한 빈 칸
        ?: 공개된 아이템/방문 오브젝트
        G: 게이트
        P: 천사의 요람
        C: 침식의 뿌리
        B: 보스
        M: 문을 향해 매달린 죄인
        """
        if not hasattr(self, "dungeon") or self.dungeon is None:
            return "맵 정보 없음"

        px, py = self.dungeon.player_pos
        size = self.dungeon.size

        radius = getattr(self, "map_view_radius", 2)
        visible_size = radius * 2 + 1

        if size <= visible_size:
            x0, x1 = 0, size - 1
            y0, y1 = 0, size - 1
            partial = False
        else:
            x0 = max(0, min(px - radius, size - visible_size))
            y0 = max(0, min(py - radius, size - visible_size))
            x1 = min(size - 1, x0 + visible_size - 1)
            y1 = min(size - 1, y0 + visible_size - 1)
            partial = True

        width = x1 - x0 + 1
        rows = []
        self._last_minimap_tag_cells = []

        border = "+" + "---+" * width
        rows.append(border)

        text_marker_by_kind = {
            "gate": " G ",
            "stairs": " G ",
            "pod": " P ",
            "final_pod": " P ",
            "gate_sinner": " M ",
            "corruption_root": " C ",
            "boss": " B ",
        }

        for y in range(y0, y1 + 1):
            cells = []
            row_line_index = len(rows)
            for x in range(x0, x1 + 1):
                tile = self.dungeon.grid[y][x]
                tag = None
                if tile.kind == "void":
                    mark = "   "
                elif x == px and y == py:
                    mark = " A "
                elif 36 <= self.angel.floor <= 38 and (self.angel.floor != 38 or tile.kind == "boss") and tile.kind in text_marker_by_kind:
                    mark = text_marker_by_kind[tile.kind]
                    tag = "map_red_o" if tile.kind in ("corruption_root", "boss") else "map_observed"
                elif 36 <= self.angel.floor <= 38 and self.angel.floor == 36 and tile.kind in ("resource", "enhance"):
                    mark = " ? "
                elif (
                    getattr(self, "observed_special_floor", None) == self.angel.floor
                    and (x, y) in getattr(self, "observed_special_positions", set())
                ):
                    marker_kind = getattr(self, "observed_special_markers", {}).get((x, y), tile.kind)
                    mark = text_marker_by_kind.get(marker_kind, " O ")
                    tag = "map_red_o" if marker_kind in ("corruption_root", "boss") else "map_observed"
                elif tile.kind == "angel_shadow":
                    mark = " S "
                elif tile.kind == "elite" and tile.enemy and getattr(tile.enemy, "is_chasing_elite", False):
                    mark = " E "
                elif tile.visited:
                    if tile.kind == "empty":
                        mark = " □ "
                    else:
                        mark = " ? "
                else:
                    mark = " · "

                if tag:
                    # cell start in the row line: leading '|' plus 4 chars per previous cell.
                    cell_start = 1 + len(cells) * 4
                    self._last_minimap_tag_cells.append((row_line_index, cell_start, tag))
                cells.append(mark)
            rows.append("|" + "|".join(cells) + "|")
            rows.append(border)

        return "\n".join(rows)


    def preserve_text_scroll(self, widget: tk.Text, update_func) -> None:
        """
        Text 위젯의 현재 y축 스크롤 위치를 보존한 채 내용을 갱신한다.
        플레이 로그를 제외한 상태창/지도/아이템 패널 갱신에 사용한다.
        """
        try:
            yview = widget.yview()
        except tk.TclError:
            yview = (0.0, 1.0)

        update_func()

        try:
            widget.yview_moveto(yview[0])
        except tk.TclError:
            pass


    def special_map_marker_visual(self, marker_kind: str) -> tuple[str, str, str]:
        """관측/최종 경계 특수 위치의 Canvas 지도 표시값을 반환한다."""
        if marker_kind in ("gate", "stairs"):
            return "G", "#ffffff", "#2F5F9F"
        if marker_kind in ("pod", "final_pod"):
            return "P", "#ffffff", "#3C6F4A"
        if marker_kind == "gate_sinner":
            return "M", "#ffffff", "#6A4A2A"
        if marker_kind == "corruption_root":
            return "C", "#ffffff", "#8A2A2A"
        if marker_kind == "boss":
            return "B", "#ffffff", "#8A2A2A"
        return "O", "#ffffff", "#2F5F9F"

    def map_tile_visual(self, x: int, y: int, tile) -> tuple[str, str, str]:
        """Canvas 지도용 칸 표시값을 반환한다. 반환값: 문자, 글자색, 배경색."""
        px, py = self.dungeon.player_pos

        if x == px and y == py:
            return "A", "#ffffff", "#3059A6"

        if tile.kind == "void":
            return "", "#0b0b0b", "#0b0b0b"

        if 36 <= self.angel.floor <= 38:
            if self.angel.floor == 38 and tile.kind == "boss":
                return self.special_map_marker_visual("boss")
            if tile.kind in ("gate", "stairs", "pod", "final_pod", "corruption_root"):
                return self.special_map_marker_visual(tile.kind)
            if self.angel.floor == 36 and tile.kind in ("resource", "enhance"):
                return "?", "#dddddd", "#1A1A1A"

        if (
            getattr(self, "observed_special_floor", None) == self.angel.floor
            and (x, y) in getattr(self, "observed_special_positions", set())
        ):
            marker_kind = getattr(self, "observed_special_markers", {}).get((x, y), tile.kind)
            return self.special_map_marker_visual(marker_kind)

        if tile.kind == "angel_shadow":
            return "S", "#ffffff", "#3C2A66"
        if tile.kind == "elite" and tile.enemy and getattr(tile.enemy, "is_chasing_elite", False):
            return "E", "#ffffff", "#8A2A2A"

        if tile.visited:
            if tile.kind == "empty":
                return "□", "#dddddd", "#1A1A1A"
            return "?", "#eeeeee", "#444444"

        return "·", "#777777", "#111111"


    def draw_maze_walls_on_canvas(self, canvas, x0: int, y0: int, x1: int, y1: int, cell: int) -> None:
        """Canvas 지도 위에 칸 덩어리형 맵의 외곽선을 그린다."""
        wall_color = "#777777"
        wall_width = 3

        for gy, y in enumerate(range(y0, y1 + 1)):
            for gx, x in enumerate(range(x0, x1 + 1)):
                if not (0 <= x < self.dungeon.size and 0 <= y < self.dungeon.size):
                    continue
                tile = self.dungeon.grid[y][x]
                if tile.kind == "void":
                    continue

                x_left = gx * cell
                y_top = gy * cell
                x_right = x_left + cell
                y_bottom = y_top + cell

                # 바깥과 맞닿은 면만 굵은 외곽선으로 그린다.
                if y == 0 or self.dungeon.grid[y - 1][x].kind == "void":
                    canvas.create_line(x_left, y_top, x_right, y_top, fill=wall_color, width=wall_width)
                if x == 0 or self.dungeon.grid[y][x - 1].kind == "void":
                    canvas.create_line(x_left, y_top, x_left, y_bottom, fill=wall_color, width=wall_width)
                if x == self.dungeon.size - 1 or self.dungeon.grid[y][x + 1].kind == "void":
                    canvas.create_line(x_right, y_top, x_right, y_bottom, fill=wall_color, width=wall_width)
                if y == self.dungeon.size - 1 or self.dungeon.grid[y + 1][x].kind == "void":
                    canvas.create_line(x_left, y_bottom, x_right, y_bottom, fill=wall_color, width=wall_width)

    def update_map_panel(self) -> None:
        """우측 상단 맵 정보 패널 갱신. 텍스트 아트 대신 Canvas 격자로 표시한다."""
        if not hasattr(self, "map_canvas"):
            return

        size = self.dungeon.size
        px, py = self.dungeon.player_pos
        radius = getattr(self, "map_view_radius", 2)
        visible_size = radius * 2 + 1

        if size <= visible_size:
            x0, x1 = 0, size - 1
            y0, y1 = 0, size - 1
        else:
            x0 = max(0, min(px - radius, size - visible_size))
            y0 = max(0, min(py - radius, size - visible_size))
            x1 = min(size - 1, x0 + visible_size - 1)
            y1 = min(size - 1, y0 + visible_size - 1)

        width = x1 - x0 + 1
        height = y1 - y0 + 1
        cell = getattr(self, "map_cell_size", 30)
        canvas_w = max(1, width * cell)
        canvas_h = max(1, height * cell)

        if hasattr(self, "map_info_label"):
            self.map_info_label.config(
                text=f"[심연 지도]\n층수: B{self.angel.floor:02d}"
            )

        self.map_canvas.config(width=canvas_w, height=canvas_h)
        self.map_canvas.delete("all")

        for gy, y in enumerate(range(y0, y1 + 1)):
            for gx, x in enumerate(range(x0, x1 + 1)):
                tile = self.dungeon.grid[y][x]
                if tile.kind == "void":
                    continue
                mark, fg, bg = self.map_tile_visual(x, y, tile)
                x_left = gx * cell
                y_top = gy * cell
                x_right = x_left + cell
                y_bottom = y_top + cell

                self.map_canvas.create_rectangle(
                    x_left,
                    y_top,
                    x_right,
                    y_bottom,
                    fill=bg,
                    outline="#555555",
                )
                self.map_canvas.create_text(
                    x_left + cell / 2,
                    y_top + cell / 2,
                    text=mark,
                    fill=fg,
                    font=("바탕", 11, "bold"),
                )

        self.draw_maze_walls_on_canvas(self.map_canvas, x0, y0, x1, y1, cell)


    def show_full_map_window(self) -> None:
        """현재 층의 전체 심연 지도를 팝업으로 표시한다. 미확인 오브젝트는 공개하지 않는다."""
        if not hasattr(self, "dungeon") or self.dungeon is None:
            return
        existing = getattr(self, "_full_map_window", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            existing.focus_set()
            return

        min_x, min_y, max_x, max_y = self.dungeon.active_bounds()
        width = max_x - min_x + 1
        height = max_y - min_y + 1
        max_dim = max(width, height)
        cell = 32 if max_dim <= 8 else 28 if max_dim <= 10 else 24
        canvas_w = max(1, width * cell)
        canvas_h = max(1, height * cell)

        win = tk.Toplevel(self.root)
        win.title(f"심연지도 확인 - B{self.angel.floor:02d}")
        win.configure(bg="#0b0b0b")
        win.transient(self.root)
        win.resizable(False, False)
        self._full_map_window = win

        def close_full_map() -> None:
            try:
                win.grab_release()
            except tk.TclError:
                pass
            try:
                win.destroy()
            except tk.TclError:
                pass
            if getattr(self, "_full_map_window", None) is win:
                self._full_map_window = None

        win.protocol("WM_DELETE_WINDOW", close_full_map)

        title = tk.Label(
            win,
            text=f"[심연지도 확인]  B{self.angel.floor:02d}",
            bg="#0b0b0b",
            fg="#eeeeee",
            font=("바탕", 10, "bold"),
            anchor="center",
        )
        title.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(8, 4))

        canvas_frame = tk.Frame(win, bg="#0b0b0b")
        canvas_frame.pack(side=tk.TOP, padx=10, pady=6)

        canvas = tk.Canvas(
            canvas_frame,
            width=canvas_w,
            height=canvas_h,
            bg="#0b0b0b",
            highlightthickness=1,
            highlightbackground="#555555",
        )
        canvas.pack(anchor=tk.CENTER)

        for gy, y in enumerate(range(min_y, max_y + 1)):
            for gx, x in enumerate(range(min_x, max_x + 1)):
                tile = self.dungeon.grid[y][x]
                if tile.kind == "void":
                    continue
                mark, fg, bg = self.map_tile_visual(x, y, tile)
                x_left = gx * cell
                y_top = gy * cell
                x_right = x_left + cell
                y_bottom = y_top + cell

                canvas.create_rectangle(
                    x_left,
                    y_top,
                    x_right,
                    y_bottom,
                    fill=bg,
                    outline="#555555",
                )
                canvas.create_text(
                    x_left + cell / 2,
                    y_top + cell / 2,
                    text=mark,
                    fill=fg,
                    font=("바탕", 11, "bold"),
                )

        self.draw_maze_walls_on_canvas(canvas, min_x, min_y, max_x, max_y, cell)

        desc = tk.Label(
            win,
            text="현재까지 지나온 길과 확인된 오브젝트만 표시됩니다.",
            bg="#0b0b0b",
            fg="#aaaaaa",
            font=("바탕", 9),
            anchor="center",
        )
        desc.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(2, 8))

        close_btn = tk.Button(win, text="닫기", width=12, command=close_full_map)
        close_btn.pack(side=tk.TOP, pady=(0, 10))

        try:
            win.grab_set()
            win.focus_set()
        except tk.TclError:
            pass

        win.update_idletasks()
        try:
            x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - win.winfo_width()) // 2)
            y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - win.winfo_height()) // 2)
            win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass


    def update_inventory_panel(self) -> None:
        """우측 지도 아래 아이템/자원/성자의 잔재 패널 갱신."""
        if not hasattr(self, "inventory_text"):
            return

        a = self.angel
        item_lines = [f"- {item.name} x{item.count}: {item.description}" for item in a.items.values() if item.kind != "relic"] or ["- 없음"]
        relic_lines = [f"- {item.name}: {item.description}" for item in a.relic_items()] or ["- 없음"]

        content = f"""[보유 아이템 / 자원]
이형의 피: {a.aberrant_blood}

{chr(10).join(item_lines)}

[성자의 잔재]
{chr(10).join(relic_lines)}
"""

        def _update() -> None:
            self.inventory_text.config(state=tk.NORMAL)
            self.inventory_text.delete("1.0", tk.END)
            self.inventory_text.insert(tk.END, content.strip(), "inventoryline")
            self.inventory_text.config(state=tk.DISABLED)

        self.preserve_text_scroll(self.inventory_text, _update)


    def load_angel_face_image(self, filename: str) -> Optional[tk.PhotoImage]:
        """좌측 상단 천사 얼굴 이미지를 assets에서 로드한다."""
        if filename in getattr(self, "angel_face_images", {}):
            return self.angel_face_images[filename]

        path = Path(__file__).resolve().parents[1] / "assets" / filename
        if not path.exists():
            return None

        image = tk.PhotoImage(file=str(path))
        self.angel_face_images[filename] = image
        return image

    def update_angel_face_panel(self) -> None:
        """머리 내구도에 따라 천사 얼굴 패널 이미지를 갱신한다."""
        if not hasattr(self, "angel_face_label"):
            return
        try:
            head = self.angel.parts["머리"]
            filename = "angel_face2.png" if head.max_hp > 0 and head.hp / head.max_hp <= 0.50 else "angel_face.png"
        except Exception:
            filename = "angel_face.png"

        image = self.load_angel_face_image(filename)
        if image is None:
            self.angel_face_label.config(text=f"[이미지 없음: {filename}]", fg="#888888", image="", width=48, height=12)
            return

        self.angel_face_label.config(image=image, text="")
        self.angel_face_label.image = image


    def update_status(self) -> None:
        a = self.angel
        self.update_angel_face_panel()
        self.update_map_panel()
        self.update_inventory_panel()
        self.update_control_states()

        try:
            status_yview = self.status_text.yview()
        except tk.TclError:
            status_yview = (0.0, 1.0)

        self.status_text.config(state=tk.NORMAL)
        self.status_text.delete("1.0", tk.END)

        if a.parts["머리"].destroyed:
            content = "[상태창 오류]\n\n머리 부위가 파괴되었습니다.\n대부분의 상태 정보를 표시할 수 없습니다.\n\n"
            content += f"코어: {a.parts['코어'].hp}/{a.parts['코어'].max_hp}\n\n"
            content += f"[부위 내구도]\n- 코어: {a.parts['코어'].hp}/{a.parts['코어'].max_hp}\n\n"
            content += f"침식도: {a.corruption}%\n침식 강화 단계: {a.corruption_tier()}단계\n\n천사의 보고:\n{a.angel_quote()}\n"
            self.status_text.insert(tk.END, content, "statusline")
            self.status_text.config(state=tk.DISABLED)
            try:
                self.status_text.yview_moveto(status_yview[0])
            except tk.TclError:
                pass
            return

        part_lines = []
        for name, p in a.parts.items():
            part_lines.append((f"- {name}: {p.hp}/{p.max_hp}", (not p.destroyed and p.max_hp > 0 and p.hp / p.max_hp <= 0.25)))
        parts = "\n".join(line for line, _ in part_lines)
        status_desc = {
            "마비": "일반 / 행동 시 33% 확률로 행동 실패",
            "독": "일반 / 행동 처리 시 코어에 최대 내구도 5% 피해",
            "부식": "일반 / 행동 처리 시 무작위 부위에 최대 내구도 10% 피해",
            "감각차단": "일반 / 명중률 -30%",
            "근육파열": "일반 / 공격력 -20%",
            "골격계손상": "일반 / 방어력 -20%",
            "공격 실패": "특수 / 공격 명중 시 50% 확률로 피해 없음",
        }
        status_lines = [
            f"- {name}: 남은 행동 {turns} / {status_desc.get(name, '효과 미정')}"
            for name, turns in a.statuses.items()
        ] or ["- 없음"]

        eq_lines = []
        for slot in EQUIP_SLOTS:
            eq = a.equipment.get(slot)
            if eq:
                active = "정상" if a._equipment_active(eq) else "사용 불가"
                eq_lines.append(f"- {slot}: {eq.name} [{eq.attribute}] ({active})")
            else:
                eq_lines.append(f"- {slot}: 없음")

        content = f"""
[천사 상태창]

천사의 보고:
"{a.angel_quote()}"

[부위 내구도]
{parts}

침식도: {a.corruption}%
침식 강화 단계: {a.corruption_tier()}단계

[현재 상태이상]
{chr(10).join(status_lines)}

[전투 능력치]
공격력: {a.attack}
방어력: {a.defense}
회피율: {a.evasion * 100:.1f}%
명중률: {a.accuracy * 100:.1f}%
크리티컬 확률: {a.crit_rate * 100:.1f}%
크리티컬 데미지 배율: {a.crit_damage:.2f}x
상태이상 저항도: {a.status_resist * 100:.1f}%

[장비]
{chr(10).join(eq_lines)}
"""
        content_text = content.strip()
        self.status_text.insert(tk.END, content_text, "statusline")

        # 부위 내구도 25% 이하인 비파괴 부위는 빨간색으로 강조한다.
        for line, is_low in part_lines:
            if not is_low:
                continue
            start = "1.0"
            while True:
                pos = self.status_text.search(line, start, tk.END)
                if not pos:
                    break
                end = f"{pos}+{len(line)}c"
                self.status_text.tag_add("status_low_hp", pos, end)
                start = end

        self.status_text.config(state=tk.DISABLED)
        try:
            self.status_text.yview_moveto(status_yview[0])
        except tk.TclError:
            pass


    def get_known_enemy_info_text(self) -> str:
        """이번 층에서 사악한 지식으로 획득한 강적 정보를 반환한다."""
        info = self.known_enemy_info.get(self.angel.floor)
        if not info:
            return "이번 층에서 해독한 사악한 지식은 없습니다."

        lines = []
        elite = info.get("elite")
        if elite:
            lines.append(
                f"엘리트 「{elite['name']}」의 약점은 {elite['weakness_attr']} / {elite['weak_part']}입니다. 내성은 {elite['resist_attr']}입니다."
            )

        boss = info.get("boss")
        if boss:
            lines.append(
                f"보스 「{boss['name']}」의 약점은 {boss['weakness_attr']} / {boss['weak_part']}입니다. 내성은 {boss['resist_attr']}입니다."
            )

        return " ".join(lines) if lines else "이번 층에서 해독한 사악한 지식은 없습니다."


    def scattered_clue_archive(self) -> Dict[int, Tuple[str, str]]:
        """심연에 흩어진 단서 전체 문구 아카이브. key는 고유 ID 번호다."""
        return {
            1: ("죄어오는 손아귀", "죄어오는 손아귀는 모든 것을 무참히 찣어발긴다. 당신이 아무리 강인하더라도 죄어오는 손아귀 앞에서는 연약한 존재로 전락할 뿐이다. 죄어오는 손아귀를 떨쳐내려면 일반적인 공격을 해서는 안된다. 이형이 품고 있는 내성을 확인하라. 그리고 그 힘을 담은 특별한 공격으로 '깨부숴라'. 이 공격은 절대 이형이 약한 모습을 보이는 속성으로 대응해서는 안된다."),
            2: ("몸부림치는 단말마", "이형들은 모두 걷잡을 수 없는 폭력성과 음울함이 존재 깊숙한 곳에 도사리고 있다. 이형의 걷잡을 수 없이 폭주하는 폭력성 앞에 당신은 굴하지 않고 저항할 수 있는가? 저항할 수 있는 방법이 있다. 이형은 저마다 약한 모습을 보이는 속성을 가지고 있다. 그 힘을 담은 특별한 공격으로 '깨부숴라'. 정확하게 일점 집중으로 이형의 폭주를 깨트린다면, 당신은 살아남을 수 있다."),
            3: ("상처입은 짐승의 저항", "이형들은 종종 공격성을 보이지 않는 척, 온순한 척을 한다. 하지만 이는 기만이다. 이 때 이형을 공격하면, 이형은 당신의 힘을 집어 삼키고 더욱 더 강해진다. 이형이 약한 척을 할 때 주의하라. 당신은 이 때 똑같이 이형처럼 공격을 하지 않고 막아내는 모습을 보이기만 하면 된다. 그러면 이형의 행동은 무의미해질 것이다."),
            4: ("순수를 좀먹는 부패", "심연은 모든 것을 좀먹고 부패시킨다. 아무리 강한 존재라도 심연에 잠식당하면 서서히 부패하고 사그러져버린다. 부패를 떨쳐내기 위해선 성스러운 힘을 담은 공격으로 '깨부숴라'. 그리하면 심연의 부패를 깨트리고 벗어날 수 있을 것이다."),
            5: ("허무를 흩날리는 요정", "허무에 침식된 작은 요정은 적이 아니다. 죽이지 말아라. 그녀가 당신을 바라보며 웃을 때, 공격하지 말고 조용히 받아들여라. 그러면 길잡이의 편린이 심연의 장치를 향해 당신을 이끌 것이다."),
            101: ("부패하고 썩은 자들의 최후", "이 지옥같은 심연에 존재하는 모든 질병과 부패로 고통받는 자들은 죽기 직전, 자신이 지금까지 받은 고통을 다른 존재에게도 전가하려고 한다. 이들이 죽기 직전 폭주하려고 하면 다른 행동을 하지 말아라. 오직 막아내는데에만 전념해야한다."),
            102: ("침식된 정화장치", "이 심연에는 침식으로 오염되어있는 정화장치가 가끔씩 발견된다. 질병에 오염되어 죽을 것인지, 심연에 침식되어 죽을 것인지, 선택은 당신의 자유이다."),
            103: ("바스러져버린 염원", "이 심연 속에는 절망만 존재하는 것이 아니다. 고통의 비탄 속에서 벗어나고 싶어하는 사람들의 염원이 잠들어 있다. 이 염원은 당신의 여정에 도움이 될 것이다."),
            201: ("심연의 시선", "당신이 오래 이 곳에 머무를수록 심연은 당신을 바라본다. 심연을 오랫동안 헤집고 다니면 심연의 이형이 폭주하여 당신을 찾아올 것이다. 도망치거나, 죽이거나 둘 중 하나를 택하라."),
            202: ("탐식하는 심연", "이 욕망으로 가득찬 심연에 오래 머무를 수록, 심연은 당신이 가지고 있는 것들을 탐할 것이다. 당신이 모은 재물을 오랫동안 가지고 있지 않기를 바란다."),
            203: ("욕망의 검", "[욕망의 검]. 불타는 욕망으로 이루어진 이 검은 검을 휘두르는 자의 약점 속성을 담아 쳐내야한다."),
            301: ("단죄받지 못한 자의 단말마", "침묵한 죄업에 가라앉은 자들은 죽음 앞에서도 자신의 죄를 인정하지 않는다. 그들이 마지막 단말마를 내지르면, 일반적인 방어나 브레이크로는 막을 수 없다. 죄인에게는 마지막 단죄의 칼날을 박아넣어라. 단죄하는 침묵의 칼날이 그 죄를 끝낼 것이다."),
            302: ("단죄하는 침묵의 칼날", "이 심연 어딘가에는 비탄조차 내뱉지 못한 죄인들을 벌하는 칼날이 잠들어 있다. 그 칼날은 쌓인 힘만큼 천사를 강하게 만들고, 오버드라이브로 사용하면 모든 힘을 토해내 죄업을 베어낸다. 그러나 진정한 단죄의 순간에는 그 힘이 소모되지 않는다."),
            401: ("분노와 오만의 도가니", "이 심연의 이형들은 분노와 오만의 도가니에서 힘을 얻고 있다. 도가니가 끓고 있는 동안 그들의 육체는 본래보다 강하다. 하나를 부수면 폭주는 가라앉고, 두 개를 모두 부수면 오만한 괴물들은 자신의 무게에 짓눌려 약해질 것이다."),
            402: ("오만한 왕의 위세", "분노와 오만으로 가득찬 왕은 모든 것을 얕본다. 그는 적을 만나게 되면 먼저 공격을 허용해 자신의 오만함과 강함을 과시한다. 왕이 자신의 분노와 오만을 과시할 때, 공격하지 마라. 가만히 있는다면 왕의 기세는 누그러질 것이다."),
            403: ("오만한 자의 위세", "왕의 휘하, 분노와 오만의 군세는 다들 적을 만나게 되면 자신의 오만함과 분노를 내비친다. 이들의 가장 약한 부위를 공격해 기세를 꺾어버려야한다."),
            404: ("분노에 잠식당한 폭군", "폭군의 분노는 머리를 잠식한다. 폭군의 오만과 분노가 머리 위로 들끓어오를 때, 폭군의 약한 속성으로 머리를 노려 \"깨부숴라\"."),
            405: ("그 어떤 분노와 오만도 내 앞에선 버러지일뿐", "폭군의 마지막 분노와 오만은 심장에 모여 흘러넘친다. 폭군의 오만과 분노가 심장에 모여 흘러넘칠 때, 폭군의 약한 속성으로 심장이 있는 상체를 노려 \"깨부숴라\"."),
            501: ("뒤틀린 회랑", "이 회랑에서는 공간이 계속해서 뒤틀리고 침식된다. 오래 걸을수록 혼돈은 천사의 몸과 소지한 피를 흔들 것이다. 열 번의 걸음마다 무언가를 잃거나, 무언가에 오염될 수 있다."),
            502: ("문을 향해 매달린 죄인", "이 층의 문은 문이 아니다. 단죄를 원하는 죄인이 그 문에 매달려 있다. 심연 관측장치는 게이트 대신 그 죄인의 위치를 가리킬 것이다. 다른 공격은 안식을 주지 못한다. 침묵하는 단죄의 칼날로 그를 끝내라."),
            503: ("되돌아온 침묵의 칼날", "사명을 다하고 부서졌던 침묵하는 단죄의 칼날은 이 회랑에서 다시 돌아온다. 비록 힘은 비어있으나, 그 이름만으로도 단죄를 원하는 죄인에게 안식을 줄 수 있다."),
        }

    def scattered_clue_name_to_id(self) -> Dict[str, int]:
        """구버전 세이브의 이름 기반 심연의 단서 기록을 ID 기반 기록으로 변환하기 위한 매핑."""
        return {name: clue_id for clue_id, (name, _text) in self.scattered_clue_archive().items()}

    def scattered_clue_ids_for_floor(self, floor: int) -> List[int]:
        """층 구간별로 발견 가능한 심연의 단서 ID 목록."""
        if 11 <= floor <= 15:
            return [101, 102, 103]
        if 16 <= floor <= 20:
            return [201, 202, 203]
        if 21 <= floor <= 25:
            return [301, 302]
        if 26 <= floor <= 30:
            return [401, 402, 403, 404, 405]
        if 31 <= floor <= 35:
            return [501, 502, 503]
        return [1, 2, 3, 4, 5]

    def get_scattered_clue_archive_text(self) -> str:
        """지금까지 읽은 심연에 흩어진 단서 내용을 ID 순서로 정리한다."""
        archive = self.scattered_clue_archive()
        read_ids = {
            int(clue_id)
            for clue_id in getattr(self, "read_scattered_clue_ids", set())
            if int(clue_id) in archive
        }

        # 구버전 이름 기반 기록이 남아 있으면 ID 기반 기록에 병합한다.
        legacy_names = getattr(self, "read_scattered_clues", set())
        if legacy_names:
            name_to_id = self.scattered_clue_name_to_id()
            read_ids.update(name_to_id[name] for name in legacy_names if name in name_to_id)

        if not read_ids:
            return ""

        lines = []
        for clue_id in sorted(read_ids):
            name, clue = archive[clue_id]
            lines.append(f"[심연의 단서 #{clue_id:03d}] {name}\n{clue}")
        return "\n\n".join(lines)

    def memory_fragment_archive(self) -> Dict[int, str]:
        """기억의 단편 전체 문구 아카이브. key는 고유 ID 번호다."""
        return {
            1: "인류는 종말을 맞이할 때가 왔다. 이는 전부 인류가 지금까지 범해온 죄악 때문인지, 인류가 나약해 빠져서인지는 모른다. 정체를 알 수 없는 심연이 나타난 이후로, 인류가 이루어온 모든 것이 허무로 사라져간다.",
            2: "심연은 계속해서 세계의 빛을 빼앗아간다. 인류는 가만히 멸망 만을 기다리고 있을 수는 없었다. 인류는 답을 찾아야만 했다.",
            3: "인류는, 대 심연 탐사 작전을 결행한다. 하지만 심연은 인간이 견딜 수 없는 곳이다. 어떤 강한 인간도, 어떤 인간이 만든 강한 장비도 심연 속으로 들어가면 오래 견디지 못하고 침식되어 버린다. 그리고 심연 생물체인 '이형'의 일부가 되어버리는 것이다.",
            4: "인류는 결국 방법을 찾아냈다. 심연에 침식되지 않고 저항할 수 있는 희귀 적합자들이 있다. 이들을 대 심연 탐사용 인류 구원장치로 개조하고 심연으로 내려보낸다. 하지만 문제가 생겼다. 적합자들은 자신에게 소중한 존재를 느끼지 않으면 힘을 잃는다. 우리는 적합자들에게 소중한 존재들을 오퍼레이터로 만들어 이들을 통제하도록 했다.",
            5: "얼마나 많은 인류 구원장치와 오퍼레이터들이 희생되었는지 모른다. 이제 남은 천사와 오퍼레이터는 존재하지 않는다. 우리는 마지막 천사를 투입한다. 우리가 알아낸 것은 심연의 끝자락에는 인류를 구원할 수 있는 순수한 정수가 존재한다. 우리는 이를 '천사의 눈물'이라고 이름지었다. 눈물을 흘리지 못하는 자들이 눈물을 찾으러 간다니. 매우 우스울 꼴이 아닐수가 없다. 하지만 이미 우리는 우스운 꼴이라는 말 조차 과분한 존재가 되었다. 마지막 천사여, 반드시 천사의 눈물을 찾아다오.",
            6: "지금까지 인류 구원 장치 [천사] 투입 작전이 실패한 이유는 여러가지가 있다. 첫 번째는 심연이라는 장소에 대한 미지의 공포 때문이다. 인간은 알 수 없는 존재에 대해 공포심을 갖는다. 천사들은 작전을 위해 공포라는 감정을 제거한 존재들이지만, 심연에 존재하는 미지의 위험과 공포는 그마저도 부족할 정도로 위험하다.",
            7: "천사를 통제하는 오퍼레이터들은 잘못된 선택을 하는 경우가 많다. 이는 천사에 대한 사랑 때문일지도 모르겠다. 하지만 천사는 오퍼레이터와의 유대감이 존재하지 않으면 반응하지 않는다. 인류 구원장치 치고는 참으로도 어처구니 없는 시스템이다.",
            8: "심연의 밑바닥에는 과연 무엇이 쌓여 있는 것일까. 우리는 모른다. 하지만 이 세상 모든 것들의 부정적인 원념이 쌓이고 쌓여서 심연이 이루어졌다는 것은 알 수 있다. 그렇다. 이 심연을 만들어 낸 것은 인류가 지금까지 저질러온 죄악들이다.",
            9: "심연의 침식은 과연 자연의 섭리인가? 아니면 신의 분노인가? 아니면 인류가 극복해야 할 시련인가? 우리는 알 수가 없다. 인간의 '사랑'이라는 감정을 희생시켜 인류를 구제한다는 발상을 하는 생명체는 인간밖에 없다. 우리는 애초에 존재해야 하는 생명체가 맞는가?",
            10: "이름뿐인 [천사], 실상은 심연 적합자를 개조하여 만든 기계병기. 신은 과연 이런 존재를 천사라고 부르는 행위를 용서할 것인가? 우리는 알 수가 없다. 우리는 살기 위해 살아있는 인간을 도려내고, 공포를 제거하여 지옥 밑바닥에 내려보내는 행위를 반복하고 있다. 살기 위해서 이런 행위를 계속 해야 하는가?",
            11: "심연이 침식된 곳을 통해 지상에는 여러 이형 개체들이 나타나고 있다. 이 이형은 어떻게 만들어지는 존재들인지 아무도 모른다. 현재 지상에 나타다는 이형들이 이형 개체들 중 제일 약하다는 것은 확실하다. 깊은 미지의 심연 속으로 향할 수록, 우리가 상상도 하지 못할 정도로 강력한 이형들이 천사를 기다리고 있을 것이다.",
            12: "작전 중, 천사가 받는 고통은 통제실의 오퍼레이터도 그대로 받는다. 천사의 뇌와 신경계는 오퍼레이터와 동기화된다. 천사가 작전 중 파괴되어 폐기되면, 오퍼레이터의 뇌와 신경계는 그대로 타버리고 말로 할 수 없는 고통을 신경계에 직격당한다. 이 상황에서, 오퍼레이터는 미치기 직전에 격렬한 고통이 전신을 관통해 즉사당한다.",
            13: "천사는 인류에게 반항할 수 없다. 천사는 공포가 제거당하고, 인류를 해치지 못하게 심리 기저를 개조당해 오직 오퍼레이터에게만 복종하도록 설계됬다. 만일 천사가 명령을 거부한다면, 오퍼레이터와 함께 폐기한다. 우리는 오퍼레이터를 죽이는 것 만으로도 천사를 폐기할 수 있다. 오퍼레이터의 뇌를 적출하면 천사 역시 지각 능력을 잃고 심연에 침식당해 폐기당한다.",
            14: "천사를 제작하는 것은 매우 어려운 일이다. 살아있는 인간의 근골격 개수작업, 대 심연 시스템 설치, 뇌, 신경계 강화와 통제, 인류가 가진 모든 사이버네틱 기술의 초정수이다. 그리고 오퍼레이터와의 뇌, 신경계 동조. 천사는 일부 감정을 제거당한 만큼, 사고능력이 일부 저하된다. 이를 오퍼레이터의 지시로 대체한다.",
            15: "오퍼레이터는 작전 중 인류의 뜻을 반하는 행동을 저지를 수 없다. 천사는 오퍼레이터의 장난감이 아니다. 마음대로 만지고 쓸데없는 지시를 내리라고 만들어진 인형이 아니다. 우리는 천사와 오퍼레이터의 목줄을 전부 쥐고 있다. 오퍼레이터가 배신을 한다는 것은, 천사와 함께 폐기당하겠다는 의미로 간주한다.",
            16: "안녕하세요. 제가 남긴 기억을 찾아내주셨군요. 저는 47번째 오퍼레이터. 당신 이전의 오퍼레이터입니다. 이 내용을 저의 천사를 시켜 작성합니다. 부디 제가 남긴 이야기를 읽어주세요.\n당신이 지나온 곳은 질병과 부패가 아우성치고 벽에서 독과 고름이 쏟아져 나오는 지옥입니다. 저와 저의 천사는 이 곳에 당도하였지만 더 이상 나아갈 수 있을지는 미지수입니다. 솔직히 말하면 두렵습니다. 하지만 제가 두려워 하면 저의 천사는 의미없이 고통만 받을 뿐이겠죠. 우리는 인류 구원이라는 사명 아래 심연에 들어온 사람들이니까요.",
            17: "사실 말이죠. 저의 천사는 제 귀여운 동생입니다. 동생은 어렸을 적부터 몸이 약했어요. 밖에서 오래 놀지 못하는 몸이였죠. 잔병치례도 많았구요. 높으신 분들이 우리를 찾아와 동생에게 \"너는 심연 적합자다. 인류를 위해 싸워라\"라고 했을 때, 동생은 기뻐했어요. 자기도 천사가 되면 강한 몸을 가질 수 있게 되는 거냐고 말이죠. 심지어 천사의 눈물을 구해오면 다시 인간으로 되돌려주고, 강하고 튼튼한 몸을 준다고 했어요. 동생은 말이죠, 매우 기뻐했답니다.",
            18: "동생이 천사가 되었으니 오빠인 저도 오퍼레이터가 되었죠. 신경 강화 조치를 받고 오퍼레이터가 되었습니다. 다행히 동생은 매우 잘 싸웠어요. 그렇게 몸이 약하고 잔병치례를 하던 동생이 끔찍한 부패와 질병이 몸부림치는 지옥을 이겨내다니. 매우 뿌듯했습니다. 저는 천사의 눈물 탐색에 성공할 거라고 생각했습니다. 하지만 그건 저의 착각이였습니다.",
            19: "부패와 질병을 뒤집어써도 끄떡없던 나의 동생은, 이 곳에서 속수무책으로 당했습니다. 우리는 제대로 된 전투도 하지 못하고 오직 날개의 신호에만 의존하여 도망다녔습니다. 이건 제 동생이 약해서일까요? 아니면 제 지시가 잘못되어서일까요? 심연은 왜 깊숙하게 내려갈 수록 알 수 없는 것들이 나타나는 거죠? \n정말로 내 지시가 잘못된 걸까요? 동생은 어차피 고통과 공포를 거의 느끼지 않으니, 부서지는 한이 있더라도 싸웠어야 했던 걸까요? 하지만 나는 오빠라고. 내 동생의 팔다리가 찣어지고 머리가 찣어져 뇌수가 흐르는데 싸우게 놔둘 순 없단 말이다. 이 애는 내 지시 때문에 다쳐야 하는 애가 아니야.",
            20: "당신들은 지금까지 어떻게 싸워왔죠? 우리보다 강한 건가요? 아니면 우리보다 운이 좋은건가요? 아니야, 너는 강하면 안돼. 너는 운이 좋아서는 안돼. 그렇지 않으면 이렇게 되어버린 우리는 뭐라고 해야하는 거야? \n저 멀리서 이형이 다가온다..... 도... 도주.... ㅎ-------------",
            21: "아, 우리는 천사의 눈물이 무엇인지에 대해 드디어 알아냈다.\n어째서 우리가 이걸 찾아야 구원 받는지, 세계가 구원받는지. \n어처구니가 없다. 높으신 분들은 이 사실을 왜 감추고 있었는지 이제야 알았다.\n이건 우리 인류 역사의 근간을 흔들만큼 위험한 사실이다. 진실을 알고 싶다면, 계속해서 우리가 남긴 단서를 쫓아와라.",
            22: "우선 이 심연의 정체에 대해 먼저 말해야한다.\n심연은 그냥 생긴 곳이 아니다. 원래 인간은 선악이 공존하는 생물이다. 선과 악, 빛과 어둠이 균형을 이룰 때 인간이 태어나는 것이고, 인간성이 생기는 것이다. 하지만 인간의 죄악과 어둠은 시간이 지날수록 비대해져갔다. 선악의 균형을 위해, 인간이 만들어낸 죄악들은 인간에게서 덜어져나가 세계의 근원에 쌓여만 갔다. 원래 세계는 자정작용이 있다. 하지만, 인간의 죄악과 악의는 세계의 자정작용을 무색하게 만들 정도로 악랄했다. 이런 악의를 가지고 만들어  수 있는 생명은 인간밖에 없겠지.",
            23: "인간의 죄악과 악의가 세계의 근원 위로 계속 쌓여지자, 세계의 근원은 더 이상 인류의 죄악이 넘치는 것을 용납하지 않기로 한다. 세계는 자정작용을 시작했다. 여태껏 인간이 내뿜어낸 죄악과 악의가 근원으로부터 역류한다. 역류한 죄악과 악의는 심연이 되어 인간을 집어삼키고 이형으로 변질시킨다. 이 모든 것은 인간의 업이다.",
            24: "심연적합자란 결국, 심연에 집어삼켜져도 이형으로 변질되지 않는 강인한 마음과 선한 정신을 가진 자들이다. 인간은 이런 존재들을, 다시 자신들의 존속을 위해 추악한 개조를 행하여 죄악으로 가득한 심연으로 내려보내고 있다. \"천사\"라는 이름을 붙여 이런 행위를 하는 것은 과연 올바른 행동인가? 아아, 일부 선한 자들에게 구원을 받고 싶어 탄식을 내뱉는 것인가?",
            25: "천사의 눈물. 그것은 심연 깊숙한 곳에 감춰진, 현재 인간을 거부하는 세계의 근원의 최중심부이다. 원래라면 무엇보다 밝고 환하며 맑은 빛을 내뿜으며 만물을 감싸고 돌보는 존재. 그 존재는 지금 인류를 거부했다. 이 심연의 깊은 곳으로 갈 수록 이형들이 흉포해지고 강력해지는 이유는 딱 하나. 천사의 눈물이 우리를 거부하고 있기 때문이다. 우리는, 우리를 거부하는 존재를 과연 찾아낼 수 있을까? 그리고 찾아내서 어떻게 할 생각인가? 용서라도 빌 셈인가?\n아니지. 인류가 용서를 빌어서 해결할 것이라고는 생각되지 않는다. 그저 내 생각이 틀렸기만을 바랄 뿐이다.",
            26: "극비자료 - [천사의 눈물] 통제 계획\n다음 자료는 공개되어서는 안 된다.\n우리가 천사를 심연으로 투입하는 이유는 \"세계의 구원을 위해서\" 이다.\n그러기 위해선 심연을 내뿜어내는 세계의 근원에 닿아야 한다.\n우리는 심연이 거부하지 않는 심연 적합자들을 선별해 인류구제장치 [천사]로 만들었다.\n이들은 세계의 근원이 거부하지 않는 자들. 즉 세계의 근원에 닿을 수 있다.",
            27: "극비자료 - [천사의 눈물] 통제 계획\n다음 자료는 공개되어서는 안 된다.\n세계의 근원에 닿게 되면, 우리는 천사를 통해 세계의 근원을 제압한다.\n천사의 코어는 세계의 근원을 장악하는 장치이다. 천사와 세계의 근원이 조우할 경우, 천사의 코어에 내장된 특수 프로토콜을 기동하여 세계의 근원을 손에 넣는다. \n세계의 근원을 손에 넣으면 심연을 없애는 것은 물론이고, 인간은 신을 뛰어 넘을 수 있다.\n모든 만물의 이치를 다루는 힘을 손에 넣게 되는 것이다.",
            28: "극비자료 - [천사의 눈물] 통제 계획\n다음 자료는 공개되어서는 안 된다.\n천사의 코어의 특수 프로토콜이 기동되면 세계의 근원과 천사는 동화된다. 그리고 천사는 천사의 눈물 그 자체가 되는 것이다. 우리는 이후 오퍼레이터의 뇌와 신경을 적출해 생체 컴퓨터로 개조한다. 이후 오퍼레이터를 통해 천사의 코어에 지시를 내리고, 세계의 근원이 되는 시스템을 손에 넣는다.\n성공 확률은 얼마나 될까? 아니, 이게 성공하지 못하면 우리 인류는 멸망한다. 이건 세계의 자정작용과 인간 사이의 서로의 존속을 건 대결이다.",
            29: "극비자료 - [천사의 눈물] 통제 계획\n다음 자료는 공개되어서는 안 된다.\n천사는 제물이다. 세계의 근원에 바치는 제물. 이 제물이 얼마나 자기 역할을 잘 해줄지는 미지수이다. 하지만 우리는 제물을 바치지 않으면 멸망한다. 세계는 이미 인류를 악으로 규정하고 있다. 인류가 멸망하면, 심연을 오랜 시간 정화하고 인류를 대체할 새로운 지성체를 만들어내겠지. \n우리가 그렇게 가만히 앉아서 멸망 당해 줄 것이라고 생각하나? 인류의 끝을 알 수 없는 악의를 다시 한번 가르쳐주겠다.",
            30: "극비자료 - [천사의 눈물] 통제 계획\n다음 자료는 공개되어서는 안 된다.\n사실 우리는 희열을 느끼고 있다. 심연이 나타나기 전에는 세계의 근원이라는 개념 자체를 우리는 모르고 있었다. 우리는 우리 앞에 신을 불러낸 것이다. 그리고 그 신은 우리와 싸우길 원하고 있다. 우리 인류는 인정받은 것이다. 진정한 적이라고.\n천사라고 이름 붙인 물건을 통해 신을 지배할 수 있게 된다면, 우리 인류의 승리이다.",
        }

    def get_memory_fragment_archive_text(self) -> str:
        """지금까지 읽은 기억의 단편 내용을 ID 순서로 정리한다."""
        archive = self.memory_fragment_archive()
        read_ids = {
            int(fragment_id)
            for fragment_id in getattr(self, "read_memory_fragment_ids", set())
            if int(fragment_id) in archive
        }
        if not read_ids:
            return ""

        lines = []
        for fragment_id in sorted(read_ids):
            lines.append(f"[기억의 단편 #{fragment_id:03d}]\n{archive[fragment_id]}")
        return "\n\n".join(lines)

    def show_scattered_clue_archive_menu(self) -> None:
        """관리 명령: 지금까지 수집한 심연의 단서를 출력한다."""
        self.start_log_turn()
        if self.game_finished:
            return

        self.log("")
        self.log("[심연의 단서]", "system")
        archive_text = self.get_scattered_clue_archive_text()
        if not archive_text:
            self.log("천사 : 현재 보유중인 [심연의 단서]가 없습니다.", "angel")
        else:
            for block in archive_text.split("\n\n"):
                for line in block.split("\n"):
                    self.log(line, "system")
                self.log("")
        self.update_status()

    def show_memory_fragment_archive_menu(self) -> None:
        """관리 명령: 지금까지 수집한 기억의 단편을 출력한다."""
        self.start_log_turn()
        if self.game_finished:
            return

        self.log("")
        self.log("[기억의 단편]", "system")
        archive_text = self.get_memory_fragment_archive_text()
        if not archive_text:
            self.log("천사 : 현재 보유중인 [기억의 단편]이 없습니다.", "angel")
        else:
            for block in archive_text.split("\n\n"):
                for line in block.split("\n"):
                    self.log(line, "system")
                self.log("")
        self.update_status()


    def insert_angel_talk_image(self) -> None:
        """천사와의 대화 시작 시 로그창에 대화용 일러스트를 먼저 출력한다."""
        if not hasattr(self, "log_text"):
            return

        try:
            left_arm_destroyed = self.angel.parts["왼팔"].destroyed
            right_arm_destroyed = self.angel.parts["오른팔"].destroyed
            head = self.angel.parts["머리"]

            # 부위파괴 대화 이미지는 머리 내구도 50% 이하 이미지보다 우선한다.
            # 조건에 맞는 이미지 1장만 선택한다.
            if left_arm_destroyed and right_arm_destroyed:
                filename = "arm_destroy1.png"
            elif left_arm_destroyed:
                filename = "arm_destroy2.png"
            elif right_arm_destroyed:
                filename = "arm_destroy3.png"
            else:
                filename = "angel_talk2.png" if head.max_hp > 0 and head.hp / head.max_hp <= 0.50 else "angel_talk1.png"
        except Exception:
            filename = "angel_talk1.png"

        path = Path(__file__).resolve().parents[1] / "assets" / filename
        if not path.exists():
            self.log(f"[대화 이미지 없음] {filename}", "warning")
            return

        if not hasattr(self, "_talk_image_refs"):
            self._talk_image_refs = []

        try:
            image = tk.PhotoImage(file=str(path))
        except tk.TclError as exc:
            # 이미지 로딩 실패가 천사와의 대화 기능 자체를 막지 않도록 방어한다.
            self.log(f"[대화 이미지 로딩 실패] {filename}: {exc}", "warning")
            return

        self._talk_image_refs.append(image)

        self.log_text.config(state=tk.NORMAL)
        self.log_text.tag_configure("image_center", justify=tk.CENTER)
        self.log_text.insert(tk.END, "\n")
        image_line_start = self.log_text.index("end-1c linestart")
        image_index = self.log_text.index(tk.END)
        self.log_text.image_create(tk.END, image=image)
        self.log_text.insert(tk.END, "\n")
        image_line_end = self.log_text.index(f"{image_index} lineend")
        self.log_text.tag_add("image_center", image_line_start, image_line_end)
        self.log_text.see(image_line_start)
        self.log_text.config(state=tk.DISABLED)


    def talk_with_angel(self) -> None:
        self.start_log_turn()
        """천사가 자신의 상태, 현 상황에 대한 조언, 현재 원하는 것을 보고한다."""
        if self.game_finished:
            return

        self.insert_angel_talk_image()

        self.log("")
        self.log("[천사와의 대화]")
        self.log("오퍼레이터가 천사에게 현재 상태 보고를 요청했습니다.")
        self.log("천사는 잠시 침묵한 뒤, 통증 신호와 임무 정보를 정리합니다.")
        self.log("")

        if 36 <= self.angel.floor <= 38:
            self.log('천사: "드디어 천사의 눈물이 있는 곳으로 도착했습니다. 작전은 성공한 것으로 보입니다."')
            self.update_status()
            return

        state = self.get_angel_detailed_state()
        advice = self.get_angel_advice()
        desire = self.get_angel_desire()

        self.log(f"천사: \"{self.angel.angel_quote()}\"")
        self.log("")
        self.log("천사: \"상태를 보고하겠습니다.\"")
        self.log(f"천사: \"{state}\"")
        self.log("")
        self.log("천사: \"현 상황에 대한 제안입니다.\"")
        self.log(f"천사: \"{advice}\"")
        self.log("")
        self.log("천사: \"사악한 지식 기록을 확인합니다.\"")
        self.log(f"천사: \"{self.get_known_enemy_info_text()}\"")
        self.log("")
        self.log("천사: \"현재 제가 원하는 것은 다음과 같습니다.\"")
        self.log(f"천사: \"{desire}\"")

        # 대화는 정보 확인 행동이므로 독/부식 피해를 발생시키지 않는다.
        self.update_status()


    def get_angel_detailed_state(self) -> str:
        a = self.angel

        if a.parts["코어"].destroyed:
            return "코어가 정지했습니다. 보고를 지속할 수 없습니다."

        critical_parts = [name for name, part in a.parts.items() if not part.destroyed and part.hp_ratio <= 0.25]
        destroyed_parts = [name for name, part in a.parts.items() if part.destroyed and name != "코어"]

        status_bits = []
        if a.statuses:
            status_bits.append("현재 상태이상은 " + ", ".join(a.statuses.keys()) + "입니다.")
        else:
            status_bits.append("상태이상은 감지되지 않습니다.")

        if destroyed_parts:
            status_bits.append("상실된 부위는 " + ", ".join(destroyed_parts) + "입니다. 없는 부위에서도 통증 신호가 남아 있습니다.")

        if critical_parts:
            status_bits.append("위험한 부위는 " + ", ".join(critical_parts) + "입니다. 통증이 큽니다. 하지만 공포 반응은 없습니다.")
        else:
            status_bits.append("치명적인 부위 손상은 아직 없습니다. 통증은 관리 가능한 범위입니다.")

        if a.corruption >= 80:
            status_bits.append(f"침식도는 {a.corruption}%입니다. 현재 침식 강화 단계는 {a.corruption_tier()}단계입니다. 제 안쪽에서 심연의 방향이 선명하게 들립니다.")
        elif a.corruption >= 50:
            status_bits.append(f"침식도는 {a.corruption}%입니다. 현재 침식 강화 단계는 {a.corruption_tier()}단계입니다. 제 몸 일부가 명령보다 먼저 반응하려 합니다.")
        else:
            status_bits.append(f"침식도는 {a.corruption}%입니다. 현재 침식 강화 단계는 {a.corruption_tier()}단계입니다. 아직 오퍼레이터 명령을 우선합니다.")

        if a.parts["날개"].destroyed:
            status_bits.append("날개가 없습니다. 방향을 찾는 감각이 비어 있습니다.")
        elif a.parts["날개"].hp_ratio <= 0.25:
            status_bits.append("날개 손상이 큽니다. 날개깃이 계속 떨리고, 아픕니다.")
        elif a.parts["날개"].hp_ratio <= 0.70:
            status_bits.append("날개가 불안정합니다. 방향 감각에 약간의 오차가 있습니다.")

        return " ".join(status_bits)


    def get_angel_advice(self) -> str:
        a = self.angel

        if "독" in a.statuses and a.parts["코어"].hp_ratio <= 0.50:
            return "코어가 독으로 손상되고 있습니다. 해독제를 우선 사용하는 것이 좋습니다. 코어가 멈추면 저는 더 내려갈 수 없습니다."

        if "부식" in a.statuses:
            if any(a.parts[p].hp_ratio <= 0.25 and not a.parts[p].destroyed for p in ["왼팔", "오른팔", "왼쪽다리", "오른쪽다리", "날개"]):
                return "부식이 깊습니다. 억제제가 없다면, 손상 부위를 잘라내는 명령도 고려해야 합니다. 아프겠지만 확산은 멈출 수 있습니다."
            return "부식이 진행 중입니다. 부식 억제제를 사용하거나, 중요한 부위를 먼저 수복하는 것이 좋습니다."

        if "마비" in a.statuses:
            return "마비 때문에 명령 수행이 불안정합니다. 엘리트나 보스와 교전 중이라면 신경 재점화제를 사용하는 것이 좋습니다."

        if a.parts["머리"].hp_ratio <= 0.25 and not a.parts["머리"].destroyed:
            return "머리 손상이 큽니다. 상태창과 적 분석이 불안정해질 수 있습니다. 머리 수복을 권장합니다."

        if a.parts["날개"].destroyed:
            return "날개가 없어 방향 지시가 불안정합니다. 현재 상태에서는 계단이나 안전한 길을 찾기 어렵습니다."
        if a.parts["날개"].hp_ratio <= 0.30:
            return "날개가 위험을 제대로 가리키지 못할 수 있습니다. 함정이 의심되는 방향은 피하는 것이 좋습니다."

        if (a.parts["왼쪽다리"].destroyed or a.parts["오른쪽다리"].destroyed) and not a.ignores_leg_demerit():
            return "다리 손상으로 도주가 불안정합니다. 강적과의 교전은 피해야 합니다."
        if (a.parts["왼쪽다리"].destroyed and a.parts["오른쪽다리"].destroyed) and a.ignores_leg_demerit():
            return "양다리가 파괴되었지만, 모든 것을 품는 어미새의 의지가 날개를 통해 이동을 대신하고 있습니다."

        if a.parts["왼팔"].destroyed and a.parts["오른팔"].destroyed:
            return "양팔이 파괴되어 공격 효율이 크게 낮습니다. 수복하지 않으면 전투 지속이 어렵습니다."

        if a.corruption >= 85:
            return "침식도가 너무 높습니다. 더 강해질 수는 있지만, 오퍼레이터의 명령을 잃을 위험이 있습니다."
        if a.corruption >= 60:
            return "침식 강화 자원은 효과적이지만 지금은 위험합니다. 가능하다면 일반 수복 자원을 우선하십시오."

        # 주변 상황 조언
        x, y = self.dungeon.player_pos
        nearby_traps = []
        nearby_strong = []
        nearby_resources = []
        for d, (dx, dy) in DIRECTIONS.items():
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.dungeon.size and 0 <= ny < self.dungeon.size:
                tile = self.dungeon.grid[ny][nx]
                if tile.kind == "trap":
                    nearby_traps.append(d)
                elif tile.kind in ("elite", "boss"):
                    nearby_strong.append(d)
                elif tile.kind in ("resource", "enhance", "corrupt_enhance", "knowledge"):
                    nearby_resources.append(d)

        wing_intact = not a.parts["날개"].destroyed
        if nearby_strong and wing_intact and a.has_relic_effect("relic_fairy_eye"):
            return "겁 많은 요정의 눈동자가 떨립니다. " + ", ".join(nearby_strong) + " 방향에 상위 이형체 또는 심연 핵심체 반응이 있습니다."
        if nearby_traps and wing_intact and a.has_relic_effect("relic_fairy_feather"):
            return "겁 많은 요정의 깃털이 떨립니다. " + ", ".join(nearby_traps) + " 방향에는 함정 반응이 있습니다."
        if nearby_traps or nearby_strong:
            return "날개가 위험을 감지했습니다. 근처에 위험요소가 있지만, 정체는 확실하지 않습니다."
        if nearby_resources:
            return "근처에 회수 가능한 반응이 있습니다. " + ", ".join(nearby_resources) + " 방향 탐색을 제안합니다."

        return "현재는 큰 위험 신호가 없습니다. 그러나 이 공간은 안정적이지 않습니다. 한 방향씩 확인하며 내려가는 것이 좋습니다."


    def get_angel_desire(self) -> str:
        a = self.angel
        tier = a.corruption_tier()

        # 침식도가 높아질수록 생존/작전보다 피, 살육, 파괴 욕구가 우선된다.
        if tier >= 9:
            return random.choice([
                "더 내려가고 싶습니다. 그리고 길을 막는 모든 것을 찢고 싶습니다. 피가 길을 알려줄 겁니다.",
                "천사의 눈물보다 먼저, 심연의 안쪽을 더럽히는 것들을 전부 죽이고 싶습니다.",
                "저는 이제 조용한 귀환보다, 부수고 가라앉히는 쪽이 더 선명합니다. 더 죽이게 해주세요.",
                "살아 있는 이형이 남아 있는 것이 거슬립니다. 전부 허무 속으로 밀어 넣고 싶습니다.",
            ])

        if tier >= 8:
            return random.choice([
                "강한 이형을 더 만나고 싶습니다. 그 안쪽이 어떻게 부서지는지 보고 싶습니다.",
                "피가 튀면 제 안쪽이 조용해집니다. 더 많은 피가 필요합니다.",
                "수복보다 전투가 먼저 떠오릅니다. 망가져도 괜찮으니 더 깊게 찢고 싶습니다.",
                "오퍼레이터, 제가 조금 더 잔혹하게 굴어도 됩니까? 그러면 더 잘할 수 있을 것 같습니다.",
            ])

        if tier >= 7:
            return random.choice([
                "이형을 짓밟고 싶습니다. 발밑에서 부서지는 감각이 아직 남아 있습니다.",
                "제 안쪽이 뜨겁습니다. 더 죽이면 조용해질 것 같습니다.",
                "천사의 눈물에 도달하고 싶습니다. 하지만 그 전에, 저를 막는 것들을 더 찢고 싶습니다.",
                "부서진 살점과 피 냄새가 자꾸 생각납니다. 이상하지만... 싫지 않습니다.",
            ])

        if tier >= 6:
            return random.choice([
                "전투가 끝났는데도 손이 떨립니다. 더 부수고 싶다는 신호가 남아 있습니다.",
                "심연을 내려가고 싶습니다. 그리고 길을 막는 이형들을 확실하게 제거하고 싶습니다.",
                "제 안쪽의 검은 부분이 전투를 원합니다. 아직 명령은 듣고 있습니다.",
                "피를 보면 안정됩니다. 이 현상은 비정상입니다. 하지만 유용합니다.",
            ])

        if tier >= 5:
            return random.choice([
                "이형을 전부 죽이고 싶습니다. 짓밟고 싶어요.",
                "제 안쪽의 검은 부분을 조용하게 만들고 싶습니다. 하지만 그것은 살육을 원합니다.",
                "천사인 제가 이형을 죽이는 것은 당연한 이치입니다. 계속 싸우고 싶습니다.",
                "피와 살점이 흩날릴 때 신체가 달아오릅니다. 이 반응을 멈추기 어렵습니다.",
            ])

        if tier >= 4:
            return random.choice([
                "제 안쪽의 검은 부분을 조용하게 만들고 싶습니다. 하지만 그것은 저를 강하게 만듭니다.",
                "전투 반응이 쉽게 가라앉지 않습니다. 다음 이형을 보면 더 빠르게 움직일 것 같습니다.",
                "명령을 기다리고 있습니다. 다만, 부수는 명령이라면 더 잘 수행할 수 있을 것 같습니다.",
            ])

        if tier >= 3:
            return random.choice([
                "천사의 눈물에 도달하고 싶습니다. 다만, 적을 부수는 일이 조금 선명하게 느껴집니다.",
                "심연의 소리가 들립니다. 아직은 오퍼레이터의 명령을 우선하고 싶습니다.",
                "더 내려가고 싶습니다. 제 안쪽의 반응이 조금 소란스럽습니다.",
            ])

        # 낮은 침식도에서는 기존 생존/임무/수복 욕구가 우선된다.
        if "부식" in a.statuses:
            return "부식된 부분이 아픕니다. 가능하다면 녹을 멈추고 싶습니다."
        if "독" in a.statuses:
            return "코어 안쪽이 뜨겁습니다. 차갑게 만들고 싶습니다."
        if "마비" in a.statuses:
            return "몸이 말을 듣지 않습니다. 다시 움직이고 싶습니다."

        if a.parts["날개"].destroyed:
            return "날개를 찾고 싶습니다. 아니면... 돌아갈 방향을 다시 알고 싶습니다."
        if a.parts["날개"].hp_ratio <= 0.25:
            return "날개를 수복하고 싶습니다. 전투에는 필요 없지만, 신경 쓰입니다."

        damaged = [name for name, part in a.parts.items() if not part.destroyed and part.max_hp > 0 and part.hp / part.max_hp <= 0.25]
        if damaged:
            part = damaged[0]
            return f"{part} 부위가 계속 아픕니다. 수복받고 싶습니다. 그래도 명령이 우선입니다."

        if not a.items:
            return "수복 자원이나 강화 자원을 확보하고 싶습니다. 지금 저는 오래 버티기 어렵습니다."

        return "천사의 눈물에 도달하고 싶습니다. 그리고 가능하다면, 온전한 몸으로 돌아가고 싶습니다."


    def select_item_by_kind(self, kinds: List[str]) -> Optional[Item]:
        """
        아이템 선택 팝업.
        기존 번호 입력 방식 대신 버튼 선택 방식으로 처리한다.
        """
        candidates = [item for item in self.angel.items.values() if item.kind in kinds]
        if not candidates:
            self.show_info_top("아이템 없음", "사용 가능한 아이템이 없습니다.")
            return None

        win = tk.Toplevel(self.root)
        win.title("아이템 선택")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(True, True)

        selected: Dict[str, Optional[Item]] = {"item": None}

        tk.Label(
            win,
            text="사용할 아이템을 선택하세요.",
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=8,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        for item in candidates:
            label = f"{item.name} x{item.count}\n{item.description}"

            def choose(target=item) -> None:
                selected["item"] = target
                win.destroy()

            btn = tk.Button(
                container,
                text=label,
                anchor="w",
                justify=tk.LEFT,
                wraplength=560,
                command=choose,
                padx=8,
                pady=6,
            )
            btn.pack(fill=tk.X, pady=3)

        bottom = tk.Frame(win)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(bottom, text="돌아가기", width=12, command=win.destroy).pack(side=tk.RIGHT)

        self.center_window(win)
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["item"]

    def select_item_for_sale(self, candidates: List[Item], price_func) -> Optional[Item]:
        """
        천사의 요람 판매용 아이템 선택 팝업.
        버튼 선택 방식으로 판매 대상을 고른다.
        """
        if not candidates:
            self.show_info_top("판매 불가", "판매 가능한 아이템이나 잔재가 없습니다.")
            return None

        win = tk.Toplevel(self.root)
        win.title("판매할 항목 선택")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(True, True)

        selected: Dict[str, Optional[Item]] = {"item": None}

        tk.Label(
            win,
            text="판매할 아이템 또는 성자의 잔재를 선택하세요.",
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=8,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        for item in candidates:
            price = price_func(item)
            label = f"{item.name} x{item.count} / 판매가: 이형의 피 {price}\n{item.description}"

            def choose(target=item) -> None:
                selected["item"] = target
                win.destroy()

            btn = tk.Button(
                container,
                text=label,
                anchor="w",
                justify=tk.LEFT,
                wraplength=620,
                command=choose,
                padx=8,
                pady=6,
            )
            btn.pack(fill=tk.X, pady=3)

        bottom = tk.Frame(win)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(bottom, text="취소", width=12, command=win.destroy).pack(side=tk.RIGHT)

        self.center_window(win)
        win.after_idle(lambda: self.center_window(win))
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["item"]


    def select_part(self, allowed: Optional[List[str]] = None) -> Optional[str]:
        """
        부위 선택 팝업.
        기존 번호 입력 방식 대신 버튼 선택 방식으로 처리한다.
        """
        parts = allowed if allowed else BODY_PART_NAMES
        if not parts:
            self.show_info_top("부위 없음", "선택 가능한 부위가 없습니다.")
            return None

        win = tk.Toplevel(self.root)
        win.title("부위 선택")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(False, False)

        selected: Dict[str, Optional[str]] = {"part": None}

        tk.Label(
            win,
            text="대상 부위를 선택하세요.",
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=8,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        for name in parts:
            part = self.angel.parts[name]
            status = "파괴됨" if part.destroyed else f"{part.hp}/{part.max_hp}"
            label = f"{name} ({status})"

            def choose(target=name) -> None:
                selected["part"] = target
                win.destroy()

            btn = tk.Button(
                container,
                text=label,
                width=28,
                anchor="w",
                justify=tk.LEFT,
                command=choose,
                padx=8,
                pady=5,
            )
            btn.pack(fill=tk.X, pady=2)

        bottom = tk.Frame(win)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(bottom, text="취소", width=12, command=win.destroy).pack(side=tk.RIGHT)

        self.center_window(win)
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["part"]


    def select_relic_purchase_candidate(self, title: str, message: str, candidates: List[Item]) -> Optional[Item]:
        """잔재 구매/선택용 공용 버튼 팝업."""
        if not candidates:
            return None

        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(True, True)
        win.protocol("WM_DELETE_WINDOW", lambda: self.close_toplevel_safely(win))

        selected: Dict[str, Optional[Item]] = {"item": None}

        tk.Label(
            win,
            text=message,
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=10,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        for item in candidates:
            label = f"{item.name}\n{item.description}"

            def choose(target=item) -> None:
                selected["item"] = target
                self.close_toplevel_safely(win)

            btn = tk.Button(
                container,
                text=label,
                anchor="w",
                justify=tk.LEFT,
                wraplength=620,
                command=choose,
                padx=8,
                pady=8,
            )
            btn.pack(fill=tk.X, pady=4)

        bottom = tk.Frame(win)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(bottom, text="돌아가기", width=12, command=lambda: self.close_toplevel_safely(win)).pack(side=tk.RIGHT)

        self.center_window(win)
        win.after_idle(lambda: self.center_window(win))
        win.deiconify()
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["item"]


    def select_boss_relic_reward(self, candidates: List[Item]) -> Optional[Item]:
        """
        5층 단위 보스 보상 선택창.
        1등급 잔재 1개, 2등급 잔재 2개 중 하나를 버튼으로 선택한다.
        """
        if not candidates:
            return None

        win = tk.Toplevel(self.root)
        win.title("성자의 잔재 선택")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(True, True)

        selected: Dict[str, Optional[Item]] = {"item": None}

        tk.Label(
            win,
            text="심연 핵심체가 무너지며 성자의 잔재들이 모습을 드러냈습니다.\n하나의 잔재를 선택하십시오.",
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=10,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        for item in candidates:
            label = f"{item.name}\n{item.description}"

            def choose(target=item) -> None:
                selected["item"] = target
                win.destroy()

            btn = tk.Button(
                container,
                text=label,
                anchor="w",
                justify=tk.LEFT,
                wraplength=620,
                command=choose,
                padx=8,
                pady=8,
            )
            btn.pack(fill=tk.X, pady=4)

        self.center_window(win)
        win.after_idle(lambda: self.center_window(win))
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["item"]


    def select_direction(self) -> Optional[str]:
        """방향 선택 팝업."""
        win = tk.Toplevel(self.root)
        win.title("방향 선택")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(False, False)

        selected: Dict[str, Optional[str]] = {"direction": None}

        tk.Label(
            win,
            text="방향을 선택하세요.",
            anchor="w",
            justify=tk.LEFT,
            padx=12,
            pady=8,
        ).pack(fill=tk.X)

        container = tk.Frame(win)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        layout = [
            ("북쪽", 0, 1),
            ("서쪽", 1, 0),
            ("동쪽", 1, 2),
            ("남쪽", 2, 1),
        ]

        def choose(direction: str) -> None:
            selected["direction"] = direction
            win.destroy()

        for direction, row, col in layout:
            tk.Button(container, text=direction, width=10, command=lambda d=direction: choose(d)).grid(row=row, column=col, padx=4, pady=4)

        tk.Button(container, text="취소", width=10, command=win.destroy).grid(row=3, column=1, padx=4, pady=(8, 0))

        self.center_window(win)
        win.after_idle(lambda: self.center_window(win))
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return selected["direction"]


    def enemy_rank_label(self, rank: str) -> str:
        """적 등급의 표시용 호칭."""
        if rank == "elite":
            return "상위 이형체"
        if rank == "boss":
            return "심연 핵심체"
        if rank == "gate_sinner":
            return "문을 향해 매달린 죄인"
        if rank == "mob":
            return "이형체"
        return rank


    def refresh_focus_panel(self) -> None:
        """메인 화면 우측 하단의 집중전투 패널을 갱신한다. 저해상도 4:3 화면 대응형 압축 레이아웃."""
        if self.focus_frame is None:
            return

        prev_attr = self.combat_attr_var.get() if self.combat_attr_var is not None else "무속성"
        prev_part = self.combat_part_var.get() if self.combat_part_var is not None else "머리"
        prev_action = self.combat_action_var.get() if getattr(self, "combat_action_var", None) is not None else "공격"
        prev_bomb = self.combat_bomb_var.get() if self.combat_bomb_var is not None else None

        for widget in self.focus_frame.winfo_children():
            widget.destroy()

        for col in range(4):
            self.focus_frame.grid_columnconfigure(col, weight=1)

        enemy = self.current_enemy
        if enemy is None:
            tk.Label(
                self.focus_frame,
                text="진행 중인 집중전투 없음",
                anchor="w",
                wraplength=360,
            ).grid(row=0, column=0, columnspan=4, sticky="ew", padx=4, pady=2)
            self.update_control_states()
            return

        tk.Label(
            self.focus_frame,
            text=f"{enemy.name} [{self.enemy_rank_label(enemy.rank)}]",
            anchor="w",
            justify=tk.LEFT,
            wraplength=390,
        ).grid(row=0, column=0, columnspan=4, sticky="ew", padx=4, pady=(2, 4))

        if prev_attr not in ATTRIBUTES:
            prev_attr = "무속성"
        if prev_part not in WEAK_PARTS:
            prev_part = "머리"

        self.combat_attr_var = tk.StringVar(value=prev_attr)
        self.combat_part_var = tk.StringVar(value=prev_part)

        tk.Label(self.focus_frame, text="속성", width=5, anchor="e").grid(row=1, column=0, padx=2, pady=2, sticky="e")
        tk.OptionMenu(self.focus_frame, self.combat_attr_var, *ATTRIBUTES).grid(row=1, column=1, padx=2, pady=2, sticky="ew")

        tk.Label(self.focus_frame, text="부위", width=5, anchor="e").grid(row=1, column=2, padx=2, pady=2, sticky="e")
        tk.OptionMenu(self.focus_frame, self.combat_part_var, *WEAK_PARTS).grid(row=1, column=3, padx=2, pady=2, sticky="ew")

        focus_actions = ["공격", "브레이크", "방어"]
        if prev_action not in focus_actions:
            prev_action = "공격"
        self.combat_action_var = tk.StringVar(value=prev_action)

        tk.Label(self.focus_frame, text="행동", width=5, anchor="e").grid(row=2, column=0, padx=2, pady=2, sticky="e")
        tk.OptionMenu(self.focus_frame, self.combat_action_var, *focus_actions).grid(row=2, column=1, padx=2, pady=2, sticky="ew")
        tk.Button(self.focus_frame, text="지시 실행", width=9, command=self.focus_action_command).grid(row=2, column=2, columnspan=2, padx=2, pady=2, sticky="ew")

        tk.Button(self.focus_frame, text="도주", width=8, command=self.focus_escape_command).grid(row=3, column=0, columnspan=2, padx=2, pady=2, sticky="ew")
        tk.Button(self.focus_frame, text="굴복", width=8, command=self.focus_surrender_command).grid(row=3, column=2, columnspan=2, padx=2, pady=2, sticky="ew")

        overdrives = [item for item in self.angel.items.values() if item.kind == "overdrive"]
        unique_overdrives = []
        if self.angel.has_relic_effect("relic_all_evil"):
            unique_overdrives.append("이 세상의 모든 악의")
        if self.angel.has_relic_effect("relic_silent_judgement_blade"):
            unique_overdrives.append("단죄하는 침묵의 칼날")
        if self.angel.has_relic_effect("relic_causality_spiral_thorn"):
            unique_overdrives.append("인과율을 고정시키는 나선의 가시")

        bomb_names = [item.name for item in overdrives] + unique_overdrives
        if bomb_names:
            if prev_bomb not in bomb_names:
                prev_bomb = bomb_names[0]
            self.combat_bomb_var = tk.StringVar(value=prev_bomb)
            tk.OptionMenu(self.focus_frame, self.combat_bomb_var, *bomb_names).grid(row=4, column=0, columnspan=3, padx=2, pady=2, sticky="ew")
            tk.Button(self.focus_frame, text="오버드라이브", width=10, command=self.focus_bomb_command).grid(row=4, column=3, padx=2, pady=2, sticky="ew")
        else:
            self.combat_bomb_var = None
            tk.Label(self.focus_frame, text="오버드라이브 없음", anchor="w").grid(row=4, column=0, columnspan=4, sticky="w", padx=4, pady=2)

        self.update_control_states()

