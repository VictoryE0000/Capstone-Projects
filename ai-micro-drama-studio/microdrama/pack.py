"""The Production Pack: every prompt in one document, plus a review page.

The pack is also how people without API access use the system: they copy each
prompt into the Higgsfield website by hand, in the order given.
"""
from __future__ import annotations

import csv
import html
import os
from pathlib import Path
from typing import List, Optional

from .higgsfield import Studio
from .project import Project
from .shots import cast_prompt, character, keyframe_prompt, location, location_prompt, motion_prompt


def production_pack(project: Project, cfg: dict) -> Path:
    bible = project.bible()
    hf = cfg["higgsfield"]
    md: List[str] = []
    w = md.append

    w(f"# {bible.title}\n")
    w(f"**Logline:** {bible.logline}  ")
    w(f"**Genre / tone:** {bible.genre} - {bible.tone}  ")
    w(f"**The question that keeps them watching:** {bible.central_question}  ")
    w(f"**Visual style (in every prompt):** {bible.visual_style}\n")

    w("## Episode plan\n")
    for e in bible.episodes:
        w(f"- **Ep {e.number} - {e.title}:** {e.summary}  \n  *Cliffhanger:* {e.cliffhanger}")
    w("")

    w("## STEP A - Cast and locations (make once, reuse in every episode)\n")
    w(f"Higgsfield model: `{hf['cast_image']['model']}` - aspect ratio {cfg['format']['aspect_ratio']}. "
      "Save each result; you will upload them as references for every keyframe.\n")
    for c in bible.characters:
        w(f"### {c.name} (`{c.id}`) - {c.role}, {c.age}")
        w(f"*Personality:* {c.personality}  \n*Secret:* {c.secret}  \n*Voice:* {c.voice}\n")
        w("```text\n" + cast_prompt(c, bible, cfg) + "\n```\n")
    for l in bible.locations:
        w(f"### Location: {l.name} (`loc-{l.id}`)")
        w("```text\n" + location_prompt(l, bible, cfg) + "\n```\n")

    rows = []
    for n in project.written_episodes():
        ep = project.episode(n)
        w(f"---\n\n## EPISODE {n}: {ep.title}\n")
        w(f"**Hook text (0-3 s):** {ep.hook_text}  ")
        w(f"**Synopsis:** {ep.synopsis}  ")
        w(f"**Cliffhanger:** {ep.cliffhanger}  ")
        w(f"**End card tease:** {ep.next_episode_tease}\n")
        w("| Shot | Beat | Sec | Camera | Action | Video? |")
        w("|---|---|---|---|---|---|")
        for s in ep.shots:
            w(f"| {s.id} | {s.beat} | {s.duration_sec} | {s.camera} | {s.action} | "
              f"{'PAID clip' if s.animate else 'free zoom'} |")
        w("")
        w(f"### STEP B - Keyframes (`{hf['keyframe_image']['model']}`)")
        w("Upload the cast images listed under *References* with each prompt.\n")
        for s in ep.shots:
            refs = [character(bible, c).name for c in s.character_ids if character(bible, c)]
            loc = location(bible, s.location_id)
            if loc:
                refs.append(loc.name)
            w(f"#### {s.id} - {s.beat.upper()}")
            w(f"*References:* {', '.join(refs) or 'none'}")
            w("```text\n" + keyframe_prompt(s, bible, cfg) + "\n```")
            for line in s.dialogue:
                who = character(bible, line.character_id)
                w(f"> **{who.name if who else line.character_id}** ({line.emotion}): \"{line.text}\"")
            if s.on_screen_text:
                w(f"> *On-screen text:* {s.on_screen_text}")
            w(f"> *Sound:* {s.sound}\n")
            rows.append([n, s.id, s.beat, s.duration_sec, s.animate, keyframe_prompt(s, bible, cfg),
                         motion_prompt(s), " / ".join(l.text for l in s.dialogue), s.on_screen_text])
        w(f"### STEP C - Video clips (draft: `{hf['draft_video']['model']}`, "
          f"final: `{hf['final_video']['model']}`)")
        w("Image-to-video. Start image = the keyframe of the same shot. Only these shots are animated.\n")
        for s in ep.shots:
            if s.animate:
                w(f"**{s.id}** ({s.duration_sec}s)\n```text\n{motion_prompt(s)}\n```")
        w("\n### STEP D - Post\n")
        w(f"**Caption:** {ep.post_caption}  ")
        w("**Hashtags:** " + " ".join(f"#{h.lstrip('#')}" for h in ep.hashtags) + "\n")

    out = project.p("PRODUCTION_PACK.md")
    out.write_text("\n".join(md), encoding="utf-8")
    with open(project.p("prompts.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["episode", "shot", "beat", "seconds", "animate", "image_prompt",
                     "motion_prompt", "dialogue", "on_screen_text"])
        wr.writerows(rows)
    return out


def review_page(studio: Studio, project: Project, n: int) -> Path:
    """A contact sheet of every keyframe and clip, so you can approve before paying."""
    ep = project.episode(n)
    out = project.p("media", project.ep_dir(n), "review.html")
    base = out.parent

    def rel(p: Optional[Path]) -> Optional[str]:
        return html.escape(Path(os.path.relpath(Path(p).resolve(), base.resolve())).as_posix()) if p else None

    cards = []
    for s in ep.shots:
        img = rel(studio.done("keyframe_image", s.id))
        clip = rel(studio.done("final_video", s.id) or studio.done("draft_video", s.id))
        media = (f'<video src="{clip}" controls loop muted playsinline></video>' if clip
                 else f'<img src="{img}">' if img else '<div class="empty">not made yet</div>')
        lines = "".join(f"<li>{html.escape(l.text)}</li>" for l in s.dialogue)
        tag = "PAID clip" if s.animate else "free zoom"
        cards.append(
            f'<div class="card"><div class="media">{media}</div><h3>{s.id} <span>{s.beat}</span></h3>'
            f'<p class="tag">{tag} - {s.duration_sec}s</p><p>{html.escape(s.action)}</p><ul>{lines}</ul></div>')
    out.write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Review - {html.escape(ep.title)}</title><style>
body{{background:#0d0d10;color:#eee;font-family:system-ui,sans-serif;margin:24px}}
h1{{font-weight:700}} .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}}
.card{{background:#18181d;border-radius:12px;padding:10px}} .media img,.media video{{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px}}
.empty{{aspect-ratio:9/16;display:grid;place-items:center;background:#222;border-radius:8px;color:#777}}
h3{{margin:8px 0 2px;font-size:15px}} h3 span{{color:#f5b342;font-weight:400;font-size:12px;text-transform:uppercase}}
.tag{{color:#8a8a99;font-size:12px;margin:0}} p,li{{font-size:13px;line-height:1.4}}
.how{{background:#1d1d24;padding:12px 16px;border-radius:10px;margin-bottom:20px;font-size:14px}}
code{{color:#f5b342}}</style></head><body>
<h1>Episode {n}: {html.escape(ep.title)}</h1>
<div class="how">Hook: <b>{html.escape(ep.hook_text)}</b><br>
Don't like a shot? Edit its prompt in <code>episodes/{project.ep_dir(n)}.json</code>, then run
<code>python -m microdrama keyframes {project.name} --episode {n} --redo SHOT-ID</code>.
Only approved shots should go to <code>final</code>.</div>
<div class="grid">{''.join(cards)}</div></body></html>""", encoding="utf-8")
    return out
