import random
"""
공통 상수와 층별 밸런스 공식.
"""

ATTRIBUTES = ["무속성", "성속성", "악속성", "허무속성"]
WEAK_PARTS = ["머리", "상체", "하체"]

BODY_PART_NAMES = ["머리", "코어", "날개", "왼팔", "오른팔", "왼쪽다리", "오른쪽다리"]
EQUIP_SLOTS = ["머리", "왼손", "오른손", "왼쪽다리", "오른쪽다리"]

DIRECTIONS = {
    "북쪽": (0, -1),
    "남쪽": (0, 1),
    "서쪽": (-1, 0),
    "동쪽": (1, 0),
}


def map_size_for_floor(floor: int) -> int:
    """층별 맵 크기."""
    if 11 <= floor <= 14:
        return 9
    if floor == 15:
        return 10
    if 16 <= floor <= 19:
        return 9
    if floor == 20:
        return 10
    if 21 <= floor <= 24:
        return 9
    if floor == 25:
        return 10
    if 26 <= floor <= 29:
        return 9
    if floor == 30:
        return 10
    if 31 <= floor <= 34:
        return 9
    if floor == 35:
        return 10
    if floor == 36:
        return 5
    if 37 <= floor <= 38:
        return 3
    return 5 + max(0, (floor - 1) // 2)


def floor_scale(floor: int) -> float:
    """층별 몬스터 스펙 배율. 1층 기준, 층마다 11% 증가."""
    return 1.0 + (floor - 1) * 0.11

def mob_floor_scale(floor: int) -> float:
    """일반 mob 전용 층별 스펙 배율. 1층 기준, 층마다 6% 증가."""
    return 1.0 + (floor - 1) * 0.06



def mob_count_for_floor(floor: int) -> int:
    """
    층별 mob 개수.
    기본적으로 현재 맵 사이즈 - 1 만큼 배치한다.
    단, 11~15층은 맵 사이즈 조정 이후에도 일반 이형 9마리를 유지한다.
    """
    if 11 <= floor <= 15:
        return 9
    if 16 <= floor <= 35:
        return 9
    return max(1, map_size_for_floor(floor) - 1)


def hate_pulse_count_for_floor(floor: int) -> int:
    """
    층별 심연의 증오 개수.
    1~2층 1개, 3~4층 2개, 5~6층 3개처럼 증가한다.
    """
    return max(1, (floor + 1) // 2)


def item_object_count_for_floor(floor: int) -> int:
    """
    층별 일반 아이템 오브젝트 개수.
    1~5층: 1개
    6~10층: 2개
    11층 이후: 3개
    """
    if floor <= 5:
        return 1
    if floor <= 10:
        return 2
    return 3


def flesh_object_count_for_floor(floor: int) -> int:
    """
    층별 악의 살덩이 오브젝트 개수.
    1~5층: 2개
    6층 이후: 3개
    """
    if floor <= 5:
        return 2
    return 3


def lonely_remnant_count_for_floor(floor: int) -> int:
    """
    알 수 없는 쓸쓸한 잔해 개수.
    플레이 최저점을 보장하기 위해 모든 층에 반드시 1개만 생성한다.
    """
    return 1


def stage_index_for_floor(floor: int) -> int:
    """5층 단위 스테이지 번호."""
    return max(1, (floor - 1) // 5 + 1)


def stage_name_for_floor(floor: int) -> str:
    """층별 심연 스테이지 명칭."""
    stage = stage_index_for_floor(floor)
    if stage == 1:
        return "가라앉는 허무의 심연"
    if stage == 2:
        return "돌아오지 않는 기도의 심연"
    if stage == 3:
        return "부패와 질병이 절규하는 심연"
    if stage == 4:
        return "폭주하는 욕망이 몸부림치는 심연"
    if stage == 5:
        return "침묵한 죄업이 가라앉은 심연"
    if stage == 6:
        return "분노와 오만이 폭주하는 심연"
    if stage == 7:
        return "뒤틀려버린 심연과 혼돈의 회랑"
    if 36 <= floor <= 38:
        return "세계와 심연의 경계"
    return "이름 없는 심연"


def elite_count_for_floor(floor: int) -> int:
    """층별 기본 상위 이형체 개수."""
    if 21 <= floor <= 35:
        return 2
    return 1


def is_boss_floor(floor: int) -> bool:
    """5층 단위 보스층."""
    return floor % 5 == 0


def max_implemented_floor() -> int:
    """현재 구현된 최대 층."""
    return 38


def memory_fragment_count_for_floor(floor: int) -> int:
    """
    가라앉은 기억의 단편 개수.
    현재는 1~30층에 각 1개씩 생성한다.
    """
    return 1 if 1 <= floor <= 30 else 0


def enhanced_mob_count_for_floor(floor: int) -> int:
    """
    강화 이형 개수.
    6~10층 1마리, 11~15층 2마리 생성한다.
    """
    if 11 <= floor <= 15:
        return 2
    if 16 <= floor <= 35:
        return 2
    return 1 if 6 <= floor <= 10 else 0


def scattered_clue_count_for_floor(floor: int) -> int:
    """
    심연에 흩어진 단서 개수.
    1~30층에는 반드시 1개 생성한다.
    """
    return 1 if 1 <= floor <= 35 else 0


def crimson_wish_count_for_floor(floor: int) -> int:
    """
    검붉은 심연에 침식된 염원.
    6~10층에서 층 진입 시 60% 확률로 1개 생성한다.
    """
    return 1 if 6 <= floor <= 10 else 0


def corrupted_purifier_count_for_floor(floor: int) -> int:
    """침식된 정화장치. 11~15층에 3개 생성."""
    return 3 if 11 <= floor <= 15 else 0


def crumbled_wish_hand_count_for_floor(floor: int) -> int:
    """바스러져버린 염원이 담긴 손. 11~15층에 2개 생성."""
    return 2 if 11 <= floor <= 15 else 0


def desire_grasp_count_for_floor(floor: int) -> int:
    """욕망의 손아귀. 16~20층 전용 오브젝트."""
    return 2 if 16 <= floor <= 20 else 0


def corrosion_bomb_device_count_for_floor(floor: int) -> int:
    """침식 폭발 장치. 6층부터 생성."""
    if 16 <= floor <= 35:
        return 2
    if 6 <= floor <= 15:
        return 1
    return 0


def desire_heart_count_for_floor(floor: int) -> int:
    """욕망의 심장. 16~20층 전용 오브젝트."""
    return 2 if 16 <= floor <= 20 else 0


def angel_shadow_count_for_floor(floor: int) -> int:
    """허무에 물든 천사의 그림자. 16층 이후 전용 오브젝트."""
    return 1 if 16 <= floor <= 35 else 0


def void_fairy_count_for_floor(floor: int) -> int:
    """허무를 흩날리는 요정. 맵 진입 시 35% 확률로 1개 생성."""
    return 1 if random.random() < 0.35 else 0


def silent_judgement_blade_count_for_floor(floor: int) -> int:
    """단죄하는 침묵의 칼날. 21~25층 전용 오브젝트."""
    return 2 if 21 <= floor <= 25 else 0


def wrath_pride_cauldron_count_for_floor(floor: int) -> int:
    """넘쳐흐르는 분노와 오만의 도가니. 26~30층 전용 오브젝트."""
    return 2 if 26 <= floor <= 30 else 0


def gate_sinner_count_for_floor(floor: int) -> int:
    """문을 향해 매달린 죄인. 31~35층 전용 게이트 네임드."""
    return 1 if 31 <= floor <= 35 else 0


def abyss_observer_count_for_floor(floor: int) -> int:
    """심연 관측장치. 모든 층에 1개 필수 생성."""
    return 1


def enhance_material_object_count_for_floor(floor: int) -> int:
    """21층부터 강화소재 오브젝트를 층당 2개 배치한다."""
    return 2 if floor >= 21 else 0


def twisted_dimension_guide_count_for_floor(floor: int) -> int:
    """뒤틀린 차원의 인도. 31~35층에 층당 2개 배치."""
    return 2 if 31 <= floor <= 35 else 0


def saint_tomb_count_for_floor(floor: int) -> int:
    """심연에 가라앉은 성자의 무덤. 3층에 1개 배치."""
    return 1 if floor == 3 else 0
