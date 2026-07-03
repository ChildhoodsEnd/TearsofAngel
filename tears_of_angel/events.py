"""
이벤트 처리 모듈. 함정, 악의 살덩이, 심연의 증오, 요람, 사악한 지식, 층 진입 묘사를 담당한다.
"""

from __future__ import annotations

import math
import random
import time
import tkinter as tk
from tkinter import messagebox, simpledialog
from typing import Dict, List, Optional, Tuple

from .constants import ATTRIBUTES, BODY_PART_NAMES, DIRECTIONS, EQUIP_SLOTS, WEAK_PARTS, stage_name_for_floor, max_implemented_floor
from .dungeon import DungeonMap
from .factories import (
    make_bomb_item,
    make_corrupt_part_item,
    make_enemy,
    make_enhance_item,
    make_relic_item,
    make_relic_item_by_tier,
    make_repair_item,
    make_pure_hostility_item,
    make_tier2_stat_relic_candidates,
    make_unique_relic_candidates,
    make_unique_relic_item,
)
from .models import Angel, Enemy, Item, Tile

class EventsMixin:
    def ask_flesh_choice(self) -> str:
        """악의 살덩이 선택창."""
        win = tk.Toplevel(self.root)
        win.title("악의 살덩이")
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)
        win.resizable(False, False)

        result = tk.StringVar(value="ignore")

        text = "짙은 악의로 가득 차 꿈틀거리고 있는 살덩이가 보인다.\n어떻게 하시겠습니까?"
        tk.Label(win, text=text, justify=tk.LEFT, padx=16, pady=14).pack(fill=tk.BOTH, expand=True)

        btn_frame = tk.Frame(win)
        btn_frame.pack(fill=tk.X, padx=10, pady=(0, 12))

        def choose(value: str) -> None:
            result.set(value)
            win.destroy()

        buttons = [
            ("건들지 않는다", "ignore"),
            ("빛으로 정화한다", "성속성"),
            ("증오를 담아 찢어 발긴다", "악속성"),
            ("허무의 힘으로 소멸시킨다", "허무속성"),
        ]

        for idx, (label, value) in enumerate(buttons):
            tk.Button(btn_frame, text=label, width=18, command=lambda v=value: choose(v)).grid(row=0, column=idx, padx=4, pady=4)

        self.center_window(win)
        win.lift()
        win.focus_force()
        self.root.wait_window(win)
        return result.get()


    def select_item_for_desire_grasp(self, kinds: List[str]) -> Optional[Item]:
        """욕망의 손아귀에 바칠 아이템을 선택한다."""
        return self.select_item_by_kind(kinds)

    def trigger_silent_judgement_blade(self, tile: Tile) -> None:
        """21~25층 전용 오브젝트: 단죄하는 침묵의 칼날."""
        relic = Item(
            "단죄하는 침묵의 칼날",
            "relic",
            "고유 성자의 잔재. 1스택당 천사의 공격력이 1.02배 증가한다. 오버드라이브로 사용 시 스택을 소비해 적 최대 HP 비례 방어무시 피해를 입힌다.",
            count=1,
            stat_bonus={"relic_tier": 1},
            special_effect="relic_silent_judgement_blade",
        )
        self.angel.add_item(relic)
        self.log("비탄을 내뱉지도 못하는 침묵의 죄인들을 벌하는 힘이 천사에게 깃들었다.", "system")
        self.log("오버드라이브 단죄하는 침묵의 칼날에 힘이 깃들었다.", "system")
        current_stack = self.angel.items[relic.name].count
        self.log(f"단죄하는 침묵의 칼날 현재 스택: {current_stack}", "system")
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()


    def trigger_wrath_pride_cauldron(self, tile: Tile) -> None:
        """26~30층 전용 오브젝트: 넘쳐흐르는 분노와 오만의 도가니."""
        self.log("넘쳐흐르는 분노와 오만의 도가니가 심연의 열기 속에서 끓어오르고 있습니다.", "danger")
        self.log("천사는 폭주하는 분노와 오만의 핵을 파괴합니다.", "system")
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        self.stage6_cauldron_destroyed_count = getattr(self, "stage6_cauldron_destroyed_count", 0) + 1
        if self.stage6_cauldron_destroyed_count == 1:
            self.log("분노와 오만의 폭주가 꺼져갑니다. 이 층 이형들의 능력치 상승이 사라졌습니다.", "system")
            self.apply_stage6_enemy_multiplier(1.0)
        else:
            self.log("분노와 오만의 근원이 무너졌습니다. 이 층의 이형들이 약화됩니다.", "system")
            self.apply_stage6_enemy_multiplier(0.9)

        self.update_status()


    def trigger_twisted_dimension_guide(self, tile: Tile) -> None:
        """
        뒤틀린 차원의 인도.
        아무것도 없는 칸 중 하나를 랜덤 지정해 천사를 강제 이동시킨다.
        """
        self.log("뒤틀린 차원의 인도가 천사의 위치를 비틀어버립니다.", "danger")

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        candidates = []
        px, py = self.dungeon.player_pos
        for y, row in enumerate(self.dungeon.grid):
            for x, target in enumerate(row):
                if target.kind == "empty" and [x, y] != [px, py]:
                    candidates.append((x, y))

        if not candidates:
            self.log("그러나 이동할 수 있는 빈 공간이 없습니다.", "warning")
            self.update_status()
            return

        nx, ny = random.choice(candidates)
        self.dungeon.player_pos = [nx, ny]
        self.dungeon.grid[ny][nx].visited = True
        self.log("천사는 뒤틀린 차원 너머의 빈 공간으로 강제 이동되었습니다.", "system")
        self.describe_nearby_dangers()
        self.update_status()


    def trigger_saint_tomb(self, tile: Tile) -> None:
        """심연에 가라앉은 성자의 무덤. 1~2등급 성자의 잔재를 확정 지급한다."""
        self.log("가라앉은 성자의 무덤에서 성자의 잔재가 떠올라 천사의 몸에 깃듭니다.", "system")
        tier = 1 if random.random() < 0.30 else 2
        relic = make_relic_item_by_tier(tier)
        self.angel.add_item(relic)
        self.log(f"성자의 잔재 획득: {relic.name}", "system")
        self.log(f"성물 설명 : {relic.description}")
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()


    def trigger_abyss_observer(self, tile: Tile) -> None:
        """심연 관측장치. 해당 층의 게이트와 천사의 요람 위치를 지도에 표시한다."""
        self.log("천사는 심연 관측 장치를 기동했다.", "system")

        observed = set()
        observed_markers = {}
        found_gate = False
        found_gate_sinner = False
        found_pod = False
        found_boss = False

        for y, row in enumerate(self.dungeon.grid):
            for x, target in enumerate(row):
                if target.kind in ("gate", "stairs"):
                    observed.add((x, y))
                    observed_markers[(x, y)] = "gate"
                    found_gate = True
                elif target.kind == "gate_sinner":
                    observed.add((x, y))
                    observed_markers[(x, y)] = "gate_sinner"
                    found_gate_sinner = True
                elif target.kind in ("pod", "final_pod"):
                    observed.add((x, y))
                    observed_markers[(x, y)] = "pod"
                    found_pod = True
                elif self.angel.floor % 5 == 0 and target.kind == "boss":
                    observed.add((x, y))
                    observed_markers[(x, y)] = "boss"
                    found_boss = True

        self.observed_special_positions = observed
        self.observed_special_markers = observed_markers
        self.observed_special_floor = self.angel.floor

        if found_gate:
            self.log("다음 층으로 내려가는 게이트의 위치를 확인했다.", "system")
        if found_gate_sinner:
            self.log("문을 향해 매달린 죄인의 위치를 확인했다.", "system")
        if found_pod:
            self.log("천사의 요람의 위치를 확인했다.", "system")
        if found_boss:
            self.log("심연 핵심체의 위치를 확인했다.", "system")
        if not found_gate and not found_gate_sinner and not found_pod and not found_boss:
            self.observed_special_positions = set()
            self.observed_special_markers = {}
            self.observed_special_floor = None
            self.log("심연 관측장치는 과부하로 인해 폭발했습니다.", "danger")

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()


    def trigger_desire_grasp(self, tile: Tile) -> None:
        """욕망의 손아귀 오브젝트."""
        self.log("욕망으로 일그러진 손아귀가 심연에서 손짓하고 있다. 어떻게 하겠는가?", "warning")
        self.run_after_logs(lambda: self.resolve_desire_grasp_choice(tile))

    def resolve_desire_grasp_choice(self, tile: Tile) -> None:
        menu = "\n".join([
            "욕망의 손아귀",
            "",
            "욕망으로 일그러진 손아귀가 심연에서 손짓하고 있다. 어떻게 하겠는가?",
            "",
            "1. 파괴한다",
            "2. 회복 아이템을 바친다",
            "3. 강화 파츠를 바친다",
            "4. 오버드라이브를 바친다",
            "5. 성자의 잔재를 바친다",
            "",
            "번호를 입력하세요.",
        ])
        choice = self.ask_pod_choice(menu, allow_cancel=True, width=720)
        if choice is None:
            return

        if choice == 1:
            tile.kind = "empty"
            tile.item = None
            tile.enemy = None
            self.log("천사는 일그러진 욕망을 파괴해버립니다. 욕망은 심연속으로 가라앉아 사라집니다.", "system")
            self.update_status()
            return

        if choice == 2:
            item = self.select_item_for_desire_grasp(["repair", "revive", "cure_all", "corruption_suppressor"])
            if not item:
                return
            self.angel.consume_item(item.name)
            if random.random() < 0.05:
                reward = make_relic_item()
                self.log("손아귀가 바쳐진 회복의 욕망을 성자의 잔재로 비틀어 돌려줍니다.", "system")
            else:
                reward = make_repair_item()
                self.log("손아귀가 회복의 욕망을 다른 회복 아이템으로 바꾸어 돌려줍니다.", "system")
            self.angel.add_item(reward)
            self.log(f"획득: {reward.name}")
            self.log(f"설명 : {reward.description}")

        elif choice == 3:
            item = self.select_item_for_desire_grasp(["enhance", "corrupt_enhance", "corrupt_part"])
            if not item:
                return
            self.angel.consume_item(item.name)
            if random.random() < 0.15:
                reward = make_relic_item()
                self.log("손아귀가 바쳐진 강화의 욕망을 성자의 잔재로 비틀어 돌려줍니다.", "system")
            else:
                reward = make_enhance_item(corrupted=(random.random() < 0.25))
                self.log("손아귀가 강화의 욕망을 다른 강화 파츠로 바꾸어 돌려줍니다.", "system")
            self.angel.add_item(reward)
            self.log(f"획득: {reward.name}")
            self.log(f"설명 : {reward.description}")

        elif choice == 4:
            item = self.select_item_for_desire_grasp(["overdrive"])
            if not item:
                return
            self.angel.consume_item(item.name)
            if random.random() < 0.20:
                reward = make_relic_item()
                self.log("손아귀가 바쳐진 파괴의 욕망을 성자의 잔재로 비틀어 돌려줍니다.", "system")
            else:
                reward = make_bomb_item()
                self.log("손아귀가 오버드라이브의 욕망을 다른 오버드라이브로 바꾸어 돌려줍니다.", "system")
            self.angel.add_item(reward)
            self.log(f"획득: {reward.name}")
            self.log(f"설명 : {reward.description}")

        elif choice == 5:
            item = self.select_item_for_desire_grasp(["relic"])
            if not item:
                return
            self.angel.consume_item(item.name)
            if random.random() < 0.25:
                reward = make_relic_item()
                self.log("손아귀가 성자의 잔재를 삼키고 다른 잔재를 토해냅니다.", "system")
                self.angel.add_item(reward)
                self.log(f"성자의 잔재 획득: {reward.name}")
                self.log(f"잔재 설명 : {reward.description}")
            else:
                blood = random.randint(8, 18)
                self.angel.aberrant_blood += blood
                self.log(f"손아귀는 잔재를 삼킨 뒤 피 묻은 보상만 남겼습니다. 이형의 피 +{blood}.", "warning")

        else:
            self.show_info_top("선택 불가", "해당 선택지는 존재하지 않습니다.")
            return

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()

    def trigger_corrosion_bomb_device(self, tile: Tile) -> None:
        """침식 폭발 장치."""
        self.log("심연의 침식을 품고 있는 장치가 꿈틀거리고 있다. 손을 대겠는가?", "warning")
        self.run_after_logs(lambda: self.resolve_corrosion_bomb_device_choice(tile))

    def resolve_corrosion_bomb_device_choice(self, tile: Tile) -> None:
        use = self.ask_yesno_top(
            "침식 폭발 장치",
            "심연의 침식을 품고 있는 장치가 꿈틀거리고 있다.\n손을 대겠는가?"
        )

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        if not use:
            self.log("이 장치는 스스로를 집어삼키고 허무로 되돌아간다.", "system")
            self.update_status()
            return

        self.log("허무로부터 억눌린 심연이 폭발해 튀어나온다!", "danger")
        repeat = random.randint(6, 8)
        for i in range(repeat):
            self.resolve_corrosion_blast_once(i + 1)

        self.update_status()
        self.check_game_over()

    def resolve_corrosion_blast_once(self, index: int) -> None:
        """침식 폭발 장치의 단발 폭발."""
        protected_kinds = {"gate", "stairs", "pod", "memory_fragment", "scattered_clue", "gate_sinner"}
        candidates = []

        # 공허(void)는 기존 맵에 인접해 활성화 가능한 칸만 대상으로 삼는다.
        for x, y in self.dungeon._active_void_positions_adjacent_to_map():
            candidates.append((x, y, self.dungeon.grid[y][x]))

        for y, row in enumerate(self.dungeon.grid):
            for x, target_tile in enumerate(row):
                if target_tile.kind == "void":
                    continue
                if target_tile.kind in protected_kinds:
                    continue
                candidates.append((x, y, target_tile))

        if not candidates:
            self.log(f"침식 폭발 {index}회차. 폭발할 대상이 없습니다.", "warning")
            return

        x, y, target_tile = random.choice(candidates)
        px, py = self.dungeon.player_pos
        self.log("심연이 터져나옵니다!", "danger")

        if target_tile.kind == "void":
            if self.dungeon.activate_void_cell(x, y):
                self.log("[공허] 가 심연에 침식당합니다!", "danger")
            else:
                self.log("공허에 침식 폭발이 닿았지만, 심연은 그 공간을 아직 붙잡지 못했습니다.", "warning")
            return

        if (x, y) == (px, py):
            parts = [name for name, part in self.angel.parts.items() if not part.destroyed]
            if not parts:
                parts = ["코어"]
            part_name = random.choice(parts)
            part = self.angel.parts[part_name]
            damage = max(1, int(part.hp * 0.25))
            actual = part.damage(damage)
            self.log(f"천사가 폭발에 휘말렸습니다. {part_name} 부위가 현재 내구의 25%에 해당하는 {actual} 피해를 받았습니다.", "danger")
            if part.destroyed:
                self.log(self.destroyed_part_log(part_name))
            return

        if target_tile.enemy:
            enemy = target_tile.enemy
            damage = max(1, int(enemy.hp * 0.25))
            if enemy.rank in ("elite", "boss"):
                enemy.hp = max(1, enemy.hp - damage)
                self.log(f"{enemy.name}이/가 폭발에 휘말렸습니다. 현재 HP의 25% 피해. HP {enemy.hp}/{enemy.max_hp}", "danger")
            else:
                enemy.hp = max(0, enemy.hp - damage)
                self.log(f"{enemy.name}이/가 폭발에 휘말렸습니다. 현재 HP의 25% 피해. HP {enemy.hp}/{enemy.max_hp}", "danger")
                if enemy.hp <= 0:
                    self.log(f"{enemy.name}이/가 침식 폭발에 휩쓸려 사라졌습니다.", "system")
                    target_tile.kind = "empty"
                    target_tile.enemy = None
                    target_tile.item = None
            return

        if target_tile.kind != "empty":
            destroyed_name = target_tile.item.name if target_tile.item else target_tile.kind
            target_tile.kind = "empty"
            target_tile.item = None
            target_tile.enemy = None
            self.log(f"{destroyed_name}이/가 침식 폭발에 휩쓸려 파괴되었습니다.", "danger")
        else:
            self.log("빈 공간에서 침식 폭발이 허무하게 흩어졌습니다.", "system")

    def trigger_desire_heart(self, tile: Tile) -> None:
        """욕망의 심장."""
        self.log("욕망으로 일그러진 심장이 심연에서 숨쉬며 맥동한다. 그리고 천사의 심장을 달라고 아우성친다. 어떻게 하겠는가?", "warning")
        self.run_after_logs(lambda: self.resolve_desire_heart_choice(tile))

    def resolve_desire_heart_choice(self, tile: Tile) -> None:
        menu = "\n".join([
            "욕망의 심장",
            "",
            "욕망으로 일그러진 심장이 심연에서 숨쉬며 맥동한다.",
            "그리고 천사의 심장을 달라고 아우성친다. 어떻게 하겠는가?",
            "",
            "1. 파괴한다",
            "2. 천사의 심장을 바친다",
            "",
            "번호를 입력하세요.",
        ])
        choice = self.ask_pod_choice(menu, allow_cancel=True, width=720)
        if choice is None:
            return

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        if choice == 1:
            self.log("천사는 일그러진 욕망을 파괴해버립니다. 욕망은 심연속으로 가라앉아 사라집니다.", "system")
            self.update_status()
            return

        if choice == 2:
            self.log("천사는 자신의 심장, 코어의 힘을 욕망의 심장에 주입합니다.", "danger")
            core = self.angel.parts["코어"]
            damage = max(1, int(core.max_hp * 0.25))
            actual = core.damage(damage)
            self.log(f"코어가 최대 내구의 25%에 해당하는 {actual} 피해를 받았습니다.", "danger")
            if core.destroyed:
                self.log(self.destroyed_part_log("코어"))
                self.update_status()
                self.check_game_over()
                return

            if random.random() < 0.10:
                self.log("욕망의 심장은 천사의 코어를 탐했지만, 아무것도 돌려주지 않았습니다.", "warning")
            else:
                item = self.make_drop_reward_item()
                self.angel.add_item(item)
                self.log(f"욕망의 심장이 대가를 토해냅니다. 획득 아이템: {item.name}", "system")
                self.log(f"설명 : {item.description}")

            self.update_status()
            self.check_game_over()
            return

        self.show_info_top("선택 불가", "해당 선택지는 존재하지 않습니다.")
        self.update_status()


    def trigger_corrupted_purifier(self, tile: Tile) -> None:
        """11~15층 전용 오브젝트: 침식된 정화장치."""
        self.log("심연의 부패와 절망에 침식된 정화장치를 발견했다. 아직 사용할 수 있을 것 같다. 사용하겠는가?", "system")
        if getattr(self, "auto_progress_active", False):
            self.log("[AUTO] 침식된 정화장치를 사용하지 않습니다.", "system")
            self.update_status()
            return
        self.run_after_logs(lambda: self.resolve_corrupted_purifier_choice(tile))

    def resolve_corrupted_purifier_choice(self, tile: Tile) -> None:
        use = self.ask_yesno_top("침식된 정화장치", "심연의 부패와 절망에 침식된 정화장치를 발견했다.\n아직 사용할 수 있을 것 같다. 사용하겠는가?")
        if not use:
            self.log("오퍼레이터는 침식된 정화장치를 사용하지 않기로 했습니다.", "system")
            self.update_status()
            return

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        self.log("천사는 침식된 정화장치를 사용합니다. 심연의 침식이 천사의 신체를 관통합니다.", "danger")
        gain = random.randint(2, 3)
        self.angel.corruption += gain
        self.angel.statuses.clear()
        self.log(f"침식도 +{gain}%. 현재 걸려있는 모든 상태이상을 제거했습니다.", "system")
        self.update_status()

    def trigger_crumbled_wish_hand(self, tile: Tile) -> None:
        """11~15층 전용 오브젝트: 바스러져버린 염원이 담긴 손."""
        self.log("부패와 질병이 꿈틀거리는 심연의 밑바닥에 바스러져버린 손이 무언가를 쥔 채 파묻혀있습니다. 천사는 그 손이 쥐고 있는 것을 집어 올립니다.", "system")
        item = Item(
            "바스러져버린 염원",
            "cure_all",
            "사용 시 현재 걸려있는 모든 일반 상태이상을 제거한다.",
            count=1,
        )
        self.angel.add_item(item)
        self.log("획득 아이템: 바스러져버린 염원", "system")
        self.log("설명 : 사용 시 현재 걸려있는 모든 일반 상태이상을 제거한다.")
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()


    def trigger_crimson_wish(self, tile: Tile) -> None:
        """6~10층 전용 오브젝트: 검붉은 심연에 침식된 염원."""
        self.log("사람들의 염원이 깃든 기도가 심연 밑바닥에 침식된 채로 더럽혀져있다. 아직 염원이 느껴지는 것 같다. 어떻게 하겠는가?", "system")

        if getattr(self, "auto_progress_active", False):
            self.log("[AUTO] 더럽혀진 염원은 건드리지 않습니다.", "system")
            tile.kind = "empty"
            tile.item = None
            tile.enemy = None
            tile.visited = True
            self.update_status()
            return

        self.run_after_logs(lambda: self.resolve_crimson_wish_choice(tile))

    def resolve_crimson_wish_choice(self, tile: Tile) -> None:
        """검붉은 심연에 침식된 염원 선택 처리."""
        take = self.ask_yesno_top(
            "검붉은 심연에 침식된 염원",
            "사람들의 염원이 깃든 기도가 심연 밑바닥에 침식된 채로 더럽혀져있다.\n"
            "아직 염원이 느껴지는 것 같다. 어떻게 하겠는가?\n\n"
            "예: 1. 기도를 주워 올린다.\n"
            "아니오: 2. 기도를 포기한다."
        )

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        if not take:
            self.log("오퍼레이터는 더럽혀진 기도를 포기하라고 명령했습니다.", "system")
            self.update_status()
            return

        if random.random() < 0.50:
            self.log("아직 더럽혀지지 않은 사람들의 염원이 천사에게 온기를 전해줍니다.", "system")
            part_name = self.select_part(BODY_PART_NAMES)
            if not part_name:
                self.log("회복할 부위를 선택하지 않았습니다. 염원은 심연 속으로 흩어졌습니다.", "warning")
                self.update_status()
                return

            part = self.angel.parts[part_name]
            heal_amount = max(1, int(part.max_hp * 0.20))
            healed = part.repair(heal_amount)
            self.log(f"{part_name} 부위가 최대 내구도 20%에 해당하는 온기를 받아 {healed} 회복했습니다.", "system")
            if part.hp > 0:
                self.log(f"{part_name} 부위가 다시 움직일 수 있을 만큼 온기를 되찾았습니다.", "system")
            self.update_status()
            return

        corruption_gain = random.randint(1, 3)
        self.angel.corruption += corruption_gain
        self.log("더럽혀진 기도는 천사에게 심연의 악의를 불어넣습니다.", "danger")
        self.log(f"침식도 +{corruption_gain}%.", "danger")
        self.update_status()


    def trigger_flesh_object(self, tile: Tile) -> None:
        """악의 살덩이 오브젝트 처리. 발견 로그 출력 후 선택창을 띄운다."""
        self.log("짙은 악의로 가득 차 꿈틀거리고 있는 살덩이가 보인다.", "warning")
        if getattr(self, "auto_progress_active", False):
            self.log("[AUTO] 살덩이는 건드리지 않습니다.", "system")
            tile.kind = "empty"
            tile.item = None
            tile.enemy = None
            tile.visited = True
            self.update_status()
            return
        self.run_after_logs(lambda: self.resolve_flesh_object_choice(tile))


    def resolve_flesh_object_choice(self, tile: Tile) -> None:
        """악의 살덩이 선택창 이후 처리."""
        choice = self.ask_flesh_choice()

        weakness_attr = tile.item.attribute if tile.item else "성속성"
        resist_attr = tile.item.special_effect if tile.item and tile.item.special_effect else "허무속성"

        # 오브젝트는 어떤 선택이든 처리 후 사라진다.
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        if choice == "ignore":
            self.log("살덩이는 심연 속으로 삼켜져 사라집니다.")
            self.update_status()
            return

        if choice == weakness_attr:
            self.log("살점이 갈라지고 안에서 쓸만한 무언가가 나왔다.", "system")
            loot = self.make_drop_reward_item()
            self.angel.add_item(loot)
            if loot.kind == "relic":
                self.log(f"성자의 잔재 획득: {loot.name}", "system")
                self.log(f"성물 설명 : {loot.description}")
            else:
                self.log(f"획득 아이템: {loot.name}", "system")
                self.log(f"설명 : {loot.description}")
            self.update_status()
            return

        if choice == resist_attr:
            self.log("살덩이는 천사를 비웃으며 천사의 힘을 튕겨냅니다. 천사는 그 반동으로 손상을 입습니다.", "danger")
            candidates = [
                name for name in BODY_PART_NAMES
                if not self.angel.parts[name].destroyed
            ] or ["코어"]
            target = random.choice(candidates)
            part = self.angel.parts[target]
            before_hp = part.hp
            damage = max(1, int(part.max_hp * 0.10))
            actual = part.damage(damage)
            self.log(f"반동 피해. {target} 부위가 {actual} 손상되었습니다.", "danger")
            if before_hp > 0 and part.destroyed:
                self.log(self.destroyed_part_log(target), "danger")
            self.update_status()
            self.check_game_over()
            return

        self.log("공격해봤지만 아무 일도 일어나지 않았다.")
        self.update_status()


    def is_hate_pulse_active(self) -> bool:
        """
        심연의 증오 기동 턴 여부.
        3턴 주기: 1턴 활성화 후 2턴 비활성화.
        hate_pulse_parity는 구버전 이름을 유지하지만, 현재는 0~2 사이의 주기 오프셋으로 사용한다.
        """
        return self.turn_count % 3 == self.hate_pulse_parity


    def trigger_hate_pulse(self, tile: Tile) -> None:
        """
        3턴 주기로 1턴만 기동하는 미니 함정.
        활성 턴이 아니면 피해 없이 지나간다.
        """
        if not self.is_hate_pulse_active():
            return

        self.log("심연의 증오가 천사를 갉아먹기 위해 덮쳐옵니다.", "danger")

        wing = self.angel.parts["날개"]
        evade_chance = 0.08 + wing.hp_ratio * 0.45
        if wing.destroyed:
            evade_chance = 0.0

        if random.random() < evade_chance:
            self.log("날개깃이 경련하듯 떨렸습니다. 천사는 심연의 증오를 간신히 피했습니다.", "warning")
            return

        candidates = [
            name for name in ["머리", "날개", "왼팔", "오른팔", "왼쪽다리", "오른쪽다리"]
            if not self.angel.parts[name].destroyed
        ]
        if not candidates:
            candidates = ["코어"]

        target = random.choice(candidates)
        part = self.angel.parts[target]
        damage = max(1, int(part.max_hp * 0.15))
        before_hp = part.hp
        actual = part.damage(damage)
        self.log(f"심연의 증오가 {target} 부위를 갉아먹었습니다. {actual} 피해.", "danger")

        if before_hp > 0 and part.destroyed:
            self.log(self.destroyed_part_log(target), "danger")

        self.update_status()
        self.check_game_over()


    def stop_auto_progress_for_manual_choice(self, reason: str) -> None:
        """자동 진행 중 수동 판단이 필요한 상황을 만나면 AUTO를 끈다."""
        if getattr(self, "auto_progress_active", False):
            self.auto_progress_active = False
            self.log("[AUTO] 자동진행을 정지합니다.", "system")
            self.update_control_states()


    def resolve_tile(self, tile: Tile) -> None:
        if tile.kind == "empty":
            self.log(self.abyss_empty_message())
            return
        if tile.kind == "angel_shadow_remnant":
            loot = make_repair_item("repair")
            self.angel.add_item(loot)
            self.log("천사는 쓸쓸하게 버려진 천사의 잔해를 발견했습니다.", "system")
            self.log("잔해 속에는 아직 수복에 쓸 수 있는 온기가 남아 있습니다.", "system")
            self.log(f"획득 아이템: {loot.name}", "system")
            self.log(f"설명 : {loot.description}")
            tile.kind = "empty"; tile.item = None; tile.enemy = None; return

        if tile.kind == "saint_tomb":
            self.trigger_saint_tomb(tile); return

        if tile.kind == "enhance_cache":
            loot = make_enhance_item(corrupted=False)
            self.angel.add_item(loot)
            self.log("천사는 알 수 없는 쓸쓸한 잔해를 마주쳤다.", "system")
            self.log("잔해 속에는 누군가에게 남기고 싶어했던 염원이 남아있다.", "system")
            self.log(f"천사는 {loot.name}를 얻었습니다.", "system")
            self.log(f"설명 : {loot.description}")
            tile.kind = "empty"; tile.item = None; return

        if tile.kind in ("resource", "enhance", "corrupt_enhance", "item", "bomb"):
            item = tile.item
            if item:
                if tile.kind == "item":
                    item = self.make_drop_reward_item()
                    self.log("자원을 회수했습니다. 심연의 잔해 속에서 무언가를 찾아냈습니다.", "system")
                else:
                    self.log(f"자원을 회수했습니다. {item.name} x{item.count}", "system")
                self.angel.add_item(item)
                self.log(f"획득 아이템: {item.name}", "system")
                self.log(f"설명 : {item.description}")
            tile.kind = "empty"; tile.item = None; return
        if tile.kind == "knowledge":
            self.stop_auto_progress_for_manual_choice("knowledge 오브젝트와 조우했습니다.")
            self.read_evil_knowledge(tile); return
        if tile.kind == "desire_corruption":
            self.stop_auto_progress_for_manual_choice("desire_corruption 오브젝트와 조우했습니다.")
            self.trigger_desire_corruption(tile); return
        if tile.kind == "memory_fragment":
            self.read_memory_fragment(tile); return
        if tile.kind == "scattered_clue":
            self.read_scattered_clue(tile); return
        if tile.kind == "crimson_wish":
            self.stop_auto_progress_for_manual_choice("crimson_wish 오브젝트와 조우했습니다.")
            self.trigger_crimson_wish(tile); return
        if tile.kind == "corrupted_purifier":
            self.stop_auto_progress_for_manual_choice("corrupted_purifier 오브젝트와 조우했습니다.")
            self.trigger_corrupted_purifier(tile); return
        if tile.kind == "crumbled_wish_hand":
            self.trigger_crumbled_wish_hand(tile); return
        if tile.kind == "desire_grasp":
            self.stop_auto_progress_for_manual_choice("desire_grasp 오브젝트와 조우했습니다.")
            self.trigger_desire_grasp(tile); return
        if tile.kind == "corrosion_bomb_device":
            self.stop_auto_progress_for_manual_choice("corrosion_bomb_device 오브젝트와 조우했습니다.")
            self.trigger_corrosion_bomb_device(tile); return
        if tile.kind == "desire_heart":
            self.stop_auto_progress_for_manual_choice("desire_heart 오브젝트와 조우했습니다.")
            self.trigger_desire_heart(tile); return
        if tile.kind == "angel_shadow":
            self.stop_auto_progress_for_manual_choice("허무에 물든 천사의 그림자와 조우했습니다.")
            enemy = tile.enemy
            if not enemy:
                return
            self.log(f"인게이지: {enemy.name} [{self.enemy_rank_label(enemy.rank)}]", "danger")
            self.current_enemy = enemy
            self.current_tile = tile
            self.stop_auto_progress_for_focus_combat()
            self.update_status()
            self.refresh_focus_panel()
            return
        if tile.kind == "void_fairy":
            enemy = tile.enemy
            if not enemy:
                return
            self.log("침식된 요정은 조용히 떨고 있다.", "system")
            self.current_enemy = enemy
            self.current_tile = tile
            self.stop_auto_progress_for_focus_combat()
            self.update_status()
            self.refresh_focus_panel()
            return
        if tile.kind == "abyss_observer":
            self.stop_auto_progress_for_manual_choice("abyss_observer 오브젝트와 조우했습니다.")
            self.trigger_abyss_observer(tile); return
        if tile.kind == "twisted_dimension_guide":
            self.stop_auto_progress_for_manual_choice("twisted_dimension_guide 오브젝트와 조우했습니다.")
            self.trigger_twisted_dimension_guide(tile); return
        if tile.kind == "silent_judgement_blade":
            self.trigger_silent_judgement_blade(tile); return
        if tile.kind == "wrath_pride_cauldron":
            self.stop_auto_progress_for_manual_choice("wrath_pride_cauldron 오브젝트와 조우했습니다.")
            self.trigger_wrath_pride_cauldron(tile); return
        if tile.kind == "flesh":
            self.stop_auto_progress_for_manual_choice("flesh 오브젝트와 조우했습니다.")
            self.trigger_flesh_object(tile); return
        if tile.kind == "trap":
            self.trigger_trap(tile); return
        if tile.kind == "hate_pulse":
            self.trigger_hate_pulse(tile); return
        if tile.kind == "stairs":
            if self.angel.floor >= max_implemented_floor():
                self.log("더 내려갈 곳은 없습니다."); return
            self.log("다음 층으로 내려가는 입구를 발견했습니다.")
            self.angel.floor += 1
            self.mob_hate_kill_count = 0
            self.mob_hate_level = 0
            self.desire_corruption_spawned_floor = None
            self.reset_floor_action_declaration_state()
            self.dungeon = DungeonMap(self.angel.floor)
            self.initialize_stage6_floor_effects()
            self.initialize_stage7_floor_effects()
            self.log(f"천사가 {stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}로 하강했습니다.")
            self.announce_new_floor_after_generation(); return
        if tile.kind == "corruption_root":
            self.stop_auto_progress_for_manual_choice("corruption_root 오브젝트와 조우했습니다.")
            self.trigger_corruption_root(tile)
            return

        if tile.kind == "final_pod":
            if getattr(self, "auto_progress_active", False):
                self.auto_progress_active = False
                self.log("[AUTO] 마지막 천사의 요람에 진입하여 자동 진행을 정지합니다.", "system")
                self.update_control_states()
            self.enter_final_boundary_pod(tile)
            return

        if tile.kind == "pod":
            if getattr(self, "auto_progress_active", False):
                self.auto_progress_active = False
                self.log("[AUTO] 천사의 요람에 진입하여 자동 진행을 정지합니다.", "system")
                self.update_control_states()
            self.open_pod(tile)
            return

        if tile.kind == "gate_sinner":
            enemy = tile.enemy
            if not enemy:
                return
            self.log("단죄를 원하는 죄인이 비참하게 매달려있다.", "system")
            self.current_enemy = enemy
            self.current_tile = tile
            self.stop_auto_progress_for_focus_combat()
            self.update_status()
            self.refresh_focus_panel()
            return

        if tile.kind in ("gate", "stairs"):
            if self.angel.floor == 38:
                if not getattr(self, "auto_progress_active", False):
                    self.show_info_top("심연 게이트", "천사는 직전 경계층으로 되돌아갑니다.")
                self.log("심연 게이트가 천사의 몸을 끌어당깁니다.")
                self.log("천사는 세계와 심연의 경계 B37로 되돌아갑니다.")
                self.angel.floor = 37
                self.reset_floor_action_declaration_state()
                self.dungeon = DungeonMap(self.angel.floor)
                self.replace_final_pod_with_gate_if_used()
                self.current_enemy = None
                self.current_tile = None
                self.log(f"천사가 {stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}로 이동했습니다.")
                self.describe_current_area()
                self.update_status()
                self.refresh_focus_panel()
                return

            if self.angel.floor >= max_implemented_floor():
                self.log("더 내려갈 곳은 없습니다.")
                return
            if not getattr(self, "auto_progress_active", False):
                self.show_info_top("심연 게이트", "천사는 다음 심연으로 빨려들어갑니다.")
            self.log("심연 게이트가 천사의 몸을 끌어당깁니다.")
            self.log("천사는 다음 심연으로 빨려들어갑니다.")
            self.angel.floor += 1
            self.mob_hate_kill_count = 0
            self.mob_hate_level = 0
            self.desire_corruption_spawned_floor = None
            self.reset_floor_action_declaration_state()
            self.dungeon = DungeonMap(self.angel.floor)
            if self.angel.floor == 37:
                self.replace_final_pod_with_gate_if_used()
            self.initialize_stage6_floor_effects()
            self.initialize_stage7_floor_effects()
            self.log(f"천사가 {stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}로 하강했습니다.")
            self.describe_current_area()
            return

        if tile.kind in ("mob", "enhanced_mob", "elite", "boss"):
            enemy = tile.enemy
            if not enemy: return
            if enemy.rank in ("elite", "boss"):
                self.stop_auto_progress_for_focus_combat()
            self.log(f"인게이지: {enemy.name} [{self.enemy_rank_label(enemy.rank)}]")
            if enemy.rank == "boss" and self.angel.floor == 38:
                self.log("지금까지 세계의 경계에서 천사의 눈물을 지키고 있던 천사가 깨어난다.", "danger")
            # 전투 발생 즉시 현재 위치를 미니맵에 반영한다.
            self.update_status()
            if enemy.rank in ("elite", "boss") and self.angel.parts["날개"].hp_ratio <= 0.30:
                self.log("날개가 떨리고 있습니다. 천사를 먹어치우고 싶어하는 욕망이 느껴집니다.")
            if enemy.rank == "mob":
                if self.try_hate_echo_relic(enemy, tile):
                    return

                self.log("일반 이형과 조우했습니다. 자동전투를 시작합니다.")
                self.auto_combat(enemy)
            else:
                self.current_enemy = enemy
                self.current_tile = tile
                self.stop_auto_progress_for_focus_combat()
                # 집중전투 진입 즉시 개막 특수패턴 전조를 출력한다.
                # 유저가 전조 내용을 확인한 뒤 첫 지시를 선택할 수 있어야 한다.
                self.prepare_opening_pattern_warning(enemy)

                self.log("강적입니다. 우측 하단 집중전투 패널에서 지시하십시오.")
                self.refresh_focus_panel()


    def try_hate_echo_relic(self, enemy: Enemy, tile: Tile) -> bool:
        """
        성자의 잔재: 증오하는 자의 여운.
        이형체와 조우 시 전투 없이 강제로 처치한다.
        발동 후 80% 확률로 잔재가 파괴되고, 파괴 시 침식도 +3%.
        해당 잔재가 없으면 False를 반환하여 일반 자동전투로 진행한다.
        """
        if enemy.rank != "mob":
            return False

        # 일부 이전 버전에서 get_relic_by_effect가 없을 수 있으므로 안전 처리.
        if not hasattr(self.angel, "get_relic_by_effect"):
            return False

        relic = self.angel.get_relic_by_effect("relic_hate_echo")
        if not relic:
            return False

        self.log("성자의 잔재 반응: 증오하는 자의 여운")
        self.log(f"{enemy.name}이/가 천사에게 달려들기 전에, 검은 증오가 먼저 그것을 짓눌렀습니다.")
        self.log("전투 없이 이형체가 강제로 처치되었습니다.")
        self.register_mob_kill_for_hate()
        self.apply_aberrant_devourer_relic()

        blood_gain = random.randint(3, 7) + self.angel.floor
        self.angel.aberrant_blood += blood_gain
        self.log(f"화폐 획득: 이형의 피 +{blood_gain}")

        # 현재 칸을 비움
        tile.kind = "empty"
        tile.enemy = None
        tile.item = None
        tile.visited = True

        # 80% 확률로 잔재 파괴
        if random.random() < 0.80:
            relic_name = relic.name
            self.angel.remove_one_item(relic_name)
            self.angel.corruption += 3
            self.log(f"{relic_name}이/가 증오를 모두 토해내고 산산이 부서졌습니다.")
            self.log("잔재 파괴 반동. 침식도 +3%.")
            self.log('천사: "아하... 방금 것은 제가 한 일입니까? 아니면 잔재가 한 일입니까?"')
        else:
            self.log("증오하는 자의 여운은 아직 천사의 곁에 남아 있습니다.")

        # 다른 빈 칸에 이형체 리스폰
        if hasattr(self, "spawn_mob_random"):
            self.spawn_mob_random()
            self.log("어딘가에서 새로운 이형이 젖은 소리와 함께 다시 태어났습니다.")

        self.update_status()
        self.check_game_over()
        return True


    def trigger_trap(self, tile: Tile) -> None:
        """
        함정 인게이지 전용 이벤트.
        함정 칸에 진입하면 반드시 한 번만 발동하고,
        발동 후 해당 칸은 empty로 바뀐다.
        """
        self.log("")
        self.log("[함정 인게이지]")

        # 치트 모드: 나루는 함정을 직접 파괴한다.
        if getattr(self.angel, "naru_mode", False):
            self.log("나루는 뒤틀린 공간을 주먹으로 찣어버립니다.", "danger")
            tile.kind = "empty"
            tile.item = None
            tile.enemy = None
            tile.visited = True
            self.update_status()
            return

        self.log("공간이 불길하게 꿈틀대며 천사를 덮쳐옵니다.")
        self.log('천사: "날개가 위험을 감지했습니다. 지시가 늦었습니다."')

        # 어떤 결과가 나오든 함정은 1회 발동 후 제거된다.
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        # 성자의 잔재: 희생하는 자의 고통.
        # 함정 1회를 완전히 무효화한 뒤 잔재가 파괴된다.
        nullify_relic = self.angel.get_relic_by_effect("relic_trap_nullify")
        if nullify_relic:
            self.log("성자의 잔재 반응: 희생하는 자의 고통이 함정을 대신 받아들입니다.", "system")
            self.log("검은 장치가 천사를 물어뜯기 직전, 잔재가 산산이 부서지며 함정을 무효화했습니다.", "system")
            self.angel.remove_one_item(nullify_relic.name)
            self.update_status()
            return

        wing = self.angel.parts["날개"]
        evade_chance = 0.08 + wing.hp_ratio * 0.45
        if self.angel.has_relic_effect("relic_trap_evasion"):
            evade_chance += 0.15
            self.log("성자의 잔재 반응: 살아남고 싶은 자들의 염원이 천사의 회피 반응을 끌어올립니다.", "system")
        evade_chance = min(0.95, evade_chance)
        if wing.destroyed:
            evade_chance = 0.0

        if random.random() < evade_chance:
            self.log("날개깃이 격렬하게 떨렸습니다.")
            self.log("천사는 반 박자 늦게 몸을 틀었고, 검은 장치가 비어 있는 허공을 물었습니다.")
            self.log("함정을 간신히 회피했습니다.")
            self.update_status()
            return

        trap_type = random.choice(["damage", "break", "status", "item_loss", "corrupt"])
        targetable_parts = [
            name for name in ["머리", "날개", "왼팔", "오른팔", "왼쪽다리", "오른쪽다리"]
            if not self.angel.parts[name].destroyed
        ]
        if not targetable_parts:
            targetable_parts = ["코어"]

        target = random.choice(targetable_parts)

        if trap_type == "damage":
            damage = random.randint(8, 16) + self.angel.floor * 2
            before_hp = self.angel.parts[target].hp
            actual = self.angel.parts[target].damage(damage)
            self.log(self.trap_damage_log(target, actual))

            if before_hp > 0 and self.angel.parts[target].destroyed:
                self.log(self.destroyed_part_log(target))

        elif trap_type == "break":
            before_hp = self.angel.parts[target].hp
            if self.angel.parts[target].hp <= max(6, int(self.angel.parts[target].max_hp * 0.35)):
                self.angel.parts[target].destroy()
                self.log(self.trap_break_log(target))
                if before_hp > 0:
                    self.log(self.destroyed_part_log(target))
            else:
                damage = random.randint(10, 20) + self.angel.floor
                actual = self.angel.parts[target].damage(damage)
                self.log(self.trap_damage_log(target, actual))
                if before_hp > 0 and self.angel.parts[target].destroyed:
                    self.log(self.destroyed_part_log(target))

        elif trap_type == "status":
            status = random.choice(["마비", "독", "부식"])
            self.log(self.trap_status_log(status))
            self.apply_status(status)

        elif trap_type == "item_loss":
            if self.angel.items:
                lost_name = random.choice(list(self.angel.items.keys()))
                self.angel.consume_item(lost_name)
                self.log("심연의 틈이 천사의 보관낭을 물어뜯었습니다.")
                self.log(f"찢어진 보관낭에서 자원이 어둠 속으로 흩어졌습니다. 상실 아이템: {lost_name}")
            else:
                damage = random.randint(6, 12) + self.angel.floor
                before_hp = self.angel.parts[target].hp
                actual = self.angel.parts[target].damage(damage)
                self.log("함정은 빼앗을 자원을 찾지 못했습니다.")
                self.log(self.trap_damage_log(target, actual))
                if before_hp > 0 and self.angel.parts[target].destroyed:
                    self.log(self.destroyed_part_log(target))

        elif trap_type == "corrupt":
            gain = random.randint(2, 5)
            self.angel.corruption += gain
            self.log("검은 성흔이 천사의 외피 아래로 스며들었습니다.")
            self.log(f"천사의 몸 안쪽에서 낯선 박동이 한 번 울립니다. 침식도 +{gain}%.")
            if random.random() < 0.45:
                status = "부식"
                self.log(self.trap_status_log(status))
                self.apply_status(status)

        self.update_status()
        self.check_game_over()


    def trap_damage_log(self, part_name: str, damage: int) -> str:
        """함정 피해 전용 묘사."""
        logs = {
            "머리": [
                f"심연의 갈고리가 천사의 머리를 붙잡아 벽에 끌어박았습니다. 감각관이 깨지며 하얀 내부액이 흘러내립니다. {damage} 피해.",
                f"천장의 검은 바늘들이 머리 외피를 꿰뚫었습니다. 천사의 보고가 잡음처럼 흔들립니다. {damage} 피해.",
            ],
            "날개": [
                f"심연의 사악한 촉수가 천사의 날개를 휘감았습니다. 날개깃이 한 움큼씩 뜯겨 검은 공중에 흩날립니다. {damage} 피해.",
                f"보이지 않는 철사가 천사의 날개를 조였습니다. 깃대가 비틀리고, 날개가 접혀서는 안 되는 방향으로 꺾입니다. {damage} 피해.",
            ],
            "왼팔": [
                f"천사의 왼팔은 심연의 사악한 촉수에 휘감겨 무참하게 씹혀졌습니다. 찢긴 외피 아래 인공근섬유가 흩날립니다. {damage} 피해.",
                f"벽에서 솟은 검은 이빨이 천사의 왼팔을 물고 비틀었습니다. 가녀린 팔이 끊어질 듯 떨립니다. {damage} 피해.",
            ],
            "오른팔": [
                f"천사의 오른팔은 심연의 사악한 촉수에 휘감겨 무참하게 씹혀졌습니다. 손끝이 허공을 긁다가 힘없이 늘어집니다. {damage} 피해.",
                f"검은 압착판이 오른팔을 짓눌렀습니다. 장비와 관절이 함께 찌그러지고, 젖은 파열음이 울립니다. {damage} 피해.",
            ],
            "왼쪽다리": [
                f"바닥에서 솟은 말뚝이 천사의 왼쪽다리를 꿰뚫었습니다. 다리가 가늘게 떨리고 보행축이 뒤틀립니다. {damage} 피해.",
                f"심연의 덫이 왼쪽다리를 물고 놓아주지 않았습니다. 지지대가 으스러지고 하얀 섬유가 찢겨나갑니다. {damage} 피해.",
            ],
            "오른쪽다리": [
                f"바닥에서 솟은 말뚝이 천사의 오른쪽다리를 꿰뚫었습니다. 천사는 넘어지지 않으려 손을 뻗지만 몸이 늦게 따라옵니다. {damage} 피해.",
                f"심연의 덫이 오른쪽다리를 물고 비틀었습니다. 관절이 비정상적인 각도로 꺾입니다. {damage} 피해.",
            ],
            "코어": [
                f"검은 가시가 코어 외피를 긁고 지나갔습니다. 중심부의 빛이 불안정하게 흔들립니다. {damage} 피해.",
            ],
        }
        line = random.choice(logs.get(part_name, [f"함정이 {part_name} 부위를 찢었습니다. {damage} 피해."]))
        if damage >= 6:
            line += "\n" + random.choice([
                '천사: "아픕니다. 그래도 움직일 수 있습니다."',
                '천사: "통증 신호가 큽니다. 참겠습니다."',
                '천사: "공포 반응은 없습니다. 하지만 아픕니다."',
            ])
        return line


    def trap_break_log(self, part_name: str) -> str:
        """함정 즉시 파괴 전용 묘사."""
        logs = {
            "머리": "함정의 검은 턱이 천사의 머리를 물고 닫혔습니다. 감각관이 한꺼번에 으스러집니다.",
            "날개": "심연의 촉수들이 날개뿌리를 붙잡고 잡아찢었습니다. 천사의 등 뒤에서 깃 조각이 비처럼 흩어집니다.",
            "왼팔": "천사의 왼팔이 촉수와 이빨 사이에서 완전히 짓이겨졌습니다. 손가락이 마지막으로 한 번 움찔합니다.",
            "오른팔": "천사의 오른팔이 검은 압착판 사이에 끼어 으스러졌습니다. 장비 연결 신호가 끊깁니다.",
            "왼쪽다리": "함정이 왼쪽다리를 붙잡고 반대로 꺾었습니다. 보행축이 부러지는 소리가 관제 로그에 남습니다.",
            "오른쪽다리": "함정이 오른쪽다리를 꿰뚫고 비틀었습니다. 천사의 자세가 무너지고 다리 기능이 끊깁니다.",
            "코어": "검은 쐐기가 코어를 향해 닫혔습니다. 천사의 중심부에서 빛이 급격히 흔들립니다.",
        }
        return logs.get(part_name, f"함정이 {part_name} 부위를 무참하게 파괴했습니다.")


    def trap_status_log(self, status: str) -> str:
        logs = {
            "마비": "푸른 전류가 천사의 관절을 꿰뚫고 지나갑니다. 몸은 명령을 들었지만, 움직임이 끊어집니다.",
            "독": "검은 액체가 코어 외피의 틈으로 스며듭니다. 천사의 안쪽이 뜨겁게 타기 시작합니다.",
            "부식": "녹슨 먼지가 천사의 팔다리와 날개에 들러붙습니다. 검은 녹이 살처럼 파고듭니다.",
        }
        return logs.get(status, f"함정이 {status} 상태를 유발했습니다.")


    def pod_sell_price(self, item: Item) -> int:
        """천사의 요람 판매가."""
        if item.kind == "repair":
            return 2
        if item.kind == "revive":
            return 3
        if item.kind == "enhance":
            return 5
        if item.kind in ("corrupt_enhance", "corrupt_part"):
            return 7
        if item.kind == "relic":
            tier = int(item.stat_bonus.get("relic_tier", 3))
            if tier == 1:
                return 20
            if tier == 2:
                return 15
            if tier == 3:
                return 10
        return 0

    def sell_item_at_pod(self) -> None:
        """천사의 요람에서 아이템/잔재 판매."""
        sellable = [
            item for item in self.angel.items.values()
            if self.pod_sell_price(item) > 0
        ]

        item = self.select_item_for_sale(sellable, self.pod_sell_price)
        if not item:
            return

        price = self.pod_sell_price(item)
        if price <= 0:
            self.show_info_top("판매 불가", "이 항목은 판매할 수 없습니다.")
            return

        self.angel.consume_item(item.name, 1)
        self.angel.aberrant_blood += price
        self.log(f"판매: {item.name} / 이형의 피 +{price}", "system")


    def abyss_heart_count(self) -> int:
        """깊은 심연의 심장 보유 수."""
        item = self.angel.items.get("깊은 심연의 심장")
        return item.count if item else 0

    def buy_tier2_stat_relic_with_hearts(self) -> None:
        """천사의 요람에서 깊은 심연의 심장 3개로 성자의 잔재를 구매한다."""
        cost = 3
        if self.abyss_heart_count() < cost:
            self.show_info_top("구매 불가", f"깊은 심연의 심장이 {cost}개 필요합니다.")
            return

        try:
            candidates = make_tier2_stat_relic_candidates()
        except Exception as exc:
            self.show_warning_top("구매 오류", f"성자의 잔재 후보를 생성하지 못했습니다.\n{exc}")
            self.update_status()
            return

        selected = self.select_relic_purchase_candidate(
            "깊은 심연의 심장 교환",
            "깊은 심연의 심장 3개를 바쳐 성자의 잔재 하나를 선택합니다.",
            candidates,
        )
        if not selected:
            self.log("깊은 심연의 심장 교환을 취소했습니다.", "system")
            self.update_status()
            return

        self.angel.consume_item("깊은 심연의 심장", cost)
        self.angel.add_item(selected)
        self.log(f"깊은 심연의 심장 {cost}개를 바쳤습니다.", "system")
        self.log(f"성자의 잔재 획득: {selected.name}", "system")
        self.log(f"잔재 설명 : {selected.description}")
        self.update_status()

    def try_spawn_desire_corruption(self) -> None:
        """
        깊은 심연의 심장 10개 이상 보유 시 게임 중 1회 욕망의 침식을 생성한다.
        생성 후 찾지 않고 다른 층으로 넘어가도 다시 등장하지 않는다.
        """
        if self.desire_corruption_event_used:
            return
        if self.desire_corruption_spawned_floor is not None:
            return
        if self.abyss_heart_count() < 10:
            return

        positions = self.dungeon._empty_positions()
        if not positions:
            return

        x, y = random.choice(positions)
        tile = self.dungeon.grid[y][x]
        tile.kind = "desire_corruption"
        tile.item = Item("뒤틀린 욕망의 침식", "desire_corruption", "강한 욕망의 침식이 시공을 뒤틀어 만들어낸 특수한 균열.")
        self.desire_corruption_spawned_floor = self.angel.floor
        self.desire_corruption_event_used = True
        self.log("강한 욕망의 침식이 시공을 뒤틀고 있다", "danger")

    def trigger_desire_corruption(self, tile: Tile) -> None:
        """뒤틀린 욕망의 침식 이벤트."""
        self.log("")
        self.log("[뒤틀린 욕망의 침식]", "danger")
        self.log("천사는 뒤틀린 욕망의 침식을 마주했습니다.", "danger")
        self.log("검은 균열 안쪽에서 고유 잔재들이 심장 박동처럼 흔들립니다.", "danger")

        if self.abyss_heart_count() < 10:
            self.log("그러나 바칠 수 있는 깊은 심연의 심장이 부족합니다. 욕망의 침식은 울부짖다가 사라집니다.", "danger")
            tile.kind = "empty"
            tile.item = None
            return

        try:
            candidates = make_unique_relic_candidates()
        except Exception as exc:
            self.show_warning_top("구매 오류", f"고유 잔재 후보를 생성하지 못했습니다.\n{exc}")
            tile.kind = "empty"
            tile.item = None
            return

        selected = self.select_relic_purchase_candidate(
            "뒤틀린 욕망의 침식",
            "깊은 심연의 심장 10개를 바쳐 고유 잔재 하나를 선택할 수 있습니다.\n바치지 않으면 욕망의 침식은 사라집니다.",
            candidates,
        )

        if not selected:
            self.log("천사는 심장을 바치지 않았습니다. 욕망의 침식은 울부짖다가 사라집니다.", "danger")
            tile.kind = "empty"
            tile.item = None
            return

        if not self.angel.consume_item("깊은 심연의 심장", 10):
            self.show_info_top("구매 불가", "깊은 심연의 심장이 부족합니다.")
            return

        self.angel.add_item(selected)
        self.log("깊은 심연의 심장 10개가 뒤틀린 욕망의 침식 속으로 빨려 들어갑니다.", "danger")
        self.log(f"고유 잔재 획득: {selected.name}", "system")
        self.log(f"잔재 설명 : {selected.description}", "system")
        tile.kind = "empty"
        tile.item = None
        self.update_status()


    def wait_until_logs_finished_for_modal(self) -> None:
        """
        요람 같은 동기식 모달 메뉴 안에서 로그 출력이 끝날 때까지 대기한다.
        Tkinter after 콜백이 실제 시간 경과를 필요로 하므로 짧은 sleep을 넣어
        요람 선택창이 닫힌 뒤 진행이 멈춘 것처럼 보이는 문제를 막는다.
        """
        self.root.update_idletasks()
        safety = 0
        while (self.log_processing or bool(self.log_queue)) and safety < 6000:
            self.root.update()
            time.sleep(0.01)
            safety += 1

        if safety >= 6000:
            # 비정상적으로 로그 대기가 길어질 경우 요람 진행이 영구 정지되지 않도록 해제한다.
            self.log_processing = False
            self.log_queue.clear()


    def pod_price_multiplier(self) -> float:
        """v253부터 스테이지별 요람 가격 배율은 사용하지 않는다."""
        return 1.0

    def scaled_pod_price(self, base_cost: int) -> int:
        """요람 구매 기본 가격. 스테이지별 배율은 적용하지 않는다."""
        return max(1, int(base_cost))

    def pod_repeat_purchase_multiplier(self, purchase_count: int) -> float:
        """
        강화파츠/성자의 잔재 구매 횟수에 따른 추가 가격 배율.
        purchase_count는 이미 완료된 구매 횟수이므로, 다음 구매가 1회차면 0이 들어온다.
        1회차 x1.0, 2회차 x1.3, 3회차 x1.6... 이후 0.3씩 상승.
        """
        return 1.0 + max(0, purchase_count) * 0.3

    def scaled_pod_repeat_price(self, base_cost: int, purchase_count: int) -> int:
        """반복 구매 배율을 적용한 요람 가격. 스테이지별 배율은 적용하지 않는다."""
        return max(1, int(math.ceil(base_cost * self.pod_repeat_purchase_multiplier(purchase_count))))

    def recovery_shop_items_for_floor(self) -> tuple[Item, Item, int, int]:
        """
        현재 층의 요람 상점에서 판매되는 수복/재생 아이템과 기본 가격.
        11층부터 강화 수복 계열, 21층부터 lv2 계열로 교체한다.
        """
        floor = self.angel.floor
        if floor >= 21:
            return make_repair_item("enhanced_repair_lv2"), make_repair_item("enhanced_revive_lv2"), 10, 24
        if floor >= 11:
            return make_repair_item("enhanced_repair"), make_repair_item("enhanced_revive"), 8, 18
        return make_repair_item("repair"), make_repair_item("revive"), 5, 12

    def recovery_item_price(self, base_cost: int) -> int:
        """회복 아이템은 구매할 때마다 공유 카운트 기준으로 가격이 2씩 증가한다."""
        return max(1, int(base_cost) + max(0, getattr(self, "pod_recovery_purchase_count", 0)) * 2)

    def suppressor_price(self, base_cost: int = 20) -> int:
        """침식 억제제는 구매 제한 없이, 구매할 때마다 가격이 6씩 증가한다."""
        return max(1, int(base_cost) + max(0, getattr(self, "pod_suppressor_purchase_count", 0)) * 6)


    def buy_recovery_materials_at_pod(self, suppressor_purchase_used: bool = False) -> bool:
        """천사의 요람 2번 메뉴: 회복 소재 구매."""
        repair_item, revive_item, base_repair, base_revive = self.recovery_shop_items_for_floor()
        cost_repair = self.recovery_item_price(base_repair)
        cost_revive = self.recovery_item_price(base_revive)
        cost_wish = self.recovery_item_price(13)
        cost_suppressor = self.suppressor_price(20)

        menu_lines = [
            "회복 소재 구매",
            "",
            f"보유 이형의 피: {self.angel.aberrant_blood}",
            "",
            f"1. {repair_item.name} 구매 - 이형의 피 {cost_repair}",
            f"2. {revive_item.name} 구매 - 이형의 피 {cost_revive}",
            f"3. 바스러져버린 염원 구매 - 이형의 피 {cost_wish}",
            f"4. 침식 억제제 구매 - 이형의 피 {cost_suppressor}",
            "",
            "번호를 입력하세요.",
        ]
        choice = self.ask_pod_choice("\n".join(menu_lines), allow_cancel=True, width=720)
        if choice is None:
            return suppressor_purchase_used

        suppressor_item = Item(
            "침식 억제제",
            "corruption_suppressor",
            "요람에서 구매 가능. 사용 시 침식도를 5% 감소시킨다.",
        )

        shop_table = {
            1: (cost_repair, repair_item, "recovery"),
            2: (cost_revive, revive_item, "recovery"),
            3: (cost_wish, make_repair_item("cure_all"), "recovery"),
            4: (cost_suppressor, suppressor_item, "suppressor"),
        }

        if choice not in shop_table:
            self.show_info_top("선택 불가", "해당 번호의 회복 소재는 없습니다.")
            return suppressor_purchase_used

        cost, item, purchase_group = shop_table[choice]
        if self.angel.aberrant_blood < cost:
            self.show_info_top("구매 불가", f"{item.name} 가격은 이형의 피 {cost}입니다. 피가 부족합니다.")
            return suppressor_purchase_used

        self.angel.aberrant_blood -= cost
        self.angel.add_item(item)

        if purchase_group == "recovery":
            self.pod_recovery_purchase_count = getattr(self, "pod_recovery_purchase_count", 0) + 1
        elif purchase_group == "suppressor":
            self.pod_suppressor_purchase_count = getattr(self, "pod_suppressor_purchase_count", 0) + 1
            suppressor_purchase_used = True

        self.log(f"회복 소재 구매: {item.name} / 이형의 피 {cost}", "system")
        self.log(f"설명 : {item.description}")
        return suppressor_purchase_used


    def open_pod(self, tile: Tile) -> None:
        """천사의 요람: 1회용 포드. 내부 기능 일부도 1회 제한된다."""
        self.in_pod_menu = True
        self.update_control_states()

        self.log("")
        self.log("[천사의 요람]")
        self.log("심연 속에 어울리지 않는 희미한 온기가 천사를 감쌉니다.")
        self.log("천사는 이 절망만이 가득한 곳에서 따스함을 느꼈다. 그녀의 여정에 온기를 더해줄 수 있기를....")

        full_heal_used = False
        purification_used = False
        suppressor_purchase_used = False

        while True:
            self.wait_until_logs_finished_for_modal()

            full_heal_label = "사용 완료" if full_heal_used else "무료, 1회"
            purification_label = "사용 완료" if purification_used else "무료, 1회"
            cost_enhance = self.scaled_pod_repeat_price(18, getattr(self, "pod_enhance_purchase_count", 0))
            cost_corrupt_part = self.scaled_pod_price(45)
            cost_relic = self.scaled_pod_repeat_price(55, getattr(self, "pod_relic_purchase_count", 0))

            # 실제 줄바꿈 문자가 들어가도록 리스트 join 방식으로 구성한다.
            # 이전 버전에서는 문자열에 \\n이 들어가 팝업에 \n이 그대로 출력되는 문제가 있었다.
            menu_lines = [
                "천사의 요람",
                "",
                f"보유 이형의 피: {self.angel.aberrant_blood}",
                f"보유 깊은 심연의 심장: {self.abyss_heart_count()}",
                f"현재 침식도: {self.angel.corruption}%",
                "",
                f"1. 부위 하나 완전 회복 - {full_heal_label}",
                "2. 회복 소재 구매",
                f"3. 부위 강화 자원 구매 - 이형의 피 {cost_enhance}",
                f"4. 침식 파츠 구매 - 이형의 피 {cost_corrupt_part}",
                f"5. 성자의 잔재 구매 - 이형의 피 {cost_relic}",
                f"6. 침식도 정화 - 최대 30% 감소, {purification_label}",
                "7. 아이템/잔재 판매",
                "8. 깊은 심연의 심장 3개로 성자의 잔재 구매",
                "9. 요람에서 나온다",
                "",
                "번호를 입력하세요.",
            ]
            menu_text = "\n".join(menu_lines)

            choice = self.ask_pod_choice(menu_text, allow_cancel=False, width=760)

            if choice is None:
                continue

            if choice == 1:
                if full_heal_used:
                    self.show_info_top("사용 완료", "부위 완전 회복은 이 요람에서 1회만 사용할 수 있습니다.")
                    continue

                part_name = self.select_part(BODY_PART_NAMES)
                if not part_name:
                    continue

                part = self.angel.parts[part_name]
                part.hp = part.max_hp
                full_heal_used = True
                if part.destroyed:
                    self.log(f"천사의 요람이 파괴된 {part_name} 부위를 재활성하고 완전히 회복했습니다.", "system")
                else:
                    self.log(f"천사의 요람이 {part_name} 부위를 완전히 회복했습니다.")
                self.log('천사: "따뜻합니다. 아픈 곳이 조금 조용해졌습니다."')

            elif choice == 2:
                suppressor_purchase_used = self.buy_recovery_materials_at_pod(suppressor_purchase_used)

            elif choice == 3:
                cost = self.scaled_pod_repeat_price(18, getattr(self, "pod_enhance_purchase_count", 0))
                if self.angel.aberrant_blood < cost:
                    self.show_info_top("구매 불가", "이형의 피가 부족합니다.")
                    continue

                self.angel.aberrant_blood -= cost
                self.pod_enhance_purchase_count = getattr(self, "pod_enhance_purchase_count", 0) + 1
                item = make_enhance_item(corrupted=False)
                self.angel.add_item(item)
                self.log(f"구매: {item.name}")

            elif choice == 4:
                cost = self.scaled_pod_price(45)
                if self.angel.aberrant_blood < cost:
                    self.show_info_top("구매 불가", f"침식 파츠 가격은 이형의 피 {cost}입니다. 피가 부족합니다.")
                    continue

                self.angel.aberrant_blood -= cost
                item = make_corrupt_part_item()
                self.angel.add_item(item)
                self.log(f"침식 파츠 구매: {item.name} / 이형의 피 {cost}")
                self.log(f"설명 : {item.description}")

            elif choice == 5:
                cost = self.scaled_pod_repeat_price(55, getattr(self, "pod_relic_purchase_count", 0))
                if self.angel.aberrant_blood < cost:
                    self.show_info_top("구매 불가", f"성자의 잔재 가격은 이형의 피 {cost}입니다. 피가 부족합니다.")
                    continue

                self.angel.aberrant_blood -= cost
                self.pod_relic_purchase_count = getattr(self, "pod_relic_purchase_count", 0) + 1
                item = make_relic_item()
                self.angel.add_item(item)
                self.log(f"성자의 잔재 구매: {item.name} / 이형의 피 {cost}")
                self.log(f"잔재 설명 : {item.description}")

            elif choice == 6:
                if purification_used:
                    self.show_info_top("사용 완료", "침식도 정화는 이 요람에서 1회만 사용할 수 있습니다.")
                    continue

                if self.angel.corruption <= 0:
                    self.show_info_top("정화 불필요", "현재 침식도가 0%입니다.")
                    continue

                reduction = min(30, self.angel.corruption)
                self.angel.corruption -= reduction
                purification_used = True
                self.log(f"천사의 요람이 심연의 흔적을 씻어냅니다. 침식도 -{reduction}%.")
                self.log('천사: "몸 안쪽의 소리가 조금 멀어졌습니다. 조용합니다."')

            elif choice == 7:
                self.sell_item_at_pod()

            elif choice == 8:
                try:
                    self.buy_tier2_stat_relic_with_hearts()
                except Exception as exc:
                    self.show_warning_top("요람 오류", f"성자의 잔재 구매 처리 중 오류가 발생했습니다.\n{exc}")
                    self.log("성자의 잔재 구매 처리가 중단되었습니다. 요람 메뉴로 복귀합니다.", "warning")

            elif choice == 9:
                self.log("천사의 요람이 빛을 잃고 부서집니다.")
                tile.kind = "empty"
                tile.item = None
                break

            self.update_status()
            self.wait_until_logs_finished_for_modal()

        self.wait_until_logs_finished_for_modal()
        self.in_pod_menu = False
        self.update_status()
        self.update_control_states()


    def enter_final_pod_before_ending(self) -> None:
        """
        10층 보스 처치 후 발생하는 마지막 천사의 요람.
        요람에서 나온 뒤 엔딩 이벤트로 진입한다.
        """
        if self.game_finished:
            return

        transition_tile = Tile(kind="pod")
        self.open_pod(transition_tile)
        self.wait_until_logs_finished_for_modal()
        self.current_enemy = None
        self.current_tile = None
        self.run_after_logs(self.victory_ending)


    def enter_transition_pod_after_boss(self, next_floor: int) -> None:
        """
        보스 처치 후 등장하는 천사의 요람.
        요람 이용을 마치면 지정된 다음 층으로 진입한다.
        """
        if self.game_finished:
            return

        transition_tile = Tile(kind="pod")
        self.open_pod(transition_tile)
        self.wait_until_logs_finished_for_modal()

        self.log("요람이 완전히 부서지자, 심연의 아래쪽에서 새로운 층이 열립니다.", "system")
        self.log("천사는 다음 심연으로 빨려들어갑니다.", "system")

        self.angel.floor = next_floor
        self.mob_hate_kill_count = 0
        self.mob_hate_level = 0
        self.desire_corruption_spawned_floor = None
        self.reset_floor_action_declaration_state()
        self.dungeon = DungeonMap(self.angel.floor)
        self.initialize_stage6_floor_effects()
        self.initialize_stage7_floor_effects()
        self.current_enemy = None
        self.current_tile = None
        self.save_operation_state()

        self.log(f"천사가 {stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}로 하강했습니다.", "system")
        self.describe_current_area()
        self.update_status()
        self.refresh_focus_panel()

    def replace_final_pod_with_gate_if_used(self) -> None:
        """37층 요람 사용 이후 되돌아왔을 때 마지막 요람 대신 38층 게이트를 배치한다."""
        if self.angel.floor != 37 or not getattr(self, "final_boundary_pod_used", False):
            return
        for row in self.dungeon.grid:
            for tile in row:
                if tile.kind == "final_pod":
                    tile.kind = "gate"
                    tile.item = Item("심연 게이트", "gate", "세계와 심연의 마지막 경계로 내려가는 포탈.")
                    tile.enemy = None
                    tile.visited = False
                    return
        # 혹시 요람이 없다면 빈 칸 하나에 게이트를 보장한다.
        positions = self.dungeon._empty_positions()
        if positions:
            x, y = positions[0]
            tile = self.dungeon.grid[y][x]
            tile.kind = "gate"
            tile.item = Item("심연 게이트", "gate", "세계와 심연의 마지막 경계로 내려가는 포탈.")
            tile.enemy = None
            tile.visited = False

    def trigger_corruption_root(self, tile: Tile) -> None:
        """37층 고유 오브젝트: 침식의 뿌리."""
        self.log("심연의 침식이 가득찬 뿌리가 눈 앞에 있다. 이 뿌리를 받아들이면 천사의 침식도를 원하는 만큼 높일 수 있다.", "danger")
        value = simpledialog.askinteger(
            "침식의 뿌리",
            "증가시킬 침식도 수치를 입력하세요. (0~100)",
            minvalue=0,
            maxvalue=100,
            parent=self.root,
        )
        if value is None:
            self.log("천사는 침식의 뿌리에서 손을 거두었습니다.", "system")
            self.update_status()
            return

        self.angel.corruption += int(value)
        self.log(f"천사는 침식의 뿌리를 받아들였습니다. 침식도 +{int(value)}%.", "danger")
        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True
        self.update_status()
        self.check_game_over()


    def enter_final_boundary_pod(self, tile: Tile) -> None:
        """
        37층 마지막 천사의 요람.
        사용 종료 후 38층으로 이동하고 저장을 진행한다.
        """
        self.log("마지막 천사의 요람이 고요하게 열립니다.", "system")
        self.open_pod(tile)
        self.wait_until_logs_finished_for_modal()

        tile.kind = "empty"
        tile.item = None
        tile.enemy = None
        tile.visited = True

        self.log("마지막 천사의 요람이 닫히고, 세계와 심연의 마지막 경계가 열립니다.", "system")
        self.final_boundary_pod_used = True
        self.angel.floor = 38
        self.reset_floor_action_declaration_state()
        self.dungeon = DungeonMap(self.angel.floor)
        self.current_enemy = None
        self.current_tile = None
        self.save_operation_state()
        self.log("천사가 세계와 심연의 경계 B38로 이동했습니다.", "system")
        self.announce_new_floor_after_generation()
        self.update_status()
        self.refresh_focus_panel()


    def apply_relic_move_regen(self) -> None:
        """멈추는 것을 잊어버린 심장: 이동 시 파괴되지 않은 부위 하나를 소량 회복."""
        if not self.angel.has_relic_effect("relic_regen_on_move"):
            return

        candidates = [
            part for part in self.angel.parts.values()
            if not part.destroyed and part.hp < part.max_hp
        ]
        if not candidates:
            return

        target = random.choice(candidates)
        healed = target.repair(2)
        if healed > 0:
            self.log(f"성자의 잔재 반응: 멈추는 것을 잊어버린 심장이 {target.name} 부위를 {healed} 회복시켰습니다.")


    def apply_movement_corruption(self) -> None:
        """
        천사가 실제로 한 칸 이동할 때마다 카운트한다.
        6칸 이동마다 침식도 +1%.
        단, 36~38층 세계와 심연의 경계에서는 더 이상 침식도가 상승하지 않는다.
        """
        if 36 <= self.angel.floor <= 38:
            return

        self.angel.move_count_for_corruption += 1

        if self.angel.move_count_for_corruption >= 6:
            self.angel.move_count_for_corruption = 0
            self.angel.corruption += 1
            self.log("심연의 공기가 천사의 관절 사이로 스며듭니다.")
            self.log("이동 누적 침식 발생. 침식도 +1%.")

            if self.angel.corruption >= 70:
                self.log('천사: "걷는 것이 아닙니다. 아래쪽이 저를 끌어당깁니다. 아하하..."')
            elif self.angel.corruption >= 30:
                self.log('천사: "조금 더 걸으면 이곳의 길을 이해할 수 있을 것 같습니다. 후후..."')
            else:
                self.log('천사: "침식 반응이 증가했습니다. 아직 명령 수행에는 문제 없습니다."')


    def abyss_background_message(self) -> str:
        """층명 직후 출력되는 공간 배경 묘사."""
        if 36 <= self.angel.floor <= 38:
            messages = [
                "천사는 칠흑같은 어둠밖에 존재하지 않았던 심연의 깊숙한 곳에 진입했습니다.",
                "이 곳은 슬프고 고요한 세계. 종말을 맞이한 세계의 심상을 내비치는 곳입니다.",
                "천사는 인류를 구원하기 위해서 이 곳을 찾아내는 데 성공했습니다.",
                "세계의 근간이 되는 뿌리는 심연에 침식되어 바스러져 갑니다.",
            ]
            return "\n".join(messages)

        if 31 <= self.angel.floor <= 35:
            messages = [
                "뒤틀려버린 심연과 혼돈의 회랑입니다. 공간은 길처럼 이어지지만, 걸음마다 방향과 의미가 뒤섞입니다.",
                "깊고 어두운 회랑이 천사를 압박합니다. 고요한 심연은 아무 말도 하지 않지만, 계속해서 공간을 비틀고 있습니다.",
                "천사의 발소리만이 회랑에 울립니다. 그 소리는 몇 번이고 되돌아와, 천사가 지나온 길과 앞으로 갈 길을 뒤섞습니다.",
                "침식된 복도와 뒤틀린 문들이 서로를 삼키며 흐릅니다. 이곳에서는 깊이조차 제대로 된 방향을 잃었습니다.",
            ]
            return random.choice(messages)

        if 26 <= self.angel.floor <= 30:
            messages = [
                "분노와 오만이 폭주하는 심연입니다. 끓어오르는 붉은 열기와 금빛 자만이 심연 전체를 찢어발깁니다.",
                "분노의 포효와 오만한 선언들이 벽과 바닥 사이에서 끝없이 폭주하고 있습니다.",
                "이곳의 이형들은 스스로를 왕이라 믿고 있습니다. 심연은 그 오만을 먹고 더욱 난폭하게 들끓습니다.",
                "붉은 살기와 금빛 교만이 뒤엉켜 있습니다. 천사의 발밑에서 폭군들의 그림자가 서로를 짓밟습니다.",
            ]
            return random.choice(messages)

        if 21 <= self.angel.floor <= 25:
            messages = [
                "검은 회색의 심연입니다. 침묵한 죄업들이 바닥 아래로 가라앉아, 누구도 말하지 못한 판결처럼 천사의 발밑을 짓누릅니다.",
                "소리 없는 고해와 무너진 참회가 층 전체에 내려앉아 있습니다. 이곳의 어둠은 울지 않고, 다만 죄를 기억합니다.",
                "심연의 벽면에는 입을 잃은 죄인들의 손자국이 겹겹이 새겨져 있습니다. 그들은 아직도 자신이 저지른 일을 말하지 못합니다.",
                "침묵과 죄업이 가라앉은 심연입니다. 천사가 내딛는 걸음마다 오래된 판결문처럼 바닥이 낮게 떨립니다.",
            ]
            return random.choice(messages)

        if 16 <= self.angel.floor <= 20:
            messages = [
                "매우 어두운 진황색 심연입니다. 황흑색 탐욕의 덩어리들이 서로를 먹어치우며, 끝없는 허기가 공간 전체를 짓누릅니다.",
                "폭주하는 욕망이 몸부림치는 심연입니다. 벽과 바닥은 금빛으로 썩은 살처럼 번들거리며 무엇이든 삼키려 합니다.",
                "진황색 심연의 어둠이 탐식의 주둥이처럼 벌어져 있습니다. 이곳에서는 소유한 것조차 언젠가 먹이가 됩니다.",
                "욕망과 탐식이 서로를 물어뜯는 공간입니다. 천사의 몸과 보유한 피조차 심연의 허기 앞에서 미끼처럼 빛납니다.",
            ]
            return random.choice(messages)

        if 11 <= self.angel.floor <= 15:
            messages = [
                "매우 어두운 진녹색 심연입니다. 벽과 바닥은 질척한 고름처럼 꿈틀거리며, 어딘가에서 끊임없이 절규가 새어 나옵니다.",
                "부패와 질병의 냄새가 공기처럼 고여 있습니다. 천사의 장갑 사이로 진녹색 습기가 스며들며 통증 신호를 흔듭니다.",
                "썩어가는 기도와 병든 살점이 뒤섞인 심연입니다. 바닥은 질척이고, 벽은 고통을 앓는 폐처럼 들썩입니다.",
                "진녹색 어둠이 층 전체를 뒤덮고 있습니다. 이곳의 절규는 소리가 아니라 병처럼 천사의 내부로 번집니다.",
            ]
            return random.choice(messages)

        if 6 <= self.angel.floor <= 10:
            messages = [
                "어떠한 소망도 느껴지지 않는 진붉은 공간입니다. 탁한 붉은 심연이 조용히 맥동합니다.",
                "모든 기도와 염원이 허무가 되어 가라앉는 곳입니다. 벽에는 돌아오지 못한 목소리들이 붉게 엉겨 있습니다.",
                "소망이 사라진 자리에 검붉은 살점 같은 어둠이 돋아나 있습니다. 그 어둠은 아무도 부르지 않는 이름을 계속 되뇝니다.",
                "기도의 형태를 잃은 붉은 안개가 바닥을 기어 다닙니다. 천사의 발끝에 닿을 때마다 작은 저주처럼 흩어집니다.",
            ]
            return random.choice(messages)

        messages = [
            "창백한 어둠과 허무가 가득찬 심연입니다. 심연의 어둠이 꿈틀거리며 주변 모든 것에 달라붙고 얽혀갑니다.",
            "빛은 이곳에서 오래 버티지 못합니다. 벽과 바닥은 검은 숨을 내쉬며 천사의 윤곽을 더듬습니다.",
            "허무가 층 전체에 얇은 막처럼 깔려 있습니다. 그 아래에서 무언가가 천천히 움직이며 천사를 기다립니다.",
            "공간은 비어 있지 않습니다. 창백한 어둠이 살처럼 접히고, 보이지 않는 것들이 천사의 발소리를 기억합니다.",
            "심연은 깊이를 숨기지 않습니다. 다만 그 깊이 안에 무엇이 웅크리고 있는지만 끝까지 감춥니다.",
            "어둠은 축축하고 무겁습니다. 천사의 장갑과 날개깃 사이로 스며들어, 존재의 경계를 흐리게 만듭니다.",
        ]
        return random.choice(messages)


    def abyss_entry_message(self) -> str:
        """층 진입 시 출력되는 심연 묘사."""
        if 36 <= self.angel.floor <= 38:
            return "세계와 심연의 경계에 도착했습니다. 이곳은 최후의 전투를 앞둔 고요한 준비의 장소입니다."

        if self.angel.floor == 31:
            return "천사는 처음 보는 공간에 당도합니다. 이 곳은 깊고 어두운 회랑입니다. 고요한 심연이 무겁게 짓누르고, 오직 천사의 발소리만 들립니다. 계속해서 공간이 뒤틀리고 침식됩니다."

        if 31 <= self.angel.floor <= 35:
            messages = [
                "깊은 회랑은 천사의 발소리만을 되돌려줍니다. 벽과 바닥은 천천히 어긋나며 다른 공간으로 접혀 들어갑니다.",
                "심연은 고요하지만, 그 고요함 안쪽에서 모든 길이 뒤틀리고 있습니다.",
                "천사는 자신이 같은 복도를 몇 번이고 지나고 있는 듯한 착각을 느낍니다.",
                "회랑의 끝은 보이지만, 끝에 도달할수록 공간은 다시 시작점처럼 뒤섞입니다.",
            ]
            return random.choice(messages)

        if self.angel.floor == 26:
            return "분노와 오만이 폭주하는 심연. 천사는 끓어오르는 분노와 금빛 오만의 광기 속으로 가라앉습니다."

        if 26 <= self.angel.floor <= 30:
            messages = [
                "분노의 열기가 천사의 장갑 위로 들러붙습니다.",
                "오만한 이형들의 포효가 왕좌 없는 심연을 뒤흔듭니다.",
                "붉은 살기와 금빛 교만이 천사의 길을 가로막습니다.",
                "이 심연은 스스로를 왕이라 믿는 괴물들의 분노로 들끓고 있습니다.",
            ]
            return random.choice(messages)

        if self.angel.floor == 21:
            return "침묵한 죄업이 가라앉은 심연. 천사는 누구도 고해하지 못한 죄의 침묵 속으로 가라앉습니다."

        if 21 <= self.angel.floor <= 25:
            messages = [
                "말을 잃은 죄업들이 천사의 발목 아래로 가라앉습니다. 아무것도 울지 않지만, 모든 것이 기억하고 있습니다.",
                "검은 회색 침묵이 층 전체를 덮고 있습니다. 천사는 자신의 보고 음성이 멀리 사라지는 듯한 감각을 느낍니다.",
                "심연은 천사를 심판하지 않습니다. 다만 그녀가 지나가기를 기다리며, 이미 내려진 판결처럼 무겁게 침묵합니다.",
                "죄를 말하지 못한 자들의 비명 없는 고해가 벽과 바닥 사이에 잠겨 있습니다.",
            ]
            return random.choice(messages)

        if self.angel.floor == 16:
            return "폭주하는 욕망이 몸부림치는 심연. 천사는 매우 어두운 진황색 탐식의 허기 속으로 가라앉습니다."

        if 16 <= self.angel.floor <= 20:
            messages = [
                "황흑색 욕망이 천사의 발밑에서 끓어오릅니다. 모든 것이 서로를 원하고, 먹고, 잃어버립니다.",
                "먹어도 채워지지 않는 허기가 층 전체를 지배합니다. 천사는 자신이 가진 것들이 심연에 노출되는 감각을 느낍니다.",
                "진황색 심연은 천사의 소유와 피를 냄새 맡고 있습니다. 욕망의 주둥이들이 바닥 아래에서 벌어집니다.",
                "이곳의 어둠은 굶주림으로 이루어져 있습니다. 천사는 자신의 몸마저 탐식의 제단 위에 놓인 것처럼 느낍니다.",
            ]
            return random.choice(messages)

        if self.angel.floor == 11:
            return "부패와 질병이 절규하는 심연. 천사는 매우 어두운 진녹색 고통 속으로 가라앉습니다."

        if 11 <= self.angel.floor <= 15:
            messages = [
                "질척이는 진녹색 어둠이 천사의 발밑에서 터져나오고, 병든 절규가 벽면을 타고 흐릅니다.",
                "심연의 공기는 썩어가는 살점처럼 무겁습니다. 천사의 내부 센서가 이곳 전체를 하나의 질병으로 인식합니다.",
                "부패한 염원들이 고름처럼 천천히 흘러내립니다. 이 층의 고통은 몸 바깥이 아니라 안쪽에서부터 번집니다.",
                "진녹색 심연은 살아 있는 병소처럼 꿈틀거리며, 천사의 호흡과 관절 사이를 오염시키려 합니다.",
            ]
            return random.choice(messages)

        if self.angel.floor == 6:
            return "모든 기도와 염원이 허무가 되어 가라앉는 곳. 천사는 어떠한 기적도 희망도 없는 허무로 가라앉습니다."

        if 6 <= self.angel.floor <= 10:
            messages = [
                "붉은 허무가 천사의 발목을 적시고, 돌아오지 못한 기도들이 귓가에서 낮게 뒤엉킵니다.",
                "어디선가 누군가를 부르는 목소리가 들리지만, 그 이름은 끝내 완성되지 못합니다.",
                "진붉은 공간은 천사를 받아들이지 않습니다. 다만 그녀의 염원을 시험하듯 조용히 맥동합니다.",
                "심연의 벽면에서 손을 모은 자국들이 솟아났다 사라집니다. 그것들은 더 이상 기적을 기다리지 않습니다.",
            ]
            return random.choice(messages)

        messages = [
            "끈적한 어둠이 천사의 몸에 무겁게 달라붙어 짓누릅니다.",
            "허무가 천사의 발목을 붙잡고, 아래로 더 깊이 끌어당깁니다.",
            "검은 안개가 날개깃 사이에 스며들어 방향 감각을 흐리게 합니다.",
            "심연의 공기는 젖은 천처럼 천사의 얼굴과 팔다리에 들러붙습니다.",
            "어둠 저편에서 이름 없는 이형들이 천사의 하강을 기다리고 있습니다.",
            "가라앉는 허무의 심연은 천사를 받아들이듯 조용히 벌어집니다.",
            "벽도 바닥도 천천히 숨을 쉬며, 천사의 체온을 훔쳐갑니다.",
            "멀리서 오래된 기도와 짐승의 울음이 뒤섞여 들려옵니다.",
        ]
        return random.choice(messages)


    def apply_boundary_relic_transformation(self) -> None:
        """
        38층 진입 시 침묵하는 단죄의 칼날을 고유 잔재
        「인과율을 고정시키는 나선의 가시」로 변환한다.
        """
        if self.angel.floor != 38:
            return
        if getattr(self, "boundary_relic_transformed", False):
            return
        blade = self.angel.items.get("단죄하는 침묵의 칼날")
        if not blade:
            return

        del self.angel.items["단죄하는 침묵의 칼날"]
        thorn = make_unique_relic_item("인과율을 고정시키는 나선의 가시")
        self.angel.add_item(thorn)
        self.boundary_relic_transformed = True

        self.log("천사가 가지고 있던 침묵하는 단죄의 칼날은 뒤틀린 모양의 나선의 가시로 모습을 바꾼다.", "system")
        self.log('천사 : "어째서 이 무기가 이런 모습으로 변한 걸까요? 이유가 분명 있을 것이라고 생각됩니다."', "angel")
        self.log(f"고유 성자의 잔재 획득: {thorn.name}", "system")
        self.log(f"잔재 설명 : {thorn.description}", "system")


    def announce_new_floor_after_generation(self) -> None:
        """
        새 층 생성 직후 지역 분석을 출력한다.
        게이트가 시작 위치에 인접한 경우에도 이 흐름에서 감지된다.
        """
        self.apply_boundary_relic_transformation()
        self.describe_current_area()


    def describe_current_area(self) -> None:
        self.start_log_turn()
        if self.game_finished: return
        self.log("")
        self.log(f"[{stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}]")
        self.log(self.abyss_background_message())
        self.log(self.abyss_entry_message())
        self.log("[지역 분석]")
        if 36 <= self.angel.floor <= 38:
            hints = [
                "세계의 근간이 되는 뿌리가 심연과 뒤엉켜 조용히 흔들리고 있습니다.",
                "이곳의 어둠은 더 이상 천사를 침식하지 않습니다. 다만 마지막 선택을 기다리고 있습니다.",
                "칠흑같은 고요 속에서 천사의 눈물로 이어지는 미약한 반응이 느껴집니다.",
                "종말을 맞이한 세계의 심상이 이 공간 전체에 슬프게 가라앉아 있습니다.",
            ]
        elif 31 <= self.angel.floor <= 35:
            hints = [
                "공간이 계속해서 뒤틀리고 있습니다. 오래 머무르면 무엇을 잃을지 알 수 없습니다.",
                "심연 관측장치는 이 층의 게이트가 아니라 문에 매달린 죄인의 위치를 가리킬 것입니다.",
            ]
        elif 26 <= self.angel.floor <= 30:
            hints = [
                "분노와 오만의 열기가 이형들의 육체를 비정상적으로 부풀리고 있습니다.",
                "넘쳐흐르는 분노와 오만의 도가니가 심연 어딘가에서 끓고 있습니다.",
            ]
        elif 21 <= self.angel.floor <= 25:
            hints = [
                "침묵한 죄업의 흔적들이 바닥 아래에서 천사를 올려다보고 있습니다.",
                "검은 회색의 심연이 말 없는 판결처럼 천사의 주위를 짓누릅니다.",
            ]
        elif 16 <= self.angel.floor <= 20:
            hints = [
                "넘쳐흐르는 탐욕의 덩어리들이 서로를 물어뜯고 있습니다.",
                "황흑색의 심연이 주체할 수 없는 욕망을 내뿜습니다.",
            ]
        elif 11 <= self.angel.floor <= 15:
            hints = [
                "피와 썩은 살점, 고름과 내장이 바닥과 벽에서 터져나오며 꿈틀거립니다.",
                "강력한 오염의 독기가 천사의 몸에 스며듭니다.",
            ]
        elif 6 <= self.angel.floor <= 10:
            hints = [
                "검붉은 살덩이들이 아주 낮은 목소리로 웅얼거립니다.",
                "단지 누군가를 무의미하게 저주하는 어리석음만이 느껴집니다.",
                "기도문처럼 보이는 흔적들이 바닥에 말라붙어 있습니다.",
                "어디에도 기적의 반응은 없습니다. 남은 것은 붉은 맥동뿐입니다.",
                "천사의 통신선 너머로도 잠시 붉은 정적이 스며듭니다.",
            ]
        else:
            hints = ["젖은 금속 냄새가 납니다.", "날개가 아주 약하게 떨립니다.", "벽 너머에서 이를 가는 소리가 들립니다.", "희미한 백색 반응이 감지됩니다.", "공간이 접히는 소리가 납니다.", "복도 끝이 위인지 아래인지 구분되지 않습니다."]
        for hint in random.sample(hints, k=min(2, len(hints))):
            self.log("- " + hint)
        self.describe_nearby_dangers()


    def describe_nearby_dangers(self) -> None:
        """
        날개 감지.
        위험요소는 종류와 방향을 숨기고 존재만 알린다.
        단, 다음 층으로 넘어가는 게이트는 방향을 알려준다.

        주의:
        - 게이트 감지도 날개 감지 계통이다.
        - 따라서 날개가 파괴되어 있으면 위험요소와 게이트 모두 감지하지 않는다.
        """
        adjacent = self.dungeon.get_adjacent_tiles()
        wing = self.angel.parts["날개"]
        if wing.destroyed:
            return

        danger_exists = any(
            tile.kind in ("trap", "mob", "enhanced_mob", "elite", "boss") or (tile.kind == "hate_pulse" and self.is_hate_pulse_active())
            for tile in adjacent.values()
        )

        if danger_exists:
            self.log("천사 : 날개가 조금씩 떨리고 있다. 근처에 위험요소가 있습니다.", "warning")

        boss_dirs = [
            direction
            for direction, tile in adjacent.items()
            if tile.kind == "boss"
        ]
        if boss_dirs:
            self.log("[WARNING!] 비정상적으로 높은 심연침식도가 느껴집니다. 주의해야합니다!", "danger")

        gate_dirs = [
            direction
            for direction, tile in adjacent.items()
            if tile.kind in ("gate", "stairs")
        ]
        if gate_dirs:
            directions_text = ", ".join(gate_dirs)
            self.log(f"다음 심연이 이끄는 힘이 느껴집니다. {directions_text} 방향에서 게이트 반응이 감지됩니다.", "system")

        pod_dirs = [
            direction
            for direction, tile in adjacent.items()
            if tile.kind in ("pod", "final_pod")
        ]
        if pod_dirs:
            directions_text = ", ".join(pod_dirs)
            self.log(f"천사를 정비할 수 있는 요람 반응이 느껴집니다. {directions_text} 방향에서 천사의 요람 반응이 감지됩니다.", "system")


    def read_scattered_clue(self, tile: Tile) -> None:
        """심연에 흩어진 단서. 스테이지별 특수패턴/기믹 힌트를 출력한다."""
        clue_ids = self.scattered_clue_ids_for_floor(self.angel.floor)
        archive = self.scattered_clue_archive()
        read_ids = getattr(self, "read_scattered_clue_ids", set())

        unread_ids = [clue_id for clue_id in clue_ids if clue_id not in read_ids]
        if unread_ids:
            clue_id = random.choice(unread_ids)
        else:
            clue_id = random.choice(clue_ids)

        name, clue = archive[clue_id]

        if not hasattr(self, "read_scattered_clue_ids"):
            self.read_scattered_clue_ids = set()
        self.read_scattered_clue_ids.add(clue_id)

        # 구버전 세이브 호환용 이름 기반 기록도 함께 유지한다.
        if not hasattr(self, "read_scattered_clues"):
            self.read_scattered_clues = set()
        self.read_scattered_clues.add(name)

        self.log("")
        self.log("심연의 흩어진 단서가 천사의 눈 앞에 내려앉는다. 천사는 이를 읽어본다", "system")
        self.log(f"[심연의 단서 #{clue_id:03d}] {name}", "system")
        self.log(clue, "system")
        tile.kind = "empty"
        tile.item = None
        tile.visited = True
        self.update_status()


    def read_memory_fragment(self, tile: Tile) -> None:
        """가라앉은 기억의 단편. 층별 고정 세계관 텍스트를 출력한다."""
        archive = self.memory_fragment_archive()
        fragment_id = self.angel.floor
        text = archive.get(fragment_id)

        if not hasattr(self, "read_memory_fragment_ids"):
            self.read_memory_fragment_ids = set()

        self.log("")
        self.log("천사는 심연속에 가라앉아 있는 기억의 단편을 발견합니다. 그녀는 이것을 읽어봅니다.", "system")
        if text:
            self.read_memory_fragment_ids.add(fragment_id)
            self.log(f"[기억의 단편 #{fragment_id:03d}]", "system")
            self.log(text, "system")
        else:
            self.log("이 층의 기억은 아직 가라앉아 있을 뿐, 천사에게 닿지 않았습니다.", "system")

        tile.kind = "empty"
        tile.item = None
        tile.visited = True
        self.update_status()


    def read_evil_knowledge(self, tile: Tile) -> None:
        self.log("")
        self.log("사악한 지식이 새겨진 검은 판을 발견했습니다.")
        self.run_after_logs(lambda: self.resolve_evil_knowledge_choice(tile))


    def resolve_evil_knowledge_choice(self, tile: Tile) -> None:
        """사악한 지식 발견 문구가 출력된 뒤 확인창을 띄우고 처리한다."""
        if getattr(self, "auto_progress_active", False):
            read = False
        else:
            read = self.ask_yesno_top(
                "사악한 지식",
                "읽으면 침식도가 1% 상승합니다. 대신 해당 층 엘리트/보스 이형의 정체와 약점 정보를 얻습니다. 읽겠습니까?"
            )
        if not read:
            self.log("오퍼레이터는 사악한 지식을 무시하라고 명령했습니다.")
            return

        self.angel.corruption += 1
        self.log("사악한 지식을 읽었습니다. 침식도 +1%.")

        floor_info: Dict[str, Dict[str, str]] = {}

        elites = []
        for row in self.dungeon.grid:
            for candidate_tile in row:
                if candidate_tile.kind == "elite" and candidate_tile.enemy and candidate_tile.enemy.rank == "elite":
                    elites.append(candidate_tile.enemy)

        if elites:
            self.log("검은 문장이 천사의 머리 안쪽으로 흘러듭니다.")
            elite_limit = 2 if 21 <= self.angel.floor <= 25 else 1
            for index, elite in enumerate(elites[:elite_limit], start=1):
                label = "엘리트" if index == 1 else f"엘리트 {index}"
                self.log(f"“{elite.name}.”")
                self.log(f"“그것은 {elite.weak_part}에 진실을 숨기고, {elite.weakness_attr} 앞에서 벌어진다.”")
                self.log(f"획득 정보: {label} 정체 — {elite.name}")
                self.log(f"획득 정보: {label} 약점 속성 — {elite.weakness_attr}")
                self.log(f"획득 정보: {label} 약점 부위 — {elite.weak_part}")
                self.log(f"획득 정보: {label} 내성 속성 — {elite.resist_attr}")
                key = "elite" if index == 1 else f"elite_{index}"
                floor_info[key] = {
                    "name": elite.name,
                    "weakness_attr": elite.weakness_attr,
                    "weak_part": elite.weak_part,
                    "resist_attr": elite.resist_attr,
                }

        boss = self.dungeon._find_first_enemy("boss")
        if boss:
            self.log(f"“{boss.name}.”")
            self.log(f"“그것은 {boss.weak_part}에 가라앉아 있으며, {boss.weakness_attr} 앞에서 무너진다.”")
            self.log(f"획득 정보: 보스 정체 — {boss.name}")
            self.log(f"획득 정보: 보스 약점 속성 — {boss.weakness_attr}")
            self.log(f"획득 정보: 보스 약점 부위 — {boss.weak_part}")
            self.log(f"획득 정보: 보스 내성 속성 — {boss.resist_attr}")
            floor_info["boss"] = {
                "name": boss.name,
                "weakness_attr": boss.weakness_attr,
                "weak_part": boss.weak_part,
                "resist_attr": boss.resist_attr,
            }

        if not floor_info:
            self.log("이 층에는 기록할 강적의 정보가 없습니다. 지식은 천사의 안쪽에서 헛돌았습니다.")
        else:
            self.known_enemy_info[self.angel.floor] = floor_info

        tile.kind = "empty"
        tile.item = None
        self.update_status()


    def make_drop_reward_item(self) -> Item:
        """
        아이템 오브젝트와 mob 처치 드롭 이벤트 공통 보상.
        60% 회복 아이템 / 30% 강화 파츠 / 8% 침식 강화 파츠 / 2% 성자의 잔재.
        회복 아이템 구간에서는 수복액 65% / 재활성 수복핵 25% / 바스러져버린 염원 10%.
        """
        roll = random.random()
        if roll < 0.60:
            # 회복/사용 아이템 구간.
            # 수복액 65%, 재활성 수복핵 25%, 바스러져버린 염원 10%.
            return make_repair_item(floor=self.angel.floor)
        if roll < 0.90:
            return make_enhance_item(corrupted=False)
        if roll < 0.98:
            return make_enhance_item(corrupted=True)
        return make_relic_item()


    def make_elite_reward_item(self) -> Item:
        """
        엘리트 처치 보상.
        40% 강화 파츠 / 30% 침식 강화 파츠 / 30% 성자의 잔재.
        """
        roll = random.random()
        if roll < 0.40:
            return make_enhance_item(corrupted=False)
        if roll < 0.70:
            return make_enhance_item(corrupted=True)
        return make_relic_item()
