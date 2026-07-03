"""
던전 맵 생성과 이동 처리.
각 층의 그리드, 오브젝트 배치, 현재 위치 관리.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple

from .constants import (
    DIRECTIONS,
    map_size_for_floor,
    mob_count_for_floor,
    item_object_count_for_floor,
    flesh_object_count_for_floor,
    hate_pulse_count_for_floor,
    lonely_remnant_count_for_floor,
    memory_fragment_count_for_floor,
    enhanced_mob_count_for_floor,
    elite_count_for_floor,
    scattered_clue_count_for_floor,
    crimson_wish_count_for_floor,
    corrupted_purifier_count_for_floor,
    crumbled_wish_hand_count_for_floor,
    desire_grasp_count_for_floor,
    corrosion_bomb_device_count_for_floor,
    desire_heart_count_for_floor,
    angel_shadow_count_for_floor,
    abyss_observer_count_for_floor,
    saint_tomb_count_for_floor,
    enhance_material_object_count_for_floor,
    twisted_dimension_guide_count_for_floor,
    gate_sinner_count_for_floor,
    wrath_pride_cauldron_count_for_floor,
    silent_judgement_blade_count_for_floor,
    void_fairy_count_for_floor,
    is_boss_floor,
    max_implemented_floor,
)
from .models import Enemy, Item, Tile
from .factories import (
    make_bomb_item,
    make_corrupt_part_item,
    make_enemy,
    make_enhanced_mob,
    make_enhance_item,
    make_repair_item,
    make_angel_shadow,
    make_void_fairy,
    make_gate_sinner,
)

# 절차적 맵 생성 플래그.
# True: 기존 NxN의 "칸 수"를 유지하되, 칸들을 이어 붙인 불규칙 폴리오미노 맵을 생성한다.
# False: 기존 정사각형 전체 개방 맵으로 롤백한다.
USE_PROCEDURAL_MAP_LAYOUT = True

class DungeonMap:
    def __init__(self, floor: int, size: Optional[int] = None) -> None:
        self.floor = floor
        self.base_size = size if size is not None else map_size_for_floor(floor)
        self.target_cell_count = self.base_size * self.base_size

        if USE_PROCEDURAL_MAP_LAYOUT:
            # 5x5는 25칸, 8x8은 64칸처럼 "칸 수"를 유지하되,
            # 칸들을 불규칙하게 이어붙일 수 있도록 실제 좌표 캔버스는 조금 더 넓게 잡는다.
            margin = max(3, math.ceil(self.base_size / 2))
            self.size = self.base_size + margin
            self.grid: List[List[Tile]] = [[Tile(kind="void") for _ in range(self.size)] for _ in range(self.size)]
        else:
            self.size = self.base_size
            self.grid: List[List[Tile]] = [[Tile() for _ in range(self.size)] for _ in range(self.size)]

        self.player_pos = [self.size // 2, self.size // 2]
        self.passages: set[frozenset[Tuple[int, int]]] = set()
        self.active_cells: set[Tuple[int, int]] = set()

        if USE_PROCEDURAL_MAP_LAYOUT:
            self._generate_procedural_layout()
        else:
            self.active_cells = {(x, y) for y in range(self.size) for x in range(self.size)}
            self._generate_open_passages()

        self.grid[self.player_pos[1]][self.player_pos[0]].visited = True
        self._populate()

    def _estimated_required_empty_cells(self) -> int:
        """
        현재 층 배치에 필요한 최소 이동 가능 칸 수를 대략 계산한다.
        플레이어 시작 칸, 게이트/보스 단말 배치, 랜덤 확률 오브젝트 여유분을 포함한다.
        """
        if 36 <= self.floor <= 38:
            if self.floor == 36:
                return 1 + 2 + 2 + 1 + 3
            if self.floor == 37:
                return 1 + 2 + 3
            if self.floor == 38:
                return 1 + 2 + 3

        trap_estimate = 5 if 11 <= self.floor <= 15 else 3 if 6 <= self.floor <= 10 else 2
        required = 1  # player start
        required += mob_count_for_floor(self.floor)
        required += enhanced_mob_count_for_floor(self.floor)
        required += elite_count_for_floor(self.floor)
        required += 1 if is_boss_floor(self.floor) else 0
        required += trap_estimate
        required += hate_pulse_count_for_floor(self.floor)
        required += item_object_count_for_floor(self.floor)
        required += flesh_object_count_for_floor(self.floor)
        required += lonely_remnant_count_for_floor(self.floor)
        required += 1  # knowledge
        required += memory_fragment_count_for_floor(self.floor)
        required += scattered_clue_count_for_floor(self.floor)
        required += 1 if 6 <= self.floor <= 10 else 0  # crimson_wish 확률 배치 여유
        required += corrupted_purifier_count_for_floor(self.floor)
        required += crumbled_wish_hand_count_for_floor(self.floor)
        required += desire_grasp_count_for_floor(self.floor)
        required += corrosion_bomb_device_count_for_floor(self.floor)
        required += desire_heart_count_for_floor(self.floor)
        required += angel_shadow_count_for_floor(self.floor)
        required += abyss_observer_count_for_floor(self.floor)
        required += saint_tomb_count_for_floor(self.floor)
        required += silent_judgement_blade_count_for_floor(self.floor)
        required += wrath_pride_cauldron_count_for_floor(self.floor)
        required += gate_sinner_count_for_floor(self.floor)
        required += 1  # void_fairy 확률 배치 여유
        required += enhance_material_object_count_for_floor(self.floor)
        required += twisted_dimension_guide_count_for_floor(self.floor)
        required += 1  # elite weakness bomb
        required += 1 if (self.floor < max_implemented_floor() and not is_boss_floor(self.floor) and not (31 <= self.floor <= 35)) else 0
        return required + 6

    def _passage_key(self, a: Tuple[int, int], b: Tuple[int, int]) -> frozenset[Tuple[int, int]]:
        return frozenset((a, b))

    def _open_passage(self, a: Tuple[int, int], b: Tuple[int, int]) -> None:
        self.passages.add(self._passage_key(a, b))

    def has_passage_between(self, ax: int, ay: int, bx: int, by: int) -> bool:
        if not (0 <= ax < self.size and 0 <= ay < self.size and 0 <= bx < self.size and 0 <= by < self.size):
            return False
        if abs(ax - bx) + abs(ay - by) != 1:
            return False
        return self._passage_key((ax, ay), (bx, by)) in self.passages

    def has_passage(self, x: int, y: int, direction: str) -> bool:
        if direction not in DIRECTIONS:
            return False
        dx, dy = DIRECTIONS[direction]
        return self.has_passage_between(x, y, x + dx, y + dy)

    def passage_degree(self, x: int, y: int) -> int:
        degree = 0
        for dx, dy in DIRECTIONS.values():
            if self.has_passage_between(x, y, x + dx, y + dy):
                degree += 1
        return degree

    def _generate_open_passages(self) -> None:
        """롤백용 전체 개방 통로. 기존 정사각형 맵처럼 모든 인접 칸을 연결한다."""
        self.passages.clear()
        for y in range(self.size):
            for x in range(self.size):
                if x + 1 < self.size:
                    self._open_passage((x, y), (x + 1, y))
                if y + 1 < self.size:
                    self._open_passage((x, y), (x, y + 1))

    def _active_bounds(self) -> Tuple[int, int, int, int]:
        cells = getattr(self, "active_cells", set()) or {
            (x, y)
            for y in range(self.size)
            for x in range(self.size)
            if self.grid[y][x].kind != "void"
        }
        if not cells:
            return 0, 0, self.size - 1, self.size - 1
        xs = [x for x, _y in cells]
        ys = [y for _x, y in cells]
        return min(xs), min(ys), max(xs), max(ys)

    def active_bounds(self) -> Tuple[int, int, int, int]:
        """UI에서 전체 지도 표시 범위를 잡기 위해 사용하는 활성 맵 경계."""
        return self._active_bounds()

    def _normalize_active_shape(self) -> None:
        """
        생성된 폴리오미노가 캔버스 중앙에 오도록 좌표를 평행이동한다.
        """
        if not self.active_cells:
            return

        min_x, min_y, max_x, max_y = self._active_bounds()
        width = max_x - min_x + 1
        height = max_y - min_y + 1
        offset_x = max(0, (self.size - width) // 2 - min_x)
        offset_y = max(0, (self.size - height) // 2 - min_y)

        if offset_x == 0 and offset_y == 0:
            return

        moved = {(x + offset_x, y + offset_y) for x, y in self.active_cells}
        if not all(0 <= x < self.size and 0 <= y < self.size for x, y in moved):
            return

        self.active_cells = moved
        old_player = tuple(self.player_pos)
        self.player_pos = [old_player[0] + offset_x, old_player[1] + offset_y]

    def _generate_open_passages(self) -> None:
        """롤백용 전체 개방 통로. 기존 정사각형 맵처럼 모든 인접 칸을 연결한다."""
        self.passages.clear()
        for y in range(self.size):
            for x in range(self.size):
                if x + 1 < self.size:
                    self._open_passage((x, y), (x + 1, y))
                if y + 1 < self.size:
                    self._open_passage((x, y), (x, y + 1))

    def _generate_procedural_layout(self) -> None:
        """
        칸 덩어리형 랜덤 맵을 생성한다.
        예: 1층 5x5는 정사각형 5x5가 아니라, 25개의 칸을 불규칙하게 이어붙인 형태가 된다.
        맵 바깥은 void로 남지만, UI에서는 여백처럼 보이도록 처리한다.
        """
        for y in range(self.size):
            for x in range(self.size):
                tile = self.grid[y][x]
                tile.kind = "void"
                tile.enemy = None
                tile.item = None
                tile.visited = False

        self.passages.clear()
        start = tuple(self.player_pos)
        self.active_cells = {start}

        # 연결된 폴리오미노 성장. frontier에서 새 칸을 붙여 target_cell_count개를 만든다.
        frontier = set()
        for dx, dy in DIRECTIONS.values():
            nx, ny = start[0] + dx, start[1] + dy
            if 0 <= nx < self.size and 0 <= ny < self.size:
                frontier.add((nx, ny))

        while len(self.active_cells) < self.target_cell_count and frontier:
            scored = []
            center = (self.size // 2, self.size // 2)
            for x, y in frontier:
                active_neighbors = 0
                for dx, dy in DIRECTIONS.values():
                    if (x + dx, y + dy) in self.active_cells:
                        active_neighbors += 1
                # 1개 이웃 위주로 붙이면 가지/윤곽이 살아난다.
                neighbor_score = 3 if active_neighbors == 1 else 1
                distance_score = abs(x - center[0]) + abs(y - center[1])
                scored.append((neighbor_score, random.random() + distance_score * 0.025, x, y))

            scored.sort(reverse=True)
            _neighbor_score, _roll, x, y = scored[0]
            self.active_cells.add((x, y))
            frontier.discard((x, y))

            for dx, dy in DIRECTIONS.values():
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.size and 0 <= ny < self.size and (nx, ny) not in self.active_cells:
                    frontier.add((nx, ny))

        # 혹시 캔버스가 부족한 극단 상황이면 전체에서 추가로 붙인다.
        guard = 0
        while len(self.active_cells) < self.target_cell_count and guard < self.size * self.size * 4:
            guard += 1
            candidates = []
            for x, y in self.active_cells:
                for dx, dy in DIRECTIONS.values():
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < self.size and 0 <= ny < self.size and (nx, ny) not in self.active_cells:
                        candidates.append((nx, ny))
            if not candidates:
                break
            self.active_cells.add(random.choice(candidates))

        self._normalize_active_shape()

        for y in range(self.size):
            for x in range(self.size):
                tile = self.grid[y][x]
                if (x, y) in self.active_cells:
                    tile.kind = "empty"
                    tile.enemy = None
                    tile.item = None
                else:
                    tile.kind = "void"
                    tile.enemy = None
                    tile.item = None

        # 붙어 있는 활성 칸끼리는 모두 이동 가능하게 연결한다.
        # 이 맵은 격벽 미로가 아니라, 이어붙인 칸 덩어리 자체가 통로다.
        self.passages.clear()
        for x, y in self.active_cells:
            for dx, dy in ((1, 0), (0, 1)):
                nx, ny = x + dx, y + dy
                if (nx, ny) in self.active_cells:
                    self._open_passage((x, y), (nx, ny))

        # 시작점이 혹시 모양 밖으로 밀렸다면 가장 중앙에 가까운 활성 칸으로 보정한다.
        if tuple(self.player_pos) not in self.active_cells:
            cx, cy = self.size // 2, self.size // 2
            self.player_pos = list(min(self.active_cells, key=lambda p: abs(p[0] - cx) + abs(p[1] - cy)))

    def _terminal_empty_positions(self) -> List[Tuple[int, int]]:
        """
        게이트/보스/문 죄인 배치 후보를 반환한다.
        완성된 칸 덩어리 맵의 끝부분/말단/외곽에 우선 배치한다.
        """
        px, py = self.player_pos
        min_x, min_y, max_x, max_y = self._active_bounds()
        candidates = []
        for y in range(self.size):
            for x in range(self.size):
                if [x, y] == self.player_pos:
                    continue
                tile = self.grid[y][x]
                if tile.kind == "void":
                    continue
                if tile.kind in ("gate", "stairs", "boss", "gate_sinner"):
                    continue

                distance = abs(px - x) + abs(py - y)
                degree = self.passage_degree(x, y)

                active_neighbors = 0
                for dx, dy in DIRECTIONS.values():
                    if (x + dx, y + dy) in getattr(self, "active_cells", set()):
                        active_neighbors += 1

                # 실제 모양의 바깥 윤곽/가지 끝을 우선한다.
                branch_priority = 3 if degree <= 1 else 2 if degree == 2 and active_neighbors <= 2 else 1
                edge_priority = 1 if x in (min_x, max_x) or y in (min_y, max_y) else 0
                corner_distance = min(
                    abs(x - min_x) + abs(y - min_y),
                    abs(x - min_x) + abs(y - max_y),
                    abs(x - max_x) + abs(y - min_y),
                    abs(x - max_x) + abs(y - max_y),
                )
                corner_priority = 2 if corner_distance == 0 else 1 if corner_distance == 1 else 0
                empty_priority = 1 if tile.kind == "empty" else 0

                candidates.append((branch_priority, corner_priority, edge_priority, empty_priority, distance, random.random(), x, y))

        candidates.sort(reverse=True)
        return [(x, y) for _branch, _corner, _edge, _empty, _distance, _roll, x, y in candidates]

    def _relocate_tile_content(self, source_x: int, source_y: int) -> None:
        """
        마지막에 붙는 특수칸이 자리를 차지할 수 있도록 기존 일반 오브젝트를 다른 빈 활성 칸으로 옮긴다.
        빈 칸이 없으면 기존 내용은 덮어쓴다.
        """
        source = self.grid[source_y][source_x]
        if source.kind == "empty":
            return

        candidates = []
        min_x, min_y, max_x, max_y = self._active_bounds()
        px, py = self.player_pos
        for y in range(self.size):
            for x in range(self.size):
                if (x, y) == (source_x, source_y):
                    continue
                if [x, y] == self.player_pos:
                    continue
                tile = self.grid[y][x]
                if tile.kind == "empty":
                    edge_penalty = 1 if x in (min_x, max_x) or y in (min_y, max_y) else 0
                    dist_player = abs(px - x) + abs(py - y)
                    # 상위 이형체가 특수칸 배치에 밀려날 경우에도 플레이어와 먼 위치를 유지한다.
                    if source.kind == "elite":
                        candidates.append((dist_player, -edge_penalty, random.random(), x, y))
                    else:
                        candidates.append((-edge_penalty, random.random(), x, y))

        if not candidates:
            source.kind = "empty"
            source.enemy = None
            source.item = None
            return

        candidates.sort(reverse=True)
        selected = candidates[0]
        tx, ty = selected[-2], selected[-1]
        target = self.grid[ty][tx]
        target.kind = source.kind
        target.enemy = source.enemy
        target.item = source.item

        source.kind = "empty"
        source.enemy = None
        source.item = None

    def _place_terminal(self, kind: str, count: int) -> None:
        """게이트/보스/문 죄인을 맵 생성 후 마지막에 단말 후보로 붙인다."""
        placed = 0
        for x, y in self._terminal_empty_positions():
            if placed >= count:
                break
            tile = self.grid[y][x]
            if [x, y] == self.player_pos or tile.kind in ("gate", "stairs", "boss", "gate_sinner"):
                continue
            self._relocate_tile_content(x, y)
            tile = self.grid[y][x]
            self._setup_tile_kind(tile, kind)
            placed += 1

        if placed < count:
            self._place(kind, count - placed)

    def _setup_tile_kind(self, tile: Tile, kind: str) -> None:
        """타일 종류를 설정하고 kind에 맞는 enemy/item을 부여한다."""
        tile.kind = kind
        tile.enemy = None
        tile.item = None
        if kind == "mob":
            tile.enemy = make_enemy("mob", self.floor)
        elif kind == "enhanced_mob":
            tile.enemy = make_enhanced_mob(self.floor)
        elif kind == "elite":
            tile.enemy = make_enemy("elite", self.floor)
        elif kind == "boss":
            tile.enemy = make_enemy("boss", self.floor)
        elif kind == "angel_shadow":
            tile.enemy = make_angel_shadow(self.floor)
        elif kind == "void_fairy":
            tile.enemy = make_void_fairy()
        elif kind == "gate_sinner":
            tile.enemy = make_gate_sinner()
        elif kind == "resource":
            tile.item = make_repair_item()
        elif kind == "item":
            roll = random.random()
            if roll < 0.50:
                tile.item = make_repair_item()
            elif roll < 0.85:
                tile.item = make_enhance_item(corrupted=False)
            else:
                if random.random() < 0.45:
                    tile.item = make_corrupt_part_item()
                else:
                    tile.item = make_enhance_item(corrupted=True)
        elif kind == "enhance_cache":
            tile.item = Item("알 수 없는 쓸쓸한 잔해", "enhance_cache", "누군가에게 남기고 싶어했던 염원이 남아 있는 잔해.")
        elif kind == "flesh":
            elite = self._find_first_enemy("elite")
            weakness_attr = elite.weakness_attr if elite else "성속성"
            resist_attr = elite.resist_attr if elite else "허무속성"
            weak_part = elite.weak_part if elite else ""
            tile.item = Item(
                "악의 살덩이",
                "flesh",
                "악의로 꿈틀대는 살덩이. 현재 층 상위 이형체의 약점 속성과 공명한다.",
                attribute=weakness_attr,
                special_effect=resist_attr,
                stat_bonus={"weak_part": weak_part},
            )
        elif kind == "enhance":
            tile.item = make_enhance_item(corrupted=False)
        elif kind == "corrupt_enhance":
            if random.random() < 0.45:
                tile.item = make_corrupt_part_item()
            else:
                tile.item = make_enhance_item(corrupted=True)
        elif kind == "bomb":
            tile.item = make_bomb_item()
        elif kind == "knowledge":
            tile.item = Item("사악한 지식", "knowledge", "읽으면 침식도 +1%. 해당 층의 엘리트 이형의 정체와 약점 정보를 얻는다.")
        elif kind == "memory_fragment":
            tile.item = Item("가라앉은 기억의 단편", "memory_fragment", "심연 속에 가라앉아 있는 세계의 기억.")
        elif kind == "scattered_clue":
            tile.item = Item("심연에 흩어진 단서", "scattered_clue", "심연 깊은 곳에 흩어진 특수패턴의 단서.")
        elif kind == "crimson_wish":
            tile.item = Item("검붉은 심연에 침식된 염원", "crimson_wish", "심연 밑바닥에 침식된 사람들의 염원.")
        elif kind == "corrupted_purifier":
            tile.item = Item("침식된 정화장치", "corrupted_purifier", "심연의 부패와 절망에 침식되었지만 아직 사용할 수 있는 정화장치.")
        elif kind == "crumbled_wish_hand":
            tile.item = Item("바스러져버린 염원이 담긴 손", "crumbled_wish_hand", "바스러져버린 손이 무언가를 쥔 채 심연 밑바닥에 파묻혀 있다.")
        elif kind == "desire_grasp":
            tile.item = Item("욕망의 손아귀", "desire_grasp", "욕망으로 일그러진 손아귀가 심연에서 손짓하고 있다.")
        elif kind == "corrosion_bomb_device":
            tile.item = Item("침식 폭발 장치", "corrosion_bomb_device", "심연의 침식을 품고 있는 장치. 손을 대면 억눌린 심연이 폭발한다.")
        elif kind == "desire_heart":
            tile.item = Item("욕망의 심장", "desire_heart", "욕망으로 일그러진 심장이 심연에서 숨쉬며 맥동한다.")
        elif kind == "abyss_observer":
            tile.item = Item("심연 관측장치", "abyss_observer", "게이트와 천사의 요람 위치를 관측하는 장치.")
        elif kind == "twisted_dimension_guide":
            tile.item = Item("뒤틀린 차원의 인도", "twisted_dimension_guide", "천사의 위치를 뒤틀린 차원 너머로 밀어내는 기묘한 오브젝트.")
        elif kind == "final_pod":
            tile.item = Item("마지막 천사의 요람", "final_pod", "최후의 전투를 앞두고 천사의 상태를 정돈하는 마지막 요람.")
        elif kind == "corruption_root":
            tile.item = Item("침식의 뿌리", "corruption_root", "침식도를 원하는 만큼 끌어올릴 수 있는 세계와 심연의 경계 고유 오브젝트.")
        elif kind == "silent_judgement_blade":
            tile.item = Item(
                "단죄하는 침묵의 칼날",
                "silent_judgement_blade",
                "21~25층 전용 오브젝트. 접촉 시 고유 성자의 잔재 단죄하는 침묵의 칼날을 획득한다.",
            )
        elif kind == "wrath_pride_cauldron":
            tile.item = Item(
                "넘쳐흐르는 분노와 오만의 도가니",
                "wrath_pride_cauldron",
                "26~30층 전용 오브젝트. 파괴하면 이 층 적들에게 걸린 분노와 오만의 능력치 변동을 바꾼다.",
            )
        elif kind == "desire_corruption":
            tile.item = Item("뒤틀린 욕망의 침식", "desire_corruption", "강한 욕망의 침식이 시공을 뒤틀어 만들어낸 특수한 균열.")
        elif kind == "trap":
            tile.item = Item("심연 함정", "trap", "날개가 감지할 수 있는 불확정성 함정이다.")
        elif kind == "pod":
            tile.item = Item("천사의 요람", "pod", "부위 완전 회복과 물자 구매가 가능한 1회용 포드.")
        elif kind == "gate":
            tile.item = Item("심연 게이트", "gate", "다음 심연으로 내려가는 포탈.")
        elif kind == "hate_pulse":
            tile.item = Item("심연의 증오", "hate_pulse", "홀수/짝수 턴에만 기동하는 심연의 미니 함정.")


    def active_empty_positions(self) -> List[Tuple[int, int]]:
        """현재 천사가 이동할 수 있는 활성 맵 칸 중 비어 있는 칸 목록."""
        positions = []
        for y in range(self.size):
            for x in range(self.size):
                if [x, y] != self.player_pos and self.grid[y][x].kind == "empty":
                    positions.append((x, y))
        return positions

    def activate_void_cell(self, x: int, y: int) -> bool:
        """
        공허(void) 칸을 심연에 침식된 이동 가능 칸으로 활성화한다.
        기존 활성 칸과 인접한 공허만 활성화해 고립된 맵 조각이 생기지 않도록 한다.
        """
        if not (0 <= x < self.size and 0 <= y < self.size):
            return False
        tile = self.grid[y][x]
        if tile.kind != "void":
            return False

        adjacent_active = []
        for dx, dy in DIRECTIONS.values():
            nx, ny = x + dx, y + dy
            if (
                0 <= nx < self.size
                and 0 <= ny < self.size
                and self.grid[ny][nx].kind != "void"
                and (nx, ny) in getattr(self, "active_cells", set())
            ):
                adjacent_active.append((nx, ny))

        if not adjacent_active:
            return False

        tile.kind = "empty"
        tile.enemy = None
        tile.item = None
        tile.visited = False
        self.active_cells.add((x, y))
        for neighbor in adjacent_active:
            self._open_passage((x, y), neighbor)
        return True

    def _active_void_positions_adjacent_to_map(self) -> List[Tuple[int, int]]:
        """침식 폭발로 활성화 가능한 공허 칸 후보."""
        candidates = []
        for y in range(self.size):
            for x in range(self.size):
                if self.grid[y][x].kind != "void":
                    continue
                if any(
                    0 <= x + dx < self.size
                    and 0 <= y + dy < self.size
                    and self.grid[y + dy][x + dx].kind != "void"
                    and (x + dx, y + dy) in getattr(self, "active_cells", set())
                    for dx, dy in DIRECTIONS.values()
                ):
                    candidates.append((x, y))
        return candidates

    def _positions_sorted_by_player_distance(self, reverse: bool) -> List[Tuple[int, int]]:
        px, py = self.player_pos
        positions = self.active_empty_positions()
        positions.sort(key=lambda pos: (abs(px - pos[0]) + abs(py - pos[1]), random.random()), reverse=reverse)
        return positions

    def _preferred_distance_band(self) -> Tuple[int, int]:
        """
        맵 크기에 맞춘 중거리 배치 기준.
        요람은 너무 바로 옆이 아니라 대체로 5~7칸 안쪽,
        상위 이형체는 너무 극단적인 끝이 아니라 대체로 5~7칸 바깥 후보를 우선한다.
        """
        lower = 5 if self.target_cell_count >= 25 else 3
        upper = 7 if self.target_cell_count >= 25 else 5
        return lower, upper

    def _place_near_player(self, kind: str, count: int) -> None:
        """
        천사의 요람 계열 배치.
        시작 위치 바로 옆이 아니라, 맵 크기에 맞춰 가급적 5~7칸 내의 중거리 빈 칸에 배치한다.
        """
        px, py = self.player_pos
        preferred_min, preferred_max = self._preferred_distance_band()
        candidates = []
        for x, y in self.active_empty_positions():
            dist = abs(px - x) + abs(py - y)
            if dist <= 1:
                band_score = -3
                penalty = 10
            elif preferred_min <= dist <= preferred_max:
                band_score = 3
                penalty = 0
            elif dist < preferred_min:
                band_score = 1
                penalty = preferred_min - dist
            else:
                band_score = 2
                penalty = dist - preferred_max
            candidates.append((band_score, -penalty, random.random(), x, y))

        candidates.sort(reverse=True)
        placed = 0
        for _band, _penalty, _roll, x, y in candidates:
            if placed >= count:
                break
            self._setup_tile_kind(self.grid[y][x], kind)
            placed += 1
        if placed < count:
            self._place(kind, count - placed)

    def _place_far_from_player(self, kind: str, count: int) -> None:
        """
        상위 이형체 배치.
        시작 위치 근처 조우를 막되, 보스처럼 무조건 맵 끝에 붙이지 않고
        5~7칸 바깥의 중장거리 후보를 우선한다.
        """
        px, py = self.player_pos
        preferred_min, preferred_max = self._preferred_distance_band()
        candidates = []
        for x, y in self.active_empty_positions():
            dist = abs(px - x) + abs(py - y)
            if dist < preferred_min:
                band_score = 0
                penalty = preferred_min - dist
            elif preferred_min <= dist <= preferred_max:
                band_score = 3
                penalty = 0
            else:
                band_score = 2
                penalty = dist - preferred_max

            # 완전 말단은 보스/게이트 느낌이 강해지므로, 동률이면 말단보다 일반 외곽을 약간 선호한다.
            terminal_penalty = 1 if self.passage_degree(x, y) <= 1 else 0
            candidates.append((band_score, -penalty, -terminal_penalty, random.random(), x, y))

        candidates.sort(reverse=True)
        placed = 0
        for _band, _penalty, _terminal, _roll, x, y in candidates:
            if placed >= count:
                break
            self._setup_tile_kind(self.grid[y][x], kind)
            placed += 1
        if placed < count:
            self._place(kind, count - placed)

    def _find_first_position_by_kind(self, kinds: Tuple[str, ...]) -> Optional[Tuple[int, int]]:
        for y, row in enumerate(self.grid):
            for x, tile in enumerate(row):
                if tile.kind in kinds:
                    return (x, y)
        return None

    def _place_angel_shadow_opposite_gate(self) -> None:
        """
        천사의 그림자를 게이트 위치의 반대편에 가깝게 배치한다.
        게이트가 없는 층에서는 보스/문 죄인 또는 플레이어 위치에서 최대한 먼 칸을 고른다.
        """
        source = self._find_first_position_by_kind(("gate", "stairs"))
        if source is None:
            source = self._find_first_position_by_kind(("boss", "gate_sinner"))
        if source is None:
            source = tuple(self.player_pos)

        sx, sy = source
        px, py = self.player_pos
        candidates = []
        for x, y in self.active_empty_positions():
            dist_source = abs(sx - x) + abs(sy - y)
            dist_player = abs(px - x) + abs(py - y)
            edge_degree = self.passage_degree(x, y)
            branch_bonus = 1 if edge_degree <= 1 else 0
            candidates.append((dist_source, dist_player, branch_bonus, random.random(), x, y))

        if not candidates:
            self._place("angel_shadow", 1)
            return

        candidates.sort(reverse=True)
        _dist_source, _dist_player, _branch_bonus, _roll, x, y = candidates[0]
        tile = self.grid[y][x]
        tile.kind = "angel_shadow"
        tile.enemy = make_angel_shadow(self.floor)
        tile.item = None

    def _empty_positions(self) -> List[Tuple[int, int]]:
        positions = []
        for y in range(self.size):
            for x in range(self.size):
                if [x, y] != self.player_pos and self.grid[y][x].kind == "empty":
                    positions.append((x, y))
        random.shuffle(positions)
        return positions

    def _place(self, kind: str, count: int) -> None:
        for x, y in self._empty_positions()[:count]:
            tile = self.grid[y][x]
            self._setup_tile_kind(tile, kind)

    def _find_first_enemy(self, rank: str) -> Optional[Enemy]:
        for row in self.grid:
            for tile in row:
                if tile.kind == rank and tile.enemy:
                    return tile.enemy
        return None

    def _place_specific_bomb(self, attr: str) -> None:
        """엘리트 약점 속성 오버드라이브를 보장 배치한다."""
        positions = self._empty_positions()
        if not positions:
            return
        x, y = positions[0]
        tile = self.grid[y][x]
        tile.kind = "bomb"
        names = {
            "성속성": "선한 자들의 마지막 노래",
            "악속성": "증오와 악의로 가득찬 가시",
            "허무속성": "허무로 울려퍼지는 손",
            "무속성": "무색의 마지막 울림",
        }
        tile.item = Item(
            names.get(attr, "무색의 마지막 울림"),
            "overdrive",
            f"오버드라이브. 집중전투에서 사용 가능. 반드시 명중하는 {attr} 공격. 피해는 현재 천사 공격력의 1.5배.",
            attribute=attr,
            fixed_damage=0,
        )

    def _populate(self) -> None:
        """
        맵 오브젝트 배치 규칙:
        - 함정 최대 2개
        - 엘리트 1개
        - mob: 맵 크기 - 1
        - 강화 이형: 6~10층 1마리
        - 알 수 없는 쓸쓸한 잔해: 모든 층 1개 고정
        - 폭탄 제외 아이템 최대 5개
        - 엘리트 약점속성 폭탄 1개 보장
        - 사악한 지식 1개
        - 2층, 4층에 천사의 요람 1개 보장
        """
        # 36~38층은 세계와 심연의 경계. 최후의 전투를 준비하는 고요한 공간이다.
        if 36 <= self.floor <= 38:
            if self.floor == 36:
                self._place_terminal("gate", 1)
                self._place("resource", 2)
                self._place("enhance", 2)
            elif self.floor == 37:
                self._place_near_player("final_pod", 1)
                self._place("corruption_root", 1)
            elif self.floor == 38:
                self._place_terminal("boss", 1)
                self._place_terminal("gate", 1)
            return

        # 2층 단위 포드는 우선 배치해서 누락을 방지한다.
        if self.floor % 2 == 0:
            self._place_near_player("pod", 1)

        mob_count = mob_count_for_floor(self.floor)
        self._place("mob", mob_count)
        self._place("enhanced_mob", enhanced_mob_count_for_floor(self.floor))

        self._place_far_from_player("elite", elite_count_for_floor(self.floor))
        elite = self._find_first_enemy("elite")

        if 11 <= self.floor <= 15:
            trap_count = random.randint(4, 5)
        elif 6 <= self.floor <= 10:
            trap_count = random.randint(2, 3)
        else:
            trap_count = random.randint(1, 2)
        self._place("trap", trap_count)
        self._place("hate_pulse", hate_pulse_count_for_floor(self.floor))

        item_count = item_object_count_for_floor(self.floor)
        flesh_count = flesh_object_count_for_floor(self.floor)
        self._place("item", item_count)
        self._place("flesh", flesh_count)
        self._place("enhance_cache", lonely_remnant_count_for_floor(self.floor))
        self._place("knowledge", 1)
        self._place("memory_fragment", memory_fragment_count_for_floor(self.floor))
        self._place("scattered_clue", scattered_clue_count_for_floor(self.floor))
        if crimson_wish_count_for_floor(self.floor) and random.random() < 0.60:
            self._place("crimson_wish", 1)
        self._place("corrupted_purifier", corrupted_purifier_count_for_floor(self.floor))
        self._place("crumbled_wish_hand", crumbled_wish_hand_count_for_floor(self.floor))
        self._place("desire_grasp", desire_grasp_count_for_floor(self.floor))
        self._place("corrosion_bomb_device", corrosion_bomb_device_count_for_floor(self.floor))
        self._place("desire_heart", desire_heart_count_for_floor(self.floor))
        self._place("abyss_observer", abyss_observer_count_for_floor(self.floor))
        self._place("saint_tomb", saint_tomb_count_for_floor(self.floor))
        self._place("silent_judgement_blade", silent_judgement_blade_count_for_floor(self.floor))
        self._place("wrath_pride_cauldron", wrath_pride_cauldron_count_for_floor(self.floor))
        self._place("void_fairy", void_fairy_count_for_floor(self.floor))
        self._place("enhance", enhance_material_object_count_for_floor(self.floor))
        self._place("twisted_dimension_guide", twisted_dimension_guide_count_for_floor(self.floor))


        # 엘리트 약점속성 폭탄 1개 보장.
        if elite:
            self._place_specific_bomb(elite.weakness_attr)
        else:
            self._place("bomb", 1)

        # 게이트/보스/문 죄인은 방-복도형 맵과 일반 오브젝트가 전부 생성된 뒤 마지막에 붙인다.
        # 가능한 한 구석/구석 한 칸 앞/가지 끝 후보에 배치한다.
        if is_boss_floor(self.floor):
            self._place_terminal("boss", 1)

        if 31 <= self.floor <= 35:
            self._place_terminal("gate_sinner", gate_sinner_count_for_floor(self.floor))

        if self.floor < max_implemented_floor() and not is_boss_floor(self.floor) and not (31 <= self.floor <= 35):
            self._place_terminal("gate", 1)

        if angel_shadow_count_for_floor(self.floor):
            self._place_angel_shadow_opposite_gate()

    def move(self, direction: str) -> Tuple[str, Tile]:
        """
        지정된 방향으로 정확히 한 칸 이동한다.
        direction은 반드시 DIRECTIONS의 키여야 한다.
        """
        if direction not in DIRECTIONS:
            raise ValueError(f"알 수 없는 이동 방향: {direction}")

        dx, dy = DIRECTIONS[direction]
        x, y = self.player_pos
        nx, ny = x + dx, y + dy

        if not (0 <= nx < self.size and 0 <= ny < self.size):
            return "wall", self.grid[y][x]
        if not self.has_passage_between(x, y, nx, ny):
            return "wall", self.grid[y][x]

        tile = self.grid[ny][nx]

        self.player_pos = [nx, ny]
        tile.visited = True
        return tile.kind, tile

    def get_adjacent_tiles(self) -> Dict[str, Tile]:
        """현재 위치 기준 인접 4방향의 실제 타일을 반환한다."""
        x, y = self.player_pos
        result: Dict[str, Tile] = {}
        for direction, (dx, dy) in DIRECTIONS.items():
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.size and 0 <= ny < self.size and self.has_passage_between(x, y, nx, ny):
                result[direction] = self.grid[ny][nx]
        return result

