"""
pacman.py — Pac-Man for FacePlay
Controls (sent by main.py):
  Arrow keys  — move
  G (hold)    — slow all ghosts
  R           — restart after game over
  Q           — quit (sent by main.py after 3-second blink hold)
  P           — pause / resume
"""

import pygame
import sys
import random
import math

TITLE   = 'FacePlay — Pac-Man'
CELL    = 28
COLS    = 21
ROWS    = 23
W       = COLS * CELL
H       = ROWS * CELL + 64  # HUD strip

FPS     = 60

# Colours
BG      = (10,  10,  24)
WALL_C  = (30,  60, 160)
WALL_E  = (50, 100, 220)
DOT_C   = (240, 200, 150)
PELLET_C= (255, 255, 200)
TEXT_C  = (255, 255, 255)
HUD_C   = (16,  16,  36)

PACMAN_C   = (255, 215,   0)
GHOST_COLS = [
    (220,  60,  60),   # Blinky  – red
    (240, 130, 200),   # Pinky   – pink
    ( 50, 210, 230),   # Inky    – cyan
    (240, 160,  50),   # Clyde   – orange
]
FRIGHT_C   = (60, 60, 200)
FRIGHT_BLINK=(200, 200, 255)

# Maze: 21 x 23
# '#' wall  '.' dot  'o' power pellet  ' ' empty  'G' ghost spawn  'P' pacman start
MAZE_STR = [
    '#####################',
    '#........#..........#',
    '#.##.###.#.###.##.#.#',
    '#o##.###.#.###.##.#o#',
    '#...................#.',  # row 4 — fix
    '#.##.#.#####.#.##..#',
    '#....#...#...#.....#',
    '####.###.#.###.####.',   # row 7
    '####.#.........#.####',  # row 8 — need 21 chars
    '####.#.###G###.#.####',  # row 9
    '.........GGGGG.......',  # row 10 — ghost house open
    '####.#.#######.#.####',  # row 11
    '####.#.........#.####',  # row 12
    '####.#.#####.#.#.####',  # row 13
    '#..........P........#',  # row 14
    '#.##.###.#.###.##...#',  # row 15
    '#o.#.....#.....#...o#',  # row 16
    '##.#.#.#####.#.#.##.#',  # row 17
    '#....#...#...#......#',  # row 18
    '#.######.#.######...#',  # row 19
    '#...................#',   # row 20
    '#.##.##.###.##.##...#',  # row 21
    '#####################',  # row 22
]

# Redefine with exactly 21 columns, 23 rows
MAZE_RAW = """\
#####################
#........#..........#
#.##.###.#.###.##.#.#
#o##.###.#.###.##.#o#
#...................#
#.##.#.#####.#.##..#
#....#...#...#.....#
####.###.#.###.#####
####.#.........#####
####.#.#GGG###.#####
.........GGG.......
####.#.#######.#####
####.#.........#####
####.#.#####.#.#####
#..........P........#
#.##.###.#.###.##...#
#o.#.....#.....#...o#
##.#.#.#####.#.#.##.#
#....#...#...#......#
#.######.#.######...#
#...................#
#.##.##.###.##.##...#
#####################"""

# Ensure each row is exactly COLS wide
def _build_maze():
    rows = []
    for line in MAZE_RAW.strip().split('\n'):
        if len(line) < COLS:
            line = line + '#' * (COLS - len(line))
        rows.append(line[:COLS])
    # pad to ROWS if needed
    while len(rows) < ROWS:
        rows.append('#' * COLS)
    return rows[:ROWS]

MAZE_DEF = _build_maze()

# Directions
UP    = ( 0, -1)
DOWN  = ( 0,  1)
LEFT  = (-1,  0)
RIGHT = ( 1,  0)
DIRS  = [UP, DOWN, LEFT, RIGHT]


class Maze:
    def __init__(self):
        self.grid  = [list(row) for row in MAZE_DEF]
        self.dots  = set()
        self.power = set()
        self.pac_start = (10, 14)
        self.ghost_spawns = []

        for r, row in enumerate(self.grid):
            for c, ch in enumerate(row):
                if ch == '.':
                    self.dots.add((c, r))
                elif ch == 'o':
                    self.power.add((c, r))
                elif ch == 'P':
                    self.pac_start = (c, r)
                    self.grid[r][c] = ' '
                elif ch == 'G':
                    self.ghost_spawns.append((c, r))
                    self.grid[r][c] = ' '

        if not self.ghost_spawns:
            self.ghost_spawns = [(10, 10), (10, 9), (9, 10), (11, 10)]

        self.total_dots = len(self.dots) + len(self.power)

    def is_wall(self, cx, cy):
        if cx < 0 or cx >= COLS or cy < 0 or cy >= ROWS:
            return True
        return self.grid[cy][cx] == '#'

    def eat(self, cx, cy):
        pos = (cx, cy)
        if pos in self.dots:
            self.dots.discard(pos)
            return 'dot'
        if pos in self.power:
            self.power.discard(pos)
            return 'power'
        return None

    def draw(self, surf):
        for r in range(ROWS):
            for c in range(COLS):
                ch = self.grid[r][c]
                rx = c * CELL
                ry = r * CELL
                if ch == '#':
                    pygame.draw.rect(surf, WALL_C, (rx, ry, CELL, CELL))
                    pygame.draw.rect(surf, WALL_E, (rx, ry, CELL, CELL), 1)

        # Dots
        for (c, r) in self.dots:
            cx = c * CELL + CELL // 2
            cy = r * CELL + CELL // 2
            pygame.draw.circle(surf, DOT_C, (cx, cy), 3)

        # Power pellets
        t = pygame.time.get_ticks()
        for (c, r) in self.power:
            cx = c * CELL + CELL // 2
            cy = r * CELL + CELL // 2
            r2 = 7 + int(math.sin(t * 0.006) * 2)
            pygame.draw.circle(surf, PELLET_C, (cx, cy), r2)


class PacMan:
    SPEED = 0.13  # cells per frame

    def __init__(self, start):
        self.cx   = float(start[0])
        self.cy   = float(start[1])
        self.dir  = RIGHT
        self.next_dir = RIGHT
        self.alive = True
        self.mouth = 0.0
        self.mouth_dir = 1

    def set_dir(self, d):
        self.next_dir = d

    def update(self, maze):
        # Try to turn
        nx = self.cx + self.next_dir[0]
        ny = self.cy + self.next_dir[1]
        if not maze.is_wall(round(nx), round(ny)):
            self.dir = self.next_dir

        nx = self.cx + self.dir[0] * self.SPEED
        ny = self.cy + self.dir[1] * self.SPEED

        # Tunnel wrap
        if nx < -0.5:
            nx = COLS - 0.5
        elif nx >= COLS:
            nx = -0.5

        if not maze.is_wall(round(nx), round(ny)):
            self.cx, self.cy = nx, ny

        # Mouth animation
        self.mouth += 0.15 * self.mouth_dir
        if self.mouth >= 1.0 or self.mouth <= 0.0:
            self.mouth_dir *= -1

    def draw(self, surf):
        cx = int(self.cx * CELL + CELL // 2)
        cy = int(self.cy * CELL + CELL // 2)
        r  = CELL // 2 - 2

        angle_map = {RIGHT: 0, LEFT: 180, UP: 90, DOWN: 270}
        base_angle = angle_map.get(self.dir, 0)
        mouth_deg  = int(30 * self.mouth)

        start_a = math.radians(base_angle + mouth_deg)
        end_a   = math.radians(base_angle + 360 - mouth_deg)

        points = [(cx, cy)]
        steps  = 36
        for i in range(steps + 1):
            a = start_a + (end_a - start_a) * i / steps
            points.append((cx + r * math.cos(a), cy - r * math.sin(a)))

        pygame.draw.polygon(surf, PACMAN_C, points)

    def grid_pos(self):
        return (round(self.cx), round(self.cy))


class Ghost:
    SPEED_NORMAL = 0.10
    SPEED_FRIGHT = 0.055
    SPEED_SLOW   = 0.045
    FRIGHT_TIME  = 7000  # ms

    def __init__(self, idx, start):
        self.idx      = idx
        self.cx       = float(start[0])
        self.cy       = float(start[1])
        self.dir      = random.choice(DIRS)
        self.color    = GHOST_COLS[idx % len(GHOST_COLS)]
        self.fright   = False
        self.fright_t = 0
        self.eaten    = False
        self.eye_dir  = RIGHT

    def frighten(self):
        self.fright   = True
        self.fright_t = pygame.time.get_ticks()

    def update(self, maze, pacman_pos, slow):
        now = pygame.time.get_ticks()
        if self.fright and now - self.fright_t > self.FRIGHT_TIME:
            self.fright = False

        speed = self.SPEED_SLOW if (slow or self.fright) else self.SPEED_NORMAL
        if self.eaten:
            speed = self.SPEED_NORMAL * 2

        # Try to move in current direction; else choose new
        def can_go(d):
            nx = self.cx + d[0]
            ny = self.cy + d[1]
            return not maze.is_wall(round(nx), round(ny))

        opposite = (-self.dir[0], -self.dir[1])
        choices  = [d for d in DIRS if d != opposite and can_go(d)]

        if not can_go(self.dir):
            if choices:
                if self.fright:
                    self.dir = random.choice(choices)
                else:
                    # Simple chase / scatter
                    if self.idx == 0:  # Blinky: chase
                        best = min(choices, key=lambda d: (
                            (self.cx + d[0] - pacman_pos[0]) ** 2 +
                            (self.cy + d[1] - pacman_pos[1]) ** 2
                        ))
                    else:
                        best = random.choice(choices)
                    self.dir = best

        nx = self.cx + self.dir[0] * speed
        ny = self.cy + self.dir[1] * speed

        # Tunnel
        if nx < -0.5:   nx = COLS - 0.5
        elif nx >= COLS: nx = -0.5

        if not maze.is_wall(round(nx), round(ny)):
            self.cx, self.cy = nx, ny

        self.eye_dir = self.dir

    def draw(self, surf):
        cx = int(self.cx * CELL + CELL // 2)
        cy = int(self.cy * CELL + CELL // 2)
        r  = CELL // 2 - 2
        t  = pygame.time.get_ticks()

        if self.fright:
            elapsed = t - self.fright_t
            blink   = elapsed > self.FRIGHT_TIME - 2000 and (t // 250) % 2 == 0
            color   = FRIGHT_BLINK if blink else FRIGHT_C
        else:
            color = self.color

        # Body
        body_rect = pygame.Rect(cx - r, cy - r, r * 2, r * 2)
        pygame.draw.ellipse(surf, color, body_rect)
        legs_rect  = pygame.Rect(cx - r, cy, r * 2, r)
        pygame.draw.rect(surf, color, legs_rect)
        # Wavy bottom
        wave_pts = []
        for i in range(5):
            wx = cx - r + i * (r // 2)
            wy = cy + r + (4 if i % 2 == 0 else 0)
            wave_pts.append((wx, wy))
        wave_pts.append((cx + r, cy + r))
        wave_pts.append((cx + r, cy))
        wave_pts.append((cx - r, cy))
        pygame.draw.polygon(surf, color, wave_pts)

        if not self.fright:
            # Eyes
            eye_map = {RIGHT:(3,-4), LEFT:(-3,-4), UP:(0,-5), DOWN:(0,-2)}
            ex, ey  = eye_map.get(self.eye_dir, (0, -4))
            pygame.draw.circle(surf, (255, 255, 255), (cx - 4, cy - 4), 4)
            pygame.draw.circle(surf, (255, 255, 255), (cx + 4, cy - 4), 4)
            pygame.draw.circle(surf, (30, 100, 200),  (cx - 4 + ex, cy - 4 + ey), 2)
            pygame.draw.circle(surf, (30, 100, 200),  (cx + 4 + ex, cy - 4 + ey), 2)

    def grid_pos(self):
        return (round(self.cx), round(self.cy))


def draw_hud(surf, score, lives, high, level, font, small_font):
    pygame.draw.rect(surf, HUD_C, (0, ROWS * CELL, W, 64))
    pygame.draw.line(surf, WALL_C, (0, ROWS * CELL), (W, ROWS * CELL), 2)
    t = font.render(f'{score}', True, TEXT_C)
    surf.blit(t, (14, ROWS * CELL + 8))
    s = small_font.render(f'Best:{high}  Lv:{level}', True, (150, 150, 170))
    surf.blit(s, (14, ROWS * CELL + 38))
    # Lives
    for i in range(lives):
        cx = W - 20 - i * 22
        cy = ROWS * CELL + 32
        pts = [(cx, cy), (cx + 9, cy - 10), (cx - 9, cy - 10)]
        pygame.draw.polygon(surf, PACMAN_C, pts)
        pygame.draw.circle(surf, PACMAN_C, (cx, cy - 10), 9)


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(TITLE)
    clock  = pygame.time.Clock()

    font      = pygame.font.SysFont('Consolas', 24, bold=True)
    small_fnt = pygame.font.SysFont('Consolas', 14)
    big_font  = pygame.font.SysFont('Consolas', 36, bold=True)

    high_score = 0

    DIR_KEYS = {
        pygame.K_LEFT:  LEFT,
        pygame.K_RIGHT: RIGHT,
        pygame.K_UP:    UP,
        pygame.K_DOWN:  DOWN,
    }

    while True:
        # ── Init game ─────────────────────────────────────────────────────────
        maze   = Maze()
        pac    = PacMan(maze.pac_start)
        ghosts = [Ghost(i, maze.ghost_spawns[i % len(maze.ghost_spawns)])
                  for i in range(4)]

        score  = 0
        lives  = 3
        level  = 1
        paused = False
        game_over = False
        win       = False
        slow_ghosts = False

        # ── Start screen ──────────────────────────────────────────────────────
        screen.fill(BG)
        maze.draw(screen)
        draw_hud(screen, score, lives, high_score, level, font, small_fnt)
        veil = pygame.Surface((W, ROWS * CELL), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 180))
        screen.blit(veil, (0, 0))
        t1 = big_font.render('PAC-MAN', True, PACMAN_C)
        t2 = small_fnt.render('Tilt head to move  |  FacePlay', True, TEXT_C)
        screen.blit(t1, (W // 2 - t1.get_width() // 2, ROWS * CELL // 2 - 40))
        screen.blit(t2, (W // 2 - t2.get_width() // 2, ROWS * CELL // 2 + 10))
        pygame.display.flip()

        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE or ev.key == pygame.K_q:
                        pygame.quit(); sys.exit()
                    if ev.key in DIR_KEYS:
                        pac.set_dir(DIR_KEYS[ev.key])
                        waiting = False
            clock.tick(30)

        frame = 0

        # ── Main loop ─────────────────────────────────────────────────────────
        while not game_over and not win:
            keys_pressed = pygame.key.get_pressed()
            slow_ghosts  = keys_pressed[pygame.K_g]

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_q or ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_p:
                        paused = not paused
                    if ev.key in DIR_KEYS:
                        pac.set_dir(DIR_KEYS[ev.key])

            if paused:
                veil = pygame.Surface((W, ROWS * CELL), pygame.SRCALPHA)
                veil.fill((0, 0, 0, 130))
                screen.blit(veil, (0, 0))
                pt = font.render('PAUSED', True, (255, 200, 50))
                screen.blit(pt, (W // 2 - pt.get_width() // 2, ROWS * CELL // 2))
                pygame.display.flip()
                clock.tick(20)
                continue

            frame += 1

            # Update
            pac.update(maze)
            for g in ghosts:
                g.update(maze, pac.grid_pos(), slow_ghosts)

            # Eat dots
            result = maze.eat(*pac.grid_pos())
            if result == 'dot':
                score += 10
            elif result == 'power':
                score += 50
                for g in ghosts:
                    g.frighten()

            # Ghost collision
            for g in ghosts:
                if g.grid_pos() == pac.grid_pos():
                    if g.fright:
                        score += 200
                        g.eaten = True
                        g.fright = False
                        g.cx = float(maze.ghost_spawns[0][0])
                        g.cy = float(maze.ghost_spawns[0][1])
                    elif not g.eaten:
                        lives -= 1
                        if lives <= 0:
                            game_over = True
                        else:
                            pac.cx = float(maze.pac_start[0])
                            pac.cy = float(maze.pac_start[1])
                            pac.dir = RIGHT
                            pygame.time.wait(800)

            # Win check
            if not maze.dots and not maze.power:
                win = True

            # Draw
            screen.fill(BG)
            maze.draw(screen)
            pac.draw(screen)
            for g in ghosts:
                g.draw(screen)
            draw_hud(screen, score, lives, high_score, level, font, small_fnt)

            if slow_ghosts:
                slw = small_fnt.render('SLOW GHOSTS', True, (100, 200, 255))
                screen.blit(slw, (W // 2 - slw.get_width() // 2, 8))

            pygame.display.flip()
            clock.tick(FPS)

        # ── End screen ────────────────────────────────────────────────────────
        high_score = max(high_score, score)

        veil = pygame.Surface((W, ROWS * CELL), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 180))
        screen.blit(veil, (0, 0))

        if win:
            msg = big_font.render('YOU WIN!', True, (100, 255, 100))
        else:
            msg = big_font.render('GAME OVER', True, (255, 80, 80))

        sub  = small_fnt.render(f'Score: {score}   Best: {high_score}', True, TEXT_C)
        hint = small_fnt.render('Blink / press R to restart   Q to quit', True, (190, 190, 210))
        screen.blit(msg,  (W // 2 - msg.get_width()  // 2, ROWS * CELL // 2 - 50))
        screen.blit(sub,  (W // 2 - sub.get_width()  // 2, ROWS * CELL // 2))
        screen.blit(hint, (W // 2 - hint.get_width() // 2, ROWS * CELL // 2 + 35))
        draw_hud(screen, score, lives, high_score, level, font, small_fnt)
        pygame.display.flip()

        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_q, pygame.K_ESCAPE):
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_r:
                        waiting = False
            clock.tick(20)


if __name__ == '__main__':
    main()
