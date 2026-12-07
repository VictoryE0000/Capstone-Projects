# AI Micro Drama Studio

Turn any idea or story into a finished, binge-able AI micro drama. You get vertical
9:16 episodes with a scroll-stopping hook, rising suspense, a twist, and a cliffhanger
that sets up the next episode.

```
 your idea ──▶ series bible ──▶ shot list + every prompt ──▶ cast sheets ──▶ keyframes
     ──▶ cheap draft clips ──▶ final clips (approved shots only) ──▶ free edit ──▶ episode.mp4
```

| Step | What happens | Tool | Cost |
|---|---|---|---|
| 1. `new` | Save your idea | - | free |
| 2. `write` | Claude writes the series bible (characters, places, look, episode plan), then each episode as a shot list with dialogue, image prompts and motion prompts | Claude | a few cents |
| 2b. `manual` | No API key? You get one prompt to paste into any chatbot, then `import` its reply | any chatbot | free |
| 3. `cast` | One reference portrait per character and one plate per location, **made once per series** | Higgsfield | small |
| 4. `keyframes` | One still per shot, locked to the cast images so faces stay the same | Higgsfield | small |
| 5a. `draft` | Low-res test clips, only for shots marked `animate: true` | Higgsfield | low |
| 5b. `final` | Full-quality clips, only for the shots you approved | Higgsfield | main cost |
| 6. `edit` | Joins everything, adds the hook text, captions, "TO BE CONTINUED" card and music | ffmpeg on your computer | free |

`make` runs all of these in order and pauses so you can check each step.

---

## 1. Install (one time)

1. Install **Python 3.10+** from python.org.
2. Install **ffmpeg**:
   - Mac: `brew install ffmpeg`
   - Windows: `winget install ffmpeg`
   - Linux: `sudo apt install ffmpeg`
3. In this folder, run:
   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and add your own keys:
   - **Claude:** run `ant auth login` (browser sign-in, no key needed) or create an API key at console.anthropic.com and set `ANTHROPIC_API_KEY`. You can skip this if you use manual mode.
   - **Higgsfield:** create an API key and secret at cloud.higgsfield.ai and set `HF_API_KEY` and `HF_API_SECRET`.

## 2. Make your first episode

```bash
# 1. Start a project (or use --idea-file story.txt for a longer story)
python -m microdrama new revenge-bride --episodes 3 \
  --idea "A maid is humiliated at a gala, then revealed as the heiress who owns the mansion."

# 2. Write the story and all prompts
python -m microdrama write revenge-bride
#    -> projects/revenge-bride/PRODUCTION_PACK.md   (every prompt, ready to read)
#    -> projects/revenge-bride/episodes/ep01.json    (edit any line you like)

# 3. See what it will cost before you spend anything
python -m microdrama estimate revenge-bride

# 4. Free test run with placeholder images (checks everything works end to end)
python -m microdrama --dry-run make revenge-bride --episode 1

# 5. The real thing, step by step, with a check at each stage
python -m microdrama make revenge-bride --episode 1
```

The finished episode is saved to `projects/revenge-bride/output/ep01_<title>.mp4`.

When you're ready for the next episode: `python -m microdrama make revenge-bride --episode 2`.
Episode 2 is written so it picks up the cliffhanger from episode 1.

### Running each step yourself (more control)

```bash
python -m microdrama cast      revenge-bride                 # once per series
python -m microdrama keyframes revenge-bride -e 1
python -m microdrama review    revenge-bride -e 1            # opens a contact sheet (review.html)
python -m microdrama keyframes revenge-bride -e 1 --redo E1-S04   # redo one bad frame
python -m microdrama draft     revenge-bride -e 1
python -m microdrama final     revenge-bride -e 1            # or --only E1-S01,E1-S09
python -m microdrama edit      revenge-bride -e 1
```

### No Claude API key? Use manual mode

```bash
python -m microdrama manual revenge-bride        # writes MANUAL_PROMPT_bible.txt
#   paste it into ChatGPT, Claude.ai, Gemini... and save the JSON reply as bible.json
python -m microdrama import revenge-bride bible.json
python -m microdrama manual revenge-bride -e 1   # same for episode 1
python -m microdrama import revenge-bride ep1.json
```

### No Higgsfield API? Use the website

Open `PRODUCTION_PACK.md`. It lists every prompt in order: Step A (cast), Step B
(keyframes, and which cast images to upload as references), Step C (video prompts for
the animated shots only), and Step D (caption and hashtags). Paste them into the
Higgsfield website. Put the clips you download into `media/ep01/final/E1-S01.mp4` and
so on, then run `edit` for the free final cut.

---

## How it saves credits

1. **Cast once, reuse forever.** Character and location images are made once per
   series and used as references in every keyframe. You don't pay for faces again.
2. **Image first, video second.** Each clip starts from a still you already approved,
   so far fewer video generations get thrown away than with text-to-video.
3. **Only key shots move.** Claude marks establishing shots, inserts and reaction holds
   `animate: false`. They get a free slow zoom in the edit. `format.max_animated_shots`
   caps the number of paid clips per episode.
4. **Draft before final.** Cheap low-res drafts show you the motion. Only approved
   shots go to the expensive final model (`--only`). Set `budget.skip_drafts: true`
   to skip drafts.
5. **Never pays twice.** Everything made is saved in `state.json`. Running a command
   again only makes what's missing. `--redo` is the only way to pay again for a shot.
6. **Hard budget.** It shows the cost and asks before every paid step. It stops before
   going over `budget.max_credits_per_episode`.
7. **5-second shots, short scenes, at most 2 people per shot, close-ups.** These are
   the shots AI video gets right the first time.
8. **Free test runs.** `--dry-run` runs the whole pipeline with placeholder files.

## The drama formula (built in)

Every episode follows this formula. It lives in `microdrama/prompts.py`, so you can
tune it:

- **Hook (0-3 s):** a cold open on the most shocking moment, plus a big text overlay.
- **Setup:** who wants what, in one line.
- **Escalation:** every shot raises the stakes: secrets, threats, betrayals.
- **Twist:** a reveal that flips what we believed.
- **Cliffhanger:** it ends mid-moment on a shocked face or the reveal, with a
  "TO BE CONTINUED" card and a tease for the next part.
- **Series continuity:** each episode opens by paying off the last cliffhanger.

## Settings (`config.yaml`)

- **Higgsfield models:** model IDs and argument names change over time. Copy the
  current ones from cloud.higgsfield.ai into `higgsfield:`. Run
  `python -m microdrama check-models` to send one test job per model.
- **`credits_per_call`:** the numbers in the file are examples. Put in the real prices
  from your Higgsfield plan so estimates and budgets are right.
- **Look and length:** `style.default_look`, `format.episode_length_sec`,
  `format.language`, captions, music (`edit.music_file`, which must be a track you
  have the rights to) and your own font (`edit.font_file`).
- **One config per client:** `python -m microdrama --config client-a.yaml make ...`

## Project folder

```
projects/<name>/
  idea.txt                 your idea
  bible.json               characters, places, look, episode plan
  episodes/ep01.json       shot list: dialogue, image_prompt, motion_prompt, animate
  PRODUCTION_PACK.md       every prompt, for reading or pasting into Higgsfield by hand
  prompts.csv              the same prompts as a spreadsheet
  media/cast/              character sheets + location plates
  media/ep01/keyframes/    one still per shot
  media/ep01/draft|final/  video clips
  media/ep01/review.html   contact sheet to approve shots
  output/ep01_<title>.mp4  the finished episode
  state.json               what was already made (the credit saver)
```

See `examples/the-second-wife/` for a full worked example: a 3-episode bible, an
11-shot episode 1, and its production pack.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Higgsfield key missing" | Put `HF_API_KEY` and `HF_API_SECRET` in `.env` |
| "Higgsfield error for model ..." | The model ID or an argument name changed. Update `config.yaml` and run `check-models` |
| A face changes between shots | Redo the cast image you like least, then `keyframes --redo` the shots it's in. Keep the character's `look` text identical in every `image_prompt` |
| Flagged as unsafe | Soften that shot's wording in `episodes/epXX.json`, then `--redo` it |
| Over budget | Set fewer shots to `animate: true`, use `final --only ...`, or raise the budget |
| Stopped halfway | Run the same command again. It picks up where it stopped |
