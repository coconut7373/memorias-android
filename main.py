from kivy.config import Config

Config.set("graphics", "fullscreen", "auto")
Config.set("graphics", "resizable", "0")
Config.set("graphics", "multisamples", "0")
Config.set("graphics", "maxfps", "60")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, PopMatrix, PushMatrix, Rectangle, Scale, Translate
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label

VIRTUAL_HEIGHT = 540.0
TILE_SIZE = 60.0
HALF_GRID_TILES = 12


class NativeCamera:
    def __init__(self, virtual_height=VIRTUAL_HEIGHT):
        self.virtual_height = float(virtual_height)
        self.x = 0.0
        self.y = 0.0
        self.view_w = 960.0
        self.view_h = self.virtual_height
        self.scale = 1.0

    def update_viewport(self, win_w, win_h):
        if win_w <= 0 or win_h <= 0:
            return
        aspect = float(win_w) / float(win_h)
        self.view_h = self.virtual_height
        self.view_w = self.virtual_height * aspect
        self.scale = float(win_h) / self.view_h


class GameView(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.camera = NativeCamera(VIRTUAL_HEIGHT)
        self.elapsed = 0.0
        self.frames = 0
        self.prof_timer = 0.0
        self.max_dt = 0.0

        with self.canvas.before:
            self.bg_color = Color(0.08, 0.10, 0.14, 1.0)
            self.bg_rect = Rectangle(pos=(0, 0), size=Window.size)

            PushMatrix()
            self.cam_scale = Scale(1.0, 1.0, 1.0)
            self.cam_trans = Translate(0.0, 0.0, 0.0)

            Color(0.18, 0.24, 0.32, 1.0)
            self.grid_lines = []
            span = HALF_GRID_TILES * TILE_SIZE
            for i in range(-HALF_GRID_TILES, HALF_GRID_TILES + 1):
                coord = i * TILE_SIZE
                self.grid_lines.append(Line(points=[-span, coord, span, coord], width=1.0))
                self.grid_lines.append(Line(points=[coord, -span, coord, span], width=1.0))

            Color(0.22, 0.78, 0.56, 1.0)
            self.player_rect = Rectangle(pos=(-24.0, -24.0), size=(48.0, 48.0))

            Color(0.95, 0.65, 0.20, 1.0)
            self.border_line = Line(rectangle=(-span, -span, span * 2.0, span * 2.0), width=2.0)

            PopMatrix()

        self.fps_label = Label(
            text="FPS: -- | -- ms\nViewport: -- x --",
            font_size="16sp",
            color=(1.0, 1.0, 1.0, 0.92),
            halign="left",
            valign="top",
            size_hint=(None, None),
            size=(340, 64),
            pos=(24, Window.height - 84),
        )
        self.fps_label.bind(size=self.fps_label.setter("text_size"))
        self.add_widget(self.fps_label)

        Window.bind(size=self.on_window_resize)
        self.on_window_resize(Window, Window.size)
        Clock.schedule_interval(self.update, 0.0)

    def on_window_resize(self, _window, size):
        win_w, win_h = size
        self.bg_rect.size = (win_w, win_h)
        self.camera.update_viewport(win_w, win_h)
        self.cam_scale.x = self.camera.scale
        self.cam_scale.y = self.camera.scale
        self.fps_label.pos = (24, max(0, win_h - 84))

    def update(self, raw_dt):
        dt = min(raw_dt, 0.05)
        self.elapsed += dt

        import math
        px = math.cos(self.elapsed * 0.9) * 180.0
        py = math.sin(self.elapsed * 0.9) * 110.0

        self.player_rect.pos = (px - 24.0, py - 24.0)
        self.camera.x += (px - self.camera.x) * min(1.0, dt * 5.0)
        self.camera.y += (py - self.camera.y) * min(1.0, dt * 5.0)

        self.cam_trans.x = (self.camera.view_w * 0.5) - self.camera.x
        self.cam_trans.y = (self.camera.view_h * 0.5) - self.camera.y

        self.frames += 1
        self.prof_timer += raw_dt
        if raw_dt > self.max_dt:
            self.max_dt = raw_dt

        if self.prof_timer >= 0.25:
            fps = self.frames / self.prof_timer
            avg_ms = (self.prof_timer / self.frames) * 1000.0
            worst_ms = self.max_dt * 1000.0
            win_w, win_h = Window.size
            self.fps_label.text = (
                f"FPS: {fps:.1f} | avg {avg_ms:.1f} ms | max {worst_ms:.1f} ms\n"
                f"Screen: {win_w}x{win_h} | Cam: {self.camera.view_w:.0f}x{self.camera.view_h:.0f}"
            )
            self.frames = 0
            self.prof_timer = 0.0
            self.max_dt = 0.0


class MemoriasApp(App):
    def build(self):
        return GameView()


if __name__ == "__main__":
    MemoriasApp().run()
