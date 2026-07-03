"""
천사는 눈물을 흘리지 않는다. 실행 진입점.

실행:
    python main.py
"""

from __future__ import annotations

import random
import tkinter as tk
from pathlib import Path

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None

from tears_of_angel.game_app import AngelRoguelikeApp


def show_startup_splash(root: tk.Tk, on_done) -> None:
    """시작 스플래시 이미지를 잠시 표시한 뒤 on_done을 실행한다."""
    assets_dir = Path(__file__).resolve().parent / "assets"
    candidates = [assets_dir / "splash_angel_1.png", assets_dir / "splash_angel_2.png"]
    candidates = [path for path in candidates if path.exists()]

    if not candidates:
        on_done()
        return

    image_path = random.choice(candidates)
    splash = tk.Toplevel(root)
    splash.overrideredirect(True)
    splash.configure(bg="#000000")
    splash.attributes("-topmost", True)

    try:
        if Image is not None and ImageTk is not None:
            source = Image.open(image_path)
            screen_w = max(root.winfo_screenwidth(), 1)
            screen_h = max(root.winfo_screenheight(), 1)
            max_w = int(screen_w * 0.72)
            max_h = int(screen_h * 0.72)
            src_w, src_h = source.size
            scale = min(max_w / src_w, max_h / src_h, 1.0)
            new_size = (max(1, int(src_w * scale)), max(1, int(src_h * scale)))
            if hasattr(Image, "Resampling"):
                resampling = Image.Resampling.LANCZOS
            else:
                resampling = Image.LANCZOS
            display_image = source.resize(new_size, resampling)
            splash_image = ImageTk.PhotoImage(display_image)
            img_w, img_h = new_size
        else:
            splash_image = tk.PhotoImage(file=str(image_path))
            img_w, img_h = splash_image.width(), splash_image.height()
    except Exception:
        try:
            splash.destroy()
        except tk.TclError:
            pass
        on_done()
        return

    splash._image_ref = splash_image
    label = tk.Label(splash, image=splash_image, bd=0, highlightthickness=0, bg="#000000")
    label.pack()

    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    pos_x = max((screen_w - img_w) // 2, 0)
    pos_y = max((screen_h - img_h) // 2, 0)
    splash.geometry(f"{img_w}x{img_h}+{pos_x}+{pos_y}")

    def finish_splash() -> None:
        try:
            splash.destroy()
        except tk.TclError:
            pass
        on_done()

    splash.after(2500, finish_splash)


def main() -> None:
    root = tk.Tk()
    root.withdraw()

    def start_app() -> None:
        root.app = AngelRoguelikeApp(root)
        root.deiconify()
        root.lift()
        root.focus_force()

    show_startup_splash(root, start_app)
    root.mainloop()


if __name__ == "__main__":
    main()
