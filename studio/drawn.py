"""Tự vẽ tranh hoạt hình 2D (nét viền đậm, màu phẳng) bằng Pillow — không cần AI tạo ảnh.

Mỗi cảnh trong kịch bản có trường "draw", ví dụ:
  "draw": {
    "bg": "cafe",                         # cafe | counter | storage | desk | street | night
    "chars": [
      {"who": "Minh", "x": 0.32, "expr": "worried", "pose": "hold", "sit": true},
      {"who": "Anh Hoàng", "x": 0.72, "expr": "talk", "pose": "point"}
    ],
    "props": [{"type": "flyer", "x": 0.30, "y": 0.47, "text": "-50%"}],
    "zoom": 1.0                           # >1 = cận cảnh (phóng to nhân vật)
  }
Biểu cảm (expr): neutral, smile, happy, talk, worried, sad, surprised, think, serious
Tư thế (pose):  idle, hold, point, chin, wave, cheers, hands_up, write, tired
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .util import find_font

SS = 2  # vẽ ở độ phân giải gấp đôi rồi thu nhỏ cho mịn nét
INK = (34, 30, 36)
OUT = 7  # độ dày nét viền (đơn vị canvas)

SKIN = (246, 205, 167)
SKIN_SHADE = (231, 180, 140)

# ---------------- nhân vật ----------------

DEFAULT_CAST = {
    "Minh": {"hair": "spiky", "hair_color": (35, 32, 38), "shirt": (240, 186, 60),
             "apron": (122, 78, 48), "pants": (60, 58, 70), "stubble": True},
    "Anh Hoàng": {"hair": "neat", "hair_color": (40, 38, 44), "grey_temples": True,
                  "shirt": (44, 70, 128), "collar": True, "glasses": True,
                  "pants": (70, 66, 60), "head_scale": 1.0},
    "Bin": {"hair": "spiky", "hair_color": (30, 28, 32), "shirt": (242, 128, 40),
            "glasses": True, "round_glasses": True, "pants": (50, 70, 110)},
    "Mẹ Bin": {"hair": "bun", "hair_color": (170, 170, 175), "shirt": (150, 100, 170),
               "glasses": True, "pants": (60, 50, 70)},
    "khách nữ": {"hair": "long", "hair_color": (60, 40, 30), "shirt": (230, 120, 140),
                 "pants": (70, 90, 140)},
    "khách nam": {"hair": "short", "hair_color": (30, 30, 30), "shirt": (90, 170, 120),
                  "pants": (60, 60, 70)},
    "nhân viên": {"hair": "short", "hair_color": (40, 30, 30), "shirt": (250, 250, 250),
                  "apron": (60, 120, 90), "pants": (50, 50, 50)},
    "nữ quản lý": {"hair": "ponytail", "hair_color": (45, 30, 25), "shirt": (250, 250, 250),
                   "apron": (122, 78, 48), "pants": (50, 50, 60)},
}


class Canvas:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.img = Image.new("RGB", (w * SS, h * SS), (255, 255, 255))
        self.d = ImageDraw.Draw(self.img)

    # tọa độ canvas -> pixel
    def p(self, x: float, y: float) -> tuple[float, float]:
        return (x * SS, y * SS)

    def poly(self, pts, fill, outline=INK, width=OUT):
        pts = [self.p(*q) for q in pts]
        self.d.polygon(pts, fill=fill)
        if outline and width:
            self.d.line(pts + [pts[0]], fill=outline, width=int(width * SS), joint="curve")
            for q in pts:
                r = width * SS / 2
                self.d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=outline)

    def rect(self, x0, y0, x1, y1, fill, r=0, outline=INK, width=OUT):
        box = (x0 * SS, y0 * SS, x1 * SS, y1 * SS)
        if r:
            self.d.rounded_rectangle(box, radius=r * SS, fill=fill,
                                     outline=outline, width=int(width * SS) if outline else 0)
        else:
            self.d.rectangle(box, fill=fill, outline=outline,
                             width=int(width * SS) if outline else 0)

    def ellipse(self, cx, cy, rx, ry, fill, outline=INK, width=OUT):
        box = ((cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS)
        self.d.ellipse(box, fill=fill, outline=outline,
                       width=int(width * SS) if outline else 0)

    def line(self, pts, fill=INK, width=OUT, round_caps=True):
        P = [self.p(*q) for q in pts]
        self.d.line(P, fill=fill, width=int(width * SS), joint="curve")
        if round_caps:
            r = width * SS / 2
            for q in (P[0], P[-1]):
                self.d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=fill)

    def limb(self, pts, color, width):
        """Đường dày có viền (tay, chân)."""
        self.line(pts, INK, width + 2 * OUT)
        self.line(pts, color, width)

    def text(self, x, y, s, size, fill=INK, anchor="mm", bold=True, stroke=0, stroke_fill=INK):
        font = ImageFont.truetype(find_font(), int(size * SS))
        self.d.text(self.p(x, y), s, font=font, fill=fill, anchor=anchor,
                    stroke_width=int(stroke * SS), stroke_fill=stroke_fill)

    def result(self) -> Image.Image:
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def bez(p0, p1, p2, n=16):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in (i / n for i in range(n + 1))]


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def draw_character(cv: Canvas, look: dict, X: float, Y: float, k: float,
                   expr: str = "neutral", pose: str = "idle", sit: bool = False,
                   flip: bool = False, prop: str = ""):
    """X: tâm ngang, Y: vị trí thắt lưng, k: tỉ lệ. Đầu to kiểu chibi."""
    f = -1 if flip else 1

    def T(x, y):
        return (X + f * x * k, Y + y * k)

    def tp(pts):
        return [T(*q) for q in pts]

    shirt = look.get("shirt", (200, 200, 200))
    pants = look.get("pants", (60, 60, 60))
    hs = look.get("head_scale", 1.0)

    # --- chân (đứng) ---
    if not sit:
        for sx in (-1, 1):
            cv.limb(tp([(sx * 48, 0), (sx * 52, 150), (sx * 54, 255)]), pants, 62 * k)
            cv.ellipse(*T(sx * 62, 275), 46 * k, 22 * k, (70, 50, 40))

    # --- tay (vẽ sau thân để tay trước ngực nằm trên) ---
    arm_w = 46 * k
    sh_l, sh_r = (-112, -175), (112, -175)
    arms_front = []
    if pose == "point":
        left = [sh_l, (-140, -80), (-120, 5)]
        right = [sh_r, (200, -230), (285, -290)]
    elif pose == "hold":
        left = [sh_l, (-130, -90), (-55, -120)]
        right = [sh_r, (130, -90), (55, -120)]
        arms_front = [left, right]
    elif pose == "chin":
        left = [sh_l, (-140, -80), (-120, 5)]
        right = [sh_r, (110, -110), (40, -235)]
        arms_front = [right]
    elif pose == "wave":
        left = [sh_l, (-140, -80), (-120, 5)]
        right = [sh_r, (205, -260), (225, -370)]
    elif pose == "cheers":
        left = [sh_l, (-140, -80), (-120, 5)]
        right = [sh_r, (200, -210), (190, -330)]
    elif pose == "hands_up":
        left = [sh_l, (-205, -260), (-215, -360)]
        right = [sh_r, (205, -260), (215, -360)]
    elif pose == "write":
        left = [sh_l, (-120, -70), (-40, -60)]
        right = [sh_r, (140, -60), (60, -50)]
        arms_front = [left, right]
    elif pose == "tired":
        left = [sh_l, (-150, -60), (-150, 30)]
        right = [sh_r, (175, -260), (95, -455)]  # tay lau mồ hôi trán
        arms_front = [right]
    else:  # idle
        left = [sh_l, (-145, -80), (-128, 5)]
        right = [sh_r, (145, -80), (128, 5)]

    def draw_arm(a):
        pts = []
        for i in range(len(a) - 1):
            pts += bez(a[i], ((a[i][0] + a[i + 1][0]) / 2, (a[i][1] + a[i + 1][1]) / 2), a[i + 1], 6)
        cv.limb(tp(pts), shirt, arm_w)
        hx, hy = T(*a[-1])
        cv.ellipse(hx, hy, 27 * k, 27 * k, SKIN)

    for a in (left, right):
        if a not in arms_front:
            draw_arm(a)

    # --- thân ---
    body = bez((-125, -195), (-150, -60), (-120, 15), 10) + bez((120, 15), (150, -60), (125, -195), 10)
    body = [(-125, -195)] + body[1:] + [(0, -215)]
    cv.poly(tp(body), shirt)
    if look.get("apron"):
        ap = look["apron"]
        cv.poly(tp([(-82, -150), (82, -150), (100, 15), (-100, 15)]), ap)
        cv.line(tp([(-82, -150), (-55, -200)]), INK, 10 * k)
        cv.line(tp([(82, -150), (55, -200)]), INK, 10 * k)
        (ax0, ay0), (ax1, ay1) = T(-40, -60), T(40, -15)
        cv.rect(min(ax0, ax1), ay0, max(ax0, ax1), ay1, shade(ap, 0.85), r=6 * k, width=4 * k)
    if look.get("collar"):
        cv.poly(tp([(-55, -205), (0, -165), (-10, -140), (-70, -185)]), shade(shirt, 1.25))
        cv.poly(tp([(55, -205), (0, -165), (10, -140), (70, -185)]), shade(shirt, 1.25))
        for yy in (-120, -90):
            cv.ellipse(*T(0, yy), 6 * k, 6 * k, (240, 240, 240), width=3 * k)

    # --- cổ + đầu ---
    cv.poly(tp([(-30, -250), (30, -250), (30, -195), (-30, -195)]), SKIN_SHADE, width=5 * k)
    hx, hy = T(0, -355 * hs)
    R = 128 * k * hs
    hair = look.get("hair", "short")
    hc = look.get("hair_color", (30, 30, 30))
    if hair in ("long", "ponytail"):
        # tóc sau đầu
        cv.poly(tp([(-135, -380), (-150, -200), (-90, -170), (90, -170), (150, -200), (135, -380)])
                if hair == "long" else tp([(110, -360), (175, -300), (165, -200), (120, -230)]), hc)
    if hair == "bun":
        cv.ellipse(hx, hy - R * 1.02, R * 0.38, R * 0.32, hc)
    # tai
    for sx in (-1, 1):
        cv.ellipse(hx + sx * R * 0.93, hy + R * 0.08, R * 0.16, R * 0.2, SKIN)
    cv.ellipse(hx, hy, R, R * 1.03, SKIN)
    # tóc trước
    def H(x, y):  # tọa độ theo bán kính đầu
        return (hx + f * x * R, hy + y * R)
    if hair == "spiky":
        pts = [H(-1.0, 0.0), H(-1.05, -0.55), H(-0.85, -0.75), H(-0.9, -1.12), H(-0.55, -0.95),
               H(-0.4, -1.3), H(-0.1, -1.0), H(0.15, -1.32), H(0.35, -0.98), H(0.65, -1.2),
               H(0.72, -0.85), H(1.02, -0.9), H(1.0, -0.2), H(0.85, -0.45), H(0.6, -0.35),
               H(0.45, -0.55), H(0.2, -0.38), H(0.0, -0.58), H(-0.25, -0.38), H(-0.5, -0.55),
               H(-0.7, -0.32), H(-0.85, -0.45)]
        cv.poly(pts, hc)
    elif hair == "neat":
        pts = [H(-1.0, 0.05), H(-1.05, -0.5)] + bez(H(-0.92, -0.88), H(0.0, -1.42), H(0.92, -0.88), 14) + \
              [H(1.05, -0.5), H(1.0, -0.1), H(0.86, -0.5)] + bez(H(0.5, -0.66), H(-0.2, -0.86), H(-0.86, -0.45), 8)
        cv.poly(pts, hc)
        if look.get("grey_temples"):
            for sx in (-1, 1):
                cv.poly([H(sx * 0.98, -0.05), H(sx * 1.02, -0.4), H(sx * 0.88, -0.3)], (150, 150, 155), width=3)
    elif hair == "short":
        pts = [H(-1.0, -0.05)] + bez(H(-1.05, -1.1), H(0.0, -1.3), H(1.05, -1.1), 12) + \
              [H(1.0, -0.05), H(0.82, -0.5)] + bez(H(0.4, -0.7), H(0.0, -0.62), H(-0.82, -0.5), 6)
        cv.poly(pts, hc)
    elif hair in ("long", "ponytail", "bun"):
        pts = [H(-1.02, 0.25)] + bez(H(-1.15, -1.15), H(0.0, -1.3), H(1.15, -1.15), 12) + \
              [H(1.02, 0.25), H(0.78, -0.35)] + bez(H(0.3, -0.75), H(-0.35, -0.62), H(-0.8, -0.3), 8)
        cv.poly(pts, hc)

    # --- mặt ---
    ey = hy + R * 0.02
    ex = R * 0.36
    brow_tilt = {"worried": -0.14, "sad": -0.14, "serious": 0.05, "think": 0.04,
                 "surprised": -0.05}.get(expr, 0.0)
    brow_y = ey - R * (0.30 if expr != "surprised" else 0.40)
    for sx in (-1, 1):
        x0, x1 = hx + sx * ex * 0.55, hx + sx * ex * 1.45
        cv.line([(x0, brow_y + brow_tilt * R), (x1, brow_y - brow_tilt * R)],
                hc if hair != "bun" else INK, 9 * k)
    if expr in ("happy",):
        for sx in (-1, 1):
            cv.line(bez((hx + sx * ex - R * 0.13, ey + R * 0.03), (hx + sx * ex, ey - R * 0.12),
                        (hx + sx * ex + R * 0.13, ey + R * 0.03), 6), INK, 8 * k)
    else:
        er = R * (0.12 if expr == "surprised" else 0.085)
        for sx in (-1, 1):
            cv.ellipse(hx + sx * ex, ey, er * 0.85, er * 1.15, INK, outline=None)
            cv.ellipse(hx + sx * ex + er * 0.3, ey - er * 0.4, er * 0.28, er * 0.28, (255, 255, 255), outline=None)
    if look.get("glasses"):
        for sx in (-1, 1):
            if look.get("round_glasses"):
                cv.ellipse(hx + sx * ex, ey, R * 0.25, R * 0.25, None, width=6 * k)
            else:
                cv.rect(hx + sx * ex - R * 0.27, ey - R * 0.18, hx + sx * ex + R * 0.27, ey + R * 0.2,
                        None, r=8 * k, width=6 * k)
        cv.line([(hx - ex + R * 0.27, ey - R * 0.02), (hx + ex - R * 0.27, ey - R * 0.02)], INK, 5 * k)
    # má hồng
    if expr in ("smile", "happy", "talk"):
        for sx in (-1, 1):
            cv.ellipse(hx + sx * R * 0.6, ey + R * 0.3, R * 0.13, R * 0.08, (244, 160, 150), outline=None)
    # râu lún phún
    if look.get("stubble"):
        rnd = random.Random(7)
        cv.poly([(hx - R * 0.42, hy + R * 0.62)] + bez((hx - R * 0.3, hy + R * 0.95), (hx, hy + R * 1.05),
                                                     (hx + R * 0.3, hy + R * 0.95), 8) + [(hx + R * 0.42, hy + R * 0.62)]
                + bez((hx + R * 0.2, hy + R * 0.8), (hx, hy + R * 0.84), (hx - R * 0.2, hy + R * 0.8), 6),
                (226, 186, 160), outline=None)
    # miệng
    my = hy + R * 0.48
    mw = R * 0.26
    if expr in ("smile",):
        cv.line(bez((hx - mw, my - R * 0.03), (hx, my + R * 0.15), (hx + mw, my - R * 0.03), 10), INK, 7 * k)
    elif expr == "happy":
        pts = bez((hx - mw * 1.2, my - R * 0.05), (hx, my + R * 0.32), (hx + mw * 1.2, my - R * 0.05), 12)
        cv.poly(pts, (170, 60, 60), width=6 * k)
    elif expr == "talk":
        cv.ellipse(hx, my + R * 0.02, mw * 0.55, R * 0.11, (150, 50, 55), width=6 * k)
    elif expr in ("worried", "sad"):
        cv.line(bez((hx - mw * 0.9, my + R * 0.06), (hx, my - R * 0.1), (hx + mw * 0.9, my + R * 0.06), 10), INK, 7 * k)
    elif expr == "surprised":
        cv.ellipse(hx, my + R * 0.03, mw * 0.4, R * 0.13, (150, 50, 55), width=6 * k)
    elif expr == "think":
        cv.line([(hx - mw * 0.2, my + R * 0.02), (hx + mw * 0.7, my - R * 0.04)], INK, 7 * k)
    else:  # neutral / serious
        cv.line([(hx - mw * 0.6, my), (hx + mw * 0.6, my)], INK, 7 * k)
    if expr in ("worried", "surprised"):  # giọt mồ hôi
        sx, sy = hx + f * R * 0.95, hy - R * 0.55
        cv.poly([(sx, sy - 26 * k), (sx - 13 * k, sy), (sx, sy + 12 * k), (sx + 13 * k, sy)],
                (150, 205, 245), width=4 * k)

    # --- tay phía trước + đồ cầm ---
    for a in arms_front:
        draw_arm(a)
    if prop:
        if pose == "hold":
            px, py = T(0, -125)
        elif pose == "cheers":
            px, py = T(190, -355)
        elif pose == "point":
            px, py = T(-120, -10)
        else:
            px, py = T(128, -20)
        draw_prop(cv, {"type": prop, "x": px / cv.w, "y": py / cv.h, "scale": k})


# ---------------- đồ vật ----------------

def draw_prop(cv: Canvas, pr: dict):
    pr = {k: tuple(v) if k == "color" and isinstance(v, list) else v for k, v in pr.items()}
    t = pr["type"]
    x, y = pr.get("x", 0.5) * cv.w, pr.get("y", 0.5) * cv.h
    s = pr.get("scale", 1.0)
    if t == "cup":
        cv.poly([(x - 30 * s, y - 40 * s), (x + 30 * s, y - 40 * s), (x + 22 * s, y + 30 * s),
                 (x - 22 * s, y + 30 * s)], (255, 255, 255), width=5 * s)
        cv.rect(x - 33 * s, y - 52 * s, x + 33 * s, y - 38 * s, (120, 80, 60), r=5 * s, width=5 * s)
        cv.rect(x - 24 * s, y - 15 * s, x + 24 * s, y + 8 * s, (160, 110, 70), width=0, outline=None)
    elif t == "mug":
        cv.ellipse(x + 34 * s, y, 18 * s, 20 * s, None, width=8 * s)
        cv.rect(x - 32 * s, y - 32 * s, x + 32 * s, y + 32 * s, (250, 248, 240), r=10 * s, width=5 * s)
        cv.ellipse(x, y - 32 * s, 30 * s, 8 * s, (110, 70, 45), width=4 * s)
        for i in (-1, 1):
            cv.line(bez((x + i * 12 * s, y - 50 * s), (x + i * 22 * s, y - 70 * s), (x + i * 10 * s, y - 92 * s), 6),
                    (180, 180, 180), 5 * s)
    elif t == "flyer":
        w, h = 150 * s, 200 * s
        cv.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (235, 60, 50), r=8 * s, width=6 * s)
        cv.text(x, y - 25 * s, pr.get("text", "-50%"), 54 * s, (255, 255, 255), stroke=3 * s)
        cv.text(x, y + 45 * s, pr.get("sub", "TOÀN MENU"), 20 * s, (255, 240, 200))
    elif t == "phone":
        cv.rect(x - 30 * s, y - 55 * s, x + 30 * s, y + 55 * s, (40, 40, 50), r=10 * s, width=5 * s)
        cv.rect(x - 22 * s, y - 45 * s, x + 22 * s, y + 42 * s, (140, 200, 250), r=4 * s, outline=None)
    elif t == "chalkboard":
        w, h = 300 * s, 360 * s
        cv.line([(x - w * 0.35, y + h / 2), (x - w * 0.45, y + h / 2 + 90 * s)], (120, 80, 50), 14 * s)
        cv.line([(x + w * 0.35, y + h / 2), (x + w * 0.45, y + h / 2 + 90 * s)], (120, 80, 50), 14 * s)
        cv.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (150, 100, 60), r=14 * s, width=7 * s)
        cv.rect(x - w / 2 + 18 * s, y - h / 2 + 18 * s, x + w / 2 - 18 * s, y + h / 2 - 18 * s,
                (45, 70, 60), r=6 * s, width=4 * s)
        lines = pr.get("lines", ["TẶNG BÁNH QUY", "THỦ CÔNG", "~", "ĐỔI TRẢ 100%", "nếu không hợp vị"])
        for i, ln in enumerate(lines):
            cv.text(x, y - h / 2 + 70 * s + i * 52 * s, ln, 30 * s if i != 4 else 22 * s,
                    (250, 245, 230) if i != 2 else (240, 200, 90))
    elif t == "cookies":
        cv.rect(x - 55 * s, y - 70 * s, x + 55 * s, y + 50 * s, (215, 235, 245), r=20 * s, width=5 * s)
        cv.rect(x - 45 * s, y - 88 * s, x + 45 * s, y - 68 * s, (190, 120, 70), r=6 * s, width=5 * s)
        for dx, dy in ((-22, 20), (20, 10), (0, -25), (-25, -30), (25, -35)):
            cv.ellipse(x + dx * s, y + dy * s, 20 * s, 18 * s, (214, 160, 90), width=3 * s)
    elif t == "ledger":
        w, h = 520 * s, 360 * s
        cv.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (252, 250, 240), r=10 * s, width=7 * s)
        cv.line([(x, y - h / 2), (x, y + h / 2)], INK, 5 * s)
        cv.text(x - w / 4, y - h / 2 + 40 * s, "THU", 30 * s, (60, 120, 70))
        cv.text(x + w / 4, y - h / 2 + 40 * s, "CHI", 30 * s, (200, 40, 40))
        for i in range(4):
            yy = y - h / 2 + 95 * s + i * 60 * s
            cv.line([(x - w / 2 + 25 * s, yy + 22 * s), (x - 25 * s, yy + 22 * s)], (190, 200, 220), 3 * s, False)
            cv.line([(x + 25 * s, yy + 22 * s), (x + w / 2 - 25 * s, yy + 22 * s)], (190, 200, 220), 3 * s, False)
            cv.text(x - w / 4, yy, ["1.200.000", "950.000", "800.000", "600.000"][i], 26 * s, (60, 60, 60))
            cv.text(x + w / 4, yy, ["-1.500.000", "-1.300.000", "-1.100.000", "-900.000"][i], 26 * s, (210, 40, 40))
        # mũi tên đi xuống
        ax, ay = x + w / 2 + 70 * s, y
        cv.line([(ax, ay - 120 * s), (ax, ay + 80 * s)], (210, 40, 40), 22 * s)
        cv.poly([(ax - 45 * s, ay + 60 * s), (ax + 45 * s, ay + 60 * s), (ax, ay + 130 * s)], (210, 40, 40), width=0, outline=None)
    elif t == "calculator":
        cv.rect(x - 60 * s, y - 85 * s, x + 60 * s, y + 85 * s, (70, 75, 90), r=12 * s, width=5 * s)
        cv.rect(x - 45 * s, y - 70 * s, x + 45 * s, y - 35 * s, (190, 220, 190), r=4 * s, width=3 * s)
        for r_ in range(3):
            for c_ in range(3):
                cv.rect(x - 42 * s + c_ * 30 * s, y - 20 * s + r_ * 32 * s, x - 20 * s + c_ * 30 * s,
                        y + 2 * s + r_ * 32 * s, (220, 220, 225), r=4 * s, width=2 * s)
    elif t == "laptop":
        w, h = 360 * s, 230 * s
        cv.rect(x - w / 2, y - h, x + w / 2, y, (60, 64, 75), r=12 * s, width=6 * s)
        cv.rect(x - w / 2 + 16 * s, y - h + 16 * s, x + w / 2 - 16 * s, y - 16 * s, (245, 248, 252), r=4 * s, width=3 * s)
        bars = pr.get("bars", [0.9, 0.75, 0.6, 0.25, 0.18, 0.12, 0.1, 0.08])
        bw = (w - 60 * s) / len(bars)
        for i, b in enumerate(bars):
            bx = x - w / 2 + 30 * s + i * bw
            cv.rect(bx + 4 * s, y - 30 * s - b * (h - 70 * s), bx + bw - 4 * s, y - 30 * s,
                    (70, 160, 110) if i < 3 else (180, 190, 205), width=3 * s)
        cv.poly([(x - w / 2 - 30 * s, y), (x + w / 2 + 30 * s, y), (x + w / 2 + 50 * s, y + 25 * s),
                 (x - w / 2 - 50 * s, y + 25 * s)], (150, 155, 170), width=5 * s)
    elif t == "menu_long":
        w = 170 * s
        cv.rect(x - w / 2, y - 260 * s, x + w / 2, y + 330 * s, (255, 250, 235), r=8 * s, width=6 * s)
        for i in range(20):
            yy = y - 230 * s + i * 27 * s
            cv.line([(x - w / 2 + 18 * s, yy), (x + w / 2 - 50 * s, yy)], (150, 140, 120), 5 * s, False)
            cv.line([(x + w / 2 - 38 * s, yy), (x + w / 2 - 18 * s, yy)], (200, 120, 80), 5 * s, False)
    elif t == "menu_board":
        w, h = 420 * s, 300 * s
        cv.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (45, 55, 50), r=12 * s, width=7 * s)
        items = pr.get("lines", ["MENU", "Cà phê sữa", "Bạc xỉu", "Trà đào", "Cacao"])
        for i, it in enumerate(items):
            cv.text(x, y - h / 2 + 45 * s + i * 52 * s, it, (34 if i == 0 else 28) * s,
                    (240, 200, 90) if i == 0 else (245, 240, 230))
    elif t == "card":  # thẻ tích điểm
        cv.rect(x - 90 * s, y - 55 * s, x + 90 * s, y + 55 * s, (250, 230, 190), r=10 * s, width=5 * s)
        for i in range(10):
            cx = x - 70 * s + (i % 5) * 35 * s
            cy = y - 20 * s + (i // 5) * 40 * s
            cv.ellipse(cx, cy, 13 * s, 13 * s, (200, 80, 60) if i < 7 else (255, 255, 255), width=3 * s)
    elif t == "binder":
        cv.rect(x - 110 * s, y - 140 * s, x + 110 * s, y + 140 * s, (60, 110, 170), r=8 * s, width=6 * s)
        cv.rect(x - 70 * s, y - 90 * s, x + 70 * s, y - 30 * s, (255, 255, 255), r=4 * s, width=4 * s)
        cv.text(x, y - 60 * s, pr.get("text", "CÔNG THỨC"), 20 * s)
    elif t == "boxes":
        for i, (dx, dy, c) in enumerate(((-90, 0, (205, 160, 110)), (0, 0, (220, 175, 120)),
                                         (90, 0, (205, 160, 110)), (-45, -100, (225, 185, 130)),
                                         (45, -100, (205, 160, 110)))):
            cv.rect(x + dx * s - 45 * s, y + dy * s - 50 * s, x + dx * s + 45 * s, y + dy * s + 50 * s,
                    c, width=5 * s)
            cv.line([(x + dx * s - 45 * s, y + dy * s - 10 * s), (x + dx * s + 45 * s, y + dy * s - 10 * s)], INK, 3 * s, False)
    elif t == "thought":  # bong bóng suy nghĩ
        w, h = pr.get("w", 300) * s, pr.get("h", 180) * s
        for i, r_ in enumerate((14, 22)):
            cv.ellipse(x - w * 0.3 - i * 30 * s, y + h / 2 + 40 * s - i * 35 * s, r_ * s, r_ * s, (255, 255, 255), width=5 * s)
        cv.ellipse(x, y, w / 2, h / 2, (255, 255, 255), width=6 * s)
        if pr.get("text"):
            cv.text(x, y, pr["text"], pr.get("size", 34) * s, pr.get("color", (210, 50, 40)))
    elif t == "speech":
        w, h = pr.get("w", 340) * s, pr.get("h", 150) * s
        cv.poly([(x - 20 * s, y + h / 2 - 5 * s), (x + 30 * s, y + h / 2 - 5 * s), (x - 40 * s, y + h / 2 + 50 * s)],
                (255, 255, 255), width=5 * s)
        cv.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (255, 255, 255), r=30 * s, width=6 * s)
        if pr.get("text"):
            cv.text(x, y, pr["text"], pr.get("size", 36) * s, pr.get("color", INK))
    elif t == "sparkle":
        for dx, dy in ((0, 0), (60, -40), (-50, -60)):
            cx, cy = x + dx * s, y + dy * s
            cv.poly([(cx, cy - 26 * s), (cx + 7 * s, cy - 7 * s), (cx + 26 * s, cy), (cx + 7 * s, cy + 7 * s),
                     (cx, cy + 26 * s), (cx - 7 * s, cy + 7 * s), (cx - 26 * s, cy), (cx - 7 * s, cy - 7 * s)],
                    (255, 215, 80), width=3 * s)
    elif t == "messy_cups":
        for dx, dy in ((-80, 0), (-20, 15), (40, -5), (95, 12), (10, -40)):
            draw_prop(cv, {"type": "cup", "x": (x + dx * s) / cv.w, "y": (y + dy * s) / cv.h, "scale": 0.9 * s})
    elif t == "label":
        cv.text(x, y, pr.get("text", ""), pr.get("size", 40) * s, pr.get("color", INK), stroke=pr.get("stroke", 0),
                stroke_fill=(255, 255, 255))


# ---------------- bối cảnh ----------------

def bg_cafe(cv: Canvas, floor_y: float, variant: str = "day"):
    W, H = cv.w, cv.h
    wall = (246, 231, 205) if variant != "warm" else (250, 222, 190)
    cv.rect(0, 0, W, floor_y, wall, outline=None)
    # ốp gỗ chân tường
    cv.rect(0, floor_y - 170, W, floor_y, (205, 150, 100), outline=None)
    cv.line([(0, floor_y - 170), (W, floor_y - 170)], INK, 6)
    for i in range(0, W, 90):
        cv.line([(i, floor_y - 160), (i, floor_y - 10)], (180, 125, 80), 4, False)
    # sàn
    cv.rect(0, floor_y, W, H, (196, 140, 92), outline=None)
    cv.line([(0, floor_y), (W, floor_y)], INK, 7)
    for i in range(1, 8):
        yy = floor_y + i * (H - floor_y) / 8
        cv.line([(0, yy), (W, yy)], (172, 118, 76), 4, False)
    # cửa sổ lớn
    wx0, wy0, wx1, wy1 = 60, floor_y - 820, 520, floor_y - 260
    cv.rect(wx0, wy0, wx1, wy1, (160, 215, 245), r=6, width=10)
    cv.ellipse(wx0 + 120, wy1 - 60, 110, 90, (120, 190, 100), width=5)
    cv.ellipse(wx0 + 300, wy1 - 40, 140, 100, (100, 175, 90), width=5)
    cv.line([((wx0 + wx1) / 2, wy0), ((wx0 + wx1) / 2, wy1)], INK, 9)
    cv.line([(wx0, (wy0 + wy1) / 2), (wx1, (wy0 + wy1) / 2)], INK, 9)
    cv.rect(wx0 - 20, wy1, wx1 + 20, wy1 + 28, (230, 230, 230), width=6)
    # kệ + ly
    sx0, sy = 600, floor_y - 640
    cv.rect(sx0, sy, W - 50, sy + 22, (160, 105, 65), width=6)
    for i in range(5):
        cx = sx0 + 45 + i * 80
        cv.rect(cx - 22, sy - 60, cx + 22, sy - 2, [(240, 120, 90), (250, 250, 250), (100, 170, 200),
                                                   (250, 210, 90), (250, 250, 250)][i], r=6, width=5)
    # cây treo
    cv.ellipse(780, sy - 240, 70, 60, (110, 180, 95), width=5)
    cv.poly([(745, sy - 200), (815, sy - 200), (800, sy - 150), (760, sy - 150)], (230, 140, 90), width=5)
    # đèn thả
    for lx in (330, 760):
        cv.line([(lx, 0), (lx, 150)], INK, 5, False)
        cv.poly([(lx - 70, 230), (lx + 70, 230), (lx + 35, 150), (lx - 35, 150)], (60, 70, 70), width=6)
        cv.ellipse(lx, 238, 30, 16, (255, 230, 140), width=4)
    # chậu cây góc
    cv.poly([(W - 170, floor_y - 10), (W - 50, floor_y - 10), (W - 70, floor_y + 90), (W - 150, floor_y + 90)],
            (230, 140, 90), width=6)
    for dx, h_ in ((-60, 260), (-110, 200), (-20, 190)):
        cv.ellipse(W - 110 + dx * 0.6, floor_y - h_ + 60, 45, 90, (95, 170, 90), width=5)


def bg_counter(cv: Canvas, floor_y: float):
    bg_cafe(cv, floor_y, "warm")
    W = cv.w
    # quầy pha chế phía sau
    cy = floor_y - 360
    draw_prop(cv, {"type": "menu_board", "x": 0.72, "y": (cy - 380) / cv.h, "scale": 1.0})
    cv.rect(-20, cy, W + 20, cy + 60, (120, 80, 50), width=7)
    # máy pha
    cv.rect(120, cy - 230, 380, cy, (190, 195, 205), r=14, width=7)
    cv.rect(150, cy - 200, 350, cy - 140, (90, 95, 110), r=6, width=5)
    for i in (190, 300):
        cv.rect(i - 12, cy - 130, i + 12, cy - 80, (60, 60, 70), width=4)


def bg_storage(cv: Canvas, floor_y: float):
    W, H = cv.w, cv.h
    cv.rect(0, 0, W, floor_y, (215, 220, 225), outline=None)
    cv.rect(0, floor_y, W, H, (160, 160, 165), outline=None)
    cv.line([(0, floor_y), (W, floor_y)], INK, 7)
    rnd = random.Random(3)
    for shelf in range(4):
        sy = 300 + shelf * 260
        cv.rect(40, sy, W - 40, sy + 22, (150, 110, 70), width=6)
        x = 70
        while x < W - 110:
            kind = rnd.choice(["bottle", "box", "bag"])
            if kind == "bottle":
                c = rnd.choice([(230, 90, 80), (240, 180, 60), (120, 180, 90), (150, 90, 170)])
                cv.rect(x, sy - 140, x + 46, sy, c, r=10, width=5)
                cv.rect(x + 14, sy - 170, x + 32, sy - 138, (60, 60, 60), width=4)
                x += 62
            elif kind == "box":
                cv.rect(x, sy - 110, x + 110, sy, (210, 170, 120), width=5)
                x += 124
            else:
                cv.poly([(x, sy), (x + 90, sy), (x + 80, sy - 130), (x + 10, sy - 130)], (240, 240, 230), width=5)
                x += 104


def bg_desk(cv: Canvas, floor_y: float):
    W, H = cv.w, cv.h
    cv.rect(0, 0, W, H, (160, 110, 75), outline=None)
    for i in range(0, H, 110):
        cv.line([(0, i), (W, i + 30)], (145, 98, 66), 6, False)


def bg_street(cv: Canvas, floor_y: float):
    W, H = cv.w, cv.h
    cv.rect(0, 0, W, floor_y, (170, 220, 245), outline=None)
    for i, (x, w, h, c) in enumerate(((0, 300, 700, (240, 200, 120)), (300, 280, 820, (200, 230, 150)),
                                      (580, 260, 640, (240, 170, 160)), (840, 260, 760, (190, 210, 240)))):
        cv.rect(x, floor_y - h, x + w, floor_y, c, width=7)
        for r_ in range(3):
            for c_ in range(2):
                cv.rect(x + 50 + c_ * 110, floor_y - h + 80 + r_ * 170, x + 120 + c_ * 110,
                        floor_y - h + 180 + r_ * 170, (150, 200, 230), width=5)
    cv.rect(0, floor_y, W, H, (150, 150, 155), outline=None)
    cv.line([(0, floor_y), (W, floor_y)], INK, 7)


BACKGROUNDS = {"cafe": bg_cafe, "counter": bg_counter, "storage": bg_storage,
               "desk": bg_desk, "street": bg_street}


# ---------------- dựng một cảnh ----------------

def render_scene(spec: dict, size: tuple[int, int], cast: dict) -> Image.Image:
    W, H = size
    cv = Canvas(W, H)
    vertical = H > W
    floor_y = H * (0.70 if vertical else 0.78)
    zoom = spec.get("zoom", 1.0)
    BACKGROUNDS.get(spec.get("bg", "cafe"), bg_cafe)(cv, floor_y)

    table = spec.get("table", any(c.get("sit") for c in spec.get("chars", [])))
    base_k = (W / 1080) * (1.4 if vertical else 0.62) * zoom * (H / 1080 if not vertical else 1)
    waist = floor_y - (40 if not table else 0) * base_k
    for c in spec.get("chars", []):
        look = {**DEFAULT_CAST.get(c["who"], DEFAULT_CAST["khách nam"]), **cast.get(c["who"], {})}
        k = base_k * c.get("scale", 1.0)
        y = c.get("y", None)
        Y = y * H if y is not None else (floor_y - 30 * k if c.get("sit") else floor_y - 275 * k)
        draw_character(cv, look, c.get("x", 0.5) * W, Y, k, c.get("expr", "neutral"),
                       c.get("pose", "idle"), c.get("sit", False), c.get("flip", False), c.get("prop", ""))
    if table:
        ty = floor_y - 60 * base_k
        cv.rect(-30, ty, W + 30, ty + 60 * base_k, (175, 115, 70), r=10, width=8)
        cv.rect(-30, ty + 60 * base_k, W + 30, ty + 90 * base_k, (140, 90, 55), width=6)
    for pr in spec.get("props", []):
        draw_prop(cv, {**pr, "scale": pr.get("scale", 1.0) * (W / 1080) * (zoom if pr.get("zoomed", True) else 1)})
    return cv.result()


def make_drawn(proj: Path, story: dict, channel: dict, only_missing: bool, existing) -> None:
    img_dir = proj / "images"
    img_dir.mkdir(exist_ok=True)
    size = (channel["video"]["width"], channel["video"]["height"])
    cast = story.get("drawn_cast", {})
    for i, sc in enumerate(story["scenes"], 1):
        if only_missing and existing(img_dir, i):
            continue
        spec = sc.get("draw")
        if not spec:
            raise SystemExit(f"Cảnh {i} chưa có mô tả 'draw' để tự vẽ.")
        print(f"[{i}/{len(story['scenes'])}] tự vẽ tranh...")
        render_scene(spec, size, cast).save(img_dir / f"scene_{i:03d}.png")
    print(f"Xong tranh: {img_dir}")
