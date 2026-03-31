"""
flappy.py — Flappy Bird for FacePlay
Controls (sent by main.py via PostMessageW):
  SPACE — flap
"""

import pygame
import sys
import random
import math

TITLE    = 'FacePlay — Flappy Bird'
W, H     = 480, 640
FPS      = 60
GRAVITY  = 0.45
FLAP_V   = -9.0
PIPE_GAP = 165
PIPE_W   = 72
PIPE_SPD = 2.8
SPAWN_X  = 80   # distance between pipe pairs

BIRD_W   = 40
BIRD_H   = 30

# Colours
SKY_TOP  = (108, 190, 228)
SKY_BOT  = (164, 220, 248)
GROUND_C = (222, 184, 120)
GRASS_C  = (132, 196,  72)
PIPE_C   = (106, 186,  76)
PIPE_EDGE= (80,  150,  56)
BIRD_C   = (255, 210,  40)
BIRD_W2  = (255, 255, 255)
BIRD_EYE = (30,  30,  30)
TEXT_C   = (255, 255, 255)
SHADOW_C = (0,   0,   0,  90)


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_sky(surf):
    for y in range(H):
        t = y / H
        c = lerp_color(SKY_TOP, SKY_BOT, t)
        pygame.draw.line(surf, c, (0, y), (W, y))


def draw_pipe(surf, x, top_h, gap):
    bot_y = top_h + gap
    # top pipe body
    pygame.draw.rect(surf, PIPE_C,    (x, 0, PIPE_W, top_h - 10))
    # top pipe cap
    pygame.draw.rect(surf, PIPE_C,    (x - 5, top_h - 30, PIPE_W + 10, 30), border_radius=3)
    pygame.draw.rect(surf, PIPE_EDGE, (x - 5, top_h - 30, PIPE_W + 10, 30), 2, border_radius=3)
    pygame.draw.rect(surf, PIPE_EDGE, (x, 0, PIPE_W, top_h - 10), 2)
    # bottom pipe cap
    pygame.draw.rect(surf, PIPE_C,    (x - 5, bot_y, PIPE_W + 10, 30), border_radius=3)
    pygame.draw.rect(surf, PIPE_EDGE, (x - 5, bot_y, PIPE_W + 10, 30), 2, border_radius=3)
    # bottom pipe body
    pygame.draw.rect(surf, PIPE_C,    (x, bot_y + 30, PIPE_W, H - bot_y - 30))
    pygame.draw.rect(surf, PIPE_EDGE, (x, bot_y + 30, PIPE_W, H - bot_y - 30), 2)


def draw_bird(surf, x, y, vel):
    angle = max(-30, min(40, -vel * 3))
    angle_rad = math.radians(angle)
    cx, cy = int(x), int(y)

    # wing
    wing_y = cy + 5 + int(math.sin(pygame.time.get_ticks() * 0.015) * 4)
    wing_pts = [(cx - 10, cy), (cx - 18, wing_y), (cx - 6, wing_y + 4)]
    pygame.draw.polygon(surf, (200, 160, 30), wing_pts)

    # body
    pygame.draw.ellipse(surf, BIRD_C, (cx - 18, cy - 12, 36, 24))
    pygame.draw.ellipse(surf, (220, 180, 20), (cx - 18, cy - 12, 36, 24), 2)

    # belly
    pygame.draw.ellipse(surf, (255, 240, 180), (cx - 8, cy, 20, 12))

    # eye
    pygame.draw.circle(surf, BIRD_W2, (cx + 8, cy - 6), 7)
    pygame.draw.circle(surf, BIRD_EYE, (cx + 10, cy - 5), 4)
    pygame.draw.circle(surf, (255, 255, 255), (cx + 11, cy - 6), 2)

    # beak
    beak_pts = [(cx + 14, cy - 3), (cx + 22, cy), (cx + 14, cy + 3)]
    pygame.draw.polygon(surf, (240, 130, 30), beak_pts)


def draw_ground(surf, offset):
    ground_y = H - 80
    pygame.draw.rect(surf, GRASS_C, (0, ground_y, W, 20))
    pygame.draw.rect(surf, GROUND_C, (0, ground_y + 20, W, H - ground_y - 20))
    # moving grass tufts
    for i in range(-1, W // 20 + 2):
        gx = (i * 20 - offset % 20)
        pygame.draw.polygon(surf, (100, 175, 55),
                            [(gx, ground_y), (gx + 4, ground_y - 6), (gx + 8, ground_y)])


def get_bird_rect(x, y):
    return pygame.Rect(x - 14, y - 10, 28, 20)


def pipe_rects(px, top_h, gap):
    top_rect = pygame.Rect(px - 5, 0, PIPE_W + 10, top_h - 10)
    bot_rect = pygame.Rect(px - 5, top_h + gap, PIPE_W + 10, H - 80)
    return top_rect, bot_rect


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    font     = pygame.font.SysFont('Arial Rounded MT Bold', 48, bold=True)
    med_font = pygame.font.SysFont('Arial Rounded MT Bold', 28, bold=True)
    sml_font = pygame.font.SysFont('Consolas', 18)

    high_score = 0

    while True:
        # ── Variables ─────────────────────────────────────────────────────────
        bird_x  = W * 0.3
        bird_y  = H / 2.0
        bird_vy = 0.0
        alive   = True
        started = False
        score   = 0
        ground_offset = 0

        pipes = []  # list of [x, top_h]
        next_pipe_x = W + 80

        # ── Start screen ──────────────────────────────────────────────────────
        while not started:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_SPACE:
                        started = True
                        bird_vy = FLAP_V

            draw_sky(screen)
            draw_bird(screen, bird_x, bird_y + math.sin(pygame.time.get_ticks() * 0.003) * 6, 0)
            draw_ground(screen, 0)

            panel = pygame.Surface((340, 100), pygame.SRCALPHA)
            panel.fill((0, 0, 0, 120))
            screen.blit(panel, (W // 2 - 170, H // 2 - 50))
            t1 = med_font.render('FLAPPY BIRD', True, TEXT_C)
            t2 = sml_font.render('Blink or raise eyebrows to flap', True, (220, 220, 220))
            screen.blit(t1, (W // 2 - t1.get_width() // 2, H // 2 - 40))
            screen.blit(t2, (W // 2 - t2.get_width() // 2, H // 2 + 5))
            if high_score:
                hs = sml_font.render(f'Best: {high_score}', True, (255, 220, 80))
                screen.blit(hs, (W // 2 - hs.get_width() // 2, H // 2 + 35))

            pygame.display.flip()
            clock.tick(FPS)

        # ── Game loop ─────────────────────────────────────────────────────────
        while alive:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_SPACE:
                        bird_vy = FLAP_V

            # Physics
            bird_vy += GRAVITY
            bird_y  += bird_vy

            # Ground
            if bird_y > H - 80 - 12:
                alive = False
                break
            if bird_y < 0:
                bird_y = 0
                bird_vy = 0

            # Pipes
            ground_offset += PIPE_SPD
            for p in pipes:
                p[0] -= PIPE_SPD
            pipes = [p for p in pipes if p[0] > -PIPE_W - 20]

            if not pipes or pipes[-1][0] < W - SPAWN_X:
                min_h = 80
                max_h = H - 80 - PIPE_GAP - 60
                top_h = random.randint(min_h, max_h)
                pipes.append([W + PIPE_W, top_h])

            # Scoring
            for p in pipes:
                if p[0] + PIPE_W < bird_x and not getattr(p, '_scored', False):
                    p.append('scored')  # cheap marker
                    if len(p) > 2:
                        score += 1

            # Collision
            bird_rect = get_bird_rect(bird_x, bird_y)
            for p in pipes:
                tr, br = pipe_rects(p[0], p[1], PIPE_GAP)
                if bird_rect.colliderect(tr) or bird_rect.colliderect(br):
                    alive = False

            # Draw
            draw_sky(screen)
            for p in pipes:
                draw_pipe(screen, p[0], p[1], PIPE_GAP)
            draw_ground(screen, int(ground_offset))
            draw_bird(screen, bird_x, bird_y, bird_vy)

            # Score
            score_txt = font.render(str(score), True, TEXT_C)
            shadow    = font.render(str(score), True, (0, 0, 0))
            screen.blit(shadow,    (W // 2 - shadow.get_width() // 2 + 2, 52))
            screen.blit(score_txt, (W // 2 - score_txt.get_width() // 2, 50))

            pygame.display.flip()
            clock.tick(FPS)

        # ── Death screen ──────────────────────────────────────────────────────
        high_score = max(high_score, score)

        # Freeze for a moment
        pygame.time.wait(600)

        while True:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if ev.key == pygame.K_SPACE:
                        break
            else:
                draw_sky(screen)
                for p in pipes:
                    draw_pipe(screen, p[0], p[1], PIPE_GAP)
                draw_ground(screen, int(ground_offset))
                draw_bird(screen, bird_x, bird_y, bird_vy)

                panel = pygame.Surface((360, 130), pygame.SRCALPHA)
                panel.fill((0, 0, 0, 160))
                screen.blit(panel, (W // 2 - 180, H // 2 - 65))

                t1 = med_font.render('GAME OVER', True, (255, 100, 80))
                t2 = sml_font.render(f'Score: {score}   Best: {high_score}', True, TEXT_C)
                t3 = sml_font.render('Blink to play again', True, (200, 200, 200))
                screen.blit(t1, (W // 2 - t1.get_width() // 2, H // 2 - 55))
                screen.blit(t2, (W // 2 - t2.get_width() // 2, H // 2 - 10))
                screen.blit(t3, (W // 2 - t3.get_width() // 2, H // 2 + 25))

                pygame.display.flip()
                clock.tick(FPS)
                continue
            break


if __name__ == '__main__':
    main()
