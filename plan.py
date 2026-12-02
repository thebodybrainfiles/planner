"""Zet nieuwe posts uit schedule.json klaar in Buffer (via de Buffer API).
Draait in GitHub Actions. Posts die al ingepland zijn staan in planned.json en worden overgeslagen."""
import json, os, sys, urllib.request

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
                return c["id"], c["name"]
    raise SystemExit("Geen Instagram-kanaal gevonden in Buffer.")

MUTATION = """
mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id dueAt } }
    ... on MutationError { message }
  }
}"""

def main():
    schedule = json.load(open("schedule.json"))
    planned = json.load(open("planned.json")) if os.path.exists("planned.json") else {}
    only = os.environ.get("ONLY", "").strip()
    channel_id, name = instagram_channel()
    print(f"Kanaal: {name} ({channel_id})")
    failed = False
    for p in schedule["posts"]:
        if p["id"] in planned or (only and p["id"] != only):
            continue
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
        res = gql(MUTATION, {"input": inp})["createPost"]
        if "post" in res:
            planned[p["id"]] = {"buffer_id": res["post"]["id"], "due": res["post"]["dueAt"]}
            print(f"OK  {p['id']} -> {res['post']['dueAt']}")
        else:
            failed = True
            print(f"FOUT {p['id']}: {res.get('message')}")
    json.dump(planned, open("planned.json", "w"), indent=2)
    if failed:
        sys.exit(1)

if __name__ == "__main__":
    main()
