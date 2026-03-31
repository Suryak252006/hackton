"""
og-snake.py — OG Snake for FacePlay
Controls (sent by main.py):
  Arrow keys  — change direction
  D           — dash burst (temporary speed increase)
  S (hold)    — slow motion
  P           — pause / resume
"""

import pygame
import sys
import random
import time

# ── Constants ────────────────────────────────────────────────────────────────
TITLE        = 'FacePlay — OG Snake'
CELL         = 24
COLS         = 28
ROWS         = 22
W            = COLS * CELL
H            = ROWS * CELL + 60   # extra strip for HUD

FPS_SLOWEST  = 5   # initial slow speed
FPS_NORMAL   = 9   # medium speed
FPS_FAST     = 14  # fast speed
FPS_SLOW     = 4
FPS_DASH     = 20
DASH_FRAMES  = 8     # how many frames the dash lasts

# Colours
BG           = (10,  14,  26)
GRID_C       = (20,  26,  44)
SNAKE_HEAD   = (50,  230, 120)
SNAKE_BODY   = (30,  170,  80)
FOOD_C       = (240,  80,  60)
PELLET_C     = (240, 200,  40)
TEXT_C       = (220, 220, 220)
HUD_C        = (18,  24,  42)
WALL_C       = (40,  50,  80)

DIR_MAP = {
    pygame.K_LEFT:  (-1,  0),
    pygame.K_RIGHT: ( 1,  0),
    pygame.K_UP:    ( 0, -1),
    pygame.K_DOWN:  ( 0,  1),
}
OPPOSITE = {(-1,0):(1,0),(1,0):(-1,0),(0,-1):(0,1),(0,1):(0,-1)}


def draw_rounded_rect(surf, color, rect, r=6):
    pygame.draw.rect(surf, color, rect, border_radius=r)


class Snake:
    def __init__(self):
        cx, cy = COLS // 2, ROWS // 2
        self.body  = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
        self.dir   = (1, 0)
        self.grow  = 0
        self.alive = True

    def set_dir(self, d):
        if d != OPPOSITE.get(self.dir):
            self.dir = d

    def step(self):
        hx, hy = self.body[0]
        nx, ny = hx + self.dir[0], hy + self.dir[1]
        # wall wrap
        nx %= COLS
        ny %= ROWS
        if (nx, ny) in self.body[1:]:
            self.alive = False
            return
        self.body.insert(0, (nx, ny))
        if self.grow > 0:
            self.grow -= 1
        else:
            self.body.pop()


def spawn_food(snake_body, existing):
    occupied = set(snake_body) | set(existing)
    while True:
        pos = (random.randint(0, COLS - 1), random.randint(0, ROWS - 1))
        if pos not in occupied:
            return pos


def draw_grid(surf):
    for x in range(0, W, CELL):
        pygame.draw.line(surf, GRID_C, (x, 0), (x, H - 60))
    for y in range(0, H - 60, CELL):
        pygame.draw.line(surf, GRID_C, (0, y), (W, y))


def draw_snake(surf, snake):
    for i, (cx, cy) in enumerate(snake.body):
        rect = pygame.Rect(cx * CELL + 1, cy * CELL + 1, CELL - 2, CELL - 2)
        color = SNAKE_HEAD if i == 0 else SNAKE_BODY
        draw_rounded_rect(surf, color, rect, 5)
        if i == 0:
            # Eyes
            ex = cx * CELL + CELL // 2
            ey = cy * CELL + CELL // 2
            pygame.draw.circle(surf, (10, 10, 10), (ex - 4, ey - 3), 3)
            pygame.draw.circle(surf, (10, 10, 10), (ex + 4, ey - 3), 3)
            pygame.draw.circle(surf, (255, 255, 255), (ex - 3, ey - 4), 1)
            pygame.draw.circle(surf, (255, 255, 255), (ex + 5, ey - 4), 1)


def draw_hud(surf, score, high, slow, dash, paused, font, small_font):
    hud_rect = pygame.Rect(0, H - 60, W, 60)
    pygame.draw.rect(surf, HUD_C, hud_rect)
    pygame.draw.line(surf, WALL_C, (0, H - 60), (W, H - 60), 2)

    txt = font.render(f'Score: {score}', True, TEXT_C)
    surf.blit(txt, (14, H - 48))
    txt2 = small_font.render(f'Best: {high}', True, (140, 140, 160))
    surf.blit(txt2, (14, H - 22))

    if slow:
        label = small_font.render('SLOW', True, (100, 200, 255))
        surf.blit(label, (W // 2 - 20, H - 48))
    if dash:
        label = small_font.render('DASH!', True, (255, 200, 50))
        surf.blit(label, (W // 2 - 22, H - 22))
    if paused:
        pt = font.render('PAUSED', True, (255, 180, 50))
        surf.blit(pt, (W - 120, H - 48))


def draw_overlay(surf, font, small_font, title, sub):
    veil = pygame.Surface((W, H - 60), pygame.SRCALPHA)
    veil.fill((0, 0, 0, 160))
    surf.blit(veil, (0, 0))
    t = font.render(title, True, (255, 255, 255))
    surf.blit(t, (W // 2 - t.get_width() // 2, (H - 60) // 2 - 30))
    s = small_font.render(sub, True, (180, 180, 200))
    surf.blit(s, (W // 2 - s.get_width() // 2, (H - 60) // 2 + 10))


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(TITLE)
    clock  = pygame.time.Clock()

    font       = pygame.font.SysFont('Consolas', 22, bold=True)
    small_font = pygame.font.SysFont('Consolas', 15)

    high_score = 0

    # ── Game loop ────────────────────────────────────────────────────────────
    while True:
        snake  = Snake()
        food   = spawn_food(snake.body, [])
        pellet = spawn_food(snake.body, [food])

        score      = 0
        paused     = False
        slow_mode  = False
        dash_count = 0
        pending_dir = None

        # start screen
        screen.fill(BG)
        draw_overlay(screen, font, small_font,
                     'OG SNAKE', 'Tilt head to move — FacePlay')
        pygame.display.flip()
        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key in DIR_MAP:
                        pending_dir = DIR_MAP[ev.key]
                        waiting = False
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()

        if pending_dir:
            snake.set_dir(pending_dir)

        game_over = False

        while not game_over:
            # ── Input ─────────────────────────────────────────────────────
            keys = pygame.key.get_pressed()
            slow_mode  = keys[pygame.K_s]
            new_dash   = keys[pygame.K_d]

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_p:
                        paused = not paused
                    if ev.key in DIR_MAP and not paused:
                        snake.set_dir(DIR_MAP[ev.key])
                    if ev.key == pygame.K_d and dash_count == 0:
                        dash_count = DASH_FRAMES

            if dash_count > 0:
                dash_count -= 1

            if paused:
                screen.fill(BG)
                draw_grid(screen)
                draw_snake(screen, snake)
                pygame.draw.rect(screen, FOOD_C,
                                 (food[0] * CELL + 3, food[1] * CELL + 3,
                                  CELL - 6, CELL - 6))
                draw_hud(screen, score, high_score, slow_mode, dash_count > 0,
                         True, font, small_font)
                draw_overlay(screen, font, small_font, 'PAUSED',
                             '"resume" or P to continue')
                pygame.display.flip()
                clock.tick(10)
                continue

            # ── Update ────────────────────────────────────────────────────
            snake.step()

            if not snake.alive:
                game_over = True
                break

            # Food
            if snake.body[0] == food:
                score  += 10
                snake.grow += 3
                food = spawn_food(snake.body, [pellet])

            # Power pellet
            if snake.body[0] == pellet:
                score  += 25
                snake.grow += 5
                pellet = spawn_food(snake.body, [food])

            # ── Draw ──────────────────────────────────────────────────────
            screen.fill(BG)
            draw_grid(screen)

            pygame.draw.rect(screen, FOOD_C,
                             (food[0] * CELL + 3, food[1] * CELL + 3,
                              CELL - 6, CELL - 6))
            pygame.draw.rect(screen, PELLET_C,
                             (pellet[0] * CELL + 2, pellet[1] * CELL + 2,
                              CELL - 4, CELL - 4), border_radius=4)

            draw_snake(screen, snake)
            draw_hud(screen, score, high_score, slow_mode,
                     dash_count > 0, False, font, small_font)

            pygame.display.flip()

            # ── Tick ──────────────────────────────────────────────────────
            # Speed progression by score
            if score < 50:
                base_fps = FPS_SLOWEST
            elif score < 100:
                base_fps = FPS_NORMAL
            else:
                base_fps = FPS_FAST

            fps = FPS_SLOW if slow_mode else (FPS_DASH if dash_count > 0 else base_fps)
            clock.tick(fps)

        # ── Game over ─────────────────────────────────────────────────────
        high_score = max(high_score, score)
        screen.fill(BG)
        draw_grid(screen)
        draw_hud(screen, score, high_score, False, False, False, font, small_font)
        draw_overlay(screen, font, small_font,
                     f'GAME OVER — Score: {score}',
                     'Blink or press any arrow to play again  |  ESC to quit')
        pygame.display.flip()

        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key in (pygame.K_LEFT, pygame.K_RIGHT,
                                  pygame.K_UP, pygame.K_DOWN, pygame.K_r):
                        waiting = False
            clock.tick(10)


if __name__ == '__main__':
    main()
