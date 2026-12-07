# Reseller Guide

How to package and sell AI Micro Drama Studio as a plug-and-play product.

## What your buyer gets

- The `ai-micro-drama-studio` folder (code, `config.yaml`, README, example series).
- A finished sample episode you rendered yourself, to show the quality.
- `examples/the-second-wife/PRODUCTION_PACK.md`, to show what the tool produces.

Ship it **without** your `.env` file and **without** your `projects/` folder.
Every buyer uses their own Claude and Higgsfield accounts, so you never pay for
their generations.

## Package options

| Tier | What's included | Who it suits |
|---|---|---|
| Prompt Pack | `MANUAL_PROMPT` method + PRODUCTION_PACK template, no code | creators who use the Higgsfield website only |
| Studio | the full tool, with setup video | creators comfortable running a command |
| Done-for-you | you run `make` for their story and deliver the .mp4 + pack | businesses, brands |

## White-label in 5 minutes

- Change the name in `microdrama/cli.py` (`BANNER`) and the README title.
- Put your house style in `config.yaml` → `style.default_look`.
- Change the writing formula in `microdrama/prompts.py` (genres, tone, rules).
- Ship one `config.yaml` per niche, e.g. `config-romance.yaml` or `config-horror.yaml`,
  and run it with `--config`.

## Before you sell, check

- Higgsfield's and Anthropic's terms of service, for commercial use of outputs and
  reselling access. Buyers must accept these themselves when they create accounts.
- That music and fonts you bundle are licensed for redistribution, or leave them out.
- That `credits_per_call` and model IDs in `config.yaml` match current Higgsfield
  pricing, and run `check-models` once.
- That sample episodes you show are original. Don't advertise with characters,
  titles or likenesses from existing shows or real people.
