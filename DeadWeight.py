"""
DEAD WEIGHT — Cave Extraction Co.
====================================
A top-down 2D survival scavenging game inspired by Lethal Company.
Subterranean Cave Edition — descend into the darkness, miner.

Requirements: Python 3.8+, Pygame 2.x
Install:  pip install pygame
Run:      python scrap_monkey_cave.py

Controls:
  WASD / Arrow Keys      — Move
  Mouse                  — Aim weapon
  Left Click             — Attack
  E (hold 2s near exit)  — Board ship (manual extraction)
  TAB                    — Toggle inventory
  ESC                    — Pause / Back
  SPACE                  — Confirm (menus)
  LeftArrow / RightArrow — Navigate terminal horizontally
"""

import pygame
import sys
import math
import random
import heapq
import json
import os
import time
import array
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict
from enum import Enum, auto

# ─────────────────────────────────────────────────────────────────
#  CONSTANTS
# ─────────────────────────────────────────────────────────────────
SW, SH = 1280, 720
FPS    = 60
TILE   = 40          # pixels per map tile

# Palette
BLACK   = (0,   0,   0)
WHITE   = (255, 255, 255)
DKGRAY  = (25,  25,  30)
GRAY    = (60,  60,  70)
LTGRAY  = (130, 130, 140)
GREEN   = (50,  220, 80)
DKGREEN = (20,  80,  35)
AMBER   = (255, 176, 0)
RED     = (220, 40,  40)
DKRED   = (100, 20,  20)
CYAN    = (0,   220, 220)
GOLD    = (255, 215, 0)
PURPLE  = (140, 60,  200)
BLUE    = (40,  100, 220)
ORANGE  = (255, 120, 20)

# Map tile types
T_WALL    = 0
T_FLOOR   = 1
T_LOOT    = 2   # loot spawn marker
T_DOOR    = 3
T_SHIP    = 4   # exit zone
T_HAZARD  = 5

# Game states
class GS(Enum):
    TITLE_SCREEN = auto()  # static title + save file selection
    ELEVATOR_DOWN= auto()  # elevator descending animation into nav menu
    SHIP_HUB     = auto()  # navigation menu — cave select + shop integrated
    CAVE_TRAVEL  = auto()
    PLAYING      = auto()
    INVENTORY    = auto()
    SHOP         = auto()
    PAUSED       = auto()
    GAME_OVER    = auto()
    WIN_RUN      = auto()

# ─────────────────────────────────────────────────────────────────
#  UTILITY
# ─────────────────────────────────────────────────────────────────
def clamp(v, lo, hi): return max(lo, min(hi, v))
def dist(a, b):       return math.hypot(a[0]-b[0], a[1]-b[1])
def norm(dx, dy):
    d = math.hypot(dx, dy)
    return (dx/d, dy/d) if d else (0, 0)
def angle_to(src, dst):
    return math.atan2(dst[1]-src[1], dst[0]-src[0])

def draw_text(surf, text, x, y, font, color=WHITE, center=False, shadow=False):
    if shadow:
        s = font.render(text, True, BLACK)
        surf.blit(s, (x+2, y+2) if not center else (x - s.get_width()//2 + 2, y+2))
    t = font.render(text, True, color)
    if center:
        surf.blit(t, (x - t.get_width()//2, y))
    else:
        surf.blit(t, (x, y))
    return t.get_width()

def a_star(grid, start, goal, rows, cols):
    """Returns list of (tx,ty) tiles from start to goal, or []."""
    if start == goal: return []
    def h(a): return abs(a[0]-goal[0])+abs(a[1]-goal[1])
    open_h = [(h(start), 0, start, [])]
    visited = set()
    while open_h:
        _, g, cur, path = heapq.heappop(open_h)
        if cur in visited: continue
        visited.add(cur)
        p2 = path + [cur]
        if cur == goal: return p2
        for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):
            nx,ny = cur[0]+dx, cur[1]+dy
            if 0<=nx<cols and 0<=ny<rows and (nx,ny) not in visited:
                if grid[ny][nx] != T_WALL:
                    heapq.heappush(open_h,(g+1+h((nx,ny)),g+1,(nx,ny),p2))
    return []

# ─────────────────────────────────────────────────────────────────
#  CAVE DATA  (replaces Moon data — all locations are underground caves)
# ─────────────────────────────────────────────────────────────────
MOONS = [  # kept as MOONS internally for compatibility
    dict(id='limestone_pit',  name='LURAY CAVERNS',   risk='easy',  cost=0,   color=GREEN,
         loot_range=(4,8),   val_range=(25,200),  danger=1, icon='●',
         desc='Shallow chalk cave.',
         weather_pool=['STILL','STILL','DAMP','DRIPPING'],
         creatures=['cave_cricket','rock_beetle','rock_beetle','rock_beetle','bombardier_beetle'],
         max_wave=4, wave_interval=30.0,
         bg=(12,11,9), floor_col=(52,48,38), wall_col=(38,34,26)),
    dict(id='sulfur_vent',    name='CARLSBAD CAVERN',      risk='easy',  cost=0,   color=(140,255,80),
         loot_range=(5,9),   val_range=(30,400),  danger=1, icon='▲',
         desc='Toxic gas vents. Watch air.',
         weather_pool=['STILL','STILL','GAS_LEAK','DAMP'],
         creatures=['cave_cricket','blind_rat','blind_rat','blind_rat','bombardier_beetle'],
         max_wave=5, wave_interval=25.0,
         bg=(14,12,4), floor_col=(58,52,22), wall_col=(40,36,14)),
    dict(id='crystal_grotto', name='WAITOMO CAVES',  risk='medium',cost=0,   color=CYAN,
         loot_range=(6,10),  val_range=(50,800),  danger=3, icon='◆',
         desc='Crystal caves. Something lurks.',
         weather_pool=['DRIPPING','DAMP','TREMOR','STILL'],
         creatures=['rock_beetle','giant_centipede','cave_spider','bombardier_beetle','bombardier_beetle'],
         max_wave=7, wave_interval=18.0,
         bg=(5,10,14), floor_col=(28,38,52), wall_col=(16,24,36)),
    dict(id='obsidian_shaft', name='MAMMOTH CAVE',  risk='medium',cost=0,   color=AMBER,
         loot_range=(7,12),  val_range=(60,1200),  danger=5, icon='◉',
         desc='Volcanic glass. Dense scrap.',
         weather_pool=['STILL','TREMOR','ECLIPSE'],
         creatures=['giant_centipede','pale_stalker','cave_spider','bombardier_beetle','bombardier_beetle','bombardier_beetle'],
         max_wave=8, wave_interval=14.0,
         bg=(10,5,4), floor_col=(30,22,18), wall_col=(20,14,10)),
    dict(id='flooded_mine',   name='EISRIESENWELT',    risk='hard',  cost=3500, color=(80,180,255),
         loot_range=(8,14),  val_range=(100,1500), danger=8, icon='★',
         desc='Black water. Apex predators.',
         weather_pool=['DAMP','TREMOR','ECLIPSE','STILL'],
         creatures=['pale_stalker','deep_worm','the_watcher','bombardier_beetle','bombardier_beetle','bombardier_beetle','bombardier_beetle'],
         max_wave=10, wave_interval=10.0,
         bg=(4,6,14), floor_col=(20,28,46), wall_col=(12,18,32)),
    dict(id='bone_cavern',    name='NUTTY PUTTY CAVE',     risk='hard',  cost=5000, color=ORANGE,
         loot_range=(9,15),  val_range=(120,2000), danger=9, icon='⬟',
         desc='Burial cave. Walls breathe.',
         weather_pool=['ECLIPSE','DAMP','TREMOR'],
         creatures=['the_watcher','bone_walker','pale_stalker','bombardier_beetle','bombardier_beetle','bombardier_beetle','bombardier_beetle'],
         max_wave=10, wave_interval=9.0,
         bg=(12,4,4), floor_col=(42,24,18), wall_col=(28,14,10)),
    dict(id='abyss_deep',     name='KRUBERA CAVE',       risk='death', cost=12000, color=RED,
         loot_range=(12,20), val_range=(200,2500),danger=10,icon='☠',
         desc='None return. Immense riches.',
         weather_pool=['ECLIPSE','TREMOR','GAS_LEAK'],
         creatures=['bone_walker','the_watcher','deep_worm','pale_stalker','bombardier_beetle','bombardier_beetle','bombardier_beetle','bombardier_beetle','bombardier_beetle'],
         max_wave=12, wave_interval=7.0,
         bg=(6,2,2), floor_col=(28,12,12), wall_col=(18,6,6)),
]

WEATHER_INFO = {
    'STILL':    dict(icon='◌', col=LTGRAY, desc='Dead air. Silent tunnels.',      danger_mod=0.8),
    'DAMP':     dict(icon='≋', col=BLUE,   desc='Moisture seeping through walls.', danger_mod=1.1),
    'DRIPPING': dict(icon='♦', col=CYAN,   desc='Heavy water drip. Slick floors.', danger_mod=1.2),
    'TREMOR':   dict(icon='⚡', col=AMBER,  desc='Seismic activity. Cave-ins.',     danger_mod=1.4),
    'GAS_LEAK': dict(icon='~', col=GREEN,  desc='Toxic vapour rising.',            danger_mod=1.3),
    'ECLIPSE':  dict(icon='◉', col=RED,    desc='DEEP ECLIPSE — ALL ENTITIES WAKE.', danger_mod=2.5),
}

# ─────────────────────────────────────────────────────────────────
#  LOOT TABLE
# ─────────────────────────────────────────────────────────────────
LOOT_TABLE = [
    dict(name='Ore Vein',        weight=2.0, col=(160,140,100), shape='rect'),
    dict(name='Gold Nugget',     weight=3.0, col=GOLD,          shape='rect'),
    dict(name='Crystal Shard',   weight=1.0, col=(120,200,255), shape='diamond'),
    dict(name='Pickaxe Head',    weight=2.5, col=(120,120,80),  shape='circle'),
    dict(name='Carved Idol',     weight=1.5, col=(200,150,80),  shape='diamond'),
    dict(name='Drill Core',      weight=2.0, col=(80,220,160),  shape='circle'),
    dict(name='Fossil',          weight=1.5, col=(180,160,120), shape='rect'),
    dict(name='Luminite',        weight=1.0, col=(100,80,255),  shape='diamond'),
    dict(name='Iron Safe',       weight=3.5, col=(80,80,100),   shape='rect'),
    dict(name='Cave Pearl',      weight=1.5, col=AMBER,         shape='circle'),
    dict(name='Ruby Vein',       weight=1.0, col=(255,60,80),   shape='diamond'),
    dict(name='Miner Flask',     weight=1.0, col=(80,200,120),  shape='circle'),
]

# ─────────────────────────────────────────────────────────────────
#  WEAPONS
# ─────────────────────────────────────────────────────────────────
WEAPONS = [
    dict(id='fists',     name='Bare Fists',    cost=0,      dmg=8,   range=45,  speed=0.35, knockback=60,  col=(220,180,140), swing_arc=80,  desc='Better than nothing.'),
    dict(id='shovel',    name='Shovel',         cost=0,      dmg=18,  range=60,  speed=0.45, knockback=120, col=(150,130,100), swing_arc=90,  desc='Starting weapon.'),
    dict(id='pickaxe',   name='Pickaxe',        cost=220,    dmg=32,  range=62,  speed=0.5,  knockback=150, col=(160,140,80),  swing_arc=85,  desc='Miner classic.'),
    dict(id='knife',     name='Hunting Knife',  cost=340,    dmg=26,  range=50,  speed=0.22, knockback=80,  col=(200,200,180), swing_arc=60,  desc='Fast, low cooldown.'),
    dict(id='bat',       name='Stun Baton',     cost=480,    dmg=40,  range=65,  speed=0.5,  knockback=220, col=(80,200,255),  swing_arc=100, desc='Stuns on hit.'),
    dict(id='lantern',   name='Lantern Flail',  cost=620,    dmg=34,  range=70,  speed=0.45, knockback=170, col=(255,200,60),  swing_arc=140, desc='Wide arc. Burns.'),
    dict(id='axe',       name='Fire Axe',       cost=850,    dmg=62,  range=72,  speed=0.85, knockback=180, col=(220,60,40),   swing_arc=110, desc='Deadly wide arc. Slow swing.'),
    dict(id='spear',     name='Shock Spear',    cost=1100,   dmg=50,  range=120, speed=0.55, knockback=100, col=(100,220,255), swing_arc=30,  desc='Long thrust. Pierces.'),
    dict(id='chain',     name='Ore Chain',      cost=1400,   dmg=44,  range=105, speed=0.72, knockback=240, col=(130,130,160), swing_arc=120, desc='Long reach, wraps.'),
    dict(id='detonator', name='Rock Detonator', cost=2200,   dmg=95,  range=88,  speed=1.6,  knockback=420, col=(255,140,20),  swing_arc=160, desc='Massive blast. Very slow.'),
    dict(id='maul',      name='Obsidian Maul',  cost=3500,   dmg=130, range=74,  speed=1.9,  knockback=520, col=(60,40,80),    swing_arc=130, desc='Volcanic glass hits. Brutal cooldown.'),
    dict(id='abyssal',   name='▲ VOID REAPER',  cost=300000, dmg=999, range=100, speed=0.8,  knockback=1200,col=(200,0,255),   swing_arc=200, desc='[OP] INSTANT KILL. Abyss-forged.'),
]

# ─────────────────────────────────────────────────────────────────
#  UTILITIES  (one equipped at a time)
# ─────────────────────────────────────────────────────────────────
UTILITIES = [
    dict(id='none',           name='None',             cost=0,    desc='No utility equipped.',
         light_bonus=0, speed_bonus=0.0, stamina_bonus=0.0),
    dict(id='better_light',   name='Better Light',     cost=600,  desc='Wider visibility radius.',
         light_bonus=80, speed_bonus=0.0, stamina_bonus=0.0),
    dict(id='boots',          name='Boots',            cost=500,  desc='Slight speed boost.',
         light_bonus=0, speed_bonus=0.08, stamina_bonus=0.0),
    dict(id='stamina_boost',  name='Stamina Tank',     cost=750,  desc='+40 max stamina capacity.',
         light_bonus=0, speed_bonus=0.0, stamina_bonus=40.0),
    dict(id='miners_kit',     name="Miner's Kit",      cost=900,  desc='Light+speed combo.',
         light_bonus=40, speed_bonus=0.05, stamina_bonus=0.0),
    dict(id='adrenaline',     name='Super Boots',  cost=1100, desc='+20 stamina, +5% speed.',
         light_bonus=0, speed_bonus=0.05, stamina_bonus=20.0),
    dict(id='full_rig',       name='Full Rig',         cost=2000, desc='All bonuses. Heavy.',
         light_bonus=60, speed_bonus=0.04, stamina_bonus=30.0),
    dict(id='backpack',       name='Backpack',         cost=800,  desc='+4 carry capacity.',
         light_bonus=0, speed_bonus=0.0, stamina_bonus=0.0, carry_bonus=4.0),
    dict(id='steroids',       name='Steroids',         cost=800, desc='+5 Kg capacity.',
         light_bonus=0, speed_bonus=0.0, stamina_bonus=0.0, carry_bonus=5.0),
]

# ─────────────────────────────────────────────────────────────────
#  PROCEDURAL MAP GENERATOR
# ─────────────────────────────────────────────────────────────────
class MapGen:
    MAP_W = 50
    MAP_H = 50

    def __init__(self, moon_data: dict, weather: str):
        self.moon   = moon_data
        self.weather= weather
        self.grid   = [[T_WALL]*self.MAP_W for _ in range(self.MAP_H)]
        self.rooms: List[pygame.Rect] = []
        self.loot_tiles:  List[Tuple[int,int]] = []
        self.spawn_tiles: List[Tuple[int,int]] = []
        self.creature_spawns: List[Tuple[int,int,str]] = []
        self.player_start = (3, 3)
        self.ship_tile    = (3, 3)
        self._generate()

    def _carve(self, x, y, w, h):
        for ry in range(y, y+h):
            for rx in range(x, x+w):
                if 0 < rx < self.MAP_W-1 and 0 < ry < self.MAP_H-1:
                    self.grid[ry][rx] = T_FLOOR

    def _htunnel(self, x1, x2, y):
        for x in range(min(x1,x2), max(x1,x2)+1):
            if 0 < x < self.MAP_W-1 and 0 < y < self.MAP_H-1:
                self.grid[y][x] = T_FLOOR

    def _vtunnel(self, y1, y2, x):
        for y in range(min(y1,y2), max(y1,y2)+1):
            if 0 < x < self.MAP_W-1 and 0 < y < self.MAP_H-1:
                self.grid[y][x] = T_FLOOR

    def _generate(self):
        n_rooms = random.randint(10, 18)
        for _ in range(400):
            if len(self.rooms) >= n_rooms: break
            w = random.randint(4, 9)
            h = random.randint(4, 8)
            x = random.randint(1, self.MAP_W-w-2)
            y = random.randint(1, self.MAP_H-h-2)
            r = pygame.Rect(x, y, w, h)
            if any(r.inflate(2,2).colliderect(ex) for ex in self.rooms): continue
            self._carve(x, y, w, h)
            if self.rooms:
                prev = self.rooms[-1].center
                cur  = r.center
                if random.random() < 0.5:
                    self._htunnel(prev[0], cur[0], prev[1])
                    self._vtunnel(prev[1], cur[1], cur[0])
                else:
                    self._vtunnel(prev[1], cur[1], prev[0])
                    self._htunnel(prev[0], cur[0], cur[1])
            self.rooms.append(r)

        if not self.rooms:
            self._carve(2,2,self.MAP_W-4,self.MAP_H-4)
            self.rooms.append(pygame.Rect(2,2,self.MAP_W-4,self.MAP_H-4))

        # Ship / start — first room
        sr = self.rooms[0]
        sx, sy = sr.center
        self.player_start = (sx, sy)
        self.ship_tile    = (sx, sy)
        # Mark ship zone
        for dx in range(-2,3):
            for dy in range(-2,3):
                nx,ny = sx+dx, sy+dy
                if 0<nx<self.MAP_W-1 and 0<ny<self.MAP_H-1:
                    self.grid[ny][nx] = T_SHIP

        # Loot in other rooms
        loot_n, _ = self.moon['loot_range']
        for room in self.rooms[1:]:
            for _ in range(random.randint(1, 3)):
                tx = random.randint(room.left+1, room.right-2)
                ty = random.randint(room.top+1,  room.bottom-2)
                if self.grid[ty][tx] == T_FLOOR:
                    self.grid[ty][tx] = T_LOOT
                    self.loot_tiles.append((tx, ty))

        # Hazards
        haz_n = random.randint(2, 4 + self.moon['danger'])
        for _ in range(haz_n):
            tx = random.randint(1,self.MAP_W-2)
            ty = random.randint(1,self.MAP_H-2)
            if self.grid[ty][tx] == T_FLOOR and dist((tx,ty),self.ship_tile)>8:
                self.grid[ty][tx] = T_HAZARD

        # Creature spawns
        dm = WEATHER_INFO[self.weather]['danger_mod']
        c_count = int(self.moon['danger'] * dm * random.uniform(0.8, 1.3))
        c_types  = self.moon['creatures']
        for room in self.rooms[2:]:
            for _ in range(random.randint(0, 2)):
                if len(self.creature_spawns) >= max(c_count, 2):
                    break
                tx = random.randint(room.left, room.right-1)
                ty = random.randint(room.top,  room.bottom-1)
                if self.grid[ty][tx] == T_FLOOR and dist((tx,ty),self.ship_tile) > 10:
                    ctype = random.choice(c_types)
                    self.creature_spawns.append((tx, ty, ctype))

    def walkable(self, tx, ty):
        if tx < 0 or ty < 0 or tx >= self.MAP_W or ty >= self.MAP_H:
            return False
        return self.grid[ty][tx] != T_WALL

    def get(self, tx, ty):
        if 0 <= tx < self.MAP_W and 0 <= ty < self.MAP_H:
            return self.grid[ty][tx]
        return T_WALL

    def set(self, tx, ty, val):
        if 0 <= tx < self.MAP_W and 0 <= ty < self.MAP_H:
            self.grid[ty][tx] = val

# ─────────────────────────────────────────────────────────────────
#  SPRITE DRAWING HELPERS  (pixel-art style, no images required)
# ─────────────────────────────────────────────────────────────────
def draw_player_sprite(surf, cx, cy, angle, weapon_col, attacking, anim):
    """Draw a top-down pixel-art miner (helmet, overalls, alternating legs)."""
    # Shadow
    shadow = pygame.Surface((28, 10), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0,0,0,80), (0,0,28,10))
    surf.blit(shadow, (cx-14, cy+10))

    body = pygame.Surface((26, 26), pygame.SRCALPHA)

    # Overalls — deep blue/denim
    pygame.draw.ellipse(body, (40, 60, 100), (3, 5, 20, 18))
    # Miner hardhat — yellow
    pygame.draw.ellipse(body, (200, 170, 20), (5, 1, 16, 12))
    pygame.draw.rect(body, (180, 150, 15), (3, 8, 20, 5))   # brim
    # Headlamp on hat
    lamp_col = (255, 255, 180) if True else (80, 80, 60)
    pygame.draw.circle(body, lamp_col, (13, 5), 3)
    pygame.draw.circle(body, WHITE, (13, 5), 1)
    # Face/goggles
    pygame.draw.ellipse(body, (80, 210, 200, 200), (7, 7, 12, 7))  # goggle visor

    # Alternating legs — proper gait using anim counter
    leg_col = (30, 50, 85)
    # Left leg leads when sin positive, right leg when negative
    left_ext  = int(math.sin(anim) * 5)
    right_ext = int(-math.sin(anim) * 5)
    pygame.draw.rect(body, leg_col, (5,  19, 5, 6 + left_ext))
    pygame.draw.rect(body, leg_col, (16, 19, 5, 6 + right_ext))
    # Boot tips
    pygame.draw.rect(body, (20, 30, 60), (4,  24 + left_ext,  6, 3))
    pygame.draw.rect(body, (20, 30, 60), (15, 24 + right_ext, 6, 3))

    rotated = pygame.transform.rotate(body, -math.degrees(angle))
    r = rotated.get_rect(center=(cx, cy))
    surf.blit(rotated, r.topleft)

    # Weapon swing indicator (attack direction bound to mouse angle)
    if attacking > 0:
        pygame.draw.line(surf, weapon_col,
                        (cx + math.cos(angle)*10, cy + math.sin(angle)*10),
                        (cx + math.cos(angle)*50, cy + math.sin(angle)*50), 3)

def draw_tile_map(surf, mapgen, cam_x, cam_y, highlight_ship=True):
    sx0 = max(0, cam_x // TILE - 1)
    sy0 = max(0, cam_y // TILE - 1)
    sx1 = min(mapgen.MAP_W, (cam_x + SW) // TILE + 2)
    sy1 = min(mapgen.MAP_H, (cam_y + SH) // TILE + 2)

    cave = mapgen.moon
    floor_c = cave['floor_col']
    wall_c  = cave['wall_col']

    for ty in range(int(sy0), int(sy1)):
        for tx in range(int(sx0), int(sx1)):
            t    = mapgen.grid[ty][tx]
            px   = tx*TILE - cam_x
            py   = ty*TILE - cam_y
            rect = pygame.Rect(px, py, TILE, TILE)

            if t == T_WALL:
                # Jagged rock / triplanar AO simulation: darker base + edge highlights
                pygame.draw.rect(surf, wall_c, rect)
                # AO darkening on inner edges
                ao_col = (max(0,wall_c[0]-18), max(0,wall_c[1]-18), max(0,wall_c[2]-18))
                pygame.draw.rect(surf, ao_col, rect, 2)
                # Normal-map style corner highlights for jagged rock feel
                seed_v = (tx*31 + ty*17) & 0xFF
                if seed_v < 60:
                    hi = (min(255,wall_c[0]+28), min(255,wall_c[1]+28), min(255,wall_c[2]+22))
                    hw = TILE // 3
                    hh = TILE // 3
                    ox = (seed_v % 3) * hw
                    oy = ((seed_v >> 2) % 3) * hh
                    pygame.draw.rect(surf, hi, (px+ox, py+oy, hw, hh))
                # Damp sheen — thin blue-grey line on bottom
                pygame.draw.line(surf, (max(0,wall_c[0]-5), max(0,wall_c[1]-5), min(255,wall_c[2]+15)),
                                 (px, py+TILE-2), (px+TILE, py+TILE-2), 1)
            elif t == T_FLOOR:
                pygame.draw.rect(surf, floor_c, rect)
                # Subtle stone grain
                grain = (max(0,floor_c[0]-6), max(0,floor_c[1]-6), max(0,floor_c[2]-6))
                pygame.draw.rect(surf, grain, rect, 1)
            elif t == T_SHIP:
                # Ladder/exit shaft — wooden planks pattern
                sc = (55, 45, 28)
                pygame.draw.rect(surf, sc, rect)
                for i in range(0, TILE, 8):
                    plank = (65, 52, 32) if (i // 8) % 2 == 0 else (48, 38, 22)
                    pygame.draw.rect(surf, plank, (px, py+i, TILE, 8))
                    pygame.draw.line(surf, (35,25,12), (px, py+i), (px+TILE, py+i), 1)
                pygame.draw.rect(surf, (80, 60, 30), rect, 2)
                # "SURFACE ▲" hint glyph in center
                midx, midy = int(px+TILE//2), int(py+TILE//2)
                pygame.draw.polygon(surf, (140,110,50),
                    [(midx, midy-7),(midx-6, midy+3),(midx+6, midy+3)])
            elif t == T_LOOT:
                pygame.draw.rect(surf, floor_c, rect)
                pulse = int(math.sin(pygame.time.get_ticks()*0.003)*4)+8
                pygame.draw.circle(surf, GOLD, (px+TILE//2, py+TILE//2), pulse)
                pygame.draw.circle(surf, WHITE, (px+TILE//2, py+TILE//2), 4)
            elif t == T_HAZARD:
                # Gas/acid pool — greenish glow
                pygame.draw.rect(surf, (15, 28, 10), rect)
                for i in range(0, TILE*2, 10):
                    pygame.draw.line(surf, (40, 100, 20), (px+i-TILE, py), (px+i, py+TILE), 3)
                pygame.draw.rect(surf, (60, 160, 30), rect, 2)
                # Bubble animation
                bt = pygame.time.get_ticks() * 0.002
                for bx2, by2 in [(px+10, py+15), (px+25, py+8), (px+32, py+22)]:
                    br = int(2 + abs(math.sin(bt + bx2*0.1)) * 3)
                    pygame.draw.circle(surf, (80,200,40,120), (bx2, by2), br, 1)
            elif t == T_DOOR:
                pygame.draw.rect(surf, (60,50,80), rect)

def draw_loot_item(surf, lx, ly, item):
    """Draw a dropped/visible loot item."""
    t = pygame.time.get_ticks() * 0.003
    glow_r = int(18 + 4*math.sin(t))
    glow_surf = pygame.Surface((glow_r*2+4, glow_r*2+4), pygame.SRCALPHA)
    pygame.draw.circle(glow_surf, (*item['col'], 50), (glow_r+2, glow_r+2), glow_r)
    surf.blit(glow_surf, (lx - glow_r - 2, ly - glow_r - 2))

    shape = item.get('shape','rect')
    c = item['col']
    if shape == 'rect':
        pygame.draw.rect(surf, c, (lx-9, ly-7, 18, 14))
        pygame.draw.rect(surf, WHITE, (lx-9, ly-7, 18, 14), 1)
    elif shape == 'diamond':
        pts = [(lx,ly-10),(lx+10,ly),(lx,ly+10),(lx-10,ly)]
        pygame.draw.polygon(surf, c, pts)
        pygame.draw.polygon(surf, WHITE, pts, 1)
    elif shape == 'circle':
        pygame.draw.circle(surf, c, (lx, ly), 8)
        pygame.draw.circle(surf, WHITE, (lx, ly), 8, 1)

# ─────────────────────────────────────────────────────────────────
#  ENEMY SPRITES  (unique frightening designs per type)
# ─────────────────────────────────────────────────────────────────
class EnemySprite:
    @staticmethod
    def draw(surf, cx, cy, angle, etype, hp_frac, anim_tick):
        t = anim_tick * 0.05
        bob = math.sin(t) * 3

        if etype == 'cave_cricket':
            # Tiny hopping insect — harmless looking, just a nuisance
            EnemySprite._draw_shadow(surf, cx, cy, 12, 4)
            # Body — small pale yellow-green
            pygame.draw.ellipse(surf, (180, 200, 100), (cx-7, cy-5+int(bob), 14, 10))
            # Head
            pygame.draw.circle(surf, (160,180,80), (cx, cy-9+int(bob)), 5)
            # Antennae
            pygame.draw.line(surf, (120,140,60), (cx-2,cy-12+int(bob)),(cx-8,cy-20+int(bob)),1)
            pygame.draw.line(surf, (120,140,60), (cx+2,cy-12+int(bob)),(cx+8,cy-20+int(bob)),1)
            # 6 tiny legs
            for i in range(3):
                lox = -5 + i*5; loy = int(bob)
                jump = int(math.sin(t*3 + i)*4)
                pygame.draw.line(surf,(100,120,50),(cx+lox,cy+2+loy),(cx+lox-4,cy+8+loy+jump),1)
                pygame.draw.line(surf,(100,120,50),(cx+lox,cy+2+loy),(cx+lox+4,cy+8+loy-jump),1)
            # Eyes — small bright red
            pygame.draw.circle(surf, (255,60,60), (cx-2,cy-10+int(bob)), 2)
            pygame.draw.circle(surf, (255,60,60), (cx+2,cy-10+int(bob)), 2)

        elif etype == 'rock_beetle':
            # Round armoured beetle — slow, tough shell
            EnemySprite._draw_shadow(surf, cx, cy, 16, 6)
            # Shell — dark grey-brown with texture
            pygame.draw.ellipse(surf, (70,60,50), (cx-12, cy-8+int(bob), 24, 16))
            pygame.draw.ellipse(surf, (90,80,65), (cx-9, cy-5+int(bob), 18, 11))
            # Shell seam
            pygame.draw.line(surf,(50,40,30),(cx,cy-8+int(bob)),(cx,cy+8+int(bob)),1)
            # Head — tiny, tucked under
            pygame.draw.circle(surf, (60,50,40), (cx, cy+6+int(bob)), 4)
            # Mandibles
            pygame.draw.line(surf,(80,65,45),(cx-2,cy+8+int(bob)),(cx-5,cy+12+int(bob)),2)
            pygame.draw.line(surf,(80,65,45),(cx+2,cy+8+int(bob)),(cx+5,cy+12+int(bob)),2)
            # 6 stubby legs
            for i, (ox,oy) in enumerate([(-10,-3),(-10,2),(-10,7),(10,-3),(10,2),(10,7)]):
                pygame.draw.line(surf,(55,45,35),(cx+ox,cy+oy+int(bob)),
                    (cx+ox+(ox//abs(ox))*6,cy+oy+4+int(bob)),2)
            # Eyes — dull orange
            pygame.draw.circle(surf,(180,80,20),(cx-3,cy-5+int(bob)),2)
            pygame.draw.circle(surf,(180,80,20),(cx+3,cy-5+int(bob)),2)

        elif etype == 'blind_rat':
            # Blind albino cave rat — twitchy, erratic movement
            EnemySprite._draw_shadow(surf, cx, cy, 14, 5)
            twitch = int(math.sin(t*8)*2)  # fast twitch
            # Body — long, pale pink
            pygame.draw.ellipse(surf, (220,180,180), (cx-10+twitch, cy-5+int(bob), 20, 12))
            # Head — elongated snout
            pygame.draw.ellipse(surf, (210,170,170), (cx-5+twitch, cy-12+int(bob), 14, 12))
            pygame.draw.ellipse(surf, (200,160,160), (cx+twitch, cy-10+int(bob), 10, 6))  # snout
            # No eyes — blind, sealed skin where eyes would be
            pygame.draw.ellipse(surf,(190,150,150),(cx-4+twitch,cy-10+int(bob),5,3))
            pygame.draw.ellipse(surf,(190,150,150),(cx+1+twitch,cy-10+int(bob),5,3))
            # Whiskers
            for wx in [-1,1]:
                pygame.draw.line(surf,(160,130,130),(cx+2*wx+twitch,cy-8+int(bob)),
                    (cx+14*wx+twitch,cy-10+int(bob)),1)
            # Tail
            tail_end_x = cx - 12 + int(math.sin(t)*6)
            pygame.draw.line(surf,(180,140,140),(cx-10+twitch,cy+4+int(bob)),(tail_end_x,cy+12+int(bob)),2)
            # Legs
            for ox in [-6,-2,2,6]:
                pygame.draw.line(surf,(190,150,150),(cx+ox+twitch,cy+5+int(bob)),
                    (cx+ox+twitch,cy+12+int(bob)),2)

        elif etype == 'giant_centipede':
            # Multi-segmented horror — 8 visible segments, many legs
            EnemySprite._draw_shadow(surf, cx, cy, 28, 8)
            segments = 7
            seg_col = [(80,30,20),(100,40,25),(90,35,22),(80,30,20),(95,38,24),(85,32,20),(80,30,20)]
            for s in range(segments):
                offset_x = int(math.sin(t + s*0.8)*6)
                offset_y = int(math.cos(t*0.7 + s*0.6)*3)
                sx2 = cx + (s-3)*6 + offset_x
                sy2 = cy + int(bob) + offset_y
                sc = seg_col[s % len(seg_col)]
                pygame.draw.ellipse(surf, sc, (sx2-5, sy2-4, 10, 8))
                # Legs on each segment
                leg_wiggle = int(math.sin(t*2 + s)*4)
                pygame.draw.line(surf,(60,20,15),(sx2,sy2),(sx2-8,sy2+6+leg_wiggle),1)
                pygame.draw.line(surf,(60,20,15),(sx2,sy2),(sx2+8,sy2+6-leg_wiggle),1)
            # Head — larger, two long antennae
            pygame.draw.circle(surf,(110,45,30),(cx-18+int(bob),cy+int(bob)),8)
            pygame.draw.circle(surf,(255,50,50),(cx-22+int(bob),cy-2+int(bob)),3)  # eye
            pygame.draw.circle(surf,(255,50,50),(cx-22+int(bob),cy+4+int(bob)),3)  # eye
            pygame.draw.line(surf,(80,25,15),(cx-22+int(bob),cy-3+int(bob)),(cx-36+int(bob),cy-14+int(bob)),2)
            pygame.draw.line(surf,(80,25,15),(cx-22+int(bob),cy+5+int(bob)),(cx-36+int(bob),cy+14+int(bob)),2)
            # Mandibles
            pygame.draw.line(surf,(150,60,30),(cx-24+int(bob),cy+int(bob)),(cx-32+int(bob),cy-4+int(bob)),3)
            pygame.draw.line(surf,(150,60,30),(cx-24+int(bob),cy+int(bob)),(cx-32+int(bob),cy+4+int(bob)),3)

        elif etype == 'cave_spider':
            # Massive cave spider — larger, pale, with glowing eyes
            EnemySprite._draw_shadow(surf, cx, cy, 26, 10)
            # Abdomen — bulbous, pale
            pygame.draw.ellipse(surf, (200,190,170), (cx-13, cy-8+int(bob), 26, 18))
            pygame.draw.ellipse(surf, (215,205,185), (cx-9, cy-5+int(bob), 18, 12))
            # Cephalothorax
            pygame.draw.ellipse(surf, (180,168,148), (cx-9, cy-18+int(bob), 18, 14))
            # 8 long pale legs
            for i in range(8):
                ang = i*math.pi/4 - math.pi/2 + math.sin(t+i*0.7)*0.25
                mid_x = cx + math.cos(ang)*16
                mid_y = cy + math.sin(ang)*12 + bob
                end_x = cx + math.cos(ang+0.4)*30
                end_y = cy + math.sin(ang+0.4)*24 + bob
                pygame.draw.line(surf,(160,145,125),(cx,int(cy+bob)),(int(mid_x),int(mid_y)),3)
                pygame.draw.line(surf,(140,128,108),(int(mid_x),int(mid_y)),(int(end_x),int(end_y)),2)
            # 8 glowing eyes — pink-red
            for ei in range(8):
                ea = ei*math.pi/4
                ex2 = cx + math.cos(ea)*5
                ey2 = cy + math.sin(ea)*4 + int(bob) - 14
                pygame.draw.circle(surf,(255,80,80),(int(ex2),int(ey2)),2)
            # Fangs
            pygame.draw.line(surf,(150,130,100),(cx-3,cy-8+int(bob)),(cx-6,cy-2+int(bob)),2)
            pygame.draw.line(surf,(150,130,100),(cx+3,cy-8+int(bob)),(cx+6,cy-2+int(bob)),2)

        elif etype == 'pale_stalker':
            # Tall, gangly humanoid cave predator — unsettling proportions
            EnemySprite._draw_shadow(surf, cx, cy, 18, 8)
            # Long thin body
            pygame.draw.rect(surf,(180,175,190),(cx-5,cy-30+int(bob),10,32))
            # Head — oversized smooth oval
            pygame.draw.ellipse(surf,(195,190,205),(cx-12,cy-46+int(bob),24,22))
            # No nose. Mouth — thin horizontal slit
            pygame.draw.line(surf,(100,90,110),(cx-6,cy-36+int(bob)),(cx+6,cy-36+int(bob)),2)
            # Eyes — large pale blue, almost no iris
            pygame.draw.ellipse(surf,(220,230,255),(cx-8,cy-43+int(bob),8,10))
            pygame.draw.ellipse(surf,(220,230,255),(cx+1,cy-43+int(bob)),8,10) if False else None
            pygame.draw.ellipse(surf,(220,230,255),(cx,cy-43+int(bob),8,10))
            # Pupils — tiny black dots
            pygame.draw.circle(surf,BLACK,(cx-4,cy-39+int(bob)),2)
            pygame.draw.circle(surf,BLACK,(cx+4,cy-39+int(bob)),2)
            # Long arms — reach below knees
            arm_sway = int(math.sin(t)*8)
            pygame.draw.line(surf,(170,165,180),(cx-5,cy-24+int(bob)),(cx-14,cy+4+int(bob)+arm_sway),3)
            pygame.draw.line(surf,(170,165,180),(cx+5,cy-24+int(bob)),(cx+14,cy+4+int(bob)-arm_sway),3)
            # Clawed fingers
            for fx in [-3,-1,1,3]:
                pygame.draw.line(surf,(140,130,150),(cx-14+fx,cy+4+int(bob)+arm_sway),(cx-14+fx-1,cy+10+int(bob)+arm_sway),1)
            # Legs
            leg_sway = int(math.sin(t)*5)
            pygame.draw.line(surf,(160,155,170),(cx-4,cy+2+int(bob)),(cx-6,cy+20+int(bob)+leg_sway),3)
            pygame.draw.line(surf,(160,155,170),(cx+4,cy+2+int(bob)),(cx+6,cy+20+int(bob)-leg_sway),3)

        elif etype == 'deep_worm':
            # Massive segmented worm that bursts from walls — terrifying scale
            EnemySprite._draw_shadow(surf, cx, cy, 35, 10)
            # Body segments emerging from ground
            for s in range(5):
                wa = math.sin(t + s*0.9)*12
                wx2 = int(cx + wa)
                wy2 = cy + s*8 - 20 + int(bob)
                seg_r = max(4, 18 - s*3)
                seg_c = (clamp(140-s*15,20,180), clamp(80-s*10,10,100), clamp(60-s*8,5,80))
                pygame.draw.circle(surf, seg_c, (wx2, wy2), seg_r)
                # Segment rings
                pygame.draw.circle(surf, (clamp(seg_c[0]-20,0,255),clamp(seg_c[1]-10,0,255),clamp(seg_c[2]-10,0,255)),
                    (wx2,wy2), seg_r, 2)
            # Head — large circular maw
            head_x = cx + int(math.sin(t)*10)
            head_y = cy - 24 + int(bob)
            pygame.draw.circle(surf,(130,70,50),(head_x,head_y),18)
            # Maw — concentric rings of teeth
            pygame.draw.circle(surf,(60,30,25),(head_x,head_y),14)
            pygame.draw.circle(surf,(180,40,20),(head_x,head_y),10)
            pygame.draw.circle(surf,(80,20,15),(head_x,head_y),6)
            # Teeth around maw
            for ti in range(8):
                ta = ti*math.pi/4 + t*0.5
                tooth_x = head_x + int(math.cos(ta)*13)
                tooth_y = head_y + int(math.sin(ta)*13)
                pygame.draw.circle(surf,(220,200,150),(tooth_x,tooth_y),3)
            # Tiny vestigial eyes above maw
            pygame.draw.circle(surf,(255,200,50),(head_x-6,head_y-14),3)
            pygame.draw.circle(surf,(255,200,50),(head_x+6,head_y-14),3)

        elif etype == 'the_watcher':
            # Massive floating eye — drifts silently, paralyzing stare
            EnemySprite._draw_shadow(surf, cx, cy, 30, 8)
            # Floating motion — no legs, just drifts
            float_y = int(math.sin(t*0.6)*8)
            # Body — large fleshy orb
            eye_size = 26
            pygame.draw.circle(surf,(160,140,120),(cx, cy+float_y+int(bob)),eye_size)
            pygame.draw.circle(surf,(180,160,140),(cx,cy+float_y+int(bob)),eye_size-4)
            # Iris — deep violet
            iris_size = int(14 + 3*math.sin(t*0.8))  # dilating pupil
            pygame.draw.circle(surf,(80,30,140),(cx,cy+float_y+int(bob)),iris_size)
            # Pupil — vertical slit, absolute black
            pygame.draw.ellipse(surf,BLACK,(cx-3,cy+float_y+int(bob)-iris_size//2,6,iris_size))
            # Veins radiating from eye
            for vi in range(8):
                va = vi*math.pi/4
                vr1 = eye_size - 2; vr2 = eye_size + 10
                pygame.draw.line(surf,(180,60,60),
                    (cx+int(math.cos(va)*vr1),cy+int(math.sin(va)*vr1)+float_y+int(bob)),
                    (cx+int(math.cos(va)*vr2),cy+int(math.sin(va)*vr2)+float_y+int(bob)),1)
            # Eyelids — partially open, blinking
            blink = abs(math.sin(t*0.3))
            lid_h = int(eye_size * blink * 0.4)
            if lid_h > 0:
                pygame.draw.ellipse(surf,(120,100,80),
                    (cx-eye_size,cy+float_y+int(bob)-eye_size,eye_size*2,lid_h*2))
                pygame.draw.ellipse(surf,(120,100,80),
                    (cx-eye_size,cy+float_y+int(bob)+eye_size-lid_h,eye_size*2,lid_h*2))
            # Trailing tentacle wisps
            for wi in range(4):
                wa = wi*math.pi/2 + t*0.3
                wend_x = cx + int(math.cos(wa+0.5)*40)
                wend_y = cy + int(math.sin(wa+0.3)*30) + float_y + int(bob)
                pygame.draw.line(surf,(100,80,120,100),(cx,cy+float_y+int(bob)),(wend_x,wend_y),1)

        elif etype == 'bone_walker':
            # Undead skeleton assembled from cave bones — apex horror
            EnemySprite._draw_shadow(surf, cx, cy, 22, 8)
            # Pelvis/lower body
            pygame.draw.ellipse(surf,(200,190,175),(cx-10,cy+2+int(bob),20,12))
            # Spine
            for sv in range(6):
                vy = cy - sv*7 + 2 + int(bob)
                pygame.draw.ellipse(surf,(210,200,185),(cx-3,vy-2,6,5))
                pygame.draw.ellipse(surf,(180,170,155),(cx-4,vy-3,8,7),1)
            # Ribcage
            for ri in range(3):
                ry2 = cy - 18 - ri*6 + int(bob)
                pygame.draw.arc(surf,(195,185,170),(cx-14,ry2-4,14,8),0,math.pi,2)
                pygame.draw.arc(surf,(195,185,170),(cx,ry2-4,14,8),0,math.pi,2)
            # Skull
            skull_y = cy - 44 + int(bob)
            pygame.draw.ellipse(surf,(215,205,190),(cx-11,skull_y,22,20))
            # Eye sockets — hollow black
            pygame.draw.ellipse(surf,(20,15,10),(cx-8,skull_y+4,7,6))
            pygame.draw.ellipse(surf,(20,15,10),(cx+2,skull_y+4,7,6))
            # Faint glow in sockets
            g_pulse = int(60+40*abs(math.sin(t*1.5)))
            pygame.draw.ellipse(surf,(g_pulse,g_pulse//3,0),(cx-7,skull_y+5,5,4))
            pygame.draw.ellipse(surf,(g_pulse,g_pulse//3,0),(cx+3,skull_y+5,5,4))
            # Jaw — slight open/close
            jaw_drop = int(abs(math.sin(t*2))*4)
            pygame.draw.ellipse(surf,(200,190,175),(cx-8,skull_y+15+jaw_drop,16,6))
            # Arm bones — swinging
            arm_ang = math.sin(t)*0.6
            for side in [-1,1]:
                ax = cx + side*10; ay = cy-22+int(bob)
                end_x = ax + int(math.cos(arm_ang*side)*20)
                end_y = ay + int(math.sin(arm_ang*side)*20) + 12
                pygame.draw.line(surf,(200,190,175),(ax,ay),(end_x,end_y),3)
                # Hand — claw fingers
                for fi in range(3):
                    fa = arm_ang*side + (fi-1)*0.25
                    fx2 = end_x + int(math.cos(fa)*8)
                    fy2 = end_y + int(math.sin(fa)*8)
                    pygame.draw.line(surf,(190,180,165),(end_x,end_y),(fx2,fy2),1)
            # Leg bones
            leg_sway = math.sin(t)*0.5
            for side in [-1,1]:
                lx2 = cx + side*6
                pygame.draw.line(surf,(200,190,175),(lx2,cy+10+int(bob)),
                    (lx2+int(math.sin(leg_sway*side)*8),cy+26+int(bob)),3)

        elif etype in ('hoarding_bug', 'snare_flea', 'baboon_hawk', 'bunker_spider',
                        'thumper', 'bracken', 'eyeless_dog', 'forest_keeper',
                        'jester', 'ghost_girl', 'coil_head'):
            # Six-legged insect with glowing mandibles
            body_col = (100, 70, 20)
            EnemySprite._draw_shadow(surf, cx, cy, 22, 8)
            # Shell
            pygame.draw.ellipse(surf, body_col, (cx-12, cy-8+bob, 24, 16))
            pygame.draw.ellipse(surf, (130, 95, 30), (cx-10, cy-6+bob, 20, 12))
            # Glowing eyes
            pygame.draw.circle(surf, (255,80,0), (cx-4, cy-3+int(bob)), 3)
            pygame.draw.circle(surf, (255,80,0), (cx+4, cy-3+int(bob)), 3)
            pygame.draw.circle(surf, GOLD, (cx-4, cy-3+int(bob)), 1)
            pygame.draw.circle(surf, GOLD, (cx+4, cy-3+int(bob)), 1)
            # Legs (3 per side)
            leg_col = (70,50,10)
            for i, (ox,oy) in enumerate([(-12,-4),(-12,0),(-12,5),(12,-4),(12,0),(12,5)]):
                lx = cx + ox; ly = cy + oy + int(bob)
                ex = lx + (ox//abs(ox) if ox else 0)*8 + int(math.sin(t+i)*4)
                ey = ly + 6
                pygame.draw.line(surf, leg_col, (lx,ly), (ex,ey), 2)
            # Mandibles
            pygame.draw.line(surf, (200,160,20), (cx-5,cy+7+int(bob)),(cx-9,cy+14+int(bob)), 2)
            pygame.draw.line(surf, (200,160,20), (cx+5,cy+7+int(bob)),(cx+9,cy+14+int(bob)), 2)

        elif etype == 'snare_flea':
            # Spider-like, eight legs, translucent sac
            EnemySprite._draw_shadow(surf, cx, cy, 18, 6)
            # Body sac
            sac = pygame.Surface((28,20), pygame.SRCALPHA)
            pygame.draw.ellipse(sac, (160,200,100,180), (0,0,28,20))
            pygame.draw.ellipse(sac, (200,255,150,80), (4,3,20,14))
            surf.blit(sac, (cx-14, cy-10+int(bob)))
            # Eight legs
            for i in range(8):
                ang = i * math.pi/4 + t*0.5
                lx = cx + math.cos(ang)*14
                ly = cy + math.sin(ang)*14 + bob
                ex = cx + math.cos(ang)*26
                ey = cy + math.sin(ang)*22 + bob
                pygame.draw.line(surf, (100,140,60), (int(lx),int(ly)), (int(ex),int(ey)), 2)
            # Eyes — eight small red dots
            for i in range(8):
                ea = i*math.pi/4 + 0.3
                ex = cx + math.cos(ea)*6
                ey = cy + math.sin(ea)*5 + bob
                pygame.draw.circle(surf, (255,30,30), (int(ex),int(ey)), 2)

        elif etype == 'baboon_hawk':
            # Hunched creature with claws and glowing orange eyes
            EnemySprite._draw_shadow(surf, cx, cy, 24, 10)
            # Body
            pygame.draw.ellipse(surf, (60,35,20), (cx-14, cy-18+int(bob), 28, 34))
            # Head — beak
            pygame.draw.ellipse(surf, (80,50,25), (cx-10, cy-22+int(bob), 20, 18))
            pygame.draw.polygon(surf, (130,90,20), [(cx-3,cy-15+int(bob)),(cx+3,cy-15+int(bob)),(cx,cy-8+int(bob))])
            # Eyes
            pygame.draw.circle(surf, (255,120,0), (cx-5, cy-18+int(bob)), 4)
            pygame.draw.circle(surf, (255,120,0), (cx+5, cy-18+int(bob)), 4)
            pygame.draw.circle(surf, BLACK, (cx-5, cy-18+int(bob)), 2)
            pygame.draw.circle(surf, BLACK, (cx+5, cy-18+int(bob)), 2)
            # Wings
            ang = math.sin(t)*0.4
            pygame.draw.polygon(surf, (50,30,15), [(cx-14,cy-5+int(bob)),(cx-28+int(math.cos(ang)*8), cy+8+int(bob)),(cx-10,cy+10+int(bob))])
            pygame.draw.polygon(surf, (50,30,15), [(cx+14,cy-5+int(bob)),(cx+28-int(math.cos(ang)*8), cy+8+int(bob)),(cx+10,cy+10+int(bob))])
            # Talons
            for ox in [-8, 8]:
                pygame.draw.line(surf,(90,70,20),(cx+ox,cy+16+int(bob)),(cx+ox-4,cy+24+int(bob)),3)
                pygame.draw.line(surf,(90,70,20),(cx+ox,cy+16+int(bob)),(cx+ox+4,cy+24+int(bob)),3)

        elif etype == 'bunker_spider':
            # Massive spider with jagged legs and fangs
            EnemySprite._draw_shadow(surf, cx, cy, 28, 10)
            # Abdomen
            pygame.draw.ellipse(surf, (30,20,40), (cx-14, cy-10+int(bob), 28, 20))
            pygame.draw.ellipse(surf, (50,35,60), (cx-10, cy-6+int(bob), 20, 14))
            # Head / thorax
            pygame.draw.ellipse(surf, (40,25,50), (cx-10, cy-20+int(bob), 20, 16))
            # 8 jagged legs
            for i in range(8):
                ang = i*math.pi/4 - math.pi/2 + math.sin(t+i)*0.3
                mid_x = cx + math.cos(ang)*18
                mid_y = cy + math.sin(ang)*14 + bob
                end_x = cx + math.cos(ang+0.5)*32
                end_y = cy + math.sin(ang+0.5)*26 + bob
                pygame.draw.line(surf, (80,50,100), (cx,int(cy+bob)), (int(mid_x),int(mid_y)), 3)
                pygame.draw.line(surf, (60,40,80), (int(mid_x),int(mid_y)), (int(end_x),int(end_y)), 2)
            # Eyes — multiple green
            for ex,ey in [(-5,-18),(-2,-18),(2,-18),(5,-18),(-4,-14),(4,-14)]:
                pygame.draw.circle(surf, (50,255,80), (cx+ex, cy+ey+int(bob)), 2)
            # Fangs
            pygame.draw.line(surf, (180,80,180), (cx-4,cy-10+int(bob)),(cx-6,cy-4+int(bob)),3)
            pygame.draw.line(surf, (180,80,180), (cx+4,cy-10+int(bob)),(cx+6,cy-4+int(bob)),3)

        elif etype == 'thumper':
            # Armoured brute with a massive jaw and stumpy legs
            EnemySprite._draw_shadow(surf, cx, cy, 30, 12)
            # Body — plated
            pygame.draw.rect(surf, (60,50,40), (cx-18, cy-14+int(bob), 36, 28))
            # Armour plates
            for px2,py2,pw,ph in [(-16,-12,14,10),(2,-12,14,10),(-16,0,14,10),(2,0,14,10)]:
                pygame.draw.rect(surf, (90,75,55), (cx+px2, cy+py2+int(bob), pw, ph))
                pygame.draw.rect(surf, (110,95,70), (cx+px2, cy+py2+int(bob), pw, ph), 1)
            # Head
            pygame.draw.ellipse(surf, (80,65,50), (cx-16, cy-26+int(bob), 32, 20))
            # MASSIVE JAW
            jaw_open = int(math.sin(t)*4+4)
            pygame.draw.rect(surf, (100,80,55), (cx-14, cy-16+jaw_open+int(bob), 28, 12))
            # Teeth
            for tx2 in range(-10, 12, 6):
                pygame.draw.polygon(surf, WHITE, [(cx+tx2,cy-16+jaw_open+int(bob)),(cx+tx2+3,cy-16+jaw_open+int(bob)),(cx+tx2+1,cy-10+int(bob))])
            # Red eyes
            pygame.draw.circle(surf, (255,30,20), (cx-6, cy-20+int(bob)), 5)
            pygame.draw.circle(surf, (255,30,20), (cx+6, cy-20+int(bob)), 5)
            pygame.draw.circle(surf, (255,160,100), (cx-6, cy-20+int(bob)), 2)
            pygame.draw.circle(surf, (255,160,100), (cx+6, cy-20+int(bob)), 2)
            # Stumpy legs
            pygame.draw.rect(surf, (50,40,30), (cx-14, cy+14+int(bob), 10, 10))
            pygame.draw.rect(surf, (50,40,30), (cx+4,  cy+14+int(bob), 10, 10))

        elif etype == 'bracken':
            # Tall, thin creature — arms too long, no visible face
            EnemySprite._draw_shadow(surf, cx, cy, 20, 6)
            # Very tall thin body
            pygame.draw.rect(surf, (25,30,20), (cx-8, cy-30+int(bob), 16, 42))
            # Head — featureless with slight asymmetry
            pygame.draw.ellipse(surf, (35,40,28), (cx-9, cy-42+int(bob), 18, 16))
            # Inhumanly long arms hanging
            arm_swing = math.sin(t*0.7)*12
            # Left arm
            pygame.draw.line(surf, (20,25,15), (cx-8, cy-20+int(bob)), (cx-28+int(arm_swing), cy+20+int(bob)), 4)
            pygame.draw.line(surf, (20,25,15), (cx-28+int(arm_swing), cy+20+int(bob)), (cx-38+int(arm_swing), cy+34+int(bob)), 3)
            # Right arm
            pygame.draw.line(surf, (20,25,15), (cx+8, cy-20+int(bob)), (cx+28-int(arm_swing), cy+20+int(bob)), 4)
            pygame.draw.line(surf, (20,25,15), (cx+28-int(arm_swing), cy+20+int(bob)), (cx+38-int(arm_swing), cy+34+int(bob)), 3)
            # Claws
            for finger in range(3):
                fa = (finger-1)*0.3
                pygame.draw.line(surf, (60,80,40),
                    (cx-38+int(arm_swing), cy+34+int(bob)),
                    (cx-38+int(arm_swing)+int(math.cos(fa)*10), cy+34+int(bob)+int(math.sin(fa)*10)), 2)
                pygame.draw.line(surf, (60,80,40),
                    (cx+38-int(arm_swing), cy+34+int(bob)),
                    (cx+38-int(arm_swing)+int(math.cos(math.pi+fa)*10), cy+34+int(bob)+int(math.sin(math.pi+fa)*10)), 2)
            # Eyes — two pale discs barely visible
            pygame.draw.circle(surf, (200,220,180,120), (cx-4, cy-36+int(bob)), 2)
            pygame.draw.circle(surf, (200,220,180,120), (cx+4, cy-36+int(bob)), 2)

        elif etype == 'eyeless_dog':
            # Sleek quadruped — no eyes, just gaping nostrils
            EnemySprite._draw_shadow(surf, cx, cy, 30, 10)
            # Body
            pygame.draw.ellipse(surf, (55,40,35), (cx-18, cy-10+int(bob), 36, 22))
            # Head
            pygame.draw.ellipse(surf, (65,48,40), (cx-14, cy-24+int(bob), 28, 18))
            # Snout
            pygame.draw.ellipse(surf, (75,55,45), (cx-8, cy-18+int(bob), 16, 10))
            # Nostrils — no eyes
            pygame.draw.circle(surf, BLACK, (cx-4, cy-14+int(bob)), 3)
            pygame.draw.circle(surf, BLACK, (cx+4, cy-14+int(bob)), 3)
            pygame.draw.circle(surf, (100,30,20), (cx-4, cy-14+int(bob)), 2)
            pygame.draw.circle(surf, (100,30,20), (cx+4, cy-14+int(bob)), 2)
            # Where eyes should be — just scars/seams
            pygame.draw.line(surf, (40,28,22), (cx-12, cy-20+int(bob)),(cx-6,cy-20+int(bob)), 2)
            pygame.draw.line(surf, (40,28,22), (cx+6,  cy-20+int(bob)),(cx+12,cy-20+int(bob)), 2)
            # Legs
            for lox, loy in [(-12,8),(12,8),(-10,4),(10,4)]:
                sway = math.sin(t + lox)*5
                pygame.draw.line(surf,(45,32,26),(cx+lox, cy+loy+int(bob)),(cx+lox+int(sway), cy+loy+18+int(bob)),4)

        elif etype == 'forest_keeper':
            # Impossibly tall tree-like entity — 3x scale
            EnemySprite._draw_shadow(surf, cx, cy, 35, 12)
            # Main trunk body
            pygame.draw.rect(surf, (30,40,20), (cx-12, cy-50+int(bob), 24, 62))
            # Bark texture lines
            for bi in range(-45, 15, 8):
                pygame.draw.line(surf, (20,28,14), (cx-12, cy+bi+int(bob)), (cx+12, cy+bi+6+int(bob)), 1)
            # Head — mass of branches
            for i in range(8):
                ba = i*math.pi/4 + math.sin(t+i)*0.2
                bx = cx + math.cos(ba)*20
                by = cy - 48 + math.sin(ba)*15 + bob
                pygame.draw.line(surf, (35,50,20), (cx, cy-44+int(bob)), (int(bx),int(by)), 3)
            # Core head glow
            pygame.draw.circle(surf, (20,30,10), (cx, cy-44+int(bob)), 14)
            # Single eye — massive, slowly opens/closes
            eye_open = int(8 + 4*math.sin(t*0.5))
            pygame.draw.ellipse(surf, (40,55,25), (cx-6, cy-50+int(bob), 12, eye_open))
            pygame.draw.ellipse(surf, (160,255,80), (cx-4, cy-50+int(bob)+eye_open//4, 8, eye_open//2))
            pygame.draw.circle(surf, BLACK, (cx, cy-50+int(bob)+eye_open//2), eye_open//4)
            # Root-legs
            for rx in [-12,-4,4,12]:
                pygame.draw.line(surf,(25,35,15),(cx+rx, cy+12+int(bob)),(cx+rx+rx//3, cy+28+int(bob)),4)

        elif etype == 'jester':
            # Disturbing jester — off proportions, cracked mask face
            EnemySprite._draw_shadow(surf, cx, cy, 26, 10)
            # Body
            pygame.draw.ellipse(surf, (80,20,80), (cx-14, cy-12+int(bob), 28, 30))
            # Ruffled collar
            for i in range(8):
                ca = i*math.pi/4
                rx = cx + math.cos(ca)*16; ry = cy - 4 + math.sin(ca)*10 + bob
                pygame.draw.circle(surf, (200,50,200), (int(rx),int(ry)), 5)
            # Head
            pygame.draw.ellipse(surf, (240,220,200), (cx-13, cy-36+int(bob), 26, 28))
            # Crack
            pygame.draw.lines(surf, (100,80,80), False, [(cx-2,cy-36+int(bob)),(cx+1,cy-28+int(bob)),(cx-1,cy-22+int(bob))], 2)
            # Painted smile — too wide
            pygame.draw.arc(surf, RED, (cx-12, cy-26+int(bob), 24, 12), math.pi, 0, 3)
            # Eyes — black hollow dots
            eye_sz = int(4 + 2*abs(math.sin(t*2)))
            pygame.draw.ellipse(surf, BLACK, (cx-9, cy-32+int(bob), 8, eye_sz))
            pygame.draw.ellipse(surf, BLACK, (cx+1, cy-32+int(bob), 8, eye_sz))
            # Bell hat tips
            pygame.draw.polygon(surf, (150,30,150), [(cx-10,cy-36+int(bob)),(cx-5,cy-50+int(bob)),(cx,cy-36+int(bob))])
            pygame.draw.polygon(surf, (150,30,150), [(cx,cy-36+int(bob)),(cx+5,cy-50+int(bob)),(cx+10,cy-36+int(bob))])
            pygame.draw.circle(surf, GOLD, (cx-5, cy-52+int(bob)), 4)
            pygame.draw.circle(surf, GOLD, (cx+5, cy-52+int(bob)), 4)

        elif etype == 'ghost_girl':
            # Translucent pale girl, floating, hollow eyes
            ghost_surf = pygame.Surface((60, 80), pygame.SRCALPHA)
            by = int(bob*2)
            # Dress/body — translucent white
            pygame.draw.ellipse(ghost_surf, (220,220,240,150), (10, 30+by, 40, 44))
            # Head
            pygame.draw.ellipse(ghost_surf, (230,225,240,200), (15, 10+by, 30, 28))
            # Hair — dark strands
            for hx in range(15, 45, 4):
                pygame.draw.line(ghost_surf, (60,50,70,180), (hx, 10+by), (hx-2, 30+by), 2)
            # Hollow eye sockets
            pygame.draw.ellipse(ghost_surf, (20,10,30,220), (18, 18+by, 10, 12))
            pygame.draw.ellipse(ghost_surf, (20,10,30,220), (32, 18+by, 10, 12))
            # Glow from eyes
            pygame.draw.ellipse(ghost_surf, (180,100,255,120), (20, 20+by, 6, 8))
            pygame.draw.ellipse(ghost_surf, (180,100,255,120), (34, 20+by, 6, 8))
            # Mouth — open scream
            pygame.draw.ellipse(ghost_surf, (40,20,50,200), (22, 28+by, 16, 8))
            # Floating hair tendrils
            for i in range(3):
                ta = t + i
                tx2 = 30 + int(math.sin(ta)*15)
                ty2 = 8 + int(math.cos(ta*1.3)*8) + by
                pygame.draw.line(ghost_surf, (80,60,90,150), (30, 10+by), (tx2, ty2), 2)
            surf.blit(ghost_surf, (cx-30, cy-50))
            return  # early return, handled above

        elif etype == 'coil_head':
            # Metal mannequin head on a spring — terrifying
            EnemySprite._draw_shadow(surf, cx, cy, 22, 8)
            # Spring body
            coils = 6
            spring_h = 40
            for i in range(coils):
                y1 = cy + 20 - i*(spring_h//coils) + int(bob)
                y2 = cy + 20 - (i+1)*(spring_h//coils) + int(bob)
                coil_x = int(math.sin(t + i*1.2)*6)
                pygame.draw.arc(surf, (150,150,160),
                    (cx-10+coil_x, y2, 20, y1-y2+4),
                    0, math.pi, 3)
            # Mannequin head
            hy = cy - 20 + int(bob)
            pygame.draw.ellipse(surf, (200,195,190), (cx-14, hy-14, 28, 26))
            # Featureless except for eye sockets
            pygame.draw.ellipse(surf, (60,55,60), (cx-9, hy-6, 10, 8))
            pygame.draw.ellipse(surf, (60,55,60), (cx+0, hy-6, 10, 8))
            # Crack lines
            pygame.draw.line(surf, (140,135,130), (cx, hy-14), (cx, hy+12), 1)
            # Metal screws
            pygame.draw.circle(surf, (100,100,110), (cx-8, hy-10), 2)
            pygame.draw.circle(surf, (100,100,110), (cx+8, hy-10), 2)


        elif etype == 'bombardier_beetle':
            # Bombardier Beetle — glossy blue-black shell, glowing acid sac
            EnemySprite._draw_shadow(surf, cx, cy, 15, 6)
            # Elytra (wing covers) — blue-black iridescent
            pygame.draw.ellipse(surf, (20, 30, 80), (cx-13, cy-7+int(bob), 26, 17))
            pygame.draw.ellipse(surf, (35, 50, 120), (cx-10, cy-5+int(bob), 20, 12))
            # Wing seam
            pygame.draw.line(surf,(10,18,55),(cx,cy-7+int(bob)),(cx,cy+10+int(bob)),1)
            # Head — bright orange-red warning colouration
            pygame.draw.circle(surf, (220, 80, 20), (cx, cy-10+int(bob)), 7)
            pygame.draw.circle(surf, (255, 120, 30), (cx, cy-10+int(bob)), 5)
            # Antennae
            ant_sway = int(math.sin(t*2)*3)
            pygame.draw.line(surf,(200,60,10),(cx-3,cy-16+int(bob)),(cx-10+ant_sway,cy-24+int(bob)),2)
            pygame.draw.line(surf,(200,60,10),(cx+3,cy-16+int(bob)),(cx+10+ant_sway,cy-24+int(bob)),2)
            # Acid gland at abdomen tip — glowing green-yellow, pulses
            acid_pulse = int(60+40*abs(math.sin(t*3)))
            pygame.draw.circle(surf,(acid_pulse,200,30),(cx,cy+10+int(bob)),5)
            pygame.draw.circle(surf,(min(255,acid_pulse+60),255,80),(cx,cy+10+int(bob)),3)
            # Six legs — thin and quick
            for i,(ox,oy) in enumerate([(-11,-2),(-11,2),(-11,7),(11,-2),(11,2),(11,7)]):
                leg_kick = int(math.sin(t*4+i)*3)
                pygame.draw.line(surf,(15,25,70),(cx+ox,cy+oy+int(bob)),
                    (cx+ox+(ox//abs(ox))*7,cy+oy+5+leg_kick+int(bob)),2)
            # Eyes — compound, bright yellow
            pygame.draw.circle(surf,(220,200,0),(cx-4,cy-12+int(bob)),2)
            pygame.draw.circle(surf,(220,200,0),(cx+4,cy-12+int(bob)),2)

        # HP bar (below creature)
        bar_y = cy + 28
        bar_w = 36
        pygame.draw.rect(surf, DKRED, (cx-bar_w//2, bar_y, bar_w, 5))
        pygame.draw.rect(surf, RED, (cx-bar_w//2, bar_y, int(bar_w*hp_frac), 5))

    @staticmethod
    def _draw_shadow(surf, cx, cy, rx, ry):
        shadow = pygame.Surface((rx*2, ry*2), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0,0,0,60), (0, 0, rx*2, ry*2))
        surf.blit(shadow, (cx-rx, cy-ry+14))

# ─────────────────────────────────────────────────────────────────
#  ENTITY CLASSES
# ─────────────────────────────────────────────────────────────────
class LootDrop:
    def __init__(self, tx, ty, moon_data):
        self.tx = tx
        self.ty = ty
        self.px = tx*TILE + TILE//2
        self.py = ty*TILE + TILE//2
        template = random.choice(LOOT_TABLE)
        vmin, vmax = moon_data['val_range']
        self.name   = template['name']
        self.value  = int(random.randint(vmin, vmax) * 0.70)
        self.weight = template['weight']
        self.col    = template['col']
        self.shape  = template['shape']
        self.active = True

    def draw(self, surf, cam_x, cam_y):
        if not self.active: return
        sx, sy = self.px - cam_x, self.py - cam_y
        draw_loot_item(surf, int(sx), int(sy), {'col':self.col,'shape':self.shape})


class Creature:
    # Cave-themed animals — scare factor scales with difficulty tier
    # Tier 1 (easy): small cave critters
    # Tier 2 (medium): aggressive cave predators
    # Tier 3 (hard/death): apex horrors
    HP_TABLE = {
        # Tier 1 — small critters
        'cave_cricket':  20, 'rock_beetle':  30, 'blind_rat':  25,
        # Tier 2 — predators
        'giant_centipede': 65, 'cave_spider': 80, 'pale_stalker': 90,
        # Tier 3 — apex horrors
        'deep_worm': 140, 'the_watcher': 160, 'bone_walker': 200,
        'bombardier_beetle': 35,
        # Legacy fallbacks (used by old cave data still referencing them)
        'hoarding_bug':30, 'snare_flea':25, 'baboon_hawk':50,
        'bunker_spider':70, 'thumper':120, 'bracken':90,
        'eyeless_dog':100, 'forest_keeper':200, 'jester':160,
        'ghost_girl':80, 'coil_head':140,
    }
    DMG_TABLE = {
        'cave_cricket': 5,  'rock_beetle': 10, 'blind_rat': 8,
        'bombardier_beetle': 8,
        'giant_centipede': 20, 'cave_spider': 25, 'pale_stalker': 28,
        'deep_worm': 40, 'the_watcher': 35, 'bone_walker': 45,
        'hoarding_bug':8, 'snare_flea':12, 'baboon_hawk':18,
        'bunker_spider':22, 'thumper':30, 'bracken':28,
        'eyeless_dog':25, 'forest_keeper':45, 'jester':38,
        'ghost_girl':20, 'coil_head':35,
    }
    SPD_TABLE = {
        'cave_cricket': 110, 'rock_beetle': 70, 'blind_rat': 95,
        'bombardier_beetle': 65,
        'giant_centipede': 100, 'cave_spider': 85, 'pale_stalker': 90,
        'deep_worm': 75, 'the_watcher': 60, 'bone_walker': 80,
        'hoarding_bug':80, 'snare_flea':70, 'baboon_hawk':130,
        'bunker_spider':90, 'thumper':110, 'bracken':95,
        'eyeless_dog':120, 'forest_keeper':80, 'jester':100,
        'ghost_girl':60, 'coil_head':85,
    }

    def __init__(self, tx, ty, etype):
        self.px     = float(tx*TILE + TILE//2)
        self.py     = float(ty*TILE + TILE//2)
        self.etype  = etype
        base_hp = self.HP_TABLE.get(etype, 60)
        danger_scale = 1.0 + (CURRENT_DANGER - 1) * 0.22  # +22% HP per danger level above 1 (steeper scaling)
        self.hp_max = int(base_hp * danger_scale)
        self.hp     = float(self.hp_max)
        self.dmg    = self.DMG_TABLE.get(etype, 15)
        self.speed  = self.SPD_TABLE.get(etype, 90)
        self.alive  = True
        self.state  = 'patrol'
        self.path:  List[Tuple[int,int]] = []
        self.path_timer = 0.0
        self.patrol_dest = None
        self.patrol_timer = 0.0
        self.angle  = 0.0
        self.anim   = 0
        self.stun   = 0.0        # stun time remaining
        self.atk_cooldown = 0.0
        self.atk_range = 38.0
        self._kb_vx = 0.0
        self._kb_vy = 0.0

    @property
    def tile_pos(self): return (int(self.px//TILE), int(self.py//TILE))

    def take_hit(self, dmg, kbx, kby):
        self.hp = max(0, self.hp - dmg)
        self._kb_vx = kbx
        self._kb_vy = kby
        self.stun = 0.3
        if self.hp <= 0:
            self.alive = False

    def update(self, dt, player_px, player_py, mapgen, detect_radius=280):
        if not self.alive: return
        self.anim += 1

        # Knockback
        if abs(self._kb_vx) > 1 or abs(self._kb_vy) > 1:
            self._move(self._kb_vx*dt, self._kb_vy*dt, mapgen)
            self._kb_vx *= 0.85
            self._kb_vy *= 0.85

        if self.stun > 0:
            self.stun -= dt
            return

        pd = dist((self.px,self.py),(player_px, player_py))

        # State machine — uses detect_radius boosted by Threat Level
        if self.etype == 'hoarding_bug':
            if pd < detect_radius * 0.71: self.state = 'chase'
            else:        self.state = 'patrol'
        elif self.etype == 'ghost_girl':
            if pd < detect_radius * 1.07: self.state = 'chase'
            if random.random() < 0.003 and pd < detect_radius * 1.43:
                self.px = player_px + random.uniform(-200,200)
                self.py = player_py + random.uniform(-200,200)
        elif self.etype == 'coil_head':
            if pd > detect_radius * 1.07: self.state = 'patrol'
            else:        self.state = 'freeze' if pd < 180 else 'chase'
        else:
            if pd < detect_radius: self.state = 'chase'
            elif pd > detect_radius * 1.43 and self.state == 'chase': self.state = 'patrol'

        # Movement
        if self.state == 'chase':
            self.path_timer -= dt
            if self.path_timer <= 0:
                self.path_timer = 0.5
                ptx, pty = int(player_px//TILE), int(player_py//TILE)
                self.path = a_star(mapgen.grid, self.tile_pos, (ptx,pty), mapgen.MAP_H, mapgen.MAP_W)
            if self.path:
                ntx,nty = self.path[0]
                nx = ntx*TILE + TILE//2
                ny = nty*TILE + TILE//2
                dx,dy = nx-self.px, ny-self.py
                d = math.hypot(dx,dy)
                if d < 6:
                    self.path.pop(0)
                else:
                    spd = self.speed
                    self._move(dx/d*spd*dt, dy/d*spd*dt, mapgen)
                    self.angle = math.atan2(dy, dx)

        elif self.state == 'patrol':
            self.patrol_timer -= dt
            if not self.patrol_dest or self.patrol_timer <= 0:
                for _ in range(30):
                    tx = random.randint(1, mapgen.MAP_W-2)
                    ty = random.randint(1, mapgen.MAP_H-2)
                    if mapgen.walkable(tx, ty):
                        self.patrol_dest = (tx,ty)
                        self.patrol_timer = random.uniform(3,7)
                        self.path = a_star(mapgen.grid, self.tile_pos, (tx,ty), mapgen.MAP_H, mapgen.MAP_W)
                        break
            if self.path:
                ntx,nty = self.path[0]
                nx = ntx*TILE+TILE//2; ny = nty*TILE+TILE//2
                dx,dy = nx-self.px, ny-self.py
                d = math.hypot(dx,dy)
                if d < 6: self.path.pop(0)
                else:
                    spd = self.speed * 0.5
                    self._move(dx/d*spd*dt, dy/d*spd*dt, mapgen)
                    self.angle = math.atan2(dy,dx)
        # 'freeze' state does nothing

        # Attack
        if self.atk_cooldown > 0:
            self.atk_cooldown -= dt

        if self.etype == 'bombardier_beetle':
            # Ranged: fires acid projectile at player if in range, keeps distance
            ranged_range = 300.0
            if pd < ranged_range and self.atk_cooldown <= 0:
                self.atk_cooldown = 2.2  # fire every ~2.2 seconds
                # Return a special tuple signaling a projectile should be spawned
                return ('shoot', self.px, self.py)
            # Beetle tries to keep medium distance — retreats if too close
            if pd < 120 and self.state == 'chase':
                # Back away from player
                dx2 = self.px - player_px
                dy2 = self.py - player_py
                d2  = math.hypot(dx2, dy2) or 1
                self._move(dx2/d2 * self.speed * 0.7 * dt, dy2/d2 * self.speed * 0.7 * dt, mapgen)
            return False

        if pd < self.atk_range and self.atk_cooldown <= 0:
            self.atk_cooldown = 1.2
            return True  # signal melee hit
        return False

    def _move(self, vx, vy, mapgen):
        nx = self.px + vx
        ny = self.py + vy
        hw = TILE*0.35
        tx,ty = int(nx//TILE), int(self.py//TILE)
        if mapgen.walkable(tx,ty): self.px = nx
        tx,ty = int(self.px//TILE), int(ny//TILE)
        if mapgen.walkable(tx,ty): self.py = ny

    def draw(self, surf, cam_x, cam_y):
        if not self.alive: return
        sx = int(self.px - cam_x)
        sy = int(self.py - cam_y)
        if -80 < sx < SW+80 and -80 < sy < SH+80:
            EnemySprite.draw(surf, sx, sy, self.angle, self.etype,
                             self.hp/self.hp_max, self.anim)
            # Stun flash
            if self.stun > 0:
                fl = pygame.Surface((36,36), pygame.SRCALPHA)
                pygame.draw.circle(fl, (255,255,255,120), (18,18), 18)
                surf.blit(fl, (sx-18, sy-18))


class Particle:
    def __init__(self, x,y,vx,vy,col,life,size=3):
        self.x,self.y = x,y; self.vx,self.vy=vx,vy
        self.col=col; self.life=life; self.max_life=life; self.size=size
    def update(self,dt):
        self.x+=self.vx*dt; self.y+=self.vy*dt
        self.vy+=120*dt; self.vx*=0.95
        self.life-=dt
    def draw(self,surf,cam_x,cam_y):
        a = max(0, int(255*self.life/self.max_life))
        sx,sy = int(self.x-cam_x), int(self.y-cam_y)
        if 0<=sx<SW and 0<=sy<SH:
            s = pygame.Surface((self.size*2,self.size*2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*self.col,a), (self.size,self.size), self.size)
            surf.blit(s, (sx-self.size, sy-self.size))


class SwingEffect:
    """Arc sweep visual for weapon attack."""
    def __init__(self, ox,oy, angle, arc_deg, weapon_range, col):
        self.ox,self.oy = ox,oy
        self.angle   = angle
        self.arc     = math.radians(arc_deg)
        self.range   = weapon_range
        self.col     = col
        self.life    = 0.18
        self.max_life= 0.18
    def update(self,dt): self.life -= dt
    def done(self): return self.life <= 0
    def draw(self, surf, cam_x, cam_y):
        alpha = int(200 * self.life/self.max_life)
        sx = int(self.ox - cam_x)
        sy = int(self.oy - cam_y)
        steps = 14
        for i in range(steps):
            frac = i/steps
            a = self.angle - self.arc/2 + self.arc*frac
            ex = sx + math.cos(a)*self.range*(0.5+0.5*frac)
            ey = sy + math.sin(a)*self.range*(0.5+0.5*frac)
            r = max(0,min(255,self.col[0])); g=max(0,min(255,self.col[1])); b=max(0,min(255,self.col[2]))
            s = pygame.Surface((12,12), pygame.SRCALPHA)
            pygame.draw.circle(s, (r,g,b,alpha), (6,6), int(6*(1-frac)+2))
            surf.blit(s, (int(ex)-6, int(ey)-6))



# -----------------------------------------------------------------
#  BEETLE PROJECTILE
# -----------------------------------------------------------------
class BeetleProjectile:
    """Acid glob fired by the Bombardier Beetle."""
    SPEED  = 240.0
    DAMAGE = 12

    def __init__(self, ox, oy, target_px, target_py):
        self.px, self.py = float(ox), float(oy)
        dx = target_px - ox
        dy = target_py - oy
        d  = math.hypot(dx, dy) or 1
        self.vx = dx/d * self.SPEED
        self.vy = dy/d * self.SPEED
        self.alive = True
        self.life  = 2.4

    def update(self, dt, player_px, player_py, mapgen):
        if not self.alive: return False
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return False
        self.px += self.vx * dt
        self.py += self.vy * dt
        tx, ty = int(self.px // TILE), int(self.py // TILE)
        if not mapgen.walkable(tx, ty):
            self.alive = False
            return False
        if dist((self.px, self.py), (player_px, player_py)) < 22:
            self.alive = False
            return True
        return False

    def draw(self, surf, cam_x, cam_y):
        if not self.alive: return
        sx = int(self.px - cam_x)
        sy = int(self.py - cam_y)
        if -20 < sx < SW+20 and -20 < sy < SH+20:
            t2 = pygame.time.get_ticks() * 0.008
            glow = pygame.Surface((20, 20), pygame.SRCALPHA)
            g_alpha = int(80 + 40*abs(math.sin(t2)))
            pygame.draw.circle(glow, (80, 220, 30, g_alpha), (10, 10), 8)
            surf.blit(glow, (sx-10, sy-10))
            pygame.draw.circle(surf, (60, 200, 20), (sx, sy), 5)
            pygame.draw.circle(surf, (180, 255, 80), (sx, sy), 3)


# ─────────────────────────────────────────────────────────────────
#  PLAYER
# ─────────────────────────────────────────────────────────────────
class Player:
    MAX_HP      = 100
    SPEED       = 210
    SPRINT_MULT = 1.65
    CARRY_MAX   = 10
    BASE_MAX_STAMINA = 100.0
    STAMINA_DRAIN  = 38.0   # per second while sprinting
    STAMINA_REGEN  = 7.0    # base per second — further slowed by weight
    STAMINA_COOLDOWN_TIME = 2.0  # seconds delay before regen after full depletion
    ENCUMB_SPEED_MIN   = 0.45   # minimum speed multiplier at max carry weight
    ENCUMB_REGEN_MIN   = 0.20   # minimum regen multiplier at max carry weight

    def __init__(self, tx, ty):
        self.px   = float(tx*TILE + TILE//2)
        self.py   = float(ty*TILE + TILE//2)
        self.hp   = float(self.MAX_HP)
        self.angle= 0.0
        self.anim = 0.0
        self.inv: List[LootDrop] = []   # held loot
        self.credits = 0
        self.weapon_id = 'shovel'
        self.utility_id = 'none'        # equipped utility
        self.atk_cooldown = 0.0
        self.hurt_flash   = 0.0
        self.alive = True
        self.iframes = 0.0   # invincibility frames after hit
        self.stamina = self.BASE_MAX_STAMINA
        self.stamina_depleted = False     # True when fully exhausted
        self._stamina_cooldown = 0.0     # countdown before regen resumes
        self.is_sprinting = False

    @property
    def tile_pos(self): return (int(self.px//TILE), int(self.py//TILE))

    @property
    def carry_capacity(self):
        util = self.get_utility()
        return self.CARRY_MAX + util.get('carry_bonus', 0.0)

    @property
    def carry_weight(self): return sum(i.weight for i in self.inv)

    @property
    def carry_value(self): return sum(i.value for i in self.inv)

    @property
    def max_stamina(self):
        return self.BASE_MAX_STAMINA + self.get_utility().get('stamina_bonus', 0.0)

    def get_weapon(self):
        return next(w for w in WEAPONS if w['id'] == self.weapon_id)

    def get_utility(self):
        return next((u for u in UTILITIES if u['id'] == self.utility_id), UTILITIES[0])

    def can_attack(self): return self.atk_cooldown <= 0

    def attack(self, particles, swing_effects):
        w = self.get_weapon()
        self.atk_cooldown = w['speed']
        # Swing effect
        swing_effects.append(SwingEffect(self.px, self.py, self.angle,
                                         w['swing_arc'], w['range'], w['col']))
        # Spark particles
        for _ in range(8):
            a = self.angle + random.uniform(-0.5, 0.5)
            spd = random.uniform(80, 180)
            particles.append(Particle(
                self.px + math.cos(self.angle)*30,
                self.py + math.sin(self.angle)*30,
                math.cos(a)*spd, math.sin(a)*spd,
                w['col'], random.uniform(0.2,0.5), size=random.randint(2,4)
            ))
        return w

    def take_hit(self, dmg):
        if self.iframes > 0: return
        self.hp = max(0, self.hp - dmg)
        self.hurt_flash = 0.3
        self.iframes    = 0.6
        if self.hp <= 0:
            self.alive = False

    def update(self, dt, keys, mouse_world, mapgen, terminal_open=False):
        # Angle toward mouse — attack direction always bound to mouse position
        dx = mouse_world[0] - self.px
        dy = mouse_world[1] - self.py
        self.angle = math.atan2(dy, dx)

        # Movement — A/D disabled when terminal is open
        mx = my = 0
        if not terminal_open:
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:  mx -= 1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]: mx += 1
        if keys[pygame.K_w] or keys[pygame.K_UP]:    my -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:  my += 1
        if mx and my:
            mx *= 0.7071; my *= 0.7071

        # Utility bonuses
        util = self.get_utility()
        speed_bonus = util.get('speed_bonus', 0.0)

        # ── Encumbrance ──
        weight_frac = self.carry_weight / self.CARRY_MAX  # 0.0 – 1.0
        # Speed: from 1.0 (empty) down to ENCUMB_SPEED_MIN (full)
        encumb_speed  = 1.0 - weight_frac * (1.0 - self.ENCUMB_SPEED_MIN)
        # Regen: from 1.0 (empty) down to ENCUMB_REGEN_MIN (full)
        encumb_regen  = 1.0 - weight_frac * (1.0 - self.ENCUMB_REGEN_MIN)

        # Sprint mechanic
        want_sprint = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        moving = (mx != 0 or my != 0)
        attacking = self.atk_cooldown > 0
        max_stam = self.max_stamina

        if want_sprint and moving and self.stamina > 0 and not attacking and not self.stamina_depleted:
            self.is_sprinting = True
            self.stamina = max(0.0, self.stamina - self.STAMINA_DRAIN * dt)
            if self.stamina == 0.0:
                self.stamina_depleted = True
                self._stamina_cooldown = self.STAMINA_COOLDOWN_TIME
        else:
            self.is_sprinting = False
            if self.stamina_depleted:
                self._stamina_cooldown = max(0.0, self._stamina_cooldown - dt)
                if self._stamina_cooldown <= 0.0:
                    self.stamina_depleted = False
            elif not attacking:
                effective_regen = self.STAMINA_REGEN * encumb_regen
                self.stamina = min(max_stam, self.stamina + effective_regen * dt)

        sprint_mult = self.SPRINT_MULT if self.is_sprinting else 1.0
        spd = self.SPEED * encumb_speed * sprint_mult * (1.0 + speed_bonus)
        new_px = self.px + mx*spd*dt
        new_py = self.py + my*spd*dt

        hw = TILE * 0.32   # slightly smaller hitbox to reduce snag risk
        def blocked_x(px, py):
            for sy2 in [-hw*0.7, 0, hw*0.7]:
                tx2, ty2 = int((px + hw)//TILE), int((py + sy2)//TILE)
                if not mapgen.walkable(tx2, ty2): return True
                tx2, ty2 = int((px - hw)//TILE), int((py + sy2)//TILE)
                if not mapgen.walkable(tx2, ty2): return True
            return False
        def blocked_y(px, py):
            for sx2 in [-hw*0.7, 0, hw*0.7]:
                tx2, ty2 = int((px + sx2)//TILE), int((py + hw)//TILE)
                if not mapgen.walkable(tx2, ty2): return True
                tx2, ty2 = int((px + sx2)//TILE), int((py - hw)//TILE)
                if not mapgen.walkable(tx2, ty2): return True
            return False

        moved_x = not blocked_x(new_px, self.py)
        moved_y = not blocked_y(self.px, new_py)
        if moved_x: self.px = new_px
        if moved_y: self.py = new_py

        # ── Corner unstuck: if diagonal is blocked try each axis with a small nudge ──
        if not moved_x and not moved_y and mx != 0 and my != 0:
            # Try a tiny perpendicular slide to escape the corner
            nudge = hw * 0.5
            for ndx, ndy in [(nudge, 0), (-nudge, 0), (0, nudge), (0, -nudge)]:
                if not blocked_x(new_px, self.py + ndy):
                    self.px = new_px
                    self.py += ndy
                    break
                if not blocked_y(self.px + ndx, new_py):
                    self.py = new_py
                    self.px += ndx
                    break

        # ── Depenetration: push player out of any wall they ended up inside ──
        for _attempt in range(4):
            tx_c = int(self.px // TILE)
            ty_c = int(self.py // TILE)
            if mapgen.walkable(tx_c, ty_c):
                break  # we're in open space, done
            # Find nearest open tile and nudge toward its centre
            best_dist = 9999.0
            best_dx2, best_dy2 = 0.0, 0.0
            for dty in range(-2, 3):
                for dtx in range(-2, 3):
                    ntx, nty = tx_c + dtx, ty_c + dty
                    if mapgen.walkable(ntx, nty):
                        cx2 = ntx * TILE + TILE // 2
                        cy2 = nty * TILE + TILE // 2
                        d2 = math.hypot(cx2 - self.px, cy2 - self.py)
                        if d2 < best_dist:
                            best_dist = d2
                            best_dx2 = cx2 - self.px
                            best_dy2 = cy2 - self.py
            if best_dist < 9999.0 and best_dist > 0:
                self.px += best_dx2 / best_dist * 4.0
                self.py += best_dy2 / best_dist * 4.0

        # Realistic alternating-leg gait animation
        if mx or my:
            self.anim += spd * dt * 0.022   # faster leg stride cycle

        self.atk_cooldown = max(0, self.atk_cooldown - dt)
        self.hurt_flash   = max(0, self.hurt_flash - dt)
        self.iframes      = max(0, self.iframes - dt)

        # Hazard damage
        tx,ty = self.tile_pos
        if mapgen.get(tx,ty) == T_HAZARD:
            self.take_hit(12*dt)

    def draw(self, surf, cam_x, cam_y):
        sx = int(self.px - cam_x)
        sy = int(self.py - cam_y)
        w  = self.get_weapon()
        draw_player_sprite(surf, sx, sy, self.angle, w['col'],
                           self.atk_cooldown > w['speed']*0.7, self.anim)
        if self.hurt_flash > 0:
            alpha = int(180 * self.hurt_flash / 0.3)
            fl = pygame.Surface((36,36), pygame.SRCALPHA)
            pygame.draw.circle(fl, (255,80,80,alpha), (18,18), 18)
            surf.blit(fl, (sx-18, sy-18))

# ─────────────────────────────────────────────────────────────────
#  LIGHTING / FOG
# ─────────────────────────────────────────────────────────────────
class Lighting:
    def __init__(self):
        self._mask = pygame.Surface((SW, SH), pygame.SRCALPHA)
        self._cache = {}

    def _light_surf(self, r):
        if r not in self._cache:
            s = pygame.Surface((r*2+4, r*2+4), pygame.SRCALPHA)
            for i in range(r, 0, -4):
                a = int(240 * (1 - (i/r)**1.8))
                pygame.draw.circle(s, (0,0,0,a), (r+2,r+2), i)
            self._cache[r] = s
        return self._cache[r]

    def render(self, surf, px, py, cam_x, cam_y, radius=220, weather='STILL'):
        base_dark = 240 if weather == 'ECLIPSE' else 215 if weather in ('DAMP','DRIPPING') else 200
        self._mask.fill((0, 0, 0, base_dark))
        sx, sy = int(px-cam_x), int(py-cam_y)
        ls = self._light_surf(radius)
        self._mask.blit(ls, (sx-radius-2, sy-radius-2), special_flags=pygame.BLEND_RGBA_SUB)
        surf.blit(self._mask, (0,0))

# ─────────────────────────────────────────────────────────────────
#  MINIMAP
# ─────────────────────────────────────────────────────────────────
def draw_minimap(surf, mapgen, player, creatures, loot_drops):
    mm_x, mm_y = SW - 160, 10
    mm_w, mm_h = 150, 150
    scale_x = mm_w / mapgen.MAP_W
    scale_y = mm_h / mapgen.MAP_H
    bg = pygame.Surface((mm_w, mm_h), pygame.SRCALPHA)
    bg.fill((0,0,0,160))
    surf.blit(bg, (mm_x, mm_y))
    pygame.draw.rect(surf, DKGREEN, (mm_x, mm_y, mm_w, mm_h), 1)

    for ty in range(mapgen.MAP_H):
        for tx in range(mapgen.MAP_W):
            t = mapgen.grid[ty][tx]
            if t == T_WALL: continue
            col = {T_FLOOR:(50,60,50), T_SHIP:(50,200,80), T_LOOT:(200,180,50),
                   T_HAZARD:(160,50,10), T_DOOR:(80,80,100)}.get(t,(50,60,50))
            px2 = mm_x + int(tx*scale_x)
            py2 = mm_y + int(ty*scale_y)
            pygame.draw.rect(surf, col, (px2, py2, max(1,int(scale_x)), max(1,int(scale_y))))

    # Creatures
    for c in creatures:
        if c.alive:
            cx2 = mm_x + int((c.px//TILE)*scale_x)
            cy2 = mm_y + int((c.py//TILE)*scale_y)
            pygame.draw.circle(surf, RED, (cx2,cy2), 2)

    # Active loot
    for ld in loot_drops:
        if ld.active:
            lx2 = mm_x + int((ld.tx)*scale_x)
            ly2 = mm_y + int((ld.ty)*scale_y)
            pygame.draw.circle(surf, GOLD, (lx2,ly2), 2)

    # Player
    ppx = mm_x + int((player.px//TILE)*scale_x)
    ppy = mm_y + int((player.py//TILE)*scale_y)
    pygame.draw.circle(surf, (100,255,160), (ppx,ppy), 3)

# ─────────────────────────────────────────────────────────────────
#  HUD
# ─────────────────────────────────────────────────────────────────
def draw_hud(surf, player, moon, weather, quota_filled, quota_target, days_left, font_sm, font_md):
    W = sw = SW
    # HP bar
    bar_w = 200
    bar_h = 14
    hpf = player.hp / player.MAX_HP
    hp_col = GREEN if hpf > 0.5 else AMBER if hpf > 0.25 else RED
    pygame.draw.rect(surf, DKGRAY, (10, SH-30, bar_w, bar_h))
    pygame.draw.rect(surf, hp_col, (10, SH-30, int(bar_w*hpf), bar_h))
    pygame.draw.rect(surf, GRAY, (10, SH-30, bar_w, bar_h), 1)
    draw_text(surf, f"HP  {int(player.hp)}/{player.MAX_HP}", 14, SH-30, font_sm, WHITE)

    # Stamina bar — label rendered inside the bar (same style as HP bar)
    stam_frac = player.stamina / player.max_stamina
    if player.stamina_depleted:
        stam_col = (80, 80, 80)
        stam_label = "EXHAUSTED"
    elif player.is_sprinting:
        stam_col = (200, 255, 100)
        stam_label = "SPRINT"
    elif stam_frac < 0.3:
        stam_col = RED
        stam_label = "LOW STAM"
    else:
        stam_col = (80, 200, 255)
        stam_label = "STAMINA"
    stam_bar_h = 14
    pygame.draw.rect(surf, DKGRAY, (10, SH-48, bar_w, stam_bar_h))
    pygame.draw.rect(surf, stam_col, (10, SH-48, int(bar_w*stam_frac), stam_bar_h))
    pygame.draw.rect(surf, GRAY, (10, SH-48, bar_w, stam_bar_h), 1)
    draw_text(surf, stam_label, 14, SH-48, font_sm, WHITE)

    # Encumbrance indicator — speed penalty bar sits above the stamina/hp stack
    weight_frac = player.carry_weight / player.carry_capacity
    if weight_frac > 0.1:
        enc_col = RED if weight_frac > 0.8 else AMBER if weight_frac > 0.5 else (140, 180, 140)
        enc_bars = int(weight_frac * 5)
        penalty_pct = int((1.0 - (1.0 - weight_frac * (1.0 - player.ENCUMB_SPEED_MIN))) * 100)
        spd_label = f"-{penalty_pct}%SPD" if weight_frac > 0.4 else ""
        # Draw pip blocks left of label at the very top of the HUD stack
        for bi in range(5):
            bx2 = 10 + bi * 9
            by2 = SH - 108
            bc = enc_col if bi < enc_bars else (30,30,35)
            pygame.draw.rect(surf, bc, (bx2, by2, 7, 5))
        if spd_label:
            draw_text(surf, spd_label, 56, SH-110, font_sm, enc_col)

    # Weapon info
    w = player.get_weapon()
    cooldown_frac = player.atk_cooldown / w['speed'] if w['speed'] > 0 else 0
    cd_col = (120,120,140) if cooldown_frac > 0.1 else GREEN
    draw_text(surf, f"[ {w['name']} ]  DMG:{w['dmg']}  RNG:{w['range']}", 10, SH-66, font_sm, cd_col)
    if cooldown_frac > 0.05:
        cd_w = 100
        pygame.draw.rect(surf, (60,60,80), (10, SH-74, cd_w, 5))
        pygame.draw.rect(surf, cd_col, (10, SH-74, int(cd_w*(1-cooldown_frac)), 5))

    # Utility slot
    util = player.get_utility()
    util_col = CYAN if util['id'] != 'none' else GRAY
    draw_text(surf, f"⚙ {util['name']}", 10, SH-86, font_sm, util_col)

    # Inventory weight/value
    carry_bar_w = 150
    wfrac = player.carry_weight / player.carry_capacity
    w_col = GREEN if wfrac < 0.6 else AMBER if wfrac < 0.9 else RED
    pygame.draw.rect(surf, DKGRAY, (220, SH-30, carry_bar_w, bar_h))
    pygame.draw.rect(surf, w_col,  (220, SH-30, int(carry_bar_w*wfrac), bar_h))
    pygame.draw.rect(surf, GRAY,   (220, SH-30, carry_bar_w, bar_h), 1)
    draw_text(surf, f"CARRY {player.carry_weight:.1f}/{player.carry_capacity:.0f}", 224, SH-30, font_sm, WHITE)
    draw_text(surf, f"§{player.carry_value}", 395, SH-30, font_sm, GOLD)

    # Top bar — moon info
    bar = pygame.Surface((SW, 32), pygame.SRCALPHA)
    bar.fill((0,0,0,160))
    surf.blit(bar, (0,0))
    wc = WEATHER_INFO.get(weather, WEATHER_INFO['STILL'])
    draw_text(surf, f"{moon['icon']} {moon['name']}", 10, 8, font_sm, moon['color'])
    draw_text(surf, f"{wc['icon']} {weather}", 200, 8, font_sm, wc['col'])
    draw_text(surf, f"QUOTA: §{quota_filled}/§{quota_target}", 320, 8, font_sm,
              GREEN if quota_filled >= quota_target else AMBER)
    draw_text(surf, f"DAYS: {days_left}", 500, 8, font_sm,
              GREEN if days_left > 1 else AMBER if days_left == 1 else RED)
    draw_text(surf, f"§{player.credits} credits", 580, 8, font_sm, GOLD)
    # Controls hint
    draw_text(surf, "E:Pickup  LMB:Attack  SHIFT:Sprint  TAB:Inv  ESC:Pause", SW//2, SH-14, font_sm, (60,80,60), center=True)

# ─────────────────────────────────────────────────────────────────
#  SCREENS
# ─────────────────────────────────────────────────────────────────
def draw_title_screen(surf, font_title, font_md, font_sm, tick, save_summaries, selected_slot,
                      hovered_descend=False, delete_confirm_slot=None,
                      naming_slot=None, naming_text=""):
    """Title screen with save file selection, Descend button, and delete/restart option."""
    # ── Deep cave background ──
    surf.fill((3, 2, 5))

    # Far background gradient (deep void)
    for y in range(SH):
        frac = y / SH
        r = int(3 + 8 * frac)
        g = int(2 + 5 * frac)
        b = int(5 + 12 * frac)
        pygame.draw.line(surf, (r, g, b), (0, y), (SW, y))

    # ── Rock texture layer (mid-distance rock face) ──
    rng2 = random.Random(42)
    for _ in range(180):
        rx = rng2.randint(0, SW)
        ry = rng2.randint(80, SH - 80)
        rw = rng2.randint(20, 90)
        rh = rng2.randint(6, 18)
        rc = rng2.randint(10, 22)
        pygame.draw.ellipse(surf, (rc, rc-2, rc+3), (rx, ry, rw, rh))

    # ── Deep background stalactites (far — darker, shorter) ──
    rng_bg = random.Random(101)
    for i in range(0, SW + 60, 38):
        seed_x = i
        bg_h = 22 + int(math.sin(seed_x * 0.13) * 14) + rng_bg.randint(0, 18)
        bg_w = rng_bg.randint(6, 14)
        col_v = rng_bg.randint(14, 22)
        pygame.draw.polygon(surf, (col_v, col_v - 2, col_v + 4),
                            [(i, 0), (i + bg_w, 0), (i + bg_w // 2, bg_h)])

    # ── Deep background stalagmites (far — darker) ──
    rng_bgf = random.Random(202)
    for i in range(0, SW + 60, 44):
        seed_x = i
        bg_h = 18 + int(math.sin(seed_x * 0.17) * 10) + rng_bgf.randint(0, 14)
        bg_w = rng_bgf.randint(5, 13)
        col_v = rng_bgf.randint(12, 20)
        pygame.draw.polygon(surf, (col_v, col_v, col_v + 2),
                            [(i, SH), (i + bg_w, SH), (i + bg_w // 2, SH - bg_h)])

    # ── Foreground stalactites (ceiling, prominent, animated drip) ──
    rng_s = random.Random(7)
    stals = []
    for i in range(0, SW + 80, 52):
        h = 55 + int(math.sin(i * 0.11) * 32) + rng_s.randint(0, 40)
        w = rng_s.randint(14, 32)
        shade = rng_s.randint(28, 48)
        has_drip = rng_s.random() < 0.55
        stals.append((i, h, w, shade, has_drip))

    for (sx2, sh2, sw2, shade, has_drip) in stals:
        # Main spike
        pts = [(sx2, 0), (sx2 + sw2, 0), (sx2 + sw2 // 2, sh2)]
        pygame.draw.polygon(surf, (shade, shade - 4, shade + 6), pts)
        # Highlight edge
        pygame.draw.line(surf, (shade + 18, shade + 14, shade + 22),
                         (sx2 + sw2 // 2 - 2, 0), (sx2 + sw2 // 2 - 1, sh2 - 8), 1)
        # Secondary smaller spike beside it
        if sw2 > 18:
            pts2 = [(sx2 + sw2 - 4, 0), (sx2 + sw2 + 8, 0), (sx2 + sw2 + 2, sh2 - 22)]
            pygame.draw.polygon(surf, (shade - 6, shade - 8, shade), pts2)
        # Animated water drip
        if has_drip:
            drip_phase = (tick * 0.018 + sx2 * 0.07) % 1.0
            drip_y = int(sh2 + drip_phase * (SH // 2 - sh2 - 20))
            drip_a = int(200 - drip_phase * 180)
            if drip_a > 20:
                ds = pygame.Surface((6, 6), pygame.SRCALPHA)
                pygame.draw.circle(ds, (80, 160, 220, drip_a), (3, 3), 2)
                surf.blit(ds, (sx2 + sw2 // 2 - 3, drip_y))

    # ── Foreground stalagmites (floor, prominent) ──
    rng_m = random.Random(13)
    for i in range(0, SW + 80, 60):
        h = 40 + int(math.sin(i * 0.14) * 28) + rng_m.randint(0, 38)
        w = rng_m.randint(12, 28)
        shade = rng_m.randint(24, 44)
        pts = [(i, SH), (i + w, SH), (i + w // 2, SH - h)]
        pygame.draw.polygon(surf, (shade, shade - 2, shade + 4), pts)
        # Highlight
        pygame.draw.line(surf, (shade + 14, shade + 10, shade + 18),
                         (i + w // 2 + 1, SH - h + 6), (i + w // 2 + 1, SH - 8), 1)
        # Cluster: small spike next to it
        if w > 16:
            cw = rng_m.randint(5, 10)
            ch = int(h * 0.6) + rng_m.randint(-8, 8)
            pts2 = [(i + w + 2, SH), (i + w + 2 + cw, SH), (i + w + 2 + cw // 2, SH - ch)]
            pygame.draw.polygon(surf, (shade - 8, shade - 8, shade), pts2)

    # ── Bioluminescent crystal clusters (scattered, glowing) ──
    rng_c = random.Random(55)
    crystal_spots = [(rng_c.randint(40, SW - 40), rng_c.randint(60, SH - 80)) for _ in range(18)]
    crystal_cols = [(80, 220, 130), (60, 180, 255), (200, 80, 255), (255, 200, 50),
                    (60, 255, 200), (255, 100, 120)]
    for idx2, (cgx, cgy) in enumerate(crystal_spots):
        ccol = crystal_cols[idx2 % len(crystal_cols)]
        pulse = int(35 + 25 * abs(math.sin(tick * 0.025 + idx2 * 0.7)))
        # Glow halo
        ghalo = pygame.Surface((28, 28), pygame.SRCALPHA)
        pygame.draw.circle(ghalo, (*ccol, pulse), (14, 14), 13)
        surf.blit(ghalo, (cgx - 14, cgy - 14))
        # Crystal shard — triangle pointing up
        shard_h = rng_c.randint(6, 14)
        shard_w = rng_c.randint(4, 8)
        pygame.draw.polygon(surf, ccol,
                            [(cgx - shard_w, cgy + shard_h),
                             (cgx + shard_w, cgy + shard_h),
                             (cgx, cgy - shard_h)])
        # Bright tip
        pygame.draw.circle(surf, (255, 255, 255), (cgx, cgy - shard_h), 1)

    # ── Cave moss patches (top edge of ceiling rock) ──
    rng_moss = random.Random(88)
    for mx2 in range(0, SW, 28):
        mh2 = rng_moss.randint(2, 9)
        ma = int(50 + 30 * abs(math.sin(tick * 0.015 + mx2 * 0.04)))
        ms = pygame.Surface((24, mh2), pygame.SRCALPHA)
        ms.fill((20, rng_moss.randint(60, 110), 30, ma))
        surf.blit(ms, (mx2, 0))

    # ── Floating dust motes ──
    rng_d = random.Random(99)
    for di in range(22):
        dx2 = (rng_d.randint(0, SW) + int(tick * (0.2 + di * 0.03))) % SW
        dy2 = (rng_d.randint(40, SH - 60) + int(tick * (0.1 + di * 0.015))) % (SH - 100) + 40
        da = int(25 + 20 * abs(math.sin(tick * 0.02 + di)))
        dsurf = pygame.Surface((4, 4), pygame.SRCALPHA)
        pygame.draw.circle(dsurf, (180, 200, 255, da), (2, 2), 1)
        surf.blit(dsurf, (dx2, dy2))

    # ── Wet cave floor sheen (bottom strip) ──
    for fy in range(SH - 18, SH):
        fa = int(30 + 20 * ((fy - (SH - 18)) / 18))
        fs = pygame.Surface((SW, 1), pygame.SRCALPHA)
        fs.fill((40, 80, 120, fa))
        surf.blit(fs, (0, fy))

    # Title
    t = math.sin(tick*0.03)*6
    glow_surf = pygame.Surface((560,80), pygame.SRCALPHA)
    glow_surf.fill((0,40,0,40))
    surf.blit(glow_surf, (SW//2-280, 88+int(t)))
    draw_text(surf, "DEAD WEIGHT", SW//2, 100+int(t), font_title, GREEN, center=True, shadow=True)
    draw_text(surf, "CAVE EXTRACTION CO.", SW//2, 158, font_md, AMBER, center=True, shadow=True)
    pygame.draw.line(surf, DKGREEN, (SW//2-240, 192), (SW//2+240, 192), 1)

    # ── Save Slot Cards ──
    slot_w, slot_h = 320, 94
    total_slots_w = 3 * slot_w + 2 * 20
    slots_x = SW//2 - total_slots_w//2
    slots_y = 208

    for slot in range(3):
        sx = slots_x + slot*(slot_w+20)
        sy = slots_y
        is_sel = (slot == selected_slot)
        s = save_summaries[slot]
        is_del_confirm = (delete_confirm_slot == slot)

        if is_del_confirm:
            # Delete confirmation overlay on this card
            bg_col = (40, 8, 8)
        elif is_sel:
            bg_col = (14, 28, 14)
        else:
            bg_col = (8, 10, 16)

        card = pygame.Surface((slot_w, slot_h), pygame.SRCALPHA)
        card.fill((*bg_col, 215))
        surf.blit(card, (sx, sy))

        border_col = RED if is_del_confirm else (GREEN if is_sel else DKGRAY)
        bw = 2 if (is_sel or is_del_confirm) else 1
        pygame.draw.rect(surf, border_col, (sx, sy, slot_w, slot_h), bw)

        if is_sel and not is_del_confirm:
            glow = pygame.Surface((slot_w+8, slot_h+8), pygame.SRCALPHA)
            gp = int(20+14*math.sin(tick*0.1))
            pygame.draw.rect(glow, (*GREEN, gp), (0,0,slot_w+8,slot_h+8), 3)
            surf.blit(glow, (sx-4, sy-4))

        # Slot header
        header = pygame.Surface((slot_w, 20), pygame.SRCALPHA)
        header.fill((60,0,0,160) if is_del_confirm else ((0,60,0,160) if is_sel else (0,0,0,120)))
        surf.blit(header, (sx, sy))
        # Show custom name if set, otherwise "SAVE SLOT N"
        _sname = s.get('save_name', '') if s else ''
        _slabel = _sname if _sname else f"SAVE SLOT {slot+1}"
        draw_text(surf, _slabel, sx+8, sy+3, font_sm,
                  RED if is_del_confirm else (GREEN if is_sel else LTGRAY))

        if is_del_confirm:
            # Confirmation prompt
            draw_text(surf, "DELETE THIS SAVE?", sx+slot_w//2, sy+30, font_md, RED, center=True)
            draw_text(surf, "ENTER: Confirm delete", sx+slot_w//2, sy+52, font_sm, AMBER, center=True)
            draw_text(surf, "ESC: Cancel", sx+slot_w//2, sy+70, font_sm, GRAY, center=True)
        elif s:
            draw_text(surf, f"§{s.get('credits',0):,} credits", sx+8, sy+26, font_sm, GOLD)
            draw_text(surf, f"Day {s.get('days_left','?')}  Quota: §{s.get('quota_filled',0)}", sx+8, sy+44, font_sm, LTGRAY)
            ts = s.get('timestamp','')[:16]
            draw_text(surf, ts, sx+8, sy+62, font_sm, GRAY)
            weapon_str = s.get('owned_weapon','')[:8].upper()
            draw_text(surf, weapon_str, sx+slot_w-10-font_sm.size(weapon_str)[0], sy+26, font_sm, AMBER)
            # Hints on selected slot
            if is_sel:
                draw_text(surf, "[DEL] Delete", sx+8, sy+76, font_sm, (100,50,50))
                draw_text(surf, "[F2] Rename", sx+slot_w-10-font_sm.size("[F2] Rename")[0], sy+76, font_sm, (60,100,140))
        else:
            draw_text(surf, "— NEW GAME —", sx + slot_w//2, sy+48, font_md, GRAY, center=True)

    # Slot navigation hint
    draw_text(surf, "← → to select   [DEL] Delete   [F2] Rename   SPACE to begin",
              SW//2, slots_y + slot_h + 10, font_sm, GRAY, center=True)

    # ── DESCEND Button ──
    btn_w, btn_h = 280, 52
    btn_x = SW//2 - btn_w//2
    btn_y = slots_y + slot_h + 36
    desc_col = (50, 255, 80) if hovered_descend else GREEN
    btn_bg = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
    btn_bg.fill((10, 40, 16, 200))
    surf.blit(btn_bg, (btn_x, btn_y))
    pygame.draw.rect(surf, (*desc_col, 200), (btn_x, btn_y, btn_w, btn_h), 3)
    draw_text(surf, "▼  DESCEND  ▼", SW//2, btn_y + 14, font_md, desc_col, center=True, shadow=True)

    # Controls hint — raised so it clears the foreground stalagmites
    draw_text(surf, "WASD:Move  Mouse:Aim  LMB:Attack  E:Pickup  SHIFT:Sprint  TAB:Inventory",
              SW//2, SH - 68, font_sm, (160, 180, 160), center=True)

    # ── Naming modal overlay ──
    if naming_slot is not None:
        # Dark vignette
        veil = pygame.Surface((SW, SH), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 160))
        surf.blit(veil, (0, 0))
        # Modal box
        mx2, my2, mw, mh = SW//2 - 260, SH//2 - 62, 520, 124
        modal = pygame.Surface((mw, mh), pygame.SRCALPHA)
        modal.fill((8, 14, 22, 240))
        surf.blit(modal, (mx2, my2))
        pygame.draw.rect(surf, (60, 140, 200), (mx2, my2, mw, mh), 2)
        # Title
        draw_text(surf, f"NAME SAVE SLOT {naming_slot+1}", SW//2, my2 + 10, font_md, (120, 200, 255), center=True)
        pygame.draw.line(surf, (40, 80, 120), (mx2+16, my2+30), (mx2+mw-16, my2+30), 1)
        # Text input box
        ibox_x, ibox_y, ibox_w, ibox_h = mx2+20, my2+40, mw-40, 32
        pygame.draw.rect(surf, (4, 8, 16), (ibox_x, ibox_y, ibox_w, ibox_h))
        pygame.draw.rect(surf, (80, 160, 220), (ibox_x, ibox_y, ibox_w, ibox_h), 2)
        # Cursor blink
        cursor_vis = (pygame.time.get_ticks() // 500) % 2 == 0
        display_text = naming_text + ("|" if cursor_vis else " ")
        draw_text(surf, display_text or "|", ibox_x + 8, ibox_y + 7, font_md, WHITE)
        # Placeholder
        if not naming_text:
            draw_text(surf, "Enter a name…", ibox_x + 8, ibox_y + 7, font_md, (60, 80, 100))
        # Sub-hints
        draw_text(surf, "ENTER: Confirm   ESC: Cancel   (max 24 chars)",
                  SW//2, my2 + 84, font_sm, (80, 120, 160), center=True)
        # Char count
        cc_str = f"{len(naming_text)}/24"
        draw_text(surf, cc_str, mx2+mw-20-font_sm.size(cc_str)[0], my2+84, font_sm, (60,90,120))

    return pygame.Rect(btn_x, btn_y, btn_w, btn_h)


def draw_main_menu(surf, font_title, font_md, font_sm, tick):
    """Legacy alias kept for safety — routes to title screen."""
    draw_title_screen(surf, font_title, font_md, font_sm, tick, [None, None, None], 0)


# ─────────────────────────────────────────────────────────────────
#  SURFACE SCENE
# ─────────────────────────────────────────────────────────────────
ELEVATOR_X = SW // 2 + 200   # elevator shaft x position on surface


def draw_elevator_anim(surf, font_title, font_md, font_sm, progress, going_down, tick):
    """Elevator shaft descent/ascent animation."""
    # Direction-dependent: going_down means cave bg appears; going_up means sky appears
    if going_down:
        bg_top = (80, 140, 200)
        bg_bot = (12, 8, 6)
    else:
        bg_top = (12, 8, 6)
        bg_bot = (80, 140, 200)
    for y in range(SH):
        frac = y / SH
        r = int(bg_top[0] + (bg_bot[0] - bg_top[0]) * frac)
        g = int(bg_top[1] + (bg_bot[1] - bg_top[1]) * frac)
        b = int(bg_top[2] + (bg_bot[2] - bg_top[2]) * frac)
        pygame.draw.line(surf, (r, g, b), (0, y), (SW, y))

    shaft_w = 200
    sx0 = SW // 2 - shaft_w // 2
    sx1 = SW // 2 + shaft_w // 2
    pygame.draw.rect(surf, (8, 6, 4), (sx0, 0, shaft_w, SH))

    # Scrolling rock layers
    scroll_speed = 4 if going_down else -4
    for i in range(24):
        ry = (i * 36 + int(tick * scroll_speed)) % SH
        pygame.draw.line(surf, (55, 45, 32), (sx0 - 16 + (i%3)*5, ry), (sx0, ry + 8), 3)
        pygame.draw.line(surf, (55, 45, 32), (sx1, ry + 4), (sx1 + 16 - (i%3)*4, ry + 12), 3)

    # Shaft walls
    pygame.draw.line(surf, DKGRAY, (sx0, 0), (sx0, SH), 3)
    pygame.draw.line(surf, DKGRAY, (sx1, 0), (sx1, SH), 3)

    # Cabin — midpoint, cabin travels down or up
    if going_down:
        cabin_y = int(SH * progress * 0.8) + 40
    else:
        cabin_y = int(SH * (1 - progress) * 0.8) + 40
    cabin_y = clamp(cabin_y, 40, SH - 60)

    # Cable
    pygame.draw.line(surf, (100, 80, 40), (SW//2, 0), (SW//2, cabin_y - 4), 3)
    # Cabin box
    pygame.draw.rect(surf, (90, 85, 80), (SW//2 - 30, cabin_y, 60, 50))
    pygame.draw.rect(surf, AMBER, (SW//2 - 30, cabin_y, 60, 50), 2)
    # Player silhouette inside cabin
    pygame.draw.circle(surf, (220, 180, 140), (SW//2, cabin_y + 18), 8)
    pygame.draw.rect(surf, (60, 100, 160), (SW//2 - 8, cabin_y + 24, 16, 20))

    direction_text = "DESCENDING" if going_down else "ASCENDING"
    draw_text(surf, direction_text, SW//2, SH//2 - 80, font_title, AMBER, center=True, shadow=True)
    draw_text(surf, "Please hold...", SW//2, SH//2 - 30, font_sm, LTGRAY, center=True)
    # Progress bar
    bar_w = 300; bar_h = 10
    bx = SW//2 - bar_w//2; by = SH//2 + 20
    pygame.draw.rect(surf, DKGRAY, (bx, by, bar_w, bar_h))
    pygame.draw.rect(surf, AMBER, (bx, by, int(bar_w * progress), bar_h))
    pygame.draw.rect(surf, GRAY, (bx, by, bar_w, bar_h), 1)


def draw_ship_hub(surf, font_title, font_md, font_sm, moons, moon_weather,
                  selected_idx, player_credits, quota_filled, quota_target, days_left,
                  tick, unlocked_caves=None):
    if unlocked_caves is None:
        unlocked_caves = {m['id'] for m in moons if m['cost'] == 0}
    surf.fill((6,6,14))
    # Grid lines
    for x in range(0,SW,80): pygame.draw.line(surf,(10,14,22),(x,0),(x,SH))
    for y in range(0,SH,80): pygame.draw.line(surf,(10,14,22),(0,y),(SW,y))

    draw_text(surf, "▸ CAVE TERMINAL", 20, 14, font_title, CYAN, shadow=True)
    draw_text(surf, "SELECT DESTINATION CAVE", 20, 50, font_sm, DKGREEN)

    # Prominent SHOP button (top-right) — contained in a fixed box
    shop_btn_x = SW - 205
    shop_btn_y = 10
    shop_btn_w = 190
    shop_btn_h = 44
    btn_pulse = int(20 + 14*math.sin(tick*0.07))
    shop_bg = pygame.Surface((shop_btn_w, shop_btn_h), pygame.SRCALPHA)
    shop_bg.fill((30, 20, 50, 200))
    surf.blit(shop_bg, (shop_btn_x, shop_btn_y))
    pygame.draw.rect(surf, (*AMBER, btn_pulse+200), (shop_btn_x, shop_btn_y, shop_btn_w, shop_btn_h), 2)
    draw_text(surf, "EQUIPMENT DEPOT", shop_btn_x + 10, shop_btn_y + 6, font_sm, AMBER)
    draw_text(surf, "[ T ] to open", shop_btn_x + 10, shop_btn_y + 24, font_sm, GOLD)

    # Stats strip — fixed height bar at bottom, all text fits within SW
    strip = pygame.Surface((SW, 30), pygame.SRCALPHA)
    strip.fill((0,0,0,160))
    surf.blit(strip, (0, SH-34))
    draw_text(surf, f"§{player_credits} CR", 12, SH-26, font_sm, GOLD)
    draw_text(surf, f"QUOTA §{quota_filled}/§{quota_target}", 140, SH-26, font_sm,
              GREEN if quota_filled >= quota_target else RED)
    draw_text(surf, f"DAYS {days_left}", 380, SH-26, font_sm,
              GREEN if days_left > 1 else RED)
    # Navigation hint — fits in remaining space (right-aligned)
    nav_hint = "←→↑↓:Navigate  SPC:Launch  T:Shop"
    hint_surf = font_sm.render(nav_hint, True, GRAY)
    surf.blit(hint_surf, (SW - hint_surf.get_width() - 10, SH-26))

    # Moon cards — two columns, each card self-contained width
    card_w, card_h = 355, 96
    cols = 2
    start_x, start_y = 22, 74
    for i, moon in enumerate(moons):
        col = i % cols
        row = i // cols
        cx = start_x + col*(card_w+16)
        cy = start_y + row*(card_h+10)

        # Guard: don't draw if cy would go into the stats bar
        if cy + card_h > SH - 38:
            continue

        weather_key = moon_weather.get(moon['id'], 'STILL')
        wc = WEATHER_INFO.get(weather_key, WEATHER_INFO['STILL'])
        is_unlocked = moon['id'] in unlocked_caves
        selected = (i == selected_idx)

        card_alpha = 200 if selected else 140
        bg_col = (15,28,15) if selected else (10,14,18)
        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        card.fill((*bg_col, card_alpha))
        surf.blit(card, (cx, cy))

        border_col = moon['color'] if selected else (DKGREEN if is_unlocked else DKRED)
        pygame.draw.rect(surf, border_col, (cx, cy, card_w, card_h), 2 if selected else 1)

        if selected:
            glow = pygame.Surface((card_w+8, card_h+8), pygame.SRCALPHA)
            pulse = int(30 + 20*math.sin(tick*0.08))
            pygame.draw.rect(glow, (*moon['color'], pulse), (0,0,card_w+8,card_h+8), 3)
            surf.blit(glow, (cx-4, cy-4))

        if not is_unlocked:
            # LOCKED: only show name + locked message, hide description
            draw_text(surf, f"{moon['icon']}  {moon['name']}", cx+10, cy+10, font_md, GRAY, shadow=False)
            lock_msg = f"LOCKED  —  NEED §{moon['cost']} to unlock"
            draw_text(surf, lock_msg, cx+card_w//2, cy+card_h//2, font_sm, RED, center=True)
            # Dark overlay
            ov = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
            ov.fill((0,0,0,80))
            surf.blit(ov, (cx,cy))
        else:
            # UNLOCKED: show full info
            name_col = moon['color']
            draw_text(surf, f"{moon['icon']}  {moon['name']}", cx+10, cy+8, font_md, name_col, shadow=True)
            risk_cols = {'easy':GREEN,'medium':AMBER,'hard':ORANGE,'death':RED}
            rc = risk_cols.get(moon['risk'], WHITE)
            draw_text(surf, f"[{moon['risk'].upper()}]", cx+10, cy+32, font_sm, rc)
            cost_str = "FREE" if moon['cost'] == 0 else f"§{moon['cost']}"
            draw_text(surf, cost_str, cx+110, cy+32, font_sm, GREEN)
            draw_text(surf, f"{wc['icon']} {weather_key}", cx+188, cy+32, font_sm, wc['col'])
            vmin, vmax = moon['val_range']
            loot_str = f"§{vmin}–§{vmax}"
            draw_text(surf, loot_str, cx+10, cy+52, font_sm, GOLD)
            danger_filled = moon['danger']
            dbar = '■'*danger_filled + '□'*(10-danger_filled)
            draw_text(surf, dbar[:10], cx+130, cy+52, font_sm,
                      RED if danger_filled >= 8 else AMBER if danger_filled >= 5 else GREEN)
            # Description — clipped to card width to prevent overflow
            desc = moon['desc']
            max_chars = 44
            if len(desc) > max_chars: desc = desc[:max_chars-1] + '…'
            draw_text(surf, desc, cx+10, cy+72, font_sm, (80,80,100))

def draw_shop(surf, font_title, font_md, font_sm, weapons, owned_weapon_id,
              player_credits, selected_idx, tick,
              shop_tab=0, owned_utility_id='none', utility_selected_idx=0,
              owned_weapons=None):
    """
    shop_tab: 0 = Weapons, 1 = Utilities
    """
    surf.fill((8,5,14))
    for x in range(0,SW,60): pygame.draw.line(surf,(14,10,20),(x,0),(x,SH))

    draw_text(surf, "EQUIPMENT DEPOT", SW//2, 10, font_title, AMBER, center=True, shadow=True)
    draw_text(surf, f"§{player_credits} CREDITS AVAILABLE", SW//2, 52, font_sm, GOLD, center=True)

    # Tab buttons
    tab_y = 70
    for ti, tab_name in enumerate(["WEAPONS", "UTILITIES"]):
        tab_x = SW//2 - 120 + ti * 130
        tab_col = AMBER if ti == shop_tab else GRAY
        bg_a = 180 if ti == shop_tab else 80
        tb = pygame.Surface((120, 26), pygame.SRCALPHA)
        tb.fill((40, 30, 10, bg_a) if ti == shop_tab else (20, 20, 30, bg_a))
        surf.blit(tb, (tab_x, tab_y))
        pygame.draw.rect(surf, tab_col, (tab_x, tab_y, 120, 26), 2 if ti == shop_tab else 1)
        draw_text(surf, tab_name, tab_x + 60, tab_y + 6, font_sm, tab_col, center=True)

    # Bottom hint
    hint_bg = pygame.Surface((SW, 26), pygame.SRCALPHA)
    hint_bg.fill((0,0,0,160))
    surf.blit(hint_bg, (0, SH-26))
    if shop_tab == 0:
        draw_text(surf, "←→ Navigate   E: Buy/Equip   TAB: Switch Tab / Close Shop   ESC: Back", SW//2, SH-20, font_sm, GRAY, center=True)
    else:
        draw_text(surf, "←→ Navigate   E: Buy/Equip   TAB: Switch Tab / Close Shop   ESC: Back", SW//2, SH-20, font_sm, GRAY, center=True)

    if shop_tab == 0:
        # ── WEAPONS TAB ──
        per_row = 4
        card_w = (SW - 40) // per_row - 8
        card_h = 104
        total_rows = math.ceil(len(weapons) / per_row)
        max_visible_rows = 3
        sel_row = selected_idx // per_row
        row_offset = clamp(sel_row - 1, 0, max(0, total_rows - max_visible_rows))

        start_x = 20
        start_y = 104

        for i, wp in enumerate(weapons):
            row = i // per_row
            if row < row_offset or row >= row_offset + max_visible_rows:
                continue
            col_pos = i % per_row
            draw_row = row - row_offset
            cx = start_x + col_pos*(card_w+8)
            cy = start_y + draw_row*(card_h+8)

            owned    = (wp['id'] == owned_weapon_id)
            purchased = (owned_weapons is not None and wp['id'] in owned_weapons and not owned)
            can_buy  = player_credits >= wp['cost'] and not owned
            selected = (i == selected_idx)

            # Tier colouring
            tier = 0
            if wp['cost'] >= 200000: tier = 4
            elif wp['cost'] >= 800: tier = 3
            elif wp['cost'] >= 400: tier = 2
            elif wp['cost'] >= 100: tier = 1

            tier_accent = [(80,80,80),(100,180,120),(80,180,255),(255,140,20),(200,0,255)][min(tier,4)]

            bg_col = (10,30,12) if owned else ((6,18,30) if purchased else ((20,16,28) if selected else (8,8,14)))
            card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
            card.fill((*bg_col, 220))
            surf.blit(card, (cx,cy))

            border_col = GREEN if owned else (CYAN if purchased else (wp['col'] if selected else tier_accent))
            border_w = 3 if owned else (2 if selected else 1)
            pygame.draw.rect(surf, border_col, (cx, cy, card_w, card_h), border_w)

            if owned:
                badge = pygame.Surface((card_w, 14), pygame.SRCALPHA)
                badge.fill((10,120,30,200))
                surf.blit(badge, (cx, cy))
                draw_text(surf, "EQUIPPED", cx + card_w//2, cy+2, font_sm, GREEN, center=True)
            elif purchased:
                pbadge = pygame.Surface((card_w, 14), pygame.SRCALPHA)
                pbadge.fill((10,40,70,200))
                surf.blit(pbadge, (cx, cy))
                draw_text(surf, "OWNED  —  E: Equip", cx + card_w//2, cy+2, font_sm, CYAN, center=True)

            if selected and not owned:
                glow = pygame.Surface((card_w+8, card_h+8), pygame.SRCALPHA)
                gp = int(25+18*math.sin(tick*0.12))
                pygame.draw.rect(glow, (*wp['col'], gp), (0,0,card_w+8,card_h+8), 3)
                surf.blit(glow, (cx-4, cy-4))

            y0 = cy + (16 if (owned or purchased) else 4)
            draw_text(surf, wp['name'], cx+6, y0, font_md, wp['col'], shadow=True)

            if wp['cost'] == 0:
                price_str = "FREE"; price_col = GREEN
            else:
                price_str = f"§{wp['cost']}"
                price_col = GREEN if can_buy else (AMBER if player_credits >= wp['cost']//2 else RED)
            # Truncate name if needed to prevent overflow
            name_surface = font_md.render(wp['name'], True, wp['col'])
            if name_surface.get_width() > card_w - 60:
                short = wp['name'][:10] + '..'
                draw_text(surf, short, cx+6, y0, font_md, wp['col'], shadow=True)
            else:
                draw_text(surf, wp['name'], cx+6, y0, font_md, wp['col'], shadow=True)
            draw_text(surf, price_str, cx + card_w - 8 - font_sm.size(price_str)[0], y0+2, font_sm, price_col)

            y1 = y0 + 20
            draw_text(surf, f"DMG {wp['dmg']:3}", cx+6,          y1, font_sm, (220,80,80))
            draw_text(surf, f"RNG {wp['range']:3}", cx+card_w//2, y1, font_sm, CYAN)
            y2 = y1 + 16
            draw_text(surf, f"SPD {1/wp['speed']:.1f}", cx+6,    y2, font_sm, GREEN)
            draw_text(surf, f"KB  {wp['knockback']:3}", cx+card_w//2, y2, font_sm, AMBER)

            tier_bar_y = cy + card_h - 14
            bar_total_w = card_w - 12
            tier_filled_w = int(bar_total_w * (tier + 1) / 5)
            pygame.draw.rect(surf, (30,25,35), (cx+6, tier_bar_y, bar_total_w, 6))
            pygame.draw.rect(surf, tier_accent, (cx+6, tier_bar_y, tier_filled_w, 6))

        # Scroll dots
        if total_rows > max_visible_rows:
            for r in range(total_rows):
                dot_col = AMBER if r == sel_row else (40,35,50)
                pygame.draw.circle(surf, dot_col, (SW//2 - total_rows*7 + r*14, SH-38), 4)

    else:
        # ── UTILITIES TAB — grid layout (wraps to multiple rows) ──
        card_w = 280; card_h = 110
        cols_per_row = 4
        pad_x = 16
        total_grid_w = cols_per_row * card_w + (cols_per_row - 1) * pad_x
        start_x = SW//2 - total_grid_w // 2
        start_y = 110
        display_count = 0
        for i, ut in enumerate(UTILITIES):
            if ut['id'] == 'none': continue   # skip "none" entry in display
            display_i = display_count
            display_count += 1
            col_pos = display_i % cols_per_row
            row_pos = display_i // cols_per_row
            cx = start_x + col_pos * (card_w + pad_x)
            cy = start_y + row_pos * (card_h + 14)
            owned_ut = (ut['id'] == owned_utility_id)
            selected_ut = (i == utility_selected_idx)

            bg_col = (10,28,28) if owned_ut else ((16,20,28) if selected_ut else (8,8,14))
            card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
            card.fill((*bg_col, 220))
            surf.blit(card, (cx, cy))

            border_col = CYAN if owned_ut else (AMBER if selected_ut else GRAY)
            pygame.draw.rect(surf, border_col, (cx, cy, card_w, card_h), 2 if (owned_ut or selected_ut) else 1)

            if owned_ut:
                badge = pygame.Surface((card_w, 14), pygame.SRCALPHA)
                badge.fill((10,80,80,200))
                surf.blit(badge, (cx, cy))
                draw_text(surf, "EQUIPPED", cx + card_w//2, cy+2, font_sm, CYAN, center=True)

            y0 = cy + (18 if owned_ut else 6)
            draw_text(surf, ut['name'], cx + 10, y0, font_md, CYAN if owned_ut else WHITE)
            can_buy_ut = player_credits >= ut['cost'] or ut['cost'] == 0
            price_col = GREEN if can_buy_ut else RED
            price_str = f"§{ut['cost']}" if ut['cost'] > 0 else "FREE"
            draw_text(surf, price_str, cx + card_w - 10 - font_sm.size(price_str)[0], y0+2, font_sm, price_col)

            # Description — word-wrapped to card width
            desc_words = ut['desc'].split()
            line = ''; desc_y = y0 + 24
            for word in desc_words:
                test = (line + ' ' + word).strip()
                if font_sm.size(test)[0] > card_w - 20:
                    draw_text(surf, line, cx + 10, desc_y, font_sm, LTGRAY)
                    desc_y += 16; line = word
                else:
                    line = test
            if line:
                draw_text(surf, line, cx + 10, desc_y, font_sm, LTGRAY)

            # Stat pills
            stat_y = cy + card_h - 22
            if ut['light_bonus']:
                draw_text(surf, f"Light +{ut['light_bonus']}", cx+10, stat_y, font_sm, GOLD)
            if ut['speed_bonus']:
                draw_text(surf, f"Speed +{int(ut['speed_bonus']*100)}%", cx + card_w//2, stat_y, font_sm, GREEN)




def draw_game_over(surf, font_title, font_md, font_sm, credits, tick):
    surf.fill((5,0,0))
    for y in range(0,SH,6):
        pygame.draw.line(surf,(16,0,0),(0,y),(SW,y))
    t = math.sin(tick*0.04)*5
    draw_text(surf, "CONSUMED BY THE DARK", SW//2, 180+int(t), font_title, RED, center=True, shadow=True)
    draw_text(surf, "The cave kept your bones. And your ore.", SW//2, 260, font_md, (160,80,80), center=True)
    draw_text(surf, f"Credits retained: §{credits}", SW//2, 310, font_md, GOLD, center=True)
    draw_text(surf, "PRESS SPACE TO CONTINUE", SW//2, SH//2+60, font_sm, RED, center=True)

def draw_win_run(surf, font_title, font_md, font_sm, value, total_credits, tick):
    surf.fill((0,8,4))
    t = math.sin(tick*0.04)*4
    draw_text(surf, "SURFACE REACHED", SW//2, 160+int(t), font_title, GREEN, center=True, shadow=True)
    draw_text(surf, f"Ore value extracted: §{value}", SW//2, 240, font_md, GOLD, center=True)
    draw_text(surf, f"Total credits: §{total_credits}", SW//2, 280, font_md, GOLD, center=True)
    draw_text(surf, "PRESS SPACE TO CONTINUE", SW//2, SH//2+60, font_sm, GREEN, center=True)

def draw_inventory_overlay(surf, font_md, font_sm, player):
    ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
    ov.fill((0,0,0,200))
    surf.blit(ov, (0,0))

    panel_w, panel_h = 500, 400
    px = SW//2 - panel_w//2
    py = SH//2 - panel_h//2
    panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    panel.fill((10,14,18,240))
    surf.blit(panel, (px,py))
    pygame.draw.rect(surf, DKGREEN, (px,py,panel_w,panel_h), 2)

    draw_text(surf, "▸ CARGO MANIFEST", px+20, py+14, font_md, CYAN)
    draw_text(surf, f"Weight: {player.carry_weight:.1f}/{player.carry_capacity:.0f}   Value: §{player.carry_value}", px+20, py+44, font_sm, WHITE)
    pygame.draw.line(surf, DKGREEN, (px+10, py+64), (px+panel_w-10, py+64), 1)

    if not player.inv:
        draw_text(surf, "Cargo hold empty.", px+20, py+90, font_sm, GRAY)
    else:
        for i, item in enumerate(player.inv):
            iy = py + 80 + i*34
            # Colour bar
            pygame.draw.rect(surf, item.col, (px+14, iy, 4, 26))
            draw_text(surf, item.name, px+26, iy+4, font_md, WHITE)
            draw_text(surf, f"§{item.value}  {item.weight}kg", px+26, iy+22, font_sm, GOLD)
            draw_text(surf, f"[Drop: press {i+1}]", px+260, iy+10, font_sm, GRAY)

    draw_text(surf, "TAB / ESC: Close   1-9: Drop item", px+panel_w//2, py+panel_h-20, font_sm, GRAY, center=True)

def draw_navigation_terminal(surf, font_title, font_md, font_sm, moons, moon_weather,
                              player_credits, selected_idx, tick,
                              unlocked_caves=None,
                              shop_open=False,
                              shop_tab=0, shop_weapon_idx=0, owned_weapon='shovel',
                              owned_utility='none', shop_utility_idx=1,
                              quota_filled=0, quota_target=600, days_left=3,
                              owned_weapons=None):
    """Navigation Terminal — full-screen cave list, with toggleable full-screen shop overlay."""
    if unlocked_caves is None:
        unlocked_caves = {m['id'] for m in moons if m['cost'] == 0}

    # ── Full-screen background ──
    surf.fill((3, 4, 8))
    for x in range(0, SW, 80): pygame.draw.line(surf, (7,9,14), (x,0),(x,SH))
    for y in range(0, SH, 80): pygame.draw.line(surf, (7,9,14), (0,y),(SW,y))

    # ── Header ──
    hdr = pygame.Surface((SW, 38), pygame.SRCALPHA)
    hdr.fill((0,0,0,210))
    surf.blit(hdr, (0,0))
    draw_text(surf, "▸ NAVIGATION TERMINAL", 14, 9, font_md, CYAN, shadow=True)
    q_col = GREEN if quota_filled >= quota_target else AMBER
    draw_text(surf, f"QUOTA  §{quota_filled:,} / §{quota_target:,}", SW//2, 9, font_sm, q_col, center=True)
    draw_text(surf, f"§{player_credits:,}", SW-340, 9, font_sm, GOLD)
    day_col = GREEN if days_left > 1 else RED
    draw_text(surf, f"DAYS: {days_left}", SW-200, 9, font_sm, day_col)

    # ── TAB hint box (bottom-right) ──
    btn_pulse = int(20 + 14*math.sin(tick*0.07))
    tab_btn_w, tab_btn_h = 220, 48
    tab_btn_x = SW - tab_btn_w - 12
    tab_btn_y = SH - tab_btn_h - 40
    tab_btn_bg = pygame.Surface((tab_btn_w, tab_btn_h), pygame.SRCALPHA)
    tab_btn_bg.fill((30, 20, 50, 220))
    surf.blit(tab_btn_bg, (tab_btn_x, tab_btn_y))
    pygame.draw.rect(surf, (*AMBER, btn_pulse+200), (tab_btn_x, tab_btn_y, tab_btn_w, tab_btn_h), 2)
    draw_text(surf, "⛏ EQUIPMENT DEPOT", tab_btn_x + tab_btn_w//2, tab_btn_y + 7, font_md, AMBER, center=True)
    draw_text(surf, "[ TAB ] to open shop", tab_btn_x + tab_btn_w//2, tab_btn_y + 28, font_sm, GOLD, center=True)

    # ── Cave list — always full width ──
    cave_panel_w = SW - 4

    # Two-column cave grid
    card_w = (cave_panel_w - 20) // 2 - 4
    card_h = 78
    start_x = 8
    start_y = 46

    for i, moon in enumerate(moons):
        col_idx = i % 2
        row_idx = i // 2
        cx = start_x + col_idx * (card_w + 8)
        cy = start_y + row_idx * (card_h + 6)
        if cy + card_h > SH - 36: break

        weather_key = moon_weather.get(moon['id'], 'STILL')
        wc = WEATHER_INFO.get(weather_key, WEATHER_INFO['STILL'])
        is_unlocked = moon['id'] in unlocked_caves
        selected = (i == selected_idx)

        bg = (12,22,12) if selected else (6,8,12)
        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        card.fill((*bg, 215 if selected else 165))
        surf.blit(card, (cx, cy))

        bc = moon['color'] if selected else (DKGREEN if is_unlocked else (48,16,16))
        pygame.draw.rect(surf, bc, (cx, cy, card_w, card_h), 2 if selected else 1)
        if selected:
            gp = int(18+12*math.sin(tick*0.09))
            glow = pygame.Surface((card_w+6, card_h+6), pygame.SRCALPHA)
            pygame.draw.rect(glow, (*moon['color'], gp), (0,0,card_w+6,card_h+6), 3)
            surf.blit(glow, (cx-3, cy-3))

        if not is_unlocked:
            draw_text(surf, f"{moon['icon']} {moon['name']}", cx+8, cy+6, font_sm, GRAY)
            lock_str = f"LOCKED  §{moon['cost']:,}"
            draw_text(surf, lock_str, cx+card_w//2, cy+card_h//2+4, font_sm, RED, center=True)
            ov2 = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
            ov2.fill((0,0,0,70))
            surf.blit(ov2, (cx, cy))
        else:
            risk_cols = {'easy':GREEN,'medium':AMBER,'hard':ORANGE,'death':RED}
            rc = risk_cols.get(moon['risk'], WHITE)
            # Row 1: icon + name + risk tag
            name_str = f"{moon['icon']} {moon['name']}"
            draw_text(surf, name_str, cx+8, cy+6, font_md, moon['color'], shadow=True)
            draw_text(surf, f"[{moon['risk'].upper()}]", cx+card_w-60, cy+8, font_sm, rc)
            # Row 2: weather + value range
            draw_text(surf, f"{wc['icon']}{weather_key[:5]}", cx+8, cy+28, font_sm, wc['col'])
            vmin,vmax = moon['val_range']
            draw_text(surf, f"§{vmin}-{vmax}", cx+80, cy+28, font_sm, GOLD)
            # Row 3: short description
            draw_text(surf, moon['desc'], cx+8, cy+48, font_sm, (72,78,96))

    # Bottom hint
    hint_bg = pygame.Surface((cave_panel_w, 28), pygame.SRCALPHA)
    hint_bg.fill((0,0,0,170))
    surf.blit(hint_bg, (0, SH-32))
    draw_text(surf, "↑↓←→:Navigate  SPACE:Descend / Unlock  TAB:Open Shop  ESC:Title",
              cave_panel_w//2, SH-24, font_sm, GRAY, center=True)

    # ── Full-screen shop overlay (when open) ──
    if shop_open:
        draw_shop(surf, font_title, font_md, font_sm,
                  WEAPONS, owned_weapon, player_credits,
                  shop_weapon_idx, tick,
                  shop_tab=shop_tab,
                  owned_utility_id=owned_utility,
                  utility_selected_idx=shop_utility_idx,
                  owned_weapons=owned_weapons if owned_weapons is not None else {owned_weapon})


def draw_moon_select_overlay(surf, font_title, font_md, font_sm, moons, moon_weather,
                              player_credits, selected_idx, tick, from_surface=True,
                              unlocked_caves=None):
    """Legacy wrapper — routes to new integrated terminal."""
    draw_navigation_terminal(surf, font_title, font_md, font_sm, moons, moon_weather,
                             player_credits, selected_idx, tick,
                             unlocked_caves=unlocked_caves)

def draw_threat_hud(surf, threat_level, loudness, threshold, font_sm):
    """Threat Level indicator — driven by enemy proximity + noise."""
    tx = SW - 165
    ty = SH - 235
    panel_w = 155
    panel_h = 78
    panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    panel.fill((0,0,0,170))
    surf.blit(panel, (tx, ty))

    t_col = RED if threat_level > 7 else AMBER if threat_level > 4 else (80,160,80)
    # Pulsing border when high threat
    border_col = RED if threat_level > 7 else DKRED
    if threat_level > 7:
        pulse_w = 1 + int(math.sin(pygame.time.get_ticks()*0.01) * 1.5 + 1.5)
        pygame.draw.rect(surf, border_col, (tx, ty, panel_w, panel_h), pulse_w)
    else:
        pygame.draw.rect(surf, DKRED, (tx, ty, panel_w, panel_h), 1)

    # Label
    label = "DANGER" if threat_level > 7 else "ALERT" if threat_level > 4 else "THREAT"
    draw_text(surf, f"▸ {label}", tx+6, ty+4, font_sm, t_col)
    draw_text(surf, f"{threat_level:.1f}/10", tx+panel_w-50, ty+4, font_sm, t_col)

    # Threat bar — 10 segments
    seg_w = 12; seg_h = 11; seg_gap = 2
    for i in range(10):
        seg_x = tx + 6 + i*(seg_w + seg_gap)
        seg_y = ty + 22
        filled = threat_level >= (i + 0.5)
        col = RED if i >= 7 else AMBER if i >= 4 else (50,200,80)
        if filled:
            # Glow effect on filled segments
            gs2 = pygame.Surface((seg_w+4, seg_h+4), pygame.SRCALPHA)
            pygame.draw.rect(gs2, (*col, 60), (0,0,seg_w+4,seg_h+4))
            surf.blit(gs2, (seg_x-2, seg_y-2))
            pygame.draw.rect(surf, col, (seg_x, seg_y, seg_w, seg_h))
        else:
            pygame.draw.rect(surf, (28,18,18), (seg_x, seg_y, seg_w, seg_h))
        pygame.draw.rect(surf, (70,50,50), (seg_x, seg_y, seg_w, seg_h), 1)

    # Noise bar
    draw_text(surf, "NOISE", tx+6, ty+38, font_sm, GRAY)
    bar_w2 = 95
    loud_frac = clamp(loudness, 0, 1)
    loud_col = RED if loudness > threshold else DKGREEN
    pygame.draw.rect(surf, (25,16,16), (tx+58, ty+39, bar_w2, 9))
    pygame.draw.rect(surf, loud_col, (tx+58, ty+39, int(bar_w2*loud_frac), 9))
    thr_x = tx + 58 + int(bar_w2 * threshold)
    pygame.draw.line(surf, WHITE, (thr_x, ty+37), (thr_x, ty+50), 2)

    # Status text
    status = "NEARBY" if threat_level > 7 else "ACTIVE" if threat_level > 4 else "QUIET"
    draw_text(surf, f"◈ {status}", tx+6, ty+54, font_sm, t_col)


# ─────────────────────────────────────────────────────────────────
#  TRAVEL SCREEN
# ─────────────────────────────────────────────────────────────────
def draw_travel_screen(surf, font_title, font_md, font_sm, cave, progress, tick):
    surf.fill(cave['bg'])
    # Descending rock walls — cave shaft animation
    shaft_w = 200
    sx0 = SW//2 - shaft_w//2
    sx1 = SW//2 + shaft_w//2
    pygame.draw.rect(surf, (8,6,4), (sx0, 0, shaft_w, SH))
    # Animated rock layers scrolling down — colors clamped to valid 0-255 range
    wc = cave['wall_col']
    for i in range(20):
        ry = (i * 40 + int(tick * 3)) % SH
        rock_c = (clamp(wc[0] - 10 + (i%3)*5, 0, 255),
                  clamp(wc[1] - 10 + (i%5)*3, 0, 255),
                  clamp(wc[2] - 5,             0, 255))
        pygame.draw.line(surf, rock_c, (sx0 - 20 + (i%4)*6, ry), (sx0, ry+8), 3)
        pygame.draw.line(surf, rock_c, (sx1, ry+4), (sx1 + 20 - (i%3)*5, ry+12), 3)
    # Shaft walls
    pygame.draw.line(surf, DKGRAY, (sx0, 0), (sx0, SH), 3)
    pygame.draw.line(surf, DKGRAY, (sx1, 0), (sx1, SH), 3)
    # Miner icon descending — clamped so it never goes off top of screen
    miner_y = clamp(int(SH * progress), 40, SH - 10)
    # Rope from top of shaft down to miner
    pygame.draw.line(surf, (100,80,40), (SW//2, 0), (SW//2, miner_y - 18), 2)
    # Hardhat (always safe since miner_y >= 40)
    pygame.draw.rect(surf, (200, 170, 20), (SW//2-8, miner_y - 14, 16, 10))
    # Body (only draw if it fits fully on screen)
    if miner_y + 12 <= SH:
        pygame.draw.ellipse(surf, (40,60,100), (SW//2-7, miner_y - 4, 14, 16))

    draw_text(surf, "DESCENDING", SW//2, SH//2-80, font_title, cave['color'], center=True, shadow=True)
    draw_text(surf, f"DROPPING INTO  {cave['icon']} {cave['name']}", SW//2, SH//2-30, font_md, WHITE, center=True)
    bar_w = 400; bar_h = 12
    bx = SW//2 - bar_w//2; by = SH//2 + 20
    pygame.draw.rect(surf, DKGRAY, (bx, by, bar_w, bar_h))
    pygame.draw.rect(surf, cave['color'], (bx, by, int(bar_w*progress), bar_h))
    pygame.draw.rect(surf, GRAY, (bx, by, bar_w, bar_h), 1)
    wc = WEATHER_INFO.get(CURRENT_WEATHER, WEATHER_INFO['STILL'])
    draw_text(surf, f"{wc['icon']} Conditions: {CURRENT_WEATHER}  —  {wc['desc']}", SW//2, by+28, font_sm, wc['col'], center=True)

CURRENT_WEATHER  = 'STILL'  # global set during travel
CURRENT_DANGER   = 1       # 1-10 danger level, scales enemy HP

# ─────────────────────────────────────────────────────────────────
#  MAIN GAME CLASS
# ─────────────────────────────────────────────────────────────────
def _los_clear(mapgen, x1, y1, x2, y2, steps=12):
    """Bresenham-style LOS: returns True if no wall tiles between (x1,y1)→(x2,y2)."""
    for i in range(1, steps):
        t   = i / steps
        tx  = int((x1 + (x2 - x1) * t) / TILE)
        ty  = int((y1 + (y2 - y1) * t) / TILE)
        if not mapgen.walkable(tx, ty):
            return False
    return True


class Game:
    QUOTA_BASE   = 600
    QUOTA_SCALE  = 1.6
    SAVE_DIR     = os.path.expanduser("~/.scrap_monkey_cave")

    def __init__(self):
        pygame.init()
        # Try to initialise microphone via pygame.mixer for sound trap
        self._mic_available = False
        try:
            pygame.mixer.pre_init(44100, -16, 1, 512)
            pygame.mixer.init()
            # We'll use a simple polling approach with mixer.Sound from recorded input
            # (fallback: simulate threat level with random variance for systems without mic)
            self._mic_available = True
        except Exception:
            pass

        self.screen = pygame.display.set_mode((SW, SH))
        pygame.display.set_caption("DEAD WEIGHT — Cave Extraction Co.")
        self.clock  = pygame.time.Clock()

        # Fonts
        try:
            self.font_title = pygame.font.SysFont("Consolas", 42, bold=True)
            self.font_md    = pygame.font.SysFont("Consolas", 18, bold=True)
            self.font_sm    = pygame.font.SysFont("Consolas", 14)
        except:
            self.font_title = pygame.font.Font(None, 48)
            self.font_md    = pygame.font.Font(None, 24)
            self.font_sm    = pygame.font.Font(None, 18)

        self.state = GS.TITLE_SCREEN

        # Persistent state
        self.player_credits = 0
        self.quota_filled   = 0
        self.quota_round    = 1
        self.days_left      = 3
        self.owned_weapon   = 'shovel'   # currently equipped weapon id
        self.owned_weapons  = {'fists','shovel'}  # all purchased weapons
        self.owned_utility  = 'none'
        self.moon_weather: Dict[str, str] = {}
        self._roll_weather()

        # Cave selection
        self.selected_moon_idx   = 0
        self.shop_selected_idx   = 0
        self.moon_select_from_surface = False
        self._shop_from_pause    = False
        self._shop_tab           = 0   # 0=weapons, 1=utilities
        self._shop_utility_idx   = 1   # default select first real utility
        # Permanently unlocked caves (one-time purchase)
        self.unlocked_caves: set = {m['id'] for m in MOONS if m['cost'] == 0}

        # Title screen state
        self._title_slot      = 0     # currently selected save slot (0-2)
        self._descend_btn_rect = None  # updated each frame for click detection
        self._title_mouse_on_btn = False
        self._delete_confirm_slot = None  # slot pending deletion confirm (None = no confirm)
        self._naming_slot     = None   # slot being renamed (None = not active)
        self._naming_text     = ""     # current text input while naming
        self._hub_shop_open   = False   # shop panel starts closed; press T to open

        # Elevator
        self._elevator_progress = 0.0

        # Legacy surface vars (no longer used in play, but keep for safety)
        self._surface_player_x = 0.0
        self._elevator_prompt_visible = False

        # Travel
        self.travel_target  = None
        self.travel_progress= 0.0

        # Run state
        self.mapgen      = None
        self.player      = None
        self.creatures: List[Creature] = []
        self.loot_drops: List[LootDrop] = []
        self.particles:  List[Particle] = []
        self.swing_efx:  List[SwingEffect] = []
        self.beetle_projectiles: List[BeetleProjectile] = []
        self.lighting    = Lighting()
        self.current_moon = None
        self.current_weather = 'STILL'
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.notifications: List[dict] = []  # {text,col,ttl}
        self._left_ship_zone   = False
        self._ship_exit_cooldown = 0.0

        # ── Manual extraction mechanic ──
        self._extraction_hold   = 0.0    # seconds E has been held on exit tile
        self._extracting        = False
        self._extraction_done   = False
        self._extraction_shaking= 0.0   # screen-shake timer
        self._shake_x = 0.0
        self._shake_y = 0.0
        self._shown_exit_prompt = False  # gate for "Hold [E]" notification

        # ── Microphone / Sound Trap system ──
        self.threat_level        = 0.0   # 0.0 – 10.0 hidden variable
        self._threat_cooldown    = 0.0   # time since last mic sample
        self._base_spawn_interval= 8.0   # (unused — kept for compatibility)
        self._spawn_acc          = 0.0
        self._base_detect_radius = 280   # creature detection radius in px
        self._mic_loudness       = 0.0   # current sample loudness (0–1)
        self._loudness_threshold = 0.45  # calibrated threshold
        self._last_mouse = (0, 0)

        # ── Wave system ──
        self._wave_timer    = 20.0
        self._wave_cap      = 6
        self._wave_interval = 20.0

        # ── JSON Save system — 3 slots ──
        os.makedirs(self.SAVE_DIR, exist_ok=True)
        self._save_slot = 0  # active slot (0-2)

        self.tick = 0

    @property
    def quota_target(self):
        return int(self.QUOTA_BASE * (self.QUOTA_SCALE ** (self.quota_round-1)))

    def _roll_weather(self):
        for m in MOONS:
            self.moon_weather[m['id']] = random.choice(m['weather_pool'])

    # ── JSON Save System — 3 slots ──────────────────────────────────
    def _save_path(self, slot: int) -> str:
        return os.path.join(self.SAVE_DIR, f"save_slot_{slot}.json")

    def save_game(self, slot: int):
        """Save persistent state + inventory to JSON slot."""
        inv_data = []
        if self.player:
            for item in self.player.inv:
                inv_data.append({'name': item.name, 'value': item.value,
                                 'weight': item.weight, 'col': list(item.col),
                                 'shape': item.shape})
        # Load current slot name (preserve across saves)
        slot_name = ''
        try:
            ep = self._save_path(slot)
            if os.path.exists(ep):
                with open(ep) as _f:
                    slot_name = json.load(_f).get('save_name', '')
        except:
            pass
        data = {
            'slot':           slot,
            'save_name':      slot_name,
            'credits':        self.player_credits,
            'quota_filled':   self.quota_filled,
            'quota_round':    self.quota_round,
            'days_left':      self.days_left,
            'owned_weapon':   self.owned_weapon,
            'owned_weapons':  list(self.owned_weapons),
            'owned_utility':  self.owned_utility,
            'unlocked_caves': list(self.unlocked_caves),
            'inventory':      inv_data,
            'depth':          self.quota_round,
            'threat_level':   round(self.threat_level, 2),
            'timestamp':      time.strftime('%Y-%m-%d %H:%M:%S'),
        }
        try:
            with open(self._save_path(slot), 'w') as f:
                json.dump(data, f, indent=2)
            self._notify(f"Game saved to slot {slot+1}.", CYAN)
        except Exception as e:
            self._notify(f"Save failed: {e}", RED)

    def load_game(self, slot: int) -> bool:
        """Load from JSON slot. Returns True on success."""
        path = self._save_path(slot)
        if not os.path.exists(path):
            self._notify(f"Slot {slot+1} is empty.", GRAY)
            return False
        try:
            with open(path) as f:
                data = json.load(f)
            self.player_credits = data.get('credits', 0)
            self.quota_filled   = data.get('quota_filled', 0)
            self.quota_round    = data.get('quota_round', 1)
            self.days_left      = data.get('days_left', 3)
            self.owned_weapon   = data.get('owned_weapon', 'shovel')
            self.owned_weapons  = set(data.get('owned_weapons', ['fists', 'shovel']))
            self.owned_utility  = data.get('owned_utility', 'none')
            self.threat_level   = data.get('threat_level', 0.0)
            # Restore unlocked caves — always keep the free ones even if not in save
            free_caves = {m['id'] for m in MOONS if m['cost'] == 0}
            saved_caves = set(data.get('unlocked_caves', []))
            self.unlocked_caves = free_caves | saved_caves
            self._notify(f"Loaded slot {slot+1} — Day {self.days_left}, §{self.player_credits}", GREEN)
            return True
        except Exception as e:
            self._notify(f"Load failed: {e}", RED)
            return False

    def get_save_summaries(self) -> List[Optional[dict]]:
        """Return list of 3 save summaries (or None if empty)."""
        result = []
        for slot in range(3):
            path = self._save_path(slot)
            if os.path.exists(path):
                try:
                    with open(path) as f:
                        d = json.load(f)
                    result.append(d)
                except:
                    result.append(None)
            else:
                result.append(None)
        return result

    def _set_slot_name(self, slot: int, name: str):
        """Write (only) the save_name field of an existing save file."""
        path = self._save_path(slot)
        if not os.path.exists(path):
            return
        try:
            with open(path) as f:
                data = json.load(f)
            data['save_name'] = name.strip()[:24]
            with open(path, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            self._notify(f"Rename failed: {e}", RED)

    def _do_title_descend(self):
        """Load selected slot (if it exists) and descend into nav hub via elevator."""
        saves = self.get_save_summaries()
        if saves[self._title_slot]:
            self.load_game(self._title_slot)
        self._save_slot = self._title_slot
        self._elevator_progress = 0.0
        self.state = GS.ELEVATOR_DOWN

    def _near_elevator(self):
        """Is the surface player near the elevator?"""
        px_screen = int(SW * 0.3 + self._surface_player_x * SW * 0.5)
        return abs(px_screen - ELEVATOR_X) < 80

    def _notify(self, text, col=WHITE):
        self.notifications.append({'text':text,'col':col,'ttl':3.0})

    def _start_run(self, moon_data, weather):
        global CURRENT_WEATHER, CURRENT_DANGER
        CURRENT_WEATHER       = weather
        CURRENT_DANGER        = moon_data.get('danger', 1)
        self.current_moon    = moon_data
        self.current_weather = weather
        self.mapgen          = MapGen(moon_data, weather)
        self.player          = Player(*self.mapgen.player_start)
        self.player.weapon_id= self.owned_weapon
        self.player.utility_id = self.owned_utility
        self.player.credits  = self.player_credits

        # Spawn loot
        self.loot_drops = []
        lmin, lmax = moon_data['loot_range']
        n_loot = random.randint(lmin, lmax)
        tiles = self.mapgen.loot_tiles[:]
        random.shuffle(tiles)
        for tx,ty in tiles[:n_loot]:
            self.loot_drops.append(LootDrop(tx, ty, moon_data))
            self.mapgen.set(tx, ty, T_LOOT)

        # Spawn creatures — capped wave system
        self.creatures = []
        # Initial population capped by cave's max_wave (fewer enemies on easy levels)
        max_initial = moon_data.get('max_wave', 8)
        initial_count = min(max_initial, len(self.mapgen.creature_spawns))
        for tx,ty,ct in self.mapgen.creature_spawns[:initial_count]:
            self.creatures.append(Creature(tx, ty, ct))

        # Wave state
        self._wave_interval  = moon_data.get('wave_interval', 20.0)  # seconds between reinforcements
        self._wave_timer     = self._wave_interval
        self._wave_cap       = moon_data.get('max_wave', 8)            # hard cap on living enemies

        self.particles  = []
        self.swing_efx  = []
        self.beetle_projectiles = []

        sx, sy = self.mapgen.player_start
        self.cam_x = float(sx*TILE - SW//2)
        self.cam_y = float(sy*TILE - SH//2)

        # Prevent instant re-trigger: player must leave ship zone before boarding counts
        self._left_ship_zone = False
        self._ship_exit_cooldown = 2.5
        self._extraction_hold = 0.0
        self._extracting = False
        self._shown_exit_prompt = False

        self._notify(f"Dropped into {moon_data['name']}. Collect ore and reach the surface.", GREEN)
        wc = WEATHER_INFO.get(weather, WEATHER_INFO['STILL'])
        if weather == 'ECLIPSE':
            self._notify("⚠ DEEP ECLIPSE — All entities awake from landing!", RED)
        elif weather in ('TREMOR', 'GAS_LEAK'):
            self._notify(f"⚠ {wc['desc']}", AMBER)
        self.state = GS.PLAYING

    def _return_to_ship(self):
        """Manual extraction complete — 'Climb In' animation + stash cargo."""
        # Screen shake effect
        self._extraction_shaking = 0.6
        self._extracting = False
        self._extraction_hold = 0.0

        # Stow cargo
        for item in self.player.inv:
            self.quota_filled   += item.value
            self.player_credits += item.value
        stowed_val = self.player.carry_value
        self.player.inv = []
        self._notify(f"Climbed out! §{stowed_val} secured.", GREEN)

        # Auto-save after successful extraction
        self.save_game(self._save_slot)

        # Reduce days
        self.days_left = max(0, self.days_left - 1)

        if self.quota_filled >= self.quota_target:
            self.state = GS.WIN_RUN
            return

        if self.days_left <= 0:
            # QUOTA FAILURE — reset credits and equipment back to defaults
            self._notify("⚠ QUOTA MISSED — Credits and gear reset!", RED)
            self.player_credits = 0
            self.owned_weapon   = 'shovel'
            self.owned_weapons  = {'fists','shovel'}
            self.owned_utility  = 'none'
            self.quota_filled   = 0
            self.days_left      = 3
            self.quota_target   = self.QUOTA_BASE
            self.save_game(self._save_slot)
            self.state = GS.SHIP_HUB
            return

        self.state = GS.SHIP_HUB

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)
            self.tick += 1

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                self._handle_event(ev, dt)

            self._update(dt)
            self._draw()
            pygame.display.flip()
        pygame.quit()

    def _handle_event(self, ev, dt):
        if ev.type != pygame.KEYDOWN and ev.type != pygame.MOUSEBUTTONDOWN:
            return
        k = ev.key if ev.type == pygame.KEYDOWN else None

        # ── Title Screen ──
        if self.state == GS.TITLE_SCREEN:
            if ev.type == pygame.KEYDOWN:
                # ── Naming mode ──
                if self._naming_slot is not None:
                    if k == pygame.K_RETURN or k == pygame.K_KP_ENTER:
                        # Confirm name
                        saves = self.get_save_summaries()
                        if saves[self._naming_slot]:
                            self._set_slot_name(self._naming_slot, self._naming_text)
                            self._notify(f"Slot {self._naming_slot+1} named: {self._naming_text.strip() or '(unnamed)'}", CYAN)
                        self._naming_slot = None
                        self._naming_text = ""
                    elif k == pygame.K_ESCAPE:
                        self._naming_slot = None
                        self._naming_text = ""
                    elif k == pygame.K_BACKSPACE:
                        self._naming_text = self._naming_text[:-1]
                    else:
                        # Accept printable chars up to 24 chars
                        ch = ev.unicode
                        if ch and ch.isprintable() and len(self._naming_text) < 24:
                            self._naming_text += ch
                    return

                # If delete confirm is active, handle it first
                if self._delete_confirm_slot is not None:
                    if k == pygame.K_RETURN or k == pygame.K_KP_ENTER:
                        # Confirmed — delete the save file
                        path = self._save_path(self._delete_confirm_slot)
                        try:
                            if os.path.exists(path):
                                os.remove(path)
                            self._notify(f"Slot {self._delete_confirm_slot+1} deleted.", AMBER)
                        except Exception as e:
                            self._notify(f"Delete failed: {e}", RED)
                        self._delete_confirm_slot = None
                    elif k == pygame.K_ESCAPE:
                        self._delete_confirm_slot = None  # cancel
                    return
                # Normal title navigation
                if k == pygame.K_LEFT:
                    self._title_slot = (self._title_slot - 1) % 3
                elif k == pygame.K_RIGHT:
                    self._title_slot = (self._title_slot + 1) % 3
                elif k == pygame.K_DELETE:
                    # Request delete confirm on selected slot
                    saves = self.get_save_summaries()
                    if saves[self._title_slot]:
                        self._delete_confirm_slot = self._title_slot
                    else:
                        self._notify("Slot is already empty.", GRAY)
                elif k == pygame.K_F2:
                    # Start renaming selected slot
                    saves = self.get_save_summaries()
                    if saves[self._title_slot]:
                        self._naming_slot = self._title_slot
                        self._naming_text = saves[self._title_slot].get('save_name', '')
                    else:
                        self._notify("Create a save first before naming it.", GRAY)
                elif k == pygame.K_SPACE or k == pygame.K_RETURN:
                    self._do_title_descend()
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if self._delete_confirm_slot is None and self._naming_slot is None:
                    if self._descend_btn_rect and self._descend_btn_rect.collidepoint(ev.pos):
                        self._do_title_descend()

        # ── Ship / Cave hub ──
        elif self.state == GS.SHIP_HUB:
            # TAB key toggles shop open/closed (opens full-screen shop overlay)
            if k == pygame.K_TAB:
                self._hub_shop_open = not self._hub_shop_open

            # When shop is open, all navigation goes to shop
            if self._hub_shop_open:
                # T switches between Weapons/Utilities tabs
                if k == pygame.K_t:
                    self._shop_tab = 1 - self._shop_tab

                if self._shop_tab == 0:
                    # Weapons navigation
                    if k == pygame.K_UP:
                        self.shop_selected_idx = max(0, self.shop_selected_idx - 1)
                    if k == pygame.K_DOWN:
                        self.shop_selected_idx = min(len(WEAPONS)-1, self.shop_selected_idx + 1)
                    if k == pygame.K_LEFT:
                        self.shop_selected_idx = (self.shop_selected_idx - 1) % len(WEAPONS)
                    if k == pygame.K_RIGHT:
                        self.shop_selected_idx = (self.shop_selected_idx + 1) % len(WEAPONS)
                else:
                    # Utilities navigation — all arrow keys work
                    if k in (pygame.K_LEFT, pygame.K_UP):
                        self._shop_utility_idx = max(1, self._shop_utility_idx - 1)
                    if k in (pygame.K_RIGHT, pygame.K_DOWN):
                        self._shop_utility_idx = min(len(UTILITIES)-1, self._shop_utility_idx + 1)
            else:
                # Cave navigation — only when shop is closed
                if k in (pygame.K_UP, pygame.K_LEFT):
                    self.selected_moon_idx = max(0, self.selected_moon_idx - 1)
                if k in (pygame.K_DOWN, pygame.K_RIGHT):
                    self.selected_moon_idx = min(len(MOONS)-1, self.selected_moon_idx + 1)
                if k == pygame.K_PAGEUP:
                    self.selected_moon_idx = max(0, self.selected_moon_idx - 1)
                if k == pygame.K_PAGEDOWN:
                    self.selected_moon_idx = min(len(MOONS)-1, self.selected_moon_idx + 1)

            # Shop buy with E or SPACE (when shop open, SPACE descends when shop closed)
            if k == pygame.K_e and self._hub_shop_open:
                if self._shop_tab == 0:
                    wp = WEAPONS[self.shop_selected_idx]
                    if wp['id'] == self.owned_weapon:
                        self._notify("Already equipped.", GRAY)
                    elif wp['id'] in self.owned_weapons:
                        # Already purchased — just equip it for free
                        self.owned_weapon = wp['id']
                        self._notify(f"Equipped {wp['name']}.", GREEN)
                    elif self.player_credits >= wp['cost']:
                        self.player_credits -= wp['cost']
                        self.owned_weapons.add(wp['id'])
                        self.owned_weapon = wp['id']
                        self._notify(f"Purchased & equipped {wp['name']}!", GREEN)
                    else:
                        self._notify(f"Need §{wp['cost']:,}", RED)
                else:
                    ut = UTILITIES[self._shop_utility_idx]
                    if ut['id'] == self.owned_utility:
                        self._notify("Already equipped.", GRAY)
                    elif self.player_credits >= ut['cost']:
                        self.player_credits -= ut['cost']
                        self.owned_utility = ut['id']
                        if self.player:
                            self.player.utility_id = ut['id']
                        self._notify(f"Equipped {ut['name']}!", CYAN)
                    else:
                        self._notify(f"Need §{ut['cost']}", RED)

            # Descend into cave — SPACE only launches when shop is closed
            if k == pygame.K_SPACE and not self._hub_shop_open:
                moon = MOONS[self.selected_moon_idx]
                is_unlocked = moon['id'] in self.unlocked_caves
                if not is_unlocked:
                    if self.player_credits >= moon['cost']:
                        self.player_credits -= moon['cost']
                        self.unlocked_caves.add(moon['id'])
                        self._notify(f"Unlocked {moon['name']}! Descending...", GREEN)
                        is_unlocked = True
                    else:
                        self._notify(f"Need §{moon['cost']:,} to unlock.", RED)
                        return
                if is_unlocked:
                    self.travel_target   = moon
                    self.travel_progress = 0.0
                    global CURRENT_WEATHER
                    self.current_weather = self.moon_weather.get(moon['id'],'STILL')
                    CURRENT_WEATHER = self.current_weather
                    self.state = GS.CAVE_TRAVEL

            # ESC from hub goes back to title
            if k == pygame.K_ESCAPE:
                if self._hub_shop_open:
                    self._hub_shop_open = False  # close shop first
                else:
                    self.state = GS.TITLE_SCREEN

            # F5 quick-save from hub
            if k == pygame.K_F5:
                self.save_game(self._save_slot)

        # ── Shop ──
        elif self.state == GS.SHOP:
            if k == pygame.K_TAB:
                self._shop_tab = 1 - self._shop_tab  # toggle tab
            elif self._shop_tab == 0:
                # Weapons tab navigation
                n = len(WEAPONS)
                if k == pygame.K_LEFT:
                    self.shop_selected_idx = (self.shop_selected_idx - 1) % n
                if k == pygame.K_RIGHT:
                    self.shop_selected_idx = (self.shop_selected_idx + 1) % n
                if k == pygame.K_UP:
                    self.shop_selected_idx = (self.shop_selected_idx - 4) % n
                if k == pygame.K_DOWN:
                    self.shop_selected_idx = (self.shop_selected_idx + 4) % n
                if k == pygame.K_SPACE:
                    wp = WEAPONS[self.shop_selected_idx]
                    if wp['id'] == self.owned_weapon:
                        self._notify("Already equipped.", GRAY)
                    elif wp['id'] in self.owned_weapons:
                        # Already purchased — equip for free
                        self.owned_weapon = wp['id']
                        if self.player:
                            self.player.weapon_id = wp['id']
                        self._notify(f"Equipped {wp['name']}.", GREEN)
                    elif self.player_credits >= wp['cost']:
                        self.player_credits -= wp['cost']
                        self.owned_weapons.add(wp['id'])
                        self.owned_weapon    = wp['id']
                        if self.player:
                            self.player.weapon_id = wp['id']
                        self._notify(f"Purchased & equipped {wp['name']}!", GREEN)
                    else:
                        self._notify(f"Need §{wp['cost']} — currently §{self.player_credits}.", RED)
            else:
                # Utilities tab — skip 'none' (index 0), show 1..n-1
                util_display = [u for u in UTILITIES if u['id'] != 'none']
                n_ut = len(util_display)
                if k == pygame.K_LEFT:
                    self._shop_utility_idx = max(1, self._shop_utility_idx - 1)
                if k == pygame.K_RIGHT:
                    self._shop_utility_idx = min(len(UTILITIES)-1, self._shop_utility_idx + 1)
                if k == pygame.K_SPACE:
                    # Find utility by actual UTILITIES list index
                    ut = UTILITIES[self._shop_utility_idx]
                    if ut['id'] == self.owned_utility:
                        self._notify("Already equipped.", GRAY)
                    elif self.player_credits >= ut['cost']:
                        self.player_credits -= ut['cost']
                        self.owned_utility = ut['id']
                        if self.player:
                            self.player.utility_id = ut['id']
                        self._notify(f"Equipped {ut['name']}!", CYAN)
                    else:
                        self._notify(f"Need §{ut['cost']} to buy {ut['name']}.", RED)
            if k == pygame.K_ESCAPE:
                # Return to correct state based on whether we're mid-game or in hub
                if self._shop_from_pause:
                    self._shop_from_pause = False
                    self.state = GS.PAUSED
                else:
                    self.state = GS.SHIP_HUB

        # ── Playing ──
        elif self.state == GS.PLAYING:
            if k == pygame.K_ESCAPE:
                self.state = GS.PAUSED
            if k == pygame.K_TAB:
                self.state = GS.INVENTORY
            if k == pygame.K_e:
                self._try_pickup()
            if k == pygame.K_F5:
                self.save_game(self._save_slot)
            # Drop items by number key
            for i, nk in enumerate([pygame.K_1,pygame.K_2,pygame.K_3,pygame.K_4,pygame.K_5,
                                     pygame.K_6,pygame.K_7,pygame.K_8,pygame.K_9]):
                if k == nk and i < len(self.player.inv):
                    dropped = self.player.inv.pop(i)
                    tx,ty = self.player.tile_pos
                    self.loot_drops.append(LootDrop.__new__(LootDrop))
                    ld = self.loot_drops[-1]
                    ld.tx,ld.ty = tx,ty
                    ld.px,ld.py = self.player.px, self.player.py
                    ld.name,ld.value,ld.weight = dropped.name,dropped.value,dropped.weight
                    ld.col,ld.shape = dropped.col,dropped.shape
                    ld.active = True
                    self._notify(f"Dropped {dropped.name}", AMBER)

            # Attack — direction always bound to mouse position
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if self.player and self.player.can_attack():
                    w = self.player.attack(self.particles, self.swing_efx)
                    self._check_attack_hits(w)

        # ── Inventory ──
        elif self.state == GS.INVENTORY:
            if k in (pygame.K_TAB, pygame.K_ESCAPE):
                self.state = GS.PLAYING
            for i, nk in enumerate([pygame.K_1,pygame.K_2,pygame.K_3,pygame.K_4,pygame.K_5,pygame.K_6,pygame.K_7,pygame.K_8,pygame.K_9]):
                if k == nk and i < len(self.player.inv):
                    dropped = self.player.inv.pop(i)
                    ld = LootDrop.__new__(LootDrop)
                    ld.tx,ld.ty = self.player.tile_pos
                    ld.px,ld.py = self.player.px, self.player.py
                    ld.name,ld.value,ld.weight = dropped.name,dropped.value,dropped.weight
                    ld.col,ld.shape = dropped.col,dropped.shape
                    ld.active = True
                    self.loot_drops.append(ld)
                    self._notify(f"Dropped {dropped.name}")

        # ── Paused ──
        elif self.state == GS.PAUSED:
            if k == pygame.K_ESCAPE:
                self.state = GS.PLAYING
            if k == pygame.K_t:
                self._shop_from_pause = True
                self.state = GS.SHOP
            if k == pygame.K_q:
                # Emergency Quit — forfeit all loot, return to nav hub
                self._notify("Emergency quit! All loot forfeited.", RED)
                self.player.inv = []
                self.state = GS.SHIP_HUB
            if k == pygame.K_F5:
                self.save_game(self._save_slot)

        # ── Game over / win run ──
        elif self.state in (GS.GAME_OVER, GS.WIN_RUN):
            if k == pygame.K_SPACE:
                if self.state == GS.WIN_RUN:
                    self.quota_round += 1
                    self.quota_filled = 0
                    self.days_left    = 3
                    self.threat_level = 0.0
                    self._roll_weather()
                    self._notify(f"New quota: §{self.quota_target}", AMBER)
                else:
                    self.player_credits = max(0, self.player_credits - 200)
                    self.quota_filled   = 0
                    self.days_left      = 3
                    self.threat_level   = 0.0
                    self._roll_weather()
                # Return directly to nav hub (not surface/outside)
                self.state = GS.SHIP_HUB

    def _try_pickup(self):
        if not self.player: return
        px,py = self.player.px, self.player.py
        for ld in self.loot_drops:
            if not ld.active: continue
            if dist((px,py),(ld.px,ld.py)) < TILE*1.5:
                if ld.weight <= 10.0 and self.player.carry_weight + ld.weight <= self.player.carry_capacity:
                    if len(self.player.inv) < 9:
                        self.player.inv.append(ld)
                        ld.active = False
                        self._notify(f"Picked up {ld.name} — §{ld.value}", GOLD)
                        return
                    else:
                        self._notify("Inventory full!", RED)
                else:
                    self._notify("Too heavy! Drop something.", AMBER)
                return
        self._notify("Nothing nearby to pick up.", GRAY)

    def _check_attack_hits(self, w):
        if not self.player: return
        px, py = self.player.px, self.player.py
        ang      = self.player.angle
        half_arc = math.radians(w['swing_arc']/2)
        for c in self.creatures:
            if not c.alive: continue
            dx = c.px-px; dy = c.py-py
            d  = math.hypot(dx,dy)
            if d > w['range']+18: continue
            # ── Wall occlusion check — no hitting through walls ──
            if not _los_clear(self.mapgen, px, py, c.px, c.py):
                continue
            # Check swing arc
            target_ang = math.atan2(dy,dx)
            diff = abs(math.atan2(math.sin(target_ang-ang), math.cos(target_ang-ang)))
            if diff <= half_arc or w['id'] == 'spear':  # spear pierces in cone
                # Knockback direction
                kbx, kby = 0,0
                if d > 0: kbx,kby = dx/d*w['knockback'], dy/d*w['knockback']
                c.take_hit(w['dmg'], kbx, kby)
                # Blood particles
                for _ in range(12):
                    a = math.atan2(dy,dx) + random.uniform(-1,1)
                    spd = random.uniform(60,200)
                    self.particles.append(Particle(c.px,c.py,
                        math.cos(a)*spd, math.sin(a)*spd,
                        (200,20,20), random.uniform(0.3,0.7), size=3))
                self._notify(f"Hit {c.etype.replace('_',' ').title()} for {w['dmg']} dmg", ORANGE)

    def _update(self, dt):
        # Update notifications
        for n in self.notifications:
            n['ttl'] -= dt
        self.notifications = [n for n in self.notifications if n['ttl'] > 0]

        if self.state == GS.CAVE_TRAVEL:
            self.travel_progress += dt * 0.35
            if self.travel_progress >= 1.0:
                self._start_run(self.travel_target, self.current_weather)

        if self.state == GS.ELEVATOR_DOWN:
            self._elevator_progress += dt * 0.6
            if self._elevator_progress >= 1.0:
                self._elevator_progress = 0.0
                self.selected_moon_idx = 0
                self.state = GS.SHIP_HUB

        # Update title screen hover state
        if self.state == GS.TITLE_SCREEN:
            if self._descend_btn_rect:
                mx, my = pygame.mouse.get_pos()
                self._title_mouse_on_btn = self._descend_btn_rect.collidepoint(mx, my)

        if self.state != GS.PLAYING: return

        keys = pygame.key.get_pressed()
        mx_raw, my_raw = pygame.mouse.get_pos()

        # ── Screen Shake ──
        self._shake_x, self._shake_y = 0.0, 0.0
        if self._extraction_shaking > 0:
            self._extraction_shaking -= dt
            intensity = self._extraction_shaking * 12
            self._shake_x = random.uniform(-intensity, intensity)
            self._shake_y = random.uniform(-intensity, intensity)

        world_mouse = (mx_raw + self.cam_x, my_raw + self.cam_y)
        self.player.update(dt, keys, world_mouse, self.mapgen, terminal_open=False)

        # Camera smooth follow
        tcx = self.player.px - SW//2
        tcy = self.player.py - SH//2
        self.cam_x += (tcx - self.cam_x) * 10 * dt
        self.cam_y += (tcy - self.cam_y) * 10 * dt
        max_cx = self.mapgen.MAP_W*TILE - SW
        max_cy = self.mapgen.MAP_H*TILE - SH
        self.cam_x = clamp(self.cam_x, 0, max_cx)
        self.cam_y = clamp(self.cam_y, 0, max_cy)

        # ── Proximity-Driven Threat System ──
        # Primary: closest enemy distance drives the threat bar directly
        # Secondary: noise/movement adds additional threat
        self._threat_cooldown -= dt
        if self._threat_cooldown <= 0:
            self._threat_cooldown = 0.15   # sample every 150ms for smoother response

            # Find closest alive creature distance
            min_enemy_dist = 9999.0
            alive_creatures = [c for c in self.creatures if c.alive]
            for c in alive_creatures:
                d = dist((self.player.px, self.player.py), (c.px, c.py))
                if d < min_enemy_dist:
                    min_enemy_dist = d

            # Convert proximity to 0-8 threat (8 = touching, 0 = >700px away)
            THREAT_MAX_DIST = 700.0
            THREAT_TOUCH_DIST = 60.0
            if alive_creatures:
                prox_frac = 1.0 - clamp((min_enemy_dist - THREAT_TOUCH_DIST) / (THREAT_MAX_DIST - THREAT_TOUCH_DIST), 0.0, 1.0)
                proximity_threat = prox_frac * 8.0
            else:
                proximity_threat = 0.0

            # Noise component (0-2)
            simulated = random.gauss(0.08, 0.10)
            move_noise = 0.0
            if self.player:
                keys_now = pygame.key.get_pressed()
                if keys_now[pygame.K_a] or keys_now[pygame.K_d] or keys_now[pygame.K_w] or keys_now[pygame.K_s]:
                    move_noise = random.uniform(0.05, 0.15)
                if self.player.atk_cooldown > 0:
                    move_noise += 0.30
                if self.player.is_sprinting:
                    move_noise += 0.10
            self._mic_loudness = clamp(abs(simulated) + move_noise, 0.0, 1.0)
            noise_threat = 0.0
            if self._mic_loudness > self._loudness_threshold:
                noise_threat = (self._mic_loudness - self._loudness_threshold) * 4.0

            # Combine: proximity dominates, noise adds on top
            target_threat = clamp(proximity_threat + noise_threat, 0.0, 10.0)
            # Smoothly interpolate toward target (faster rise, slow fall)
            if target_threat > self.threat_level:
                self.threat_level = min(10.0, self.threat_level + (target_threat - self.threat_level) * 0.4 + 0.1)
            else:
                self.threat_level = max(0.0, self.threat_level + (target_threat - self.threat_level) * 0.15)

            # Warn on high proximity
            if min_enemy_dist < 200 and alive_creatures:
                if random.random() < 0.15:
                    pass  # proximity alert removed
            elif move_noise > 0.3:
                if random.random() < 0.08:
                    self._notify("⚠ Something heard that...", AMBER)

            # Apply threat to creature detection radius
            detect_bonus = int(self.threat_level * 12)
            for c in self.creatures:
                c._threat_detect_bonus = detect_bonus

        # ── Capped Wave Reinforcement System ──
        alive_count = sum(1 for c in self.creatures if c.alive)
        # Always maintain at least 1 monster
        if alive_count == 0:
            self._spawn_wave_creature()
        elif alive_count < self._wave_cap:
            self._wave_timer -= dt
            if self._wave_timer <= 0:
                self._wave_timer = self._wave_interval
                self._spawn_wave_creature()
        # Prune dead creatures periodically (keep list manageable)
        if len(self.creatures) > self._wave_cap * 3:
            self.creatures = [c for c in self.creatures if c.alive]

        # Creatures
        for c in self.creatures:
            detect_r = self._base_detect_radius + getattr(c, '_threat_detect_bonus', 0)
            hit = c.update(dt, self.player.px, self.player.py, self.mapgen, detect_r)
            if hit is True:
                self.player.take_hit(c.dmg)
                if not self.player.alive:
                    self._notify("You died. Cargo lost.", RED)
                    self.state = GS.GAME_OVER
                    return
            elif isinstance(hit, tuple) and hit[0] == 'shoot':
                # Bombardier beetle fires an acid projectile
                _, ox, oy = hit
                self.beetle_projectiles.append(
                    BeetleProjectile(ox, oy, self.player.px, self.player.py)
                )

        # Update beetle projectiles
        for bp in self.beetle_projectiles:
            hit_player = bp.update(dt, self.player.px, self.player.py, self.mapgen)
            if hit_player:
                self.player.take_hit(BeetleProjectile.DAMAGE)
                if not self.player.alive:
                    self._notify("Dissolved by acid. Cargo lost.", RED)
                    self.state = GS.GAME_OVER
                    return
        self.beetle_projectiles = [bp for bp in self.beetle_projectiles if bp.alive]

        # Tick down the spawn-protection cooldown
        if self._ship_exit_cooldown > 0:
            self._ship_exit_cooldown -= dt

        # Track when player leaves the ship zone for the first time
        tx, ty = self.player.tile_pos
        on_ship_tile = (self.mapgen.get(tx, ty) == T_SHIP)
        if not on_ship_tile:
            self._left_ship_zone = True

        # ── Manual Extraction Mechanic ── hold [E] for 2 seconds on exit tile
        if (on_ship_tile and self._left_ship_zone and self._ship_exit_cooldown <= 0):
            stx, sty = self.mapgen.ship_tile
            if dist((tx, ty), (stx, sty)) < 3:
                if keys[pygame.K_e]:
                    prev_hold = self._extraction_hold
                    self._extraction_hold += dt
                    # Only show prompt text once per 0.5s band to avoid spam
                    if int(prev_hold * 2) < int(self._extraction_hold * 2):
                        frac = min(1.0, self._extraction_hold / 2.0)
                        self._notify(f"Climbing out... {int(frac*100)}%  Hold [E]", GREEN)
                    if self._extraction_hold >= 2.0 and not self._extracting:
                        self._extracting = True
                        self._extraction_shaking = 0.8
                        self._return_to_ship()
                        return
                else:
                    if self._extraction_hold > 0:
                        self._extraction_hold = max(0.0, self._extraction_hold - dt * 3)
                    # Show prompt only when first approaching (not repeatedly)
                    if self._extraction_hold < 0.05 and not self._shown_exit_prompt:
                        self._shown_exit_prompt = True
                        self._notify("Hold [E] to climb out", CYAN)
            else:
                self._shown_exit_prompt = False
                self._extraction_hold = 0.0
        else:
            if not on_ship_tile:
                self._extraction_hold = 0.0
                self._shown_exit_prompt = False

        # Particles + swing effects
        for p in self.particles: p.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]
        for s in self.swing_efx: s.update(dt)
        self.swing_efx = [s for s in self.swing_efx if not s.done()]

        # Player death check
        if not self.player.alive:
            self.state = GS.GAME_OVER

    def _spawn_wave_creature(self):
        """Spawn a single reinforcement creature, respecting the wave cap.
        Safe zone: never spawn within 400px of player.
        Guarantee: if 0 alive, force a spawn (try harder)."""
        if not self.mapgen or not self.player: return
        alive_count = sum(1 for c in self.creatures if c.alive)
        if alive_count >= self._wave_cap: return
        cave = self.current_moon
        c_types = cave['creatures'] if cave else ['cave_cricket']
        # Wider search if we need to guarantee at least one monster
        force_spawn = (alive_count == 0)
        safe_zone = 400 if not force_spawn else 220  # tighter safe zone when forced

        attempts = 40 if force_spawn else 20
        for _ in range(attempts):
            tx = random.randint(1, self.mapgen.MAP_W - 2)
            ty = random.randint(1, self.mapgen.MAP_H - 2)
            if (self.mapgen.walkable(tx, ty) and
                    dist((tx, ty), self.mapgen.ship_tile) > 8 and
                    dist((tx*TILE, ty*TILE), (self.player.px, self.player.py)) > safe_zone):
                ct = random.choice(c_types)
                self.creatures.append(Creature(tx, ty, ct))
                return

        # If forced spawn still failed (very cramped map), spawn at ship tile farthest from player
        if force_spawn:
            best_tx, best_ty = 2, 2
            best_d = 0
            for tx in range(3, self.mapgen.MAP_W - 3, 4):
                for ty in range(3, self.mapgen.MAP_H - 3, 4):
                    if not self.mapgen.walkable(tx, ty): continue
                    d = dist((tx*TILE, ty*TILE), (self.player.px, self.player.py))
                    if d > best_d:
                        best_d = d
                        best_tx, best_ty = tx, ty
            ct = random.choice(c_types)
            self.creatures.append(Creature(best_tx, best_ty, ct))

    def _draw(self):
        surf = self.screen
        surf.fill(BLACK)

        if self.state == GS.TITLE_SCREEN:
            saves = self.get_save_summaries()
            btn_rect = draw_title_screen(surf, self.font_title, self.font_md, self.font_sm,
                                          self.tick, saves, self._title_slot,
                                          hovered_descend=self._title_mouse_on_btn,
                                          delete_confirm_slot=self._delete_confirm_slot,
                                          naming_slot=self._naming_slot,
                                          naming_text=self._naming_text)
            self._descend_btn_rect = btn_rect

        elif self.state == GS.ELEVATOR_DOWN:
            # Use a dummy cave for the animation or the last known cave
            cave_anim = self.travel_target or MOONS[self.selected_moon_idx]
            draw_elevator_anim(surf, self.font_title, self.font_md, self.font_sm,
                               self._elevator_progress, going_down=True, tick=self.tick)

        elif self.state == GS.SHIP_HUB:
            draw_navigation_terminal(surf, self.font_title, self.font_md, self.font_sm,
                                     MOONS, self.moon_weather,
                                     self.player_credits, self.selected_moon_idx,
                                     self.tick, unlocked_caves=self.unlocked_caves,
                                     shop_open=self._hub_shop_open,
                                     shop_tab=self._shop_tab,
                                     shop_weapon_idx=self.shop_selected_idx,
                                     owned_weapon=self.owned_weapon,
                                     owned_utility=self.owned_utility,
                                     shop_utility_idx=self._shop_utility_idx,
                                     owned_weapons=self.owned_weapons,
                                     quota_filled=self.quota_filled,
                                     quota_target=self.quota_target,
                                     days_left=self.days_left)

        elif self.state == GS.CAVE_TRAVEL:
            draw_travel_screen(surf, self.font_title, self.font_md, self.font_sm,
                               self.travel_target, self.travel_progress, self.tick)

        elif self.state in (GS.PLAYING, GS.INVENTORY, GS.PAUSED):
            # Screen-shake offset
            shk_x = int(self._shake_x)
            shk_y = int(self._shake_y)
            cam_x_draw = int(self.cam_x) - shk_x
            cam_y_draw = int(self.cam_y) - shk_y

            bg = self.current_moon['bg'] if self.current_moon else (5,5,10)
            surf.fill(bg)
            draw_tile_map(surf, self.mapgen, cam_x_draw, cam_y_draw)

            for ld in self.loot_drops:
                ld.draw(surf, cam_x_draw, cam_y_draw)

            for p in self.particles:
                p.draw(surf, cam_x_draw, cam_y_draw)

            for s in self.swing_efx:
                s.draw(surf, cam_x_draw, cam_y_draw)

            for bp in self.beetle_projectiles:
                bp.draw(surf, cam_x_draw, cam_y_draw)

            for c in self.creatures:
                c.draw(surf, cam_x_draw, cam_y_draw)

            self.player.draw(surf, cam_x_draw, cam_y_draw)

            self.lighting.render(surf, self.player.px, self.player.py,
                                 cam_x_draw, cam_y_draw,
                                 radius=240 + self.player.get_utility().get('light_bonus', 0),
                                 weather=self.current_weather)

            # Extraction progress bar
            if self._extraction_hold > 0:
                frac = min(1.0, self._extraction_hold / 2.0)
                bar_w = 240; bar_h = 14
                bx = SW//2 - bar_w//2; by = SH//2 - 80
                pygame.draw.rect(surf, DKGRAY, (bx-2, by-2, bar_w+4, bar_h+4))
                pygame.draw.rect(surf, GREEN, (bx, by, int(bar_w*frac), bar_h))
                pygame.draw.rect(surf, GRAY, (bx, by, bar_w, bar_h), 1)
                draw_text(surf, "CLIMBING OUT...", SW//2, by - 20, self.font_sm, GREEN, center=True)

            # Pickup range indicator
            mx_s, my_s = pygame.mouse.get_pos()
            for ld in self.loot_drops:
                if not ld.active: continue
                sx = int(ld.px - cam_x_draw); sy = int(ld.py - cam_y_draw)
                pd = dist((self.player.px,self.player.py),(ld.px,ld.py))
                if pd < TILE*1.5:
                    pygame.draw.circle(surf, GOLD, (sx,sy), 22, 2)
                    draw_text(surf, f"{ld.name} §{ld.value} [E]", sx, sy-28, self.font_sm, GOLD, center=True)

            draw_hud(surf, self.player, self.current_moon, self.current_weather,
                     self.quota_filled, self.quota_target, self.days_left,
                     self.font_sm, self.font_md)

            # Threat Level indicator
            draw_threat_hud(surf, self.threat_level, self._mic_loudness,
                            self._loudness_threshold, self.font_sm)

            draw_minimap(surf, self.mapgen, self.player, self.creatures, self.loot_drops)

            for i, n in enumerate(reversed(self.notifications[-5:])):
                a = int(255 * n['ttl'] / 3.0)
                txt = self.font_sm.render(n['text'], True, n['col'])
                txt.set_alpha(a)
                surf.blit(txt, (SW//2 - txt.get_width()//2, SH//2 - 60 - i*22))

            if self.state == GS.INVENTORY:
                draw_inventory_overlay(surf, self.font_md, self.font_sm, self.player)

            if self.state == GS.PAUSED:
                ov = pygame.Surface((SW,SH), pygame.SRCALPHA)
                ov.fill((0,0,0,160))
                surf.blit(ov, (0,0))
                draw_text(surf, "— PAUSED —", SW//2, SH//2-80, self.font_title, GREEN, center=True, shadow=True)
                draw_text(surf, "ESC: Resume", SW//2, SH//2-20, self.font_md, GRAY, center=True)

                # Equipment Depot button
                btn_w, btn_h = 260, 36
                bx = SW//2 - btn_w//2; by = SH//2 + 14
                pygame.draw.rect(surf, (30,20,50), (bx, by, btn_w, btn_h))
                pygame.draw.rect(surf, (*AMBER, 200), (bx, by, btn_w, btn_h), 2)
                draw_text(surf, "⛏ [T]  EQUIPMENT DEPOT", bx + btn_w//2, by+9, self.font_md, AMBER, center=True)

                # Emergency Quit button
                eq_w, eq_h = 260, 36
                eqx = SW//2 - eq_w//2; eqy = by + btn_h + 10
                pygame.draw.rect(surf, (40,8,8), (eqx, eqy, eq_w, eq_h))
                pygame.draw.rect(surf, (*RED, 220), (eqx, eqy, eq_w, eq_h), 2)
                draw_text(surf, "⚠ [Q]  EMERGENCY QUIT", eqx + eq_w//2, eqy+9, self.font_md, RED, center=True)
                draw_text(surf, "Returns to terminal. ALL loot forfeited.", SW//2, eqy+eq_h+6, self.font_sm, (120,50,50), center=True)

                draw_text(surf, "F5: Save Game", SW//2, eqy+eq_h+26, self.font_sm, GRAY, center=True)

        elif self.state == GS.SHOP:
            draw_shop(surf, self.font_title, self.font_md, self.font_sm,
                      WEAPONS, self.owned_weapon, self.player_credits,
                      self.shop_selected_idx, self.tick,
                      shop_tab=self._shop_tab,
                      owned_utility_id=self.owned_utility,
                      utility_selected_idx=self._shop_utility_idx,
                      owned_weapons=self.owned_weapons)

        elif self.state == GS.GAME_OVER:
            draw_game_over(surf, self.font_title, self.font_md, self.font_sm,
                           self.player_credits, self.tick)

        elif self.state == GS.WIN_RUN:
            val = sum(i.value for i in (self.player.inv if self.player else []))
            draw_win_run(surf, self.font_title, self.font_md, self.font_sm,
                         val, self.player_credits, self.tick)

        if self.state in (GS.SHIP_HUB, GS.SHOP, GS.TITLE_SCREEN):
            for i, n in enumerate(reversed(self.notifications[-4:])):
                a = int(255 * n['ttl'] / 3.0)
                txt = self.font_sm.render(n['text'], True, n['col'])
                txt.set_alpha(a)
                surf.blit(txt, (SW//2 - txt.get_width()//2, SH - 60 - i*20))

# ─────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    Game().run()
