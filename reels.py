#!/usr/bin/env python3
"""Lichess bulmaca veritabanından satranç Reels videosu üretir (1080x1920, MP4)."""
import argparse, csv, functools, io, math, os, random, struct, subprocess, sys, tempfile, wave
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))

W, H, FPS = 1080, 1920, 30
SQ, BX, BY = 126, 36, 470
BG, LIGHT, DARK = (22, 24, 29), (238, 219, 182), (168, 122, 84)
YELLOW, GREEN, RED, WHITE, GREY = (255, 204, 51), (64, 190, 110), (225, 65, 60), (255, 255, 255), (160, 165, 175)
COUNTDOWN = 8

# Örnek: Lichess bulmaca veritabanından #000Zo
SAMPLE = dict(PuzzleId="000Zo", FEN="4r3/1k6/pp3r2/1b2P2p/3R1p2/P1R2P2/1P4PP/6K1 w - - 0 35",
              Moves="e5f6 e8e1 g1f2 e1f1", Rating="1311", Popularity="93", NbPlays="569",
              Themes="endgame mate mateIn2 short", GameUrl="https://lichess.org/n8Ff742v#68")

def first_font(paths):
    for p in paths:
        try:
            ImageFont.truetype(p, 20); return p
        except OSError:
            pass
    sys.exit("Font bulunamadı: " + ", ".join(paths))

BOLD = first_font([os.path.join(HERE, "fonts", "Poppins-Bold.ttf"), "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", "Poppins-Bold.ttf",
                   "arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "DejaVuSans-Bold.ttf"])
PIECE = first_font([os.path.join(HERE, "fonts", "DejaVuSans.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf",
                    "seguisym.ttf", "/System/Library/Fonts/Apple Symbols.ttf"])
@functools.lru_cache(maxsize=None)
def font(size, path=BOLD): return ImageFont.truetype(path, size)

# ---------- satranç mantığı ----------
def sq(name): return (ord(name[0]) - 97, int(name[1]) - 1)

def parse_fen(fen):
    board = {}
    for r, row in enumerate(fen.split()[0].split("/")):
        f = 0
        for ch in row:
            if ch.isdigit(): f += int(ch)
            else: board[(f, 7 - r)] = ch; f += 1
    return board

def apply_move(board, uci):
    b = dict(board); a, z = sq(uci[:2]), sq(uci[2:4]); p = b.pop(a)
    if p.lower() == "p" and a[0] != z[0] and z not in b: b.pop((z[0], a[1]))  # geçerken alma
    if p.lower() == "k" and abs(z[0] - a[0]) == 2:                            # rok
        rf, rt = (7, 5) if z[0] == 6 else (0, 3)
        b[(rt, a[1])] = b.pop((rf, a[1]))
    if len(uci) == 5: p = uci[4].upper() if p.isupper() else uci[4]
    b[z] = p
    return b

def attacked(b, t, by_white):
    for (f, r), p in b.items():
        if p.isupper() != by_white: continue
        k, df, dr = p.lower(), t[0] - f, t[1] - r
        if k == "p" and abs(df) == 1 and dr == (1 if by_white else -1): return True
        if k == "n" and sorted((abs(df), abs(dr))) == [1, 2]: return True
        if k == "k" and max(abs(df), abs(dr)) == 1: return True
        straight, diag = (df == 0) != (dr == 0), abs(df) == abs(dr) != 0
        if (k in "rq" and straight) or (k in "bq" and diag):
            sf, sr = (df > 0) - (df < 0), (dr > 0) - (dr < 0)
            x, y = f + sf, r + sr
            while (x, y) != t and (x, y) not in b: x, y = x + sf, y + sr
            if (x, y) == t: return True
    return False

def checked_king(b, white):
    k = next(s for s, p in b.items() if p == ("K" if white else "k"))
    return k if attacked(b, k, not white) else None

# ---------- çizim ----------
def xy(s, flip):
    f, r = s
    if flip: f, r = 7 - f, 7 - r
    return BX + f * SQ, BY + (7 - r) * SQ

GLYPH = dict(k="\u265A", q="\u265B", r="\u265C", b="\u265D", n="\u265E", p="\u265F")
def draw_piece(d, p, x, y):
    white = p.isupper()
    g, f = GLYPH[p.lower()], font(108, PIECE)
    d.text((x + SQ / 2 + 4, y + SQ / 2 + 6), g, font=f, anchor="mm", fill=(0, 0, 0, 80))  # gölge
    d.text((x + SQ / 2, y + SQ / 2), g, font=f, anchor="mm", stroke_width=3,
           fill=(255, 255, 255) if white else (30, 27, 45),
           stroke_fill=(45, 35, 60) if white else (240, 236, 250))

# (ad, üst renk, alt renk, açık kare, koyu kare, vurgu)
THEMES = [
    ("Gün Batımı", (255, 94, 98), (88, 28, 135), (255, 236, 210), (214, 112, 92), (255, 214, 10)),
    ("Okyanus", (6, 182, 212), (30, 27, 110), (224, 244, 255), (62, 130, 188), (255, 209, 102)),
    ("Orman", (52, 180, 100), (6, 60, 70), (240, 246, 214), (96, 146, 90), (255, 183, 3)),
    ("Neon", (217, 70, 239), (15, 12, 50), (232, 222, 255), (124, 92, 214), (57, 255, 180)),
    ("Şeker", (255, 110, 180), (67, 56, 202), (255, 232, 243), (196, 104, 170), (125, 249, 255)),
    ("Ateş", (255, 140, 0), (120, 10, 40), (255, 241, 204), (192, 90, 50), (255, 235, 59)),
]

@functools.lru_cache(maxsize=None)
def background(i):
    _, top, bottom = THEMES[i][:3]
    col = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        col.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    img = col.resize((W, H))
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    rnd = random.Random(i)
    for _ in range(26):  # süs: yarı saydam taşlar
        md.text((rnd.randrange(W), rnd.randrange(H)), rnd.choice(list(GLYPH.values())),
                font=font(rnd.randrange(60, 190), PIECE), fill=28, anchor="mm")
    img.paste((255, 255, 255), (0, 0), mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([BX - 6, BY + 8, BX + 8 * SQ + 26, BY + 8 * SQ + 34], 30, fill=(0, 0, 0, 70))
    d.rounded_rectangle([BX - 16, BY - 16, BX + 8 * SQ + 15, BY + 8 * SQ + 15], 24, fill=(255, 255, 255))
    return img

def center(d, y, text, size, color=WHITE):
    while d.textlength(text, font=font(size)) > W - 120: size -= 2
    d.text((W / 2, y), text, font=font(size), fill=color, anchor="mm",
           stroke_width=3, stroke_fill=(25, 15, 45))

def arrow(d, a, z, flip, color):
    (x1, y1), (x2, y2) = [(x + SQ / 2, y + SQ / 2) for x, y in (xy(a, flip), xy(z, flip))]
    ang = math.atan2(y2 - y1, x2 - x1)
    def pt(back, side):
        return (x2 - back * math.cos(ang) - side * math.sin(ang), y2 - back * math.sin(ang) + side * math.cos(ang))
    d.polygon([(x1 - 13 * math.sin(ang), y1 + 13 * math.cos(ang)), pt(48, 13), pt(48, 38), (x2, y2),
               pt(48, -38), pt(48, -13), (x1 + 13 * math.sin(ang), y1 - 13 * math.cos(ang))], fill=color + (200,))

def frame(board, theme, flip, title, sub, last=None, check=None, moving=None, footer="", count=None,
          stamp=None, hint=None, confetti=None):
    _, _, _, light, dark, accent = THEMES[theme]
    img = background(theme).copy(); d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([90, 185, 990, 315], 65, fill=(25, 15, 45, 190), outline=accent, width=5)
    center(d, 250, title, 70, accent)
    center(d, 385, sub, 44)
    for f in range(8):
        for r in range(8):
            x, y = xy((f, r), flip)
            col = light if (f + r) % 2 else dark
            if last and (f, r) in last: col = tuple((c + h) // 2 for c, h in zip(col, accent))
            if check == (f, r): col = RED
            d.rectangle([x, y, x + SQ - 1, y + SQ - 1], fill=col)
    for i in range(8):  # koordinatlar
        file_ = "abcdefgh"[7 - i if flip else i]; rank = str(i + 1 if flip else 8 - i)
        d.text((BX + i * SQ + SQ - 8, BY + 8 * SQ - 4), file_, font=font(22), fill=(60, 40, 60), anchor="rd")
        d.text((BX + 6, BY + i * SQ + 4), rank, font=font(22), fill=(60, 40, 60), anchor="la")
    for s, p in board.items():
        if not moving or s != moving[0]: draw_piece(d, p, *xy(s, flip))
    if moving:
        a, z, t = moving; t = t * t * (3 - 2 * t)
        (x1, y1), (x2, y2) = xy(a, flip), xy(z, flip)
        draw_piece(d, board[a], x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
    if hint: arrow(d, hint[0], hint[1], flip, accent)
    if count:
        n, frac = count
        center(d, 1565, str(n), 110, accent)
        d.rounded_rectangle([140, 1645, 940, 1669], 12, fill=(25, 15, 45, 170))
        d.rounded_rectangle([140, 1645, 140 + max(24, 800 * frac), 1669], 12, fill=accent)
    if footer: center(d, 1575, footer, 52)
    if stamp:
        d.rounded_rectangle([220, 1505, 860, 1645], 70, fill=GREEN, outline=WHITE, width=7)
        center(d, 1575, stamp, 86)
    if confetti is not None:
        rnd = random.Random(7)
        for _ in range(170):
            x, v, y0 = rnd.randrange(W), rnd.uniform(500, 1400), rnd.uniform(-700, 0)
            c = rnd.choice([accent, (255, 255, 255), (255, 80, 130), (80, 220, 255), (130, 255, 120)])
            y = y0 + v * confetti; x += 30 * math.sin(confetti * 6 + y0)
            d.rectangle([x, y, x + 14, y + 24], fill=c)
    return img

# ---------- ses ----------
def make_audio(path, events, seconds, rate=44100):
    buf = [0.0] * int(seconds * rate)
    spec = dict(move=(190, .09, .8), capture=(120, .14, .9), tick=(1100, .04, .25), win=(660, .7, .4))
    for t, kind in events:
        freq, dur, vol = spec[kind]; start = int(t * rate)
        for i in range(int(dur * rate)):
            if start + i >= len(buf): break
            s = i / rate; env = math.exp(-s * 5 / dur)
            v = math.sin(2 * math.pi * freq * s)
            if kind == "win": v = (v + math.sin(2 * math.pi * freq * 1.5 * s)) / 2
            buf[start + i] += v * env * vol
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in buf))

# ---------- video ----------
def render(pz, out, theme=0):
    moves = pz["Moves"].split()
    board = parse_fen(pz["FEN"])
    opp_white = pz["FEN"].split()[1] == "w"
    white = not opp_white                      # çözen taraf
    flip = not white
    themes = pz["Themes"].split()
    mate_n = next((t[6:] for t in themes if t.startswith("mateIn")), None)
    goal = f"{mate_n} HAMLEDE MAT" if mate_n else "EN İYİ HAMLEYİ BUL"
    turn = "Sıra siyahta" if not white else "Sıra beyazda"
    info = f"{turn}  •  Zorluk {pz['Rating']}"

    plan, events, n = [], [], [0]     # plan: (kare, tekrar sayısı)
    def add(img, seconds):
        k = max(1, round(seconds * FPS)); plan.append((img, k)); n[0] += k
    def animate(b, uci, last, **kw):
        a, z = sq(uci[:2]), sq(uci[2:4])
        for i in range(1, 13): add(frame(b, theme, flip, moving=(a, z, i / 12), last=last, **kw), 1 / FPS)
        events.append((n[0] / FPS, "capture" if z in b else "move"))
        return apply_move(b, uci), (a, z)

    rnd = random.Random(pz["PuzzleId"])
    hook = rnd.choice(["Bulabilir misin?", "Usta gibi düşün!", "8 saniyen var!", "Gözünü dört aç!", "Sıra sende!"])
    ending = rnd.choice(["BULDUN MU?", "KAÇ SANİYE?", "BİLDİN Mİ?", "NASILDI?"])
    add(frame(board, theme, flip, goal, info, footer=hook), 1.2)
    board, last = animate(board, moves[0], None, title=goal, sub=info, footer=hook)
    chk = checked_king(board, white)
    for left in range(COUNTDOWN, 0, -1):
        events.append((n[0] / FPS, "tick"))
        for i in range(0, FPS, 3):
            frac = (left - i / FPS) / COUNTDOWN
            add(frame(board, theme, flip, goal, info, last, chk, count=(left, frac)), 3 / FPS)

    mover = white
    for idx, uci in enumerate(moves[1:]):
        kw = dict(title="ÇÖZÜM", sub=info)
        add(frame(board, theme, flip, last=last, check=checked_king(board, mover), **kw), 0.4 if idx else 0.6)
        add(frame(board, theme, flip, last=last, check=checked_king(board, mover),
                  hint=(sq(uci[:2]), sq(uci[2:4])), **kw), 0.6)
        board, last = animate(board, uci, last, **kw)
        mover = not mover
        add(frame(board, theme, flip, last=last, check=checked_king(board, mover), **kw), 0.9)

    chk = checked_king(board, mover)
    stamp = "MAT!" if mate_n and chk else None
    events.append((n[0] / FPS, "win"))
    for i in range(54):
        add(frame(board, theme, flip, "ÇÖZÜM", info, last, chk, stamp=stamp, confetti=i / FPS), 1 / FPS)
    add(frame(board, theme, flip, ending, "Kaç saniyede gördün? Yorumlara yaz", last, chk,
              footer="Yeni bulmacalar için takip et"), 2.5)

    with tempfile.TemporaryDirectory() as tmp:
        audio = os.path.join(tmp, "a.wav"); make_audio(audio, events, n[0] / FPS)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-i", audio, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for img, k in plan:
            data = img.tobytes()
            for _ in range(k): p.stdin.write(data)
        p.stdin.close()
        if p.wait(): sys.exit("ffmpeg hata verdi")
    with open(out[:-4] + ".txt", "w", encoding="utf-8") as f:
        f.write(f"♟️ {turn}. Çözebilir misin?\nZorluk: {pz['Rating']}\n"
                f"Kaynak: https://lichess.org/training/{pz['PuzzleId']}\n\n#satranç #chess #satrançbulmacası #chesspuzzle\n")
    return n[0] / FPS

# ---------- veritabanından seçim ----------
def rows(path):
    if path.endswith(".zst"):
        import zstandard
        stream = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(open(path, "rb")), encoding="utf-8")
    else:
        stream = open(path, encoding="utf-8")
    yield from csv.DictReader(stream)

def pick(path, count, used):
    """%90 1200-2000, %10 biraz dışı (1000-1199 / 2001-2300). Dosyayı tek geçişte okur."""
    core_n = count - round(count * 0.1)
    pools, seen = {True: [], False: []}, {True: 0, False: 0}
    for r in rows(path):
        rating = int(r["Rating"])
        if (not 1000 <= rating <= 2300 or r["PuzzleId"] in used or int(r["Popularity"]) < 85
                or int(r["NbPlays"]) < 500 or len(r["Moves"].split()) > 6):
            continue
        core = 1200 <= rating <= 2000
        need = core_n if core else count - core_n
        seen[core] += 1                                   # rezervuar örnekleme
        if len(pools[core]) < need: pools[core].append(r)
        else:
            j = random.randrange(seen[core])
            if j < need: pools[core][j] = r
    out = pools[True] + pools[False]; random.shuffle(out)
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", help="lichess_db_puzzle.csv.zst (verilmezse örnek bulmaca)")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--out", default="videolar")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    log = os.path.join(a.out, "kullanilan.txt")
    used = set(open(log).read().split()) if os.path.exists(log) else set()
    for pz in (pick(a.db, a.count, used) if a.db else [SAMPLE]):
        path = os.path.join(a.out, f"bulmaca_{pz['PuzzleId']}.mp4")
        secs = render(pz, path)
        if a.db:
            with open(log, "a") as f: f.write(pz["PuzzleId"] + "\n")
        print(f"{path}  ({secs:.1f} sn, {pz['Rating']})")

if __name__ == "__main__":
    main()
