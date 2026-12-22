#!/usr/bin/env python3
"""Check that interface art from the game follows the Art scaling setting.

The filter is computed in output pixels, so logical presentation and render
scale must be applied before deciding between enlargement and reduction.
Every draw of a shared ART texture must set its filter, because the texture
keeps whatever mode the previous draw left on it.
"""
from pathlib import Path
import os
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
video = (root / 'source/first_party/tig/src/video.c').read_text()
header = (root / 'source/first_party/tig/include/tig/video.h').read_text()
mouse = (root / 'source/first_party/tig/src/mouse.c').read_text()
ui_dir = root / 'source/src/ui'
ui = (ui_dir / 'modern_ui.c').read_text()


def between(source, start, end):
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


enum = re.search(r'typedef enum TigVideoWorldScaling \{.*?\} TigVideoWorldScaling;', header, re.S).group()
scaling = between(video, 'static TigVideoWorldScaling world_scaling', '// 0x51F8F0')

code = r'''
#include <assert.h>
#include <stdbool.h>
typedef enum { SDL_SCALEMODE_NEAREST, SDL_SCALEMODE_LINEAR, SDL_SCALEMODE_PIXELART } SDL_ScaleMode;
typedef enum { SDL_LOGICAL_PRESENTATION_DISABLED, SDL_LOGICAL_PRESENTATION_STRETCH,
    SDL_LOGICAL_PRESENTATION_LETTERBOX } SDL_RendererLogicalPresentation;
typedef struct { float x, y, w, h; } SDL_FRect;
typedef struct SDL_Renderer {
    float scale_x, scale_y;
    int logical_w, logical_h;
    SDL_RendererLogicalPresentation mode;
    SDL_FRect presentation;
} SDL_Renderer;
static bool SDL_GetRenderScale(SDL_Renderer* r, float* x, float* y)
{ *x = r->scale_x; *y = r->scale_y; return true; }
static bool SDL_GetRenderLogicalPresentation(SDL_Renderer* r, int* w, int* h, SDL_RendererLogicalPresentation* m)
{ *w = r->logical_w; *h = r->logical_h; *m = r->mode; return true; }
static bool SDL_GetRenderLogicalPresentationRect(SDL_Renderer* r, SDL_FRect* rect)
{ *rect = r->presentation; return true; }
''' + enum + '\n' + scaling + r'''
int main(void)
{
    /* Deck: 1280x800 output, interface canvas letterboxed 1:1. */
    SDL_Renderer deck = { 1, 1, 1280, 800, SDL_LOGICAL_PRESENTATION_LETTERBOX, { 0, 0, 1280, 800 } };
    /* Interface canvas 1920x1080 shown on a 1280x720 window: factor 2/3. */
    SDL_Renderer small = { 1, 1, 1920, 1080, SDL_LOGICAL_PRESENTATION_LETTERBOX, { 0, 0, 1280, 720 } };
    /* No logical presentation, 1.5 render scale (e.g. scaled HUD panels). */
    SDL_Renderer scaled = { 1.5f, 1.5f, 0, 0, SDL_LOGICAL_PRESENTATION_DISABLED, { 0, 0, 0, 0 } };
    const SDL_ScaleMode enlarged[] = { SDL_SCALEMODE_LINEAR, SDL_SCALEMODE_PIXELART, SDL_SCALEMODE_NEAREST };

    /* Original look before any setting is read. */
    assert(tig_video_art_scale_mode(&deck, 32, 32, 64, 64) == SDL_SCALEMODE_LINEAR);
    for (int i = 0; i < TIG_VIDEO_WORLD_SCALING_COUNT; i++) {
        tig_video_set_world_scaling((TigVideoWorldScaling)i);
        /* A 32px icon drawn at 64px, and a 64x80 portrait fitted at 1:1. */
        assert(tig_video_art_scale_mode(&deck, 32, 32, 64, 64) == enlarged[i]);
        assert(tig_video_art_scale_mode(&deck, 64, 80, 64, 80) == enlarged[i]);
        /* Float noise on an exact fit is not a reduction. */
        assert(tig_video_art_scale_mode(&deck, 64, 80, 63.999f, 79.999f) == enlarged[i]);
        /* Reduced draws always stay bilinear. */
        assert(tig_video_art_scale_mode(&deck, 64, 64, 48, 48) == SDL_SCALEMODE_LINEAR);
        assert(tig_video_art_scale_mode(&deck, 64, 64, 128, 48) == SDL_SCALEMODE_LINEAR);
        /* 64 logical pixels become 42.7 output pixels: reduced. */
        assert(tig_video_art_scale_mode(&small, 64, 64, 64, 64) == SDL_SCALEMODE_LINEAR);
        assert(tig_video_art_scale_mode(&small, 64, 64, 128, 128) == enlarged[i]);
        /* 40 logical pixels at 1.5 render scale become 60 output pixels: enlarged. */
        assert(tig_video_art_scale_mode(&scaled, 48, 48, 40, 40) == enlarged[i]);
        assert(tig_video_art_scale_mode(&scaled, 64, 64, 40, 40) == SDL_SCALEMODE_LINEAR);
    }
    return 0;
}
'''

# Source wiring. The header exports the helper used by the cursor and the UI.
assert 'SDL_ScaleMode tig_video_art_scale_mode(SDL_Renderer* renderer' in header
cursor = between(mouse, 'void tig_mouse_display_native(', '\n}\n')
assert cursor.index('tig_video_art_scale_mode(') < cursor.index('SDL_RenderTexture(renderer, tig_mouse_native_texture')

# Only textures decoded from ART are marked as pixel art; HD PNG sidecars are not.
art_get = between(ui, 'static ArtTexture* art_get(tig_art_id_t id)', '\n}\n')
assert 'art->pixel_art=true' in art_get
assert art_get.index('art_inventory_png(') < art_get.index('art->pixel_art=true')

# Every draw of an ArtTexture in the native interface sets the filter first.
sources = {path.name: path.read_text() for path in sorted(ui_dir.glob('modern_*.[ci]*'))}
draws = 0
for name, text in sources.items():
    for match in re.finditer(r'SDL_RenderTexture(?:Rotated)?\(renderer,\s*(\w+)->texture', text):
        variable = match.group(1)
        if variable not in ('art', 'gear', 'pointer'):
            continue
        before = text[max(0, match.start() - 400):match.start()]
        assert (f'art_scale({variable},' in before
                or f'SDL_SetTextureScaleMode({variable}->texture' in before), (name, match.group())
        draws += 1
assert draws >= 4, draws

# Classic portraits follow the setting; HD portraits and save thumbnails stay smooth.
calls = re.findall(r'fitted_texture\(([^;]*)\);', ''.join(sources.values()))
calls = [c for c in calls if not c.startswith('SDL_Texture*')]
assert calls and all(c.endswith(('true', 'false')) for c in calls), calls
assert any('portrait_texture' in c and c.endswith('true') for c in calls)
assert any('tactical_portraits' in c and c.endswith('true') for c in calls)
assert any(c.startswith('hd->texture') and c.endswith('false') for c in calls)
assert any(c.startswith('save_texture') and c.endswith('false') for c in calls)

with tempfile.TemporaryDirectory(prefix='arcanum-art-scaling-') as directory:
    work = Path(directory)
    (work / 'test.c').write_text(code)
    subprocess.run([*os.environ.get('CC', 'cc').split(), '-std=gnu17', '-Wall', '-Wextra', '-Werror',
                    str(work / 'test.c'), '-o', str(work / 'test')], check=True)
    subprocess.run([str(work / 'test')], check=True)
print('PASS: art scaling in output pixels, reduction fallback, cursor, icons and classic portraits')
