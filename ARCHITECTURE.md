# Memorias — Architecture Contract (binding for all 6 files)

No external assets. Only `pygame` (+ stdlib). Runtime: pygame-ce API.
Every sprite, tile, tree, rock, light, shadow, VFX, icon, font fallback and audio waveform is generated
procedurally at runtime. The only files written at runtime are the save game (`savegame.json`) and the
live options file (`settings.json`) — neither is an asset dependency.

## 0. Module DAG (no cycles)

```
sprites.py   (constants, palette, fonts, all procedural surfaces + rebuilt trees/rocks)   [Turn 1-4]
   ^
world_map.py (tile map, props, colliders, A*, baked chunks, spawn data, canopy fade)       [Turn 1-4]
   ^
entities.py  (Player, enemies, NPCs, interactables, pooled VFX classes)                    [Turn 2]
   ^
engine.py    (Audio synth, Settings, Lighting, Camera, pools, Game loop/state, save/load)  [Turn 2-4]
   ^
ui.py        (all overlay/HUD/title drawing + live settings drawer; duck-types game)       [Turn 3-4]
   ^
main.py      (entrypoint, mixer pre-init)                                                  [Turn 3-4]
```
`sprites.py` imports only `pygame`, `math`, `random`, `functools`. Higher layers may import lower ones.
`entities.py` never imports `engine.py`; it receives `game` and calls the `game.*` API in §5. `ui.py`
never imports `entities` game logic; it imports constants from `engine` (`PRESET_*`, `LIGHTING_*`,
`PARTICLE_*`, `PAUSE_ITEMS`, ...) and duck-types `game`. `engine.py` lazily imports `ui` in
`Game._ui_call(name)`.

## 1. Shared constants (defined in `sprites.py`)

`SCREEN_W=1280, SCREEN_H=720, FPS=60, TILE=32, MAP_W=120, MAP_H=118, CHUNK_TILES=10, CHUNK_PX=320` (shared default for Map 2+ subclasses; **Map 1 `WorldMap` (`citadel`)** is independently expanded to `CITADEL_MAP_W=172, CITADEL_MAP_H=170` with `CITADEL_OFFSET_X=0, CITADEL_OFFSET_Y=52`, `CITADEL_MAP_V=2` via `_shift(tx, ty)`).
Directions: `DIR_DOWN=0, DIR_LEFT=1, DIR_RIGHT=2, DIR_UP=3`; `DIR_VEC={0:(0,1),1:(-1,0),2:(1,0),3:(0,-1)}`.
Classes: `CLS_KNIGHT=0, CLS_MAGE=1, CLS_RANGER=2`; `CLASS_NAMES=("Knight","Mage","Ranger")`; `CLASS_IDS=("knight","mage","ranger")`.
Tiles: `T_DEEP=0, T_WATER=1, T_SHALLOW=2, T_GRASS=3, T_GRASS_D=4, T_FOREST=5, T_DIRT=6, T_ROAD=7, T_STONE=8, T_STONE_MOSS=9, T_STONE_CRACK=10, T_WOOD=11, T_SAND=12, T_CAVE=13, T_CRYSTAL=14, T_VOID=15`; `TILE_COUNT=16`; `WATER_TILES=(T_DEEP,T_WATER,T_SHALLOW)`; `PATH_TILES=(T_DIRT,T_ROAD,T_WOOD)`; `STONE_TILES=(T_STONE,T_STONE_MOSS,T_STONE_CRACK)`.

Conventions:
- World pixel = tile * 32. Entity position `(x, y)` = **feet center (ground anchor)**; sprites are blitted bottom-center at the entity position.
- Static `Prop` anchor = `(x, y)` bottom-center **ground anchor `foot_y`**; the art's ground point is `prop_foot_anchor(kind, w, h)`. `sort_y == foot_y == y`.
- **Strict depth sort:** every drawn thing (props, interactables, NPCs, companions, enemies, player, drops) sorts by its bottom-centre ground anchor `foot_y` (ties: type then x). Solid collision for props uses a compact trunk/base footprint, never the canopy/full image.
- Actor hitbox for movement = `pygame.Rect(int(x-10), int(y-12), 20, 12)` (W=20,H=12).
- `tx, ty` in spawn data are **tile units**; pixel = `(tx*TILE, ty*TILE)`.

## 2. `sprites.py` public API

`PAL` (dict name→RGB), `C(name)`.
`font(size, bold=False)`, `text_surf(text, size, color=(240,240,232), bold=False, shadow=True)` (cached RGBA Surface; silent font fallback).
`surface(w,h)` (SRCALPHA), `soft_glow(radius, color)`, `shadow_surf(w,h)`, `vfx_arc(radius, color, width=6, span=140)`, `ring_surf(radius, color, width=4)`, `proj_surface(kind)`.
`icon(name, size=32)`; `tile_surface(kind, variant)` 32×32; `edge_overlay(group, mask)`; `decal_surface(name, variant)`.
`PROP_FRAMES` dict `name -> (frames, fps)`; `PROP_NAMES`; `prop_surface(name, variant=0, frame=0)` bottom-center anchored art.
Prop names: `tree_oak, tree_willow, tree_pine, tree_dead, bush, rock, rubble, crystal_big, crystal_small, crystal_cluster, pillar, pillar_intact, arch, statue, fountain_broken, ruin_wall, house_a, house_b, house_c, shop_stall, forge, well, signpost, lantern_post, torch_wall, brazier, campfire, waystone, shrine, relic_pedestal, chest, gate_sealed, bridge_rail, waterfall, obelisk, bookshelf, lectern, log, fern, reeds, mushroom_giant, stalagmite, crystal_small, crystal_cluster` (variants select palette/moss/size forms).
`TREE_KINDS=("tree_oak","tree_willow","tree_pine","tree_dead")`, `CANOPY_KINDS=TREE_KINDS+("arch",)`.
`prop_foot_anchor(kind, w, h) -> (ax, ay)` bottom-centre ground anchor for a prop image of size `w×h` (trees/rocks use authored `_FOOT_ANCHORS`; default `(w//2, h)`); `prop_canopy_offsets(kind, w, h)` canopy rects relative to the anchor for arch/tree fade checks.
`actor_surface(kind, dir=DIR_DOWN, frame=0, moving=False, action=0)` bottom-center anchored; `ACTOR_KINDS = ("knight","mage","ranger","villager_a","villager_b","villager_c","elder","merchant","blacksmith","companion","skeleton","archer","caster","brute","slime","warden","hollow_king")`.

**Art notes (Turn 4):** trees are organic multi-cluster layered crowns with 3–4 hue-shifted emerald/moss/gold highlight tiers, tapered bark-textured trunks, flared roots, bottom-edge AO and consistent top-left sunlight; oak, pine, mossy willow and deadwood variants. Rocks are faceted shaded boulders with dark outlines, top-left specular rims, weathered cracks, north-edge moss caps and contact shadows; boulders, rubble, crystal clusters and ruin pillars. All anti-aliased polygons/circles, no pixelated upscales.

## 3. `world_map.py` public API

Zones: `Z_VILLAGE=0, Z_FOREST=1, Z_RIVER=2, Z_COURTYARD=3, Z_CLOISTER=4, Z_LIBRARY=5, Z_CAVERN=6, Z_SECRET=7, Z_SANCTUARY=8, Z_WILDS=9`; `ZONE_NAMES`; `ZONE_DARK=(Z_CAVERN, Z_SECRET, Z_SANCTUARY)`; `BLOCK_TILES=frozenset({T_DEEP,T_WATER,T_VOID})`.

`class Prop`: slots `kind, variant, x, y, sort_y, foot_x, foot_y, frames, fps, light, rect, solid, canopy, fade, fade_target, scatter, removed`. `light = None` or `(radius_px, (r,g,b))`. `rect` = image draw rect. `foot_x/foot_y/sort_y` = ground anchor used for strict depth sort (`foot_y == y`). `solid` = compact trunk/base collision footprint (never canopy/full image). `canopy` = tuple of cached canopy world-px Rects (trees/arches). `fade` (0..1) is lerped toward `fade_target` each frame.
`class POI`: slots `id, name, kind, x, y, zone` (px).

`class WorldMap`:
- attrs: `grid` `[y][x]` ints; `zone_grid` `[y][x]` ints; `props` list; `canopy_props` list (trees + arches with canopy rects); `chunks` dict `(cx,cy)->Surface(320,320)`; `blocked` `[y]` bytearray (A* occupancy); `mini_colors`; `prop_cells`, `collider_cells` (internal spatial hash tile→indices), `colliders` list of solid Rects; `exclusion` masks (roads 748 / bridges 192 / doors 456 tiles), `placement_stats`.
- `player_start = (px, py)`; `npc_spawns`, `enemy_spawns`, `boss_spawns`, `waystones`, `campfires`, `shrines`, `chests`, `relics`, `gates`, `pois` unchanged in shape.
- **Deterministic placement validation:** every tree/rock is validated before placement against minimum spacing, and exclusion masks around roads, bridges, doors, NPCs, waystones, chests, quest relics, player and enemy spawns. `_flood_reachable()` / `_validate_reachability()` flood-fill the walkable grid from the player start and guarantee all 6 POIs remain reachable (removed: 0).
- methods: `tile(tx,ty)`, `tile_at_px(x,y)`, `walkable_tile(tx,ty)`, `zone_at(x,y)`, `tile_blocked(tx,ty)`, `nearest_walkable(tx,ty,radius=8)`, `rect_collides(rect)`, `colliders_near(rect)`, `move_rect(rect, dx, dy, extra=None)`, `find_path(sx, sy, tx, ty, max_nodes=1600)`, `visible_props(cam_rect)` → props in view **sorted by `(foot_y, x)`** (cached per view), `pick_canopy_props(view)` → canopy props intersecting the view, `update_canopy_fade(px, py, dt)` → sets each canopy prop's `fade_target=1` when the player body box `Rect(px-13, py-46, 26, 44)` overlaps one of its cached `canopy` rects and the player is behind it (`py <= foot_y + 6`), else 0, and lerps `fade` toward the target (~9/s exponential); `None` player resets all targets to 0. `draw_ground(target, cam_x, cam_y)` blits layers 1–3 chunks.
- Static colliders are registered for every prop's compact `solid_rect` and for interactables (waystones, campfires, shrines, chests, relic pedestals).

## 4. `entities.py` public API

Constants: `HITBOX_W=20, HITBOX_H=12`; FSM states `ST_IDLE, ST_PATROL, ST_ALERT, ST_CHASE, ST_ATTACK, ST_RECOVER, ST_STUN = range(7)`; `ENEMY_NAMES`.
Pooled VFX classes (`active`, `update(dt, game)`, `draw(target, cam_x, cam_y)`): `Particle, DamageNumber, SlashArc, RingFX, AfterImage, Projectile, Drop`.
`class Pool: __init__(factory, cap); spawn(); update(dt, game); __iter__`.
Actors: `Player(game, cls, x, y)` (same fields/methods as before, reads `game.just`, `game.mouse_just`, `pygame.key.get_pressed()`), `Enemy` + subclasses/`make_enemy`, `NPC`, `Companion`, interactables `Waystone, Campfire, Shrine, Chest, RelicPedestal, Gate` (attrs unchanged).

## 5. `engine.py` public API (what entities/ui may call)

Constants: `SAVE_PATH`, `SETTINGS_PATH` (module global read at `Game()`/`Settings()` call time), `SETTINGS_VERSION=1`, `PRESET_ORDER=("low","medium","high","ultra","custom")`, `PRESET_NAMES`, `LIGHTING_ORDER=("off","basic","soft","ray")`, `LIGHTING_NAMES`, `PARTICLE_STEPS=(0.25,0.5,1.0,1.5)`, `PARTICLE_NAMES`, `GFX_DEFAULTS`, `AUDIO_DEFAULTS`, `GFX_TOGGLES`, `AUDIO_KEYS`, `SETTINGS_SLIDERS=("gfx_screen_shake","audio_master","audio_sfx","audio_ambient")`, `PRESETS`; `DIFF_ORDER`, `DIFF_NAMES`, `DIFF_DESC`, `DIFFICULTY`, `ITEMS`, `PERKS`, `CLASS_DATA`, `SFX_NAMES`, `AMBIENT_NAMES`, `PAUSE_ITEMS` (5 entries: `pause_resume, pause_save, pause_settings, pause_title, pause_quit`).
Helpers: `frost_surface(screen)`.

### 5.1 Audio engine
- Mixer pre-initialized at **44100 Hz, -16-bit signed, 2 channels, buffer 512** (`pygame.mixer.pre_init`, main.py + Audio). 16 mixer channels; **0–2 reserved for ambient loops, 3–15 for SFX**.
- Every cue is synthesized procedurally at 44.1 kHz stereo from a fast buffer-based `_synth_bank`: smooth envelopes with ≥8 ms fade-in and ≥12 ms fade-out, `math.tanh` normalize/soft-clip, two-term sine recurrences, Chamberlin SVF band noise, stereo pan/Haas encode. Multi-layered cues: band-filtered noise whoosh sweep, sine-punch drop + transient crack hit, metallic FM parry bell, harmonic chime arpeggio coin, shimmer chord-sweep spell; pitch/gain variation per play.
- Per-sound cooldown throttling (~60–90 ms) so combat never stacks or distorts.
- Ambient beds (`wind`, `water`, `fire`) loop seamlessly on channels 0–2 with equal-power crossfaded mixing and per-frame lerped distance attenuation (no seams/pops); exponential smoothing of targets.
- Silent no-op fallback when mixer init/sound synthesis fails.
- `class Audio`: `.ok`, `.muted`, `.channels`; `play(name, x=None, y=None, vol=1.0)` (world-x attenuation is applied by `Game.sfx` before calling), `set_volumes(master=None, sfx=None, ambient=None, muted=None)`, `toggle_mute()`, `start_ambient()`, `update_ambient(zone, dt, water_dist, fire_dist)`, `stop()`. Live bus volumes/mute are applied to active channels via `_refresh_channels`.

### 5.2 Settings
`class Settings(path=None)`: `.preset`, `.gfx` (validated dict), `.audio` (`master, sfx, ambient, muted`), `.loaded`, `.last_error`, `.path`.
- `load()` validates every key with safe defaults (missing/corrupt/non-dict file → defaults, `loaded=False`); a valid saved preset supplies the base values for keys absent from `graphics` (e.g. `{"preset":"low"}` restores Low), every present key is validated/overridden individually, and a preset whose resolved values do not match its spec (or an unknown preset) resolves to `"custom"`. `save()` writes JSON atomically (`.tmp` + `os.replace`). `to_dict()` = `{version, preset, graphics, audio}`.
- `apply_preset(name)` → bool (only visual keys `lighting, volumetric, cloud_shadows, water_reflections, bloom, particle_density, screen_shake`; `vsync`, `fps_counter` and audio are never touched). `set_gfx(key, value)` (always marks `preset="custom"`, returns changed bool), `toggle_gfx(key)`, `set_audio(key, value)`, `reset()` (High defaults + default audio), `particle_scale()`.
- Presets: `high` default = `lighting="soft"`, all visual toggles on, particles 1.0, shake 1.0, vsync True, fps False; `ultra` = `lighting="ray"`, particles 1.5; `medium` = soft, no volumetric, no water reflections, particles 1.0, shake 0.8; `low` = basic, particles 0.5, shake 0.5.

`class Lighting(game)` — dual-layer raytraced-style lighting (Ultra/Max):
- Gathers at most ~10 visible lights closest to the focus (`ray_light_cap`): player lantern, prop lights, campfires, unlocked waystones, active relic pedestals, glowing shrines, bosses, projectiles. Stats: `.stats` (`mode, lights, rays, dynamic_rays, cached, gi_edges, bloom`), `.shaft_stats` (`beams, motes`), `.water_stats` (`tiles, glints, streaks`), `.cloud_offset`.
- Modes `off / basic / soft / ray`:
  - `off`: no darkness mask; cloud/water/shaft/bloom toggles still work independently.
  - `basic`: half-res ambient zone tint dark layer only (cheapest).
  - `soft`: half-res dark layer + soft additive colour pools, wide atmospheric halos and GI ground rings (smoothscaled into reused full-size destination Surfaces).
  - `ray`: quarter-res (320×180) dark + additive colour lightmaps. Sharp-yet-soft visibility cones: 96 rays (radius ≥ 205), 72 (≥ 150), 48 (small torches) cast against frustum-culled occluder AABBs from `world.collider_cells` (≤300 occluders, cached by view cell key). Static light polygons are cached per light uid + occluder signature; dynamic lights (player, boss, projectiles) are throttled (~0.10 s and >14 px movement, budget ≤3 recompute per frame). Cone masks are carved from darkness with cached radial gradients and added as masked colour cones, blended with wide low-frequency unmasked halos. 2D GI: dim additive lines along light-facing occluder edges tinted with the light colour (amber/cyan/crimson/gold) plus cached GI ground halo rings.
- Multi-pass additive bloom around emissive sources (cached premultiplied-RGB `_add_glow_surf` sprites, dict-capped, no per-frame Surface allocations). Volumetric sun shafts: cached diagonal beam sprites anchored to canopies/arches (`pick_canopy_props`) with pulsing `set_alpha` and deterministic dust motes drifting inside each beam. Drifting cloud-shadow bands on a cached seamless `SCREEN_W×720` layer scrolled by time/camera. Water FX: cached water-chunk tile index; per-tile twinkling specular glints, waterfall vertical foam streaks, and coloured rippled vertical reflection streaks near water for nearby lights.
- `Game._draw_darkness(cx, cy)` delegates to `lighting.draw(cx, cy, camera.view())`, called in `draw()` after `_draw_world`.

### 5.3 Game
- core attrs (additions): `settings` (`Settings`), `lighting` (`Lighting`), `settings_open` (bool), `settings_tab` (`"graphics"|"audio"`), `settings_drag` (hotkey or None), `_vsync_applied`, `_faded_props` (faded canopy surface cache), `_frame_props`/`_frame_view`, `_water_chunks`, `_water_points`, `_fire_points`. Existing attrs unchanged (`screen, clock, world, camera, audio, player, enemies, npcs, companions, drops, projectiles, particles, texts, slashes, rings, afterimages, waystones, campfires, shrines, chests, relics, gates, state, time, dt, difficulty, diff, flags, relics, waystones_unlocked, defeated, opened, discovered, kills, class_sel, diff_sel, just, mouse_just, debug, fps, frame_ms, ..., ui_hot, dialogue, perk_choices, toasts, menu_index, menu_hover, frost_bg, boss, ending_t`).
- methods callable by entities/ui: existing `sfx`, `notify`, `shake`, `hitstop`, `slowmo`, `spawn_text`, `burst` (**particle count scaled by `settings.particle_scale()`**), `add_slash`, `add_ring`, `add_afterimage`, `spawn_projectile`, `hit_enemies_*`, `damage_player`, `get_nearest_enemy`, `spawn_drop`, `open_dialogue`, `save_game`, `load_game`, `new_game`, `travel_to`.
- settings API: `_apply_display_mode()` (`pygame.display.set_mode((1280,720), vsync=1|0)` with fallback), `_sync_audio_settings()`, `_settings_changed(save=True)` (audio buses, `camera.shake_scale`, vsync only when changed, optional atomic save), `open_settings()`, `close_settings()`, `toggle_mute()`, `_settings_hot(key)`, `_settings_slider_value(key, pos)`, `_settings_drag_to(pos, save=True)`, `_settings_mouse_down(pos, button)`, `_settings_wheel(key, dy)`, `on_hot(key)` (dispatches every UI hotkey incl. settings + pause_settings).
- `Camera.shake_scale` multiplies every `Camera.shake(amount)` call (from `settings.gfx["screen_shake"]`; 0 disables shake).
- `draw()` computes `props = world.visible_props(view)` once, shares it with `_draw_world` and lighting, draws lighting, state UI, then when `settings_open` clears `ui_hot` and calls `ui.draw_settings(self)` before debug/toasts.

## 6. `ui.py` public API

Functions (all `(game)`; each draws to `game.screen` and fills `game.ui_hot[key]=Rect`):
`frost(screen)`; `draw_title(game)`; `draw_play_hud(game)` (adds FPS badge when `settings.gfx["fps_counter"]`); `draw_dialogue(game)`; `draw_pause(game)`; `draw_inventory(game)`; `draw_levelup(game)`; `draw_shop(game)`; `draw_blacksmith(game)`; `draw_travel(game)`; `draw_death(game)`; `draw_victory(game)`; `draw_debug(game)` (now includes lighting stats); `draw_settings(game)`; `bar(...)`.

`draw_settings(game)` is a compact translucent right-side drawer (`x=846, y=8, w=426, h=704`) leaving the viewport centre/left unobstructed for live comparison. It is usable at title, play and pause. Header: preset badge + Close. Tabs: GRAPHICS (preset chips Low/Medium/High/Ultra Max, Lighting Quality cycling Off/Basic/Soft/Ray-Traced, toggles for Volumetric Sunbeams, Cloud & Ground Shadows, Water Reflections, Bloom & Glow, VSync, FPS Counter, Screen Shake slider, Particle Density cycling, active-profile summary) and AUDIO (Master/SFX/Ambient sliders with live %, Mute toggle, live mix summary, Restore Defaults). All rects lie within the 1280×720 screen; sliders are dragged on `game.settings_drag` via the rects stored in `ui_hot`.

Hotkeys registered: title → `class0..2, diff0..2, class_prev, class_next, diff_prev, diff_next, begin, continue, quit, settings_open`; levelup → `perk0..2`; shop → `shop0..N-1, shop_leave`; blacksmith → `smith_weapon, smith_armor, smith_leave`; travel → `travel_<id>, travel_leave`; inventory → `inv_item_<key>, inv_quick0..3, inv_close`; pause → `pause_resume, pause_save, pause_settings, pause_title, pause_quit`; dialogue → `dialogue_next, dialogue_skip`; death → `death_load, death_title`; victory → `victory_continue`; settings drawer → `settings_close, settings_tab_graphics, settings_tab_audio, preset_low, preset_medium, preset_high, preset_ultra, gfx_lighting, gfx_volumetric, gfx_cloud_shadows, gfx_water_reflections, gfx_bloom, gfx_vsync, gfx_fps_counter, gfx_screen_shake, gfx_particle_density, audio_master, audio_sfx, audio_ambient, audio_mute, settings_reset`. Engine's `Game.on_hot(key)` dispatches every hotkey.

## 7. State machine, input & persistence (`game.state`)

`title → play ⇄ {dialogue, levelup, pause, inventory, shop, blacksmith, travel} ; play → dead|victory ; dead → play(title reload)|title`.
- `O` or `F2` opens the live settings drawer at title, play and pause; while open, `_handle_events` routes keys and mouse only to the drawer (`Tab` switches tab, `Esc` closes the drawer only, `R` resets, `M` toggles mute, mouse drags sliders, wheel fine-tunes hovered sliders). `M` toggles mute globally from any screen. In play the simulation freezes (player/enemies hold) while lighting, water, shafts, clouds, FX and camera shake keep animating live. `Esc` in pause resumes; inventory closes on `I`/`Tab`/`Esc`. `F3` debug; `F5` quicksave, `F9` quickload (play only).
- `settings.json` (`SETTINGS_PATH`, atomic tmp replace) stores `{version, preset, graphics, audio}` with per-key schema validation on load; written on every drawer change, mute toggle and close.
- `savegame.json` (`SAVE_PATH`, atomic tmp replace, corrupt/missing → safe `None`), version key `"v": 1`, `"map_v": 2` (legacy `citadel` saves with `map_v < 2` auto-migrate player `(x, y)` by `(CITADEL_OFFSET_X*TILE, CITADEL_OFFSET_Y*TILE)`). Campfires/shrines save; title Continue reads `save_meta`.

## 8. Controls

WASD/arrows move · Mouse aim · LMB basic attack (hold ≥0.4s → charged heavy on release) · RMB timed parry (hold = block) · Space dash (i-frames) · Q/E signature skills · 1–4 quick consumables · F interact · I/Tab inventory · O/F2 live settings drawer · M mute · Esc pause/close · Enter/Space advance dialogue · F3 debug · F5 save · F9 load. Title: A/D class, W/S difficulty, Enter begin, C continue, O settings, Esc quit (mouse clicks also work). Settings drawer: Tab switch tab, click/drag controls, wheel fine-tune sliders, R reset, Esc/Close close.

## 9. Changelog

### Batch 5 — Map Optimization & Cleanup (2026-12-28)
- **River & Walls (`world_map.py`):** Smoothed Silverrun River bend across `y=24..26`; sealed Ruined Cloister wall gap at `y=50, x=72..77` (near `(75, 51)`).
- **Collider Merging (`world_map.py`):** Merged contiguous `ruin_wall` rects horizontally then vertically in `_rebuild_colliders()` (`wall_colliders`, tag `ruin_wall_merged`) and removed leftover debug `print` / unused `before_cnt`.
- **Fog Gates & Training Offset:** Two-way fog gate locking verified; `start_training` offset fixed and synced to web preview (`sync_citadel_web.py` / `Memorias__Map_Explorer_2.html`).
- **Density & Perf (`world_map.py`):** Increased Whispering Forest and meadow prop density; removed redundant per-frame `seen` set and `lambda` allocation in `visible_props()` (using module-level `_PROP_SORT_KEY` and cached `prop_cells.get`); converted `_bake_queue` to `collections.deque` in `prepare_bake_queue()` / `bake_chunk_batch()` for O(1) pops without changing chunk size (`CHUNK_TILES=10`).
