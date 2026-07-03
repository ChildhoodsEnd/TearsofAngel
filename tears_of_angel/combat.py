"""
전투 처리 모듈. 자동전투, 집중전투, 피해 계산, 상태이상, 적 공격 로그를 담당한다.
"""

from __future__ import annotations

import random
import tkinter as tk
from tkinter import messagebox, simpledialog
from typing import Dict, List, Optional, Tuple

from .constants import ATTRIBUTES, BODY_PART_NAMES, DIRECTIONS, EQUIP_SLOTS, WEAK_PARTS, max_implemented_floor, stage_name_for_floor
from .dungeon import DungeonMap
from .factories import (
    make_bomb_item,
    make_corrupt_part_item,
    make_enemy,
    make_enhance_item,
    make_relic_item,
    make_relic_item_by_tier,
    make_deep_abyss_heart,
    make_repair_item,
)
from .models import Angel, Enemy, Item, Tile

class CombatMixin:
    def attribute_multiplier(self, attr: str, enemy: Enemy) -> float:
        if getattr(enemy, "is_angel_shadow", False):
            return 1.0
        if attr == "무속성": return 1.0
        if attr == enemy.weakness_attr: return 2.0
        if attr == enemy.resist_attr: return 0.5
        return 1.0


    def choose_active_weapon_attribute(self) -> str:
        attrs = []
        if not self.angel.parts["왼팔"].destroyed:
            attrs.append(self.angel.equipment["왼손"].attribute)
        if not self.angel.parts["오른팔"].destroyed:
            attrs.append(self.angel.equipment["오른손"].attribute)
        if not attrs: return "무속성"
        return random.choice(attrs)


    def calc_hit_success(self, attacker_accuracy: float, defender_evasion: float) -> bool:
        """
        공격 성공 확률 = 공격 대상의 명중률 - 방어 대상의 회피율.
        최종값은 0%~100% 범위로만 보정한다. 명중률 상한은 두지 않는다.
        """
        hit_chance = max(0.0, min(1.0, attacker_accuracy - defender_evasion))
        return random.random() <= hit_chance


    def calc_final_damage(self, attacker_attack: int, defender_defense: int,
                          crit_rate: float, crit_damage: float) -> Tuple[int, bool]:
        """
        최종 데미지 = 공격 대상의 공격력 - 방어 대상의 방어력.
        최종 데미지가 발생할 때, 크리티컬 확률에 따라
        최종 데미지 x 크리티컬 데미지 배율을 적용한다.

        게임 진행이 막히지 않도록 최종 데미지는 최소 1로 보정한다.
        """
        final_damage = max(1, int(attacker_attack - defender_defense))
        is_crit = random.random() <= crit_rate
        if is_crit:
            final_damage = max(1, int(final_damage * crit_damage))
        return final_damage, is_crit


    def mob_hate_multiplier_for_floor(self) -> float:
        """
        이형의 증오 단계별 선형 강화 배율.
        1단계 x1.1, 2단계 x1.2, 3단계 x1.3, 4단계 x1.4...
        복리 계산하지 않는다.
        """
        return 1.0 + 0.1 * max(0, getattr(self, "mob_hate_level", 0))

    def current_mob_hate_multiplier(self) -> float:
        """현재 층의 이형의 증오 강화 배율."""
        return self.mob_hate_multiplier_for_floor()

    def remember_mob_hate_base_stats(self, enemy: Enemy) -> None:
        """이형의 증오 적용 기준이 되는 원본 스펙을 적 객체에 보존한다."""
        if not hasattr(enemy, "mob_hate_base_max_hp"):
            enemy.mob_hate_base_max_hp = enemy.max_hp
        if not hasattr(enemy, "mob_hate_base_attack"):
            enemy.mob_hate_base_attack = enemy.attack

    def apply_mob_hate_to_enemy(self, enemy: Enemy) -> None:
        """새로 생성되는 mob에게 현재 이형의 증오 강화 배율을 적용한다."""
        if enemy.rank != "mob":
            return

        self.remember_mob_hate_base_stats(enemy)
        multiplier = self.current_mob_hate_multiplier()
        if multiplier <= 1.0:
            return

        base_max_hp = max(1, int(getattr(enemy, "mob_hate_base_max_hp", enemy.max_hp)))
        base_attack = max(1, int(getattr(enemy, "mob_hate_base_attack", enemy.attack)))
        enemy.max_hp = max(1, int(base_max_hp * multiplier))
        enemy.hp = enemy.max_hp
        enemy.attack = max(1, int(base_attack * multiplier))

    def strengthen_existing_mobs_by_hate(self) -> None:
        """이형의 증오 단계가 오를 때 현재 맵에 남아 있는 mob를 기준 스펙 대비 선형 강화한다."""
        multiplier = self.current_mob_hate_multiplier()
        for row in self.dungeon.grid:
            for tile in row:
                enemy = tile.enemy
                if tile.kind == "mob" and enemy and enemy.rank == "mob":
                    self.remember_mob_hate_base_stats(enemy)
                    base_max_hp = max(1, int(getattr(enemy, "mob_hate_base_max_hp", enemy.max_hp)))
                    base_attack = max(1, int(getattr(enemy, "mob_hate_base_attack", enemy.attack)))
                    old_max_hp = enemy.max_hp
                    old_hp = enemy.hp
                    enemy.max_hp = max(1, int(base_max_hp * multiplier))
                    enemy.hp = min(enemy.max_hp, max(1, int(old_hp * enemy.max_hp / max(1, old_max_hp))))
                    enemy.attack = max(1, int(base_attack * multiplier))

    def register_mob_kill_for_hate(self) -> None:
        """
        이형의 증오.
        같은 층에서 mob를 일정 횟수 이상 처치하면 mob의 HP/공격력이 누적 강화된다.
        다음 층으로 내려가면 초기화된다.
        """
        self.mob_hate_kill_count += 1
        if self.mob_hate_kill_count >= self.mob_hate_threshold:
            self.mob_hate_kill_count = 0
            self.mob_hate_level += 1
            self.log("경고 : 이형의 증오가 더 강해졌습니다.", "danger")
            self.strengthen_existing_mobs_by_hate()

    def auto_combat(self, enemy: Enemy) -> None:
        """
        mob 자동전투.
        로그가 한 번에 쏟아지지 않도록 0.5초 간격으로 행동 단위를 처리한다.
        """
        if self.auto_combat_active:
            self.log("이미 자동전투가 진행 중입니다.")
            return

        self.auto_combat_active = True
        self.log("[자동전투 개시]")
        self.update_status()
        self.root.after(500, lambda: self.auto_combat_step(enemy, 1, "tick"))


    def auto_combat_step(self, enemy: Enemy, round_no: int, phase: str) -> None:
        """자동전투를 0.5초 단위로 진행한다."""
        if self.game_finished:
            self.auto_combat_active = False
            return

        if enemy.hp <= 0:
            self.finish_auto_combat(enemy)
            return

        if self.angel.is_game_over():
            self.auto_combat_active = False
            self.check_game_over()
            self.update_status()
            return

        if round_no > 20:
            self.log("전투가 길어져 천사가 강제로 거리를 벌렸습니다.")
            self.auto_combat_active = False
            self.update_status()
            return

        if phase == "tick":
            self.apply_action_status_tick()
            if self.check_game_over():
                self.auto_combat_active = False
                self.update_status()
                return

            if self.paralysis_blocks_action():
                self.root.after(500, lambda: self.auto_combat_step(enemy, round_no, "enemy"))
            else:
                self.root.after(500, lambda: self.auto_combat_step(enemy, round_no, "angel"))
            return

        if phase == "angel":
            attr = self.choose_active_weapon_attribute()
            self.angel_attack(enemy, attr, random.choice(WEAK_PARTS), auto=True)
            self.update_status()

            if enemy.hp <= 0:
                self.root.after(500, lambda: self.finish_auto_combat(enemy))
            else:
                self.root.after(500, lambda: self.auto_combat_step(enemy, round_no, "enemy"))
            return

        if phase == "enemy":
            self.enemy_turn(enemy)
            self.update_status()

            if self.check_game_over():
                self.auto_combat_active = False
                self.update_status()
                return

            self.root.after(500, lambda: self.auto_combat_step(enemy, round_no + 1, "tick"))
            return


    def apply_aberrant_devourer_relic(self) -> None:
        """성자의 잔재: 이형섭식기관. 일반 이형 처치 시 비파괴 부위 하나를 최대 내구도 10% 회복."""
        if not self.angel.has_relic_effect("relic_aberrant_devourer"):
            return

        candidates = [
            part for part in self.angel.parts.values()
            if not part.destroyed and part.hp < part.max_hp
        ]
        if not candidates:
            return

        target = random.choice(candidates)
        heal_amount = max(1, int(target.max_hp * 0.10))
        healed = target.repair(heal_amount)
        if healed > 0:
            self.log(f"성자의 잔재 반응: 이형섭식기관이 {target.name} 부위를 {healed} 회복시켰습니다.", "system")


    def finish_auto_combat(self, enemy: Enemy) -> None:
        """mob 자동전투 종료 처리."""
        if enemy.hp <= 0:
            self.log(f"{enemy.name} 격파.")
            self.log(f'천사: "{self.angel.victory_quote(enemy.rank)}"', "angel")
            self.register_mob_kill_for_hate()
            self.apply_aberrant_devourer_relic()
            blood_gain = random.randint(3, 7) + self.angel.floor
            if getattr(enemy, "is_enhanced_mob", False):
                blood_gain *= 2
            self.angel.aberrant_blood += blood_gain
            self.log(f"화폐 획득: 이형의 피 +{blood_gain}")

            drop_chance = 0.35 + self.angel.relic_stat_bonus("item_drop_rate")
            drop_chance = min(0.95, drop_chance)
            if self.angel.has_relic_effect("relic_item_drop_up"):
                self.log("성자의 잔재 반응: 갈망하는 자의 염원이 전리품의 흔적을 끌어당깁니다.", "system")

            if random.random() < drop_chance:
                loot = self.make_drop_reward_item()
                self.angel.add_item(loot)
                if loot.kind == "relic":
                    self.log(f"성자의 잔재 획득: {loot.name}", "system")
                    self.log(f"성물 설명 : {loot.description}")
                else:
                    self.log(f"전리품 획득: {loot.name}", "system")
                    self.log(f"설명 : {loot.description}")
            else:
                self.log("이형의 잔해는 피 외에는 아무것도 남기지 않았습니다.")

            x, y = self.dungeon.player_pos
            current_tile = self.dungeon.grid[y][x]
            if current_tile.enemy == enemy:
                current_tile.kind = "empty"
                current_tile.enemy = None
                current_tile.item = None
                current_tile.visited = True

            if getattr(enemy, "is_enhanced_mob", False):
                self.log("폭주하던 이형의 잔해는 다시 태어나지 못하고 심연 속으로 가라앉았습니다.", "system")
            else:
                self.spawn_mob_random()
                self.log("어딘가에서 새로운 이형이 젖은 소리와 함께 다시 태어났습니다.")

        self.auto_combat_active = False
        if not self.current_enemy and not self.game_finished:
            self.describe_nearby_dangers()
        self.update_status()


    def spawn_mob_random(self) -> None:
        """mob 처치 후 현재 위치가 아닌 랜덤한 빈 칸에 mob를 다시 생성한다."""
        current_pos = tuple(self.dungeon.player_pos)
        positions = [
            pos for pos in self.dungeon._empty_positions()
            if pos != current_pos
        ]
        if not positions:
            return

        x, y = random.choice(positions)
        tile = self.dungeon.grid[y][x]
        tile.kind = "mob"
        tile.enemy = make_enemy("mob", self.angel.floor)
        self.apply_mob_hate_to_enemy(tile.enemy)
        tile.item = None


    def use_bomb_in_combat(self, enemy: Enemy) -> bool:
        """엘리트/보스전에서 속성 오버드라이브을 사용한다. 반드시 명중한다."""
        overdrives = [item for item in self.angel.items.values() if item.kind == "overdrive"]
        if not bombs:
            self.show_info_top("오버드라이브 없음", "사용 가능한 속성 오버드라이브이 없습니다.")
            return False

        text = "\n".join([
            f"{idx+1}. {item.name} x{item.count} - {item.description}"
            for idx, item in enumerate(bombs)
        ])
        choice = self.ask_integer_top("오버드라이브 선택", text + "\n\n번호를 입력하세요.")
        if choice is None or choice < 1 or choice > len(bombs):
            return False

        item = bombs[choice - 1]
        attr_mult = self.attribute_multiplier(item.attribute, enemy)
        base_damage = max(1, int(self.angel.attack * 1.5))
        damage = max(1, int(base_damage * attr_mult))
        enemy.hp = max(0, enemy.hp - damage)
        self.angel.consume_item(item.name)

        self.log(f"{item.name} 발동. {item.attribute} 오버드라이브 피해 {damage}. 적 HP {enemy.hp}/{enemy.max_hp}")
        if attr_mult == 2.0:
            self.log("천사의 강한 의지가 이형체를 완벽하게 꿰뚫어버립니다!")
        elif attr_mult == 0.5:
            self.log("오버드라이브 속성이 내성에 막혔습니다. 피해 반감.")
        self.log('천사: "맞았습니다. 저건 피할 수 없군요."')
        return True


    def surrender_from_focus_combat(self, enemy: Enemy, win: Optional[tk.Toplevel] = None) -> None:
        """
        집중전투: 굴복하기.
        현재 파괴되지 않은 팔/다리/날개 중 하나를 파괴하고,
        침식도 +10%, 전투에서 100% 도주.
        """
        candidates = [
            part_name for part_name in ["왼팔", "오른팔", "왼쪽다리", "오른쪽다리", "날개"]
            if not self.angel.parts[part_name].destroyed
        ]

        if not candidates:
            self.show_info_top("굴복 불가", "천사는 굴복도 할 수 없는 몸이다.")
            return

        confirm = self.ask_yesno_top(
            "굴복하기",
            "천사는 이형의 괴이에 굴복합니다.\n"
            "현재 남아 있는 팔/다리/날개 중 하나가 파괴되고, 침식도 +10%.\n"
            "대신 전투에서 반드시 이탈합니다.\n\n"
            "정말 굴복하시겠습니까?"
        )
        if not confirm:
            return

        target = random.choice(candidates)
        self.angel.parts[target].destroy()
        self.angel.corruption += 10

        self.log("천사는 이형의 괴이에 굴복했다. 그녀는 살아남기 위해 이형에게 몸을 바쳤다.")
        self.log('천사: "굴욕적입니다.... 하지만, 어쩔 수 없었습니다."')
        self.log(f"굴복의 대가로 {target} 부위가 파괴되었습니다.")
        self.log(self.destroyed_part_log(target))
        self.log("침식도 +10%.")
        self.log("천사가 집중전투에서 이탈했습니다.")

        self.escape_from_chasing_elite_if_needed(enemy)
        self.current_enemy = None
        self.current_tile = None
        self.resist_counter_damage_multiplier = 1.0
        self.update_status()
        self.check_game_over()
        if win is not None:
            win.destroy()


    def manual_combat_window(self) -> None:
        """구버전 팝업 집중전투창은 사용하지 않는다. 메인 UI의 집중전투 패널을 갱신한다."""
        self.refresh_focus_panel()


    def angel_attack(self, enemy: Enemy, attr: str, target_part: str, auto: bool, damage_multiplier: float = 1.0, block_damage: bool = False, suppress_resist_penalty: bool = False, ignore_hit: bool = False) -> int:
        # 양팔이 모두 파괴되면 일반적으로 공격할 수 없다.
        # 단, 특정 성자의 잔재가 조건을 만족하면 공격 가능.
        if self.angel.parts["왼팔"].destroyed and self.angel.parts["오른팔"].destroyed:
            if self.angel.can_attack_without_arms():
                self.log("성자의 잔재가 파괴된 팔의 공백을 대신 움직입니다.")
                if self.angel.has_relic_effect("relic_fairy_nest") and not self.angel.parts["날개"].destroyed:
                    self.log("요정의 둥지가 날개깃 사이에서 빛나며 공격 궤적을 대신 엮습니다.")
                elif self.angel.has_relic_effect("relic_unfading_skull") and not self.angel.parts["머리"].destroyed:
                    self.log("꺼지지 않는 혼이 담긴 두개골이 천사의 의지를 공격으로 밀어냅니다.")
            else:
                self.log("천사는 공격하려 했지만, 사용할 수 있는 팔이 없습니다.")
                self.log('천사: "팔이 없습니다. 공격 명령을 수행할 수 없습니다."')
                return 0

        # 공격 성공 확률 = 천사 명중률 - 적 회피율
        # 단, 특수 전조 파훼를 위해 선언한 공격/브레이크는 빗나가지 않는다.
        if not ignore_hit and not self.calc_hit_success(self.angel.accuracy, enemy.evasion):
            self.log("천사의 공격이 빗나갔습니다.")
            return 0
        if ignore_hit:
            self.log("[전조 대응] 천사의 대응 공격은 빗나가지 않습니다.", "system")

        if "공격 실패" in self.angel.statuses:
            self.angel.statuses["공격 실패"] -= 1
            if random.random() < 0.50:
                self.log("[공격 실패] 인과율이 어긋나 천사의 공격이 비틀려버렸습니다. 피해를 주지 못했습니다.", "danger")
                if self.angel.statuses.get("공격 실패", 0) <= 0:
                    del self.angel.statuses["공격 실패"]
                    self.log("[상태 회복] 공격 실패 상태가 해제되었습니다.", "system")
                return 0
            if self.angel.statuses.get("공격 실패", 0) <= 0:
                del self.angel.statuses["공격 실패"]
                self.log("[상태 회복] 공격 실패 상태가 해제되었습니다.", "system")

        # 최종 데미지 = 천사 공격력 - 적 방어력
        base_damage, crit = self.calc_final_damage(
            self.angel.attack,
            enemy.defense,
            self.angel.crit_rate,
            self.angel.crit_damage,
        )

        attr_mult = self.attribute_multiplier(attr, enemy)

        # 천사의 그림자는 약점 부위/약점 속성이 없는 대신 모든 부위에 피해가 1.2배로 들어간다.
        if getattr(enemy, "is_angel_shadow", False):
            part_mult = 1.2
        # 엘리트/보스는 약점 부위가 아니면 피해가 크게 감소한다.
        elif enemy.rank in ("elite", "boss"):
            part_mult = 1.0 if target_part == enemy.weak_part else 0.35
        else:
            part_mult = 1.0

        damage = max(1, int(base_damage * attr_mult * part_mult))

        # 성자의 잔재: 속성 추가 오버드라이브 피해
        bonus_damage_total = 0
        bonus_damage_logs = []
        for relic in self.angel.relic_bonus_damage_items():
            relic_mult = self.attribute_multiplier(relic.attribute, enemy)
            relic_damage = max(1, int(relic.fixed_damage * relic_mult))
            bonus_damage_total += relic_damage
            bonus_damage_logs.append(f"{relic.name} {relic.attribute} 추가 피해 {relic_damage}")

        total_damage = max(1, int((damage + bonus_damage_total) * damage_multiplier))
        if block_damage:
            enemy.pattern_buffer_damage = total_damage
        else:
            enemy.hp = max(0, enemy.hp - total_damage)

        mode = "자동" if auto else "수동"
        if block_damage:
            self.log(f"[{mode} 공격] {attr} / {target_part} 공격. 피해 {total_damage}만큼의 충격이 발생했지만, 이형의 저항에 흡수됩니다. 적 HP {enemy.hp}/{enemy.max_hp}")
        else:
            self.log(f"[{mode} 공격] {attr} / {target_part} 공격. 피해 {total_damage}. 적 HP {enemy.hp}/{enemy.max_hp}")
        if bonus_damage_logs:
            self.log("성자의 잔재 반응: " + " / ".join(bonus_damage_logs))

        if crit:
            self.log(f"치명타 발생. 크리티컬 데미지 배율 {self.angel.crit_damage:.2f}x 적용.")

        if attr_mult == 2.0:
            self.log("약점 속성 적중. 피해 2배.")
        elif attr_mult == 0.5:
            self.log("내성 속성입니다. 피해가 반감되었습니다.")
            if enemy.rank in ("elite", "boss") and not auto and not suppress_resist_penalty:
                self.resist_counter_damage_multiplier = 1.5
                self.log("내성 반동. 다음 적 반격 피해가 1.5배로 증가합니다.", "danger")

        if enemy.rank in ("elite", "boss") and target_part != enemy.weak_part:
            self.log("유효 부위를 벗어났습니다. 피해가 크게 감소했습니다.")
        elif enemy.rank in ("elite", "boss") and target_part == enemy.weak_part:
            self.log("약점 부위 적중. 적의 내부 구조가 무너집니다.")

        return total_damage


    def elite_pattern_name(self, pattern_id: str) -> str:
        names = {
            "grasping_clutch": "죄어오는 손아귀",
            "thrashing_death_cry": "몸부림치는 단말마",
            "wounded_beast_resistance": "상처입은 짐승의 저항",
            "purity_corruption": "순수를 좀먹는 부패",
            "return_to_void": "모든 것은 허무로 되돌아가는가?",
            "trampling_malice": "짓밟는 자의 악의",
            "lament_of_grief": "비탄에 빠진 자들의 탄식",
        }
        return names.get(pattern_id, "알 수 없는 패턴")

    def elite_pattern_warning_text(self, enemy: Enemy, pattern_id: str, pattern_name: str) -> str:
        """상위 이형체 공용 3턴 패턴별 전조 문구."""
        if pattern_id == "wounded_beast_resistance":
            return (
                f"{pattern_name}이/가 천사를 엄습한다.\n"
                "이형은 공격하지 않고 몸을 움츠린 채, 천사의 힘을 받아 삼키려 하고 있다."
            )
        if pattern_id == "return_to_void":
            return (
                f"{pattern_name}이/가 천사를 엄습한다.\n"
                "이형의 상처가 검은 공허 속으로 되감기고 있습니다. 허무가 그 육체를 처음의 어둠으로 돌려보내려 합니다."
            )
        if pattern_id == "trampling_malice":
            return (
                f"{pattern_name}이/가 천사를 엄습한다.\n"
                "짓밟힌 자들의 악의가 이형의 발밑에 고입니다. 다음 공격부터 그 악의는 두 번 내려찍힐 것입니다."
            )
        if pattern_id == "lament_of_grief":
            return (
                f"{pattern_name}이/가 천사를 엄습한다.\n"
                "비탄에 잠긴 목소리들이 천사의 몸을 부르고 있습니다. 탄식은 가장 멀쩡한 부위를 죽음 직전까지 끌어내리려 합니다."
            )
        return f"{enemy.name}이/가 꿈틀거리며 천사를 향한 악의를 내비치고 있습니다. {pattern_name}이/가 천사를 엄습한다."

    def prepare_elite_pattern_warning(self, enemy: Enemy) -> None:
        """다음 적 턴에 상위 이형체 특수 패턴이 발동될 경우 전조를 출력한다."""
        if not enemy or enemy.rank != "elite":
            return
        if getattr(enemy, "pending_special_pattern", ""):
            return
        if not getattr(enemy, "pattern_id", ""):
            return
        if enemy.special_turn_count >= 2:
            enemy.pending_special_pattern = enemy.pattern_id
            pattern_name = self.elite_pattern_name(enemy.pending_special_pattern)
            self.log("[WARNING]", "danger")
            self.log(self.elite_pattern_warning_text(enemy, enemy.pending_special_pattern, pattern_name), "danger")

    def prepare_boss_hp50_warning(self, enemy: Enemy) -> bool:
        """35층 보스 HP 50% 전용 패턴. 3턴 전조보다 우선."""
        if enemy.rank != "boss" or self.angel.floor != 35:
            return False
        if getattr(enemy, "hp_trigger_50_used", False):
            return False
        if enemy.hp > max(1, int(enemy.max_hp * 0.50)):
            return False
        enemy.hp_trigger_50_used = True
        enemy.pending_special_pattern = "boss35_gaze"
        self.log("[WARNING]", "danger")
        self.log("혼돈과 경계를 흐리는 자의 시선이 회랑에 흘러넘치는 혼돈을 향하고 있다. 저지하지 않으면 인과율에 영향이 갈 것 같다.", "danger")
        return True

    def boss_hp25_pattern_id(self, enemy: Enemy) -> str:
        if "눈물에 닿지 못한 구원" in enemy.name:
            return "boss_executioner_struggle"
        if "돌아오지 않는 기도의 왕" in enemy.name:
            return "boss_slaughterer_gluttony"
        if self.angel.floor == 35 and "혼돈과 경계를 흐리는 자" in enemy.name:
            return "boss35_wave"
        return ""

    def prepare_boss_hp25_warning(self, enemy: Enemy) -> bool:
        """보스 HP 25% 전용 패턴을 주기 패턴보다 우선 예고한다."""
        if enemy.rank != "boss":
            return False
        if getattr(enemy, "hp_trigger_25_used", False):
            return False
        if enemy.hp > max(1, int(enemy.max_hp * 0.25)):
            return False

        pattern_id = self.boss_hp25_pattern_id(enemy)
        if not pattern_id:
            return False

        enemy.hp_trigger_25_used = True
        enemy.pending_special_pattern = pattern_id

        self.log("[WARNING]", "danger")
        if pattern_id == "boss_executioner_struggle":
            self.log("이형의 발악이 천사를 덮쳐온다! 막아내야 한다!", "danger")
        elif pattern_id == "boss_slaughterer_gluttony":
            self.log("이형의 발악이 천사를 덮쳐온다! 일점 집중으로 받아쳐 깨부숴야 한다!", "danger")
        elif pattern_id == "boss35_wave":
            self.log("혼돈과 경계를 흐리는 자는 다리로 지면을 울리고 있다. 시공변동침식파동이 울려퍼지기 시작한다. 저지해야한다.", "danger")
        return True

    def prepare_periodic_pattern_warning(self, enemy: Enemy) -> None:
        """다음 적 턴에 특수 패턴이 발동될 경우 전조를 출력한다."""
        if not enemy or enemy.rank not in ("elite", "boss"):
            return
        if getattr(enemy, "pending_special_pattern", ""):
            return

        # 보스 HP 50%/25% 전용 패턴은 모든 주기 패턴보다 우선한다.
        if self.prepare_boss_hp50_warning(enemy):
            return
        if self.prepare_boss_hp25_warning(enemy):
            return

        if enemy.rank == "elite":
            effective_floor = self.enemy_effective_floor(enemy)
            if 26 <= effective_floor <= 30:
                return
            if not getattr(enemy, "pattern_id", ""):
                return
            if enemy.special_turn_count >= 2:
                enemy.pending_special_pattern = enemy.pattern_id
                pattern_name = self.elite_pattern_name(enemy.pending_special_pattern)
                self.log("[WARNING]", "danger")
                self.log(self.elite_pattern_warning_text(enemy, enemy.pending_special_pattern, pattern_name), "danger")
            return

        if enemy.rank == "boss":
            if enemy.special_turn_count >= 2:
                if self.angel.floor == 30:
                    enemy.pending_special_pattern = "boss_tyrant_wrath"
                    self.log("[WARNING] 폭군의 분노가 끓어오르고 있다. 폭군의 머리에 분노와 오만이 흘러넘친다.", "danger")
                elif self.angel.floor == 25:
                    enemy.pending_special_pattern = "boss_silent_execution"
                    self.log("[WARNING] 침묵한 죄업의 심판자가 처형대를 높이 들어올립니다.", "danger")
                elif self.angel.floor == 20:
                    enemy.pending_special_pattern = "boss_desire_sword"
                    self.log("[WARNING] 영웅의 검이 주체할 수 없는 욕망과 탐식으로 불타오릅니다! 쳐내야 합니다!", "danger")
                else:
                    enemy.pending_special_pattern = "thrashing_death_cry"
                    self.log("[WARNING]", "danger")
                    self.log(f"{enemy.name}이/가 꿈틀거리며 천사를 향한 악의를 내비치고 있습니다. 몸부림치는 단말마이/가 천사를 엄습한다.", "danger")

    def enemy_turn(self, enemy: Enemy, player_action: str = "attack", break_attr: str = "", incoming_damage_multiplier: float = 1.0) -> None:
        """적 턴 처리. 예고된 패턴이 있으면 패턴을 처리한다."""
        if self.game_finished or self.angel.parts["코어"].destroyed:
            self.check_game_over()
            return

        if enemy.rank == "fairy":
            if getattr(enemy, "pending_special_pattern", ""):
                self.resolve_special_pattern(enemy, player_action, break_attr, incoming_damage_multiplier)
                return
            enemy.special_turn_count += 1
            if enemy.special_turn_count >= 3:
                enemy.pending_special_pattern = "void_fairy_gaze"
                self.log("심연에 침식된 요정은 희미하게 당신을 바라보며 웃고 있습니다.", "danger")
                return
            self.log("침식된 요정은 조용히 흔들리고 있다.", "system")
            return

        if enemy.rank == "gate_sinner":
            self.log("단죄를 원하는 죄인이 비참하게 매달려있다.", "system")
            return

        if enemy.rank in ("elite", "boss") and getattr(enemy, "pending_special_pattern", ""):
            self.resolve_special_pattern(enemy, player_action, break_attr, incoming_damage_multiplier)
            return

        if self.is_final_boss(enemy):
            self.prepare_final_boss_pattern_warning(enemy)
            return

        # 보스 HP 50%/25% 전용 패턴은 일반 공격보다 우선한다.
        if self.prepare_boss_hp50_warning(enemy):
            return
        if self.prepare_boss_hp25_warning(enemy):
            return

        self.enemy_attack(enemy, damage_multiplier=incoming_damage_multiplier)
        if getattr(enemy, "pride_double_attack", False) and not self.game_finished and not self.angel.parts["코어"].destroyed:
            if getattr(enemy, "malice_double_attack", False):
                self.log(f"{enemy.name}이/가 짓밟는 자의 악의에 휩싸여 한 번 더 공격합니다.", "danger")
            else:
                self.log(f"{enemy.name}이/가 분노와 오만에 휩싸여 한 번 더 공격합니다.", "danger")
            self.enemy_attack(enemy, damage_multiplier=incoming_damage_multiplier)

        if enemy.rank in ("elite", "boss"):
            enemy.special_turn_count += 1
            self.prepare_periodic_pattern_warning(enemy)

    def reset_elite_pattern_cycle(self, enemy: Enemy) -> None:
        enemy.pending_special_pattern = ""
        enemy.pattern_buffer_damage = 0
        enemy.special_turn_count = 0

    def apply_pattern_break_bonus_damage(self, enemy: Enemy) -> None:
        """특수 전조 파훼 성공 보너스: 보스/상위 이형체의 남은 HP 20% 피해."""
        if not enemy or enemy.rank not in ("elite", "boss"):
            return
        if enemy.hp <= 0:
            return
        damage = max(1, int(enemy.hp * 0.20))
        enemy.hp = max(0, enemy.hp - damage)
        self.log(f"{enemy.name}은/는 큰 충격을 받고 휘청입니다. 현재 HP {enemy.hp}/{enemy.max_hp}", "system")


    def lose_random_item_for_gluttony(self) -> None:
        """16~20층 공용 패턴 파훼 실패 시 랜덤 보유 아이템 1개 상실."""
        if not self.angel.items:
            self.log("탐식은 빼앗을 아이템을 찾지 못하고 허무하게 으르렁거립니다.", "warning")
            return
        item = random.choice(list(self.angel.items.values()))
        self.angel.consume_item(item.name)
        self.log(f"심연의 탐식이 {item.name}을/를 삼켜버렸습니다.", "danger")

    def enemy_effective_floor(self, enemy: Enemy) -> int:
        """
        31~35층 혼돈의 회랑에 소환된 과거 상위 이형체의 원래 층.
        source_floor가 있으면 그 층 기준으로 패턴/사망유예/개막 패턴을 처리한다.
        """
        return int(getattr(enemy, "source_floor", 0) or self.angel.floor)


    def selected_focus_part(self) -> str:
        """현재 집중전투 UI에서 선택한 부위."""
        return self.combat_part_var.get() if self.combat_part_var else "머리"

    def prepare_opening_pattern_warning(self, enemy: Enemy) -> None:
        """전투 시작 즉시 발동하는 26~30층 상위/30층 보스 전용 패턴 전조."""
        if not enemy or getattr(enemy, "pending_special_pattern", ""):
            return
        if getattr(enemy, "opening_pride_pattern_used", False):
            return

        effective_floor = self.enemy_effective_floor(enemy)

        if enemy.rank == "elite" and 26 <= effective_floor <= 30:
            enemy.opening_pride_pattern_used = True
            enemy.pending_special_pattern = "elite_pride_aura"
            self.log("[WARNING]", "danger")
            self.log(f"{enemy.name}은/는 자신의 오만함을 내보이고 있다.", "danger")
            return

        if enemy.rank == "boss" and self.angel.floor == 30:
            enemy.opening_pride_pattern_used = True
            enemy.pending_special_pattern = "boss_pride_aura"
            self.log("[WARNING]", "danger")
            self.log("분노와 오만의 폭군은 자신의 오만함을 내보이고 있다.", "danger")
            return

        if enemy.rank == "boss" and self.angel.floor == 35:
            enemy.opening_pride_pattern_used = True
            enemy.pending_special_pattern = "boss35_gaze"
            self.log("혼돈과 경계를 흐리는 자의 시선이 회랑에 흘러넘치는 혼돈을 향하고 있다. 저지하지 않으면 인과율에 영향이 갈 것 같다.", "danger")
            return


    def is_final_boss(self, enemy: Enemy) -> bool:
        return bool(enemy and enemy.rank == "boss" and self.angel.floor == 38 and "더 이상 눈물을 흘리지 않는 천사" in enemy.name)

    def prepare_final_boss_pattern_warning(self, enemy: Enemy) -> bool:
        """38층 최종 보스는 매 턴 세 오버드라이브 패턴 중 하나를 예고한다."""
        if not self.is_final_boss(enemy):
            return False
        if getattr(enemy, "pending_special_pattern", ""):
            return False
        pattern_id = random.choice(["final_void_hand", "final_all_evil", "final_last_song"])
        enemy.pending_special_pattern = pattern_id
        self.log("[WARNING]", "danger")
        if pattern_id == "final_void_hand":
            self.log("오버드라이브 발동. 천사는 허무로 울려퍼지는 손으로 천사를 파괴하려고 합니다.", "danger")
        elif pattern_id == "final_all_evil":
            self.log("오버드라이브 발동. 천사는 이 세상의 모든 악의를 담은 검으로 천사를 꿰뚫으려고 합니다.", "danger")
        else:
            self.log("오버드라이브 발동. 천사는 마지막 남은 선한 자들의 의지를 모아 노래합니다.", "danger")
        return True

    def queue_next_final_boss_pattern(self, enemy: Enemy) -> None:
        """
        38층 최종 보스는 정지 턴을 제외하면 항상 다음 턴 패턴을 예고해야 한다.
        패턴 처리 직후 다음 패턴을 즉시 pending으로 올려 유저가 전조를 보고 대응할 수 있게 한다.
        """
        if self.game_finished:
            return
        if not self.is_final_boss(enemy):
            return
        if enemy.hp <= 0:
            return
        if getattr(enemy, "pending_special_pattern", ""):
            return
        self.prepare_final_boss_pattern_warning(enemy)

    def final_boss_normal_strike(self, enemy: Enemy) -> None:
        """최종 보스 패턴 처리 후 실행되는 일반 공격 1회."""
        self.enemy_attack(enemy, suppress_status=True)

    def final_boss_pattern_failure_penalty(self, enemy: Enemy) -> None:
        """최종 보스 전조 파훼 실패 추가 페널티."""
        candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
        target = random.choice(candidates) if candidates else "코어"
        part = self.angel.parts[target]
        damage = max(1, int(part.max_hp * 0.50))
        actual = part.damage(damage)
        self.log(f"더 이상 눈물을 흘리지 않는 천사의 오버드라이브가 {target} 부위를 파괴합니다. 최대 내구 50% 피해. {actual} 피해.", "danger")
        if part.destroyed:
            self.log(self.destroyed_part_log(target))
        self.angel.corruption += 5
        self.log("침식도 +5%.", "danger")
        self.check_game_over()

    def apply_final_boss_stun_if_ready(self, enemy: Enemy) -> bool:
        """최종 보스 패턴 3회 파훼 시 1턴 정지 상태로 만든다."""
        count = getattr(enemy, "final_boss_break_count", 0)
        if count >= 3:
            enemy.final_boss_break_count = 0
            enemy.pending_special_pattern = "final_boss_stunned"
            self.log("[더 이상 눈물을 흘리지 않는 천사]는 움직이지 않고 천사를 가만히 바라본다.", "danger")
            return True
        return False

    def use_causality_spiral_thorn_overdrive(self) -> None:
        """고유 잔재: 인과율을 고정시키는 나선의 가시."""
        if not self.current_enemy:
            self.refresh_focus_panel()
            return
        if not self.angel.has_relic_effect("relic_causality_spiral_thorn"):
            self.show_info_top("오버드라이브 없음", "인과율을 고정시키는 나선의 가시를 사용할 수 없습니다.")
            self.refresh_focus_panel()
            return

        enemy = self.current_enemy
        pending = getattr(enemy, "pending_special_pattern", "")

        self.log("오버드라이브 발동: 인과율을 고정시키는 나선의 가시", "danger")

        if self.is_final_boss(enemy) and pending == "death_corruption_burst":
            self.enemy_turn(enemy, player_action="causality_spiral_thorn")
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.is_final_boss(enemy) and pending == "final_boss_stunned":
            damage = max(1, int(enemy.max_hp * 0.15))
            enemy.hp = max(0, enemy.hp - damage)
            self.log(f"인과율을 고정시키는 나선의 가시가 적 최대 HP의 15%에 해당하는 {damage} 피해를 가합니다. 적 HP {enemy.hp}/{enemy.max_hp}", "danger")
            enemy.max_hp = max(1, int(enemy.max_hp * 0.90))
            enemy.hp = min(enemy.hp, enemy.max_hp)
            enemy.attack = max(1, int(enemy.attack * 0.90))
            enemy.defense = max(0, int(enemy.defense * 0.90))
            enemy.accuracy = max(0.0, round(enemy.accuracy * 0.90, 3))
            enemy.evasion = max(0.0, round(enemy.evasion * 0.90, 3))
            enemy.crit_rate = max(0.0, round(enemy.crit_rate * 0.90, 3))
            enemy.crit_damage = max(1.0, round(enemy.crit_damage * 0.90, 3))
            enemy.status_chance = max(0.0, round(enemy.status_chance * 0.90, 3))
            self.log(f"{enemy.name}의 모든 능력치가 10% 감소했습니다.", "system")
            enemy.pending_special_pattern = ""
            if enemy.hp <= 0:
                self.finish_focus_enemy()
            else:
                self.queue_next_final_boss_pattern(enemy)
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        # 기본 사용 효과:
        # 고유 잔재 보유 시 생성되는 영구 오버드라이브이며, 사용해도 사라지지 않는다.
        # 일반 상황에서는 무속성 일반 공격 1.0배 피해를 준다.
        self.log("나선의 가시가 인과율을 꿰뚫습니다. 무속성 일반 공격 1.0배 피해를 가합니다.", "danger")
        self.angel_attack(
            enemy,
            "무속성",
            self.selected_focus_part(),
            auto=False,
            damage_multiplier=1.0,
            suppress_resist_penalty=True,
            ignore_hit=True,
        )

        pending_pattern = getattr(enemy, "pending_special_pattern", "") if enemy else ""
        if enemy and pending_pattern:
            self.enemy_turn(enemy, player_action="overdrive", break_attr="무속성")
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if enemy and enemy.hp <= 0:
            self.finish_focus_enemy()
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if enemy:
            self.enemy_turn(enemy, player_action="overdrive", break_attr="무속성")
        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()


    def resolve_special_pattern(self, enemy: Enemy, player_action: str, break_attr: str, incoming_damage_multiplier: float) -> None:
        """예고된 상위/보스 이형 패턴을 해결한다."""
        pattern_id = enemy.pending_special_pattern

        if pattern_id in ("final_void_hand", "final_all_evil", "final_last_song"):
            enemy.pending_special_pattern = ""
            required = {
                "final_void_hand": "악속성",
                "final_all_evil": "성속성",
                "final_last_song": "허무속성",
            }[pattern_id]
            success = player_action in ("attack", "overdrive") and break_attr == required
            if success:
                self.log(f"{required} 대응이 최종 보스의 오버드라이브를 흐트러뜨립니다.", "system")
                enemy.final_boss_break_count = getattr(enemy, "final_boss_break_count", 0) + 1
                self.final_boss_normal_strike(enemy)
                stunned = self.apply_final_boss_stun_if_ready(enemy)
                if not stunned:
                    self.queue_next_final_boss_pattern(enemy)
                return

            if pattern_id == "final_void_hand":
                self.log("허무로 울려퍼지는 손을 파훼하지 못했습니다.", "danger")
            elif pattern_id == "final_all_evil":
                self.log("이 세상의 모든 악의가 천사를 꿰뚫습니다.", "danger")
            else:
                self.log("선한 자들의 마지막 노래가 천사의 몸을 무너뜨립니다.", "danger")
            self.final_boss_normal_strike(enemy)
            self.final_boss_pattern_failure_penalty(enemy)
            self.queue_next_final_boss_pattern(enemy)
            return

        if pattern_id == "final_boss_stunned":
            enemy.pending_special_pattern = ""
            self.log("[더 이상 눈물을 흘리지 않는 천사]는 움직이지 않고 천사를 가만히 바라본다.", "danger")
            self.queue_next_final_boss_pattern(enemy)
            return

        if pattern_id == "boss35_gaze":
            enemy.pending_special_pattern = ""
            selected_part = self.selected_focus_part()
            if player_action in ("attack", "break") and selected_part == "머리":
                self.log("천사의 공격은 혼돈과 경계를 흐리는 자의 시선을 이끄는 데 성공한다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("인과율이 어긋나고 있어서는 안되는 일들이 일어나기 시작한다. 천사의 공격은 비틀려버린다.", "danger")
            self.angel.statuses["공격 실패"] = max(self.angel.statuses.get("공격 실패", 0), 3)
            self.log("[특수 상태이상] 공격 실패 3턴. 공격 명중 시 50% 확률로 피해를 주지 못합니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "boss35_spiral":
            enemy.pending_special_pattern = ""
            selected_part = self.selected_focus_part()
            if player_action == "break" and break_attr == enemy.weakness_attr and selected_part == "상체":
                self.log("천사의 공격은 혼돈과 경계를 흐리는 자의 심장을 꿰뚫는다. 시공간을 비트는 나선은 파괴된다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("인과율이 어긋나고 있어서는 안되는 일들이 일어나기 시작한다. 나선은 천사의 신체부위를 시공간째로 비틀어버린다.", "danger")
            candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
            target = random.choice(candidates) if candidates else "코어"
            part = self.angel.parts[target]
            old = part.hp
            part.hp = min(part.hp, 1)
            self.log(f"시공간을 비트는 나선. {target} 부위의 내구가 {old}에서 {part.hp}로 비틀렸습니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "boss35_wave":
            enemy.pending_special_pattern = ""
            selected_part = self.selected_focus_part()
            if player_action == "break" and break_attr == enemy.weakness_attr and selected_part == "하체":
                self.log("천사의 공격은 혼돈과 경계를 흐리는 자의 시선을 이끄는 데 성공한다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("시공변동침식파동이 울려퍼진다. 천사는 파동에 침식되어 뒤틀린다.", "danger")
            self.angel.corruption += 10
            self.log("침식도 +10%.", "danger")
            for part_name, part in self.angel.parts.items():
                if part.destroyed:
                    continue
                damage = max(1, int(part.hp * 0.50))
                actual = part.damage(damage)
                self.log(f"시공변동침식파동. {part_name} 부위에 현재 내구 50% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(part_name))
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "elite_pride_aura":
            enemy.pending_special_pattern = ""
            selected_part = self.selected_focus_part()
            if player_action == "attack" and selected_part == enemy.weak_part:
                self.log(f"천사는 {enemy.name}의 오만함을 박살내버린다.", "system")
                self.reset_elite_pattern_cycle(enemy)
                return

            enemy.pride_double_attack = True
            self.log(f"{enemy.name}의 온 몸이 분노와 오만으로 침식되어 흉포해졌다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "boss_pride_aura":
            enemy.pending_special_pattern = ""
            if player_action == "defend":
                self.log("분노와 오만의 폭군은 자신의 오만함을 만족시키지 못했다. 폭군의 기세가 수그러든다.", "system")
                self.reset_elite_pattern_cycle(enemy)
                return

            enemy.pride_double_attack = True
            self.log("분노와 오만의 폭군은 천사의 공격을 오만하게 받아냈다. 폭군의 기세가 흘러넘치기 시작한다!", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "boss_tyrant_wrath":
            selected_part = self.selected_focus_part()
            enemy.pending_special_pattern = ""
            if player_action == "break" and break_attr == enemy.weakness_attr and selected_part == "머리":
                self.log("천사의 공격이 폭군의 머리를 꿰뚫고 분노와 오만을 뒤엎어버린다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("폭군의 분노를 저지하는데 실패했다. 폭군의 공격이 천사를 잔혹하게 찣어발긴다.", "danger")
            enemy.attack = max(1, int(enemy.attack * 1.20))
            self.log(f"{enemy.name}의 공격력이 20% 상승했습니다. 현재 ATK {enemy.attack}", "danger")
            for _ in range(4):
                candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
                target = random.choice(candidates) if candidates else "코어"
                part = self.angel.parts[target]
                damage = max(1, int(part.max_hp * 0.30))
                actual = part.damage(damage)
                self.log(f"분노에 잠식당한 폭군. {target} 부위에 최대 내구도 30% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(target))
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "void_fairy_gaze":
            enemy.pending_special_pattern = ""
            if player_action == "defend":
                self.log("허무를 흩날리는 요정은 천사에게 다가와 그녀를 끌어안고 사라집니다.", "system")
                shard = Item(
                    "길잡이 요정의 편린",
                    "guide_fairy_shard",
                    "사용 시 현재 맵의 심연 관측장치 위치로 천사를 이동시킨다. 집중전투 중에는 사용할 수 없다.",
                    count=1,
                    special_effect="guide_fairy_shard",
                )
                self.angel.add_item(shard)
                self.finish_focus_enemy()
                return

            self.log("침식된 요정은 바스라져 허무 속으로 가라앉는다.", "system")
            self.finish_focus_enemy()
            return

        if pattern_id == "death_corruption_burst":
            effective_floor = self.enemy_effective_floor(enemy)
            enemy.death_burst_resolved = True
            enemy.death_burst_pending = False
            enemy.pending_special_pattern = ""

            if self.angel.floor == 38 and enemy.rank == "boss":
                if player_action == "causality_spiral_thorn":
                    self.log("천사는 [더 이상 눈물을 흘리지 않는 천사]의 코어에 [인과율을 고정시키는 나선의 가시]를 꽃아넣습니다. [더 이상 눈물을 흘리지 않는 천사]는 희미한 미소를 지으며 바스라집니다.", "system")
                    self.finish_focus_enemy()
                    return

                enemy.hp = max(1, int(enemy.max_hp * 0.20))
                enemy.death_burst_resolved = False
                enemy.death_burst_pending = False
                enemy.pending_special_pattern = ""
                self.log("[더 이상 눈물을 흘리지 않는 천사]는 아직 쓰러질 수 없습니다.", "danger")
                self.update_status()
                self.refresh_focus_panel()
                return

            if self.angel.floor == 35 and enemy.rank == "boss":
                if player_action == "overdrive" and break_attr == enemy.weakness_attr:
                    self.log("천사의 오버드라이브가 마지막 인과를 찣어발긴다. 모든 것을 파멸로 이끄는 인과는 허무 속으로 사라진다.", "system")
                    self.finish_focus_enemy()
                    return

                self.log("파멸을 원하는 마지막 인과가 모든 시공간을 비튼다. 천사는 시공의 인과에 휩쓸려 희생당한다.", "danger")
                for part_name, part in self.angel.parts.items():
                    if part.destroyed:
                        continue
                    part.hp = 1
                    self.log(f"파멸을 원하는 마지막 인과. {part_name} 부위의 현재 내구가 1로 뒤틀렸습니다.", "danger")
                self.check_game_over()
                self.finish_focus_enemy()
                return

            if self.angel.floor == 30 and enemy.rank == "boss":
                selected_part = self.selected_focus_part()
                if player_action == "break" and break_attr == enemy.weakness_attr and selected_part == "상체":
                    self.log("천사의 공격이 폭군의 심장을 꿰뚫고 분노와 오만에 가득판 폭군을 심판한다.", "system")
                    self.finish_focus_enemy()
                    return

                self.log("폭군의 분노를 저지하는데 실패했다. 폭군의 마지막 포효가 심장에서 뿜어져 나온다!", "danger")
                head = self.angel.parts["머리"]
                if not head.destroyed:
                    actual = head.damage(head.hp)
                    self.log(f"그 어떤 분노와 오만도 내 앞에선 버러지일뿐. 머리 부위가 강제 파괴됩니다. {actual} 피해.", "danger")
                    self.log(self.destroyed_part_log("머리"))
                self.check_game_over()
                self.finish_focus_enemy()
                return

            if 21 <= effective_floor <= 25:
                if player_action == "silent_blade_overdrive":
                    if enemy.rank == "boss":
                        self.log("천사는 죄인에게 단죄의 칼날을 박아넣습니다. 침묵한 죄업의 심판자는 침묵하며 자신의 죄를 깨닫고 바스러집니다.", "system")
                    else:
                        self.log(f"천사는 죄인에게 단죄의 칼날을 박아넣습니다. {enemy.name}은/는 침묵하며 자신의 죄를 깨닫고 바스러집니다.", "system")
                    self.finish_focus_enemy()
                    return

                if enemy.rank == "boss":
                    self.log("죄인이자 심판자인 존재는 그 의미를 잃어버린 채 천사를 마지막 처형에 처합니다.", "danger")
                    for _ in range(8):
                        candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
                        target = random.choice(candidates) if candidates else "코어"
                        part = self.angel.parts[target]
                        damage = max(1, int(part.max_hp * 0.20))
                        actual = part.damage(damage)
                        self.log(f"의미를 잃은 마지막 심판. {target} 부위에 최대 내구도 20% 피해. {actual} 피해.", "danger")
                        if part.destroyed:
                            self.log(self.destroyed_part_log(target))
                else:
                    self.log("단죄받지 못한 마지막 단말마가 침묵을 찣어발기며 천사를 덮칩니다.", "danger")
                    for part_name, part in self.angel.parts.items():
                        if part.destroyed:
                            continue
                        damage = max(1, int(part.max_hp * 0.25))
                        actual = part.damage(damage)
                        self.log(f"단죄받지 못한 자의 단말마. {part_name} 부위에 최대 내구도 25% 피해. {actual} 피해.", "danger")
                        if part.destroyed:
                            self.log(self.destroyed_part_log(part_name))

                self.check_game_over()
                self.finish_focus_enemy()
                return

            if 16 <= effective_floor <= 20:
                if player_action == "break":
                    self.log("천사는 이형이 드러내는 욕망의 이빨을 부숴버립니다.", "system")
                    self.apply_pattern_break_bonus_damage(enemy)
                    self.finish_focus_enemy()
                    return

                if enemy.rank == "boss":
                    self.log("천사는 탐식의 허기에 지배당한 영웅이 드러낸 욕망의 송곳니에 물어뜯깁니다. 이형은 탐식을 주체하지 못하고 천사의 신체부위를 씹어먹으며 사망합니다.", "danger")
                else:
                    self.log(f"천사는 {enemy.name}가 드러낸 욕망의 송곳니에 물어뜯깁니다. 이형은 탐식을 주체하지 못하고 천사의 신체부위를 씹어먹으며 사망합니다.", "danger")
                candidates = [name for name, part in self.angel.parts.items() if name != "코어" and not part.destroyed]
                target = random.choice(candidates) if candidates else "머리"
                part = self.angel.parts[target]
                damage = max(1, int(part.max_hp * 0.35))
                actual = part.damage(damage)
                self.log(f"탐식에 물든 욕망의 송곳니. {target} 부위에 최대 내구도 35% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(target))
                self.check_game_over()
                self.finish_focus_enemy()
                return

            if player_action == "defend":
                self.log("천사는 폭주하는 부패와 질병을 가까스로 막아냅니다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.finish_focus_enemy()
                return

            self.log(f"천사는 {enemy.name}이 내뿜은 부패와 질병을 뒤집어쓰고 오염됩니다.", "danger")
            for part_name in ["코어", "머리"]:
                part = self.angel.parts[part_name]
                if part.destroyed:
                    continue
                damage = max(1, int(part.max_hp * 0.25))
                actual = part.damage(damage)
                self.log(f"부패와 질병의 폭주. {part_name} 부위에 최대 내구도 25% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(part_name))
            self.apply_random_general_status()
            self.check_game_over()
            self.finish_focus_enemy()
            return

        if pattern_id in ("grasping_clutch", "thrashing_death_cry", "wounded_beast_resistance"):
            self.resolve_elite_special_pattern(enemy, player_action, break_attr, incoming_damage_multiplier)
            return
        if pattern_id == "boss_silent_execution":
            if player_action == "break" and break_attr == "허무속성":
                self.log("천사는 허무의 힘을 담아 죄업의 심판대를 튕겨내버립니다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("죄인이자 심판자인 존재는 처형대를 세차게 내리치며 천사를 파괴합니다.", "danger")
            for _ in range(3):
                candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
                target = random.choice(candidates) if candidates else "코어"
                part = self.angel.parts[target]
                damage = max(1, int(part.max_hp * 0.30))
                actual = part.damage(damage)
                self.log(f"침묵 속에 감춰진 처형. {target} 부위에 최대 내구도 30% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(target))
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "boss_desire_sword":
            if player_action == "break" and break_attr == enemy.weakness_attr:
                self.log("욕망으로 불타오르는 심연의 검을 튕겨내는데 성공합니다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("천사는 욕망으로 불타오르는 심연의 검을 받아내지 못하고 꿰뚫립니다.", "danger")
            candidates = [name for name, part in self.angel.parts.items() if name != "코어" and not part.destroyed]
            target = random.choice(candidates) if candidates else "머리"
            part = self.angel.parts[target]
            damage = max(1, int(part.max_hp * 0.50))
            actual = part.damage(damage)
            self.log(f"욕망의 검. {target} 부위에 최대 내구도 50% 피해. {actual} 피해.", "danger")
            if part.destroyed:
                self.log(self.destroyed_part_log(target))
            heal = max(1, int(enemy.max_hp * 0.15))
            enemy.hp = min(enemy.max_hp, enemy.hp + heal)
            enemy.attack = max(1, int(enemy.attack * 1.10))
            enemy.defense = max(0, int(enemy.defense * 1.10))
            self.log(f"{enemy.name}이/가 탐식으로 HP를 {heal} 회복하고 공격력/방어력이 10% 상승했습니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return


        if pattern_id == "boss_executioner_struggle":
            if player_action == "defend":
                self.log("천사는 비열하게 덮쳐오는 발악들을 전부 막아내는데 성공한다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("천사의 공격을 비웃듯이 비열함으로 가득찬 발악들이 천사를 처형하듯 덮쳐온다.", "danger")
            candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
            if not candidates:
                candidates = ["코어"]
            for i in range(3):
                target = random.choice(candidates)
                part = self.angel.parts[target]
                damage = max(1, int(part.max_hp * 0.5))
                actual = part.damage(damage)
                self.log(f"비열한 처형자의 발악 {i + 1}타. {target} 부위에 최대 내구도 50% 피해. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(target))
                    candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
                    if not candidates:
                        candidates = ["코어"]
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "boss_slaughterer_gluttony":
            if player_action == "break" and break_attr == enemy.weakness_attr:
                self.log("천사는 자신을 포식하기 위해 덮쳐오는 이형의 공격을 그대로 받아쳐버린다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("이형은 천사의 몸을 깨물고 비튼다. 천사의 몸은 포식자의 먹이가 되어 이형의 양분이 된다.", "danger")
            candidates = [
                name for name, part in self.angel.parts.items()
                if name != "코어" and not part.destroyed
            ]
            targets = random.sample(candidates, min(2, len(candidates))) if candidates else []
            for target in targets:
                part = self.angel.parts[target]
                part.damage(part.hp)
                self.log(f"학살자의 탐식이 {target} 부위를 파괴했습니다.", "danger")
                self.log(self.destroyed_part_log(target))
            heal = max(1, int(enemy.max_hp * 0.10))
            enemy.hp = min(enemy.max_hp, enemy.hp + heal)
            self.log(f"{enemy.name}이/가 포식으로 HP를 {heal} 회복했습니다. 현재 HP {enemy.hp}/{enemy.max_hp}", "danger")
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        self.reset_elite_pattern_cycle(enemy)
        self.enemy_attack(enemy, damage_multiplier=incoming_damage_multiplier)

    def resolve_elite_special_pattern(self, enemy: Enemy, player_action: str, break_attr: str, incoming_damage_multiplier: float) -> None:
        """예고된 상위 이형체 패턴을 해결한다."""
        pattern_id = enemy.pending_special_pattern
        pattern_name = self.elite_pattern_name(pattern_id)
        effective_floor = self.enemy_effective_floor(enemy)

        if pattern_id == "grasping_clutch":
            if player_action == "break" and break_attr == enemy.resist_attr:
                self.log("천사는 죄어오는 손아귀를 뿌리치는데 성공한다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("천사의 저항에도 불구하고 죄어오는 손아귀는 천사의 몸을 무참히 쥐어짜버린다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            candidates = [
                name for name, part in self.angel.parts.items()
                if name != "코어" and not part.destroyed
            ]
            target = random.choice(candidates) if candidates else "머리"
            part = self.angel.parts[target]
            damage = max(1, int(part.max_hp * 0.9))
            actual = part.damage(damage)
            self.log(f"{pattern_name}이/가 {target} 부위의 최대 내구도 90%에 해당하는 피해를 입혔습니다. {actual} 피해.", "danger")
            if part.destroyed:
                self.log(self.destroyed_part_log(target))
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "thrashing_death_cry":
            if player_action == "break" and break_attr == enemy.weakness_attr:
                self.log("천사는 이형의 몸부림을 저지하는데 성공했다", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("천사의 저항에도 불구하고 이형의 강렬한 몸부림은 폭주하여 천사를 덮쳐온다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            for i in range(4):
                if self.check_game_over():
                    break
                self.log(f"{pattern_name} {i + 1}타.", "danger")
                self.enemy_attack(enemy, damage_multiplier=0.6 * incoming_damage_multiplier, suppress_status=True, force_hit=True)
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "purity_corruption":
            if player_action == "break" and break_attr == "성속성":
                self.log("천사는 기어 올라오는 부패를 전부 깨부순다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("천사의 저항에도 불구하고 부패는 천사의 몸을 잠식한다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            for name, part in self.angel.parts.items():
                if part.destroyed:
                    continue
                damage = max(1, int(part.max_hp * 0.25))
                actual = part.damage(damage)
                self.log(f"순수를 좀먹는 부패가 {name} 부위에 최대 내구도 25% 피해를 입혔습니다. {actual} 피해.", "danger")
                if part.destroyed:
                    self.log(self.destroyed_part_log(name))
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "return_to_void":
            if player_action == "break" and break_attr == "허무속성":
                self.log("천사는 허무를 허무로 되받아쳐, 되감기던 육체를 끊어낸다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("허무가 이형의 상처를 삼키고, 부서진 육체를 다시 처음의 어둠으로 되돌립니다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            heal = max(1, int(enemy.max_hp * 0.50))
            old_hp = enemy.hp
            enemy.hp = min(enemy.max_hp, enemy.hp + heal)
            actual_heal = enemy.hp - old_hp
            self.log(f"{pattern_name} 발동. {enemy.name}이/가 HP를 {actual_heal} 회복했습니다. 현재 HP {enemy.hp}/{enemy.max_hp}", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "trampling_malice":
            if player_action == "break" and break_attr == "악속성":
                self.log("천사는 악의를 악의로 받아쳐, 짓밟는 자의 발을 멈춰세웁니다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("짓밟는 자의 악의가 이형의 몸을 타고 흘러넘칩니다. 살의는 더 무겁고, 더 잔혹하게 반복됩니다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            enemy.attack = max(1, int(enemy.attack * 1.3))
            enemy.pride_double_attack = True
            enemy.malice_double_attack = True
            self.log(f"{pattern_name} 발동. {enemy.name}의 공격력이 1.3배 상승했습니다. 현재 ATK {enemy.attack}", "danger")
            self.log(f"{enemy.name}은/는 앞으로 공격 시 2회 공격합니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        if pattern_id == "lament_of_grief":
            if player_action == "attack" and break_attr == "무속성":
                self.log("천사는 아무 속성도 담기지 않은 일격으로 비탄의 목소리를 끊어냅니다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("비탄에 빠진 자들의 탄식이 천사의 몸 안쪽으로 스며듭니다. 멀쩡하던 부위 하나가 죽음 직전까지 가라앉습니다.", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            candidates = [name for name, part in self.angel.parts.items() if not part.destroyed]
            target = random.choice(candidates) if candidates else "코어"
            part = self.angel.parts[target]
            old_hp = part.hp
            part.hp = min(part.hp, 1)
            self.log(f"{pattern_name} 발동. {target} 부위의 현재 내구가 {old_hp}에서 {part.hp}로 떨어졌습니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            self.check_game_over()
            return

        if pattern_id == "wounded_beast_resistance":
            if player_action == "defend":
                self.log("이형의 저항은 헛되게 흘러가버렸다.", "system")
                self.apply_pattern_break_bonus_damage(enemy)
                self.reset_elite_pattern_cycle(enemy)
                return

            self.log("이형은 천사의 공격을 받자 흉포한 비명소리를 내지른다! 붉은 살기가 주변을 자욱하게 물들인다!", "danger")
            if 11 <= effective_floor <= 15:
                self.apply_random_general_status()
            if 16 <= effective_floor <= 20:
                self.lose_random_item_for_gluttony()
            absorbed = max(0, getattr(enemy, "pattern_buffer_damage", 0))
            if absorbed > 0:
                enemy.hp = min(enemy.max_hp, enemy.hp + absorbed)
                enemy.attack = max(1, int(enemy.attack * 1.2))
                enemy.defense = max(0, int(enemy.defense * 1.2))
                self.log(f"{enemy.name}이/가 흡수한 피해 {absorbed}만큼 회복하고 공격력과 방어력이 상승했습니다.", "danger")
            self.reset_elite_pattern_cycle(enemy)
            return

        self.reset_elite_pattern_cycle(enemy)
        self.enemy_attack(enemy, damage_multiplier=incoming_damage_multiplier)

    def pattern_damage_part(self, enemy: Enemy, part_name: str, damage: int, log_text: str) -> None:
        """패턴으로 특정 부위에 피해를 준다."""
        if part_name not in self.angel.parts:
            return
        actual = self.angel.parts[part_name].damage(max(1, int(damage)))
        self.log(log_text + f" {part_name} 부위에 {actual} 피해.", "danger")
        if self.angel.parts[part_name].destroyed:
            self.log(self.destroyed_part_log(part_name))

    def most_damaged_part_name(self) -> Optional[str]:
        """파괴되지 않은 부위 중 HP 비율이 가장 낮은 부위."""
        candidates = [
            (name, part.hp_ratio)
            for name, part in self.angel.parts.items()
            if not part.destroyed
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda x: x[1])
        return candidates[0][0]

    def enemy_attack(self, enemy: Enemy, damage_multiplier: float = 1.0, suppress_status: bool = False, force_hit: bool = False) -> None:
        # 공격 성공 확률 = 적 명중률 - 천사 회피율
        # 단, 특수 전조로 발생하는 공격은 회피율을 무시하고 무조건 명중한다.
        if not force_hit and not self.calc_hit_success(enemy.accuracy, self.angel.evasion):
            self.log(f"{enemy.name}의 공격이 빗나갔습니다.")
            self.resist_counter_damage_multiplier = 1.0
            return

        target = self.choose_enemy_target_part()
        if target is None:
            self.log(f"{enemy.name}이/가 공격 대상을 찾지 못하고 천사의 주위를 맴돕니다.")
            return

        # 최종 데미지 = 적 공격력 - 천사 방어력
        damage, crit = self.calc_final_damage(
            enemy.attack,
            self.angel.defense,
            enemy.crit_rate,
            enemy.crit_damage,
        )

        counter_multiplier = getattr(self, "resist_counter_damage_multiplier", 1.0)
        if counter_multiplier > 1.0:
            damage = max(1, int(damage * counter_multiplier))
            self.log(f"내성 반동으로 {enemy.name}의 반격 피해가 {counter_multiplier:.1f}배 증폭됩니다.", "danger")
            self.resist_counter_damage_multiplier = 1.0

        if damage_multiplier != 1.0:
            damage = max(1, int(damage * damage_multiplier))

        before_hp = self.angel.parts[target].hp
        actual = self.angel.parts[target].damage(damage)

        self.log(self.enemy_grim_attack_log(enemy, target, actual))

        if crit:
            self.log(f"{enemy.name}의 치명타. 크리티컬 데미지 배율 {enemy.crit_damage:.2f}x 적용.")

        if before_hp > 0 and self.angel.parts[target].destroyed:
            self.log(self.destroyed_part_log(target))

        if self.check_game_over():
            return

        if not suppress_status and enemy.status_attack and random.random() < max(0.02, enemy.status_chance - self.angel.status_resist):
            self.apply_status(enemy.status_attack)
            self.check_game_over()


    def enemy_grim_attack_log(self, enemy: Enemy, target: str, damage: int) -> str:
        """적이 천사를 공격할 때마다 출력되는 부위별 피격 묘사."""
        pain_reactions = [
            '천사: "아픕니다. 하지만 명령 수행은 가능합니다."',
            '천사: "통증 신호가 큽니다. 참겠습니다."',
            '천사: "고통은 기록됩니다. 공포 반응은 없습니다."',
            '천사: "괜찮다고 보고해야 합니까? 아니면 아프다고 보고해야 합니까?"',
            '천사: "아파도 움직일 수 있습니다."',
        ]
        base = {
            "머리": [
                f"{enemy.name}이/가 천사의 머리를 붙잡아 검은 바닥에 내리찍었습니다. 관측 렌즈가 금이 가며 하얀 내부액이 흘러내립니다. {damage} 피해.",
                f"{enemy.name}의 손톱이 천사의 머리 외피를 긁어 열었습니다. 깨진 감각관이 불꽃처럼 점멸합니다. {damage} 피해.",
                f"{enemy.name}이/가 머리 측면을 물어뜯었습니다. 천사의 보고 문장이 한순간 끊어집니다. {damage} 피해.",
            ],
            "코어": [
                f"{enemy.name}이/가 코어 외피를 향해 가시를 밀어 넣었습니다. 중심부의 희미한 빛이 흔들립니다. {damage} 피해.",
                f"{enemy.name}의 이빨이 천사의 가슴 안쪽, 코어를 감싼 장갑판에 박혔습니다. 경고음이 비명 대신 울립니다. {damage} 피해.",
                f"{enemy.name}이/가 코어 주변을 후벼팠습니다. 생명유지액이 검은 바닥에 점점이 떨어집니다. {damage} 피해.",
            ],
            "날개": [
                f"{enemy.name}이/가 천사의 날개깃을 움켜쥐고 잡아당겼습니다. 찢긴 깃 조각이 어둠 속에 흩날립니다. {damage} 피해.",
                f"{enemy.name}의 발톱이 날개를 가로질렀습니다. 천사가 아주 잠깐 등 뒤를 의식하듯 멈춥니다. {damage} 피해.",
                f"{enemy.name}이/가 날개 관절을 물고 비틀었습니다. 접혀서는 안 되는 방향으로 깃대가 꺾입니다. {damage} 피해.",
            ],
            "왼팔": [
                f"{enemy.name}이/가 천사의 왼팔을 붙잡아 비틀었습니다. 얇은 관절부가 벌어지고 인공근섬유가 실처럼 흩어집니다. {damage} 피해.",
                f"{enemy.name}의 턱이 왼팔을 파고들었습니다. 찢긴 외피 아래에서 하얀 섬유가 너덜거리며 드러납니다. {damage} 피해.",
                f"{enemy.name}이/가 왼팔을 내리찍었습니다. 손가락이 아직 명령을 기다리듯 떨립니다. {damage} 피해.",
            ],
            "오른팔": [
                f"{enemy.name}이/가 천사의 오른팔 장비 위로 내려찍었습니다. 금속과 살 같은 섬유가 함께 찌그러집니다. {damage} 피해.",
                f"{enemy.name}의 손이 오른팔 안쪽으로 파고들어 검은 실처럼 꼬인 근섬유를 뽑아냅니다. {damage} 피해.",
                f"{enemy.name}이/가 오른팔을 깨물어 뜯었습니다. 관절 안쪽에서 젖은 파열음이 납니다. {damage} 피해.",
            ],
            "왼쪽다리": [
                f"{enemy.name}이/가 천사의 왼쪽다리를 꿰뚫었습니다. 보행축이 어긋나며 천사가 한쪽으로 무너집니다. {damage} 피해.",
                f"{enemy.name}의 이빨이 왼쪽다리 지지대를 깨물었습니다. 균형 보정 장치가 비명을 대신합니다. {damage} 피해.",
                f"{enemy.name}이/가 왼쪽다리를 끌어당겼습니다. 관절이 늦게 따라오며 비정상적으로 접힙니다. {damage} 피해.",
            ],
            "오른쪽다리": [
                f"{enemy.name}이/가 천사의 오른쪽다리를 꿰뚫었습니다. 내부 지지대가 드러나고 보행 명령이 흔들립니다. {damage} 피해.",
                f"{enemy.name}의 발톱이 오른쪽다리 외피를 찢었습니다. 하얀 수복섬유가 검은 먼지에 젖습니다. {damage} 피해.",
                f"{enemy.name}이/가 오른쪽다리를 짓눌렀습니다. 천사는 넘어지지 않으려 벽을 짚습니다. {damage} 피해.",
            ],
        }
        line = random.choice(base.get(target, [f"{enemy.name}이/가 천사를 공격했습니다. {damage} 피해."]))
        if damage >= 6 and random.random() < 0.45:
            line += "\n" + random.choice(pain_reactions)
        return line


    def destroyed_part_log(self, part_name: str) -> str:
        """부위가 파괴되는 순간 출력되는 강한 파괴 묘사."""
        logs = {
            "머리": """천사: "아....."
[부위 파괴: 머리]
천사의 머리 외피가 산산이 갈라지고, 깨진 감각관 조각이 검은 바닥 위로 흩어집니다.
관측액과 하얀 내부 섬유가 찢어진 틈 사이로 쏟아져 나오며, 상태 보고가 끊어진 잡음처럼 무너집니다.
천사는 아직 서 있지만, 더 이상 전장을 제대로 해석하지 못합니다.""",

            "코어": """천사: "아....."
[부위 파괴: 코어]
코어 장갑이 안쪽에서부터 터지듯 갈라지고, 희미한 빛이 피처럼 새어 나옵니다.
생명유지액이 검은 바닥 위로 번지며 천사의 몸이 마지막 명령을 붙잡으려 떨립니다.
코어 반응이 급격히 소실됩니다.""",

            "날개": """천사: "아....."
[부위 파괴: 날개]
날개뿌리가 심연의 힘에 잡아찢기고, 찢어진 깃대와 날개깃이 검은 눈처럼 흩날립니다.
등 뒤의 방향감각 기관이 으스러지며, 천사는 등 뒤를 확인하려다 멈춥니다.
아픔이 등 뒤에 남아 있습니다. 돌아갈 방향이 사라졌습니다.""",

            "왼팔": """천사: "아....."
[부위 파괴: 왼팔]
천사의 왼팔이 관절부에서 비틀려 뜯겨나가고, 인공근섬유와 골격 지지대의 잔해가 흩날립니다.
가녀린 팔의 외피가 갈라져 하얀 섬유가 너덜거리고, 손가락이 마지막 명령을 붙잡듯 한 번 움찔합니다.
왼손 장비와의 연결이 완전히 끊어졌습니다.""",

            "오른팔": """천사: "아....."
[부위 파괴: 오른팔]
천사의 오른팔이 짓눌려 박살나며, 찢어진 외피 아래에서 근섬유와 골격 프레임이 터져 나옵니다.
오른손은 무언가를 잡으려는 듯 허공을 긁다가 힘없이 늘어집니다.
오른손 장비와의 연결이 완전히 끊어졌습니다.""",

            "왼쪽다리": """천사: "아....."
[부위 파괴: 왼쪽다리]
천사의 왼쪽다리가 비틀려 박살나며, 근섬유와 골격의 잔해가 검은 바닥 위로 흩날립니다.
무릎 아래의 지지축이 꺾이고, 찢어진 보행근이 젖은 실처럼 늘어집니다.
정상 이동이 불가능해졌습니다. 천사는 아픈 다리를 끌고서라도 움직이려 합니다.""",

            "오른쪽다리": """천사: "아....."
[부위 파괴: 오른쪽다리]
천사의 오른쪽다리가 꿰뚫린 채 비틀려 으스러지고, 내부 지지대와 하얀 근섬유가 사방으로 흩어집니다.
발끝이 바닥을 찾지 못한 채 떨리다가 멈추고, 보행 명령이 무너집니다.
천사는 벽을 짚고도 균형을 되찾지 못합니다.""",
        }

        return logs.get(
            part_name,
            f"""천사: "아....."
[부위 파괴: {part_name}]
{part_name} 부위가 처참하게 파괴되었습니다."""
        )


    def choose_enemy_target_part(self):
        """파괴된 부위는 더 이상 공격 대상으로 선택하지 않는다."""
        weighted = (
            ["머리"] * 2
            + ["날개"] * 2
            + ["왼팔"] * 3
            + ["오른팔"] * 3
            + ["왼쪽다리"] * 3
            + ["오른쪽다리"] * 3
            + ["코어"] * 1
        )

        valid_targets = [
            part_name for part_name in weighted
            if not self.angel.parts[part_name].destroyed
        ]

        if not valid_targets:
            return None

        return random.choice(valid_targets)


    def apply_status(self, status: str) -> None:
        if getattr(self.angel, "naru_mode", False) or self.angel.status_resist >= 1.0:
            self.log("상태이상은 나루에게 닿지 못하고 흩어졌습니다.", "system")
            return

        duration = {
            "마비": 3,
            "독": 6,
            "부식": 6,
            "감각차단": 5,
            "근육파열": 5,
            "골격계손상": 5,
        }.get(status, 3)
        old = self.angel.statuses.get(status, 0)
        self.angel.statuses[status] = max(old, duration)
        self.log(f"[상태이상] 천사가 {status} 상태에 걸렸습니다.")


    def apply_random_general_status(self) -> None:
        """일반 상태이상 6종 중 하나를 무작위로 부여한다."""
        status = random.choice(["마비", "독", "부식", "감각차단", "근육파열", "골격계손상"])
        self.apply_status(status)


    def focus_action_command(self) -> None:
        """선택된 집중전투 행동을 실행한다."""
        self.register_player_action_declaration()
        action = self.combat_action_var.get() if getattr(self, "combat_action_var", None) is not None else "공격"
        if action == "브레이크":
            self.focus_break_command()
        elif action == "방어":
            self.focus_defend_command()
        else:
            self.focus_attack_command()


    def focus_attack_command(self) -> None:
        if not self.current_enemy:
            self.refresh_focus_panel()
            return

        self.prepare_opening_pattern_warning(self.current_enemy)
        self.apply_action_status_tick()
        if self.check_game_over():
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.paralysis_blocks_action():
            self.enemy_turn(self.current_enemy)
            self.update_status()
            self.refresh_focus_panel()
            return

        attr = self.combat_attr_var.get() if self.combat_attr_var else "무속성"
        part = self.combat_part_var.get() if self.combat_part_var else "머리"

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "")
        block_damage = (
            self.current_enemy.rank == "elite"
            and pending_pattern == "wounded_beast_resistance"
        )
        self.angel_attack(self.current_enemy, attr, part, auto=False, block_damage=block_damage, ignore_hit=bool(pending_pattern))

        # 특수전조 pending 상태에서는 HP 0 체크보다 패턴 해결이 우선이다.
        # 특히 11~15층 사망유예는 공격으로 HP를 다시 0 이하로 만들어도 실패 패턴을 진행해야 한다.
        if self.current_enemy and pending_pattern:
            self.enemy_turn(self.current_enemy, player_action="attack", break_attr=attr)
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.current_enemy and self.current_enemy.hp <= 0:
            if self.current_enemy.rank == "fairy":
                self.log("침식된 요정은 바스라져 허무 속으로 가라앉는다.", "system")
            self.finish_focus_enemy()
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.current_enemy:
            self.enemy_turn(self.current_enemy, player_action="attack")

        self.update_status()
        self.refresh_focus_panel()


    def reset_focus_guard_overheat_count(self) -> None:
        """집중전투별 가드 오버히트 카운트 초기화."""
        self.focus_guard_count = 0

    def apply_guard_overheat_if_needed(self) -> None:
        """일반 가드 3회마다 코어에 최대 내구도 10% 방어무시 피해."""
        self.focus_guard_count = getattr(self, "focus_guard_count", 0) + 1
        if self.focus_guard_count % 3 != 0:
            return

        core = self.angel.parts["코어"]
        if core.destroyed:
            return
        damage = max(1, int(core.max_hp * 0.10))
        actual = core.damage(damage)
        self.log("가드 오버히트 데미지.", "danger")
        self.log(f"코어에 최대 내구도 10% 방어무시 피해. {actual} 피해.", "danger")
        if core.destroyed:
            self.log(self.destroyed_part_log("코어"))


    def focus_defend_command(self) -> None:
        """방어: 이번 턴 공격하지 않고 적 피해를 10%만 받는다."""
        if not self.current_enemy:
            self.refresh_focus_panel()
            return

        self.prepare_opening_pattern_warning(self.current_enemy)
        self.apply_action_status_tick()
        if self.check_game_over():
            self.update_status()
            self.refresh_focus_panel()
            return

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "")
        self.log("천사가 방어 자세를 취합니다. 이번 턴 받는 피해가 크게 감소합니다.", "system")
        self.enemy_turn(self.current_enemy, player_action="defend", incoming_damage_multiplier=0.1)

        # 전조 해제를 위해 사용한 가드는 오버히트 카운트에서 제외한다.
        # 허무를 흩날리는 요정 전투는 가드 오버히트 예외로 처리한다.
        if not pending_pattern and self.current_enemy and self.current_enemy.rank != "fairy":
            self.apply_guard_overheat_if_needed()

        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()

    def focus_break_command(self) -> None:
        """브레이크: 피해 50% 공격 후, 이번 턴 적 피해를 50%만 받는다."""
        if not self.current_enemy:
            self.refresh_focus_panel()
            return

        self.prepare_opening_pattern_warning(self.current_enemy)
        self.apply_action_status_tick()
        if self.check_game_over():
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.paralysis_blocks_action():
            # 마비로 브레이크 선언 자체가 실패했으므로 특수전조 파훼용 break로 취급하지 않는다.
            self.enemy_turn(self.current_enemy, player_action="paralyzed", incoming_damage_multiplier=0.5)
            self.update_status()
            self.refresh_focus_panel()
            return

        attr = self.combat_attr_var.get() if self.combat_attr_var else "무속성"
        part = self.combat_part_var.get() if self.combat_part_var else "머리"

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "")
        block_damage = (
            self.current_enemy.rank == "elite"
            and pending_pattern == "wounded_beast_resistance"
        )
        suppress_resist_penalty = (
            self.current_enemy.rank in ("elite", "boss")
            and pending_pattern == "grasping_clutch"
            and attr == self.current_enemy.resist_attr
        )
        self.log("천사가 브레이크를 선언합니다. 공격 피해와 받는 피해가 모두 50%로 감소합니다.", "system")
        self.angel_attack(
            self.current_enemy,
            attr,
            part,
            auto=False,
            damage_multiplier=0.5,
            block_damage=block_damage,
            suppress_resist_penalty=suppress_resist_penalty,
            ignore_hit=bool(pending_pattern),
        )

        # 특수전조 pending 상태에서는 HP 0 체크보다 패턴 해결이 우선이다.
        if self.current_enemy and pending_pattern:
            self.enemy_turn(self.current_enemy, player_action="break", break_attr=attr, incoming_damage_multiplier=0.5)
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.current_enemy and self.current_enemy.hp <= 0:
            if self.current_enemy.rank == "fairy":
                self.log("침식된 요정은 바스라져 허무 속으로 가라앉는다.", "system")
            self.finish_focus_enemy()
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.current_enemy:
            self.enemy_turn(self.current_enemy, player_action="break", break_attr=attr, incoming_damage_multiplier=0.5)

        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()

    def focus_escape_command(self) -> None:
        if not self.current_enemy:
            self.refresh_focus_panel()
            return
        self.prepare_opening_pattern_warning(self.current_enemy)
        self.register_player_action_declaration()

        if self.current_enemy.rank == "gate_sinner":
            self.log("도주 시도. 현재 도주 성공 확률: 100%")
            self.log("천사는 문을 향해 매달린 죄인에게서 이탈했습니다.")
            self.current_enemy = None
            self.current_tile = None
            self.resist_counter_damage_multiplier = 1.0
            self.update_status()
            self.refresh_focus_panel()
            return

        escape_chance = self.angel.escape_success_chance()

        if escape_chance <= 0.0:
            self.log("양쪽 다리가 모두 파괴되어 도주할 수 없습니다.")
            self.enemy_turn(self.current_enemy)
            self.update_status()
            self.refresh_focus_panel()
            return

        self.apply_action_status_tick()

        self.log(f"도주 시도. 현재 도주 성공 확률: {escape_chance * 100:.0f}%")
        if random.random() < escape_chance:
            self.log("천사가 전투에서 이탈했습니다.")
            escaped_enemy = self.current_enemy
            if escaped_enemy is not None:
                self.escape_from_chasing_elite_if_needed(escaped_enemy)
            self.current_enemy = None
            self.current_tile = None
            self.resist_counter_damage_multiplier = 1.0
            self.resolve_pending_elite_chase()
        else:
            self.log("도주 실패.")
            self.enemy_turn(self.current_enemy)

        self.update_status()
        self.refresh_focus_panel()


    def use_all_evil_overdrive(self) -> None:
        """고유등급 잔재: 이 세상의 모든 악의 전용 영구 오버드라이브."""
        if not self.current_enemy:
            self.refresh_focus_panel()
            return

        tier = max(0, self.angel.corruption // 10)
        multiplier = 2.0 + tier * 0.5
        damage = max(1, int(self.angel.attack * multiplier))
        self.current_enemy.hp = max(0, self.current_enemy.hp - damage)
        self.angel.corruption += 8

        self.log("고유 오버드라이브 발동: 이 세상의 모든 악의", "danger")
        self.log(f"천사는 이 세상의 모든 악의를 끌어올렸습니다. 공격력 {multiplier:.1f}배 무속성 피해 {damage}.", "danger")
        self.log("악의는 다른 존재에게 치명적이지만, 동시에 천사의 안쪽을 검게 갉아먹습니다.", "danger")
        self.log("침식도 +8%.", "danger")
        self.log(f"적 HP {self.current_enemy.hp}/{self.current_enemy.max_hp}")

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "") if self.current_enemy else ""
        if self.current_enemy and pending_pattern:
            self.enemy_turn(self.current_enemy, player_action="overdrive", break_attr="무속성")
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.current_enemy and self.current_enemy.hp <= 0:
            self.finish_focus_enemy()
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.current_enemy:
            self.enemy_turn(self.current_enemy)
        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()


    def resolve_gate_sinner_with_silent_blade(self) -> None:
        """문을 향해 매달린 죄인을 단죄하고 다음 층으로 진입한다."""
        enemy = self.current_enemy
        self.log("죄인은 안식을 되찾는다.", "system")
        if self.current_tile:
            self.current_tile.kind = "empty"
            self.current_tile.enemy = None
            self.current_tile.item = None
            self.current_tile.visited = True
        self.current_enemy = None
        self.current_tile = None
        self.resist_counter_damage_multiplier = 1.0
        self.reset_focus_guard_overheat_count()

        if self.angel.floor >= max_implemented_floor():
            self.log("더 내려갈 곳은 없습니다.", "system")
            self.update_status()
            self.refresh_focus_panel()
            return

        self.angel.floor += 1
        self.mob_hate_kill_count = 0
        self.mob_hate_level = 0
        self.desire_corruption_spawned_floor = None
        self.reset_floor_action_declaration_state()
        self.dungeon = DungeonMap(self.angel.floor)
        self.initialize_stage6_floor_effects()
        self.initialize_stage7_floor_effects()
        self.log(f"천사가 {stage_name_for_floor(self.angel.floor)} B{self.angel.floor:02d}로 하강했습니다.", "system")
        self.describe_current_area()
        self.update_status()
        self.refresh_focus_panel()


    def use_silent_judgement_blade_overdrive(self) -> None:
        """고유 잔재: 단죄하는 침묵의 칼날 오버드라이브."""
        if not self.current_enemy:
            self.refresh_focus_panel()
            return

        if self.current_enemy.rank == "gate_sinner":
            self.resolve_gate_sinner_with_silent_blade()
            return

        relic = self.angel.get_relic_by_effect("relic_silent_judgement_blade")
        stack = relic.count if relic else 0
        damage_rate = 0.05 * stack
        damage = max(0, int(self.current_enemy.max_hp * damage_rate))

        death_burst_pending = (
            21 <= self.angel.floor <= 25
            and getattr(self.current_enemy, "pending_special_pattern", "") == "death_corruption_burst"
        )

        if damage > 0:
            self.current_enemy.hp = max(0, self.current_enemy.hp - damage)

        self.log("오버드라이브 발동: 단죄하는 침묵의 칼날", "danger")
        self.log(f"침묵의 칼날이 죄업을 가릅니다. 스택 {stack}개, 적 최대 HP의 {int(damage_rate * 100)}% 방어무시 피해 {damage}.", "danger")
        self.log(f"적 HP {self.current_enemy.hp}/{self.current_enemy.max_hp}")

        if relic and stack > 0 and not death_burst_pending:
            self.angel.consume_silent_judgement_blade_stacks(stack)
            self.log("단죄하는 침묵의 칼날에 깃든 힘을 전부 소모했습니다.", "system")
        elif death_burst_pending:
            self.log("사망유예 전조 속에서 칼날의 힘은 소모되지 않았습니다.", "system")

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "") if self.current_enemy else ""
        if self.current_enemy and pending_pattern:
            action_name = "silent_blade_overdrive" if pending_pattern == "death_corruption_burst" and 21 <= self.angel.floor <= 25 else "overdrive"
            self.enemy_turn(self.current_enemy, player_action=action_name)
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.current_enemy and self.current_enemy.hp <= 0:
            self.finish_focus_enemy()
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.current_enemy:
            self.enemy_turn(self.current_enemy)
        self.update_status()
        self.check_game_over()
        self.refresh_focus_panel()


    def focus_bomb_command(self) -> None:
        if not self.current_enemy:
            self.refresh_focus_panel()
            return
        self.register_player_action_declaration()
        if not self.combat_bomb_var:
            self.show_info_top("오버드라이브 없음", "사용 가능한 속성 오버드라이브이 없습니다.")
            return

        bomb_name = self.combat_bomb_var.get()
        if bomb_name == "이 세상의 모든 악의":
            if not self.angel.has_relic_effect("relic_all_evil"):
                self.show_info_top("오버드라이브 없음", "이 세상의 모든 악의를 사용할 수 없습니다.")
                self.refresh_focus_panel()
                return
            self.use_all_evil_overdrive()
            return

        if bomb_name == "단죄하는 침묵의 칼날":
            if not self.angel.has_relic_effect("relic_silent_judgement_blade"):
                self.show_info_top("오버드라이브 없음", "단죄하는 침묵의 칼날을 사용할 수 없습니다.")
                self.refresh_focus_panel()
                return
            self.use_silent_judgement_blade_overdrive()
            return

        if bomb_name == "인과율을 고정시키는 나선의 가시":
            self.use_causality_spiral_thorn_overdrive()
            return

        item = self.angel.items.get(bomb_name)
        if not item or item.kind != "overdrive":
            self.show_info_top("오버드라이브 없음", "선택한 오버드라이브을 사용할 수 없습니다.")
            self.refresh_focus_panel()
            return

        attr_mult = self.attribute_multiplier(item.attribute, self.current_enemy)
        base_damage = max(1, int(self.angel.attack * 1.5))
        damage = max(1, int(base_damage * attr_mult))
        self.current_enemy.hp = max(0, self.current_enemy.hp - damage)
        self.angel.consume_item(item.name)

        self.log(f"{item.name} 발동. {item.attribute} 오버드라이브 피해 {damage}. 적 HP {self.current_enemy.hp}/{self.current_enemy.max_hp}")
        if attr_mult == 2.0:
            self.log("천사의 강한 의지가 이형체를 완벽하게 꿰뚫어버립니다!")
        elif attr_mult == 0.5:
            self.log("오버드라이브 속성이 내성에 막혔습니다. 피해 반감.")

        pending_pattern = getattr(self.current_enemy, "pending_special_pattern", "") if self.current_enemy else ""
        if self.current_enemy and pending_pattern:
            self.enemy_turn(self.current_enemy, player_action="overdrive", break_attr=item.attribute)
            self.update_status()
            self.check_game_over()
            self.refresh_focus_panel()
            return

        if self.current_enemy and self.current_enemy.hp <= 0:
            self.finish_focus_enemy()
            self.update_status()
            self.refresh_focus_panel()
            return

        if self.current_enemy:
            self.enemy_turn(self.current_enemy)
        self.update_status()
        self.refresh_focus_panel()


    def focus_surrender_command(self) -> None:
        if not self.current_enemy:
            self.refresh_focus_panel()
            return
        self.surrender_from_focus_combat(self.current_enemy, None)
        self.update_status()
        self.refresh_focus_panel()


    def enter_boundary_after_boss35(self) -> None:
        """35층 보스 클리어 후 요람 없이 바로 36층으로 진입하고 저장한다."""
        if self.game_finished:
            return
        self.angel.floor = 36
        self.mob_hate_kill_count = 0
        self.mob_hate_level = 0
        self.desire_corruption_spawned_floor = None
        self.reset_floor_action_declaration_state()
        self.dungeon = DungeonMap(self.angel.floor)
        self.current_enemy = None
        self.current_tile = None
        self.save_operation_state()
        self.log("천사가 세계와 심연의 경계 B36으로 진입했습니다.", "system")
        self.announce_new_floor_after_generation()
        self.update_status()
        self.refresh_focus_panel()


    def make_boss_relic_reward_candidates(self) -> List[Item]:
        """
        5층 단위 보스 처치 보상 후보 생성.
        1등급 잔재 1개, 2등급 잔재 2개를 보여준다.
        가능하면 중복 이름은 피한다.
        """
        candidates: List[Item] = []
        used_names = set()

        tier_1 = make_relic_item_by_tier(1)
        candidates.append(tier_1)
        used_names.add(tier_1.name)

        attempts = 0
        while len(candidates) < 3 and attempts < 100:
            attempts += 1
            item = make_relic_item_by_tier(2)
            if item.name in used_names:
                continue
            candidates.append(item)
            used_names.add(item.name)

        while len(candidates) < 3:
            candidates.append(make_relic_item_by_tier(2))

        random.shuffle(candidates)
        return candidates

    def grant_boss_relic_reward(self) -> None:
        """보스 처치 후 성자의 잔재 선택 보상을 지급한다."""
        candidates = self.make_boss_relic_reward_candidates()
        selected = self.select_boss_relic_reward(candidates)

        if selected is None:
            # 창 닫기를 막고 있지만 예외 상황에서는 첫 번째 후보를 지급한다.
            selected = candidates[0]

        self.angel.add_item(selected)
        self.log(f"성자의 잔재 획득: {selected.name}", "system")
        self.log(f"성물 설명 : {selected.description}")


    def finish_focus_enemy(self) -> None:
        """엘리트/보스 집중전투 적 처치 처리."""
        if not self.current_enemy:
            return

        enemy = self.current_enemy
        effective_floor = self.enemy_effective_floor(enemy)

        if enemy.rank == "fairy":
            if self.current_tile:
                self.current_tile.kind = "empty"
                self.current_tile.enemy = None
                self.current_tile.item = None
                self.current_tile.visited = True
            self.current_enemy = None
            self.current_tile = None
            self.resist_counter_damage_multiplier = 1.0
            self.reset_focus_guard_overheat_count()
            self.update_status()
            self.refresh_focus_panel()
            return

        if enemy.rank == "gate_sinner":
            enemy.hp = 1
            self.log("단죄를 원하는 비참한 죄인에게 합당한 안식을 안겨라.", "system")
            self.update_status()
            self.refresh_focus_panel()
            return

        if (
            (
                11 <= effective_floor <= 25
                and enemy.rank in ("elite", "boss")
            )
            or (
                self.angel.floor in (30, 35, 38)
                and enemy.rank == "boss"
            )
        ) and not getattr(enemy, "is_angel_shadow", False) and not getattr(enemy, "death_burst_resolved", False):
            enemy.death_burst_pending = True
            enemy.hp = 1
            enemy.pending_special_pattern = "death_corruption_burst"
            if self.angel.floor == 38 and enemy.rank == "boss":
                self.log("[WARNING] [더 이상 눈물을 흘리지 않는 천사]는 쓰러지고, 코어를 드러냅니다. 그녀의 코어는 한계에 다다른 상태입니다.", "danger")
            elif self.angel.floor == 35 and enemy.rank == "boss":
                self.log("[WARNING] 모든 시공간이 뒤틀리고 혼돈이 심연과 함께 춤을 춘다. 예정된 파멸을 저지하기 위해서는 강력한 힘을 사용해 맞부딫쳐야한다.", "danger")
            elif self.angel.floor == 30 and enemy.rank == "boss":
                self.log("[WARNING] 폭군의 마지막 분노가 끓어오르고 있다. 폭군의 뒤틀린 심장에 마지막 분노와 오만이 흘러넘친다.", "danger")
            elif 21 <= effective_floor <= 25:
                if enemy.rank == "boss":
                    self.log("[WARNING] 침묵한 죄업의 심판자가 자신의 죄에 대한 마지막 심판을 시작하려고 합니다.", "danger")
                else:
                    self.log(f"[WARNING] {enemy.name}이/가 죄인의 마지막 단말마를 내지르며 발악합니다!", "danger")
                self.log("단죄하십시오. 단죄하십시오. 죄인에게 마지막 단죄의 칼날을 꽃아 넣으십시오.", "danger")
            elif 16 <= effective_floor <= 20:
                if enemy.rank == "boss":
                    self.log("[WARNING] 탐식의 허기에 지배당한 영웅은 천사를 잡아먹기 위해 마지막 발악을 합니다! 천사가 위험합니다! 쳐내야 합니다!", "danger")
                else:
                    self.log("[WARNING] 상위 이형체가 천사를 잡아먹기 위해 마지막 발악을 합니다! 천사가 위험합니다! 쳐내야 합니다!", "danger")
            else:
                self.log("[WARNING] 상위 이형체의 내부에서 부패의 힘이 폭주해 흘러 넘치고 있습니다! 천사가 위험합니다! 막아내야 합니다!", "danger")
            self.refresh_focus_panel()
            self.update_status()
            return

        self.log(f"{enemy.name} 격파.")
        self.log(f'천사: "{self.angel.victory_quote(enemy.rank)}"', "angel")

        if getattr(enemy, "is_angel_shadow", False):
            loot = make_enhance_item(corrupted=True)
            self.angel.add_item(loot)
            self.log(f"침식된 강화 재료 획득: {loot.name}", "system")
            self.log(f"설명 : {loot.description}")
        elif enemy.rank == "boss":
            if self.angel.floor == 15 and self.angel.statuses:
                self.angel.statuses.clear()
                self.log("보스전 종료. 천사의 모든 상태이상이 제거되었습니다.", "system")
            self.grant_boss_relic_reward()
        else:
            heart = make_deep_abyss_heart()
            self.angel.add_item(heart)
            self.log(f"획득: {heart.name}", "system")
            self.log(f"설명 : {heart.description}")

            loot = self.make_elite_reward_item()
            self.angel.add_item(loot)
            if loot.kind == "relic":
                self.log(f"성자의 잔재 획득: {loot.name}", "system")
                self.log(f"성물 설명 : {loot.description}")
            else:
                self.log(f"전리품 획득: {loot.name}", "system")
                self.log(f"설명 : {loot.description}")

            self.try_spawn_desire_corruption()

        removed_count = self.remove_enemy_from_map(enemy)
        if removed_count == 0:
            x, y = self.dungeon.player_pos
            tile = self.dungeon.grid[y][x]
            if tile.enemy == enemy:
                tile.kind = "empty"
                tile.enemy = None
                tile.item = None

        if enemy.rank == "boss":
            self.current_enemy = None
            self.current_tile = None

            if self.angel.floor == 5:
                self.log("심연 핵심체가 무너지자, 붉게 식은 어둠 속에서 천사의 요람이 모습을 드러냅니다.", "system")
                self.log("천사는 잠시 그 앞에 멈춰섭니다. 다음 심연은 이미 그녀를 부르고 있습니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(6))
                return

            if self.angel.floor == 10:
                self.log("심연 핵심체가 무너지자, 붉게 식은 어둠 속에서 천사의 요람이 모습을 드러냅니다.", "system")
                self.log("천사는 잠시 그 앞에 멈춰섭니다. 더 깊은 부패의 심연이 그녀를 기다리고 있습니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(11))
                return

            if self.angel.floor == 15:
                self.log("심연 핵심체가 무너지자, 붉게 식은 어둠 속에서 천사의 요람이 모습을 드러냅니다.", "system")
                self.log("천사는 잠시 그 앞에 멈춰섭니다. 폭주하는 욕망의 심연이 그녀를 기다리고 있습니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(16))
                return

            if self.angel.floor == 20:
                self.log("심연 핵심체가 무너지자, 황흑색 허기 너머로 더 깊은 침묵이 열립니다.", "system")
                self.log("천사는 다음 심연으로 내려갑니다. 그곳에는 말하지 못한 죄업들이 가라앉아 있습니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(21))
                return

            if self.angel.floor == 25:
                if "단죄하는 침묵의 칼날" in self.angel.items:
                    del self.angel.items["단죄하는 침묵의 칼날"]
                    self.log("침묵하는 단죄의 칼날은 자신의 사명을 다하고 부서졌다", "system")
                self.log("심연 핵심체가 무너지자, 침묵한 죄업 너머로 잿빛 심판의 폐허가 열립니다.", "system")
                self.log("천사는 다음 심연으로 내려갑니다. 그곳에는 무너진 판결의 재만이 남아 있습니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(26))
                return

            if self.angel.floor == 30:
                self.log("심연 핵심체가 무너지자, 분노와 오만의 폭주 너머로 뒤틀린 회랑이 열립니다.", "system")
                self.log("천사는 처음 보는 회랑을 향해 하강합니다.", "system")
                self.run_after_logs(lambda: self.enter_transition_pod_after_boss(31))
                return

            if self.angel.floor == 35:
                self.log("혼돈과 경계를 흐리는 자가 무너지자, 세계와 심연의 경계가 열립니다.", "system")
                self.log("천사는 최후의 전투를 준비하기 위해 경계 너머로 나아갑니다.", "system")
                self.run_after_logs(self.enter_boundary_after_boss35)
                return

            if self.angel.floor == 38:
                self.log("최후의 수호자가 바스라지자, 더 아래의 최하층이 열립니다.", "system")
                self.log("천사는 천사의 눈물이 있는 곳으로 내려갑니다.", "system")
                self.run_after_logs(self.victory_ending)
                return

            if self.angel.floor >= max_implemented_floor():
                self.log("심연 핵심체가 무너지자, 마지막 천사의 요람이 심연 끝자락에 모습을 드러냅니다.", "system")
                self.log("천사는 마지막 휴식 앞에 멈춰섭니다. 천사의 눈물은 이제 바로 아래에 있습니다.", "system")
                self.run_after_logs(self.enter_final_pod_before_ending)
                return

        self.current_enemy = None
        self.current_tile = None
        self.resolve_pending_elite_chase()
