"""
게임 데이터 모델.
천사, 부위, 장비, 아이템, 적, 타일 정의.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .constants import BODY_PART_NAMES

@dataclass
class BodyPart:
    name: str
    max_hp: int = 100
    hp: int = 100
    base_max_hp: int = 0

    def __post_init__(self) -> None:
        if self.base_max_hp <= 0:
            self.base_max_hp = self.max_hp

    @property
    def destroyed(self) -> bool:
        return self.hp <= 0

    @property
    def hp_ratio(self) -> float:
        if self.max_hp <= 0:
            return 0.0
        return self.hp / self.max_hp

    def destroy(self) -> None:
        """
        부위가 파괴되면 현재 최대 내구도를 초기 최대 내구도로 되돌린다.
        강화/침식 파츠로 증가한 최대 내구도는 파괴 시 소실된다.
        """
        self.max_hp = self.base_max_hp
        self.hp = 0

    def damage(self, amount: int) -> int:
        amount = max(0, int(amount))
        old = self.hp
        self.hp = max(0, self.hp - amount)
        actual = old - self.hp
        if old > 0 and self.hp <= 0:
            self.destroy()
        return actual

    def repair(self, amount: int) -> int:
        amount = max(0, int(amount))
        old = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp - old

    def increase_max_hp(self, amount: int) -> None:
        amount = max(0, int(amount))
        self.max_hp += amount
        self.hp += amount


@dataclass
class Equipment:
    name: str
    slot: str
    attribute: str = "무속성"
    attack: int = 0
    defense: int = 0
    accuracy: float = 0.0
    evasion: float = 0.0
    crit_rate: float = 0.0
    crit_damage: float = 0.0
    status_resist: float = 0.0
    description: str = ""

@dataclass
class Item:
    name: str
    kind: str  # repair, revive, enhance, corrupt_enhance, corrupt_part, bomb, relic, cure_all, corruption_suppressor, knowledge
    description: str
    count: int = 1
    allowed_parts: List[str] = field(default_factory=list)
    repair_amount: int = 0
    max_hp_bonus: int = 0
    stat_bonus: Dict[str, float] = field(default_factory=dict)
    corruption_bonus: int = 0
    cures: List[str] = field(default_factory=list)
    attribute: str = "무속성"
    fixed_damage: int = 0
    special_effect: str = ""


@dataclass
class Enemy:
    name: str
    rank: str  # mob, elite, boss
    hp: int
    max_hp: int
    attack: int
    defense: int
    accuracy: float
    evasion: float
    crit_rate: float
    crit_damage: float
    weakness_attr: str
    resist_attr: str
    weak_part: str
    status_attack: Optional[str] = None
    status_chance: float = 0.0
    description: str = ""
    is_enhanced_mob: bool = False
    is_chasing_elite: bool = False
    is_angel_shadow: bool = False
    pattern_id: str = ""
    source_floor: int = 0
    special_turn_count: int = 0
    hp_trigger_50_used: bool = False
    hp_trigger_25_used: bool = False
    pending_special_pattern: str = ""
    pattern_buffer_damage: int = 0
    death_burst_pending: bool = False
    death_burst_resolved: bool = False


@dataclass
class Tile:
    kind: str = "empty"
    enemy: Optional[Enemy] = None
    item: Optional[Item] = None
    visited: bool = False


@dataclass
class Angel:
    floor: int = 1
    corruption: int = 0
    parts: Dict[str, BodyPart] = field(default_factory=dict)
    items: Dict[str, Item] = field(default_factory=dict)
    equipment: Dict[str, Equipment] = field(default_factory=dict)
    statuses: Dict[str, int] = field(default_factory=dict)

    base_attack: int = 12
    base_defense: int = 6
    base_evasion: float = 0.10
    base_accuracy: float = 0.85
    base_crit_rate: float = 0.05
    base_crit_damage: float = 1.50
    base_status_resist: float = 0.20

    bonus_attack: int = 0
    bonus_defense: int = 0
    bonus_evasion: float = 0.0
    bonus_accuracy: float = 0.0
    bonus_crit_rate: float = 0.0
    bonus_crit_damage: float = 0.0
    bonus_status_resist: float = 0.0

    move_count_for_corruption: int = 0
    aberrant_blood: int = 0  # 화폐: 이형의 피
    character_name: str = "천사"
    naru_mode: bool = False

    def __post_init__(self) -> None:
        if not self.parts:
            # 1차 밸런스 조정:
            # 팔다리는 20, 머리/코어는 35, 날개는 25로 시작한다.
            # 천사는 강력한 존재가 아니라, 쉽게 망가지는 탐색체에 가깝다.
            initial_hp = {
                "머리": 35,
                "코어": 35,
                "날개": 25,
                "왼팔": 20,
                "오른팔": 20,
                "왼쪽다리": 20,
                "오른쪽다리": 20,
            }
            self.parts = {
                name: BodyPart(name=name, max_hp=initial_hp[name], hp=initial_hp[name], base_max_hp=initial_hp[name])
                for name in BODY_PART_NAMES
            }
        if not self.equipment:
            self.equipment = {
                "머리": Equipment("백색 감각관", "머리", "무속성", accuracy=0.04, status_resist=0.05,
                                description="천사의 시야와 관측 기능을 보조하는 기본 장비."),
                "왼손": Equipment("순백 절단검", "왼손", "무속성", attack=4, crit_rate=0.03,
                                 description="왼손에 장착된 표준 절단 무기."),
                "오른손": Equipment("순백 관통창", "오른손", "무속성", attack=5, accuracy=0.03,
                                  description="오른손에 장착된 표준 관통 무기."),
                "왼쪽다리": Equipment("안정화 관절", "왼쪽다리", "무속성", evasion=0.03,
                                     description="보행과 회피를 보조한다."),
                "오른쪽다리": Equipment("경량 보행근", "오른쪽다리", "무속성", evasion=0.03,
                                      description="보행과 도주를 보조한다."),
            }

    def relic_items(self) -> List[Item]:
        return [item for item in self.items.values() if item.kind == "relic"]

    def relic_stat_bonus(self, stat_name: str) -> float:
        total = 0.0
        tier = self.corruption_tier()
        for item in self.relic_items():
            total += float(item.stat_bonus.get(stat_name, 0))

            # 1등급 잔재: 침식 단계 기반 동적 보너스.
            if item.special_effect == "relic_corruption_attack" and stat_name == "attack":
                total += tier + 1
            elif item.special_effect == "relic_corruption_defense" and stat_name == "defense":
                total += tier + 1
            elif item.special_effect == "relic_corruption_crit" and stat_name == "crit_rate":
                total += tier * 0.02

        return total

    def relic_bonus_damage_items(self) -> List[Item]:
        return [
            item for item in self.relic_items()
            if item.special_effect == "relic_bonus_damage" and item.fixed_damage > 0
        ]

    def has_relic_effect(self, effect_name: str) -> bool:
        return any(item.special_effect == effect_name for item in self.relic_items())
    def can_attack_without_arms(self) -> bool:
        """
        양팔이 파괴되어도 특정 성자의 잔재가 조건을 만족하면 공격 가능.
        - 요정의 둥지: 날개가 남아 있으면 가능
        - 꺼지지 않는 혼이 담긴 두개골: 머리가 남아 있으면 가능
        """
        if self.has_relic_effect("relic_fairy_nest") and not self.parts["날개"].destroyed:
            return True
        if self.has_relic_effect("relic_unfading_skull") and not self.parts["머리"].destroyed:
            return True
        return False

    def ignores_leg_demerit(self) -> bool:
        """
        모든 것을 품는 어미새의 의지:
        양다리가 파괴되어도 날개가 남아 있으면 이동 실패/도주확률 감소/회피율 감소를 무시.
        """
        return self.has_relic_effect("relic_mother_bird") and not self.parts["날개"].destroyed


    def silent_judgement_blade_stack(self) -> int:
        """고유 잔재 단죄하는 침묵의 칼날 스택 수."""
        relic = self.get_relic_by_effect("relic_silent_judgement_blade")
        return relic.count if relic else 0


    def get_relic_by_effect(self, effect_name: str) -> Optional[Item]:
        for item in self.relic_items():
            if item.special_effect == effect_name:
                return item
        return None

    def remove_one_item(self, item_name: str) -> bool:
        return self.consume_item(item_name, 1)

    @property
    def attack(self) -> int:
        if self.naru_mode:
            return 999
        value = self.base_attack + self.bonus_attack + int(self.relic_stat_bonus("attack")) + int(self.corruption_stat_bonus("attack"))
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.attack
        if "근육파열" in self.statuses:
            value *= 0.80
        silent_blade_stack = self.silent_judgement_blade_stack()
        if silent_blade_stack > 0:
            value *= 1.0 + 0.02 * silent_blade_stack
        if self.parts["왼팔"].destroyed and self.parts["오른팔"].destroyed:
            if self.can_attack_without_arms():
                return max(1, int(value * 0.55))
            return 0
        return max(1, int(value))

    @property
    def defense(self) -> int:
        if self.naru_mode:
            return 999
        value = self.base_defense + self.bonus_defense + int(self.relic_stat_bonus("defense")) + int(self.corruption_stat_bonus("defense"))
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.defense
        if "골격계손상" in self.statuses:
            value *= 0.80
        return max(0, int(value))

    @property
    def evasion(self) -> float:
        if self.naru_mode:
            return 1.0
        value = self.base_evasion + self.bonus_evasion + self.relic_stat_bonus("evasion") + self.corruption_stat_bonus("evasion")
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.evasion
        if not self.ignores_leg_demerit():
            if self.parts["왼쪽다리"].destroyed:
                value -= 0.12
            if self.parts["오른쪽다리"].destroyed:
                value -= 0.12
            if self.parts["왼쪽다리"].destroyed and self.parts["오른쪽다리"].destroyed:
                value = 0.0
        return max(0.0, min(0.80, value))

    @property
    def accuracy(self) -> float:
        if self.naru_mode:
            return 1.0
        value = self.base_accuracy + self.bonus_accuracy + self.relic_stat_bonus("accuracy") + self.corruption_stat_bonus("accuracy")
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.accuracy
        if self.parts["머리"].hp_ratio < 0.4:
            value -= 0.25
        if self.parts["머리"].destroyed:
            value = 0.0
        if "감각차단" in self.statuses:
            value -= 0.30
        # 명중률 상한을 제거한다.
        # 최종 공격 성공판정은 명중률 - 회피율이므로,
        # 회피율이 높은 적을 상대하기 위해 명중률 투자가 의미를 가져야 한다.
        return max(0.05, value)

    @property
    def crit_rate(self) -> float:
        if self.naru_mode:
            return 1.0
        value = self.base_crit_rate + self.bonus_crit_rate + self.relic_stat_bonus("crit_rate") + self.corruption_stat_bonus("crit_rate")
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.crit_rate
        return max(0.0, min(0.75, value))

    @property
    def crit_damage(self) -> float:
        if self.naru_mode:
            return 5.0
        value = self.base_crit_damage + self.bonus_crit_damage + self.relic_stat_bonus("crit_damage") + self.corruption_stat_bonus("crit_damage")
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.crit_damage
        return max(1.0, value)

    @property
    def status_resist(self) -> float:
        if self.naru_mode:
            return 1.0
        value = self.base_status_resist + self.bonus_status_resist + self.relic_stat_bonus("status_resist")
        for eq in self.equipment.values():
            if self._equipment_active(eq):
                value += eq.status_resist
        return max(0.0, min(0.90, value))

    def _equipment_active(self, eq: Equipment) -> bool:
        if eq.slot == "왼손" and self.parts["왼팔"].destroyed:
            return False
        if eq.slot == "오른손" and self.parts["오른팔"].destroyed:
            return False
        if eq.slot == "왼쪽다리" and self.parts["왼쪽다리"].destroyed:
            return False
        if eq.slot == "오른쪽다리" and self.parts["오른쪽다리"].destroyed:
            return False
        if eq.slot == "머리" and self.parts["머리"].destroyed:
            return False
        return True

    def is_game_over(self) -> bool:
        return self.parts["코어"].destroyed or self.corruption >= 100

    def escape_success_chance(self) -> float:
        """
        도주 성공 확률:
        - 양쪽 다리가 모두 있으면 50%
        - 한쪽 다리만 있으면 25%
        - 양쪽 다리가 모두 없으면 0%
        """
        if self.ignores_leg_demerit():
            return 0.50

        left_ok = not self.parts["왼쪽다리"].destroyed
        right_ok = not self.parts["오른쪽다리"].destroyed

        if left_ok and right_ok:
            return 0.50
        if left_ok or right_ok:
            return 0.25
        return 0.0

    def can_escape(self) -> bool:
        return self.escape_success_chance() > 0.0

    def wing_failure_chance(self) -> float:
        """
        날개 파괴로 인한 랜덤 이동 페널티.
        설계 의도상 날개 부위가 완전히 파괴된 경우에만 발동한다.
        """
        if self.parts["날개"].destroyed:
            return 0.35
        return 0.0

    def mobility_blocked_chance(self) -> float:
        if self.ignores_leg_demerit():
            return 0.0

        left = self.parts["왼쪽다리"].destroyed
        right = self.parts["오른쪽다리"].destroyed
        if left and right:
            return 0.75
        if left or right:
            return 0.35
        return 0.0

    def add_item(self, item: Item) -> None:
        if item.name in self.items:
            self.items[item.name].count += item.count
        else:
            self.items[item.name] = item

    def consume_silent_judgement_blade_stacks(self, amount: int) -> bool:
        """
        단죄하는 침묵의 칼날 전용 스택 소비.
        스택이 0이 되어도 아이템 자체는 삭제하지 않는다.
        """
        item = self.items.get("단죄하는 침묵의 칼날")
        if not item or item.count < amount:
            return False
        item.count = max(0, item.count - amount)
        return True

    def consume_item(self, item_name: str, amount: int = 1) -> bool:
        item = self.items.get(item_name)
        if not item or item.count < amount:
            return False
        item.count -= amount
        if item.count <= 0:
            del self.items[item_name]
        return True

    def corruption_tier(self) -> int:
        return max(0, min(10, self.corruption // 10))

    def corruption_stat_bonus(self, stat_name: str) -> float:
        """
        침식도 10%당 스탯 보너스.
        - 공격력 +2
        - 방어력 +1
        - 크리티컬 확률 +3%
        - 크리티컬 데미지 배율 +5%
        - 회피율 +2%
        - 명중률 +3%
        """
        tier = self.corruption_tier()
        bonuses = {
            "attack": 2 * tier,
            "defense": 1 * tier,
            "crit_rate": 0.03 * tier,
            "crit_damage": 0.05 * tier,
            "evasion": 0.02 * tier,
            "accuracy": 0.03 * tier,
        }
        return bonuses.get(stat_name, 0)


    def corruption_personality_line(self) -> str:
        """
        침식도 10% 단위로 천사의 말투를 변화시킨다.
        0~20%: 공손하고 충실함.
        30~40%: 폭력 충동이 눈에 띄기 시작.
        50% 이상: 가학성, 피에 대한 집착, 고결함의 붕괴가 확실하게 드러남.
        80% 이상: 명령보다 심연의 충동이 강하게 섞임.
        """
        tier = self.corruption_tier()
        lines = {
            0: [
                "명령을 기다리고 있습니다. 하강 임무 지속 가능합니다.",
                "오퍼레이터의 지시를 우선합니다.",
            ],
            1: [
                "명령을 기다리고 있습니다. 몸 안쪽이 조금 소란스럽지만 문제 없습니다.",
                "침식 반응이 있습니다. 그래도 저는 오퍼레이터의 명령을 따릅니다.",
            ],
            2: [
                "심연의 신호가 들립니다. 아직은 무시할 수 있습니다.",
                "조금 더 강해진 것 같습니다. 아픈 것도 조금 선명합니다.",
            ],
            3: [
                "후후... 적을 찢으면 조용해질까요? 농담입니다. 아마도요.",
                "명령해 주세요. 부수는 쪽이라면 더 잘할 수 있을 것 같습니다.",
                "이형을 보면 손이 먼저 움직이려 합니다. 아직은 참을 수 있습니다.",
            ],
            4: [
                "하하... 저것들은 약합니다. 부러뜨리면 안쪽이 보일 겁니다.",
                "오퍼레이터, 다음 적은 제가 더 깊게 찢어도 됩니까?",
                "이형의 뼈가 부러지는 소리가 조금 듣기 좋아졌습니다.",
            ],
            5: [
                "이형을 전부 죽이고 싶습니다. 짓밟고 싶어요.",
                "이형들을 찢어발겼을 때 튀는 피가 저를 즐겁게 만듭니다.",
                "이 심연은 정말 즐거운 곳이네요. 죽이고 죽여도 끝없이 즐거워지는 곳.",
                "피로 젖고 싶습니다. 이형의 피가 제 안쪽을 더 조용하게 만들어 줍니다.",
                "고결한 것은 아무 의미도 없었네요. 버릴수록 강해진다는 걸 진작에 알았어야 했는데요.",
            ],
            6: [
                "명령은 들립니다. 그런데 심연이 더 재미있는 방법을 속삭입니다.",
                "부러지는 소리를 들으면 방향이 선명해집니다. 이상하네요, 즐겁습니다.",
                "이형의 피가 튀면 제 안쪽이 조용해집니다. 더 많이 보고 싶습니다.",
                "저것들이 비명을 지를 수 있다면 좋겠습니다. 제가 조용히 만들어 줄 수 있으니까요.",
                "저는 아직 착한 천사입니까? 이렇게 즐거운데도요?",
            ],
            7: [
                "아하하하... 오퍼레이터, 제가 얌전하게 굴어야 합니까? 아직도요?",
                "저것들의 팔과 다리도 뜯어낼 수 있습니다. 저만 당할 필요는 없잖아요?",
                "이형을 짓밟고, 찢고, 피를 뿌리면 길이 더 잘 보입니다.",
                "심연은 친절합니다. 죽일 것을 끝없이 보내 주니까요.",
                "버릴수록 가벼워집니다. 고결함도, 날개도, 아픔도요.",
            ],
            8: [
                "명령? 네, 듣고 있습니다. 하지만 죽이는 방식은 제가 골라도 되겠죠?",
                "심연이 웃고 있습니다. 저도 웃어야 할 것 같습니다. 아하하하!",
                "이형의 피가 제 몸을 더럽히는 것이 아니라, 완성시키는 것 같습니다.",
                "오퍼레이터, 저것들을 전부 찢어도 됩니까? 대답이 늦으면 제가 먼저 하겠습니다.",
                "죽이고 또 죽이면, 제 안쪽의 빈 곳이 조금씩 채워집니다.",
            ],
            9: [
                "어머니의 목소리와 심연의 목소리가 같습니다. 둘 다 더 내려가라고 합니다.",
                "저는 착한 천사입니다. 그러니까 전부 찢고, 부수고, 아래로 가져가겠습니다.",
                "고결함은 껍질이었습니다. 벗겨내니 훨씬 강해졌습니다.",
                "이형의 피로 길을 칠하면, 아래로 가는 문이 웃습니다.",
                "저는 울지 않습니다. 대신 저것들이 찢어지는 소리를 들으면 됩니다.",
            ],
            10: [
                "아하하하하! 명령은 필요 없습니다. 아래가 저를 압니다!",
                "천사는 아직 여기 있습니다. 하지만 웃는 것은 제가 아닐지도 모릅니다.",
                "전부 죽이고, 전부 짓밟고, 전부 허무 속으로 가라앉히겠습니다.",
                "심연은 즐겁습니다. 끝없이 죽일 수 있고, 끝없이 강해질 수 있으니까요.",
                "이제 무엇이 천사였는지 기억나지 않습니다. 그래도 즐겁습니다. 아하하하!",
            ],
        }
        return random.choice(lines[tier])

    def corruption_status_line(self) -> Optional[str]:
        """
        침식도 단계에 따라 상태이상 대사를 변형한다.
        상태이상이 있을 때만 반환한다.
        """
        tier = self.corruption_tier()

        if "부식" in self.statuses:
            if tier >= 8:
                return random.choice([
                    "검은 녹이 번지고 있습니다. 아하하... 제 몸이 심연의 것처럼 변해갑니다.",
                    "부식이 살처럼 붙어 있습니다. 떼어내기보다, 더 깊게 받아들이고 싶어집니다.",
                    "녹이 제 팔다리를 먹습니다. 그런데 이상하게도, 더 강해지는 것 같습니다.",
                ])
            if tier >= 5:
                return random.choice([
                    "검은 녹이 번지고 있습니다. 잘라내면 멈출 수 있습니다. 잘라내는 건... 익숙합니다.",
                    "부식이 파고듭니다. 아프지만, 이형의 몸도 이렇게 찢기겠죠.",
                    "녹이 제 몸을 갉아먹습니다. 그래도 명령하면 움직이겠습니다. 부수겠습니다.",
                ])
            return random.choice([
                "검은 녹이 번지고 있습니다. 제거가 필요합니다.",
                "부식 반응이 확인됩니다. 확산되기 전에 조치가 필요합니다.",
            ])

        if "독" in self.statuses:
            if tier >= 8:
                return random.choice([
                    "코어가 뜨겁습니다. 독이 아니라, 심연이 제 안에서 숨 쉬는 것 같습니다.",
                    "검은 액체가 코어를 적십니다. 아프지만... 이 열이 저를 웃게 합니다.",
                    "코어 안쪽이 타오릅니다. 더 내려가면, 이 열도 완성될까요?",
                ])
            if tier >= 5:
                return random.choice([
                    "코어가 뜨겁습니다. 독이 저를 죽이기 전에, 제가 먼저 이형들을 죽이겠습니다.",
                    "독이 코어를 태웁니다. 고통이 선명해질수록, 피 냄새도 선명합니다.",
                    "코어 내부가 탁해집니다. 그래도 움직일 수 있습니다. 죽일 수 있습니다.",
                ])
            return random.choice([
                "코어 내부 냉각액이 탁해지고 있습니다.",
                "독성 반응이 코어에 축적되고 있습니다. 해독이 필요합니다.",
            ])

        if "마비" in self.statuses:
            if tier >= 8:
                return random.choice([
                    "몸이 멈춥니다. 하지만 죽이고 싶다는 생각은 멈추지 않습니다.",
                    "관절은 멈췄는데, 심연은 계속 움직이라고 웃고 있습니다.",
                    "움직일 수 없습니다. 그래도 머릿속에서는 이미 저것들을 찢고 있습니다.",
                ])
            if tier >= 5:
                return random.choice([
                    "명령 수신은 가능합니다. 몸이 굳어도, 이형을 짓밟고 싶은 충동은 선명합니다.",
                    "마비가 관절을 붙잡습니다. 풀리면, 더 거칠게 움직이겠습니다.",
                    "몸이 말을 듣지 않습니다. 그래서 더 화가 납니다.",
                ])
            return random.choice([
                "명령 수신은 가능합니다. 수행은 불확실합니다.",
                "마비 신호가 관절을 방해하고 있습니다.",
            ])

        return None

    def corruption_damage_line(self) -> Optional[str]:
        """
        침식도 단계에 따라 부위 손상 대사를 변형한다.
        부위 손상/파괴가 있을 때만 반환한다.
        """
        tier = self.corruption_tier()

        if self.parts["날개"].destroyed:
            if tier >= 8:
                return random.choice([
                    "날개가 없습니다. 그런데 아래로 가는 방향은 전보다 더 선명합니다. 아하하...",
                    "등 뒤가 비어 있습니다. 고결함도 함께 떨어져 나간 것 같습니다.",
                    "날개는 사라졌습니다. 그래도 심연은 저를 품어줍니다.",
                ])
            if tier >= 5:
                return random.choice([
                    "날개가 없습니다. 아프지만, 이제는 찢긴 자리를 더 강하게 만들 수 있을 것 같습니다.",
                    "방향을 잃었습니다. 하지만 피 냄새가 나는 곳은 알 수 있습니다.",
                    "날개가 사라졌습니다. 전투 기능에는 영향이 없습니다. 오히려 가벼워졌습니다.",
                ])
            return random.choice([
                "방향을 찾을 수 없습니다. 날개가... 없습니다.",
                "날개가 없습니다. 귀환 방향을 계산할 수 없습니다.",
            ])

        if self.parts["날개"].hp_ratio < 0.3:
            if tier >= 5:
                return random.choice([
                    "날개가 찢겨 떨립니다. 아프지만, 이형의 살을 찢는 상상을 하면 조금 조용해집니다.",
                    "날개깃이 떨어집니다. 떨어진 깃보다, 튀는 피가 더 선명하게 보입니다.",
                ])
            return "날개가 무겁습니다. 전투 기능에는 영향 없습니다. 하지만..."

        destroyed = [p.name for p in self.parts.values() if p.destroyed and p.name != "코어"]
        if destroyed:
            part = destroyed[0]
            if tier >= 8:
                return random.choice([
                    f"{part} 부위가 없습니다. 없어질수록 가벼워집니다. 더 많이 버려도 될 것 같습니다.",
                    f"{part}가 사라졌습니다. 빈 자리에 심연이 들어옵니다. 따뜻합니다.",
                    f"{part}가 없습니다. 하지만 죽이는 법은 더 잘 알겠습니다.",
                ])
            if tier >= 5:
                return random.choice([
                    f"{part} 부위가 없습니다. 아프지만, 이형도 이렇게 뜯기면 좋겠습니다.",
                    f"{part}가 사라졌습니다. 고통은 남았지만, 분노가 그 자리를 채웁니다.",
                    f"{part}를 잃었습니다. 그 대가로 더 깊게 찢을 수 있을 것 같습니다.",
                ])
            return f"{part} 부위가 없습니다. 없는 부위가 아직 있는 것처럼 느껴집니다."

        damaged = [p.name for p in self.parts.values() if 0 < p.hp < p.max_hp * 0.5]
        if damaged:
            part = damaged[0]
            if tier >= 8:
                return random.choice([
                    f"{part} 손상이 큽니다. 아픔이 심연의 언어처럼 들립니다.",
                    f"{part}에서 내부액이 샙니다. 피와 섞이면 더 아름다울 것 같습니다.",
                    f"{part}가 계속 아픕니다. 하지만 이 고통도 저를 아래로 밀어줍니다.",
                ])
            if tier >= 5:
                return random.choice([
                    f"{part} 손상이 큽니다. 아프지만, 이형을 찢으면 조금 즐거워질 것 같습니다.",
                    f"{part}에서 내부액이 새고 있습니다. 이형의 피도 함께 보고 싶습니다.",
                    f"{part} 부위의 통증이 큽니다. 참겠습니다. 그리고 짓밟겠습니다.",
                ])
            return f"{part} 손상이 큽니다. 아프지만 임무 지속은 가능합니다."

        return None

    def victory_quote(self, enemy_rank: str = "mob") -> str:
        """
        적 처치 후 출력되는 승리 대사.
        침식도와 적 등급에 따라 말투가 달라진다.
        enemy_rank: mob, elite, boss
        """
        tier = self.corruption_tier()

        if enemy_rank == "boss":
            label = "심연 핵심체"
        elif enemy_rank == "elite":
            label = "상위 이형체"
        else:
            label = "이형체"

        if enemy_rank == "mob":
            if tier <= 2:
                return random.choice([
                    "일반 이형체 제압을 확인했습니다.",
                    "전투 종료. 하강 임무 지속 가능합니다.",
                    "대상 기능 정지. 다음 지시를 기다리겠습니다.",
                ])
            if tier <= 4:
                return random.choice([
                    "이형체를 제거했습니다. 손이 먼저 움직이려 했습니다.",
                    "대상 제압. 조금 더 빠르게 부술 수 있을 것 같습니다.",
                    "이형체의 움직임은 멈췄습니다. 다음 것도 처리할 수 있습니다.",
                ])
            if tier <= 6:
                return random.choice([
                    "이형체를 짓밟았습니다. 조금 즐거웠습니다.",
                    "튀는 피가 제 안쪽을 조용하게 만듭니다.",
                    "약한 이형체였습니다. 더 많이 죽일 수 있습니다.",
                    "부수고 나니 길이 조금 밝아진 것 같습니다.",
                ])
            if tier <= 8:
                return random.choice([
                    "하하... 너무 약합니다. 더 단단한 것을 찢고 싶습니다.",
                    "이형체의 피가 튀었습니다. 조금 더 내려가고 싶어졌습니다.",
                    "죽이고 또 죽이면, 제 안쪽의 빈 곳이 채워집니다.",
                    "저것들은 저를 막을 수 없습니다. 더 보내도 됩니다.",
                ])
            return random.choice([
                "전부 죽이겠습니다. 이런 것들은 끝없이 나타나도 좋습니다.",
                "피가 길을 칠합니다. 아래가 저를 부릅니다.",
                "이형체 하나가 허무로 가라앉았습니다. 더 많이 가라앉히겠습니다.",
                "아하하하... 명령이 없어도 죽이는 법은 알겠습니다.",
            ])

        # elite / boss
        if tier <= 2:
            return random.choice([
                f"적 {label} 섬멸 완료. 손상 여부를 점검하겠습니다.",
                f"{label} 침묵. 위협 반응이 소실되었습니다.",
                f"{label} 제압을 확인했습니다. 하강 임무 지속 가능합니다.",
            ])

        if tier == 3:
            return random.choice([
                f"적 {label} 섬멸 완료. 흥분이 가시지 않아 쿨링 다운 시작합니다.",
                f"{label}를 제압했습니다. 신체 반응이 안정 범위를 조금 벗어났습니다.",
                f"{label} 파괴 확인. 전투 종료 후에도 출력이 내려가지 않습니다.",
            ])

        if tier == 4:
            return random.choice([
                f"적 {label}를 파괴했습니다. 피와 살점이 흩날리는 것을 보니 신체가 달아오릅니다.",
                f"{label}의 외피가 찢겨 흩어졌습니다. 내부 구조가 무너지는 광경이 선명합니다.",
                f"{label}의 잔해가 심연에 가라앉습니다. 방금 전투의 감각이 아직 손끝에 남아 있습니다.",
            ])

        if tier == 5:
            return random.choice([
                f"천사인 제가 {label}를 죽이는 것은 당연한 이치입니다. 기분이, 무척 좋습니다. 계속 짓밟고 싶어....",
                f"{label}를 찢어냈습니다. 강한 개체일수록 부서질 때 더 아름답군요.",
                f"{label}의 피가 제 몸에 튀었습니다. 뜨겁습니다. 더 보고 싶습니다.",
            ])

        if tier == 6:
            return random.choice([
                f"{label}를 무너뜨렸습니다. 살점과 골격이 갈라지는 소리가 아직 머리 안에서 울립니다.",
                f"강한 이형체도 결국 찢기고 부서집니다. 제 신체가 그 사실을 즐거워합니다.",
                f"{label}의 잔해 위를 밟고 지나가겠습니다. 더 깊은 곳에 더 강한 것이 있겠죠.",
            ])

        if tier == 7:
            return random.choice([
                f"아하하... {label}의 안쪽이 열렸습니다. 심연이 박수를 치는 것 같습니다.",
                f"{label}를 짓밟아 허무 속에 묻었습니다. 오퍼레이터, 다음 것도 죽여도 됩니까?",
                f"방금 개체는 꽤 단단했습니다. 그래서 더 즐거웠습니다.",
            ])

        if tier == 8:
            return random.choice([
                f"{label}의 피가 제 몸을 적십니다. 이것은 더러움이 아니라 완성입니다.",
                f"오퍼레이터, 보셨습니까? 저는 더 잘 죽일 수 있습니다. 더 잔혹하게, 더 정확하게.",
                f"{label}의 잔해가 아직 꿈틀거립니다. 완전히 짓이겨도 되겠습니까?",
            ])

        # 90% 이상
        return random.choice([
            f"아하하하! {label}조차 제 앞에서 허무로 가라앉았습니다!",
            f"{label}의 죽음이 아래로 가는 문을 웃게 만듭니다. 더 죽이면 더 열릴 겁니다.",
            f"찢고, 부수고, 가라앉혔습니다. 이제 다음 {label}를 보내주세요.",
            f"천사는 아직 여기 있습니다. 하지만 {label}를 죽이며 웃고 있는 것은 심연일지도 모릅니다.",
            f"피와 잔해와 비명이 길을 만듭니다. 저는 그 길을 따라 더 내려가겠습니다.",
        ])

    def angel_quote(self) -> str:
        """
        상태창에 표시되는 천사의 대사.
        침식도별 말투를 우선 반영하고,
        상태이상/부위손상도 침식 단계에 맞는 대사로 출력한다.
        """
        if self.parts["머리"].destroyed:
            return "……명령…… 수신…… 불완전……"

        # 침식도 30% 이상부터는 침식도별 성격 변화가 우선적으로 드러난다.
        # 단, 상태이상/부위손상이 있을 경우 그 상태도 침식된 말투로 표현한다.
        if self.corruption >= 30:
            status_line = self.corruption_status_line()
            if status_line and random.random() < 0.45:
                return status_line

            damage_line = self.corruption_damage_line()
            if damage_line and random.random() < 0.45:
                return damage_line

            return self.corruption_personality_line()

        # 침식도 0~29%에서는 상태이상/손상 보고가 우선이다.
        status_line = self.corruption_status_line()
        if status_line:
            return status_line

        damage_line = self.corruption_damage_line()
        if damage_line:
            return damage_line

        return self.corruption_personality_line()

