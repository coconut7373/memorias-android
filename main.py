"""Memorias - entry point.

A 2D top-down action RPG rendered, scored and voiced entirely in code.
Every pixel, icon, sound effect and ambient bed is generated at runtime;
the repository ships with no external asset files.

Usage:
    python main.py            (from the project folder)
    python main.py --help     (prints controls and exits)
"""
import os
import sys
import traceback

CONTROLS = """MEMORIAS - CONTROLS
--------------------
Title screen
  A / D or Left / Right     choose class (Knight, Mage, Ranger)
  W / S or Up / Down        choose difficulty (Story, Normal, Heroic)
  Enter / Space             begin a new journey
  C                         continue from the last campfire save
  O or F2                   open the live Graphics & Audio settings drawer
  Esc                       quit

Exploration
  WASD / Arrow keys         move
  Shift (Left / Right)      sprint (uses stamina, brief regen delay)
  Space                     dash (brief invulnerability, afterimages)
  F                         interact (talk, rest, attune, open, take relic)
  I or Tab                  satchel / inventory
  O or F2                   live Graphics & Audio settings drawer
  M                         mute / unmute audio (saved to settings.json)
  Esc                       pause menu
  F3                        toggle debug overlay
  F5 / F9                   quick save / quick load (while playing)

Combat
  Left mouse button         attack (tap)
  hold Left mouse >= 0.4s   charge, release for a heavy attack
  Right mouse button        timed parry (tap) / hold to block
  Q                         signature skill 1
  E                         signature skill 2
  1 2 3 4                   use quick-slot consumables

Menus
  Mouse                     click buttons, cards, rows, sliders and waystones
  W / S, Enter, Esc         pause menu navigation
  O or F2                   open settings from the pause menu
  1 / 2 / 3                 choose a boon on level-up; upgrade rows at Dorn's forge
  1 - 5                     buy wares from Ilya
  1 - 9                     travel between attuned waystones

Settings drawer
  Tab                       switch between Graphics and Audio tabs
  Mouse click / drag        toggle options, cycle lighting and presets, drag sliders
  Mouse wheel over slider   fine-tune volume or screen shake
  R                         reset graphics, audio and preset to defaults
  Esc or CLOSE              close the drawer (does not leave the pause menu)
  Presets                   Low / Medium / High / Ultra Max (any tweak becomes Custom)
"""


def _bootstrap_path():
    """Make sure sibling modules (engine, sprites, ui, ...) are importable."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here and here not in sys.path:
        sys.path.insert(0, here)


def _enable_windows_dpi_awareness():
    """Enable per-monitor DPI awareness on Windows before SDL/pygame initializes.

    Prevents Windows DPI scaling (e.g. 125%/150%) from reporting a shrunken
    logical desktop (such as 1280x720 on a 1920x1080 panel) or clamping mouse
    coordinates to only a fraction of a fullscreen window.
    """
    if sys.platform != "win32":
        return
    try:
        os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    except Exception:
        pass
    try:
        import ctypes
        if getattr(ctypes, "windll", None) is None:
            return
        try:
            # PROCESS_PER_MONITOR_DPI_AWARE = 2
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return
        except Exception:
            pass
        try:
            # PROCESS_SYSTEM_DPI_AWARE = 1
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            return
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    except Exception:
        pass



def _is_android():
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def _open_boot_display(pygame):
    """Open the Pygame window immediately from settings.json before heavy imports/builds."""
    import json
    w, h = 1280, 720
    mode = "borderless"
    vsync = True
    vi = False
    scale_filter = "crisp"
    preset = "low"
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        sp = os.path.join(here, "settings.json")
        if os.path.exists(sp):
            with open(sp, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                preset = str(data.get("preset", "low")).lower()
                gfx = data.get("graphics") or data.get("gfx") or data
            else:
                gfx = {}
            if isinstance(gfx, dict):
                mode = str(gfx.get("display_mode", "borderless"))
                vsync = bool(gfx.get("vsync", True))
                scale_filter = str(gfx.get("scale_filter", "crisp")).lower()
                res = str(gfx.get("resolution", "1280x720"))
                if "x" in res:
                    rw, rh = res.lower().split("x", 1)
                    w, h = max(640, int(rw)), max(360, int(rh))
            lang = str(data.get("lang", gfx.get("language", "en") if isinstance(gfx, dict) else "en")).lower()
            vi = lang.startswith("vi")
    except Exception:
        pass
    try:
        os.environ["SDL_HINT_RENDER_SCALE_QUALITY"] = "1" if scale_filter == "smooth" else "0"
        if _is_android():
            os.environ.setdefault("SDL_HINT_ACCELEROMETER_AS_JOYSTICK", "0")
    except Exception:
        pass
    try:
        fn = getattr(pygame.display, "get_desktop_sizes", None)
        if callable(fn):
            sizes = fn()
            if sizes and len(sizes) > 0:
                dw, dh = int(sizes[0][0]), int(sizes[0][1])
                if dw >= 640 and dh >= 360 and mode in ("borderless", "fullscreen"):
                    w, h = dw, dh
    except Exception:
        pass
    if mode == "fullscreen":
        flags = getattr(pygame, "FULLSCREEN", 0)
    elif mode == "borderless":
        flags = getattr(pygame, "NOFRAME", 0)
    else:
        flags = getattr(pygame, "RESIZABLE", 0)
    if _is_android():
        vsync = False
        flags = getattr(pygame, "FULLSCREEN", 0)
        try:
            info = pygame.display.Info()
            if info.current_w >= 320 and info.current_h >= 240:
                w, h = int(info.current_w), int(info.current_h)
        except Exception:
            w, h = 854, 480
    disp = None
    gpu_mode = "SW"
    try:
        if _is_android():
            disp = pygame.display.set_mode((w, h), flags)
        else:
            disp = pygame.display.set_mode((w, h), flags, vsync=1 if vsync else 0)
    except Exception:
        try:
            fb_flags = getattr(pygame, "FULLSCREEN", 0) if _is_android() else flags
            disp = pygame.display.set_mode((w, h), fb_flags)
        except Exception:
            try:
                disp = pygame.display.set_mode((854, 480) if _is_android() else (1280, 720),
                                               getattr(pygame, "FULLSCREEN", 0) if _is_android() else getattr(pygame, "RESIZABLE", 0))
            except Exception:
                disp = None
    os.environ["MEMORIAS_GPU_MODE"] = gpu_mode
    if disp is not None:
        try:
            pygame.display.set_caption("Memorias - Echoes of the Hollow King")
            disp.fill((5, 5, 7))
            pygame.event.pump()
            pygame.display.flip()
        except Exception:
            pass
    return disp, vi


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help", "/?", "help") for a in argv):
        print(CONTROLS)
        return 0
    restarted = "--restarted" in argv
    resume_save = "--resume-save" in argv
    _bootstrap_path()
    _enable_windows_dpi_awareness()
    try:
        import pygame
    except Exception as exc:
        print("Memorias needs pygame-ce to run.")
        print("Install it with:  pip install pygame-ce")
        print("Details: %s: %s" % (type(exc).__name__, exc))
        return 1
    # Step 1: Init SDL/Pygame and open the window IMMEDIATELY so Windows never shows a busy cursor.
    try:
        _rate = 22050 if _is_android() else 44100
        _buf = 2048 if _is_android() else 512
        pygame.mixer.pre_init(_rate, -16, 2, _buf)
    except Exception:
        pass
    try:
        pygame.init()
    except Exception:
        pass
    boot_disp, boot_vi = _open_boot_display(pygame)
    try:
        pygame.event.pump()
        from engine import Game
        from sprites import icon
        from ui import LoadingScreen
    except Exception:
        print("Could not import the Memorias game modules (engine.py, sprites.py, ui.py, ...).")
        traceback.print_exc()
        return 1
    try:
        pygame.display.set_caption("Memorias - Echoes of the Hollow King")
        pygame.display.set_icon(icon("relic_ash", 32))
    except Exception:
        pass
    # Draw frame 1 of LoadingScreen IMMEDIATELY before any heavy world/sprite/audio work.
    ls = LoadingScreen()
    ls.start(
        title="MEMORIAS",
        subtitle="Tiếng vọng của Vua Rỗng" if boot_vi else "Echoes of the Hollow King",
        dur=0.35 if (restarted or resume_save) else 1.0,
        kind="boot",
        vi=boot_vi,
        indeterminate=True,
    )
    if boot_disp is not None:
        try:
            pygame.event.pump()
            ls.draw(boot_disp, vi=boot_vi)
            pygame.display.flip()
        except Exception:
            pass
    print("Memorias - loading the ruined citadel...")
    try:
        game = Game(deferred_boot=True, display_surface=boot_disp)
        if restarted:
            game._was_restarted = True
        ok = game.run_boot_loader(
            loading_screen=ls,
            min_duration=0.35 if (restarted or resume_save) else 1.0,
            fps=60,
        )
        if not ok and getattr(game, "_quit", False):
            return 0
        if resume_save:
            try:
                loaded = game.load_game()
                if loaded and hasattr(game, "notify"):
                    game.notify("Đã áp dụng cài đặt mới & tiếp tục ván chơi", (140, 232, 198), 2.8)
                elif hasattr(game, "notify"):
                    game.notify("Đã áp dụng cài đặt mới thành công", (140, 232, 198), 2.5)
            except Exception:
                pass
        elif restarted and hasattr(game, "notify"):
            try:
                game.notify("Đã áp dụng cài đặt mới thành công", (140, 232, 198), 2.5)
            except Exception:
                pass
    except Exception:
        print("Memorias could not start the display or world.")
        print("Make sure pygame-ce is installed and a display is available.")
        traceback.print_exc()
        return 1
    try:
        game.run()
    except KeyboardInterrupt:
        print("\nMemorias closed.")
    except Exception:
        print("Memorias hit an unexpected error:")
        traceback.print_exc()
        return 1
    finally:
        try:
            game.audio.stop()
        except Exception:
            pass
        try:
            pygame.quit()
        except Exception:
            pass
    if getattr(game, "_restart_requested", False):
        try:
            from engine import launch_restart_process
            launch_restart_process(resume_save=bool(getattr(game, "_restart_resume_save", False)))
        except Exception:
            traceback.print_exc()
    return 0


def _write_crash_log(tb_text):
    try:
        base = os.environ.get("ANDROID_PRIVATE") or os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(base, "crash_log.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(tb_text)
    except Exception:
        pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        _tb = traceback.format_exc()
        _write_crash_log(_tb)
        print(_tb)
        sys.exit(1)