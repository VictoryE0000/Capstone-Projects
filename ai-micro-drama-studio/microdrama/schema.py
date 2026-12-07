"""The shape of a series and its episodes.

Claude fills these in, and every later step (prompts, images, videos, edit)
reads them. They are saved as plain JSON in each project folder, so you can
open and hand-edit any line before you spend credits.
"""
from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field

Beat = Literal["hook", "setup", "escalation", "twist", "climax", "cliffhanger"]


class Character(BaseModel):
    id: str = Field(description="short lowercase id, e.g. 'maya'")
    name: str
    role: str = Field(description="e.g. 'heroine', 'villain', 'secret ally'")
    age: int
    look: str = Field(
        description="Locked visual DNA used in every prompt: ethnicity, face, hair, "
        "body type, distinctive marks. Concrete and visual, 30-60 words."
    )
    wardrobe: str = Field(description="Default outfit, concrete and visual")
    personality: str
    secret: str = Field(description="What they hide - fuel for twists")
    voice: str = Field(description="How they sound, for voice-over or casting")


class Location(BaseModel):
    id: str
    name: str
    look: str = Field(description="Visual description used in every prompt for this place")


class EpisodePlan(BaseModel):
    number: int
    title: str
    summary: str
    cliffhanger: str


class SeriesBible(BaseModel):
    title: str
    logline: str = Field(description="One sentence that sells the show")
    genre: str
    tone: str
    visual_style: str = Field(
        description="One style line added to every image prompt so all shots match "
        "(camera, lens, lighting, color grade, film stock)."
    )
    central_question: str = Field(description="The question that keeps viewers watching")
    characters: List[Character]
    locations: List[Location]
    episodes: List[EpisodePlan]


class Line(BaseModel):
    character_id: str = Field(description="character id, or 'narrator'")
    text: str = Field(description="Short spoken line, max 14 words")
    emotion: str


class Shot(BaseModel):
    id: str = Field(description="e.g. 'E1-S03'")
    beat: Beat
    duration_sec: int
    location_id: str
    character_ids: List[str]
    camera: str = Field(description="Shot size + angle + lens, e.g. 'extreme close-up, low angle, 85mm'")
    action: str = Field(description="What happens on screen, in plain words")
    dialogue: List[Line]
    on_screen_text: str = Field(description="Big text overlay, or empty string")
    sound: str = Field(description="Sound effects / music cue")
    image_prompt: str = Field(
        description="Full still-image prompt for the FIRST frame of this shot. Repeats each "
        "visible character's look + wardrobe word for word, the location look, the camera, "
        "the lighting and the series visual_style. No text in the image."
    )
    motion_prompt: str = Field(
        description="Image-to-video prompt: ONE clear camera move + ONE clear action + the "
        "emotion. Under 45 words. Nothing that needs a new character to appear."
    )
    animate: bool = Field(
        description="true = pay for a video clip. false = free slow zoom on the still "
        "(use for establishing shots, reaction holds, inserts)."
    )


class Episode(BaseModel):
    number: int
    title: str
    hook_text: str = Field(description="On-screen text in the first 2 seconds, max 8 words")
    synopsis: str
    shots: List[Shot]
    cliffhanger: str
    next_episode_tease: str = Field(description="One teasing line for the end card")
    post_caption: str = Field(description="Social media caption with a question to drive comments")
    hashtags: List[str]
