"""
아이템/적 생성 팩토리.
수복 아이템, 강화 아이템, 성자의 잔재, 침식 파츠, 폭탄, 적 생성 담당.
"""

from __future__ import annotations

import random

from .constants import ATTRIBUTES, BODY_PART_NAMES, WEAK_PARTS, floor_scale, mob_floor_scale, stage_index_for_floor
from .models import Enemy, Item

BOSS_STATUS_CHANCE_BY_FLOOR = {
    5: 0.35,
    10: 0.35,
    15: 0.45,
    20: 0.35,
    25: 0.35,
    30: 0.35,
    35: 0.45,
}

def make_pure_hostility_item() -> Item:
    """방향 지정형 사용 아이템."""
    return Item(
        "순수한 자의 적의",
        "direction_attack",
        "사용 시 방향을 지정한다. 천사의 위치 기준 지정 방향 3칸 내 모든 적의 HP를 감소시킨다. 일반 이형은 현재 HP 30%, 상위 이형체/심연 핵심체는 현재 HP 15% 감소. 사용 후 침식도 +5%.",
        corruption_bonus=5,
        special_effect="pure_hostility",
    )


def make_repair_item(kind: str = "random", floor: int = 1) -> Item:
    """
    회복 아이템 생성.
    - 수복액: 지정 비파괴 부위 최대 내구도 40% 회복
    - 재활성 수복핵: 파괴 부위 재활성 후 최대 내구도 20% 회복
    - 강화 수복액: 11층부터. 지정 비파괴 부위 최대 내구도 60% 회복
    - 강화 재생 수복액: 11층부터. 파괴 부위 재활성 후 최대 내구도 35% 회복
    - 강화 수복액 lv2: 21층부터. 지정 비파괴 부위 최대 내구도 80% 회복
    - 강화 재생 수복액 lv2: 21층부터. 파괴 부위 재활성 후 최대 내구도 50% 회복
    - 바스러져버린 염원: 모든 일반 상태이상 제거
    """
    repair = Item(
        "수복액",
        "repair",
        "지정한 비파괴 부위의 내구도를 최대 내구도의 40%만큼 회복한다. 파괴된 부위에는 사용할 수 없다.",
        repair_amount=40,
    )
    revive = Item(
        "재활성 수복핵",
        "revive",
        "파괴된 지정 부위를 재활성하고 최대 내구도의 20%만큼 내구를 회복한다.",
        repair_amount=20,
    )
    enhanced_repair = Item(
        "강화 수복액",
        "repair",
        "지정한 비파괴 부위의 내구도를 최대 내구도의 60%만큼 회복한다. 파괴된 부위에는 사용할 수 없다.",
        repair_amount=60,
    )
    enhanced_revive = Item(
        "강화 재생 수복액",
        "revive",
        "파괴된 지정 부위를 재활성하고 최대 내구도의 35%만큼 내구를 회복한다.",
        repair_amount=35,
    )
    enhanced_repair_lv2 = Item(
        "강화 수복액 lv2",
        "repair",
        "지정한 비파괴 부위의 내구도를 최대 내구도의 80%만큼 회복한다. 파괴된 부위에는 사용할 수 없다.",
        repair_amount=80,
    )
    enhanced_revive_lv2 = Item(
        "강화 재생 수복액 lv2",
        "revive",
        "파괴된 지정 부위를 재활성하고 최대 내구도의 50%만큼 내구를 회복한다.",
        repair_amount=50,
    )
    wish = Item(
        "바스러져버린 염원",
        "cure_all",
        "사용 시 현재 걸려있는 모든 일반 상태이상을 제거한다.",
    )

    exact = {
        "repair": repair,
        "revive": revive,
        "cure_all": wish,
        "enhanced_repair": enhanced_repair,
        "enhanced_revive": enhanced_revive,
        "enhanced_repair_lv2": enhanced_repair_lv2,
        "enhanced_revive_lv2": enhanced_revive_lv2,
    }
    if kind in exact:
        return exact[kind]

    roll = random.random()
    if floor >= 21:
        if roll < 0.15:
            return repair
        if roll < 0.35:
            return enhanced_repair
        if roll < 0.60:
            return enhanced_repair_lv2
        if roll < 0.70:
            return revive
        if roll < 0.80:
            return enhanced_revive
        if roll < 0.90:
            return enhanced_revive_lv2
        return wish

    if floor >= 11:
        if roll < 0.25:
            return repair
        if roll < 0.60:
            return enhanced_repair
        if roll < 0.75:
            return revive
        if roll < 0.90:
            return enhanced_revive
        return wish

    if roll < 0.65:
        return repair
    if roll < 0.90:
        return revive
    return wish


def make_enhance_item(corrupted: bool = False) -> Item:
    """
    부위 강화 자원 생성.
    일반 강화는 내구도 +4~5 중심의 소폭 강화.
    침식 강화는 기존보다 전체 상승치를 낮춘다.
    """
    if not corrupted:
        choices = [
            Item(
                "순백 근섬유",
                "enhance",
                "팔의 출력 섬유를 보강한다. 공격력 +2, 내구도 +5.",
                allowed_parts=["왼팔", "오른팔"],
                max_hp_bonus=5,
                stat_bonus={"attack": 2},
            ),
            Item(
                "백색 감각관",
                "enhance",
                "머리 감각관을 보정한다. 명중률 +3%, 내구도 +4.",
                allowed_parts=["머리"],
                max_hp_bonus=4,
                stat_bonus={"accuracy": 0.03},
            ),
            Item(
                "안정화 관절",
                "enhance",
                "다리 관절을 안정화한다. 회피율 +2%, 내구도 +5.",
                allowed_parts=["왼쪽다리", "오른쪽다리"],
                max_hp_bonus=5,
                stat_bonus={"evasion": 0.02},
            ),
            Item(
                "경량 보현근",
                "enhance",
                "날개 구조를 가볍게 보강한다. 상태이상 저항 +3%, 내구도 +5.",
                allowed_parts=["날개"],
                max_hp_bonus=5,
                stat_bonus={"status_resist": 0.03},
            ),
            Item(
                "얇은 방어판",
                "enhance",
                "방어 외피를 얇게 덧댄다. 방어력 +1, 내구도 +4.",
                allowed_parts=BODY_PART_NAMES,
                max_hp_bonus=4,
                stat_bonus={"defense": 1},
            ),
        ]
        return random.choice(choices)

    choices = [
        Item(
            "심연 근섬유",
            "corrupt_enhance",
            "팔을 검은 섬유로 채운다. 공격력 +4, 치명타율 +2%, 내구도 +10. 침식도 +6%.",
            allowed_parts=["왼팔", "오른팔"],
            max_hp_bonus=10,
            stat_bonus={"attack": 4, "crit_rate": 0.02},
            corruption_bonus=6,
        ),
        Item(
            "검은 감각핵",
            "corrupt_enhance",
            "심연의 감각을 머리에 심는다. 명중률 +5%, 치명타 배율 +0.15, 내구도 +9. 침식도 +7%.",
            allowed_parts=["머리"],
            max_hp_bonus=9,
            stat_bonus={"accuracy": 0.05, "crit_damage": 0.15},
            corruption_bonus=7,
        ),
        Item(
            "뒤틀린 보행근",
            "corrupt_enhance",
            "다리가 공간의 접힘에 적응한다. 회피율 +4%, 내구도 +10. 침식도 +6%.",
            allowed_parts=["왼쪽다리", "오른쪽다리"],
            max_hp_bonus=10,
            stat_bonus={"evasion": 0.04},
            corruption_bonus=6,
        ),
        Item(
            "검은 깃",
            "corrupt_enhance",
            "날개를 고치지 않는다. 아래로 가는 법을 가르친다. 날개 내구도 +13, 침식도 +10%.",
            allowed_parts=["날개"],
            max_hp_bonus=13,
            stat_bonus={"status_resist": -0.02},
            corruption_bonus=10,
        ),
        Item(
            "허무 골편",
            "corrupt_enhance",
            "방어 구조를 비워낸다. 방어력 +3, 내구도 +9. 침식도 +8%.",
            allowed_parts=BODY_PART_NAMES,
            max_hp_bonus=9,
            stat_bonus={"defense": 3},
            corruption_bonus=8,
        ),
    ]
    return random.choice(choices)


def make_deep_abyss_heart(count: int = 1) -> Item:
    """상위 이형체 처치 보상 재화."""
    return Item(
        "깊은 심연의 심장",
        "abyss_heart",
        "깊고 어두운 심연을 품고 있던 자의 심장. 아직도 멈추지 않고 뛰고 있다.",
        count=count,
    )


def make_tier2_stat_relic_candidates() -> List[Item]:
    """천사의 요람에서 깊은 심연의 심장 3개로 구매 가능한 능력치형 2등급 잔재 후보."""
    return [
        Item(
            "성녀의 눈",
            "relic",
            "성자의 잔재. 소지 중 공격력 +3.",
            stat_bonus={"attack": 3, "relic_tier": 2},
            special_effect="relic_attack_up",
        ),
        Item(
            "순교자의 늑골",
            "relic",
            "성자의 잔재. 소지 중 크리티컬 확률 +4%, 회피율 +2%.",
            stat_bonus={"crit_rate": 0.04, "evasion": 0.02, "relic_tier": 2},
            special_effect="relic_crit_evasion",
        ),
        Item(
            "처단자의 유해",
            "relic",
            "성자의 잔재. 소지 중 방어력 +2.",
            stat_bonus={"defense": 2, "relic_tier": 2},
            special_effect="relic_defense_up",
        ),
        Item(
            "꺼져버린 잿불",
            "relic",
            "성자의 잔재. 소지 중 상태이상 저항 +8%.",
            stat_bonus={"status_resist": 0.08, "relic_tier": 2},
            special_effect="relic_status_resist_up",
        ),
        Item(
            "방랑하는 자의 송곳니",
            "relic",
            "성자의 잔재. 소지 중 크리티컬 데미지 배율 +10%.",
            stat_bonus={"crit_damage": 0.10, "relic_tier": 2},
            special_effect="relic_crit_damage_up",
        ),
        Item(
            "깊은 눈동자 속 그림자",
            "relic",
            "성자의 잔재. 소지 중 명중률 +8%.",
            stat_bonus={"accuracy": 0.08, "relic_tier": 2},
            special_effect="relic_accuracy_up",
        ),
    ]


def make_unique_relic_candidates() -> List[Item]:
    """뒤틀린 욕망의 침식에서 구매 가능한 고유 잔재 후보."""
    return [
        make_unique_relic_item("이 세상의 모든 악의"),
    ]


def make_relic_item(min_grade: int = 3) -> Item:
    """
    성자의 잔재 생성.

    등급 기준:
    - 1등급: 게임 진행 구조를 크게 바꾸는 최상위 잔재
    - 2등급: 강력하지만 조건부이거나 중간 수준의 핵심 잔재
    - 3등급: 범용 보조 잔재

    일반 획득 확률:
    - 3등급 40%
    - 2등급 40%
    - 1등급 20%

    min_grade=2일 경우 2등급 이상, 즉 1~2등급만 등장한다.
    """
    tier_1 = [
        Item(
            "증오하는 자의 여운",
            "relic",
            "성자의 잔재. 이형체와 조우 시 전투 없이 강제로 처치한다. 발동 후 80% 확률로 파괴되며, 파괴 시 침식도 +3%.",
            stat_bonus={"relic_tier": 1},
            special_effect="relic_hate_echo",
        ),
        Item(
            "이형섭식기관",
            "relic",
            "성자의 잔재. 일반 이형을 쓰러트렸을 경우 무작위 비파괴 부위 하나의 내구도를 최대 내구도의 10%만큼 회복한다.",
            stat_bonus={"relic_tier": 1},
            special_effect="relic_aberrant_devourer",
        ),
        Item(
            "분노로 끓어오르는 칼날",
            "relic",
            "성자의 잔재. 침식도가 오를수록 천사의 공격력이 상승한다. 현재 침식단계 +1만큼 공격력이 상승한다.",
            stat_bonus={"relic_tier": 1},
            special_effect="relic_corruption_attack",
        ),
        Item(
            "증오로 단절되는 심상",
            "relic",
            "성자의 잔재. 침식도가 오를수록 천사의 방어력이 상승한다. 현재 침식단계 +1만큼 방어력이 상승한다.",
            stat_bonus={"relic_tier": 1},
            special_effect="relic_corruption_defense",
        ),
        Item(
            "슬픔이 사무치는 손톱",
            "relic",
            "성자의 잔재. 침식도가 오를수록 천사의 크리티컬 확률이 상승한다. 현재 침식단계 x2%만큼 크리티컬 확률이 상승한다.",
            stat_bonus={"relic_tier": 1},
            special_effect="relic_corruption_crit",
        ),
    ]

    tier_2 = [
        Item(
            "성녀의 눈",
            "relic",
            "성자의 잔재. 소지 중 공격력 +3.",
            stat_bonus={"attack": 3, "relic_tier": 2},
            special_effect="relic_attack_up",
        ),
        Item(
            "순교자의 늑골",
            "relic",
            "성자의 잔재. 소지 중 크리티컬 확률 +4%, 회피율 +2%.",
            stat_bonus={"crit_rate": 0.04, "evasion": 0.02, "relic_tier": 2},
            special_effect="relic_crit_evasion",
        ),
        Item(
            "처단자의 유해",
            "relic",
            "성자의 잔재. 소지 중 방어력 +2.",
            stat_bonus={"defense": 2, "relic_tier": 2},
            special_effect="relic_defense_up",
        ),
        Item(
            "멈추는 것을 잊어버린 심장",
            "relic",
            "성자의 잔재. 이동 시 파괴되지 않은 무작위 부위의 내구도를 소량 회복한다.",
            stat_bonus={"relic_tier": 2},
            special_effect="relic_regen_on_move",
        ),
        Item(
            "요정의 둥지",
            "relic",
            "성자의 잔재. 양팔이 모두 파괴되어도 날개가 남아 있다면 공격할 수 있다.",
            stat_bonus={"relic_tier": 2},
            special_effect="relic_fairy_nest",
        ),
        Item(
            "꺼지지 않는 혼이 담긴 두개골",
            "relic",
            "성자의 잔재. 양팔이 모두 파괴되어도 머리가 남아 있다면 공격할 수 있다.",
            stat_bonus={"relic_tier": 2},
            special_effect="relic_unfading_skull",
        ),
        Item(
            "모든 것을 품는 어미새의 의지",
            "relic",
            "성자의 잔재. 양다리가 파괴되어도 날개가 남아 있다면 다리 파괴 디메리트를 무시한다.",
            stat_bonus={"relic_tier": 2},
            special_effect="relic_mother_bird",
        ),
        Item(
            "살아남고 싶은 자들의 염원",
            "relic",
            "성자의 잔재. 함정 회피율이 15% 증가한다.",
            stat_bonus={"trap_evasion": 0.15, "relic_tier": 2},
            special_effect="relic_trap_evasion",
        ),
        Item(
            "갈망하는 자의 염원",
            "relic",
            "성자의 잔재. 일반 이형 처치 후 아이템 드랍률이 5% 증가한다.",
            stat_bonus={"item_drop_rate": 0.05, "relic_tier": 2},
            special_effect="relic_item_drop_up",
        ),
        Item(
            "꺼져버린 잿불",
            "relic",
            "성자의 잔재. 소지 중 상태이상 저항 +8%.",
            stat_bonus={"status_resist": 0.08, "relic_tier": 2},
            special_effect="relic_status_resist_up",
        ),
        Item(
            "방랑하는 자의 송곳니",
            "relic",
            "성자의 잔재. 소지 중 크리티컬 데미지 배율 +10%.",
            stat_bonus={"crit_damage": 0.10, "relic_tier": 2},
            special_effect="relic_crit_damage_up",
        ),
        Item(
            "깊은 눈동자 속 그림자",
            "relic",
            "성자의 잔재. 소지 중 명중률 +8%.",
            stat_bonus={"accuracy": 0.08, "relic_tier": 2},
            special_effect="relic_accuracy_up",
        ),
    ]

    tier_3 = [
        Item(
            "선한 자의 의지",
            "relic",
            "성자의 잔재. 공격 시 성속성 추가 고정 피해 +4.",
            stat_bonus={"relic_tier": 3},
            attribute="성속성",
            fixed_damage=4,
            special_effect="relic_bonus_damage",
        ),
        Item(
            "악한 자의 의지",
            "relic",
            "성자의 잔재. 공격 시 악속성 추가 고정 피해 +4.",
            stat_bonus={"relic_tier": 3},
            attribute="악속성",
            fixed_damage=4,
            special_effect="relic_bonus_damage",
        ),
        Item(
            "허무한 자의 의지",
            "relic",
            "성자의 잔재. 공격 시 허무속성 추가 고정 피해 +4.",
            stat_bonus={"relic_tier": 3},
            attribute="허무속성",
            fixed_damage=4,
            special_effect="relic_bonus_damage",
        ),
        Item(
            "희생하는 자의 고통",
            "relic",
            "성자의 잔재. 함정에 걸렸을 때 1회 해당 함정을 무효화하고 파괴된다.",
            stat_bonus={"relic_tier": 3},
            special_effect="relic_trap_nullify",
        ),
        Item(
            "겁 많은 요정의 눈동자",
            "relic",
            "성자의 잔재. 날개가 파괴되지 않았다면 천사와의 대화에서 인접한 상위 이형체와 심연 핵심체의 정체를 알려준다.",
            stat_bonus={"relic_tier": 3},
            special_effect="relic_fairy_eye",
        ),
        Item(
            "겁 많은 요정의 깃털",
            "relic",
            "성자의 잔재. 날개가 파괴되지 않았다면 천사와의 대화에서 인접한 함정의 정체를 알려준다.",
            stat_bonus={"relic_tier": 3},
            special_effect="relic_fairy_feather",
        ),
    ]

    if min_grade <= 1:
        return random.choice(tier_1)

    if min_grade == 2:
        # 보스 보상 등 2등급 이상 보장: 2등급 70%, 1등급 30%.
        return random.choice(tier_1 if random.random() < 0.30 else tier_2)

    roll = random.random()
    if roll < 0.20:
        return random.choice(tier_1)
    if roll < 0.60:
        return random.choice(tier_2)
    return random.choice(tier_3)


def make_relic_item_by_tier(tier: int) -> Item:
    """
    지정 등급의 성자의 잔재 생성.
    보스 보상 선택지 등 개발자 제어 보상에서 사용한다.
    """
    if tier not in (1, 2, 3):
        raise ValueError(f"지원하지 않는 잔재 등급: {tier}")

    # make_relic_item은 내부 tier 테이블을 보유하므로, 해당 등급이 나올 때까지 재시도한다.
    # 현재 잔재 수가 적어 충분히 안전하다.
    for _ in range(200):
        item = make_relic_item(min_grade=1 if tier == 1 else 3)
        if int(item.stat_bonus.get("relic_tier", -1)) == tier:
            return item

    raise RuntimeError(f"{tier}등급 잔재 생성에 실패했습니다.")


def make_enhanced_mob(floor: int) -> Enemy:
    """
    6~10층 강화 이형 생성.
    일반 mob를 기반으로 HP/공격력/방어력/크리티컬 확률/회피율 중 하나를 1.2배 강화한다.
    """
    enemy = make_enemy("mob", floor)
    enhanced_stat = random.choice(["hp", "attack", "defense", "crit_rate", "evasion"])

    if enhanced_stat == "hp":
        enemy.max_hp = max(1, int(enemy.max_hp * 1.2))
        enemy.hp = enemy.max_hp
    elif enhanced_stat == "attack":
        enemy.attack = max(1, int(enemy.attack * 1.2))
    elif enhanced_stat == "defense":
        enemy.defense = max(0, int(enemy.defense * 1.2))
    elif enhanced_stat == "crit_rate":
        enemy.crit_rate = min(0.75, round(enemy.crit_rate * 1.2, 3))
    elif enhanced_stat == "evasion":
        enemy.evasion = min(0.80, round(enemy.evasion * 1.2, 3))

    if 11 <= floor <= 15:
        enemy.status_chance = min(0.95, round(enemy.status_chance * 1.2, 3))
    elif 16 <= floor <= 20:
        stat = random.choice(["hp", "attack", "defense", "crit_rate", "evasion"])
        if stat == "hp":
            enemy.max_hp = max(1, int(enemy.max_hp * 1.2))
            enemy.hp = enemy.max_hp
        elif stat == "attack":
            enemy.attack = max(1, int(enemy.attack * 1.2))
        elif stat == "defense":
            enemy.defense = max(0, int(enemy.defense * 1.2))
        elif stat == "crit_rate":
            enemy.crit_rate = min(0.95, enemy.crit_rate * 1.2)
        elif stat == "evasion":
            enemy.evasion = min(0.95, enemy.evasion * 1.2)

    enemy.crit_rate = 0.05

    if not enemy.name.startswith("[폭주하여 몸부림치는]"):
        enemy.name = f"[폭주하여 몸부림치는] {enemy.name}"
    enemy.is_enhanced_mob = True
    enemy.description = (
        f"{enemy.name}. 일반 이형보다 불안정하게 폭주하고 있으며, "
        f"{enhanced_stat} 수치가 비정상적으로 상승해 있다. "
        f"{enemy.description}"
    )
    return enemy



def make_void_fairy() -> Enemy:
    """허무를 흩날리는 요정."""
    return Enemy(
        name="허무를 흩날리는 요정",
        rank="fairy",
        hp=1,
        max_hp=1,
        attack=0,
        defense=0,
        accuracy=0.0,
        evasion=0.0,
        crit_rate=0.0,
        crit_damage=1.0,
        weakness_attr="무속성",
        resist_attr="무속성",
        weak_part="머리",
        status_attack=None,
        status_chance=0.0,
        description="침식된 요정은 조용히 떨고 있다.",
        pattern_id="void_fairy_gaze",
    )



def make_angel_shadow(floor: int) -> Enemy:
    """
    허무에 물든 천사의 그림자.
    상위 이형체급 스펙을 가지지만 약점 부위/약점 속성은 없다.
    대신 천사의 모든 공격 부위에 대해 1.2배 피해를 받는다.
    """
    shadow = make_enemy("elite", floor)
    shadow.name = "허무에 물든 천사의 그림자"
    shadow.description = "천사의 형상을 흉내낸 허무의 그림자. 약점 속성과 약점 부위는 없지만, 모든 부위가 공격 대상이 된다."
    shadow.weakness_attr = "무속성"
    shadow.resist_attr = "무속성"
    shadow.weak_part = "전 부위"
    shadow.pattern_id = ""
    shadow.pending_special_pattern = ""
    shadow.is_angel_shadow = True
    return shadow


def make_unique_relic_item(name: str) -> Item:
    """
    고유등급 성자의 잔재 생성.
    일반 드롭/요람/보스 보상으로는 등장하지 않는다.
    특정 이벤트나 스토리 보상에서만 직접 지급해야 한다.
    """
    if name == "이 세상의 모든 악의":
        return Item(
            "이 세상의 모든 악의",
            "relic",
            "고유등급 성자의 잔재. 영구 사용 가능한 오버드라이브 「이 세상의 모든 악의」를 해금한다. 천사는, 심연 속에서 이 세상의 모든 악의에 대해 깨달았다. 악의는 다른 존재에게 치명적이지만, 동시에 자신을 좀먹고 파멸로 이끈다.",
            stat_bonus={"relic_tier": 0},
            special_effect="relic_all_evil",
        )
    if name == "인과율을 고정시키는 나선의 가시":
        return Item(
            "인과율을 고정시키는 나선의 가시",
            "relic",
            "고유등급 성자의 잔재. 침묵하는 단죄의 칼날이 세계와 심연의 경계에서 변화한 나선의 가시. 아직 명확한 사용처는 드러나지 않았지만, 최후의 인과를 고정시키는 힘을 품고 있다.",
            stat_bonus={"relic_tier": 0},
            special_effect="relic_causality_spiral_thorn",
        )
    raise ValueError(f"알 수 없는 고유등급 잔재: {name}")


def make_corrupt_part_item() -> Item:
    """파괴 부위에 장착하는 침식 파츠. 강력하지만 기존보다 상승치를 낮춘다."""
    choices = [
        Item(
            "침식된 왼팔 파츠",
            "corrupt_part",
            "왼팔이 파괴되었을 때만 장착 가능. 최대 내구도 34로 재구성, 공격력 +5, 크리티컬 확률 +3%. 침식도 +12%.",
            allowed_parts=["왼팔"],
            max_hp_bonus=34,
            stat_bonus={"attack": 5, "crit_rate": 0.03},
            corruption_bonus=12,
            special_effect="corrupt_arm",
        ),
        Item(
            "침식된 오른팔 파츠",
            "corrupt_part",
            "오른팔이 파괴되었을 때만 장착 가능. 최대 내구도 36으로 재구성, 공격력 +6, 명중률 +3%. 침식도 +12%.",
            allowed_parts=["오른팔"],
            max_hp_bonus=36,
            stat_bonus={"attack": 6, "accuracy": 0.03},
            corruption_bonus=12,
            special_effect="corrupt_arm",
        ),
        Item(
            "침식된 보행 다리",
            "corrupt_part",
            "다리가 파괴되었을 때만 장착 가능. 최대 내구도 32로 재구성, 회피율 +4%. 침식도 +12%.",
            allowed_parts=["왼쪽다리", "오른쪽다리"],
            max_hp_bonus=32,
            stat_bonus={"evasion": 0.04},
            corruption_bonus=12,
            special_effect="corrupt_leg",
        ),
        Item(
            "검은 날개 파츠",
            "corrupt_part",
            "날개가 파괴되었을 때만 장착 가능. 최대 내구도 38로 재구성, 상태이상 저항 +4%. 침식도 +15%.",
            allowed_parts=["날개"],
            max_hp_bonus=38,
            stat_bonus={"status_resist": 0.04},
            corruption_bonus=15,
            special_effect="black_wing",
        ),
    ]
    return random.choice(choices)


def make_bomb_item() -> Item:
    """오버드라이브 아이템. 엘리트/보스전에서 사용하는 공격마법 스크롤 역할."""
    attr = random.choice(["성속성", "악속성", "허무속성"])
    names = {
        "성속성": "선한 자들의 마지막 노래",
        "악속성": "증오와 악의로 가득찬 가시",
        "허무속성": "허무로 울려퍼지는 손",
    }
    return Item(
        names[attr],
        "overdrive",
        f"오버드라이브. 집중전투에서 사용 가능. 반드시 명중하는 {attr} 공격. 피해는 현재 천사 공격력의 1.5배.",
        attribute=attr,
        fixed_damage=0,
    )


MOB_STAT_TABLE = {
    1: {"hp": (28, 33), "attack": (5, 9), "defense": (1, 2), "accuracy": 0.85, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.2, 1.5), "status_chance": 0.10},
    2: {"hp": (35, 45), "attack": (6, 10), "defense": (1, 2), "accuracy": 0.85, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.2, 1.5), "status_chance": 0.10},
    3: {"hp": (45, 55), "attack": (6, 11), "defense": (2, 3), "accuracy": 0.85, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.2, 1.5), "status_chance": 0.11},
    4: {"hp": (50, 61), "attack": (7, 11), "defense": (2, 3), "accuracy": 0.88, "evasion": 0.08, "crit_rate": (0.05, 0.05), "crit_damage": (1.2, 1.5), "status_chance": 0.11},
    5: {"hp": (55, 65), "attack": (8, 13), "defense": (3, 4), "accuracy": 0.88, "evasion": 0.08, "crit_rate": (0.05, 0.05), "crit_damage": (1.2, 1.5), "status_chance": 0.12},
    6: {"hp": (62, 73), "attack": (9, 14), "defense": (3, 4), "accuracy": 0.90, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.15},
    7: {"hp": (71, 80), "attack": (11, 14), "defense": (4, 5), "accuracy": 0.90, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.15},
    8: {"hp": (71, 88), "attack": (11, 16), "defense": (4, 5), "accuracy": 0.95, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.15},
    9: {"hp": (85, 95), "attack": (12, 18), "defense": (4, 5), "accuracy": 0.95, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.15},
    10: {"hp": (88, 101), "attack": (13, 19), "defense": (4, 6), "accuracy": 0.95, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.15},
    15: {"hp": (120, 150), "attack": (26, 32), "defense": (6, 9), "accuracy": 1.10, "evasion": 0.08, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    14: {"hp": (112, 138), "attack": (24, 30), "defense": (6, 8), "accuracy": 1.10, "evasion": 0.08, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.22},
    13: {"hp": (105, 130), "attack": (24, 28), "defense": (6, 8), "accuracy": 1.10, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.21},
    12: {"hp": (98, 118), "attack": (22, 26), "defense": (5, 7), "accuracy": 1.00, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.20},
    11: {"hp": (90, 110), "attack": (22, 24), "defense": (5, 7), "accuracy": 1.00, "evasion": 0.05, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.18},
    16: {"hp": (145, 170), "attack": (28, 34), "defense": (7, 10), "accuracy": 1.10, "evasion": 0.09, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    17: {"hp": (155, 185), "attack": (22, 26), "defense": (8, 11), "accuracy": 1.10, "evasion": 0.09, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    18: {"hp": (165, 198), "attack": (24, 28), "defense": (9, 12), "accuracy": 1.10, "evasion": 0.09, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    19: {"hp": (175, 210), "attack": (24, 30), "defense": (10, 13), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    20: {"hp": (185, 220), "attack": (26, 32), "defense": (11, 14), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.23},
    21: {"hp": (190, 230), "attack": (28, 34), "defense": (13, 15), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.25},
    22: {"hp": (198, 238), "attack": (29, 35), "defense": (14, 16), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.25},
    23: {"hp": (206, 250), "attack": (32, 36), "defense": (15, 17), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.25},
    24: {"hp": (216, 262), "attack": (34, 38), "defense": (16, 18), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.25},
    25: {"hp": (226, 273), "attack": (36, 41), "defense": (17, 19), "accuracy": 1.10, "evasion": 0.10, "crit_rate": (0.05, 0.05), "crit_damage": (1.3, 1.6), "status_chance": 0.25},
    26: {"hp": (238, 286), "attack": (39, 44), "defense": (19, 21), "accuracy": 1.15, "evasion": 0.11, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.7), "status_chance": 0.27},
    27: {"hp": (250, 302), "attack": (41, 46), "defense": (20, 22), "accuracy": 1.15, "evasion": 0.11, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.7), "status_chance": 0.27},
    28: {"hp": (264, 318), "attack": (43, 49), "defense": (21, 23), "accuracy": 1.15, "evasion": 0.11, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.7), "status_chance": 0.28},
    29: {"hp": (278, 335), "attack": (46, 52), "defense": (22, 24), "accuracy": 1.15, "evasion": 0.12, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.7), "status_chance": 0.28},
    30: {"hp": (294, 356), "attack": (49, 56), "defense": (23, 26), "accuracy": 1.15, "evasion": 0.12, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.7), "status_chance": 0.28},
    31: {"hp": (310, 378), "attack": (54, 62), "defense": (25, 28), "accuracy": 1.20, "evasion": 0.12, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.8), "status_chance": 0.30},
    32: {"hp": (328, 398), "attack": (57, 65), "defense": (26, 29), "accuracy": 1.20, "evasion": 0.12, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.8), "status_chance": 0.30},
    33: {"hp": (346, 420), "attack": (60, 69), "defense": (27, 31), "accuracy": 1.20, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.8), "status_chance": 0.31},
    34: {"hp": (366, 445), "attack": (64, 73), "defense": (29, 33), "accuracy": 1.25, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.8), "status_chance": 0.31},
    35: {"hp": (388, 472), "attack": (68, 78), "defense": (31, 35), "accuracy": 1.25, "evasion": 0.13, "crit_rate": (0.05, 0.05), "crit_damage": (1.4, 1.8), "status_chance": 0.32},
}

ELITE_NAME_PATTERN_TABLE = {
    # 상위 이형체 48종 / 공용 3턴 패턴 7종 균등 재분배
    # 분포: 6개 패턴은 7체, 1개 패턴은 6체에 배정된다.

    # 죄어오는 손아귀
    "인내하지 못한 죄악": "grasping_clutch",
    "하늘을 잊은 짐승의 왕": "grasping_clutch",
    "기도문을 거꾸로 읽는 이형": "grasping_clutch",
    "고름 속에서 웃는 의사": "grasping_clutch",
    "끝없이 먹는 순례자": "grasping_clutch",
    "가라앉은 판결의 성자": "grasping_clutch",
    "끓어오르는 폭군의 심장": "grasping_clutch",

    # 몸부림치는 단말마
    "증오했던 그림자": "thrashing_death_cry",
    "돌아오지 않는 기도의 잔향": "thrashing_death_cry",
    "구원받지 못한 무릎": "thrashing_death_cry",
    "검은 열병의 순례자": "thrashing_death_cry",
    "황흑색 주둥이의 성자": "thrashing_death_cry",
    "무언의 죄를 먹는 사제": "thrashing_death_cry",
    "자신을 신으로 착각한 왕": "thrashing_death_cry",

    # 상처입은 짐승의 저항
    "태어나지 못한 기도": "wounded_beast_resistance",
    "응답받지 못한 성자의 입": "wounded_beast_resistance",
    "역병을 품은 고해자": "wounded_beast_resistance",
    "부서진 면역의 우상": "wounded_beast_resistance",
    "굶주림에 꿇은 기사": "wounded_beast_resistance",
    "폐허가 된 참회의 기사": "wounded_beast_resistance",
    "붉은 오만의 집행자": "wounded_beast_resistance",

    # 순수를 좀먹는 부패
    "어머니를 흉내 낸 입": "purity_corruption",
    "소망을 저주한 붉은 그림자": "purity_corruption",
    "진녹색 농양의 왕": "purity_corruption",
    "탐욕을 예배한 입": "purity_corruption",
    "욕망을 물어뜯는 그림자": "purity_corruption",
    "침묵의 쇠사슬을 찬 자": "purity_corruption",
    "분노를 먹는 전쟁성자": "purity_corruption",

    # 모든 것은 허무로 되돌아가는가?
    "빛을 먹고 자란 고해": "return_to_void",
    "기도 대신 살점을 바친 자": "return_to_void",
    "썩은 기도를 삼킨 성자": "return_to_void",
    "허기를 신으로 삼은 왕": "return_to_void",
    "침묵한 죄업의 재판관": "return_to_void",
    "죄업을 품은 무릎 꿇은 영웅": "return_to_void",
    "타오르는 교만의 기사": "return_to_void",

    # 짓밟는 자의 악의
    "자신의 이름을 씹어 삼킨 이형": "trampling_malice",
    "기적을 기다리다 썩은 손": "trampling_malice",
    "부패한 폐허의 산모": "trampling_malice",
    "금빛 탐식의 고해자": "trampling_malice",
    "검은 고해실의 파수꾼": "trampling_malice",
    "분노의 왕좌에 앉은 자": "trampling_malice",
    "폭주하는 왕관의 괴물": "trampling_malice",

    # 비탄에 빠진 자들의 탄식
    "천사를 기다리던 굶주림": "lament_of_grief",
    "희망을 삼킨 고해": "lament_of_grief",
    "질병을 노래하는 목구멍": "lament_of_grief",
    "욕망의 배를 가른 영웅": "lament_of_grief",
    "속죄를 거부한 왕": "lament_of_grief",
    "오만한 심연의 대공": "lament_of_grief",
}

BOSS_NAME_PATTERN_TABLE = {
    "B05 지배자: 눈물에 닿지 못한 구원": "boss_unreached_tears",
    "B10 심연 핵심체: 돌아오지 않는 기도의 왕": "boss_unreturned_prayer_king",
}


ELITE_STAT_TABLE = {
    1: {"hp": 78, "attack": 15, "defense": 4, "accuracy": 0.90, "evasion": 0.09, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.20},
    2: {"hp": 85, "attack": 16, "defense": 4, "accuracy": 0.90, "evasion": 0.09, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.20},
    3: {"hp": 92, "attack": 16, "defense": 4, "accuracy": 0.90, "evasion": 0.09, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.20},
    4: {"hp": 100, "attack": 17, "defense": 5, "accuracy": 0.95, "evasion": 0.11, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.23},
    5: {"hp": 110, "attack": 18, "defense": 5, "accuracy": 0.95, "evasion": 0.11, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.23},
    6: {"hp": 138, "attack": 19, "defense": 6, "accuracy": 0.98, "evasion": 0.11, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.24},
    7: {"hp": 151, "attack": 20, "defense": 6, "accuracy": 0.98, "evasion": 0.14, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.24},
    8: {"hp": 165, "attack": 20, "defense": 7, "accuracy": 0.98, "evasion": 0.14, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.24},
    9: {"hp": 165, "attack": 20, "defense": 7, "accuracy": 0.98, "evasion": 0.14, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.24},
    10: {"hp": 178, "attack": 21, "defense": 8, "accuracy": 0.98, "evasion": 0.16, "crit_rate": 0.10, "crit_damage": 2.00, "status_chance": 0.25},
    15: {"hp": 362, "attack": 35, "defense": 16, "accuracy": 1.25, "evasion": 0.18, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    14: {"hp": 340, "attack": 33, "defense": 16, "accuracy": 1.25, "evasion": 0.18, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    13: {"hp": 318, "attack": 32, "defense": 16, "accuracy": 1.20, "evasion": 0.18, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    12: {"hp": 290, "attack": 31, "defense": 15, "accuracy": 1.20, "evasion": 0.16, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    11: {"hp": 260, "attack": 30, "defense": 15, "accuracy": 1.20, "evasion": 0.16, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    16: {"hp": 398, "attack": 37, "defense": 19, "accuracy": 1.30, "evasion": 0.18, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    17: {"hp": 440, "attack": 38, "defense": 20, "accuracy": 1.30, "evasion": 0.18, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    18: {"hp": 482, "attack": 39, "defense": 20, "accuracy": 1.30, "evasion": 0.21, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    19: {"hp": 544, "attack": 40, "defense": 21, "accuracy": 1.35, "evasion": 0.21, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    20: {"hp": 590, "attack": 41, "defense": 21, "accuracy": 1.35, "evasion": 0.21, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    21: {"hp": 640, "attack": 43, "defense": 23, "accuracy": 1.35, "evasion": 0.24, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    22: {"hp": 689, "attack": 44, "defense": 24, "accuracy": 1.35, "evasion": 0.24, "crit_rate": 0.10, "crit_damage": 1.70, "status_chance": 0.35},
    23: {"hp": 730, "attack": 46, "defense": 25, "accuracy": 1.45, "evasion": 0.26, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.35},
    24: {"hp": 778, "attack": 48, "defense": 26, "accuracy": 1.45, "evasion": 0.26, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.35},
    25: {"hp": 821, "attack": 50, "defense": 27, "accuracy": 1.45, "evasion": 0.26, "crit_rate": 0.10, "crit_damage": 1.80, "status_chance": 0.35},
    26: {"hp": 880, "attack": 54, "defense": 29, "accuracy": 1.50, "evasion": 0.27, "crit_rate": 0.10, "crit_damage": 1.90, "status_chance": 0.37},
    27: {"hp": 936, "attack": 57, "defense": 30, "accuracy": 1.50, "evasion": 0.27, "crit_rate": 0.10, "crit_damage": 1.90, "status_chance": 0.37},
    28: {"hp": 998, "attack": 60, "defense": 31, "accuracy": 1.55, "evasion": 0.28, "crit_rate": 0.10, "crit_damage": 1.90, "status_chance": 0.38},
    29: {"hp": 1066, "attack": 63, "defense": 32, "accuracy": 1.55, "evasion": 0.28, "crit_rate": 0.10, "crit_damage": 2.00, "status_chance": 0.38},
    30: {"hp": 1140, "attack": 66, "defense": 34, "accuracy": 1.60, "evasion": 0.29, "crit_rate": 0.10, "crit_damage": 2.00, "status_chance": 0.40},
    31: {"hp": 1220, "attack": 70, "defense": 36, "accuracy": 1.60, "evasion": 0.30, "crit_rate": 0.10, "crit_damage": 2.00, "status_chance": 0.40},
    32: {"hp": 1300, "attack": 74, "defense": 38, "accuracy": 1.60, "evasion": 0.30, "crit_rate": 0.10, "crit_damage": 2.00, "status_chance": 0.40},
    33: {"hp": 1390, "attack": 78, "defense": 40, "accuracy": 1.65, "evasion": 0.31, "crit_rate": 0.10, "crit_damage": 2.10, "status_chance": 0.42},
    34: {"hp": 1490, "attack": 82, "defense": 42, "accuracy": 1.65, "evasion": 0.31, "crit_rate": 0.10, "crit_damage": 2.10, "status_chance": 0.42},
    35: {"hp": 1600, "attack": 88, "defense": 45, "accuracy": 1.70, "evasion": 0.32, "crit_rate": 0.10, "crit_damage": 2.10, "status_chance": 0.45},
}

def roll_float_range(bounds: tuple[float, float]) -> float:
    """소수 범위 랜덤값. 소수점 둘째 자리까지 반올림."""
    return round(random.uniform(bounds[0], bounds[1]), 2)


def make_enemy(rank: str, floor: int) -> Enemy:
    mob_names = [
        "굶주림을 삼키지 못한 짐승",
        "자신의 그림자를 물어뜯은 짐승",
        "기도 대신 이를 갈던 이형",
        "피부 아래에서 웃는 짐승",
        "문이 되지 못한 이형",
        "눈꺼풀 없는 밤의 짐승",
        "뼈 사이에 숨어 있던 이형",
        "울음소리를 잃어버린 짐승",
    ]
    elite_names = [
        "인내하지 못한 죄악",
        "증오했던 그림자",
        "태어나지 못한 기도",
        "어머니를 흉내 낸 입",
        "빛을 먹고 자란 고해",
        "자신의 이름을 씹어 삼킨 이형",
        "천사를 기다리던 굶주림",
        "하늘을 잊은 짐승의 왕",
    ]
    stage = stage_index_for_floor(floor)
    source_floor = floor
    source_pattern_id = ""
    if stage == 2:
        mob_names = [
            "기도를 삼키고 울지 못한 짐승",
            "돌아오지 않는 이름을 부르는 이형",
            "소망의 혀를 씹어 삼킨 짐승",
            "검붉은 기도를 토해내는 이형",
            "응답 없는 종소리에 매달린 짐승",
            "누군가를 저주하다 잊혀진 이형",
            "허무 속에서 손을 모은 짐승",
            "기도문처럼 찢어진 이형",
        ]
        elite_names = [
            "돌아오지 않는 기도의 잔향",
            "응답받지 못한 성자의 입",
            "소망을 저주한 붉은 그림자",
            "기도 대신 살점을 바친 자",
            "기적을 기다리다 썩은 손",
            "희망을 삼킨 고해",
            "기도문을 거꾸로 읽는 이형",
            "구원받지 못한 무릎",
        ]
        boss_names = ["B10 심연 핵심체: 돌아오지 않는 기도의 왕"]
    elif stage == 3:
        mob_names = [
            "진녹색 고름을 흘리는 이형",
            "폐허가 된 폐를 끌고 다니는 짐승",
            "곪아터진 기도를 토하는 이형",
            "질병의 울음으로 걷는 자",
            "부패한 살점이 된 순례자",
            "썩은 관절을 비트는 짐승",
            "검은 열병에 잠식된 이형",
            "고통의 수포가 돋은 짐승",
            "절규하는 종양의 아이",
            "녹슨 피를 기침하는 이형",
            "창백한 역병의 손",
            "썩어가는 심장을 매단 짐승",
        ]
        elite_names = [
            "역병을 품은 고해자",
            "진녹색 농양의 왕",
            "썩은 기도를 삼킨 성자",
            "부패한 폐허의 산모",
            "질병을 노래하는 목구멍",
            "고름 속에서 웃는 의사",
            "검은 열병의 순례자",
            "부서진 면역의 우상",
        ]
        boss_names = ["B15 심연 핵심체: 저주와 부패의 원념의 그림자"]
    elif stage == 4:
        mob_names = [
            "탐욕의 혀를 늘어뜨린 이형", "끝없는 허기를 삼킨 짐승", "황흑색 욕망을 토하는 자",
            "남의 피를 탐내는 주둥이", "먹어도 비어 있는 가슴", "손에 넣지 못해 미쳐버린 짐승",
            "탄식의 위장을 끌고 다니는 이형", "욕망의 사슬에 묶인 포식자", "금빛 허무를 씹는 짐승",
            "삼켜도 삼켜도 우는 입", "탐식에 젖은 맹목의 자식", "허기진 왕관을 뒤집어쓴 이형",
        ]
        elite_names = [
            "탐욕을 예배한 입", "허기를 신으로 삼은 왕", "금빛 탐식의 고해자", "욕망의 배를 가른 영웅",
            "끝없이 먹는 순례자", "황흑색 주둥이의 성자", "굶주림에 꿇은 기사", "욕망을 물어뜯는 그림자",
        ]
        boss_names = ["B20 심연 핵심체: 탐식의 허기에 지배당한 영웅"]
    elif stage == 5:
        mob_names = [
            "침묵한 죄를 등에 멘 이형",
            "고해하지 못한 입 없는 짐승",
            "가라앉은 판결을 핥는 자",
            "무너진 증언을 끌고 다니는 이형",
            "죄업의 쇠사슬을 씹는 짐승",
            "검은 침묵 속에서 무릎 꿇은 자",
            "속죄를 잊은 폐허의 아이",
            "부서진 재판대 아래의 짐승",
            "말라붙은 참회의 혀",
            "침묵의 관을 뒤집어쓴 이형",
            "대답하지 않는 죄인의 그림자",
            "심연의 판결문을 삼킨 짐승",
        ]
        elite_names = [
            "침묵한 죄업의 재판관",
            "검은 고해실의 파수꾼",
            "속죄를 거부한 왕",
            "가라앉은 판결의 성자",
            "무언의 죄를 먹는 사제",
            "폐허가 된 참회의 기사",
            "침묵의 쇠사슬을 찬 자",
            "죄업을 품은 무릎 꿇은 영웅",
        ]
        boss_names = ["B25 심연 핵심체: 침묵한 죄업의 심판자"]
    elif stage == 6:
        mob_names = [
            "분노로 불타는 오만한 이형",
            "자신의 왕관을 삼킨 짐승",
            "끓어오르는 분노의 턱",
            "오만의 척추를 세운 자",
            "폭주하는 살기의 고해자",
            "자신을 신이라 부른 이형",
            "분노의 심장을 물고 웃는 짐승",
            "붉은 왕좌를 끌고 다니는 자",
            "오만한 포효를 토하는 이형",
            "타오르는 자존의 괴수",
            "분노의 칼날을 핥는 죄수",
            "왕관 없는 폭군의 그림자",
        ]
        elite_names = [
            "분노의 왕좌에 앉은 자",
            "오만한 심연의 대공",
            "끓어오르는 폭군의 심장",
            "자신을 신으로 착각한 왕",
            "붉은 오만의 집행자",
            "분노를 먹는 전쟁성자",
            "타오르는 교만의 기사",
            "폭주하는 왕관의 괴물",
        ]
        boss_names = ["B30 심연 핵심체: 분노와 오만의 폭군"]
    elif stage == 7:
        # 혼돈의 회랑은 과거 1~30층 이형들의 잔향이 뒤섞여 나타난다.
        # 상위 이형체는 원래 등장 층을 source_floor로 기억하고,
        # 31~35층에서도 원래 층의 패턴/사망유예/개막 패턴을 사용한다.
        if rank == "mob":
            try:
                name = make_enemy("mob", random.randint(1, 30)).name
            except RecursionError:
                name = "뒤틀린 회랑의 이형"
            mob_names = [name]
        elif rank == "elite":
            try:
                source_floor = random.randint(1, 30)
                source_enemy = make_enemy("elite", source_floor)
                name = source_enemy.name
                source_pattern_id = source_enemy.pattern_id
            except RecursionError:
                source_floor = floor
                source_pattern_id = ""
                name = "뒤틀린 회랑의 상위 이형체"
            elite_names = [name]
        boss_names = ["B35 심연 핵심체: 혼돈과 경계를 흐리는 자"]
    else:
        boss_names = ["B05 지배자: 눈물에 닿지 못한 구원"]

    if floor == 38 and rank == "boss":
        boss_names = ["B38 심연 핵심체: 더 이상 눈물을 흘리지 않는 천사"]

    scale = floor_scale(floor)

    if rank == "mob":
        name = random.choice(mob_names)
        stat_table = MOB_STAT_TABLE.get(floor)
        if stat_table:
            hp = random.randint(*stat_table["hp"])
            attack = random.randint(*stat_table["attack"])
            defense = random.randint(*stat_table["defense"])
            accuracy = stat_table["accuracy"]
            evasion = stat_table["evasion"]
            crit_rate = roll_float_range(stat_table["crit_rate"])
            crit_damage = roll_float_range(stat_table["crit_damage"])
            status_chance = stat_table["status_chance"]
        else:
            # 테이블이 없는 후속 층은 기존 공식을 임시 유지한다.
            scale = mob_floor_scale(floor)
            hp = int((24 + floor * 7) * scale)
            attack = int((5 + floor * 2) * scale)
            defense = int((1 + floor) * scale)
            accuracy = min(0.92, 0.76 + floor * 0.015)
            evasion = min(0.22, 0.04 + floor * 0.01)
            crit_rate = min(0.20, 0.05 + floor * 0.005)
            crit_damage = 1.50
            status_chance = min(0.30, 0.10 + floor * 0.02)
    elif rank == "elite":
        name = random.choice(elite_names)
        stat_table = ELITE_STAT_TABLE.get(floor)
        if stat_table:
            hp = stat_table["hp"]
            attack = stat_table["attack"]
            defense = stat_table["defense"]
            accuracy = stat_table["accuracy"]
            evasion = stat_table["evasion"]
            crit_rate = stat_table["crit_rate"]
            crit_damage = stat_table["crit_damage"]
            status_chance = stat_table["status_chance"]
        else:
            # 테이블이 없는 후속 층은 기존 공식을 임시 유지한다.
            hp = int(65 * scale)
            attack = int(15 * scale)
            defense = int(4 * scale)
            accuracy = min(0.94, 0.84 + floor * 0.01)
            evasion = min(0.24, 0.10 + floor * 0.01)
            crit_rate = min(0.28, 0.10 + floor * 0.01)
            crit_damage = 1.70
            status_chance = min(0.45, 0.25 + floor * 0.02)
    else:
        name = boss_names[0]
        if floor == 38:
            hp = 2000
            attack = 120
            defense = 60
            accuracy = 1.70
            evasion = 0.35
            crit_rate = 0.15
            crit_damage = 2.40
            status_chance = 0.25
        elif floor == 35:
            hp = 1700
            attack = 110
            defense = 55
            accuracy = 1.70
            evasion = 0.35
            crit_rate = 0.15
            crit_damage = 2.40
            status_chance = 0.45
        elif floor == 30:
            hp = 1320
            attack = 96
            defense = 48
            accuracy = 1.55
            evasion = 0.33
            crit_rate = 0.15
            crit_damage = 2.30
            status_chance = 0.50
        elif floor == 25:
            hp = 1021
            attack = 80
            defense = 40
            accuracy = 1.45
            evasion = 0.31
            crit_rate = 0.15
            crit_damage = 2.20
            status_chance = 0.48
        elif floor == 20:
            hp = 780
            attack = 60
            defense = 32
            accuracy = 1.35
            evasion = 0.25
            crit_rate = 0.15
            crit_damage = 2.20
            status_chance = 0.48
        elif floor == 15:
            hp = 551
            attack = 44
            defense = 23
            accuracy = 1.25
            evasion = 0.25
            crit_rate = 0.15
            crit_damage = 2.20
            status_chance = 0.48
        elif floor == 10:
            hp = 341
            attack = 28
            defense = 13
            accuracy = 1.00
            evasion = 0.18
            crit_rate = 0.15
            crit_damage = 2.20
            status_chance = 0.40
        elif floor == 5:
            # 5층 보스는 기존 스펙을 유지한다.
            hp = 211
            attack = 25
            defense = 10
            accuracy = 0.90
            evasion = 0.14
            crit_rate = 0.15
            crit_damage = 2.00
            status_chance = 0.40
        else:
            # 후속 보스층은 추후 수동 테이블로 개별 조정한다.
            hp = int(147 * scale)
            attack = int(18 * scale)
            defense = int(7 * scale)
            accuracy = 0.90
            evasion = 0.14
            crit_rate = 0.15
            crit_damage = 2.00
            status_chance = 0.40

    weakness = random.choice([a for a in ATTRIBUTES if a != "무속성"])
    resist = random.choice([a for a in ATTRIBUTES if a not in ("무속성", weakness)])
    weak_part = random.choice(WEAK_PARTS)
    status_attack = random.choice(["마비", "독", "부식", "감각차단", "근육파열", "골격계손상", None])

    forms = [
        "심연에 침식된 사지와 촉수를 질질 끌고 있으며, 온몸에 이빨과 가시가 돋아 있다.",
        "살갗 대신 검은 점막이 덮여 있고, 접힌 관절마다 작은 입들이 열리고 닫힌다.",
        "척추처럼 보이는 촉수가 등 뒤에서 흔들리고, 배 부분에는 눈이 아닌 이빨들이 빽빽하다.",
        "머리의 위치가 불분명하며, 몸 전체가 천천히 숨 쉬는 구멍처럼 수축한다.",
        "하반신은 짐승처럼 기고, 상반신은 부러진 성자의 조각처럼 뒤틀려 있다.",
    ]
    description = (
        f"{name}. {random.choice(forms)} "
        f"약점은 {weakness} / {weak_part}로 추정되며, {resist}에는 내성을 가진다."
    )

    if rank == "boss" and floor == 38:
        weakness = "무속성"
        resist = "무속성"
        weak_part = "없음"
        status_attack = None
        description = (
            f"{name}. 지금까지 세계의 경계에서 천사의 눈물을 지키고 있던 천사. "
            "약점속성 없음 / 내성속성 없음 / 약점 부위 없음."
        )

    if rank == "mob" and 21 <= floor <= 25:
        boosted_stat = random.choice(["hp", "attack", "defense", "accuracy", "evasion", "crit_rate", "status_chance"])
        if boosted_stat == "hp":
            hp = max(1, int(hp * 1.1))
        elif boosted_stat == "attack":
            attack = max(1, int(attack * 1.1))
        elif boosted_stat == "defense":
            defense = max(0, int(defense * 1.1))
        elif boosted_stat == "accuracy":
            accuracy = round(accuracy * 1.1, 3)
        elif boosted_stat == "evasion":
            evasion = min(0.95, round(evasion * 1.1, 3))
        elif boosted_stat == "crit_rate":
            crit_rate = min(0.95, round(crit_rate * 1.1, 3))
        elif boosted_stat == "status_chance":
            status_chance = min(0.95, round(status_chance * 1.1, 3))

    if 31 <= floor <= 35 and rank == "mob":
        if not name.startswith("[폭주하여 몸부림치는]"):
            name = f"[폭주하여 몸부림치는] {name}"
        description = f"{name}. 뒤틀려버린 회랑에서 폭주하여 몸부림치는 상태로 나타난다. 사망 시 다시 부활하지 않는다. {description}"

    if rank == "boss":
        status_chance = BOSS_STATUS_CHANCE_BY_FLOOR.get(floor, status_chance)

    # 전역 크리티컬 확률 규칙.
    # 일반 이형체 5%, 상위 이형체 10%, 보스 이형체 15%.
    if rank == "mob":
        crit_rate = 0.05
    elif rank == "elite":
        crit_rate = 0.10
    elif rank == "boss":
        crit_rate = 0.15

    pattern_id = ""
    if rank == "elite":
        pattern_id = source_pattern_id or ELITE_NAME_PATTERN_TABLE.get(name, "")
        if not pattern_id:
            # 신규 상위 이형체 이름이 패턴 테이블에 누락되어도 3턴 패턴이 비활성화되지 않도록 안전 기본값을 부여한다.
            fallback_patterns = [
                "grasping_clutch",
                "thrashing_death_cry",
                "wounded_beast_resistance",
                "purity_corruption",
                "return_to_void",
                "trampling_malice",
                "lament_of_grief",
            ]
            effective_for_fallback = source_floor if source_floor else floor
            pattern_id = fallback_patterns[effective_for_fallback % len(fallback_patterns)]
    elif rank == "boss":
        pattern_id = BOSS_NAME_PATTERN_TABLE.get(name, "")

    return Enemy(
        name=name,
        rank=rank,
        hp=hp,
        max_hp=hp,
        attack=attack,
        defense=defense,
        accuracy=accuracy,
        evasion=evasion,
        crit_rate=crit_rate,
        crit_damage=crit_damage,
        weakness_attr=weakness,
        resist_attr=resist,
        weak_part=weak_part,
        status_attack=status_attack,
        status_chance=status_chance,
        description=description,
        is_enhanced_mob=(31 <= floor <= 35 and rank == "mob"),
        pattern_id=pattern_id,
        source_floor=source_floor,
    )



def make_gate_sinner() -> Enemy:
    """31~35층 게이트 네임드: 문을 향해 매달린 죄인."""
    return Enemy(
        name="문을 향해 매달린 죄인",
        rank="gate_sinner",
        hp=1,
        max_hp=1,
        attack=0,
        defense=0,
        accuracy=0.0,
        evasion=0.0,
        crit_rate=0.0,
        crit_damage=1.0,
        weakness_attr="무속성",
        resist_attr="무속성",
        weak_part="상체",
        status_attack=None,
        status_chance=0.0,
        description="단죄를 원하는 죄인이 비참하게 매달려있다.",
    )
