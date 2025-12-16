import sys
import time
import random
import signal
import os
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtGui import QPainter, QImage, QColor
from PyQt5.QtCore import Qt, QTimer, QPoint, QObject, pyqtSignal
from pynput import keyboard as pynput_keyboard, mouse as pynput_mouse
import pygame
import mouse  # For forcing mouse position (pip install mouse)
import keyboard  # For blocking individual keys (pip install keyboard)

# === PATHS ===
BASE_DIR = os.path.dirname(__file__)
PHONK_DIR = os.path.join(BASE_DIR, "resources", "phonk")
SKULL_DIR = os.path.join(BASE_DIR, "resources", "skulls")

# === CONFIG (your presets) ===
DURATION = 3                  # Base duration in seconds
COOLDOWN = 5                  # Minimum seconds between triggers
SHAKE = 20                    # Shake intensity in pixels

# Get all files
phonk_files = [f for f in os.listdir(PHONK_DIR) if f.lower().endswith(('.mp3', '.wav', '.ogg'))]
skull_files = [f for f in os.listdir(SKULL_DIR) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp'))]

if not phonk_files:
    print("Error: No phonk files found in resources/phonk/")
    sys.exit(1)
if not skull_files:
    print("Error: No skull images found in resources/skulls/")
    sys.exit(1)

print(f"Loaded {len(phonk_files)} phonk tracks and {len(skull_files)} skulls.")

# Initialize pygame mixer
pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)

class TriggerSignaler(QObject):
    trigger = pyqtSignal()

class PhonkWindow(QWidget):
    def __init__(self, signaler):
        super().__init__()
        self.signaler = signaler
        self.signaler.trigger.connect(self.start_phonk)

        # Window setup
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(QApplication.desktop().screenGeometry())

        self.active = False
        self.hide()

    def paintEvent(self, event):
        if not self.active:
            return
        painter = QPainter(self)

        # Dark + grayscale-ish overlay
        painter.fillRect(self.rect(), QColor(0, 0, 0, 180))
        painter.fillRect(self.rect(), QColor(100, 100, 100, 80))

        # Shaking skull
        if hasattr(self, 'current_skull'):
            center = self.rect().center()
            center.setX(center.x() + self.shake_offset_x)
            center.setY(center.y() + self.shake_offset_y)
            skull_rect = self.current_skull.rect()
            skull_rect.moveCenter(center)
            painter.drawImage(skull_rect.topLeft(), self.current_skull)

    def start_phonk(self):
        # Random phonk & skull
        phonk_path = os.path.join(PHONK_DIR, random.choice(phonk_files))
        skull_path = os.path.join(SKULL_DIR, random.choice(skull_files))

        try:
            phonk_sound = pygame.mixer.Sound(phonk_path)
            phonk_sound.set_volume(1.0)
            phonk_sound.play()
        except Exception as e:
            print(f"Error playing {phonk_path}: {e}")

        try:
            self.current_skull = QImage(skull_path)
            if self.current_skull.isNull():
                print(f"Failed to load skull: {skull_path}")
                return
        except Exception as e:
            print(f"Error loading skull {skull_path}: {e}")
            return

        # === BLOCK INPUT HARD ===
        # Block all possible keyboard keys (Windows only)
        for i in range(255):
            try:
                keyboard.block_key(i)
            except ValueError:
                pass  # Skip invalid key codes

        # Snap mouse to top-left and keep it there
        mouse.move(0, 0, absolute=True)
        self.mouse_block_timer = QTimer(self)
        self.mouse_block_timer.timeout.connect(lambda: mouse.move(0, 0, absolute=True))
        self.mouse_block_timer.start(10)  # Very frequent snap back

        # Activate overlay
        self.active = True
        self.show()
        self.raise_()
        self.update()

        # Shake
        self.shake_offset_x = 0
        self.shake_offset_y = 0
        self.shake_timer = QTimer(self)
        self.shake_timer.timeout.connect(self.shake)
        self.shake_timer.start(50)

        # Auto stop
        duration_ms = int((DURATION + random.uniform(0, 2)) * 1000)
        QTimer.singleShot(duration_ms, self.stop_phonk)

    def shake(self):
        self.shake_offset_x = random.randint(-SHAKE, SHAKE)
        self.shake_offset_y = random.randint(-SHAKE, SHAKE)
        self.update()

    def stop_phonk(self):
        self.active = False
        if hasattr(self, 'shake_timer'):
            self.shake_timer.stop()
        self.hide()

        # === UNBLOCK INPUT ===
        for i in range(255):
            try:
                keyboard.unblock_key(i)
            except ValueError:
                pass
        if hasattr(self, 'mouse_block_timer'):
            self.mouse_block_timer.stop()

# === MAIN ===
app = QApplication(sys.argv)
signaler = TriggerSignaler()
window = PhonkWindow(signaler)

last_trigger = 0

def on_activity(*args):
    global last_trigger
    now = time.time()
    if now - last_trigger >= COOLDOWN:
        last_trigger = now
        signaler.trigger.emit()

# Listeners (as per your preset: no on_move)
keyboard_listener = pynput_keyboard.Listener(on_press=on_activity)
mouse_listener = pynput_mouse.Listener(
    on_click=on_activity,
    on_scroll=on_activity
)
keyboard_listener.start()
mouse_listener.start()

# Cleanup on Ctrl+C
def cleanup(sig, frame):
    keyboard_listener.stop()
    mouse_listener.stop()
    # Unblock everything just in case
    for i in range(255):
        try:
            keyboard.unblock_key(i)
        except ValueError:
            pass
    app.quit()
    sys.exit(0)

signal.signal(signal.SIGINT, cleanup)

print("Press Ctrl+C to stop")

sys.exit(app.exec_())