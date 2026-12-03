import math
import os
from array import array
import random
import pygame
from pygame.math import Vector2 as V

N, GAP = 40, 15
BG, INK = (212, 209, 196), (45, 43, 40)

pygame.mixer.pre_init(22050, -16, 1, 512)
pygame.init()
screen = pygame.display.set_mode((0, 0), pygame.DOUBLEBUF)
W, H = screen.get_size()
clock = pygame.time.Clock()
S = max(0.6, min(W, H) / 800)  # scale to screen size

pts = [V(W / 2 - i * GAP * S, H / 2) for i in range(N)]
pointer = V(W / 2, H / 2)
head = V(pts[0])
velocity = V()
t = idle = 0.0


def place(p, f, x, y):
    """Local point (x forward, y sideways) to screen position."""
    return p + (f * x + f.rotate(90) * y) * S


def curve(a, b, c, width, col):
    """Tapered quadratic curve."""
    last = a
    for k in range(1, 11):
        u = k / 10
        p = a.lerp(b, u).lerp(b.lerp(c, u), u)
        w = max(1, round(width * S * (1 - u)))
        pygame.draw.line(screen, col, last, p, w)
        pygame.draw.aaline(screen, col, last, p)
        last = p


def shape(points, col):
    pygame.draw.polygon(screen, col, points)
    pygame.draw.aalines(screen, col, True, points)


def wings(p, f, size, phase):
    flap = math.sin(t * 5 + phase)
    for side in (-1, 1):
        for k in range(7):
            reach = (150 - k * 13) * size
            sweep = flap * 22 * size
            root = place(p, f, 8 - k * 4, 5 * side)
            mid = place(p, f, 35 - k * 17 + sweep, reach * 0.7 * side)
            tip = place(p, f, -35 - k * 20 + sweep, reach * side)
            curve(root, mid, tip, 5 * size, INK)
        shape([place(p, f, 22, 0), place(p, f, -8, 17 * side),
               place(p, f, -22, 0)], INK)


font = pygame.font.Font(None, round(44 * S))
big = pygame.font.Font(None, round(90 * S))


def spot():
    """Random point away from the dragon's head."""
    for _ in range(100):
        p = V(random.uniform(40, W - 40), random.uniform(90, H - 40))
        if p.distance_to(head) > 220 * S:
            break
    return p


def new_mine():
    v = V(random.uniform(60, 130) * S, 0).rotate(random.uniform(0, 360))
    return [spot(), v]


def reset():
    global score, lives, safe, orb, mines, pts
    score, lives, safe = 0, 3, 2.0
    pts = pts[:14]
    orb = spot()
    mines = [new_mine() for _ in range(3)]


def text(msg, f, y):
    img = f.render(msg, True, INK)
    screen.blit(img, img.get_rect(center=(W / 2, y)))


# ---------- Sound (works offline) ----------
audio = pygame.mixer.get_init()
muted = False


def make_sound(notes, volume):
    """notes = list of (start_hz, end_hz, seconds); 0 Hz is silence."""
    if not audio:
        return None
    rate, channels = audio[0], audio[2]
    data = array("h")
    for start, end, length in notes:
        n = int(rate * length)
        phase = 0.0
        for i in range(n):
            phase += (start + (end - start) * i / n) / rate
            env = min(1, i / (rate * 0.01)) * (1 - i / n)
            v = int(32767 * volume * env * math.sin(math.tau * phase))
            data.extend([v] * channels)
    return pygame.mixer.Sound(buffer=data.tobytes())


def play(sound):
    if sound and not muted:
        sound.play()


eat_sfx = make_sound([(600, 900, .07), (900, 1300, .09)], .35)
hit_sfx = make_sound([(220, 50, .35)], .7)
start_sfx = make_sound([(392, 392, .1), (523, 523, .1), (659, 659, .2)], .35)
over_sfx = make_sound([(392, 370, .2), (311, 294, .2), (220, 110, .5)], .45)

# Music: use a file next to the game if present, else a built-in loop
if audio:
    folder = os.path.dirname(os.path.abspath(__file__))
    for name in ("music.ogg", "music.mp3", "music.wav"):
        try:
            pygame.mixer.music.load(os.path.join(folder, name))
            pygame.mixer.music.set_volume(0.4)
            pygame.mixer.music.play(-1)
            break
        except (pygame.error, FileNotFoundError):
            pass
    else:
        melody = [220, 262, 330, 440, 175, 220, 262, 349,
                  262, 330, 392, 523, 196, 247, 294, 392]
        make_sound([(f, f, .25) for f in melody], .15).play(-1)

best = 0
state = "start"
reset()

running = True
while running:
    dt = min(clock.tick(120) / 1000, 1 / 30)
    t += dt
    idle += dt

    for e in pygame.event.get():
        if e.type == pygame.QUIT or (
                e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_AC_BACK)):
            running = False
        elif e.type == pygame.KEYDOWN and e.key == pygame.K_m:
            muted = not muted
            if muted:
                pygame.mixer.pause()
                pygame.mixer.music.pause()
            else:
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()
        elif state != "play" and (
                e.type == pygame.MOUSEBUTTONDOWN or
                (e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE)):
            if state == "over":
                reset()
            state = "play"
            play(start_sfx)
            if e.type == pygame.MOUSEBUTTONDOWN:
                pointer = V(e.pos)
        elif e.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            pointer = V(e.pos)
            idle = 0.0

    # Swim in a figure pattern when there is no input
    target = V(pointer)
    if state != "play":
        target = V(W / 2 + math.cos(t * 0.9) * W * 0.32,
                   H / 2 + math.sin(t * 1.8) * H * 0.25)

    # Critically damped spring: accelerates and stops smoothly
    stiffness = 7.0
    velocity += ((target - head) * stiffness ** 2
                 - velocity * 2 * stiffness) * dt
    if velocity.length() > 1200 * S:
        velocity.scale_to_length(1200 * S)
    head += velocity * dt
    pts[0] = V(head)

    # Body follows at a fixed spacing
    for i in range(1, len(pts)):
        d = pts[i] - pts[i - 1]
        if d.length_squared() > 0:
            d.scale_to_length(GAP * S)
            pts[i] = pts[i - 1] + d

    screen.fill(BG)

    N = len(pts)
    for i in range(N - 1, 0, -1):
        d = pts[i - 1] - pts[i]
        f = d.normalize() if d.length_squared() else V(1, 0)
        p, size = pts[i], 1 - i / N * 0.8
        fade = i / N * 0.55
        col = tuple(round(a + (b - a) * fade) for a, b in zip(INK, BG))
        shape([place(p, f, 13 * size, 0),
               place(p, f, -8 * size, 13 * size),
               place(p, f, -2 * size, 0),
               place(p, f, -8 * size, -13 * size)], col)
        if i == 5:
            wings(p, f, 1.0, 0)
        elif i == 18 and N > 22:
            wings(p, f, 0.8, -1.3)

    # Head
    d = pts[0] - pts[2]
    f = d.normalize() if d.length_squared() else V(1, 0)
    outline = [(34, 0), (14, 7), (16, 20), (2, 12), (-18, 22), (-8, 6),
               (-14, 0), (-8, -6), (-18, -22), (2, -12), (16, -20), (14, -7)]
    shape([place(head, f, x, y) for x, y in outline], (15, 14, 13))
    for side in (-1, 1):
        pygame.draw.circle(screen, BG, place(head, f, 11, 5 * side),
                           max(2, round(3 * S)))

    if state == "play":
        safe = max(0, safe - dt)

        if head.distance_to(orb) < 36 * S:
            score += 1
            play(eat_sfx)
            best = max(best, score)
            pts += [V(pts[-1]), V(pts[-1])]
            orb = spot()
            if score % 4 == 0 and len(mines) < 12:
                mines.append(new_mine())

        for m in mines:
            p, v = m
            p += v * dt * (1 + min(score, 40) * 0.015)
            if p.x < 20 or p.x > W - 20:
                v.x = abs(v.x) if p.x < 20 else -abs(v.x)
            if p.y < 20 or p.y > H - 20:
                v.y = abs(v.y) if p.y < 20 else -abs(v.y)
            if safe == 0 and head.distance_to(p) < 32 * S:
                lives -= 1
                safe = 2.0
                play(hit_sfx)
                if lives == 0:
                    state = "over"
                    play(over_sfx)
                    break

    pulse = 1 + 0.15 * math.sin(t * 6)
    pygame.draw.circle(screen, (240, 190, 70), orb, 18 * S * pulse)
    pygame.draw.circle(screen, (255, 240, 180), orb, 9 * S * pulse)

    for p, v in mines:
        for k in range(8):
            ray = V(24 * S, 0).rotate(k * 45 + t * 90)
            pygame.draw.line(screen, (170, 45, 40), p, p + ray,
                             max(2, round(4 * S)))
        pygame.draw.circle(screen, (170, 45, 40), p, 14 * S)

    # Ring shows temporary protection after a hit
    if state == "play" and safe > 0:
        pygame.draw.circle(screen, (60, 130, 200), head, 44 * S, 3)

    text(f"Score {score}    Lives {lives}    Best {best}", font, 50 * S)
    if state != "play":
        title = "DRAGON HUNT" if state == "start" else "GAME OVER"
        text(title, big, H * 0.4)
        text("Tap, click or press Space to play", font, H * 0.4 + 70 * S)

    pygame.display.flip()

pygame.quit()
