#!/usr/bin/env python3
"""Yeni video üretir ve panele ekler. GitHub Actions bunu günde iki kez çalıştırır."""
import datetime, json, os, subprocess, sys, tempfile, urllib.request
import reels

DB_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
PANEL = os.path.join(reels.HERE, "panel")
KEEP = 300  # panelde tutulan video sayısı (GitHub Pages 1 GB sınırı için)

def load(path, default):
    if not os.path.exists(path): return default
    with open(path, encoding="utf-8") as f: return json.load(f)

def save(path, data):
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)

def refill(used):
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "db.csv.zst")
        urllib.request.urlretrieve(DB_URL, db)
        return reels.pick(db, 200, used)

def main(count):
    index, pool_path = os.path.join(PANEL, "videos.json"), os.path.join(reels.HERE, "pool.json")
    used_path = os.path.join(reels.HERE, "used.json")
    videos, used = load(index, []), set(load(used_path, []))
    pool = [p for p in load(pool_path, []) if p["PuzzleId"] not in used]
    if len(pool) < count: pool = refill(used)
    if len(pool) < count: sys.exit("Yeni bulmaca bulunamadı")
    os.makedirs(os.path.join(PANEL, "videos"), exist_ok=True)
    for _ in range(count):
        pz = pool.pop(0); pid = pz["PuzzleId"]
        theme = len(used) % len(reels.THEMES)
        mp4 = os.path.join(PANEL, "videos", pid + ".mp4")
        secs = reels.render(pz, mp4, theme)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", mp4, "-frames:v", "1",
                        "-vf", "scale=360:-1", mp4[:-4] + ".jpg"], check=True)
        with open(mp4[:-4] + ".txt", encoding="utf-8") as f: caption = f.read()
        os.remove(mp4[:-4] + ".txt")
        videos.insert(0, dict(id=pid, rating=int(pz["Rating"]), theme=reels.THEMES[theme][0], caption=caption,
                              date=datetime.date.today().isoformat(), seconds=round(secs)))
        used.add(pid)
    for old in videos[KEEP:]:
        for ext in (".mp4", ".jpg"):
            path = os.path.join(PANEL, "videos", old["id"] + ext)
            if os.path.exists(path): os.remove(path)
    save(index, videos[:KEEP]); save(used_path, sorted(used)); save(pool_path, pool)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
