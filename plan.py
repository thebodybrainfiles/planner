"""Zet nieuwe posts uit schedule.json klaar in Buffer (via de Buffer API).
Draait in GitHub Actions. Posts die al ingepland zijn staan in planned.json en worden overgeslagen."""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.buffer.com"
KEY = os.environ["BUFFER_API_KEY"]
REPO = os.environ["GITHUB_REPOSITORY"]          # gebruiker/repo
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"

def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"API-fout: {out['errors']}")
    return out["data"]

def instagram_channel():
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    for o in orgs:
        chans = gql("query($id: OrganizationId!) { channels(input: {organizationId: $id}) { id name service } }",
                    {"id": o["id"]})["channels"]
        for c in chans:
            if c["service"].lower() == "instagram":
                global ORG_ID
                ORG_ID = o["id"]
                return c["id"], c["name"]
    raise SystemExit("Geen Instagram-kanaal gevonden in Buffer.")

MUTATION = """
mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id dueAt } }
    ... on MutationError { message }
  }
}"""

WINDOW_H = float(os.environ.get("WINDOW_HOURS", "36"))  # alleen posts binnen dit venster inplannen (Buffer gratis: max 10)

def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))

def expand(posts):
    """Elke post met 'story' krijgt automatisch een verhaal 20 min later."""
    out = []
    for p in posts:
        if p.get("hold"):  # 'hold': true = tijdelijk niet plaatsen (blijft wel bewaard)
            continue
        out.append(p)
        st = p.get("story")
        if st:
            due = (parse(p["due"]) + timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
            out.append({"id": p["id"] + "-story", "due": due, "type": "story", "files": [st], "caption": ""})
    return out

def introspect():
    q = """query { __schema { mutationType { fields { name args { name type { name kind ofType { name } } } } } } }"""
    for f in gql(q)["__schema"]["mutationType"]["fields"]:
        print("MUTATION", f["name"], [a["name"] + ":" + str(a["type"]) for a in f["args"]])
    q2 = """query { __schema { queryType { fields { name args { name type { name kind ofType { name } } } } } } }"""
    for f in gql(q2)["__schema"]["queryType"]["fields"]:
        print("QUERY", f["name"], [a["name"] + ":" + str(a["type"]) for a in f["args"]])
    for t in ["PostsInput", "PostsFiltersInput", "PostConnection", "PostsConnection", "Post", "PostStatus"]:
        r = gql('query($n:String!){ __type(name:$n){ name kind enumValues { name } inputFields { name type { name kind ofType { name } } } fields { name type { name kind ofType { name } } } } }', {"n": t})
        print("TYPE", t, r)
    for t in ["DeletePostInput", "PostId"]:
        r = gql('query($n:String!){ __type(name:$n){ name kind inputFields { name type { name kind ofType { name } } } } }', {"n": t})
        print("TYPE", t, r)

def audio_info():
    """Toon het schema voor Instagram-muziek en de trending lijst (schrijft audio-trending.json)."""
    for t in ["TrendingInstagramAudioInput", "InstagramAudioCatalogInput", "InstagramAudioCatalogType",
              "InstagramAudioType", "InstagramAudioSelectionInput", "SearchInstagramAudioPayload",
              "InstagramAudioCatalogPayload", "InstagramTrialReelGraduationStrategy"]:
        r = gql('query($n:String!){ __type(name:$n){ name kind enumValues { name } possibleTypes { name } inputFields { name type { name kind ofType { name kind ofType { name } } } } } }', {"n": t})
        print("TYPE", t, json.dumps(r))
    ch, _ = instagram_channel()
    out = {}
    try:
        r = gql("""query($i: InstagramAudioCatalogInput!){ instagramAudioCatalog(input:$i){ __typename
            ... on InstagramAudioCatalogSuccess { failedAudioTypes audio { id title displayArtist creatorUsername duration type previewUrl } }
            ... on ChannelRefreshRequired { message } } }""", {"i": {"channelId": ch}})
        out["catalog"] = r["instagramAudioCatalog"]
        print("CATALOG", json.dumps(r)[:3000])
    except SystemExit as ex:
        print("CATALOG-FOUT", ex)
    json.dump(out, open("audio-trending.json", "w"), indent=2)


def audio_search(terms):
    """INTROSPECT=search:piano;lofi -> zoekt muziek in de Instagram-bibliotheek (alleen tonen)."""
    q = gql('query{ __type(name:"Query"){ fields { name args { name type { name kind ofType { name } } } } } }')
    f = [x for x in q["__type"]["fields"] if x["name"] == "searchInstagramAudio"][0]
    print("ARGS", json.dumps(f["args"]))
    tn = f["args"][0]["type"].get("name") or f["args"][0]["type"]["ofType"]["name"]
    r = gql('query($n:String!){ __type(name:$n){ inputFields { name type { name kind ofType { name } } } } }', {"n": tn})
    print("INPUT", tn, json.dumps(r))
    r2 = gql('query{ __type(name:"SearchInstagramAudioPayload"){ possibleTypes { name fields { name } } } }')
    print("PAYLOAD", json.dumps(r2))
    ch, _ = instagram_channel()
    names = [x["name"] for x in r["__type"]["inputFields"]]
    qf = [n for n in names if n in ("query", "searchQuery", "q", "term", "keyword")][0]
    found = {}
    for t in terms:
        try:
            res = gql("""query($i: %s!){ searchInstagramAudio(input:$i){ __typename
                ... on SearchInstagramAudioSuccess { audio { id title displayArtist creatorUsername duration type } }
                ... on ChannelRefreshRequired { message } } }""" % tn, {"i": {"channelId": ch, qf: t, "audioType": "music"}})
            res = res["searchInstagramAudio"]
            found[t] = res.get("audio") or res
            for a in (res.get("audio") or [])[:12]:
                print("ZOEK", t, "|", a["id"], "|", a["title"], "|", a.get("displayArtist"), "|", a.get("creatorUsername"), "|", a["duration"] // 1000, "s |", a["type"])
        except SystemExit as ex:
            print("ZOEK-FOUT", t, ex)
    json.dump(found, open("audio-trending.json", "w"), indent=2)

_CATALOG = None
def trending_audio(ch):
    global _CATALOG
    if _CATALOG is None:
        r = gql("""query($i: InstagramAudioCatalogInput!){ instagramAudioCatalog(input:$i){ __typename
            ... on InstagramAudioCatalogSuccess { audio { id title displayArtist creatorUsername duration type } }
            ... on ChannelRefreshRequired { message } } }""", {"i": {"channelId": ch}})["instagramAudioCatalog"]
        _CATALOG = r.get("audio") or []
        if not _CATALOG:
            print("MUZIEK: geen trending lijst:", r)
    return _CATALOG

def music_input(p, ch):
    """'music' in schedule.json: een vast nummer (dict met audioId/title/duration/type) of "trending" (eerste trending nummer)."""
    m = p.get("music")
    if not m:
        return None
    if m == "trending":
        lst = [a for a in trending_audio(ch) if a["type"] == "music"] or trending_audio(ch)
        if not lst:
            return None
        a = lst[0]
        m = {"audioId": a["id"], "title": a["title"], "duration": a["duration"], "type": a["type"],
             "displayArtist": a.get("displayArtist"), "creatorUsername": a.get("creatorUsername")}
    inp = {k: m[k] for k in ["audioId", "title", "duration", "type", "displayArtist", "creatorUsername", "audioVolume", "videoVolume"] if m.get(k) is not None}
    return inp

def status():
    """Toon recente posts in Buffer met status sent/error (controle)."""
    ch, _ = instagram_channel()
    t = gql('query{ __type(name:"Post"){ fields { name } } }')["__type"]["fields"]
    names = [f["name"] for f in t]
    print("POST-VELDEN", names)
    extra = " ".join(n for n in ["status", "sentAt", "error", "errorMessage", "externalLink", "text"] if n in names and n != "error")
    pt = gql('query{ __type(name:"Post"){ fields { name type { name kind ofType { name } } } } }')["__type"]["fields"]
    ef = [f for f in pt if f["name"] == "error"][0]["type"]
    en = ef["name"] or (ef["ofType"] or {}).get("name")
    et = gql('query($n:String!){ __type(name:$n){ fields { name type { name kind } } } }', {"n": en})["__type"] if en else None
    if et: et["fields"] = [f for f in et["fields"] if f["type"]["kind"] in ("SCALAR", "ENUM")]
    print("ERRTYPE", et)
    if et:
        extra += " error { " + " ".join(f["name"] for f in et["fields"]) + " }"
    sent_texts = set()
    for st in ["sent", "error", "sending", "scheduled"]:
        try:
            r = gql("query($o:OrganizationId!,$c:[ChannelId!]){ posts(first:50, input:{organizationId:$o, filter:{channelIds:$c, status:[%s]}}){ edges { node { id dueAt %s } } } }" % (st, extra),
                    {"o": ORG_ID, "c": [ch]})
            for e in r["posts"]["edges"]:
                n = e["node"]; t = n.pop("text", "") or ""; n["text"] = t[:60]
                if st == "sent" and t: sent_texts.add(t[:60])
                if st == "error" and t and t[:60] in sent_texts:
                    print("STATUS later-gelukt", json.dumps({"dueAt": n["dueAt"], "text": n["text"]})); continue
                print("STATUS", st, json.dumps(n)[:900])
        except SystemExit as ex:
            print("STATUS-FOUT", st, ex)

def main():
    if os.environ.get("INTROSPECT") == "audio":
        audio_info(); return
    if (os.environ.get("INTROSPECT") or "").startswith("search:"):
        audio_search(os.environ["INTROSPECT"][7:].split(";")); return
    if os.environ.get("INTROSPECT") == "status":
        status(); return
    if os.environ.get("INTROSPECT"):
        introspect(); return
    schedule = json.load(open("schedule.json"))
    # Elke reel krijgt muziek: eigen 'music' of anders 'default_music' uit schedule.json.
    if schedule.get("default_music"):
        for p in schedule["posts"]:
            if p.get("type") == "reel" and not p.get("music"):
                p["music"] = schedule["default_music"]
    now = datetime.now(timezone.utc)
    planned = json.load(open("planned.json")) if os.path.exists("planned.json") else {}
    only = os.environ.get("ONLY", "").strip()
    # Posts die verder weg liggen dan het venster even uit Buffer halen; ze komen vanzelf terug als ze dichterbij zijn.
    for pid, info in list(planned.items()):
        due = parse(info["due"])
        if due > now + timedelta(hours=WINDOW_H):
            r = gql("mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }",
                    {"input": {"id": info["buffer_id"]}})
            print(f"TERUG IN WACHTRIJ {pid} ({info['due']}): {r['deletePost']['__typename']}")
            del planned[pid]
    # Is de tijd van een al ingeplande post veranderd? Dan opnieuw inplannen.
    wanted = {p["id"]: parse(p["due"]) for p in expand(schedule["posts"])}
    wanted_music = {p["id"]: (p.get("music") or {}).get("audioId") if isinstance(p.get("music"), dict) else p.get("music") for p in schedule["posts"]}
    for pid, info in list(planned.items()):
        if pid not in wanted and parse(info["due"]) > now + timedelta(minutes=10):
            r = gql("mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }",
                    {"input": {"id": info["buffer_id"]}})
            print(f"GEPAUZEERD {pid}: {r['deletePost']['__typename']}")
            del planned[pid]
            continue
        if pid in wanted_music and wanted_music[pid] and info.get("music") != wanted_music[pid] and parse(info["due"]) > now + timedelta(minutes=10):
            r = gql("mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }",
                    {"input": {"id": info["buffer_id"]}})
            print(f"NIEUWE MUZIEK {pid}: {r['deletePost']['__typename']}")
            del planned[pid]
            continue
        if pid in wanted and parse(info["due"]) != wanted[pid] and parse(info["due"]) > now + timedelta(minutes=10):
            r = gql("mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }",
                    {"input": {"id": info["buffer_id"]}})
            print(f"NIEUWE TIJD {pid}: {r['deletePost']['__typename']}")
            del planned[pid]
    channel_id, name = instagram_channel()
    print(f"Kanaal: {name} ({channel_id})")
    # Opruimen: alles wat in Buffer staat maar niet in planned.json (dubbele posts) weghalen,
    # en wat in planned.json staat maar niet meer in Buffer opnieuw laten inplannen.
    res = gql("""query($input: PostsInput!) { posts(first: 100, input: $input) { edges { node { id dueAt } } } }""",
              {"input": {"organizationId": ORG_ID, "filter": {"channelIds": [channel_id], "status": ["scheduled"]}}})
    in_buffer = {e["node"]["id"]: e["node"]["dueAt"] for e in res["posts"]["edges"]}
    known = {v["buffer_id"] for v in planned.values()}
    for bid, due in in_buffer.items():
        if bid not in known:
            r = gql("mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }", {"input": {"id": bid}})
            print(f"DUBBEL WEG {bid} ({due}): {r['deletePost']['__typename']}")
    for pid, info in list(planned.items()):
        if info["buffer_id"] not in in_buffer and parse(info["due"]) > now + timedelta(minutes=10):
            print(f"NIET MEER IN BUFFER {pid}: opnieuw inplannen")
            del planned[pid]
    failed = False
    for p in expand(schedule["posts"]):
        if p["id"] in planned or (only and p["id"] != only):
            continue
        due = parse(p["due"])
        if due < now + timedelta(minutes=10):
            print(f"OVERGESLAGEN {p['id']}: tijd is al voorbij")
            continue
        if not only and due > now + timedelta(hours=WINDOW_H):
            continue  # later aan de beurt
        assets = []
        for f in p["files"]:
            url = RAW + f
            assets.append({"video": {"url": url}} if f.endswith(".mp4") else {"image": {"url": url}})
        kind = {"reel": "reel", "story": "story"}.get(p["type"], "post")
        inp = {
            "text": "" if kind == "story" else p["caption"], "channelId": channel_id,
            "schedulingType": "automatic", "mode": "customScheduled", "dueAt": p["due"],
            "assets": assets,
            "metadata": {"instagram": {"type": kind, "shouldShareToFeed": kind != "story"}},
        }
        audio = music_input(p, channel_id) if kind == "reel" else None
        if audio:
            inp["metadata"]["instagram"]["audio"] = audio
            print(f"MUZIEK {p['id']}: {audio['title']}")
        res = gql(MUTATION, {"input": inp})["createPost"]
        if "post" in res:
            planned[p["id"]] = {"buffer_id": res["post"]["id"], "due": res["post"]["dueAt"]}
            if audio:
                planned[p["id"]]["music"] = p["music"]["audioId"] if isinstance(p.get("music"), dict) else p.get("music")
            print(f"OK  {p['id']} -> {res['post']['dueAt']}")
        else:
            print(f"FOUT {p['id']}: {res.get('message')}")
            if p["type"] != "story":   # een mislukt verhaal laat de rest niet falen
                failed = True
    json.dump(planned, open("planned.json", "w"), indent=2)
    if failed:
        sys.exit(1)

if __name__ == "__main__":
    main()
