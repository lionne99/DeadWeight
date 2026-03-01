"""
SCRAP MONKEY — Moon Extraction Co.
===================================
A top-down 2D survival scavenging game inspired by Lethal Company.

Requirements: Python 3.8+, Pygame 2.x
Install:  pip install pygame
Run:      python scrap_monkey.py

Controls:
  WASD / Arrow Keys  — Move
  Mouse              — Aim weapon
  Left Click         — Attack
  E                  — Pick up item / Interact
  TAB                — Toggle inventory
  ESC                — Pause / Back
  SPACE              — Confirm (menus)
"""

import pygame
import sys
import math
import random
import heapq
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
    MAIN_MENU   = auto()
    SHIP_HUB    = auto()   # between runs — moon select, shop
    MOON_TRAVEL = auto()
    PLAYING     = auto()
    INVENTORY   = auto()
    SHOP        = auto()
    PAUSED      = auto()
    GAME_OVER   = auto()
    WIN_RUN     = auto()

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
#  MOON DATA
# ─────────────────────────────────────────────────────────────────
MOONS = [
    dict(id='experimentation', name='EXPERIMENTATION', risk='easy',  cost=0,   color=GREEN,
         loot_range=(4,8),   val_range=(25,100),  danger=1, icon='●',
         desc='Abandoned research outpost. Rusted corridors.',
         weather_pool=['CLEAR','CLEAR','FOGGY','RAINY'],
         creatures=['hoarding_bug','snare_flea'],
         bg=(12,20,12), floor_col=(45,55,45), wall_col=(30,38,30)),
    dict(id='assurance',      name='ASSURANCE',       risk='easy',  cost=0,   color=(140,255,80),
         loot_range=(5,9),   val_range=(30,120),  danger=1, icon='▲',
         desc='Desert canyons. Crumbling structures.',
         weather_pool=['CLEAR','CLEAR','RAINY','FOGGY'],
         creatures=['hoarding_bug','baboon_hawk'],
         bg=(22,18,8), floor_col=(60,52,35), wall_col=(40,34,20)),
    dict(id='vow',            name='VOW',             risk='medium',cost=0,   color=CYAN,
         loot_range=(6,10),  val_range=(50,200),  danger=3, icon='◆',
         desc='Dense forest. Something watches from the trees.',
         weather_pool=['RAINY','FOGGY','STORMY','CLEAR'],
         creatures=['hoarding_bug','bunker_spider','forest_keeper'],
         bg=(8,18,10), floor_col=(35,55,38), wall_col=(20,38,22)),
    dict(id='offense',        name='OFFENSE',         risk='medium',cost=0,   color=AMBER,
         loot_range=(7,12),  val_range=(60,250),  danger=5, icon='◉',
         desc='Industrial wasteland. High scrap density.',
         weather_pool=['CLEAR','STORMY','ECLIPSE'],
         creatures=['thumper','bracken','eyeless_dog'],
         bg=(18,10,5), floor_col=(55,42,28), wall_col=(38,28,16)),
    dict(id='rend',           name='REND',            risk='hard',  cost=550, color=(80,180,255),
         loot_range=(8,14),  val_range=(100,500), danger=8, icon='★',
         desc='Frozen mansion moon. Priceless relics within.',
         weather_pool=['FOGGY','STORMY','ECLIPSE','CLEAR'],
         creatures=['jester','bracken','forest_keeper','eyeless_dog'],
         bg=(5,8,18), floor_col=(30,38,60), wall_col=(18,22,42)),
    dict(id='dine',           name='DINE',            risk='hard',  cost=600, color=ORANGE,
         loot_range=(9,15),  val_range=(120,600), danger=9, icon='⬟',
         desc='Infested ruins. The walls breathe.',
         weather_pool=['ECLIPSE','FOGGY','STORMY'],
         creatures=['jester','ghost_girl','bracken','thumper'],
         bg=(15,5,5), floor_col=(48,28,22), wall_col=(32,18,14)),
    dict(id='titan',          name='TITAN',           risk='death', cost=800, color=RED,
         loot_range=(12,20), val_range=(200,1200),danger=10,icon='☠',
         desc='The S-tier hellscape. Immense riches. Certain death.',
         weather_pool=['ECLIPSE','STORMY','FLOODED'],
         creatures=['coil_head','ghost_girl','jester','forest_keeper','bracken'],
         bg=(10,2,2), floor_col=(40,20,20), wall_col=(28,12,12)),
]

WEATHER_INFO = {
    'CLEAR':   dict(icon='☀', col=GOLD,   desc='Clear skies.',             danger_mod=0.8),
    'FOGGY':   dict(icon='≋', col=LTGRAY, desc='Reduced visibility.',      danger_mod=1.2),
    'RAINY':   dict(icon='♦', col=BLUE,   desc='Slippery terrain.',        danger_mod=1.1),
    'STORMY':  dict(icon='⚡', col=PURPLE, desc='Lightning risk.',          danger_mod=1.4),
    'FLOODED': dict(icon='~', col=BLUE,   desc='Rising water levels.',     danger_mod=1.3),
    'ECLIPSE': dict(icon='◉', col=RED,    desc='NOCTURNAL ENTITIES ACTIVE.',danger_mod=2.5),
}

# ─────────────────────────────────────────────────────────────────
#  LOOT TABLE
# ─────────────────────────────────────────────────────────────────
LOOT_TABLE = [
    dict(name='Apparatus',      weight=2.0, col=(160,140,100), shape='rect'),
    dict(name='Gold Bar',       weight=3.0, col=GOLD,          shape='rect'),
    dict(name='Crystal Shard',  weight=1.0, col=(120,200,255), shape='diamond'),
    dict(name='Old Mechanism',  weight=2.5, col=(120,120,80),  shape='circle'),
    dict(name='Carved Idol',    weight=1.5, col=(200,150,80),  shape='diamond'),
    dict(name='Tech Core',      weight=2.0, col=(80,220,160),  shape='circle'),
    dict(name='Fossil',         weight=1.5, col=(180,160,120), shape='rect'),
    dict(name='Luminite',       weight=1.0, col=(100,80,255),  shape='diamond'),
    dict(name='Safe',           weight=4.0, col=(80,80,100),   shape='rect'),
    dict(name='Bee Hive',       weight=1.5, col=AMBER,         shape='circle'),
    dict(name='Ruby',           weight=1.0, col=(255,60,80),   shape='diamond'),
    dict(name='Flask',          weight=0.5, col=(80,200,120),  shape='circle'),
]

# ─────────────────────────────────────────────────────────────────
#  WEAPONS
# ─────────────────────────────────────────────────────────────────
WEAPONS = [
    dict(id='fists',      name='Bare Fists',   cost=0,   dmg=8,  range=45,  speed=0.35, knockback=60,  col=(220,180,140), swing_arc=80,  desc='Better than nothing.'),
    dict(id='shovel',     name='Shovel',        cost=0,   dmg=18, range=60,  speed=0.45, knockback=120, col=(150,130,100), swing_arc=90,  desc='Starting weapon. Reliable.'),
    dict(id='knife',      name='Hunting Knife', cost=150, dmg=25, range=50,  speed=0.25, knockback=80,  col=(200,200,180), swing_arc=60,  desc='Fast strikes. Low cooldown.'),
    dict(id='bat',        name='Stun Baton',    cost=280, dmg=35, range=65,  speed=0.5,  knockback=200, col=(80,200,255),  swing_arc=100, desc='Heavy knockback. Stuns.'),
    dict(id='axe',        name='Fire Axe',      cost=450, dmg=55, range=70,  speed=0.65, knockback=160, col=(220,60,40),   swing_arc=110, desc='Deadly. Wide arc.'),
    dict(id='spear',      name='Shock Spear',   cost=600, dmg=45, range=120, speed=0.55, knockback=100, col=(100,220,255), swing_arc=30,  desc='Long range thrust. Pierces.'),
    dict(id='hammer',     name='Sledgehammer',  cost=800, dmg=80, range=75,  speed=0.9,  knockback=350, col=(180,160,140), swing_arc=120, desc='Massive damage. Slow swing.'),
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
    """Draw a top-down pixel-art player."""
    # Shadow
    shadow = pygame.Surface((28, 10), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0,0,0,80), (0,0,28,10))
    surf.blit(shadow, (cx-14, cy+10))

    # Body rotation
    body = pygame.Surface((24, 24), pygame.SRCALPHA)
    # Jumpsuit
    pygame.draw.ellipse(body, (50, 80, 60), (3, 5, 18, 16))
    # Helmet
    pygame.draw.circle(body, (35, 55, 45), (12, 10), 8)
    pygame.draw.ellipse(body, (100, 210, 180, 200), (7, 5, 10, 8))  # visor
    # Legs
    leg_col = (30, 55, 40)
    bob = int(math.sin(anim)*3)
    pygame.draw.rect(body, leg_col, (5, 18, 5, 5+bob))
    pygame.draw.rect(body, leg_col, (14, 18, 5, 5-bob))

    rotated = pygame.transform.rotate(body, -math.degrees(angle))
    r = rotated.get_rect(center=(cx, cy))
    surf.blit(rotated, r.topleft)

    # Weapon swing indicator
    if attacking > 0:
        pygame.draw.line(surf, weapon_col,
                        (cx + math.cos(angle)*10, cy + math.sin(angle)*10),
                        (cx + math.cos(angle)*50, cy + math.sin(angle)*50), 3)

def draw_tile_map(surf, mapgen, cam_x, cam_y, highlight_ship=True):
    sx0 = max(0, cam_x // TILE - 1)
    sy0 = max(0, cam_y // TILE - 1)
    sx1 = min(mapgen.MAP_W, (cam_x + SW) // TILE + 2)
    sy1 = min(mapgen.MAP_H, (cam_y + SH) // TILE + 2)

    moon = mapgen.moon
    floor_c = moon['floor_col']
    wall_c  = moon['wall_col']

    for ty in range(int(sy0), int(sy1)):
        for tx in range(int(sx0), int(sx1)):
            t    = mapgen.grid[ty][tx]
            px   = tx*TILE - cam_x
            py   = ty*TILE - cam_y
            rect = pygame.Rect(px, py, TILE, TILE)

            if t == T_WALL:
                pygame.draw.rect(surf, wall_c, rect)
                # Wall edge highlight
                pygame.draw.rect(surf, (wall_c[0]+10,wall_c[1]+10,wall_c[2]+10), rect, 1)
            elif t == T_FLOOR:
                pygame.draw.rect(surf, floor_c, rect)
                pygame.draw.rect(surf, (floor_c[0]-8,floor_c[1]-8,floor_c[2]-8), rect, 1)
            elif t == T_SHIP:
                sc = (40, 90, 55)
                pygame.draw.rect(surf, sc, rect)
                # Chevron pattern
                for i in range(0, TILE, 10):
                    pygame.draw.line(surf, (50,110,65), (px+i, py), (px+i+5, py+TILE), 1)
                pygame.draw.rect(surf, (60,140,80), rect, 2)
            elif t == T_LOOT:
                pygame.draw.rect(surf, floor_c, rect)
                # Glow dot
                pulse = int(math.sin(pygame.time.get_ticks()*0.003)*4)+8
                pygame.draw.circle(surf, GOLD, (px+TILE//2, py+TILE//2), pulse)
                pygame.draw.circle(surf, WHITE, (px+TILE//2, py+TILE//2), 4)
            elif t == T_HAZARD:
                pygame.draw.rect(surf, (40,20,10), rect)
                # Hazard stripes
                for i in range(0, TILE*2, 10):
                    pygame.draw.line(surf, (120,50,10), (px+i-TILE, py), (px+i, py+TILE), 3)
                pygame.draw.rect(surf, (160,60,10), rect, 2)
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

        if etype == 'hoarding_bug':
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
        self.value  = random.randint(vmin, vmax)
        self.weight = template['weight']
        self.col    = template['col']
        self.shape  = template['shape']
        self.active = True

    def draw(self, surf, cam_x, cam_y):
        if not self.active: return
        sx, sy = self.px - cam_x, self.py - cam_y
        draw_loot_item(surf, int(sx), int(sy), {'col':self.col,'shape':self.shape})


class Creature:
    HP_TABLE = {
        'hoarding_bug':30, 'snare_flea':25, 'baboon_hawk':50,
        'bunker_spider':70, 'thumper':120, 'bracken':90,
        'eyeless_dog':100, 'forest_keeper':200, 'jester':160,
        'ghost_girl':80, 'coil_head':140,
    }
    DMG_TABLE = {
        'hoarding_bug':8, 'snare_flea':12, 'baboon_hawk':18,
        'bunker_spider':22, 'thumper':30, 'bracken':28,
        'eyeless_dog':25, 'forest_keeper':45, 'jester':38,
        'ghost_girl':20, 'coil_head':35,
    }
    SPD_TABLE = {
        'hoarding_bug':80, 'snare_flea':70, 'baboon_hawk':130,
        'bunker_spider':90, 'thumper':110, 'bracken':95,
        'eyeless_dog':120, 'forest_keeper':80, 'jester':100,
        'ghost_girl':60, 'coil_head':85,
    }

    def __init__(self, tx, ty, etype):
        self.px     = float(tx*TILE + TILE//2)
        self.py     = float(ty*TILE + TILE//2)
        self.etype  = etype
        self.hp_max = self.HP_TABLE.get(etype, 60)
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

    def update(self, dt, player_px, player_py, mapgen):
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

        # State machine
        if self.etype == 'hoarding_bug':
            if pd < 200: self.state = 'chase'
            else:        self.state = 'patrol'
        elif self.etype == 'ghost_girl':
            # Teleports when not looked at (random jitter)
            if pd < 300: self.state = 'chase'
            if random.random() < 0.003 and pd < 400:
                # Random teleport nearby
                self.px = player_px + random.uniform(-200,200)
                self.py = player_py + random.uniform(-200,200)
        elif self.etype == 'coil_head':
            # Only moves when player looks away (simplified: moves when > 300px)
            if pd > 300: self.state = 'patrol'
            else:        self.state = 'freeze' if pd < 180 else 'chase'
        else:
            if pd < 280: self.state = 'chase'
            elif pd > 400 and self.state == 'chase': self.state = 'patrol'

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
        if pd < self.atk_range and self.atk_cooldown <= 0:
            self.atk_cooldown = 1.2
            return True  # signal hit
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


# ─────────────────────────────────────────────────────────────────
#  PLAYER
# ─────────────────────────────────────────────────────────────────
class Player:
    MAX_HP     = 100
    SPEED      = 200
    CARRY_MAX  = 20.0

    def __init__(self, tx, ty):
        self.px   = float(tx*TILE + TILE//2)
        self.py   = float(ty*TILE + TILE//2)
        self.hp   = float(self.MAX_HP)
        self.angle= 0.0
        self.anim = 0.0
        self.inv: List[LootDrop] = []   # held loot
        self.credits = 0
        self.weapon_id = 'shovel'
        self.atk_cooldown = 0.0
        self.hurt_flash   = 0.0
        self.alive = True
        self.iframes = 0.0   # invincibility frames after hit

    @property
    def tile_pos(self): return (int(self.px//TILE), int(self.py//TILE))

    @property
    def carry_weight(self): return sum(i.weight for i in self.inv)

    @property
    def carry_value(self): return sum(i.value for i in self.inv)

    def get_weapon(self):
        return next(w for w in WEAPONS if w['id'] == self.weapon_id)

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

    def update(self, dt, keys, mouse_world, mapgen):
        # Angle toward mouse
        dx = mouse_world[0] - self.px
        dy = mouse_world[1] - self.py
        self.angle = math.atan2(dy, dx)

        # Movement
        mx = my = 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:  mx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]: mx += 1
        if keys[pygame.K_w] or keys[pygame.K_UP]:    my -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:  my += 1
        if mx and my:
            mx *= 0.7071; my *= 0.7071

        weight_slow = 1.0 - 0.3 * (self.carry_weight / self.CARRY_MAX)
        spd = self.SPEED * weight_slow
        new_px = self.px + mx*spd*dt
        new_py = self.py + my*spd*dt

        hw = TILE*0.38
        def blocked_x(px, py):
            for s in [(-hw,0),(hw,0)]:
                tx,ty = int((px+s[0])//TILE), int(py//TILE)
                if not mapgen.walkable(tx,ty): return True
            return False
        def blocked_y(px, py):
            for s in [(0,-hw),(0,hw)]:
                tx,ty = int(px//TILE), int((py+s[1])//TILE)
                if not mapgen.walkable(tx,ty): return True
            return False

        if not blocked_x(new_px, self.py): self.px = new_px
        if not blocked_y(self.px, new_py): self.py = new_py

        if mx or my: self.anim += spd*dt*0.008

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

    def render(self, surf, px, py, cam_x, cam_y, radius=220, weather='CLEAR'):
        base_dark = 210 if weather != 'FOGGY' else 240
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

    # Weapon info
    w = player.get_weapon()
    cooldown_frac = player.atk_cooldown / w['speed'] if w['speed'] > 0 else 0
    cd_col = (120,120,140) if cooldown_frac > 0.1 else GREEN
    draw_text(surf, f"[ {w['name']} ]  DMG:{w['dmg']}  RANGE:{w['range']}", 10, SH-50, font_sm, cd_col)
    if cooldown_frac > 0.05:
        cd_w = 100
        pygame.draw.rect(surf, (60,60,80), (10, SH-58, cd_w, 5))
        pygame.draw.rect(surf, cd_col, (10, SH-58, int(cd_w*(1-cooldown_frac)), 5))

    # Inventory weight/value
    carry_bar_w = 150
    wfrac = player.carry_weight / player.CARRY_MAX
    w_col = GREEN if wfrac < 0.6 else AMBER if wfrac < 0.9 else RED
    pygame.draw.rect(surf, DKGRAY, (220, SH-30, carry_bar_w, bar_h))
    pygame.draw.rect(surf, w_col,  (220, SH-30, int(carry_bar_w*wfrac), bar_h))
    pygame.draw.rect(surf, GRAY,   (220, SH-30, carry_bar_w, bar_h), 1)
    draw_text(surf, f"CARRY {player.carry_weight:.1f}/{player.CARRY_MAX}  §{player.carry_value}", 224, SH-30, font_sm, WHITE)

    # Top bar — moon info
    bar = pygame.Surface((SW, 32), pygame.SRCALPHA)
    bar.fill((0,0,0,160))
    surf.blit(bar, (0,0))
    wc = WEATHER_INFO.get(weather, WEATHER_INFO['CLEAR'])
    draw_text(surf, f"{moon['icon']} {moon['name']}", 10, 8, font_sm, moon['color'])
    draw_text(surf, f"{wc['icon']} {weather}", 200, 8, font_sm, wc['col'])
    draw_text(surf, f"QUOTA: §{quota_filled}/§{quota_target}", 320, 8, font_sm,
              GREEN if quota_filled >= quota_target else AMBER)
    draw_text(surf, f"DAYS: {days_left}", 500, 8, font_sm,
              GREEN if days_left > 1 else AMBER if days_left == 1 else RED)
    draw_text(surf, f"§{player.credits} credits", 580, 8, font_sm, GOLD)
    # Controls hint bottom right
    draw_text(surf, "E:Pickup  LMB:Attack  TAB:Inventory  R:Return to ship", SW//2, SH-14, font_sm, (80,80,100), center=True)

# ─────────────────────────────────────────────────────────────────
#  SCREENS
# ─────────────────────────────────────────────────────────────────
def draw_main_menu(surf, font_title, font_md, font_sm, tick):
    surf.fill((5,5,10))
    # Scanlines
    for y in range(0, SH, 4):
        pygame.draw.line(surf, (0,0,0,80), (0,y),(SW,y))
    # Title
    t = math.sin(tick*0.03)*6
    draw_text(surf, "SCRAP MONKEY", SW//2, 140+int(t), font_title, GREEN, center=True, shadow=True)
    draw_text(surf, "MOON EXTRACTION CO.", SW//2, 200, font_md, AMBER, center=True, shadow=True)
    pygame.draw.line(surf, DKGREEN, (SW//2-200, 235), (SW//2+200, 235), 1)
    draw_text(surf, "The Company awaits your haul. Descend. Collect. Survive.", SW//2, 260, font_sm, LTGRAY, center=True)
    draw_text(surf, "Failure to meet quota results in termination.", SW//2, 285, font_sm, (100,60,60), center=True)
    # Prompt
    alpha = int(180 + 75*math.sin(tick*0.05))
    prompt = font_md.render("PRESS SPACE TO BEGIN", True, GREEN)
    prompt.set_alpha(alpha)
    surf.blit(prompt, (SW//2 - prompt.get_width()//2, SH//2 + 40))
    draw_text(surf, "WASD: Move   Mouse: Aim   LMB: Attack   E: Pickup   TAB: Inventory", SW//2, SH-40, font_sm, GRAY, center=True)

def draw_ship_hub(surf, font_title, font_md, font_sm, moons, moon_weather,
                  selected_idx, player_credits, quota_filled, quota_target, days_left, tick):
    surf.fill((6,6,14))
    # Grid lines
    for x in range(0,SW,80): pygame.draw.line(surf,(10,14,22),(x,0),(x,SH))
    for y in range(0,SH,80): pygame.draw.line(surf,(10,14,22),(0,y),(SW,y))

    draw_text(surf, "▸ SHIP TERMINAL", 20, 14, font_title, CYAN, shadow=True)
    draw_text(surf, "SELECT DESTINATION MOON", 20, 50, font_sm, DKGREEN)

    # Stats strip
    strip = pygame.Surface((SW, 30), pygame.SRCALPHA)
    strip.fill((0,0,0,140))
    surf.blit(strip, (0, SH-34))
    draw_text(surf, f"§{player_credits} CREDITS", 20, SH-26, font_sm, GOLD)
    draw_text(surf, f"QUOTA: §{quota_filled}/§{quota_target}", 200, SH-26, font_sm,
              GREEN if quota_filled >= quota_target else RED)
    draw_text(surf, f"DAYS LEFT: {days_left}", 420, SH-26, font_sm,
              GREEN if days_left > 1 else RED)
    draw_text(surf, "↑↓/W/S:Navigate   SPACE:Launch   SHOP:T", SW-300, SH-26, font_sm, GRAY)

    # Moon cards — two columns
    card_w, card_h = 360, 90
    cols = 2
    start_x, start_y = 30, 80
    for i, moon in enumerate(moons):
        col = i % cols
        row = i // cols
        cx = start_x + col*(card_w+20)
        cy = start_y + row*(card_h+12)
        weather = moon_weather.get(moon['id'], 'CLEAR')
        wc = WEATHER_INFO[weather]
        can_afford = player_credits >= moon['cost']
        selected = (i == selected_idx)

        # Card background
        card_alpha = 200 if selected else 140
        bg_col = (15,28,15) if selected else (10,14,18)
        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        card.fill((*bg_col, card_alpha))
        surf.blit(card, (cx, cy))

        # Border
        border_col = moon['color'] if selected else (DKGREEN if can_afford else DKRED)
        border_w = 2 if selected else 1
        pygame.draw.rect(surf, border_col, (cx, cy, card_w, card_h), border_w)

        # Selection glow
        if selected:
            glow = pygame.Surface((card_w+8, card_h+8), pygame.SRCALPHA)
            pulse = int(30 + 20*math.sin(tick*0.08))
            pygame.draw.rect(glow, (*moon['color'], pulse), (0,0,card_w+8,card_h+8), 3)
            surf.blit(glow, (cx-4, cy-4))

        # Moon name + icon
        name_col = moon['color'] if can_afford else GRAY
        draw_text(surf, f"{moon['icon']}  {moon['name']}", cx+12, cy+10, font_md, name_col, shadow=True)

        # Risk
        risk_cols = {'easy':GREEN,'medium':AMBER,'hard':ORANGE,'death':RED}
        rc = risk_cols.get(moon['risk'], WHITE)
        draw_text(surf, f"[{moon['risk'].upper()}]", cx+12, cy+36, font_sm, rc)

        # Cost
        cost_str = "FREE" if moon['cost'] == 0 else f"§{moon['cost']}"
        cost_col = GREEN if can_afford else RED
        draw_text(surf, cost_str, cx+110, cy+36, font_sm, cost_col)

        # Weather
        draw_text(surf, f"{wc['icon']} {weather}", cx+200, cy+36, font_sm, wc['col'])

        # Loot range
        vmin, vmax = moon['val_range']
        draw_text(surf, f"LOOT §{vmin}–§{int(vmax * (1+moon['danger']*0.05))}", cx+12, cy+58, font_sm, GOLD)

        # Danger
        danger_str = '■'*moon['danger'] + '□'*(10-moon['danger'])
        draw_text(surf, danger_str[:10], cx+200, cy+58, font_sm,
                  RED if moon['danger'] >= 8 else AMBER if moon['danger'] >= 5 else GREEN)

        # Desc
        draw_text(surf, moon['desc'], cx+12, cy+74, font_sm, (80,80,100))

        # Locked overlay
        if not can_afford:
            ov = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
            ov.fill((0,0,0,100))
            surf.blit(ov, (cx,cy))
            draw_text(surf, f"LOCKED — Need §{moon['cost']}", cx+card_w//2, cy+card_h//2-8,
                      font_sm, RED, center=True)

def draw_shop(surf, font_title, font_md, font_sm, weapons, owned_weapon_id,
              player_credits, selected_idx, tick):
    surf.fill((8,5,14))
    for x in range(0,SW,60): pygame.draw.line(surf,(14,10,20),(x,0),(x,SH))

    draw_text(surf, "⚒ EQUIPMENT DEPOT", SW//2, 20, font_title, AMBER, center=True, shadow=True)
    draw_text(surf, f"§{player_credits} CREDITS AVAILABLE", SW//2, 60, font_sm, GOLD, center=True)

    card_w, card_h = 240, 120
    per_row = 3
    start_x = SW//2 - (per_row * (card_w+16))//2
    start_y = 100

    for i, wp in enumerate(weapons):
        col = i % per_row
        row = i // per_row
        cx = start_x + col*(card_w+16)
        cy = start_y + row*(card_h+14)
        owned   = (wp['id'] == owned_weapon_id)
        can_buy = player_credits >= wp['cost'] and not owned
        selected= (i == selected_idx)

        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        bg = (20,25,10) if owned else (18,14,22) if selected else (10,10,16)
        card.fill((*bg, 210))
        surf.blit(card, (cx,cy))
        border_c = GREEN if owned else wp['col'] if selected else GRAY
        pygame.draw.rect(surf, border_c, (cx, cy, card_w, card_h), 2 if selected else 1)

        if selected:
            glow = pygame.Surface((card_w+8,card_h+8), pygame.SRCALPHA)
            p2 = int(30+20*math.sin(tick*0.1))
            pygame.draw.rect(glow, (*wp['col'],p2), (0,0,card_w+8,card_h+8), 3)
            surf.blit(glow, (cx-4,cy-4))

        # Weapon name + status
        status_str = "[EQUIPPED]" if owned else ("PURCHASE" if can_buy else f"§{wp['cost']}")
        status_col = GREEN if owned else (AMBER if can_buy else RED)
        draw_text(surf, wp['name'], cx+10, cy+10, font_md, wp['col'], shadow=True)
        draw_text(surf, status_str, cx+10, cy+36, font_sm, status_col)

        # Stats
        draw_text(surf, f"DMG: {wp['dmg']}", cx+10, cy+56, font_sm, RED)
        draw_text(surf, f"RANGE: {wp['range']}", cx+90, cy+56, font_sm, CYAN)
        draw_text(surf, f"SPEED: {1/wp['speed']:.1f}/s", cx+10, cy+72, font_sm, GREEN)
        draw_text(surf, f"KNOCKBACK: {wp['knockback']}", cx+10, cy+88, font_sm, AMBER)
        draw_text(surf, wp['desc'], cx+10, cy+104, font_sm, GRAY)

    draw_text(surf, "↑↓←→ Navigate  |  SPACE: Buy  |  ESC: Back", SW//2, SH-30, font_sm, GRAY, center=True)

def draw_game_over(surf, font_title, font_md, font_sm, credits, tick):
    surf.fill((8,0,0))
    for y in range(0,SH,6):
        pygame.draw.line(surf,(20,0,0),(0,y),(SW,y))
    t = math.sin(tick*0.04)*5
    draw_text(surf, "YOU PERISHED", SW//2, 180+int(t), font_title, RED, center=True, shadow=True)
    draw_text(surf, "The Company has filed a missing persons report.", SW//2, 260, font_md, (160,80,80), center=True)
    draw_text(surf, f"Credits retained: §{credits}", SW//2, 310, font_md, GOLD, center=True)
    draw_text(surf, "PRESS SPACE TO CONTINUE", SW//2, SH//2+60, font_sm, RED, center=True)

def draw_win_run(surf, font_title, font_md, font_sm, value, total_credits, tick):
    surf.fill((0,10,5))
    t = math.sin(tick*0.04)*4
    draw_text(surf, "EXTRACTION COMPLETE", SW//2, 160+int(t), font_title, GREEN, center=True, shadow=True)
    draw_text(surf, f"Cargo value recovered: §{value}", SW//2, 240, font_md, GOLD, center=True)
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
    draw_text(surf, f"Weight: {player.carry_weight:.1f}/{player.CARRY_MAX}   Value: §{player.carry_value}", px+20, py+44, font_sm, WHITE)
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

def draw_moon_select_overlay(surf, font_title, font_md, font_sm, moons, moon_weather,
                              player_credits, selected_idx, tick, from_surface=True):
    """Full-screen moon picker shown when returning to ship from surface."""
    ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
    ov.fill((0,0,10,230))
    surf.blit(ov, (0,0))

    draw_text(surf, "▸ NAVIGATION TERMINAL", SW//2, 20, font_title, CYAN, center=True, shadow=True)
    subtitle = "CARGO SECURED — CHOOSE NEXT DESTINATION" if from_surface else "SELECT DESTINATION"
    draw_text(surf, subtitle, SW//2, 56, font_sm, DKGREEN, center=True)
    pygame.draw.line(surf, DKGREEN, (SW//2-250, 76), (SW//2+250, 76), 1)

    card_w, card_h = 340, 82
    cols = 2
    start_x = SW//2 - cols*(card_w+12)//2
    start_y = 88

    for i, moon in enumerate(moons):
        col_idx = i % cols
        row_idx = i // cols
        cx = start_x + col_idx*(card_w+12)
        cy = start_y + row_idx*(card_h+10)
        weather = moon_weather.get(moon['id'], 'CLEAR')
        wc = WEATHER_INFO[weather]
        can_afford = player_credits >= moon['cost']
        selected = (i == selected_idx)

        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        bg = (15,25,15) if selected else (8,10,16)
        card.fill((*bg, 220 if selected else 180))
        surf.blit(card, (cx,cy))
        border_c = moon['color'] if selected else (DKGREEN if can_afford else (60,20,20))
        pygame.draw.rect(surf, border_c, (cx,cy,card_w,card_h), 2 if selected else 1)

        if selected:
            glow = pygame.Surface((card_w+8, card_h+8), pygame.SRCALPHA)
            pulse = int(30+20*math.sin(tick*0.09))
            pygame.draw.rect(glow, (*moon['color'],pulse), (0,0,card_w+8,card_h+8), 3)
            surf.blit(glow, (cx-4,cy-4))

        name_col = moon['color'] if can_afford else GRAY
        draw_text(surf, f"{moon['icon']} {moon['name']}", cx+10, cy+8, font_md, name_col, shadow=True)
        risk_cols = {'easy':GREEN,'medium':AMBER,'hard':ORANGE,'death':RED}
        rc = risk_cols.get(moon['risk'], WHITE)
        draw_text(surf, f"[{moon['risk'].upper()}]", cx+10, cy+32, font_sm, rc)
        cost_str = "FREE" if moon['cost']==0 else f"§{moon['cost']}"
        draw_text(surf, cost_str, cx+100, cy+32, font_sm, GREEN if can_afford else RED)
        draw_text(surf, f"{wc['icon']} {weather}", cx+180, cy+32, font_sm, wc['col'])
        vmin,vmax = moon['val_range']
        draw_text(surf, f"§{vmin}–§{vmax}  /  {moon['desc']}", cx+10, cy+54, font_sm, (80,80,100))

        if not can_afford:
            lo = pygame.Surface((card_w,card_h), pygame.SRCALPHA)
            lo.fill((0,0,0,100))
            surf.blit(lo, (cx,cy))
            draw_text(surf, f"Need §{moon['cost']}", cx+card_w//2, cy+card_h//2-8, font_sm, RED, center=True)

    draw_text(surf, "↑↓ / W/S: Navigate   SPACE: Launch   ESC: Stay in orbit", SW//2, SH-20, font_sm, GRAY, center=True)

# ─────────────────────────────────────────────────────────────────
#  TRAVEL SCREEN
# ─────────────────────────────────────────────────────────────────
def draw_travel_screen(surf, font_title, font_md, font_sm, moon, progress, tick):
    surf.fill(moon['bg'])
    # Star field
    random.seed(42)
    for _ in range(200):
        sx = random.randint(0,SW); sy = random.randint(0,SH)
        s = random.randint(1,3)
        a = int(100 + 100*abs(math.sin(tick*0.02 + sx*0.01)))
        pygame.draw.circle(surf, (200,200,220), (sx,sy), s)
    random.seed()

    draw_text(surf, "IN TRANSIT", SW//2, SH//2-80, font_title, moon['color'], center=True, shadow=True)
    draw_text(surf, f"ROUTING TO  {moon['icon']} {moon['name']}", SW//2, SH//2-30, font_md, WHITE, center=True)
    # Progress bar
    bar_w = 400; bar_h = 12
    bx = SW//2 - bar_w//2; by = SH//2 + 20
    pygame.draw.rect(surf, DKGRAY, (bx, by, bar_w, bar_h))
    pygame.draw.rect(surf, moon['color'], (bx, by, int(bar_w*progress), bar_h))
    pygame.draw.rect(surf, GRAY, (bx, by, bar_w, bar_h), 1)
    wc = WEATHER_INFO.get(CURRENT_WEATHER, WEATHER_INFO['CLEAR'])
    draw_text(surf, f"{wc['icon']} Forecast: {CURRENT_WEATHER}  —  {wc['desc']}", SW//2, by+28, font_sm, wc['col'], center=True)

CURRENT_WEATHER = 'CLEAR'  # global set during travel

# ─────────────────────────────────────────────────────────────────
#  MAIN GAME CLASS
# ─────────────────────────────────────────────────────────────────
class Game:
    QUOTA_BASE   = 600
    QUOTA_SCALE  = 1.6

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SW, SH))
        pygame.display.set_caption("SCRAP MONKEY — Moon Extraction Co.")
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

        self.state = GS.MAIN_MENU

        # Persistent state
        self.player_credits = 0
        self.quota_filled   = 0
        self.quota_round    = 1
        self.days_left      = 3
        self.owned_weapon   = 'shovel'
        self.moon_weather: Dict[str, str] = {}
        self._roll_weather()

        # Moon selection
        self.selected_moon_idx   = 0
        self.shop_selected_idx   = 0
        self.moon_select_from_surface = False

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
        self.lighting    = Lighting()
        self.current_moon = None
        self.current_weather = 'CLEAR'
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.notifications: List[dict] = []  # {text,col,ttl}
        self._left_ship_zone   = False
        self._ship_exit_cooldown = 0.0

        self.tick = 0

    @property
    def quota_target(self):
        return int(self.QUOTA_BASE * (self.QUOTA_SCALE ** (self.quota_round-1)))

    def _roll_weather(self):
        for m in MOONS:
            self.moon_weather[m['id']] = random.choice(m['weather_pool'])

    def _notify(self, text, col=WHITE):
        self.notifications.append({'text':text,'col':col,'ttl':3.0})

    def _start_run(self, moon_data, weather):
        global CURRENT_WEATHER
        CURRENT_WEATHER       = weather
        self.current_moon    = moon_data
        self.current_weather = weather
        self.mapgen          = MapGen(moon_data, weather)
        self.player          = Player(*self.mapgen.player_start)
        self.player.weapon_id= self.owned_weapon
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

        # Spawn creatures
        self.creatures = []
        for tx,ty,ct in self.mapgen.creature_spawns:
            self.creatures.append(Creature(tx, ty, ct))

        self.particles  = []
        self.swing_efx  = []

        sx, sy = self.mapgen.player_start
        self.cam_x = float(sx*TILE - SW//2)
        self.cam_y = float(sy*TILE - SH//2)

        # Prevent instant re-trigger: player must leave ship zone before boarding counts
        self._left_ship_zone = False
        self._ship_exit_cooldown = 2.5   # extra safety timer (seconds)

        self._notify(f"Landed on {moon_data['name']}. Collect scrap and return to ship.", GREEN)
        wc = WEATHER_INFO.get(weather, WEATHER_INFO['CLEAR'])
        if weather == 'ECLIPSE':
            self._notify("⚠ ECLIPSE — Entities active from landing!", RED)
        elif weather in ('STORMY', 'FLOODED'):
            self._notify(f"⚠ {wc['desc']}", AMBER)
        self.state = GS.PLAYING

    def _return_to_ship(self):
        """Called when player reaches ship exit tile — show moon select overlay."""
        # Stow cargo
        for item in self.player.inv:
            self.quota_filled   += item.value
            self.player_credits += item.value
        stowed_val = self.player.carry_value
        self.player.inv = []
        self._notify(f"Boarded ship. §{stowed_val} secured.", GREEN)

        # Reduce days
        self.days_left = max(0, self.days_left - 1)

        # Check quota
        if self.quota_filled >= self.quota_target:
            self.state = GS.WIN_RUN
            return

        if self.days_left <= 0:
            # Out of days — fail
            self._notify("Out of days. Quota missed.", RED)
            # Transition to hub anyway, quota penalty handled there
            self.state = GS.SHIP_HUB
            return

        # Show moon select overlay in-game
        self.moon_select_from_surface = True
        self.selected_moon_idx = 0
        self.state = GS.SHIP_HUB   # go back to hub but flag overlay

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

        # ── Main menu ──
        if self.state == GS.MAIN_MENU:
            if k == pygame.K_SPACE:
                self.state = GS.SHIP_HUB
                self.moon_select_from_surface = False

        # ── Ship hub / moon selector ──
        elif self.state == GS.SHIP_HUB:
            if k == pygame.K_t and not self.moon_select_from_surface:
                self.shop_selected_idx = 0
                self.state = GS.SHOP
            if k in (pygame.K_w, pygame.K_UP):
                self.selected_moon_idx = max(0, self.selected_moon_idx-1)
            if k in (pygame.K_s, pygame.K_DOWN):
                self.selected_moon_idx = min(len(MOONS)-1, self.selected_moon_idx+1)
            if k == pygame.K_SPACE:
                moon = MOONS[self.selected_moon_idx]
                if self.player_credits < moon['cost']:
                    self._notify(f"Not enough credits. Need §{moon['cost']}.", RED)
                    return
                if self.player_credits >= moon['cost']:
                    self.player_credits -= moon['cost']
                    self.travel_target   = moon
                    self.travel_progress = 0.0
                    global CURRENT_WEATHER
                    self.current_weather = self.moon_weather.get(moon['id'],'CLEAR')
                    CURRENT_WEATHER = self.current_weather
                    self.moon_select_from_surface = False
                    self.state = GS.MOON_TRAVEL
            if k == pygame.K_ESCAPE and self.moon_select_from_surface:
                # Stay in orbit, go to hub normally
                self.moon_select_from_surface = False
                # nothing, just show hub

        # ── Shop ──
        elif self.state == GS.SHOP:
            n = len(WEAPONS)
            if k in (pygame.K_LEFT, pygame.K_a):
                self.shop_selected_idx = (self.shop_selected_idx-1) % n
            if k in (pygame.K_RIGHT, pygame.K_d):
                self.shop_selected_idx = (self.shop_selected_idx+1) % n
            if k in (pygame.K_UP, pygame.K_w):
                self.shop_selected_idx = (self.shop_selected_idx - 3) % n
            if k in (pygame.K_DOWN, pygame.K_s):
                self.shop_selected_idx = (self.shop_selected_idx + 3) % n
            if k == pygame.K_SPACE:
                wp = WEAPONS[self.shop_selected_idx]
                if wp['id'] == self.owned_weapon:
                    self._notify("Already equipped.", GRAY)
                elif self.player_credits >= wp['cost']:
                    self.player_credits -= wp['cost']
                    self.owned_weapon    = wp['id']
                    self._notify(f"Purchased {wp['name']}!", GREEN)
                else:
                    self._notify(f"Need §{wp['cost']}.", RED)
            if k == pygame.K_ESCAPE:
                self.state = GS.SHIP_HUB

        # ── Playing ──
        elif self.state == GS.PLAYING:
            if k == pygame.K_ESCAPE:
                self.state = GS.PAUSED
            if k == pygame.K_TAB:
                self.state = GS.INVENTORY
            if k == pygame.K_e:
                self._try_pickup()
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

            # Attack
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
                self.state = GS.SHOP

        # ── Game over / win run ──
        elif self.state in (GS.GAME_OVER, GS.WIN_RUN):
            if k == pygame.K_SPACE:
                if self.state == GS.WIN_RUN:
                    self.quota_round += 1
                    self.quota_filled = 0
                    self.days_left    = 3
                    self._roll_weather()
                    self.state = GS.SHIP_HUB
                    self._notify(f"New quota: §{self.quota_target}", AMBER)
                else:
                    # died — restart cycle
                    self.player_credits = max(0, self.player_credits - 200)
                    self.quota_filled   = 0
                    self.days_left      = 3
                    self._roll_weather()
                    self.state = GS.SHIP_HUB

    def _try_pickup(self):
        if not self.player: return
        px,py = self.player.px, self.player.py
        for ld in self.loot_drops:
            if not ld.active: continue
            if dist((px,py),(ld.px,ld.py)) < TILE*1.5:
                if self.player.carry_weight + ld.weight <= self.player.CARRY_MAX:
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
        ang    = self.player.angle
        half_arc = math.radians(w['swing_arc']/2)
        for c in self.creatures:
            if not c.alive: continue
            dx = c.px-px; dy = c.py-py
            d  = math.hypot(dx,dy)
            if d > w['range']+18: continue
            # Check arc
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

        if self.state == GS.MOON_TRAVEL:
            self.travel_progress += dt * 0.35
            if self.travel_progress >= 1.0:
                self._start_run(self.travel_target, self.current_weather)

        if self.state != GS.PLAYING: return

        keys = pygame.key.get_pressed()
        mx, my = pygame.mouse.get_pos()
        world_mouse = (mx + self.cam_x, my + self.cam_y)

        self.player.update(dt, keys, world_mouse, self.mapgen)

        # Camera smooth follow
        tcx = self.player.px - SW//2
        tcy = self.player.py - SH//2
        self.cam_x += (tcx - self.cam_x) * 10 * dt
        self.cam_y += (tcy - self.cam_y) * 10 * dt
        max_cx = self.mapgen.MAP_W*TILE - SW
        max_cy = self.mapgen.MAP_H*TILE - SH
        self.cam_x = clamp(self.cam_x, 0, max_cx)
        self.cam_y = clamp(self.cam_y, 0, max_cy)

        # Creatures
        for c in self.creatures:
            hit = c.update(dt, self.player.px, self.player.py, self.mapgen)
            if hit:
                self.player.take_hit(c.dmg)
                if not self.player.alive:
                    self._notify("You died. Cargo lost.", RED)
                    self.state = GS.GAME_OVER
                    return

        # Tick down the spawn-protection cooldown
        if self._ship_exit_cooldown > 0:
            self._ship_exit_cooldown -= dt

        # Track when player leaves the ship zone for the first time
        tx, ty = self.player.tile_pos
        on_ship_tile = (self.mapgen.get(tx, ty) == T_SHIP)
        if not on_ship_tile:
            self._left_ship_zone = True

        # Only allow boarding once cooldown expired AND player has left the zone at least once
        if (on_ship_tile
                and self._left_ship_zone
                and self._ship_exit_cooldown <= 0):
            stx, sty = self.mapgen.ship_tile
            if dist((tx, ty), (stx, sty)) < 3:
                self._return_to_ship()
                return

        # Particles + swing effects
        for p in self.particles: p.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]
        for s in self.swing_efx: s.update(dt)
        self.swing_efx = [s for s in self.swing_efx if not s.done()]

        # Player death check
        if not self.player.alive:
            self.state = GS.GAME_OVER

    def _draw(self):
        surf = self.screen
        surf.fill(BLACK)

        if self.state == GS.MAIN_MENU:
            draw_main_menu(surf, self.font_title, self.font_md, self.font_sm, self.tick)

        elif self.state == GS.SHIP_HUB:
            if self.moon_select_from_surface:
                # In-game moon picker overlay over black
                draw_moon_select_overlay(surf, self.font_title, self.font_md, self.font_sm,
                                         MOONS, self.moon_weather, self.player_credits,
                                         self.selected_moon_idx, self.tick, from_surface=True)
            else:
                draw_ship_hub(surf, self.font_title, self.font_md, self.font_sm,
                              MOONS, self.moon_weather, self.selected_moon_idx,
                              self.player_credits, self.quota_filled, self.quota_target,
                              self.days_left, self.tick)

        elif self.state == GS.MOON_TRAVEL:
            draw_travel_screen(surf, self.font_title, self.font_md, self.font_sm,
                               self.travel_target, self.travel_progress, self.tick)

        elif self.state in (GS.PLAYING, GS.INVENTORY, GS.PAUSED):
            # World
            bg = self.current_moon['bg'] if self.current_moon else (5,5,10)
            surf.fill(bg)
            draw_tile_map(surf, self.mapgen, int(self.cam_x), int(self.cam_y))

            # Loot
            for ld in self.loot_drops:
                ld.draw(surf, int(self.cam_x), int(self.cam_y))

            # Particles
            for p in self.particles:
                p.draw(surf, int(self.cam_x), int(self.cam_y))

            # Swing effects
            for s in self.swing_efx:
                s.draw(surf, int(self.cam_x), int(self.cam_y))

            # Creatures
            for c in self.creatures:
                c.draw(surf, int(self.cam_x), int(self.cam_y))

            # Player
            self.player.draw(surf, int(self.cam_x), int(self.cam_y))

            # Lighting
            self.lighting.render(surf, self.player.px, self.player.py,
                                 int(self.cam_x), int(self.cam_y),
                                 radius=240, weather=self.current_weather)

            # Pickup range indicator
            mx,my = pygame.mouse.get_pos()
            for ld in self.loot_drops:
                if not ld.active: continue
                sx = int(ld.px - self.cam_x); sy = int(ld.py - self.cam_y)
                pd = dist((self.player.px,self.player.py),(ld.px,ld.py))
                if pd < TILE*1.5:
                    pygame.draw.circle(surf, GOLD, (sx,sy), 22, 2)
                    draw_text(surf, f"{ld.name} §{ld.value} [E]", sx, sy-28, self.font_sm, GOLD, center=True)

            # HUD
            draw_hud(surf, self.player, self.current_moon, self.current_weather,
                     self.quota_filled, self.quota_target, self.days_left,
                     self.font_sm, self.font_md)

            # Minimap
            draw_minimap(surf, self.mapgen, self.player, self.creatures, self.loot_drops)

            # Notifications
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
                draw_text(surf, "— PAUSED —", SW//2, SH//2-30, self.font_title, GREEN, center=True, shadow=True)
                draw_text(surf, "ESC: Resume   T: Shop", SW//2, SH//2+20, self.font_md, GRAY, center=True)

        elif self.state == GS.SHOP:
            draw_shop(surf, self.font_title, self.font_md, self.font_sm,
                      WEAPONS, self.owned_weapon, self.player_credits,
                      self.shop_selected_idx, self.tick)

        elif self.state == GS.GAME_OVER:
            draw_game_over(surf, self.font_title, self.font_md, self.font_sm,
                           self.player_credits, self.tick)

        elif self.state == GS.WIN_RUN:
            val = sum(i.value for i in (self.player.inv if self.player else []))
            draw_win_run(surf, self.font_title, self.font_md, self.font_sm,
                         val, self.player_credits, self.tick)

        # Global notifications (shown on menus too)
        if self.state in (GS.SHIP_HUB, GS.SHOP):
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
