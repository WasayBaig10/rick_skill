---
name: rick-style-short
description: Make a ~60 s vertical (1080x1920, 24 fps) comedy history short in the Rick's Clips STYLE with NO Blender - flat 2D bean-head character rigs (sliced from generated character sheets) acting inside a layered 2.5D world with parallax, one faked key light, real-looking shadows, eased move-land-hold cameras, day-to-night relights, lip-synced chatter on word timings, real sound and one calm music bed. Use when the user asks for a Rick-style cartoon short, wants the rick short skill without Blender, has no Windows PC / GPU, or says "use the rick 2d skill".
---

# Rick-style cartoon short - no-Blender 2.5D pipeline

This is the Blender-free edition of the rick-style-short skill. Same look, same
rules, same discipline - but the world is layered 2.5D images moved by a fake
camera instead of a lit 3D Blender scene. It runs on any machine with Python 3,
Pillow/numpy/scipy and ffmpeg: no GPU, no Windows, no installs beyond pip.
Render time for a 5 s shot at preview quality is seconds, not hours.

It reaches roughly 70-80% of the Rick's Clips look: real parallax, a consistent
key light with matching shadows, day->night relights on a locked shot, cloud
drift, practical light pools, vignette. What it cannot do: true 3D shadows that
wrap around geometry, camera orbits around objects, and relighting from an
arbitrary new sun angle. Do not promise those.

## 0. FIRST RUN: check the machine

Run once, before anything else, and whenever a tool is missing:

| Need | Check | Install |
|---|---|---|
| Python 3.10+ | `python3 --version` | python.org (tick "Add to PATH") |
| Pillow, numpy, scipy | `python3 -c "import PIL, numpy, scipy"` | `python3 -m pip install pillow numpy scipy` |
| ffmpeg | `ffmpeg -version` | winget/`Gyan.FFmpeg`, brew, or apt; or `pip install imageio-ffmpeg` and set `NB_FFMPEG` to its exe |

Optional: `pip install imageio-ffmpeg` gives a bundled ffmpeg; the scripts pick
it up automatically if ffmpeg is not on PATH.

No Blender. No GPU. Explain in plain words, do the work for the user, never
hand them a bare list of commands.

## 1. What's in this skill

| Path | What |
|---|---|
| `no_blender/key_green.py` | Chroma-key the generator's green background (sheets + street skies) to transparency, with despill |
| `no_blender/slice_sheet.py` | Slice a keyed character sheet into rig pieces + `rig.json` (pivots + estimated placements), writes `preview_assembled.png` |
| `no_blender/camlib.py` | EaseCam: move-land-hold camera keys, parallax scales, the fw/s speed metric |
| `no_blender/riglib.py` | Character rig: face states with hard snaps, blinks, breath, sway, distance-driven walking, soft shadow, card shading |
| `no_blender/lipsync.py` | Word timings -> per-frame mouth states (global 2s chatter, m/b/p closed, f/v teeth) |
| `no_blender/lighting.py` | Day/night grade, card shading, light pools, vignette, screen/multiply blends |
| `no_blender/scene.py` | Layered depth planes with true parallax (sky / back / mid / ground) |
| `no_blender/render_shot.py` | Shot spec -> PNG frames (camera, actors, faces, lipsync, shadows, pools, grade, vignette) |
| `no_blender/assemble.py` | Frames -> mp4; audio mix with the kit's LUFS rules |
| `no_blender/gates.py` | The automated gates: freezes, flicker, motion, camera speed |
| `no_blender/make_test_assets.py` | Synthetic sheet + street for smoke tests (never used for real shorts) |
| `example/` | Working example: scene.json, shots.json, vo_words.json |

## 2. Non-negotiable rules (same discipline as the Blender kit)

**Process**
1. **Plan + cost before acting.** State the plan (shots, assets, time) and get a yes. One yes covers only what it named. Local renders may iterate without check-ins once approved.
2. **Change only what was asked.** Every note = the smallest edit on the LAST version the user saw. List the exact changes; change nothing else.
3. **Never overwrite a render.** New `_vN` folder names every time (`frames/s1_v2`, `clips/s1_v2.mp4`).
4. **Iterate until good; judge yourself strictly.** Run the gates, look at frames yourself (contact sheet every 2nd frame + every frame around gags), name every mismatch vs the reference look. Never send a cut you know is bad.
5. **Clip by clip.** Render each shot as soon as it is built and send it alone, starting with the last ~1 s (24 f) of the previous approved shot. No joined master until every shot is approved.
6. **Free assets only.** Backgrounds, props and textures come from the generator or CC0 sources (Poly Haven textures as painting reference). Never paid packs.

**Picture**
7. **Characters stay flat to camera, every frame.** A rig is a stack of flat pieces; there is no 3D rotation, ever. Turning is animated (pieces shift, face swaps), never a skewed card.
8. **One key light.** `lighting.card_shade` gradients every piece from one global direction (`light_dir`, -1 = from screen left) and every shadow offsets the same way. Never paint a light direction into the art; never two shadow directions. Shadows are violet/blue (`(10, 8, 20)`), never brown.
9. **Loose messy characters, refined world.** Bean heads, stick limbs, thick dark outlines, one rig per character, faces front-on. Character pieces come from `slice_sheet.py`; placements are edited in `layout.json` while checking `preview_assembled.png`.
10. **Faces snap, never melt.** Face pieces swap hard at the key frame (`FACE_T = 2`). Eyes/mouths/brows are separate pieces; the head piece is blank.
11. **Nothing passes through anything.** Characters keep a minimum gap; the shadow blob is the only thing allowed under another character's feet. Walk is driven by distance travelled (`ch.step(dx)`), never a cycle in place, so feet never slide.
12. **Camera: move, land, hold.** Keys `(frame, x, z, lens)`; every segment eased (smootherstep); land 6-12 f before the named word; hold 0.5-3.5 s; eye level or slightly above, never low looking up. Speeds in frame-widths/s at the character plane: drift 0.02-0.08, normal <= 0.3; target median ~0.065, and pull out 16-24% of the time. `gates.py` prints the number; < 0.02 = barely moving = fix it.
13. **No freeze frames, ever.** Idle motion (breath bob 0.018 H, sway 0.010 H, arm sway, blinks every 46-96 f) runs every frame; mouth chatter uses the GLOBAL 2s cycle so it never sits still. A requested "freeze" = the action stops while camera and overlays keep moving.
14. **Busy frames, comical staging.** Never a flat sky (`kind: "sky"` layers always carry clouds and scroll); gag props oversized; hero big in frame; layered depth (sky 100-150 m, far buildings 30-50 m, mid 10-20 m, ground 6-8 m, characters 5 m).
15. **Time passing = ONE locked shot relit day->night.** `tod` keys 0->1 while `sky_scroll` races (~14x normal drift), then settles. Practical light pools fade in (`pools` with `tod_from`). Never a dissolve.
16. **Transitions:** within a beat ONE continuous camera move; between scenes a clean hard cut on the voice beat. No crossfades, no whip pans, no swish sounds.

**Sound**
17. **Real recordings only** (Freesound CC0/CC BY, credited), one quiet hit per visible action; foley -36..-40 LUFS, impacts -30..-34; ONE music bed at ~-31 LUFS with 1.5 s fade-in / 2.5 s fade-out; VO -14 LUFS; `amix normalize=0` + limiter. `assemble.py --audio vo.wav=vo music.mp3=music` applies this. Never synthesize SFX, never stack tracks.

**Story**
18. Funny true story, unmade anywhere online; hook in the first 3 s (~12 words); 45-66 s; "You see," turn; payoff on the last word; no CTA. The user approves the script, then the voice take, before anything is built on either.
19. **Characters come from the rig pipeline, never from code-drawn vector art.** Every character in a short MUST be a `slice_sheet.py` rig built from a generated character sheet (Phase A). Drawing characters as clean procedural vector shapes (circles, rounded rectangles, flat fills) produces a flat-illustration look, not this skill's look - treat it as a failed build even if the gates pass. If a rig does not exist for a character yet, generate the sheet, key and slice it FIRST, then animate.
20. **The world is layered 2.5D images, never a flat vector background.** Sky/back/mid/ground planes with parallax depths (`scene.json`), keyed skies, gradient card shading on every character, soft shadow blobs, one light pool per practical. A solid-colour wall behind a character with no layers, no shadow and no grade is not this style; zoomed-out stills must show visible depth separation between at least 3 planes.

**Pace**
21. **A viewer must be able to read every frame.** Hard ceilings, checked at the beat sheet and re-checked at the gates: VO at most ~3.0 words/s (prefer 2.8); every scene at least 3.0 s long (median 4 s or more); at most one cut per VO sentence; for a 45-60 s film that means ~10-14 scenes total. Scenes are held alive by CAMERA MOVES and acting (rule 12-13), not by cutting. If the approved script forces faster pacing than these ceilings, CUT WORDS until it does not - never shrink holds below 3 s and never add cuts. Reject any beat sheet whose cut map violates this before rendering a frame.

## 3. Pipeline

### Phase A - Assets (per character)
1. Generate the character sheet on bright green with the layout: (1) T-pose full character, (2) blank head (NO face), (3) hat, (4) torso, (5) left arm, (6) right arm, (7) legs, (8) 5 mouths, (9) 4 eye pairs, (10) 4 brow pairs - all spaced apart, nothing overlapping, no text.
2. `python -I no_blender/key_green.py sheet.png sheet_keyed.png`
3. `python -I no_blender/slice_sheet.py sheet_keyed.png rigs/<name> --name <name>`
4. Check `rigs/<name>/preview_assembled.png`. Fix mistakes by editing `pieces.json` (rename) and `layout.json` (placements/pivots), then re-run step 3. The head must be BLANK; eyes, nose, mouth, mustache, brows are separate pieces.
5. Add the rig to `shots.json` under `"chars"`.

### Phase B - Sets
Build street/interior layers with the generator (or CC0 images). Key out skies
with `key_green.py`. Write `scene.json`: every layer gets a `depth` in metres
(characters live at 5.0), a `y` screen anchor at the design camera (1080 wide,
lens 28), and a `kind` (`sky` layers scroll; `ground`/`back`/`mid` parallax).
Sky must never be flat. Ground layers must visually plant on the road; the
renderer scales all layer `y` anchors around the ground line.

### Phase C - Beat sheet and camera plan
Per VO sentence: subject, end framing size, hold, how the camera gets there,
acting beats with frame numbers, gag timing (setup >= 1 s, beat 6-12 f, payoff
4-10 f, reaction 18-36 f), transition to next scene. Frame clock:
`f = round((s - T0) * 24) + 1` from `vo_words.json`.

### Phase D - Shots
Write `shots.json`. Per shot: `f0/f1`, `cam` keys (move-land-hold), `tod` keys,
`sky_scroll` keys, `actors` (x, scale0, move, faces `[[frame, eyes, mouth, brows]]`),
`pools`, `vo_words` + `T0`. Then:

```
python -I no_blender/render_shot.py --spec shots.json --shot s1 --out frames/s1_v1 --pct 50
python -I no_blender/gates.py --frames frames/s1_v1 --cam cam_s1.json
python -I no_blender/assemble.py --frames frames/s1_v1 --out clips/s1_v1.mp4 --fps 24
```

`--pct 50` previews at half size; full res = drop the flag. Look at the frames
yourself before sending. Re-render only what changes into a NEW `_vN` folder.

### Phase E - Gates (before sending ANY clip)
`gates.py` checks: `freezes` must be 0; flicker flat-area p99 < 5.0; motion
ratio > 0.6; camera median fw/s printed (0.02-0.3 normal, ~0.065 target).
FAIL = fix, re-render to a new folder, re-run. Then eyeball: contact sheet
every 2nd frame, every frame around gags, shadow direction consistent, nothing
intersecting, faces read. Also check the pace ceilings (rule 21) against the
final cut map: shortest scene >= 3.0 s, median >= 4 s, VO <= 3.0 w/s - a film
that fails these fails even if every other gate passes.

### Phase F - Notes loop
Each user note = smallest edit on the last version they saw, new `_vN`, gates
re-run, send that clip alone with a ~1 s lead-in.

### Phase G - Sound and final
Fetch real SFX (CC0/CC BY, user approves downloads). Mix with `assemble.py
--audio "vo.wav=vo" "music.mp3=music"` (LUFS presets built in). Captions: ask
the user whether to burn 1-2-word white captions at ~70% height; never add
other on-screen text. Final = every shot approved, then assemble the master
(hard cuts, ffconcat, 1080x1920, x264 crf 16 slow) - no crossfades.

## 4. Common failures (already paid for - do not repeat)

Pieces touching in the sheet (slicer merges them) - space everything apart ·
blank head forgotten (face baked in = double face at runtime) · placements
never checked against `preview_assembled.png` (eyes on the chin) · flat sky ·
characters drawn as clean vector shapes in code instead of sliced sheet rigs
(the flat-illustration look; also skips gradient shading and rig faces) ·
solid-colour backgrounds with no depth planes (no parallax, no depth) ·
cutting every 1-2 s because the script is too dense (viewer cannot read a
frame; fix = cut words, not holds) · VO faster than ~3 w/s (slow the TTS rate
or cut words) ·
black gaps under ground layers after a camera move (layers must overlap
generously in y) · vignette crushing the frame (strength > 0.3) · camera
lateral moves measured in tens of metres (x is METRES; a push is z + lens) ·
mouth chatter resetting per word (must be global-cycle) · idle motion so small
it freeze-detects · two shadow directions · brown shadows · melting face
transitions · walk cycle in place (sliding feet) · crossfades · joined master
sent before shots are approved.

## 5. Honest limits vs the Blender kit

- Shadows are soft blobs + card gradients, not cast geometry shadows.
- No camera orbits; the fake camera only translates (x, z) and zooms (lens).
- Day->night is a grade + pools + racing sky, not a true relight.
- Crowds are copies of the same rig with offsets; vary scale/flip to hide it.

If the user later has a Windows PC with an NVIDIA card, the original Blender
kit is the upgrade path - keep the story, beat sheets, rigs and sound.
