#!/usr/bin/env python3
"""Builds PixelField's daily news edition (format pixelfield.news/1).

Runs once a day on a server (the GitHub Actions workflow in .github/workflows/news.yml).
The app never runs AI: it only downloads the file this writes.

  1. Collect headlines from public news feeds (RSS).
  2. Drop stories that can't be played lightly (deaths, crime, war, disasters...).
  3. Write a tie-in scene for each story:
       - with ANTHROPIC_API_KEY set: one Claude call writes all the scenes as JSON,
         which is checked against the format before it is used;
       - otherwise, or for any story Claude's answer leaves out: a hand-written theme
         table turns keywords in the headline into a stock scene. No AI anywhere.
  4. Write <out>/global/YYYY-MM-DD.json and <out>/index.json.

Usage: python3 build_edition.py --out news-site [--date 2026-12-23] [--rules-only]
Only the headline, a link and our own one-line summary are stored, never article text.
"""
import argparse, datetime, hashlib, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("BBC News", "https://feeds.bbci.co.uk/news/rss.xml"),
    ("NPR", "https://feeds.npr.org/1019/rss.xml"),            # technology
    ("BBC News", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
]
STORIES = 8

# Anything matching these is skipped: the tower plays the news for a smile.
HEAVY = re.compile(r"\b(kill|killed|killing|dead|death|dies|died|murder|shoot|shooting|shot|stab|war|attack|bomb|"
                   r"terror|hostage|crash|collapse|disaster|earthquake|flood|wildfire|famine|abuse|assault|rape|"
                   r"suicide|overdose|victim|injur|missile|strike[sd]?|invasion|genocide|massacre|funeral|"
                   r"cancer|disease|outbreak|pandemic|trial|sentenced|jail|prison|arrest|police|charged|lawsuit|"
                   r"refugee|migrant|deport|gaza|ukraine|israel|russia|iran|sudan)\b", re.I)

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pixelfield-news/1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()

def headlines():
    seen, out = set(), []
    for source, url in FEEDS:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            print(f"feed failed: {url}: {e}", file=sys.stderr); continue
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            key = re.sub(r"\W+", "", title.lower())[:60]
            if not title or key in seen or HEAVY.search(title) or HEAVY.search(item.findtext("description") or ""):
                continue
            seen.add(key)
            out.append({"headline": title, "source": {"name": source, "url": link}})
    return out

# ---- The theme table: keywords -> a stock scene. Looks use the EGA palette (0-15). ----
def look(h, s, sh, p): return {"hair": h, "skin": s, "shirt": sh, "pants": p}
THEMES = [
    (r"weather|storm|snow|heat|cold|rain|climate|temperature|forecast", "chart",
     "Two neighbors are arguing about the weather report as if it were a sports score.",
     [("Stormy Dale", "the forecaster", look(0, 6, 9, 1), ["Mark my words. Layers.", "The chart doesn't lie. The chart is just dramatic."]),
      ("Gus", "the skeptic", look(8, 12, 2, 8), ["I'll believe it when it's on my porch.", "My knee says otherwise."])]),
    (r"food|restaurant|chef|cook|recipe|coffee|pizza|chocolate|price of|grocer", "pot",
     "A dinner party has turned into a heated taste test.",
     [("Marisol", "the cook", look(0, 6, 4, 1), ["Taste it before you have opinions.", "This is my grandmother's recipe, mostly."]),
      ("Big Lou", "the critic", look(6, 12, 15, 0), ["It's good. It's not news-good.", "Needs salt. Everything needs salt."])]),
    (r"game|team|match|cup|league|win|score|olympic|football|soccer|basketball|baseball|tennis|race", "trophy",
     "Two fans are replaying the big game with salt shakers on the coffee table.",
     [("Jess", "the fan", look(14, 12, 4, 1), ["That was never offside.", "I called it. I texted everyone."]),
      ("Barry", "the other fan", look(8, 6, 1, 8), ["Rewind it. Rewind it again.", "We'll get them next season."])]),
    (r"space|nasa|moon|mars|rocket|planet|star|telescope|asteroid|comet|orbit", "telescope",
     "Someone has pointed a telescope out the window and is narrating the sky to anyone nearby.",
     [("Dr. Fennimore", "the stargazer", look(7, 12, 15, 8), ["Look, there. No, the other there.", "Space is mostly waiting, then everything at once."]),
      ("Teddy", "the neighbor kid", look(6, 6, 2, 1), ["Is that a planet or a plane?", "Can we see aliens yet?"])]),
    (r"tech|ai|robot|phone|app|software|computer|internet|chip|data|online|digital", "model",
     "A gadget fan is explaining the new thing; the room is not convinced.",
     [("Priya", "the early adopter", look(0, 6, 11, 1), ["It's the future. It just needs an update.", "Read the reviews. Okay, don't."]),
      ("Walt", "the holdout", look(7, 12, 8, 6), ["My phone makes calls. That's the feature.", "Does it come in beige?"])]),
    (r"school|student|teacher|library|book|university|college|exam|read", "books",
     "Homework night, with the news as the assignment.",
     [("Ms. Okafor", "the teacher", look(0, 6, 5, 1), ["Cite your sources.", "There will be a quiz."]),
      ("Teddy", "the student", look(6, 12, 9, 1), ["Is this going to be on the test?", "I read the headline. That counts."])]),
    (r"elect|vote|council|mayor|parliament|congress|senate|minister|president|policy|bill|budget|tax|government", "sign",
     "A kitchen-table debate is getting a little too official.",
     [("Councilor Pugh", "for", look(8, 12, 4, 0), ["Point of order.", "I'd like that in the minutes."]),
      ("Councilor Ames", "against", look(6, 13, 14, 1), ["I yield my time to the snacks.", "Let's table this. Literally."])]),
    (r"money|market|stock|bank|econom|price|inflation|job|business|company|trade|sales", "chart",
     "The household budget meeting is going about as well as the markets.",
     [("Rosa", "the accountant", look(0, 6, 15, 1), ["The numbers say no.", "We're fine. We're fine-ish."]),
      ("Hank", "the optimist", look(8, 12, 2, 8), ["Up is the direction I like.", "Buy low. How low is low?"])]),
    (r"animal|dog|cat|zoo|bird|wildlife|pet|whale|bear|panda", "box",
     "Someone has brought home an animal-related surprise and is hoping nobody asks.",
     [("Jess", "the animal lover", look(14, 12, 10, 1), ["Look at its little face.", "It followed me home. Probably."]),
      ("Gus", "the landlord's nephew", look(8, 6, 7, 8), ["The lease says no pets.", "...It does have a little face."])]),
]
THEMES += [
    (r"film|movie|cinema|actor|actress|music|song|album|singer|band|animation|cartoon|art|museum|theatre|theater|tv|show", "sign",
     "Movie night has stopped so someone can do their impression of the star.",
     [("Duchess Darla", "the critic", look(14, 13, 5, 1), ["Two thumbs. Possibly three.", "They don't make them like that anymore."]),
      ("Chuck", "the impressionist", look(6, 12, 4, 8), ["Here's my version. Picture a hat.", "I could have been in pictures."])]),
    (r"fossil|mammoth|dinosaur|ancient|archaeolog|discover|found|tooth|bone|history|museum|tribe|forest|species|nature", "box",
     "A find from today's paper has the whole apartment playing explorer.",
     [("Dr. Fennimore", "the expert", look(7, 12, 15, 8), ["Careful. That's older than the building.", "Notice the ridges. No, the other ridges."]),
      ("Teddy", "the junior explorer", look(6, 6, 2, 1), ["I found a bone under the couch once.", "Can I keep it?"])]),
]
DEFAULT = (None, "sign", "Two neighbors read the morning paper aloud to each other, with commentary.",
           [("Mo", "the reader", look(8, 12, 9, 1), ["Listen to this one.", "Can you believe it?"]),
            ("Dot", "the listener", look(0, 6, 13, 1), ["Read it again, slower.", "That's what they want you to think."])])

def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]

def rules_tie_in(story):
    t = next((x for x in THEMES if re.search(r"\b(" + x[0] + r")", story["headline"], re.I)), DEFAULT)
    _, prop, caption, cast = t
    who = [{"name": n, "role": r, "look": l, "looks": [f"{n}, {r}, holding today's paper."], "says": s} for n, r, l, s in cast]
    props = [{"kind": prop, "looks": ["A prop from today's story, brought home for the argument."]}]
    if prop == "sign": props[0]["text"] = "PREMIERE" if "Movie" in caption else "NEWS"
    return {"caption": caption, "cast": who, "props": props}

# ---- Optional: Claude writes the scenes on the server. ----
PROPS = ["pot", "buckets", "chart", "pie", "trophy", "books", "model", "telescope", "sign", "box"]
LOOK = {"type": "object", "additionalProperties": False, "required": ["hair", "skin", "shirt", "pants"],
        "properties": {k: {"type": "integer"} for k in ["hair", "skin", "shirt", "pants"]}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["stories"], "properties": {"stories": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["index", "summary", "caption", "cast", "prop"],
    "properties": {
        "index": {"type": "integer"},
        "summary": {"type": "string"},
        "caption": {"type": "string"},
        "prop": {"type": "string", "enum": PROPS},
        "cast": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                 "required": ["name", "role", "look", "looks", "says"],
                 "properties": {"name": {"type": "string"}, "role": {"type": "string"}, "look": LOOK,
                                "looks": {"type": "array", "items": {"type": "string"}},
                                "says": {"type": "array", "items": {"type": "string"}}}}}}}}}}

PROMPT = """You write tiny comic scenes for PixelField, a pixel-art skyscraper where a few apartments act out today's news.
For each headline below, write one scene that happens inside an ordinary apartment:
- summary: one sentence in your own words saying what the story is about (do not copy the article).
- caption: one sentence setting the scene in the apartment.
- cast: 1 or 2 invented neighbors with short names, a role of 2-4 words, a look (EGA palette numbers 0-15 for hair, skin, shirt, pants; skin is 6 or 12 or 13 or 14), one "looks" line, and 2 short spoken lines each (under 60 characters).
- prop: the one prop that fits best.
Keep it warm and light, like a family sitcom. Never mock private people or tragedies. Real public figures may appear only as an obvious caricature with a made-up name, never by their real name.
Return every headline, using its index."""

def claude_tie_ins(stories):
    import anthropic
    client = anthropic.Anthropic()
    listing = "\n".join(f"{i}. {s['headline']}" for i, s in enumerate(stories))
    resp = client.beta.messages.create(
        model="claude-opus-5-6", max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": PROMPT + "\n\n" + listing}],
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"no usable output: {resp.stop_reason}")
    text = next(b.text for b in reversed(resp.content) if b.type == "text")
    return {s["index"]: s for s in json.loads(text)["stories"]}

def valid(t):
    ok_look = lambda l: all(isinstance(l.get(k), int) and 0 <= l[k] <= 15 for k in ["hair", "skin", "shirt", "pants"])
    return (t.get("caption") and 1 <= len(t.get("cast", [])) <= 2 and all(c.get("name") and ok_look(c.get("look", {})) and c.get("says") for c in t["cast"])
            and all(p.get("kind") in PROPS for p in t.get("props", [])))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="news-site")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--rules-only", action="store_true")
    a = ap.parse_args()

    found = headlines()
    # Spread picks over the day's list, the same way on every run for that date.
    found.sort(key=lambda s: hashlib.sha1((a.date + s["headline"]).encode()).hexdigest())
    picked = found[:STORIES]
    if not picked:
        sys.exit("no usable headlines; keeping yesterday's edition")

    ai = {}
    if os.environ.get("ANTHROPIC_API_KEY") and not a.rules_only:
        try:
            ai = claude_tie_ins(picked)
        except Exception as e:
            print(f"Claude step failed, using the theme table: {e}", file=sys.stderr)

    stories = []
    for i, s in enumerate(picked):
        story = {"id": f"{a.date}-{slug(s['headline'])}", "headline": s["headline"], "source": s["source"]}
        x = ai.get(i)
        tie = None
        if x:
            tie = {"caption": x["caption"], "cast": x["cast"][:2], "props": [{"kind": x["prop"], "looks": [x["caption"]]}]}
            story["summary"] = x["summary"]
            if not valid(tie): tie = None
        if tie is None:
            tie = rules_tie_in(s)
            story["summary"] = "Today's headline, as the neighbors see it."
        story["tieIn"] = tie
        stories.append(story)

    edition = {"schema": "pixelfield.news/1", "date": a.date, "scope": "global", "stories": stories}
    os.makedirs(os.path.join(a.out, "global"), exist_ok=True)
    with open(os.path.join(a.out, "global", f"{a.date}.json"), "w") as f:
        json.dump(edition, f, indent=1, ensure_ascii=False)
    days = sorted(n[:-5] for n in os.listdir(os.path.join(a.out, "global")) if n.endswith(".json"))
    with open(os.path.join(a.out, "index.json"), "w") as f:
        json.dump({"schema": "pixelfield.news.index/1", "global": days}, f, indent=1)
    print(f"wrote {a.date}: {len(stories)} stories ({'Claude' if ai else 'theme table'})")

if __name__ == "__main__":
    main()
