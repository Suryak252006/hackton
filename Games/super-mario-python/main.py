"""
super-mario/main.py — Super Mario Platformer for FacePlay
Controls (sent by main.py):
  LEFT / RIGHT  — run
  UP            — jump (hold for higher jump)
  LSHIFT        — run boost
  P             — pause / resume
"""

import pygame
import sys
import random
import math

TITLE   = 'FacePlay — Super Mario'
W, H    = 800, 500
FPS     = 60
GRAVITY = 0.55
JUMP_V  = -13.0
RUN_ACC = 0.7
MAX_SPD = 5.0
MAX_SPD_BOOST = 8.0
FRICTION= 0.8

# Colours
SKY     = (100, 149, 237)
GROUND_C= (139, 90, 43)
GRASS_C = (34, 139, 34)
BRICK_C = (178, 100, 40)
BRICK_LN= (140, 70, 20)
COIN_C  = (255, 215, 0)
HUD_C   = (0, 0, 0)
TEXT_C  = (255, 255, 255)
ENEMY_C = (160, 82, 45)
ENEMY_E = (100, 40, 10)
MARIO_R = (220, 60, 30)
MARIO_S = (60, 140, 255)
MARIO_F = (240, 190, 140)
FLAG_C  = (50, 200, 80)

TILE    = 32


class Platform:
    def __init__(self, x, y, w, h=TILE, color=BRICK_C, solid=True):
        self.rect  = pygame.Rect(x, y, w, h)
        self.color = color
        self.solid = solid

    def draw(self, surf, cam_x):
        rx = self.rect.x - cam_x
        if rx > W + 50 or rx < -self.rect.width - 50:
            return
        r = pygame.Rect(rx, self.rect.y, self.rect.width, self.rect.height)
        pygame.draw.rect(surf, self.color, r)
        if self.color == BRICK_C:
            # Brick lines
            for bx in range(0, self.rect.width, TILE):
                pygame.draw.line(surf, BRICK_LN, (rx + bx, self.rect.y),
                                 (rx + bx, self.rect.y + self.rect.height), 2)
            pygame.draw.line(surf, BRICK_LN,
                             (rx, self.rect.y + self.rect.height // 2),
                             (rx + self.rect.width, self.rect.y + self.rect.height // 2), 2)
        elif self.color == GRASS_C or self.color == GROUND_C:
            pygame.draw.rect(surf, GRASS_C, (rx, self.rect.y, self.rect.width, 10))


class Coin:
    def __init__(self, x, y):
        self.rect     = pygame.Rect(x + TILE // 4, y, TILE // 2, TILE)
        self.collected= False
        self.t        = 0

    def update(self):
        self.t += 1

    def draw(self, surf, cam_x):
        if self.collected:
            return
        rx = self.rect.x - cam_x
        bob = int(math.sin(self.t * 0.1) * 3)
        pygame.draw.circle(surf, COIN_C, (rx + TILE // 4, self.rect.y + TILE // 2 + bob), 8)
        pygame.draw.circle(surf, (255, 240, 100), (rx + TILE // 4 - 2, self.rect.y + TILE // 2 + bob - 2), 4)


class Goomba:
    SPEED = 1.2

    def __init__(self, x, y):
        self.rect   = pygame.Rect(x, y, TILE - 4, TILE - 4)
        self.vx     = -self.SPEED
        self.vy     = 0.0
        self.alive  = True
        self.dead_t = 0
        self.on_ground = False

    def update(self, platforms):
        if not self.alive:
            self.dead_t += 1
            return

        self.vy += GRAVITY
        self.rect.x += int(self.vx)
        self.rect.y += int(self.vy)

        self.on_ground = False
        for plat in platforms:
            if self.rect.colliderect(plat.rect) and plat.solid:
                if self.vy > 0 and self.rect.bottom - int(self.vy) <= plat.rect.top + 4:
                    self.rect.bottom = plat.rect.top
                    self.vy = 0
                    self.on_ground = True
                else:
                    self.vx *= -1

        # Fall off screen
        if self.rect.y > H + 100:
            self.alive = False

    def draw(self, surf, cam_x):
        if not self.alive:
            return
        rx = self.rect.x - cam_x
        if abs(rx) > W + 50:
            return
        r  = pygame.Rect(rx, self.rect.y, self.rect.width, self.rect.height)
        # Body
        pygame.draw.ellipse(surf, ENEMY_C, r)
        pygame.draw.ellipse(surf, ENEMY_E, r, 2)
        # Feet
        pygame.draw.ellipse(surf, (80, 40, 10),
                            (rx - 4, self.rect.bottom - 6, 12, 8))
        pygame.draw.ellipse(surf, (80, 40, 10),
                            (rx + self.rect.width - 8, self.rect.bottom - 6, 12, 8))
        # Eyes
        pygame.draw.circle(surf, (255, 255, 255), (rx + 8, self.rect.y + 9), 5)
        pygame.draw.circle(surf, (255, 255, 255), (rx + self.rect.width - 8, self.rect.y + 9), 5)
        pygame.draw.circle(surf, (20, 20, 20), (rx + 7, self.rect.y + 10), 3)
        pygame.draw.circle(surf, (20, 20, 20), (rx + self.rect.width - 9, self.rect.y + 10), 3)
        # Eyebrows (angry)
        pygame.draw.line(surf, (20, 20, 20), (rx + 4, self.rect.y + 5),
                         (rx + 12, self.rect.y + 8), 2)
        pygame.draw.line(surf, (20, 20, 20), (rx + self.rect.width - 4, self.rect.y + 5),
                         (rx + self.rect.width - 12, self.rect.y + 8), 2)


class Mario:
    def __init__(self, x, y):
        self.rect       = pygame.Rect(x, y, 26, 36)
        self.vx         = 0.0
        self.vy         = 0.0
        self.on_ground  = False
        self.alive      = True
        self.facing     = 1   # 1=right, -1=left
        self.jump_hold  = 0   # frames still holding jump
        self.t          = 0

    def update(self, platforms, keys, boosted):
        self.t += 1
        max_spd = MAX_SPD_BOOST if boosted else MAX_SPD

        # Horizontal
        if keys[pygame.K_LEFT]:
            self.vx -= RUN_ACC
            self.facing = -1
        elif keys[pygame.K_RIGHT]:
            self.vx += RUN_ACC
            self.facing = 1
        else:
            self.vx *= FRICTION

        self.vx = max(-max_spd, min(max_spd, self.vx))

        # Jump
        if keys[pygame.K_UP]:
            if self.on_ground:
                self.vy = JUMP_V
                self.on_ground = False
                self.jump_hold = 12
            elif self.jump_hold > 0:
                self.vy -= 0.6
                self.jump_hold -= 1
        else:
            self.jump_hold = 0

        self.vy += GRAVITY
        self.vy  = min(self.vy, 18)  # terminal velocity

        # Move X
        self.rect.x += int(self.vx)
        for plat in platforms:
            if self.rect.colliderect(plat.rect) and plat.solid:
                if self.vx > 0:
                    self.rect.right = plat.rect.left
                else:
                    self.rect.left  = plat.rect.right
                self.vx = 0

        # Move Y
        self.on_ground = False
        self.rect.y += int(self.vy)
        for plat in platforms:
            if self.rect.colliderect(plat.rect) and plat.solid:
                if self.vy > 0:
                    self.rect.bottom = plat.rect.top
                    self.vy = 0
                    self.on_ground = True
                elif self.vy < 0:
                    self.rect.top = plat.rect.bottom
                    self.vy = 0

        # Clamp left
        if self.rect.x < 0:
            self.rect.x = 0
            self.vx = 0

        # Fall
        if self.rect.y > H + 80:
            self.alive = False

    def draw(self, surf, cam_x):
        rx = self.rect.x - cam_x
        ry = self.rect.y
        f  = self.facing

        walk_frame = (self.t // 6) % 2 if abs(self.vx) > 0.5 else 0

        # Cap (red)
        pygame.draw.rect(surf, MARIO_R, (rx - 2, ry, 30, 12), border_radius=4)
        pygame.draw.rect(surf, MARIO_R, (rx + 2, ry - 8, 22, 10), border_radius=3)

        # Head (skin)
        pygame.draw.rect(surf, MARIO_F, (rx + 2, ry + 4, 22, 14), border_radius=3)

        # Eyes + moustache
        pygame.draw.circle(surf, (30, 30, 30), (rx + (17 if f > 0 else 9), ry + 9), 3)
        pygame.draw.rect(surf, (80, 40, 10), (rx + 6, ry + 15, 14, 4), border_radius=2)

        # Body (overalls)
        pygame.draw.rect(surf, MARIO_S, (rx + 2, ry + 18, 22, 14), border_radius=3)

        # Buttons
        pygame.draw.circle(surf, (255, 200, 50), (rx + 9, ry + 22), 2)
        pygame.draw.circle(surf, (255, 200, 50), (rx + 17, ry + 22), 2)

        # Legs
        leg_y = ry + 32
        if walk_frame == 0:
            pygame.draw.rect(surf, MARIO_R, (rx + 2, leg_y, 9, 8), border_radius=2)
            pygame.draw.rect(surf, MARIO_R, (rx + 15, leg_y - 3, 9, 11), border_radius=2)
        else:
            pygame.draw.rect(surf, MARIO_R, (rx + 2, leg_y - 3, 9, 11), border_radius=2)
            pygame.draw.rect(surf, MARIO_R, (rx + 15, leg_y, 9, 8), border_radius=2)

        # Arms
        pygame.draw.rect(surf, MARIO_S, (rx - 4, ry + 18, 8, 10), border_radius=3)
        pygame.draw.rect(surf, MARIO_S, (rx + 22, ry + 18, 8, 10), border_radius=3)


def build_level():
    level_w = 4800
    plats   = []
    coins   = []
    goombas = []

    # Ground
    plats.append(Platform(0, H - TILE, level_w, TILE * 3, GROUND_C))
    # Gaps
    plats.append(Platform(600, H - TILE, 200, TILE * 3, BG))  # fake gap — override with sky
    # Actually just make gaps by using sky-colored tiles placed on top... 
    # Simpler: just don't place ground in gap areas.

    # Elevated platforms
    platform_data = [
        (200, H - 3 * TILE, 3, BRICK_C),
        (400, H - 4 * TILE, 4, BRICK_C),
        (650, H - 3 * TILE, 3, BRICK_C),
        (900, H - 5 * TILE, 5, BRICK_C),
        (1100, H - 3 * TILE, 3, BRICK_C),
        (1350, H - 4 * TILE, 4, BRICK_C),
        (1600, H - 6 * TILE, 3, BRICK_C),
        (1800, H - 4 * TILE, 5, BRICK_C),
        (2100, H - 3 * TILE, 3, BRICK_C),
        (2300, H - 5 * TILE, 4, BRICK_C),
        (2600, H - 3 * TILE, 3, BRICK_C),
        (2900, H - 6 * TILE, 5, BRICK_C),
        (3200, H - 4 * TILE, 4, BRICK_C),
        (3500, H - 3 * TILE, 3, BRICK_C),
        (3800, H - 5 * TILE, 5, BRICK_C),
        (4100, H - 3 * TILE, 4, BRICK_C),
        (4400, H - 4 * TILE, 3, BRICK_C),
    ]
    for (px, py, count, col) in platform_data:
        plats.append(Platform(px, py, count * TILE, TILE, col))
        for i in range(count):
            coins.append(Coin(px + i * TILE, py - TILE))

    # Goombas
    goomba_xs = [350, 700, 1050, 1450, 1850, 2200, 2700, 3100, 3600, 4000, 4300]
    for gx in goomba_xs:
        goombas.append(Goomba(gx, H - TILE - TILE + 4))

    # Finish flag
    flag_x = level_w - 200
    plats.append(Platform(flag_x, H - 8 * TILE, TILE // 4, 7 * TILE, (100, 80, 50)))

    return plats, coins, goombas, level_w, flag_x


def draw_background(surf, cam_x):
    surf.fill(SKY)
    # Clouds
    cloud_positions = [(100, 60), (300, 40), (600, 70), (900, 50), (1200, 65),
                       (1500, 45), (1800, 70), (2100, 55), (2500, 40), (3000, 65)]
    for (bx, by) in cloud_positions:
        cx = (bx - cam_x * 0.3) % (W + 200) - 100
        pygame.draw.ellipse(surf, (255, 255, 255), (int(cx), by, 90, 40))
        pygame.draw.ellipse(surf, (255, 255, 255), (int(cx) + 20, by - 20, 60, 40))
        pygame.draw.ellipse(surf, (255, 255, 255), (int(cx) - 10, by + 5, 50, 30))


def draw_hud(surf, score, lives, coins_collected, paused, font, small_font):
    pygame.draw.rect(surf, (0, 0, 0, 200), (0, 0, W, 36))
    pygame.draw.line(surf, (40, 40, 60), (0, 36), (W, 36))

    t1 = font.render(f'Score: {score}', True, TEXT_C)
    t2 = font.render(f'Coins: {coins_collected}', True, COIN_C)
    surf.blit(t1, (12, 6))
    surf.blit(t2, (W // 2 - t2.get_width() // 2, 6))

    for i in range(lives):
        lx = W - 30 - i * 28
        pygame.draw.rect(surf, MARIO_R, (lx, 6, 20, 26), border_radius=3)
        pygame.draw.circle(surf, MARIO_F, (lx + 10, 14), 8)

    if paused:
        pt = font.render('PAUSED', True, (255, 200, 50))
        surf.blit(pt, (W - 200, 6))


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    font      = pygame.font.SysFont('Consolas', 20, bold=True)
    small_fnt = pygame.font.SysFont('Consolas', 15)
    big_fnt   = pygame.font.SysFont('Consolas', 36, bold=True)

    high_score = 0

    while True:
        platforms, coins, goombas, level_w, flag_x = build_level()
        mario  = Mario(80, H - 4 * TILE)
        cam_x  = 0.0
        score  = 0
        lives  = 3
        coins_collected = 0
        paused = False
        complete = False
        dead = False

        # ── Start screen ──────────────────────────────────────────────────────
        draw_background(screen, 0)
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 160))
        screen.blit(veil, (0, 0))
        t1 = big_fnt.render('SUPER MARIO', True, MARIO_R)
        t2 = small_fnt.render('Tilt head left/right to run  |  Raise brows to jump', True, TEXT_C)
        screen.blit(t1, (W // 2 - t1.get_width() // 2, H // 2 - 60))
        screen.blit(t2, (W // 2 - t2.get_width() // 2, H // 2))
        pygame.display.flip()

        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE: pygame.quit(); sys.exit()
                    if ev.key in (pygame.K_LEFT, pygame.K_RIGHT,
                                  pygame.K_UP, pygame.K_SPACE):
                        waiting = False
            clock.tick(30)

        # ── Game loop ─────────────────────────────────────────────────────────
        while not dead and not complete:
            keys    = pygame.key.get_pressed()
            boosted = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE: pygame.quit(); sys.exit()
                    if ev.key == pygame.K_p:
                        paused = not paused

            if paused:
                draw_background(screen, int(cam_x))
                for p in platforms:
                    p.draw(screen, int(cam_x))
                mario.draw(screen, int(cam_x))
                draw_hud(screen, score, lives, coins_collected, True, font, small_fnt)
                veil = pygame.Surface((W, H), pygame.SRCALPHA)
                veil.fill((0, 0, 0, 140))
                screen.blit(veil, (0, 0))
                pt = big_fnt.render('PAUSED', True, (255, 200, 50))
                screen.blit(pt, (W // 2 - pt.get_width() // 2, H // 2 - 30))
                pygame.display.flip()
                clock.tick(20)
                continue

            mario.update(platforms, keys, boosted)

            if not mario.alive:
                lives -= 1
                if lives <= 0:
                    dead = True
                else:
                    mario = Mario(80, H - 4 * TILE)
                    cam_x = 0.0
                continue

            # Camera
            target_cam = mario.rect.centerx - W // 3
            cam_x += (target_cam - cam_x) * 0.15
            cam_x  = max(0, min(cam_x, level_w - W))

            # Coins
            for coin in coins:
                if not coin.collected and mario.rect.colliderect(coin.rect):
                    coin.collected = True
                    score += 100
                    coins_collected += 1
                coin.update()

            # Goombas
            for g in goombas:
                g.update(platforms)
                if g.alive and mario.rect.colliderect(g.rect):
                    if mario.vy > 0 and mario.rect.bottom < g.rect.centery:
                        g.alive = False
                        mario.vy = -8
                        score += 200
                    else:
                        mario.alive = False

            # Flag check
            if mario.rect.centerx >= flag_x:
                score += 1000
                complete = True

            # Draw
            draw_background(screen, int(cam_x))
            for p in platforms:
                p.draw(screen, int(cam_x))
            for coin in coins:
                coin.draw(screen, int(cam_x))
            for g in goombas:
                g.draw(screen, int(cam_x))

            # Flag
            fx = flag_x - int(cam_x)
            pygame.draw.rect(screen, FLAG_C, (fx, H - 8 * TILE, TILE // 4, 7 * TILE))
            pygame.draw.polygon(screen, FLAG_C,
                                [(fx + TILE // 4, H - 8 * TILE),
                                 (fx + 3 * TILE // 2, H - 7 * TILE),
                                 (fx + TILE // 4, H - 6 * TILE)])

            mario.draw(screen, int(cam_x))
            draw_hud(screen, score, lives, coins_collected, False, font, small_fnt)
            pygame.display.flip()
            clock.tick(FPS)

        # ── End screen ────────────────────────────────────────────────────────
        high_score = max(high_score, score)

        draw_background(screen, int(cam_x))
        for p in platforms:
            p.draw(screen, int(cam_x))
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 180))
        screen.blit(veil, (0, 0))

        if complete:
            msg = big_fnt.render('LEVEL CLEAR!', True, (100, 255, 100))
        else:
            msg = big_fnt.render('GAME OVER', True, (255, 80, 60))

        sub  = font.render(f'Score: {score}   Best: {high_score}', True, TEXT_C)
        hint = small_fnt.render('Press LEFT / RIGHT to play again   ESC to quit', True, (200, 200, 220))
        screen.blit(msg,  (W // 2 - msg.get_width()  // 2, H // 2 - 70))
        screen.blit(sub,  (W // 2 - sub.get_width()  // 2, H // 2 - 10))
        screen.blit(hint, (W // 2 - hint.get_width() // 2, H // 2 + 40))
        pygame.display.flip()

        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE: pygame.quit(); sys.exit()
                    if ev.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP):
                        waiting = False
            clock.tick(20)


if __name__ == '__main__':
    main()
