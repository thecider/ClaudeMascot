# 가로 한 줄로 그린 캐릭터 시트를 512x512 투명 PNG 여러 장으로 자른다. 쓰는 법은 ../SKILL.md
import argparse
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE, FOOT_Y, STAND_H = 512, 486, 428  # 그림 한 변, 발바닥 높이, 서 있는 키 (mascot/images/idle_1.png 실측)
WHITE = 240  # RGB 최솟값이 이 이상이면 배경 후보
OUTLINE = np.array([45, 22, 18])  # 외곽선 색: 가장자리 반투명을 이 색과 흰색의 섞임으로 푼다

parser = argparse.ArgumentParser()
parser.add_argument("sheet")
parser.add_argument("names", help="왼쪽부터 쉼표로: fall_1,fall_2,land_1,land_2")
parser.add_argument("--out", required=True)
parser.add_argument("--idle", required=True, help="비교할 idle_1.png")
parser.add_argument("--erase", default="", help="marked.png 에서 배경으로 지울 번호: 1,2,5")
parser.add_argument("--scale", type=float, help="기본: 가장 큰 포즈의 키를 STAND_H 에 맞춘다")
parser.add_argument("--center", default="", help="몸 가운데 x(시트 px): land_1=1345,land_2=1860. 기본은 그림 너비의 가운데")
parser.add_argument("--same-y", default="", help="시트에 그려진 위아래 차이를 지킬 포즈들: fall_1,fall_2")
args = parser.parse_args()
split = lambda text: [t for t in text.split(",") if t]
names, erase, together = split(args.names), {int(n) for n in split(args.erase)}, split(args.same_y)
centers = {k: float(v) for k, v in (t.split("=") for t in split(args.center))}


def white_regions(mask):
    # 이어진 흰 영역들 [(넓이, x0, y0, x1, y1, [(y, 시작, 끝)…])]: 줄마다 이어진 칸을 묶어 한 번에 훑는다
    parent, runs, above = [], [], []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for y, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
        current = []
        for start, end in zip(edges[::2].tolist(), edges[1::2].tolist()):
            k = len(parent)
            parent.append(k)
            for a, b, other in above:
                if a < end and start < b:
                    parent[find(k)] = find(other)
            current.append((start, end, k))
            runs.append((y, start, end, k))
        above = current
    groups = {}
    for y, start, end, k in runs:
        groups.setdefault(find(k), []).append((y, start, end))
    return sorted(((sum(e - s for _, s, e in g), min(s for _, s, _ in g), g[0][0], max(e for _, _, e in g), g[-1][0] + 1, g)
                   for g in groups.values()), key=lambda r: -r[0])


image = Image.open(args.sheet)
rgba = np.array(image.convert("RGBA")).astype(float)
rgb, alpha = rgba[..., :3], rgba[..., 3] / 255
height, width = alpha.shape
os.makedirs(args.out, exist_ok=True)
if alpha.min() == 1:  # 흰 배경: 가장자리에 닿은 흰 영역과 --erase 로 고른 영역만 지운다
    background = np.zeros(alpha.shape, bool)
    marked, number = image.convert("RGB"), 0
    draw = ImageDraw.Draw(marked)
    for area, x0, y0, x1, y1, runs in white_regions(rgb.min(2) >= WHITE):
        outside = x0 == 0 or y0 == 0 or x1 == width or y1 == height
        if not outside:
            if area < 15:
                continue
            number += 1
            draw.rectangle((x0 - 3, y0 - 3, x1 + 2, y1 + 2), outline=(255, 0, 255))
            draw.text((x1 + 5, y0), str(number), fill=(0, 0, 255))
            print(f"갇힌 흰 영역 {number}: {area}px, x {x0}~{x1}, y {y0}~{y1}", "→ 지움" if number in erase else "")
        if outside or number in erase:
            for y, start, end in runs:
                background[y, start:end] = True
    marked.save(os.path.join(args.out, "marked.png"))
    ring = np.array(Image.fromarray((background * 255).astype("uint8")).filter(ImageFilter.MaxFilter(7))) > 0
    alpha = np.where(ring, np.clip((255 - rgb.mean(2)) / (255 - OUTLINE.mean()), 0, 1), 1.0)
    alpha[background] = 0
    part = (alpha > 0) & (alpha < 0.97)
    rgb[part] = np.clip((rgb[part] - 255 * (1 - alpha[part][:, None])) / alpha[part][:, None], 0, 255)
    rgb[background] = OUTLINE

solid = alpha > 0.5
edges = np.flatnonzero(np.diff(np.concatenate(([0], solid.any(0).astype(int), [0]))))
poses = [(a, b) for a, b in zip(edges[::2].tolist(), edges[1::2].tolist()) if b - a > width / 40]
if len(poses) != len(names):
    raise SystemExit(f"포즈가 {len(poses)}개인데 이름은 {len(names)}개다: {poses}")
boxes = {}
for name, (a, b) in zip(names, poses):
    rows = np.flatnonzero(solid[:, a:b].any(1))
    boxes[name] = (a, int(rows[0]), b, int(rows[-1]) + 1)
scale = args.scale or STAND_H / max(y1 - y0 for _, y0, _, y1 in boxes.values())
print(f"배율 {scale:.3f}")
shared = max((boxes[n][3] for n in together), default=0)
idle = Image.open(args.idle).convert("RGBA")
sheet = Image.new("RGB", (SIZE * (len(names) + 1), SIZE * 2), (40, 60, 90))
sheet.paste((90, 200, 90), (0, SIZE, sheet.width, SIZE * 2))
for i, name in enumerate(["idle_1"] + names):
    if name == "idle_1" and i == 0:
        result = idle
    else:
        x0, y0, x1, y1 = boxes[name]
        a, b = max(0, x0 - 8), min(width, x1 + 8)
        # 투명한 곳의 색이 번지지 않게 알파를 곱한 채로 줄인다
        layers = np.dstack([rgb * alpha[..., None], alpha * 255])[:, a:b].round().astype("uint8")
        size = round((b - a) * scale), round(height * scale)
        small = np.dstack([np.array(Image.fromarray(layers[..., c]).resize(size, Image.LANCZOS)) for c in range(4)]).astype(float)
        small[..., :3] = np.minimum(255, small[..., :3] * 255 / np.maximum(small[..., 3:], 1))
        result = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        foot = shared if name in together else y1
        result.paste(Image.fromarray(small.round().astype("uint8"), "RGBA"),
                     (round(SIZE / 2 - (centers.get(name, (x0 + x1) / 2) - a) * scale), round(FOOT_Y - foot * scale)))
        result.save(os.path.join(args.out, f"{name}.png"), optimize=True)
        print(name, result.getchannel("A").point(lambda v: 255 * (v > 128)).getbbox())
    for y in (0, SIZE):
        sheet.paste(result, (SIZE * i, y), result)
ImageDraw.Draw(sheet).line((0, FOOT_Y, sheet.width, FOOT_Y), fill=(255, 255, 0))
sheet.resize((sheet.width * 3 // 5, sheet.height * 3 // 5), Image.LANCZOS).save(os.path.join(args.out, "check.png"))
