"""Step 6: the final edit, done for free on your computer with ffmpeg.

For each shot it uses the best file it has:
    final clip  >  draft clip (if allowed)  >  keyframe with a slow zoom (free)
then adds the hook text, dialogue captions, a "TO BE CONTINUED" end card with
the next-episode tease, and optional music.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List, Tuple

from .higgsfield import Studio
from .project import Project
from .schema import Episode


def _run(cmd: List[str]) -> None:
    if shutil.which(cmd[0]) is None:
        raise SystemExit("ffmpeg is not installed. See README, step 1.")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"ffmpeg failed:\n{' '.join(cmd)}\n{res.stderr[-2000:]}")


def _has_audio(path: Path) -> bool:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(res.stdout.strip())


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "160k"]


def _clip_segment(src: Path, out: Path, dur: float, W: int, H: int, fps: int, keep_audio: bool) -> None:
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},setsar=1,"
          f"tpad=stop_mode=clone:stop_duration={dur}")
    cmd = ["ffmpeg", "-y", "-i", str(src)]
    if keep_audio and _has_audio(src):
        cmd += ["-vf", vf, "-af", f"apad=whole_dur={dur}", "-map", "0:v", "-map", "0:a"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-vf", vf, "-map", "0:v", "-map", "1:a"]
    _run(cmd + ["-t", f"{dur}"] + ENC + [str(out)])


def _still_segment(img: Path, out: Path, dur: float, W: int, H: int, fps: int, darken: bool = False) -> None:
    frames = int(dur * fps)
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='min(zoom+0.0007,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s={W}x{H}:fps={fps},setsar=1")
    if darken:
        vf += ",eq=brightness=-0.22:saturation=0.6,gblur=sigma=6"
    _run(["ffmpeg", "-y", "-i", str(img), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
          "-vf", vf, "-map", "0:v", "-map", "1:a", "-t", f"{dur}"] + ENC + [str(out)])


# ------------------------------------------------------------------ captions
def _t(sec: float) -> str:
    h, rem = divmod(max(sec, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def _ass(ep: Episode, timeline: List[Tuple[float, float]], cfg: dict, end_start: float, end_dur: float,
         font: str) -> str:
    e = cfg["edit"]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {e['width']}
PlayResY: {e['height']}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,{font},96,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,3,8,70,70,330,1
Style: Overlay,{font},64,&H0000E5FF,&H000000FF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,5,2,8,70,70,260,1
Style: Dialog,{font},66,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,1,0,0,0,100,100,0,0,1,5,2,2,80,80,420,1
Style: End,{font},104,&H000000FF,&H000000FF,&H00FFFFFF,&H00000000,1,0,0,0,100,100,2,0,1,3,0,5,60,60,0,1
Style: Tease,{font},62,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,1,0,0,100,100,0,0,1,4,0,2,90,90,640,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    hook_end = min(e["hook_text_seconds"], timeline[0][1] if timeline else 3)
    ev.append(f"Dialogue: 1,{_t(0)},{_t(hook_end)},Hook,,0,0,0,,{{\\fad(120,200)}}{_esc(ep.hook_text.upper())}")
    for shot, (start, end) in zip(ep.shots, timeline):
        if shot.on_screen_text and not (shot is ep.shots[0] and shot.on_screen_text == ep.hook_text):
            s0 = max(start, hook_end) if shot is ep.shots[0] else start
            ev.append(f"Dialogue: 1,{_t(s0)},{_t(min(end, s0 + 2.5))},Overlay,,0,0,0,,"
                      f"{{\\fad(150,150)}}{_esc(shot.on_screen_text)}")
        if not cfg["edit"].get("burn_captions", True) or not shot.dialogue:
            continue
        slot = (end - start) / len(shot.dialogue)
        for i, line in enumerate(shot.dialogue):
            a = start + i * slot + 0.15
            ev.append(f"Dialogue: 0,{_t(a)},{_t(a + slot - 0.2)},Dialog,,0,0,0,,{_esc(line.text)}")
    ev.append(f"Dialogue: 2,{_t(end_start + 0.2)},{_t(end_start + end_dur)},End,,0,0,0,,"
              f"{{\\fad(300,0)}}{_esc(e['end_card_text'])}")
    ev.append(f"Dialogue: 2,{_t(end_start + 0.6)},{_t(end_start + end_dur)},Tease,,0,0,0,,"
              f"{{\\fad(300,0)}}{_esc(ep.next_episode_tease)}")
    return head + "\n".join(ev) + "\n"


# ------------------------------------------------------------------ main
def assemble(studio: Studio, project: Project, n: int, allow_draft: bool = True) -> Path:
    cfg = studio.cfg
    e = cfg["edit"]
    W, H, fps = e["width"], e["height"], e["fps"]
    ep = project.episode(n)
    work = project.p(*(["dry-run"] if studio.dry_run else []), "media", project.ep_dir(n), "edit", "x").parent
    segs: List[Path] = []
    timeline: List[Tuple[float, float]] = []
    t = 0.0
    report = []

    for i, s in enumerate(ep.shots):
        out = work / f"{i:02d}_{s.id}.mp4"
        final = studio.done("final_video", s.id)
        draft = studio.done("draft_video", s.id) if allow_draft else None
        still = studio.done("keyframe_image", s.id)
        dur = float(s.duration_sec)
        if final or draft:
            _clip_segment(final or draft, out, dur, W, H, fps, e.get("keep_clip_audio", False))
            report.append(f"  {s.id}: {'final' if final else 'DRAFT'} clip")
        elif still:
            _still_segment(still, out, dur, W, H, fps)
            report.append(f"  {s.id}: still + slow zoom (free)")
        else:
            raise SystemExit(f"  No image for {s.id} yet. Run: keyframes {project.name} --episode {n}")
        segs.append(out)
        timeline.append((t, t + dur))
        t += dur

    end_dur = float(e["end_card_seconds"])
    last_still = studio.done("keyframe_image", ep.shots[-1].id)
    end_seg = work / "99_endcard.mp4"
    _still_segment(last_still, end_seg, end_dur, W, H, fps, darken=True)
    segs.append(end_seg)

    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in segs), encoding="utf-8")
    joined = work / "joined.mp4"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined)])

    font = Path(e["font_file"]).stem if e.get("font_file") else "Arial"
    (work / "captions.ass").write_text(_ass(ep, timeline, cfg, t, end_dur, font), encoding="utf-8")
    vf = "ass=captions.ass"
    if e.get("font_file"):
        vf += f":fontsdir={Path(e['font_file']).resolve().parent}"

    prefix = "DRY-RUN_" if studio.dry_run else ""
    final_out = project.p("output", f"{prefix}{project.ep_dir(n)}_{_safe(ep.title)}.mp4")
    cmd = ["ffmpeg", "-y", "-i", joined.name]
    music = e.get("music_file")
    if music and Path(music).exists():
        cmd += ["-stream_loop", "-1", "-i", str(Path(music).resolve()), "-filter_complex",
                f"[0:v]{vf}[v];[1:a]volume={e.get('music_volume', 0.25)}[m];"
                f"[0:a][m]amix=inputs=2:duration=first[a]", "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-vf", vf]
    cmd += ENC + ["-movflags", "+faststart", str(final_out.resolve())]
    res = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"ffmpeg failed in the final edit:\n{res.stderr[-2000:]}")
    print("\n".join(report))
    return final_out


def _safe(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")[:40]
