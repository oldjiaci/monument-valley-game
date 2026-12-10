#!/usr/bin/env python3
"""
Monument Valley Mini-Game QR & Exhibition Card Generator
Pure-Python ISO/IEC 18004 QR encoder (Byte Mode, ECC Level H, Versions 1..10) + Pillow card renderer.
Zero external QR library dependencies.
"""

import os
import sys
import math
from PIL import Image, ImageDraw, ImageFont

DEFAULT_URL = "https://oldjiaci.github.io/monument-valley-game/"

# =============================================================================
# Pure-Python ISO/IEC 18004 QR Encoder (ECC-H, Versions 1..10, Byte Mode)
# =============================================================================
# (version, total_codewords, [(num_blocks, data_cw_per_block), ...], ec_cw_per_block, align_positions)
QR_H_SPECS = [
    (1,   26,  [(1, 9)],            17, []),
    (2,   44,  [(1, 16)],           28, [6, 18]),
    (3,   70,  [(2, 13)],           22, [6, 22]),
    (4,  100,  [(4, 9)],            16, [6, 26]),
    (5,  134,  [(2, 11), (2, 12)],  22, [6, 30]),
    (6,  172,  [(4, 15)],           28, [6, 34]),
    (7,  196,  [(4, 13), (1, 14)],  26, [6, 22, 38]),
    (8,  242,  [(4, 14), (2, 15)],  26, [6, 24, 42]),
    (9,  292,  [(4, 12), (4, 13)],  24, [6, 26, 46]),
    (10, 346,  [(6, 15), (2, 16)],  28, [6, 28, 50]),
]

# GF(256) with primitive polynomial 0x11D
GF_EXP = [0] * 512
GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    GF_EXP[_i] = _x
    GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    GF_EXP[_i] = GF_EXP[_i - 255]

def gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return GF_EXP[GF_LOG[a] + GF_LOG[b]]

def rs_generator_poly(deg):
    g = [1]
    for i in range(deg):
        nxt = [0] * (len(g) + 1)
        a = GF_EXP[i]
        for j, c in enumerate(g):
            nxt[j] ^= c
            nxt[j + 1] ^= gf_mul(c, a)
        g = nxt
    return g

def rs_encode(data, ec_len):
    gen = rs_generator_poly(ec_len)
    res = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= gf_mul(gen[j], coef)
    return res[len(data):]

def encode_qr_matrix(text: str):
    raw = text.encode("utf-8")
    spec = None
    for s in QR_H_SPECS:
        ver, _, blocks, _, _ = s
        data_cap = sum(n * d for n, d in blocks)
        cci_bits = 8 if ver <= 9 else 16
        needed_bits = 4 + cci_bits + len(raw) * 8
        if math.ceil(needed_bits / 8) <= data_cap:
            spec = s
            break
    if spec is None:
        raise ValueError(f"URL too long ({len(raw)} bytes) for QR V1..V10 ECC-H.")

    ver, total_cw, blocks, ec_len, align_pos = spec
    data_cap = sum(n * d for n, d in blocks)
    cci_bits = 8 if ver <= 9 else 16

    # Bit stream
    bits = []
    def push_bits(val, width):
        for k in range(width - 1, -1, -1):
            bits.append((val >> k) & 1)

    push_bits(0b0100, 4)  # Byte mode
    push_bits(len(raw), cci_bits)
    for b in raw:
        push_bits(b, 8)
    # Terminator up to 4 bits
    term = min(4, data_cap * 8 - len(bits))
    push_bits(0, term)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i:i + 8]:
            val = (val << 1) | b
        data_cw.append(val)

    pad_bytes = [0xEC, 0x11]
    idx = 0
    while len(data_cw) < data_cap:
        data_cw.append(pad_bytes[idx % 2])
        idx += 1

    # Split into blocks and compute RS ECC
    data_blocks = []
    ec_blocks = []
    pos = 0
    for count, dlen in blocks:
        for _ in range(count):
            blk = data_cw[pos:pos + dlen]
            pos += dlen
            data_blocks.append(blk)
            ec_blocks.append(rs_encode(blk, ec_len))

    # Interleave data & ec codewords
    interleaved = []
    max_d = max(len(b) for b in data_blocks)
    for i in range(max_d):
        for b in data_blocks:
            if i < len(b):
                interleaved.append(b[i])
    for i in range(ec_len):
        for b in ec_blocks:
            interleaved.append(b[i])

    # Place function patterns on NxN matrix
    N = 17 + 4 * ver
    grid = [[None] * N for _ in range(N)]
    is_func = [[False] * N for _ in range(N)]

    def set_func(r, c, val):
        if 0 <= r < N and 0 <= c < N:
            grid[r][c] = 1 if val else 0
            is_func[r][c] = True

    def place_finder(r0, c0):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if not (0 <= r < N and 0 <= c < N):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    set_func(r, c, 0)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    set_func(r, c, 1)
                else:
                    set_func(r, c, 0)

    place_finder(0, 0)
    place_finder(0, N - 7)
    place_finder(N - 7, 0)

    # Alignment patterns
    for ar in align_pos:
        for ac in align_pos:
            if (ar < 9 and ac < 9) or (ar < 9 and ac > N - 10) or (ar > N - 10 and ac < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = 1 if (max(abs(dr), abs(dc)) in (0, 2)) else 0
                    set_func(ar + dr, ac + dc, val)

    # Timing patterns
    for i in range(8, N - 8):
        if not is_func[6][i]:
            set_func(6, i, 1 if i % 2 == 0 else 0)
        if not is_func[i][6]:
            set_func(i, 6, 1 if i % 2 == 0 else 0)

    # Dark module
    set_func(4 * ver + 9, 8, 1)

    # Reserve format info & version info cells
    for i in range(9):
        if i != 6:
            set_func(8, i, 0)
            set_func(i, 8, 0)
    for i in range(8):
        set_func(8, N - 1 - i, 0)
    for i in range(7):
        set_func(N - 1 - i, 8, 0)

    if ver >= 7:
        for r in range(6):
            for c in range(3):
                set_func(r, N - 11 + c, 0)
                set_func(N - 11 + c, r, 0)

    # Place data bits in zig-zag
    all_bits = []
    for cw in interleaved:
        for k in range(7, -1, -1):
            all_bits.append((cw >> k) & 1)
    # Remainder bits (0 for V1, 7 for V2..6, 0 for V7..10)
    rem_bits = 7 if 2 <= ver <= 6 else 0
    all_bits.extend([0] * rem_bits)

    bit_idx = 0
    col = N - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(N - 1, -1, -1) if up else range(N)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[r][c]:
                    grid[r][c] = all_bits[bit_idx] if bit_idx < len(all_bits) else 0
                    bit_idx += 1
        up = not up
        col -= 2

    def mask_fn(m, r, c):
        if m == 0: return (r + c) % 2 == 0
        if m == 1: return r % 2 == 0
        if m == 2: return c % 3 == 0
        if m == 3: return (r + c) % 3 == 0
        if m == 4: return ((r // 2) + (c // 3)) % 2 == 0
        if m == 5: return ((r * c) % 2) + ((r * c) % 3) == 0
        if m == 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0

    def format_bits(ec_bits, mask_id):
        # ECC H = 0b10
        data5 = (ec_bits << 3) | mask_id
        rem = data5 << 10
        poly = 0b10100110111
        for k in range(14, 9, -1):
            if rem & (1 << k):
                rem ^= (poly << (k - 10))
        raw15 = ((data5 << 10) | rem) ^ 0b101010000010010
        return [(raw15 >> k) & 1 for k in range(14, -1, -1)]

    def version_bits(v):
        rem = v << 12
        poly = 0b1111100100101
        for k in range(17, 11, -1):
            if rem & (1 << k):
                rem ^= (poly << (k - 12))
        raw18 = (v << 12) | rem
        return [(raw18 >> k) & 1 for k in range(17, -1, -1)]

    def apply_format_and_version(mat, mask_id):
        fb = format_bits(0b10, mask_id)
        # Around top-left finder
        coords_tl_r = [0, 1, 2, 3, 4, 5, 7, 8, 8, 8, 8, 8, 8, 8, 8]
        coords_tl_c = [8, 8, 8, 8, 8, 8, 8, 8, 7, 5, 4, 3, 2, 1, 0]
        #Wait: bit 0 is MSB (drawn at top-right/bottom-left split vs TL):
        # Standard ISO: MSB fb[0] at (8,0)..(8,5),(8,7),(8,8),(7,8),(5,8)..(0,8)
        coords_1 = [(8,0),(8,1),(8,2),(8,3),(8,4),(8,5),(8,7),(8,8),(7,8),(5,8),(4,8),(3,8),(2,8),(1,8),(0,8)]
        coords_2 = [(N-1,8),(N-2,8),(N-3,8),(N-4,8),(N-5,8),(N-6,8),(N-7,8),(8,N-8),(8,N-7),(8,N-6),(8,N-5),(8,N-4),(8,N-3),(8,N-2),(8,N-1)]
        for i in range(15):
            r1, c1 = coords_1[i]
            r2, c2 = coords_2[i]
            mat[r1][c1] = fb[i]
            mat[r2][c2] = fb[i]
        if ver >= 7:
            vb = version_bits(ver)
            # LSB first in grid!
            for idx_v in range(18):
                bit = vb[17 - idx_v]
                r = idx_v // 3
                c = N - 11 + (idx_v % 3)
                mat[r][c] = bit
                mat[c][r] = bit

    def penalty(mat):
        score = 0
        # Rule 1: 5+ consecutive same color in row/col
        for line in mat + [[mat[r][c] for r in range(N)] for c in range(N)]:
            run = 1
            for i in range(1, N):
                if line[i] == line[i - 1]:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + (run - 5)
                    run = 1
            if run >= 5:
                score += 3 + (run - 5)
        # Rule 2: 2x2 blocks
        for r in range(N - 1):
            for c in range(N - 1):
                v = mat[r][c]
                if mat[r][c + 1] == v and mat[r + 1][c] == v and mat[r + 1][c + 1] == v:
                    score += 3
        # Rule 3: finder-like pattern
        p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
        p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
        for line in mat + [[mat[r][c] for r in range(N)] for c in range(N)]:
            for i in range(N - 10):
                seg = line[i:i + 11]
                if seg == p1 or seg == p2:
                    score += 40
        # Rule 4: dark ratio balance
        dark = sum(sum(row) for row in mat)
        pct = (dark * 100) / (N * N)
        score += int(abs(pct - 50) // 5) * 10
        return score

    best_mat = None
    best_score = 10**9
    for m in range(8):
        cand = [row[:] for row in grid]
        for r in range(N):
            for c in range(N):
                if not is_func[r][c] and mask_fn(m, r, c):
                    cand[r][c] ^= 1
        apply_format_and_version(cand, m)
        sc = penalty(cand)
        if sc < best_score:
            best_score = sc
            best_mat = cand

    return best_mat


# =============================================================================
# Render Pure PNG, Pure SVG & Monument Valley Styled WeChat Scan Card
# =============================================================================
def render_pure_qr_png(matrix, out_path, size_px=1200, quiet_modules=4):
    N = len(matrix)
    total_mods = N + 2 * quiet_modules
    mod_px = max(8, size_px // total_mods)
    img_sz = mod_px * total_mods
    img = Image.new("RGB", (img_sz, img_sz), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    for r in range(N):
        for c in range(N):
            if matrix[r][c]:
                x0 = (quiet_modules + c) * mod_px
                y0 = (quiet_modules + r) * mod_px
                draw.rectangle([x0, y0, x0 + mod_px - 1, y0 + mod_px - 1], fill=(22, 24, 34))
    if img_sz != size_px:
        img = img.resize((size_px, size_px), Image.Resampling.NEAREST)
    img.save(out_path, "PNG")


def render_pure_qr_svg(matrix, out_path, quiet_modules=4):
    N = len(matrix)
    tot = N + 2 * quiet_modules
    rects = []
    for r in range(N):
        for c in range(N):
            if matrix[r][c]:
                rects.append(f'<rect x="{c + quiet_modules}" y="{r + quiet_modules}" width="1" height="1"/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {tot} {tot}" shape-rendering="crispEdges">\n'
        f'  <rect width="{tot}" height="{tot}" fill="#ffffff"/>\n'
        f'  <g fill="#161822">\n    ' + "\n    ".join(rects) + '\n  </g>\n</svg>\n'
    )
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)


def load_font(candidates, size):
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_exhibition_card(matrix, url, out_path):
    W, H = 1200, 1800
    card = Image.new("RGB", (W, H), (223, 125, 114))
    draw = ImageDraw.Draw(card)

    # Smooth Monument Valley Coral -> Cream sky + Sage-Teal water gradient
    horizon = int(H * 0.62)
    for y in range(horizon):
        t = y / horizon
        if t < 0.55:
            u = t / 0.55
            c = (
                int(214 + (242 - 214) * u),
                int(114 + (178 - 114) * u),
                int(106 + (156 - 106) * u),
            )
        else:
            u = (t - 0.55) / 0.45
            c = (
                int(242 + (249 - 242) * u),
                int(178 + (223 - 178) * u),
                int(156 + (206 - 156) * u),
            )
        draw.line([(0, y), (W, y)], fill=c)

    for y in range(horizon, H):
        u = (y - horizon) / (H - horizon)
        c = (
            int(118 + (68 - 118) * u),
            int(154 + (98 - 154) * u),
            int(162 + (110 - 162) * u),
        )
        draw.line([(0, y), (W, y)], fill=c)

    # Horizon subtle highlight
    draw.rectangle([0, horizon - 2, W, horizon + 2], fill=(255, 255, 255))

    # Minimal capsule clouds
    cloud_col = (255, 240, 232)
    draw.rounded_rectangle([85, 230, 340, 260], radius=15, fill=(238, 165, 152))
    draw.rounded_rectangle([840, 315, 1140, 349], radius=17, fill=(241, 174, 160))
    draw.rounded_rectangle([140, 480, 330, 508], radius=14, fill=(246, 195, 178))

    # Stylized Isometric Spire Hero Illustration in Sky Band
    COS30 = 0.8660254
    def iso(x, y, z, cx=600, cy=610, S=76):
        return (cx + (x - y) * COS30 * S, cy + (x + y) * 0.5 * S - z * S)

    def draw_iso_box(x, y, z, h, top_c=(251, 245, 238), left_c=(232, 191, 176), right_c=(184, 125, 116)):
        p = lambda dx, dy, dz: iso(x + dx, y + dy, z + dz)
        tN, tE, tS, tW = p(-0.5,-0.5,h), p(0.5,-0.5,h), p(0.5,0.5,h), p(-0.5,0.5,h)
        bE, bS, bW = p(0.5,-0.5,0), p(0.5,0.5,0), p(-0.5,0.5,0)
        draw.polygon([tN, tE, tS, tW], fill=top_c, outline=(255, 255, 255))
        draw.polygon([tW, tS, bS, bW], fill=left_c, outline=(255, 246, 240))
        draw.polygon([tS, tE, bE, bS], fill=right_c, outline=(255, 246, 240))

    # Architecturally balanced monument cluster
    draw_iso_box(0, 0, -2.5, 4.0)
    draw_iso_box(-1, 0, -1.2, 2.2)
    draw_iso_box(1, 0, -0.5, 1.5)
    draw_iso_box(0, 1, -0.5, 1.5)
    # Conical spire on center tower
    bE = iso(0.45, -0.45, 1.5)
    bS = iso(0.45, 0.45, 1.5)
    bW = iso(-0.45, 0.45, 1.5)
    tip = iso(0, 0, 3.25)
    draw.polygon([bW, bS, tip], fill=(232, 191, 176), outline=(255, 246, 240))
    draw.polygon([bS, bE, tip], fill=(184, 125, 116), outline=(255, 246, 240))
    draw.ellipse([tip[0] - 8, tip[1] - 10, tip[0] + 8, tip[1] + 6], fill=(242, 201, 122))

    # Minimal white protagonist silhouette on front terrace (0, 1, 1.0)
    px, py = iso(0, 1, 1.0)
    draw.line([(px - 5, py - 18), (px - 5, py)], fill=(45, 38, 56), width=4)
    draw.line([(px + 5, py - 18), (px + 5, py)], fill=(45, 38, 56), width=4)
    draw.polygon([(px - 16, py - 14), (px - 7, py - 52), (px + 7, py - 52), (px + 16, py - 14)], fill=(255, 255, 255))
    draw.ellipse([px - 6, py - 60, px + 6, py - 48], fill=(45, 38, 56))
    draw.polygon([(px - 15, py - 56), (px, py - 96), (px + 15, py - 56)], fill=(255, 255, 255))

    # Fonts
    serif_candidates = [
        r"C:\Windows\Fonts\NotoSerifSC-VF.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
    ]
    sans_candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    f_title = load_font(serif_candidates, 88)
    f_sub = load_font(sans_candidates, 28)
    f_card_title = load_font(sans_candidates, 36)
    f_card_sub = load_font(sans_candidates, 24)
    f_url = load_font(sans_candidates, 22)

    # Top Diamond & Titles
    draw.polygon([(600, 94), (616, 110), (600, 126), (584, 110)], outline=(255, 255, 255), width=3)
    draw.text((600, 185), "穹   谷", fill=(255, 252, 248), font=f_title, anchor="mm")
    draw.text((600, 265), "MONUMENT ECHO · 视错觉空间漫游", fill=(255, 246, 238), font=f_sub, anchor="mm")

    # Frosted Cream QR Card in Lower Half
    card_x0, card_y0, card_x1, card_y1 = 175, 845, 1025, 1655
    draw.rounded_rectangle([card_x0 + 8, card_y0 + 14, card_x1 + 8, card_y1 + 14], radius=40, fill=(44, 62, 72))
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y1], radius=40, fill=(252, 248, 242), outline=(255, 255, 255), width=3)

    # Generate embedded high-contrast pure QR
    qr_size = 560
    N = len(matrix)
    q_mods = 4
    tot = N + 2 * q_mods
    mod_px = qr_size // tot
    actual_qr_sz = mod_px * tot
    qr_x0 = 600 - actual_qr_sz // 2
    qr_y0 = 905

    draw.rounded_rectangle(
        [qr_x0 - 16, qr_y0 - 16, qr_x0 + actual_qr_sz + 16, qr_y0 + actual_qr_sz + 16],
        radius=20,
        fill=(255, 255, 255),
        outline=(232, 222, 214),
        width=2
    )
    for r in range(N):
        for c in range(N):
            if matrix[r][c]:
                x0 = qr_x0 + (q_mods + c) * mod_px
                y0 = qr_y0 + (q_mods + r) * mod_px
                draw.rectangle([x0, y0, x0 + mod_px - 1, y0 + mod_px - 1], fill=(22, 24, 34))

    draw.text((600, 1500), "微信扫一扫 · 直接游玩", fill=(54, 44, 58), font=f_card_title, anchor="mm")
    draw.text((600, 1554), "八重纪念碑谷风格视错觉建筑谜题 · 八大建筑模型", fill=(122, 106, 116), font=f_card_sub, anchor="mm")
    draw.text((600, 1605), url, fill=(148, 128, 134), font=f_url, anchor="mm")

    draw.text((600, 1730), "HOSTED VIA GITHUB PAGES · ZERO-CDN WECHAT READY", fill=(214, 228, 232), font=f_url, anchor="mm")

    card.save(out_path, "PNG", quality=95)


def verify_decode(img_path, expected_url):
    try:
        import cv2
        import numpy as np
        arr = np.fromfile(img_path, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        det = cv2.QRCodeDetector()
        val, pts, _ = det.detectAndDecode(img)
        ok = (val == expected_url)
        print(f"QR Decode Check [{os.path.basename(img_path)}]: {'PASS' if ok else 'FAIL'} -> {val!r}")
        return ok
    except ImportError:
        print("cv2 not installed; skipping decode check.")
        return True


def main():
    url = sys.argv[1].strip() if len(sys.argv) > 1 and sys.argv[1].strip() else DEFAULT_URL
    out_dir = os.path.dirname(os.path.abspath(__file__))

    print(f"Generating ECC-H QR codes for: {url}")
    matrix = encode_qr_matrix(url)
    print(f"Encoded QR matrix size: {len(matrix)}x{len(matrix)} (Version {(len(matrix)-17)//4})")

    pure_png = os.path.join(out_dir, "qr_game_pure.png")
    pure_svg = os.path.join(out_dir, "qr_game_pure.svg")
    card_png = os.path.join(out_dir, "微信扫码游玩卡片.png")

    render_pure_qr_png(matrix, pure_png, size_px=1200)
    render_pure_qr_svg(matrix, pure_svg)
    render_exhibition_card(matrix, url, card_png)

    ok1 = verify_decode(pure_png, url)
    ok2 = verify_decode(card_png, url)
    if not (ok1 and ok2):
        sys.exit(1)
    print("Generated:")
    print(" ", pure_png)
    print(" ", pure_svg)
    print(" ", card_png)


if __name__ == "__main__":
    main()
