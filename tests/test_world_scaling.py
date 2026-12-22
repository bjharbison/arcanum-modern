#!/usr/bin/env python3
"""Check the world scaling filter choice, its saved setting and its options row."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
video = (root / 'source/first_party/tig/src/video.c').read_text()
header = (root / 'source/first_party/tig/include/tig/video.h').read_text()
ui = (root / 'source/src/ui/modern_ui.c').read_text()
pad = (root / 'source/src/ui/modern_gamepad_ui.inc').read_text()


def between(source, start, end):
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


enum = re.search(r'typedef enum TigVideoWorldScaling \{.*?\} TigVideoWorldScaling;', header, re.S).group()
scaling = between(video, 'static TigVideoWorldScaling world_scaling', '/* The same choice for game art')
save = between(ui, 'static void save_settings(void)\n{', '\nstatic void load_settings(void)\n{')
load = between(ui, 'static void load_settings(void)\n{', '\nstatic void activate(int action)')
action = between(ui, 'case 458:case 459:', 'case 476:case 477')

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
typedef enum { SDL_SCALEMODE_NEAREST, SDL_SCALEMODE_LINEAR, SDL_SCALEMODE_PIXELART } SDL_ScaleMode;
#define SDL_clamp(x, a, b) ((x) < (a) ? (a) : (x) > (b) ? (b) : (x))
#define SDL_strcasecmp strcasecmp
''' + enum + '\n' + scaling.replace('world_scaling', 'video_scaling').replace('tig_video_set_video_scaling', 'tig_video_set_world_scaling') + r'''
/* Settings environment: only the world scaling line is under test. */
typedef struct { int cap, rate; } ProgressionRules;
enum { GAME_TEXT_CP1252 };
#define GAME_TEXT_SETTINGS_PATH "modern-ui/settings.ini"
#define GAME_TEXT_SETTINGS_LINE_CAPACITY 256
#define GAME_TEXT_ENCODING_ENV "UNUSED"
static ProgressionRules rules = {50, 100};
static ProgressionRules modern_progression_rules(bool d) { (void)d; return rules; }
static void modern_progression_set_rules(ProgressionRules r, bool d) { (void)d; rules = r; }
static int text_scale, button_scale, game_encoding;
static bool follow_camera, skip_map_generation, settings_loaded;
static char configured_encoding[32];
static const char* encoding_source;
static TigVideoWorldScaling world_scaling;
static bool game_text_read_encoding_line(const char* l, char* o) { (void)l; (void)o; return false; }
static const char* game_text_select_encoding(const char* e, const char* c) { (void)e; return c; }
static int parse_game_encoding(const char* s) { (void)s; return GAME_TEXT_CP1252; }
static const char* SDL_getenv(const char* n) { (void)n; return NULL; }
static bool SDL_RenamePath(const char* a, const char* b) { return rename(a, b) == 0; }
''' + save + load + r'''
enum { MM_WINDOW_OPTIONS = 1 };
static struct { unsigned long deadline; } modern_graphics;
static int options_tab = -1;
static void press(int action)
{
    int type = MM_WINDOW_OPTIONS;
    switch (action) {
    ''' + action + r'''
    }
}
static void settings_file(const char* text)
{
    FILE* f = fopen("modern-ui/settings.ini", "w");
    assert(f); fputs(text, f); fclose(f);
}
int main(void)
{
    /* Deck: 960x600 raster at maximum zoom, 1280x800 output. */
    #define ZOOM_IN world_scale_mode(960, 600, 1280, 800)
    #define NATIVE world_scale_mode(1280, 800, 1280, 800)
    #define ZOOM_OUT world_scale_mode(2560, 1600, 1280, 800)
    const SDL_ScaleMode expected[] = { SDL_SCALEMODE_LINEAR, SDL_SCALEMODE_PIXELART, SDL_SCALEMODE_NEAREST };
    assert(ZOOM_IN == SDL_SCALEMODE_LINEAR); /* Original look before any setting is read. */
    for (int i = 0; i < TIG_VIDEO_WORLD_SCALING_COUNT; i++) {
        tig_video_set_world_scaling((TigVideoWorldScaling)i);
        assert(ZOOM_IN == expected[i] && NATIVE == expected[i]);
        assert(ZOOM_OUT == SDL_SCALEMODE_LINEAR);
        assert(world_scale_mode(1280, 801, 1280, 800) == SDL_SCALEMODE_LINEAR);
    }
    tig_video_set_world_scaling(TIG_VIDEO_WORLD_SCALING_COUNT);
    tig_video_set_world_scaling((TigVideoWorldScaling)-1);
    assert(ZOOM_IN == SDL_SCALEMODE_NEAREST); /* Out-of-range values are ignored. */

    /* Missing file, older file and invalid values keep the original look. */
    load_settings();
    assert(settings_loaded && world_scaling == 0 && ZOOM_IN == SDL_SCALEMODE_LINEAR);
    const char* invalid[] = { "TextScale=125\nFollowCamera=1\n", "WorldScaling=3\n", "WorldScaling=-1\n", "WorldScaling=x\n" };
    for (int i = 0; i < 4; i++) {
        tig_video_set_world_scaling(TIG_VIDEO_WORLD_SCALING_SHARP);
        settings_file(invalid[i]); load_settings();
        assert(world_scaling == 0 && ZOOM_IN == SDL_SCALEMODE_LINEAR);
    }

    /* Every choice survives a restart without disturbing the other settings. */
    settings_file("TextScale=125\nFollowCamera=1\n"); load_settings();
    press(459); assert(world_scaling == 1 && ZOOM_IN == SDL_SCALEMODE_PIXELART);
    world_scaling = 0; load_settings();
    assert(world_scaling == 1 && ZOOM_IN == SDL_SCALEMODE_PIXELART && text_scale == 125 && follow_camera);
    press(459); press(459); assert(world_scaling == 2); /* Bounded, no wrap. */
    load_settings(); assert(world_scaling == 2 && ZOOM_IN == SDL_SCALEMODE_NEAREST);
    press(458); press(458); press(458); assert(world_scaling == 0 && ZOOM_IN == SDL_SCALEMODE_LINEAR);

    /* Locked while a display change awaits confirmation, and on other tabs. */
    modern_graphics.deadline = 1; press(459); assert(world_scaling == 0);
    modern_graphics.deadline = 0; options_tab = 0; press(459); assert(world_scaling == 0);
    return 0;
}
'''

# The arrows form one gamepad focus stop, and Graphics rows do not overlap.
assert 'if(action==458 || action==459)return 458;' in between(pad, 'if(pad_graphics()) {', '} else if')
graphics = between(ui, 'option_section(ox,y+145,ow,', 'if(options_tab!=0)rule(')
rows = [int(n) for n in re.findall(r'option_(?:choice|row)\(ox,y\+(\d+)', graphics)]
rows.append(int(re.search(r'"Text preview"\),\(SDL_FRect\)\{ox,y\+(\d+)', graphics).group(1)))
assert len(rows) == 8 and rows == sorted(rows), rows
assert all(b - a >= 45 for a, b in zip(rows, rows[1:])), rows
assert rows[-1] + 42 < 830 - 116, rows

with tempfile.TemporaryDirectory(prefix='arcanum-scaling-') as directory:
    work = Path(directory)
    (work / 'modern-ui').mkdir()
    (work / 'test.c').write_text(code)
    subprocess.run([*os.environ.get('CC', 'cc').split(), '-std=gnu17', '-Wall', '-Wextra', '-Werror',
                    str(work / 'test.c'), '-o', str(work / 'test')], check=True)
    subprocess.run([str(work / 'test')], cwd=work, check=True)
print('PASS: world scaling filters, original default, zoom-out fallback, saved setting, options row and gamepad focus')
