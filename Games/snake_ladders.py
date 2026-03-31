"""
Snake & Ladders for FacePlay.

Keyboard controls:
  - SPACE / ENTER / UP: roll the dice for the red player
  - P: pause
  - ESC: quit
"""

import random
import sys
import time

import pygame


TITLE = "FacePlay Snake & Ladders"
CELL = 68
BOARD_SIZE = CELL * 10
HUD_H = 150
W = BOARD_SIZE
H = BOARD_SIZE + HUD_H
FPS = 60

BG = (239, 243, 232)
GRID = (88, 104, 92)
PANEL = (247, 249, 243)
PANEL_EDGE = (194, 201, 189)
TEXT = (36, 42, 39)
MUTED = (103, 112, 106)
ACCENT = (245, 181, 66)

TOKEN_COLORS = {
    "red": (219, 74, 74),
    "green": (63, 168, 101),
    "yellow": (234, 190, 74),
    "blue": (73, 119, 214),
}
PLAYER_ORDER = ["red", "green", "yellow", "blue"]

LADDERS = {
    2: 23,
    7: 29,
    21: 41,
    28: 56,
    36: 44,
    51: 72,
    71: 92,
    80: 99,
}
SNAKES = {
    17: 4,
    33: 10,
    47: 26,
    58: 38,
    63: 42,
    76: 54,
    89: 68,
    96: 75,
}


def cell_origin(cell_number):
    idx = cell_number - 1
    row = idx // 10
    col = idx % 10
    if row % 2 == 1:
        col = 9 - col
    x = col * CELL
    y = (9 - row) * CELL
    return x, y


def cell_center(cell_number):
    x, y = cell_origin(cell_number)
    return x + CELL // 2, y + CELL // 2


class SnakeLaddersGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Consolas", 22, bold=True)
        self.small = pygame.font.SysFont("Consolas", 16)
        self.big = pygame.font.SysFont("Consolas", 34, bold=True)

        self.positions = {color: 1 for color in PLAYER_ORDER}
        self.turn_index = 0
        self.last_roll = None
        self.message = "Red starts. Roll the dice."
        self.paused = False
        self.winner = None
        self.awaiting_bot = False
        self.bot_due = 0.0

    @property
    def current_color(self):
        return PLAYER_ORDER[self.turn_index]

    def start_next_turn(self):
        self.awaiting_bot = self.current_color != "red"
        if self.awaiting_bot:
            self.bot_due = time.time() + 0.8

    def advance_turn(self, extra_turn):
        if self.winner:
            return
        if extra_turn:
            self.message += f" {self.current_color.title()} gets another turn."
            self.start_next_turn()
            return
        self.turn_index = (self.turn_index + 1) % len(PLAYER_ORDER)
        self.message += f" {self.current_color.title()}'s turn."
        self.start_next_turn()

    def resolve_roll(self, color, roll):
        start = self.positions[color]
        if start + roll > 100:
            self.message = f"{color.title()} rolled {roll} but needs an exact finish."
            self.advance_turn(extra_turn=(roll == 6))
            return

        end = start + roll
        self.positions[color] = end
        self.message = f"{color.title()} rolled {roll} and moved to {end}."

        if end in LADDERS:
            self.positions[color] = LADDERS[end]
            self.message = f"{color.title()} climbed a ladder to {LADDERS[end]}!"
        elif end in SNAKES:
            self.positions[color] = SNAKES[end]
            self.message = f"{color.title()} slid down a snake to {SNAKES[end]}."

        if self.positions[color] == 100:
            self.winner = color
            self.message = f"{color.title()} wins!"
            return

        self.advance_turn(extra_turn=(roll == 6))

    def roll_for_red(self):
        if self.paused or self.winner or self.current_color != "red":
            return
        roll = random.randint(1, 6)
        self.last_roll = roll
        self.resolve_roll("red", roll)

    def update_bot_turn(self):
        if self.paused or self.winner or not self.awaiting_bot:
            return
        if time.time() < self.bot_due:
            return
        color = self.current_color
        self.awaiting_bot = False
        roll = random.randint(1, 6)
        self.last_roll = roll
        self.resolve_roll(color, roll)

    def draw_board(self):
        self.screen.fill(BG)
        for cell in range(1, 101):
            x, y = cell_origin(cell)
            palette = [(231, 244, 226), (245, 232, 208), (220, 236, 248), (250, 245, 224)]
            fill = palette[(cell + (cell // 10)) % len(palette)]
            rect = pygame.Rect(x, y, CELL, CELL)
            pygame.draw.rect(self.screen, fill, rect)
            pygame.draw.rect(self.screen, GRID, rect, 1)
            num = self.small.render(str(cell), True, GRID)
            self.screen.blit(num, (x + 6, y + 4))

        self.draw_paths()
        self.draw_tokens()
        self.draw_hud()

        if self.paused:
            veil = pygame.Surface((W, H), pygame.SRCALPHA)
            veil.fill((10, 12, 16, 150))
            self.screen.blit(veil, (0, 0))
            text = self.big.render("Paused", True, (255, 255, 255))
            self.screen.blit(text, text.get_rect(center=(W // 2, H // 2)))

    def draw_paths(self):
        for start, end in LADDERS.items():
            sx, sy = cell_center(start)
            ex, ey = cell_center(end)
            dx = 12
            pygame.draw.line(self.screen, (132, 88, 44), (sx - dx, sy), (ex - dx, ey), 5)
            pygame.draw.line(self.screen, (132, 88, 44), (sx + dx, sy), (ex + dx, ey), 5)
            for i in range(1, 5):
                t = i / 5
                rx = int((sx - dx) * (1 - t) + (ex - dx) * t)
                ry = int(sy * (1 - t) + ey * t)
                rx2 = int((sx + dx) * (1 - t) + (ex + dx) * t)
                ry2 = int(sy * (1 - t) + ey * t)
                pygame.draw.line(self.screen, (214, 179, 107), (rx, ry), (rx2, ry2), 3)

        for start, end in SNAKES.items():
            sx, sy = cell_center(start)
            ex, ey = cell_center(end)
            points = []
            bends = 5
            for i in range(bends + 1):
                t = i / bends
                x = sx * (1 - t) + ex * t + (18 if i % 2 else -18)
                y = sy * (1 - t) + ey * t
                points.append((x, y))
            pygame.draw.lines(self.screen, (76, 140, 92), False, points, 10)
            pygame.draw.circle(self.screen, (76, 140, 92), (int(sx), int(sy)), 14)
            pygame.draw.circle(self.screen, (250, 250, 250), (int(sx - 5), int(sy - 3)), 3)
            pygame.draw.circle(self.screen, (250, 250, 250), (int(sx + 5), int(sy - 3)), 3)

    def draw_tokens(self):
        offsets = [(-16, -16), (16, -16), (-16, 16), (16, 16)]
        groups = {}
        for idx, color in enumerate(PLAYER_ORDER):
            groups.setdefault(self.positions[color], []).append((idx, color))

        for cell, players in groups.items():
            cx, cy = cell_center(cell)
            for slot, (idx, color) in enumerate(players):
                ox, oy = offsets[slot % len(offsets)]
                center = (cx + ox, cy + oy)
                pygame.draw.circle(self.screen, (255, 255, 255), center, 17)
                pygame.draw.circle(self.screen, TOKEN_COLORS[color], center, 14)
                pygame.draw.circle(self.screen, (28, 30, 32), center, 14, 2)
                if color == self.current_color and not self.winner:
                    pygame.draw.circle(self.screen, ACCENT, center, 20, 3)

    def draw_hud(self):
        pygame.draw.rect(self.screen, PANEL, (0, BOARD_SIZE, W, HUD_H))
        pygame.draw.line(self.screen, PANEL_EDGE, (0, BOARD_SIZE), (W, BOARD_SIZE), 2)

        turn = self.font.render(f"Turn: {self.current_color.title()}", True, TOKEN_COLORS[self.current_color])
        self.screen.blit(turn, (20, BOARD_SIZE + 18))

        roll_value = "-" if self.last_roll is None else str(self.last_roll)
        roll = self.big.render(roll_value, True, TEXT)
        self.screen.blit(roll, (W // 2 - 18, BOARD_SIZE + 12))
        self.screen.blit(self.small.render("Last roll", True, MUTED), (W // 2 - 32, BOARD_SIZE + 54))

        score_parts = [f"{color[0].upper()}:{self.positions[color]}" for color in PLAYER_ORDER]
        score = self.small.render("  ".join(score_parts), True, TEXT)
        self.screen.blit(score, (W - score.get_width() - 20, BOARD_SIZE + 22))

        msg = self.small.render(self.message[:78], True, TEXT)
        self.screen.blit(msg, (20, BOARD_SIZE + 88))

        controls = "Blink / Raise brows / Tilt up = roll   |   P pause"
        hint = self.small.render(controls, True, MUTED)
        self.screen.blit(hint, (20, BOARD_SIZE + 114))

        if self.winner:
            banner = pygame.Surface((370, 88), pygame.SRCALPHA)
            banner.fill((20, 24, 30, 190))
            self.screen.blit(banner, (W // 2 - 185, H // 2 - 44))
            title = self.big.render(f"{self.winner.title()} Wins!", True, TOKEN_COLORS[self.winner])
            self.screen.blit(title, title.get_rect(center=(W // 2, H // 2 - 8)))
            hint2 = self.small.render("Press ESC to close the game window.", True, (240, 240, 240))
            self.screen.blit(hint2, hint2.get_rect(center=(W // 2, H // 2 + 24)))

    def handle_key(self, key):
        if key == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()
        if key == pygame.K_p and not self.winner:
            self.paused = not self.paused
            return
        if key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_UP):
            self.roll_for_red()

    def run(self):
        while True:
            self.clock.tick(FPS)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    self.handle_key(event.key)

            self.update_bot_turn()
            self.draw_board()
            pygame.display.flip()


if __name__ == "__main__":
    SnakeLaddersGame().run()
