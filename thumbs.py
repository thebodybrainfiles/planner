"""Maak kleine voorbeeldplaatjes (thumbs/<id>.jpg) voor de live maandplanner.
Voor een reel: een beeld uit de video. Voor een carrousel: de eerste slide.
Maakt alleen nieuwe of veranderde plaatjes. Een fout hier laat de planner nooit falen."""
import json, os, subprocess

os.makedirs("thumbs", exist_ok=True)
idx_path = "thumbs/index.json"
idx = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
for p in json.load(open("schedule.json"))["posts"]:
    src = p["files"][0]
    out = f"thumbs/{p['id']}.jpg"
    if idx.get(p["id"]) == src and os.path.exists(out):
        continue
    if not os.path.exists(src):
        print("ONTBREEKT", src)
        continue
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if src.endswith(".mp4"):
        cmd += ["-ss", "1.5"]
    cmd += ["-i", src, "-frames:v", "1", "-vf", "scale=270:-2", "-q:v", "4", out]
    try:
        subprocess.run(cmd, check=True, timeout=60)
        idx[p["id"]] = src
        print("THUMB", out)
    except Exception as ex:
        print("THUMB-FOUT", p["id"], ex)
json.dump(idx, open(idx_path, "w"), indent=1, sort_keys=True)
