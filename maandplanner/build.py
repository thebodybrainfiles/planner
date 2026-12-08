"""Bouwt de maandplanner (Claude-pagina) uit de echte planning.
Gebruik: python3 -I build.py <map-met-planner-repo> <uitvoer.html>
Leest schedule.json, planned.json en status.json (als die er is) uit de repo,
maakt kleine voorbeeldplaatjes (ffmpeg) en zet alles in template.html."""
import base64, json, os, subprocess, sys, hashlib
from datetime import datetime, timezone

here = os.path.dirname(os.path.abspath(__file__))
repo, out = sys.argv[1], sys.argv[2]
cache = "/tmp/planner-thumbs"
os.makedirs(cache, exist_ok=True)

def load(name, default):
    p = os.path.join(repo, name)
    return json.load(open(p)) if os.path.exists(p) else default

schedule = load("schedule.json", {"posts": []})
planned = load("planned.json", {})
status = load("status.json", None)

thumbs = {}
for p in schedule["posts"]:
    src = os.path.join(repo, p["files"][0])
    if not os.path.exists(src):
        print("ONTBREEKT", p["files"][0]); continue
    key = hashlib.sha1((p["files"][0] + str(os.path.getsize(src))).encode()).hexdigest()[:12]
    dst = os.path.join(cache, key + ".jpg")
    if not os.path.exists(dst):
        cmd = ["ffmpeg", "-y", "-loglevel", "error"] + (["-ss", "1.5"] if src.endswith(".mp4") else []) + \
              ["-i", src, "-frames:v", "1", "-vf", "scale=240:-2", "-q:v", "5", dst]
        try:
            subprocess.run(cmd, check=True, timeout=60)
        except Exception as ex:
            print("THUMB-FOUT", p["id"], ex); continue
    thumbs[p["id"]] = "data:image/jpeg;base64," + base64.b64encode(open(dst, "rb").read()).decode()

slim = {"posts": [{k: p.get(k) for k in ["id", "due", "type", "files", "caption"]} for p in schedule["posts"]]}
for p in slim["posts"]:
    p["files"] = [f.split("/")[-1] for f in p["files"]]
data = {"built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schedule": slim, "planned": {k: 1 for k in planned}, "status": status, "thumbs": thumbs}
js = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
html = open(os.path.join(here, "template.html")).read().replace("/*DATA*/", js, 1)
open(out, "w").write(html)
print(f"KLAAR {out}: {len(slim['posts'])} posts, {len(thumbs)} plaatjes, {len(html)//1024} KB")
