# Graphics overhaul

[Back to the main README](../README.md)

Plan and reference for optional visual improvements that leave gameplay, saves
and balance unchanged. Every visual feature is a setting in **Options →
Graphics** and defaults to the original look unless it is a pure quality gain
with no performance cost. Target: 60 fps at 1280×800 on Steam Deck.

Game art (ART/DAT) stays in the player's installation. The repository contains
code, shaders, scripts and documentation only: no extracted frames, upscaled
derivatives or third-party art packs.

## How a frame is drawn

1. **Art decoding** (`source/first_party/tig/src/art.c`). ART files are 8-bit
   palette-indexed. Each frame is converted once into a cached 32-bit
   `TigVideoBuffer` per palette; `tig_art_blit()` resolves flips, critter
   mirroring and palette/blend flags, then calls `tig_video_buffer_blit()`.
2. **World composition on the CPU** (`source/first_party/tig/src/video.c`,
   `tig_video_buffer_blit()`). Tiles, objects, roofs and effects are blitted
   pixel by pixel into an XRGB8888 `SDL_Surface` at **1 art pixel = 1 raster
   pixel**. Blending modes (add, sub, mul, constant/lerped alpha, stipple) and
   colour tints are implemented in this loop.
3. **Lighting** (`source/src/game/light.c`). Ambient indoor/outdoor colour and
   light sources tint art through `TIG_ART_BLT_BLEND_COLOR_LERP` (per-corner
   colours across a tile or sprite) and palette modification; shadows are
   separate blits. Light gradients are therefore linear per sprite rectangle,
   quantised to 8 bits per channel.
4. **Brightness** (`source/src/game/brightness.c`). The in-game brightness
   slider maps to `tig_video_set_gamma()` (1.0–1.9) through the fade path.
5. **Presentation** (`tig_video_flip()`). The surface is uploaded to one
   streaming texture (`SDL_UpdateTexture`) and drawn over the whole output with
   SDL's 2D renderer. Overlays drawn natively at output resolution follow: slides,
   the engine fade, the modern UI (`native_overlay`) and the cursor.
6. **World zoom** (`source/src/ui/modern_ui.c`, `world_zoom_sync()`). Zoom
   resizes the logical raster (`tig_video_resize_logical()`), so the world is
   always composed at 1× and then stretched to the window. On a 1280×800 Deck
   screen the raster is 1280×800 at 100%, 960×600 at the maximum 133% zoom and
   up to 2560×1600 at the minimum 50% zoom, which already composes four times
   the pixels of 100% on the CPU.

Other textures: HD map tiles (`modern_map_cache.inc`), the native cursor
(`mouse.c`), death slide (`slide_ui.c`), movies (`modern_movie.c`) and imported
portraits (`modern_portrait_import.inc`) set `SDL_SCALEMODE_LINEAR` explicitly.

## Findings

- **Scaling filter.** The original presentation uses SDL3's default,
  `SDL_SCALEMODE_LINEAR`: soft edges at any zoom above 100%. The bundled SDL
  3.4.8 offers `SDL_SCALEMODE_PIXELART` (sharp, anti-aliased pixel edges),
  see [Art scaling](#art-scaling).
- **Renderer selection.** The launcher requests Vulkan on Linux, including
  Steam Deck, and falls back to the software renderer if Vulkan crashes at
  startup. `build.sh` compiles SDL without desktop OpenGL, so running the engine
  directly on Linux normally selects OpenGL ES 2. macOS forces OpenGL.
- **No world supersampling.** Because the world is composed at 1×, higher
  resolution sprites cannot appear on screen without a larger world raster.
  An HD sprite override needs a 2× composition path first (coordinates, dirty
  rectangles, hit testing and the CPU blitter all assume 1×). At 2560×1600 the
  CPU blitter would process four times the pixels; this must be measured on a
  Deck before it is enabled.
- **CPU-bound compositor.** All blending happens on the CPU; the GPU only
  stretches one texture. Post-processing (colour grading, bloom) is cheapest
  as a GPU pass on that texture (SDL 3.4 `SDL_GPURenderState` with the GPU
  renderer) or as a single pass over the final surface on the CPU
  (≈1 Mpixel per frame at 1280×800).
- **Lighting precision.** Light tints are linear per rectangle and 8-bit,
  which produces visible steps on large lights. Smoother blending can be done
  inside the existing lerp without changing light data.
- **Additive effects.** Spell effects use `TIG_ART_BLT_BLEND_ADD`; a bloom
  pass can restrict itself to pixels written by additive blits.
- **Build environment.** The engine downloads FFmpeg and SDL at configure
  time. Containers without access to those hosts or the X11/Wayland headers
  cannot build the engine; focused C tests compiled directly remain possible.

## Roadmap

Each item is a separate pull request. Status is tracked in the pull requests
and in this list; an item is ticked only after it is merged.

1. [ ] Renderer audit and roadmap (this document). PR open #1.
2. [ ] **World scaling setting** (labelled *Art scaling* from item 3): *Smooth* (original), *Sharp* (`SDL_SCALEMODE_PIXELART`), *Pixelated* (nearest). Applied to the world texture in `tig_video_flip()`. PR open #2. See [Art scaling](#art-scaling).
3. [ ] **Sharper UI and portrait scaling**: the same choice for game art drawn by the Renaissance interface (cursor, item and interface icons, classic portraits). Depends on 2. PR open (branch `graphics/ui-art-scaling`). See [Interface art](#interface-art).
4. [ ] **Shader upscaling (optional)**: an edge-aware filter (sharp-bilinear or xBR-class) through `SDL_GPURenderState`, with automatic fallback to item 2 when the GPU renderer is unavailable. Depends on 2.
5. [ ] **Smoother light blending**: higher-precision colour lerp and ordered dithering in the light tint path. Setting: *Original* / *Smooth*.
6. [ ] **Colour grading**: optional LUT (`.cube` in the player's game folder) and saturation/contrast presets applied once per frame. Default off.
7. [ ] **Spell bloom**: subtle glow limited to additive-blended effects, half-resolution blur. Default off. Depends on 4 or a CPU fallback.
8. [ ] **2× world composition prototype**: render the world raster at 2× behind a setting; measure CPU cost on a Deck. Prerequisite for 9.
9. [ ] **HD sprite override loader**: load `ArcanumModern/hd-art/<art path>/<frame>.png` from the game folder when present, per frame, with offset, palette-tint and alpha handling; fall back to the original frame. Depends on 8.
10. [ ] **`tools/hd-art/` pipeline**: local script (Apple Silicon, Python, Real-ESRGAN-class model via ComfyUI or MLX) that extracts frames from the player's installation, upscales them with alpha and palette care, and writes the override folder. Outputs are gitignored and never committed. Depends on the folder layout of 9.
11. [ ] **Steam Deck graphics preset**: one action that selects tested values for items 2–9 at 1280×800. Depends on the items it configures.

## Art scaling

**Options → Graphics → Art scaling**, stored as `WorldScaling` in
`modern-ui/settings.ini` (0–2). It applies immediately.

| Value | Filter | Look when enlarged |
| --- | --- | --- |
| 0 Smooth (default) | `SDL_SCALEMODE_LINEAR` | Original soft image |
| 1 Sharp | `SDL_SCALEMODE_PIXELART` | Crisp pixels, only the seams are blended |
| 2 Pixelated | `SDL_SCALEMODE_NEAREST` | Hard pixels, uneven widths at fractional zoom |

- The setting changes the image only when the world raster is enlarged. At 100%
  zoom and native resolution all three are identical, and zooming out always
  uses the bilinear filter because the others would drop pixels. On Steam Deck
  the range where it matters is above 100% and up to the maximum 133% zoom.
- *Sharp* needs SDL's pixel-art shader: Vulkan, OpenGL, Metal, Direct3D 11/12.
  SDL 3.4.8 treats it as nearest on OpenGL ES 2, Direct3D 9 and the software
  renderer, where *Sharp* therefore looks like *Pixelated*.
- Cost: no CPU work and no extra pass. *Sharp* adds a few shader instructions
  per output pixel in the existing full-screen draw. Not yet measured on a Deck.
- The filter covers everything in the world raster, including classic (F9)
  interface art, and the game art drawn by the Renaissance interface (see
  [Interface art](#interface-art)).

Deck checklist:

1. Load a save in a town, zoom in fully, then compare the three values from
   **Options → Graphics**. *Sharp* should show clearer edges than *Smooth*.
2. Walk and pan the camera at full zoom; look for shimmering or crawling edges.
3. Return to 100% zoom: the three values should look the same.
4. Zoom out fully: no missing lines or sparkling, whatever the value.
5. Restart the game and confirm the value was kept and 60 fps still holds.

### Interface art

The Renaissance interface draws some original game art itself, at the
interface scale rather than through the world raster. These draws follow the
same setting:

- the cursor (`tig_mouse_display_native()`) and the interface cursor drawn
  over menus and panels;
- item and interface icons decoded from ART (`art_get()`): inventory, hotkeys,
  the clock and written book pictures;
- classic BMP portraits in the character sheet and tactical combat panel.

`tig_video_art_scale_mode()` converts the destination to output pixels
(logical presentation × render scale) and applies the rule above: enlarged
draws use the chosen filter, 1:1 draws are unaffected and reduced draws stay
bilinear. Each draw sets the filter, because one texture can be enlarged in
one panel and reduced in another.

Not affected: HD portrait and inventory PNGs, save thumbnails, fonts, the
interface's own PNG artwork (menu background, HUD, death slide), movies and HD
map tiles. These are high-resolution images or are usually reduced, where a
sharp filter would only add aliasing. Weapons drawn rotated in hotkey slots
stay bilinear, because nearest sampling makes rotated pixel art jagged.

Cost: one filter change per affected draw, no extra pass and no CPU pixel
work.

Deck checklist:

1. With *Sharp*, open the inventory and character sheet: item icons and the
   portrait should show crisp pixels instead of a soft blur.
2. Move the mouse cursor (or the gamepad cursor) over the world and over a
   menu: both cursors should be crisp with *Sharp* and *Pixelated*.
3. Check the clock in the top bar and a hotkey slot holding a long weapon: no
   seams in the clock, and the rotated weapon stays smooth.
4. Switch back to *Smooth*: icons, portraits and cursor look as before.

## Testing on Steam Deck

Each item lists its own Deck checklist here once implemented. Common checks:
enable the performance overlay (Quick Access → Performance), confirm 60 fps in a
busy town (Tarant) and during spell effects, and compare zoom levels 100% and
133% with the camera moving.
