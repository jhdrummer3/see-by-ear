#!/usr/bin/env python3
"""See by Ear: a driving game you play with your ears.

Steer by sound. The edge of the road makes a sound on the side you drift
toward, coins chime, traffic cones knock, and the game talks to you through
Speech Dispatcher. Win stages to earn cash, buy vehicles and upgrades, grab
power ups and unlock achievements.

Every sound is made live by the game, modelled on how the real thing makes
sound: an engine's firing pulses and gears, tire roar and wind that grow
with speed, rumble strip grooves 30 centimetres apart, and gravel as
thousands of tiny stone clicks.
"""
import json
import math
import os
import random
import sys

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

APP = "See by Ear"
VERSION = "2.6.0"
SR = 48000
CHUNK = 2048
TWO_PI = 2 * math.pi

# ---------------------------------------------------------------- game data
STAGES = [
    dict(name="First drive", len=600, kmh=50, curves=0, coins=4, cones=0, need=0, max_cones=99, time=0, prize=40,
         goal="A straight road. Stay between the edges and reach the finish. Grab coins if you can."),
    dict(name="Country curves", len=1200, kmh=70, curves=0.5, coins=5, cones=0, need=0, max_cones=99, time=0, prize=60,
         goal="The road bends left and right. A curve pushes you to the outside, so steer into the curve. Reach the finish."),
    dict(name="Coin hunt", len=1500, kmh=70, curves=0.5, coins=10, cones=0, need=5, max_cones=99, time=0, prize=80,
         goal="Coins chime ahead of you. Steer toward the chime to grab them. Collect at least 5 coins."),
    dict(name="Cone alley", len=1600, kmh=80, curves=0.6, coins=8, cones=10, need=3, max_cones=2, time=0, prize=100,
         goal="Traffic cones make a hollow knock. Steer away from them. Collect 3 coins and hit no more than 2 cones."),
    dict(name="Night run", len=2200, kmh=110, curves=0.9, coins=12, cones=14, need=5, max_cones=3, time=95, prize=150,
         goal="Fast and twisty. Reach the finish before time runs out, collect 5 coins, and hit no more than 3 cones."),
]

DIFFICULTY = {
    "easy": dict(speed=0.8, curve=0.7, width=0.36, crashes=5, time=1.3, powerups=4, cash=1.0),
    "medium": dict(speed=1.0, curve=1.0, width=0.28, crashes=3, time=1.0, powerups=3, cash=1.25),
    "hard": dict(speed=1.15, curve=1.15, width=0.22, crashes=2, time=0.9, powerups=2, cash=1.5),
}

# Engine patterns follow real engines: a four-stroke engine fires each
# cylinder once every two turns, so the firing rate is rpm / 120 * cylinders.
# "uneven" is how lumpy the firing is: a V8 with a cross-plane crank burbles,
# a V-twin motorcycle goes potato-potato, an inline four is smooth.
VEHICLES = [
    dict(id="hatch", name="Little Hatchback", price=0,
         desc="A friendly little 4 cylinder car. Easy to drive.",
         engine=dict(kind="piston", cyl=4, uneven=0.08, idle=850, redline=6500, gears=5),
         top=1.0, accel=1.0, steer=1.0, grip=1.0, tough=1.0),
    dict(id="pickup", name="Pickup Truck", price=250,
         desc="A big V8 that burbles and rumbles. Tough, so cones and gravel slow it down less.",
         engine=dict(kind="piston", cyl=8, uneven=0.45, idle=650, redline=5500, gears=4),
         top=1.0, accel=0.9, steer=0.95, grip=1.1, tough=1.6),
    dict(id="electric", name="Electric Car", price=400,
         desc="A quiet electric motor whine and very quick speed up. Steers smoothly.",
         engine=dict(kind="electric"),
         top=1.05, accel=2.0, steer=1.15, grip=1.1, tough=1.0),
    dict(id="sports", name="Sports Car", price=700,
         desc="A high revving 6 cylinder with 6 gears. Fast, with sharp steering.",
         engine=dict(kind="piston", cyl=6, uneven=0.12, idle=950, redline=8000, gears=6),
         top=1.15, accel=1.4, steer=1.2, grip=1.2, tough=1.0),
    dict(id="motorcycle", name="Motorcycle", price=900,
         desc="A V twin motorcycle that goes potato potato. The best steering of all.",
         engine=dict(kind="piston", cyl=2, uneven=1.0, idle=1000, redline=9000, gears=5),
         top=1.15, accel=1.6, steer=1.4, grip=1.0, tough=0.8),
    dict(id="racecar", name="Race Car", price=1500,
         desc="A screaming race engine that revs to 12000. The fastest vehicle in the game.",
         engine=dict(kind="piston", cyl=8, uneven=0.04, idle=1500, redline=12000, gears=6),
         top=1.3, accel=1.8, steer=1.3, grip=1.4, tough=1.0),
]
VEHICLE = {v["id"]: v for v in VEHICLES}

UPGRADES = [
    ("engine", "Engine", "Higher top speed and quicker speed up."),
    ("steering", "Steering", "Turns faster."),
    ("tires", "Tires", "Curves push you less, and you keep more speed off the road."),
    ("bumper", "Bumper", "Cones and gravel slow you down less."),
]
UPGRADE_COST = [80, 160, 300]
MAX_LEVEL = 3

POWERUPS = {
    "magnet": ("Magnet", "Coins come to you for 10 seconds.", 10),
    "shield": ("Shield", "Your next cone or crash will not count.", 0),
    "turbo": ("Turbo", "Extra speed for 6 seconds.", 6),
    "autopilot": ("Autopilot", "The car steers itself to the middle for 8 seconds.", 8),
}

ACHIEVEMENTS = [
    ("first_finish", "First Finish", "Finish any stage."),
    ("clean", "Clean Driver", "Finish a stage without leaving the road or crashing."),
    ("coin_sweep", "Coin Sweep", "Collect every coin in a stage."),
    ("cone_dodger", "Cone Dodger", "Finish a stage that has cones without hitting any."),
    ("piggy_bank", "Piggy Bank", "Collect 100 coins in total."),
    ("power_up", "Power Up", "Pick up your first power up."),
    ("power_player", "Power Player", "Pick up 20 power ups in total."),
    ("new_wheels", "New Wheels", "Buy a new vehicle."),
    ("tuned_up", "Tuned Up", "Buy your first upgrade."),
    ("fully_loaded", "Fully Loaded", "Upgrade everything on one vehicle to the top level."),
    ("collector", "Car Collector", "Own every vehicle."),
    ("night_owl", "Night Owl", "Pass the Night run."),
    ("champion", "Champion", "Pass every stage."),
    ("big_saver", "Big Saver", "Have 1000 cash at once."),
    ("puppy_protector", "Puppy Protector", "Help 10 puppies cross the street safely."),
]
ACHIEVEMENT_CASH = 50
COIN_CASH = 10
CLEAN_BONUS = 25

CHOICES = {
    "edge": [("rumble", "Rumble strip, a bumpy brrr"), ("gravel", "Gravel, a crunchy crackle"),
             ("beeps", "Warning beeps, faster when closer"), ("tone", "Rising tone, higher when closer")],
    "guide": [("soft", "Soft"), ("loud", "Loud"), ("off", "Off")],
    "speed": [("auto", "Automatic, you only steer"), ("manual", "Arrow keys, Up to go, Down to brake")],
    "difficulty": [("easy", "Easy, slower and more forgiving"), ("medium", "Medium"),
                   ("hard", "Hard, faster and more cash")],
    "engine_vol": [(1.0, "Full"), (0.5, "Quiet"), (0.0, "Off")],
    "volume": [(0.45, "Low"), (0.7, "Medium"), (1.0, "High")],
    "rate": [("reader", "Same as my screen reader"), (0, "Normal"), (35, "Fast"), (70, "Very fast"), (-30, "Slow")],
    "voice": [("reader", "Same as my screen reader"), ("default", "Speech Dispatcher default"), ("rhvoice", "RHVoice"),
              ("openevv", "OpenEVV"), ("espeak-ng", "eSpeak NG")],
}
SETTING_NAMES = {
    "difficulty": "Difficulty", "edge": "Edge of the road sound", "guide": "Guide ping from the middle of the road",
    "speed": "Speed control", "engine_vol": "Engine sound", "volume": "Game volume", "rate": "Speech speed", "voice": "Game voice",
}
DEFAULTS = dict(stage=0, edge="rumble", guide="soft", speed="auto", difficulty="easy", voice="reader",
                engine_vol=1.0, volume=0.7, rate="reader")
PROGRESS = dict(cash=0, owned=["hatch"], vehicle="hatch", upgrades={}, achievements=[], passed=[],
                total_coins=0, powerups=0, puppies=0)
PUPPIES = [1, 2, 2, 2, 3]    # puppies that run into the street on each stage
PUPPY_CASH = 15
PUPPY_COLOURS = [(170, 110, 60), (230, 200, 150), (60, 45, 35), (240, 240, 235)]

HELP_LINES = [
    "How to play. Use Up and Down arrows to read these lines. Press Escape to go back.",
    "See by Ear is a driving game you play with your ears. Headphones work best, because sounds come from the left or the right.",
    "Control stops the speech. Tab repeats the last thing said.",
    "Each stage starts with you standing next to your vehicle. Press E to get in, I to start the engine, then Enter to start the race.",
    "You can press I at any time to turn the engine off or on. With the engine off you slow down and stop.",
    "You can press E to get out when you are stopped, and E again to get back in.",
    "Left and Right arrows steer. Down brakes, even with automatic speed.",
    "If you drift toward the edge of the road, you hear the edge sound on that side. Steer away from it.",
    "If you leave the road, you hear gravel crunching and slow down. Go too far and you crash.",
    "A soft ping comes from the middle of the road. Keep it in front of you.",
    "Before a curve, the game says curve left or curve right. A curve pushes you outward, so steer into it.",
    "Coins ring like little bells. Steer toward them. Each coin is worth 10 cash.",
    "Traffic cones make a hollow knock. Steer away from them.",
    "Puppies sometimes run out into the street. You hear them bark from their side, and their little paws. Steer around them, or slow down and wait while they cross. Each puppy that crosses safely gives 15 cash.",
    "Power ups make a bloop bloop sound. Steer into them. You might get a magnet, a shield, turbo or autopilot.",
    "Finishing a stage wins cash. Passing a stage for the first time pays double.",
    "Spend cash in the Shop on new vehicles, and in Upgrades to make your vehicle better. Pick which vehicle to drive in the Garage.",
    "Achievements are special goals. Each one gives 50 cash.",
    "While driving: S tells your speed, where you are and how far to go. O tells the goal. P or Space pauses. H tells the keys. Escape goes back to the menu.",
    "In menus: Up and Down move, Left and Right change a setting, Enter chooses, Escape goes back.",
    "Difficulty is on the main menu: Easy, Medium or Hard. It starts on Easy. Hard pays the most cash.",
]

DRIVE_HELP = ("E gets in or out. I starts or stops the engine. Left and Right arrows steer. Down brakes. "
              "Up speeds up if speed control is on arrow keys. Control stops speech. Tab repeats. "
              "S tells your status. O tells the goal. P or Space pauses. Escape goes back to the menu.")


def clamp(v, a, b):
    return max(a, min(b, v))


# ---------------------------------------------------------------- saving
def _path(env, fallback, name):
    base = os.environ.get(env) or os.path.expanduser(fallback)
    return os.path.join(base, "see-by-ear", name)


def config_path():
    return _path("XDG_CONFIG_HOME", "~/.config", "settings.json")


def progress_path():
    return _path("XDG_DATA_HOME", "~/.local/share", "progress.json")


def _load(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except OSError as e:
        print("Could not save:", e, file=sys.stderr)


def load_settings():
    s = dict(DEFAULTS)
    raw = _load(config_path())
    if raw and "voice" not in raw:  # settings from before the game followed the screen reader
        raw.pop("rate", None)
    for k, v in raw.items():
        if k in s:
            s[k] = v
    if s["difficulty"] == "normal":
        s["difficulty"] = "medium"
    for key, opts in CHOICES.items():
        if s[key] not in [o[0] for o in opts]:
            s[key] = DEFAULTS[key]
    if not isinstance(s["stage"], int) or not 0 <= s["stage"] < len(STAGES):
        s["stage"] = 0
    return s


def load_progress():
    p = json.loads(json.dumps(PROGRESS))
    for k, v in _load(progress_path()).items():
        if k in p and isinstance(v, type(p[k])):
            p[k] = v
    p["owned"] = [v for v in p["owned"] if v in VEHICLE] or ["hatch"]
    if "hatch" not in p["owned"]:
        p["owned"].insert(0, "hatch")
    if p["vehicle"] not in p["owned"]:
        p["vehicle"] = "hatch"
    p["cash"] = max(0, int(p["cash"]))
    return p


# ---------------------------------------------------------------- speech
def screen_reader_voice():
    """Read Linda's (NVDA's) speech settings, so the game can sound the same."""
    path = os.path.expanduser("~/.config/linda/nvda.ini")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return {}
    top = sub = ""
    synth = ""
    sections = {}
    for raw in lines:
        line = raw.strip()
        if line.startswith("[[") and not line.startswith("[[["):
            sub = line.strip("[]")
            continue
        if line.startswith("[") and not line.startswith("[["):
            top, sub = line.strip("[]"), ""
            continue
        if top != "speech" or "=" not in line:
            continue
        k, v = (x.strip() for x in line.split("=", 1))
        if not sub and k == "synth":
            synth = v
        elif sub:
            sections.setdefault(sub, {})[k] = v
    out = {}
    if synth == "speechDispatcher":
        sd = sections.get("speechDispatcher", {})
        out["module"] = sd.get("module")
        if sd.get("voice"):
            out["voice"] = sd["voice"].split("/")[-1]
        rate = sd.get("rate")
    elif synth in ("openevv", "espeak"):
        out["module"] = "openevv" if synth == "openevv" else "espeak-ng"
        rate = sections.get(synth, {}).get("rate")
    else:
        rate = None
    try:
        out["rate"] = clamp(int(rate) * 2 - 100, -100, 100)
    except (TypeError, ValueError):
        pass
    return {k: v for k, v in out.items() if v is not None}


class Speech:
    """Talks through Speech Dispatcher, the same service the screen reader uses.

    Messages use the "message" priority, so the screen reader's own chatter
    waits for the game instead of cutting it off."""

    def __init__(self, voice="reader", rate="reader"):
        self.mode = os.environ.get("SEE_BY_EAR_SPEECH", "speechd")
        self.client = None
        self.last = ""
        self.voice, self.rate = voice, rate
        self.connect()

    def connect(self):
        if self.mode != "speechd":
            return
        self.close()
        try:
            import speechd
            self.client = speechd.SSIPClient("see-by-ear")
            self.client.set_priority(speechd.Priority.MESSAGE)
        except Exception as e:  # keep playing without speech
            print("Speech is not available:", e, file=sys.stderr)
            self.client = None
            return
        reader = screen_reader_voice() if "reader" in (self.voice, self.rate) else {}
        module = reader.get("module") if self.voice == "reader" else (None if self.voice == "default" else self.voice)
        try:
            if module:
                self.client.set_output_module(module)
            if self.voice == "reader" and reader.get("voice"):
                self.client.set_synthesis_voice(reader["voice"])
            rate = reader.get("rate", 0) if self.rate == "reader" else self.rate
            self.client.set_rate(int(rate))
        except Exception as e:
            print("Could not set the voice:", e, file=sys.stderr)

    def configure(self, voice, rate):
        if (voice, rate) != (self.voice, self.rate):
            self.voice, self.rate = voice, rate
            self.connect()

    def say(self, text):
        self.last = text
        if self.client:
            try:
                self.client.cancel()
                self.client.speak(text)
            except Exception as e:
                print("Speech failed:", e, file=sys.stderr)
        elif self.mode == "print":
            print("SAY:", text, flush=True)

    def stop(self):
        if self.client:
            try:
                self.client.cancel()
            except Exception:
                pass

    def close(self):
        if self.client:
            try:
                self.client.cancel()
                self.client.close()
            except Exception:
                pass
            self.client = None


# ---------------------------------------------------------------- sound building blocks
RNG = np.random.default_rng()


def make_noise(lo, hi, seed, n=1 << 17):
    """Loopable band-limited noise, made by filtering in the frequency domain."""
    rng = np.random.default_rng(seed)
    spec = np.fft.rfft(rng.standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1 / SR)
    spec[(freqs < lo) | (freqs > hi)] = 0
    y = np.fft.irfft(spec, n)
    y *= 0.3 / (np.sqrt(np.mean(y * y)) + 1e-9)
    return y.astype(np.float32)


def band_click(length, centre, width, rng):
    x = rng.standard_normal(length)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(length, 1 / SR)
    spec *= np.exp(-((f - centre) / width) ** 2)
    x = np.fft.irfft(spec, length)
    x *= np.exp(-np.arange(length) / (length * 0.25))
    return x / (np.abs(x).max() + 1e-9)


def gravel_grains(seed):
    """Tiny stone clicks. Real gravel is thousands of these, at random."""
    rng = np.random.default_rng(seed)
    grains = []
    for _ in range(40):
        n = int(SR * rng.uniform(0.002, 0.012))
        c = rng.uniform(1200, 6000)
        grains.append((band_click(n, c, c * 0.5, rng) * rng.uniform(0.25, 1.0)).astype(np.float32))
    return grains


def rock_grains(seed):
    """Bigger bumps under the tires when you are off the road."""
    rng = np.random.default_rng(seed)
    grains = []
    for _ in range(12):
        n = int(SR * rng.uniform(0.03, 0.07))
        t = np.arange(n) / SR
        f = rng.uniform(45, 110)
        body = np.sin(TWO_PI * f * t) * np.exp(-t / 0.015)
        grit = band_click(n, rng.uniform(400, 1200), 400, rng) * 0.4
        grains.append(((body + grit) * rng.uniform(0.5, 1.0)).astype(np.float32))
    return grains


def groove_thumps(seed):
    """One rumble strip groove: a short low thump. Grooves are 30 cm apart,
    so at speed they blur into a buzzing brrr whose pitch rises with speed."""
    rng = np.random.default_rng(seed)
    grains = []
    for _ in range(6):
        n = int(SR * 0.03)
        t = np.arange(n) / SR
        f = rng.uniform(80, 100) - 900 * t
        body = np.sin(np.cumsum(TWO_PI * f / SR)) * np.exp(-t / 0.008)
        click = band_click(n, 600, 300, rng) * np.exp(-t / 0.002) * 0.5
        grains.append((body + click).astype(np.float32))
    return grains


def pan_lr(p):
    a = (np.clip(p, -1, 1) + 1) * (math.pi / 4)
    return np.cos(a), np.sin(a)


class Ramp:
    """A value that glides to its target over one chunk, so changes don't click."""

    def __init__(self, v=0.0):
        self.cur = float(v)
        self.target = float(v)

    def take(self, n):
        a, b = self.cur, self.target
        self.cur = b
        if a == b:
            return a
        return np.linspace(a, b, n, endpoint=False, dtype=np.float32)

    def silent(self):
        return self.cur == 0 and self.target == 0


# ---------------------------------------------------------------- voices
class EngineVoice:
    """Piston engines are built from their firing pattern; electric motors whine."""
    K = 160

    def __init__(self, breath):
        self.spec = VEHICLES[0]["engine"]
        self.breath = breath
        self.bpos = 0
        self.theta = 0.0
        self.phase2 = 0.0
        self.phase3 = 0.0
        self.rpm = Ramp(850)
        self.throttle = Ramp(0)
        self.gain = Ramp(0)
        self.w_prev = np.zeros(self.K)
        self.ks = np.arange(1, self.K + 1)

    def configure(self, spec):
        self.spec = spec
        self.rpm.cur = self.rpm.target = spec.get("idle", 0)
        self.w_prev = np.zeros(self.K)

    def render(self, n):
        rpm, thr, g = self.rpm.take(n), self.throttle.take(n), self.gain.take(n)
        if self.gain.silent() and np.isscalar(g):
            return None
        if self.spec["kind"] == "electric":
            return self._electric(n, rpm, thr, g)
        sp = self.spec
        cyl = sp["cyl"]
        rpm_a = np.broadcast_to(np.asarray(rpm, dtype=np.float64), (n,))
        theta = self.theta + np.cumsum(TWO_PI * (rpm_a / 120) / SR)
        self.theta = float(theta[-1] % TWO_PI)
        f_cycle = rpm_a[-1] / 120
        thr_last = float(np.atleast_1d(thr)[-1])
        ks = self.ks
        fk = ks * f_cycle
        firing = ks % cyl == 0
        lumpy = sp["uneven"] * np.clip(1 + 0.35 * RNG.standard_normal(self.K), 0, None)
        w = np.where(firing, 1.0, lumpy) / np.maximum(ks / cyl, 0.5) ** 0.8
        bright = 250 + thr_last * 1600 + rpm_a[-1] * 0.12
        w = w / (1 + (fk / bright) ** 2)
        w[fk > 3200] = 0
        w[fk < 25] *= 0.3
        w /= np.sqrt((w * w).sum()) * 2.5 + 1e-9
        S = np.sin(np.outer(ks, theta))
        r = np.arange(n) / n
        sig = self.w_prev @ S + r * ((w - self.w_prev) @ S)
        self.w_prev = w
        idx = (self.bpos + np.arange(n)) % len(self.breath)
        self.bpos = (self.bpos + n) % len(self.breath)
        pulse = ((1 + np.cos(cyl * theta)) * 0.5) ** 3
        breath = self.breath[idx] * pulse * (0.15 + 0.5 * np.asarray(thr))
        return ((sig + breath * 0.6) * g).astype(np.float32)

    def _electric(self, n, frac, thr, g):
        fr = np.broadcast_to(np.asarray(frac, dtype=np.float64), (n,))
        f = 60 + fr * 1700
        ph = self.theta + np.cumsum(TWO_PI * f / SR)
        self.theta = float(ph[-1] % TWO_PI)
        inv = self.phase2 + np.cumsum(TWO_PI * (2400 + 300 * fr) / SR)
        self.phase2 = float(inv[-1] % TWO_PI)
        avas = self.phase3 + np.arange(1, n + 1) * (TWO_PI * 420 / SR)
        self.phase3 = float(avas[-1] % TWO_PI)
        load = 0.4 + 0.6 * np.asarray(thr)
        whine = (0.6 * np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)) * load * np.minimum(1, fr * 4)
        whine += 0.04 * np.sin(inv) * load
        # Real electric cars play a soft hum at low speed so people can hear them.
        hum = (np.sin(avas) + np.sin(avas * 1.017)) * 0.15 * np.clip(1 - fr / 0.35, 0, 1)
        return ((whine + hum) * 0.45 * g).astype(np.float32)


class NoiseLoop:
    def __init__(self, buf, lfo=None, depth=0.0, lfo_freq=8.0):
        self.buf = buf
        self.pos = random.randrange(len(buf))
        self.gain = Ramp(0)
        self.pan = Ramp(0)
        self.lfo = lfo
        self.lfo_freq = lfo_freq
        self.lfo_phase = 0.0
        self.depth = depth

    def render(self, n):
        if self.gain.silent():
            self.pan.take(n)
            return None, 0
        idx = (self.pos + np.arange(n)) % len(self.buf)
        self.pos = (self.pos + n) % len(self.buf)
        x = self.buf[idx]
        if self.lfo:
            ph = self.lfo_phase + np.arange(1, n + 1) * (self.lfo_freq / SR)
            self.lfo_phase = float(ph[-1] % 1)
            frac = ph % 1
            if self.lfo == "saw":
                m = 1 - frac
            else:
                m = 0.5 + 0.5 * np.sin(TWO_PI * frac)
            x = x * (1 - self.depth + self.depth * m).astype(np.float32)
        return x * self.gain.take(n), self.pan.take(n)


class GrainVoice:
    """Many short sounds, either at a steady beat (rumble strip grooves) or at random (gravel)."""

    def __init__(self, grains, periodic=False):
        self.grains = grains
        self.maxlen = max(len(g) for g in grains)
        self.tail = np.zeros(0, np.float32)
        self.gain = Ramp(0)
        self.pan = Ramp(0)
        self.rate = 0.0
        self.periodic = periodic
        self.phase = 0.0

    def render(self, n):
        active = not self.gain.silent() and self.rate > 0.5
        if not active and not len(self.tail):
            self.gain.take(n)
            self.pan.take(n)
            return None, 0
        buf = np.zeros(n + self.maxlen, np.float32)
        buf[:len(self.tail)] += self.tail
        if active:
            gs = self.grains
            if self.periodic:
                period = SR / self.rate
                pos = (1 - self.phase) * period
                while pos < n:
                    g = gs[random.randrange(len(gs))]
                    s = int(pos)
                    buf[s:s + len(g)] += g
                    pos += period * random.uniform(0.97, 1.03)
                self.phase = clamp(1 - (pos - n) / period, 0, 0.999)
            else:
                for s in RNG.integers(0, n, RNG.poisson(self.rate * n / SR)):
                    g = gs[random.randrange(len(gs))]
                    buf[s:s + len(g)] += g
        out = buf[:n]
        tail = buf[n:]
        self.tail = tail.copy() if np.any(tail) else np.zeros(0, np.float32)
        return out * self.gain.take(n), self.pan.take(n)


class ToneLoop:
    def __init__(self):
        self.freq = Ramp(300)
        self.gain = Ramp(0)
        self.pan = Ramp(0)
        self.phase = 0.0

    def render(self, n):
        if self.gain.silent():
            self.freq.take(n)
            self.pan.take(n)
            return None, 0
        f = np.broadcast_to(np.asarray(self.freq.take(n), dtype=np.float64), (n,))
        ph = self.phase + np.cumsum(TWO_PI * f / SR)
        self.phase = float(ph[-1] % TWO_PI)
        return (np.sin(ph) * self.gain.take(n)).astype(np.float32), self.pan.take(n)


# ---------------------------------------------------------------- the mixer and sound effects
class Audio:
    def __init__(self, volume):
        self.master = volume
        self.clock = 0
        self.shots = []
        self.low = make_noise(20, 350, 1)
        self.breathn = make_noise(40, 900, 3)
        self.high = make_noise(300, 7000, 4)
        self.tire = make_noise(80, 1500, 5)
        self.windn = make_noise(300, 5000, 6)
        self.mid = make_noise(900, 3000, 7)
        self.gravel_g = gravel_grains(8)
        self.rock_g = rock_grains(9)
        self.engine = EngineVoice(self.breathn)
        self.tires = NoiseLoop(self.tire)
        self.wind = NoiseLoop(self.windn, "sine", 0.35, 0.23)
        self.rumble = GrainVoice(groove_thumps(10), periodic=True)
        self.gravel = GrainVoice(self.gravel_g)
        self.offroad = GrainVoice(self.gravel_g + self.rock_g)
        self.edgetone = ToneLoop()
        self.turbo = NoiseLoop(self.high, "sine", 0.3, 3.0)
        self.voices = [self.tires, self.wind, self.rumble, self.gravel, self.offroad, self.edgetone, self.turbo]
        init = pygame.mixer.get_init()
        self.channel = pygame.mixer.Channel(0) if init else None
        self.size = init[1] if init else -16

    def render(self, n=CHUNK):
        L = np.zeros(n, np.float32)
        R = np.zeros(n, np.float32)
        e = self.engine.render(n)
        if e is not None:
            L += e * 0.707
            R += e * 0.707
        for v in self.voices:
            m, p = v.render(n)
            if m is None:
                continue
            pl, pr = pan_lr(p)
            L += m * pl
            R += m * pr
        keep = []
        for start, data in self.shots:
            rel = start - self.clock
            if rel < n:
                a = max(0, -rel)
                b = min(len(data), n - rel)
                lo = max(0, rel)
                if b > a:
                    L[lo:lo + b - a] += data[a:b, 0]
                    R[lo:lo + b - a] += data[a:b, 1]
            if start + len(data) > self.clock + n:
                keep.append((start, data))
        self.shots = keep
        self.clock += n
        out = np.stack([L, R], axis=1) * self.master
        # Soft limiter: quiet sounds pass untouched, loud peaks are rounded off instead of distorting.
        mag = np.abs(out)
        over = mag > 0.8
        if over.any():
            out[over] = np.sign(out[over]) * (0.8 + 0.2 * np.tanh((mag[over] - 0.8) / 0.2))
        return out

    def pump(self):
        """Keep one chunk playing and one waiting, so the sound never stops."""
        if not self.channel:
            return
        if not self.channel.get_busy():
            self.channel.play(self._sound())
        while self.channel.get_queue() is None:
            self.channel.queue(self._sound())

    def _sound(self):
        out = self.render()
        if abs(self.size) == 32:  # pygame reports 32-bit float as -32
            return pygame.sndarray.make_sound(np.ascontiguousarray(out, dtype=np.float32))
        return pygame.sndarray.make_sound((out * 32000).astype(np.int16))

    def silence(self):
        self.engine.gain.target = 0
        for v in self.voices:
            v.gain.target = 0

    # --- one-shot building blocks
    def add(self, mono, pan=0.0, delay=0.0):
        pl, pr = pan_lr(pan)
        data = np.stack([mono * pl, mono * pr], axis=1).astype(np.float32)
        self.shots.append((self.clock + int(delay * SR), data))

    def tone(self, freq, dur, vol, pan=0.0, wave="sine", delay=0.0):
        n = int((dur + 0.03) * SR)
        t = np.arange(n) / SR
        s = np.sin(TWO_PI * freq * t)
        if wave == "square":
            s = np.sign(s) * 0.6
        elif wave == "triangle":
            s = np.arcsin(s) * (2 / math.pi)
        env = np.where(t < 0.01, t / 0.01, np.exp(math.log(1e-4) * (t - 0.01) / max(dur - 0.01, 0.01)))
        self.add((s * env * vol).astype(np.float32), pan, delay)

    def partials(self, freq, dur, vol, parts, pan=0.0, delay=0.0):
        """Struck objects: each partial has its own pitch ratio, loudness and ring time."""
        n = int(dur * SR)
        t = np.arange(n) / SR
        s = np.zeros(n)
        for ratio, amp, ring in parts:
            s += amp * np.sin(TWO_PI * freq * ratio * t) * np.exp(-t / (dur * ring * 0.3))
        s *= np.minimum(1, t / 0.002)
        self.add((s * vol / sum(p[1] for p in parts)).astype(np.float32), pan, delay)

    def bell(self, freq, dur, vol, pan=0.0, delay=0.0):
        # Ratios of a real small bell: the partials are not whole-number multiples.
        self.partials(freq, dur, vol, [(1, 1, 1), (2.0, 0.5, 0.6), (2.76, 0.35, 0.45),
                                       (5.4, 0.15, 0.25), (8.93, 0.06, 0.15)], pan, delay)

    def noise(self, dur, vol, buf, pan=0.0, delay=0.0, then=None):
        n = int(dur * SR)
        start = random.randrange(len(buf))
        idx = (start + np.arange(n)) % len(buf)
        x = buf[idx]
        if then is not None:
            mix = np.linspace(0, 1, n, dtype=np.float32)
            x = x * (1 - mix) + then[idx] * mix
        env = np.exp(math.log(1e-4) * np.arange(n) / n)
        self.add((x * env * vol * 1.2).astype(np.float32), pan, delay)

    def whoosh(self, dur, vol, pan=0.0, delay=0.0, rising=True):
        n = int(dur * SR)
        start = random.randrange(len(self.low))
        idx = (start + np.arange(n)) % len(self.low)
        mix = np.linspace(0, 1, n, dtype=np.float32)
        if not rising:
            mix = 1 - mix
        x = self.low[idx] * (1 - mix) + self.high[idx] * mix
        env = np.sin(np.pi * np.arange(n) / n) ** 2
        self.add((x * env * vol).astype(np.float32), pan, delay)

    def sweep(self, f0, f1, dur, vol, pan=0.0, delay=0.0):
        n = int(dur * SR)
        f = np.linspace(f0, f1, n)
        ph = np.cumsum(TWO_PI * f / SR)
        env = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.01 * SR))
        self.add((np.sin(ph) * env * vol).astype(np.float32), pan, delay)

    # --- game sounds
    def coin_ahead(self, vol, pan):
        self.bell(2093, 0.25, vol, pan)

    def coin_get(self):
        self.bell(1568, 0.5, 0.28)
        self.bell(2093, 0.7, 0.28, delay=0.08)

    def cone_ahead(self, vol, pan):
        # A hollow plastic knock: low partials that die away fast.
        self.partials(190, 0.14, vol, [(1, 1, 0.6), (2.3, 0.5, 0.35), (3.9, 0.2, 0.2)], pan)

    def cone_hit(self, pan):
        self.partials(160, 0.35, 0.5, [(1, 1, 0.5), (2.2, 0.6, 0.3), (3.6, 0.3, 0.2)], pan)
        self.noise(0.25, 0.4, self.mid, pan, then=self.low)

    def crash(self):
        # A heavy thump, crunching metal, then bits of glass.
        self.sweep(60, 32, 0.6, 0.6)
        self.noise(1.1, 0.7, self.high, then=self.low)
        for _ in range(22):
            f = random.uniform(250, 3500)
            self.partials(f, random.uniform(0.08, 0.3), random.uniform(0.05, 0.15),
                          [(1, 1, 1), (1.41, 0.5, 0.7), (2.13, 0.3, 0.5)],
                          random.uniform(-0.6, 0.6), random.uniform(0, 0.35))
        for _ in range(14):
            self.partials(random.uniform(3000, 7500), 0.1, random.uniform(0.04, 0.1),
                          [(1, 1, 1), (2.7, 0.4, 0.5)], random.uniform(-0.9, 0.9), random.uniform(0.15, 0.9))

    def shift(self):
        self.partials(95, 0.08, 0.12, [(1, 1, 1), (2.6, 0.4, 0.5)])

    def curve_tick(self, pan):
        self.tone(1000, 0.04, 0.25, pan)
        self.tone(1000, 0.04, 0.25, pan, delay=0.12)

    def power_ahead(self, vol, pan):
        self.sweep(700, 1400, 0.07, vol, pan)
        self.sweep(900, 1800, 0.07, vol, pan, delay=0.1)

    def power_get(self, kind):
        self.sweep(400, 2000, 0.35, 0.3)
        if kind == "magnet":
            n = int(0.7 * SR)
            t = np.arange(n) / SR
            s = np.sin(TWO_PI * 220 * t) * (0.5 + 0.5 * np.sin(TWO_PI * 9 * t)) * np.exp(-t / 0.4)
            self.add((s * 0.3).astype(np.float32), delay=0.35)
        elif kind == "shield":
            for i in range(6):
                self.bell(random.uniform(2000, 3200), 0.6, 0.08, random.uniform(-0.5, 0.5), 0.35 + i * 0.05)
        elif kind == "turbo":
            self.whoosh(0.9, 0.6, delay=0.3)
        else:
            self.tone(880, 0.1, 0.25, delay=0.4)
            self.tone(1320, 0.15, 0.25, delay=0.55)

    def power_end(self):
        self.tone(1320, 0.1, 0.2)
        self.tone(880, 0.15, 0.2, delay=0.13)

    def bark(self, vol, pan, pitch=1.6, delay=0.0, dur=0.15):
        """A small dog's bark: a voiced 'arf' whose pitch jumps up and falls, with some breath."""
        n = int(dur * SR)
        t = np.arange(n) / SR
        f = (420 + 520 * np.sin(np.pi * t / dur) ** 0.6) * pitch
        ph = np.cumsum(TWO_PI * f / SR)
        voice = np.sin(ph) + 0.6 * np.sin(2 * ph) + 0.35 * np.sin(3 * ph) + 0.2 * np.sin(4 * ph)
        start = random.randrange(len(self.mid) - n)
        breath = self.mid[start:start + n] * 1.2
        env = np.minimum(1, t / 0.008) * np.exp(-t / (dur * 0.45))
        self.add(((voice * 0.35 + breath) * env * vol).astype(np.float32), pan, delay)

    def puppy_bark(self, vol, pan):
        self.bark(vol, pan, random.uniform(1.5, 1.8))
        if random.random() < 0.5:
            self.bark(vol * 0.9, pan, random.uniform(1.5, 1.8), delay=0.2)

    def paws(self, vol, pan):
        self.partials(random.uniform(1500, 2100), 0.03, vol, [(1, 1, 1), (2.3, 0.4, 0.5)], pan)

    def yelp(self, pan):
        self.bark(0.35, pan, 2.3, dur=0.35)

    def happy_puppy(self, pan):
        self.bark(0.25, pan, 1.9)
        self.bark(0.25, pan, 2.1, delay=0.17)
        self.bark(0.22, pan, 2.0, delay=0.34)

    def shield_used(self, pan):
        self.sweep(320, 120, 0.25, 0.4, pan)
        self.bell(2637, 0.5, 0.2, pan, 0.05)

    def finish(self):
        for i, f in enumerate([523, 659, 784, 1047]):
            self.tone(f, 0.6 if i == 3 else 0.18, 0.3, wave="triangle", delay=i * 0.15)
            self.bell(f * 2, 0.5, 0.12, delay=i * 0.15)

    def fail(self):
        for i, f in enumerate([392, 330, 262]):
            self.tone(f, 0.35, 0.35, wave="triangle", delay=i * 0.3)

    def achievement(self, delay=0.0):
        for i, f in enumerate([784, 988, 1175, 1568]):
            self.bell(f, 0.9, 0.25, delay=delay + i * 0.1)

    def cash(self):
        self.noise(0.12, 0.25, self.mid)
        self.bell(2093, 0.6, 0.3, delay=0.06)
        self.bell(2637, 0.8, 0.3, delay=0.16)

    def denied(self):
        self.tone(220, 0.25, 0.3, wave="triangle")

    def count(self, go):
        self.tone(880 if go else 440, 0.5 if go else 0.2, 0.35, wave="square")

    def guide(self, vol, pan):
        self.tone(660, 0.07, vol, pan)

    def edge_beep(self, close, pan):
        self.tone(700 + close * 500, 0.05, 0.22, pan, "square")

    def click(self):
        self.tone(1200, 0.03, 0.12)

    # --- getting in and out, starting and stopping
    def latch(self, delay=0.0, pan=0.0):
        self.partials(2400, 0.05, 0.25, [(1, 1, 1), (1.7, 0.6, 0.7), (3.1, 0.3, 0.4)], pan, delay)

    def door_open(self, delay=0.0, pan=-0.4):
        self.latch(delay, pan)
        self.noise(0.35, 0.06, self.mid, pan, delay + 0.03)

    def door_close(self, delay=0.0, pan=-0.4):
        # A solid car door: a deep thump from the door panel, then the latch.
        self.partials(75, 0.3, 0.6, [(1, 1, 1), (1.9, 0.5, 0.6), (3.3, 0.25, 0.3)], pan, delay)
        self.noise(0.15, 0.3, self.breathn, pan, delay)
        self.latch(delay + 0.01, pan)

    def seat(self, delay=0.0):
        self.whoosh(0.35, 0.12, delay=delay, rising=False)

    def seatbelt(self, delay=0.0, buckle=True):
        self.noise(0.4 if buckle else 0.25, 0.05, self.high, 0.3, delay)
        self.partials(3200, 0.06, 0.3, [(1, 1, 1), (1.5, 0.7, 0.6)], 0.3, delay + (0.4 if buckle else 0))

    def kickstand(self, delay=0.0):
        self.partials(420, 0.25, 0.4, [(1, 1, 1), (2.4, 0.6, 0.5), (4.1, 0.3, 0.3)], 0.2, delay)

    def key_turn(self, delay=0.0):
        self.partials(3000, 0.04, 0.2, [(1, 1, 1), (2.2, 0.5, 0.5)], 0.1, delay)

    def starter(self, dur=0.9):
        # A starter motor whirs while the pistons push back on each compression.
        n = int(dur * SR)
        t = np.arange(n) / SR
        whir = np.sin(TWO_PI * 150 * t) + 0.5 * np.sin(TWO_PI * 300 * t) + 0.3 * np.sign(np.sin(TWO_PI * 75 * t))
        comp = 0.55 + 0.45 * np.sin(TWO_PI * 5.5 * t) ** 2
        grit = self.mid[:n] * 0.5
        env = np.minimum(1, t / 0.03) * np.minimum(1, (dur - t) / 0.05)
        self.add(((whir * 0.25 + grit) * comp * env * 0.35).astype(np.float32))

    def ev_on(self):
        for i, f in enumerate([523, 784, 1047]):
            self.bell(f, 0.5, 0.18, delay=i * 0.12)

    def ev_off(self):
        for i, f in enumerate([1047, 784, 523]):
            self.bell(f, 0.5, 0.15, delay=i * 0.12)


# ---------------------------------------------------------------- menus
class Item:
    def __init__(self, text, enter=None, change=None, focus=None):
        self.text, self.enter, self.change, self.focus = text, enter, change, focus


class Menu:
    def __init__(self, title, build):
        self.title = title
        self.build = build
        self.i = 0
        self.items = build()

    def refresh(self):
        self.items = self.build()
        self.i = clamp(self.i, 0, len(self.items) - 1)

    @property
    def item(self):
        return self.items[self.i]


# ---------------------------------------------------------------- visuals
VW, VH = 960, 640
HORIZON = 260
ROAD_HALF = 4.0      # metres from the middle of the road to the edge
CAM_H = 1.5
FOCAL = 330.0

PALETTE = {
    "day": dict(sky_top=(70, 130, 220), sky_bot=(185, 220, 250), grass=((44, 155, 64), (36, 136, 54)),
                road=((108, 108, 114), (100, 100, 106)), rumble=((215, 40, 40), (242, 242, 242)),
                line=(245, 245, 245), hill=(58, 118, 78), far_hill=(110, 155, 180), text=(255, 255, 255)),
    "night": dict(sky_top=(4, 6, 22), sky_bot=(24, 30, 72), grass=((16, 52, 26), (12, 44, 21)),
                  road=((58, 58, 66), (52, 52, 60)), rumble=((150, 30, 30), (175, 175, 175)),
                  line=(230, 230, 160), hill=(14, 28, 30), far_hill=(26, 36, 64), text=(255, 255, 255)),
}
LOOK = {"hatch": (205, 45, 45), "pickup": (40, 90, 195), "electric": (236, 236, 242), "sports": (246, 200, 30),
        "motorcycle": (32, 32, 38), "racecar": (30, 170, 82)}
EXHAUST = {"hatch": [(80, 152)], "pickup": [(62, 156)], "sports": [(122, 152), (158, 152)],
           "motorcycle": [(178, 138)], "racecar": [(140, 152)], "electric": []}
YELLOW = (255, 220, 60)
CYAN = (90, 230, 255)
ORANGE = (255, 140, 30)


# Each stage has its own countryside.
STAGE_THEME = ["meadow", "forest", "farm", "works", "city"]
THEMES = {
    "meadow": (0.55, ["bush", "bush", "flowers", "flowers", "tree"]),
    "forest": (0.85, ["tree", "pine", "pine", "bush"]),
    "farm": (0.65, ["fence", "fence", "hay", "tree", "barn"]),
    "works": (0.7, ["barrier", "barrier", "worksign", "bush"]),
    "city": (0.8, ["lamp", "lamp", "building", "building"]),
}
SCENERY_X = {"lamp": (1.4, 1.6), "fence": (1.45, 1.6), "barrier": (1.4, 1.6), "worksign": (1.5, 1.7),
             "building": (3.2, 5.0), "barn": (3.5, 5.0)}


def lighter(c, f=1.25, add=30):
    return tuple(min(255, int(v * f + add)) for v in c)


def draw_scenery(s, kind, x, y, sc, r, night, side):
    """Roadside things, drawn to scale in metres."""
    def m(v):
        return v * sc
    if m(1) < 0.6:
        return
    shade = 0.55 if night else 1.0
    R = pygame.draw.rect
    C = pygame.draw.circle
    P = pygame.draw.polygon
    if kind == "tree":
        R(s, darker((110, 75, 40), shade), (x - m(0.2), y - m(2.2), m(0.4) + 1, m(2.2)))
        g = darker((40 + int(40 * r), 130 + int(40 * r), 50), shade)
        for ox, oy, rr in ((-0.8, 3.0, 1.3), (0.8, 3.0, 1.3), (0, 4.0, 1.5)):
            C(s, g, (int(x + m(ox)), int(y - m(oy))), max(1, int(m(rr))))
        C(s, lighter(g, 1.1, 15), (int(x - m(0.4)), int(y - m(4.4))), max(1, int(m(0.6))))
    elif kind == "pine":
        R(s, darker((100, 70, 40), shade), (x - m(0.15), y - m(1.2), m(0.3) + 1, m(1.2)))
        g = darker((25, 100 + int(30 * r), 50), shade)
        for base, w, h in ((1.0, 1.6, 2.6), (2.4, 1.2, 2.4), (3.8, 0.8, 2.2)):
            P(s, g, [(x - m(w), y - m(base)), (x + m(w), y - m(base)), (x, y - m(base + h))])
    elif kind in ("bush", "flowers"):
        g = darker((50, 140 + int(30 * r), 55), shade)
        C(s, g, (int(x - m(0.4)), int(y - m(0.5))), max(1, int(m(0.6))))
        C(s, g, (int(x + m(0.4)), int(y - m(0.55))), max(1, int(m(0.7))))
        if kind == "flowers" and m(1) > 4:
            for i, col in enumerate(((240, 80, 120), (250, 230, 70), (250, 250, 250))):
                C(s, darker(col, shade), (int(x + m(-0.5 + 0.5 * i)), int(y - m(0.9 + 0.2 * (i % 2)))),
                  max(1, int(m(0.15))))
    elif kind == "fence":
        wood = darker((150, 110, 65), shade)
        R(s, wood, (x - m(0.08), y - m(1.2), m(0.16) + 1, m(1.2)))
        R(s, wood, (x - m(1.0), y - m(0.95), m(2.0), m(0.12) + 1))
        R(s, wood, (x - m(1.0), y - m(0.55), m(2.0), m(0.12) + 1))
    elif kind == "hay":
        C(s, darker((215, 175, 80), shade), (int(x), int(y - m(0.8))), max(1, int(m(0.8))))
        C(s, darker((170, 130, 50), shade), (int(x), int(y - m(0.8))), max(1, int(m(0.45))), max(1, int(m(0.08))))
    elif kind == "barn":
        red = darker((170, 40, 35), shade)
        R(s, red, (x - m(3), y - m(4), m(6), m(4)))
        P(s, darker((90, 30, 30), shade), [(x - m(3.3), y - m(4)), (x + m(3.3), y - m(4)), (x, y - m(6))])
        R(s, (235, 235, 235), (x - m(1), y - m(2.6), m(2), m(2.6)), max(1, int(m(0.15))))
        pygame.draw.line(s, (235, 235, 235), (x - m(1), y - m(2.6)), (x + m(1), y), max(1, int(m(0.12))))
    elif kind == "barrier":
        legs = darker((90, 90, 90), shade)
        R(s, legs, (x - m(0.9), y - m(1.0), m(0.1) + 1, m(1.0)))
        R(s, legs, (x + m(0.8), y - m(1.0), m(0.1) + 1, m(1.0)))
        board = pygame.Rect(int(x - m(1.0)), int(y - m(1.1)), max(2, int(m(2.0))), max(2, int(m(0.4))))
        R(s, darker((255, 120, 20), shade), board)
        if board.w > 12:
            for i in range(4):
                bx = board.x + board.w * i / 4
                P(s, darker((250, 250, 250), shade), [(bx, board.bottom), (bx + board.w / 8, board.bottom),
                                                      (bx + board.w / 4, board.y), (bx + board.w / 8, board.y)])
    elif kind == "worksign":
        R(s, darker((120, 120, 120), shade), (x - m(0.05), y - m(2.0), m(0.1) + 1, m(2.0)))
        cy = y - m(2.2)
        P(s, darker((255, 140, 20), shade), [(x, cy - m(0.6)), (x + m(0.6), cy), (x, cy + m(0.6)), (x - m(0.6), cy)])
        if m(1) > 6:
            R(s, (20, 20, 20), (x - m(0.06), cy - m(0.35), m(0.12) + 1, m(0.4)))
            C(s, (20, 20, 20), (int(x), int(cy + m(0.2))), max(1, int(m(0.07))))
    elif kind == "lamp":
        pole = (120, 120, 130)
        R(s, pole, (x - m(0.08), y - m(7), m(0.16) + 1, m(7)))
        arm = -side
        pygame.draw.line(s, pole, (x, y - m(7)), (x + arm * m(1.5), y - m(7.2)), max(1, int(m(0.12))))
        lx, ly = int(x + arm * m(1.5)), int(y - m(7.0))
        if night:
            C(s, (255, 230, 150), (lx, ly), max(2, int(m(0.9))), max(1, int(m(0.08))))
        C(s, (255, 245, 190) if night else (200, 200, 190), (lx, ly), max(1, int(m(0.3))))
    elif kind == "building":
        h = 12 + 16 * r
        body = pygame.Rect(int(x - m(4)), int(y - m(h)), max(2, int(m(8))), max(2, int(m(h))))
        R(s, (32, 34, 50) if night else (150, 150, 160), body)
        if body.w > 24:
            cols, rows = 4, int(h / 3)
            rnd = random.Random(int(r * 10000))
            for cx_ in range(cols):
                for ry in range(rows):
                    if rnd.random() < (0.55 if night else 0.9):
                        wx = body.x + body.w * (cx_ + 0.25) / cols
                        wy = body.y + body.h * (ry + 0.25) / rows
                        col = (255, 220, 120) if night else (90, 120, 160)
                        R(s, col, (wx, wy, body.w / cols * 0.5, body.h / rows * 0.45))
    elif kind in ("curve_left", "curve_right"):
        R(s, darker((120, 120, 120), shade), (x - m(0.05), y - m(2.0), m(0.1) + 1, m(2.0)))
        cy = y - m(2.3)
        P(s, darker((250, 210, 30), shade), [(x, cy - m(0.7)), (x + m(0.7), cy), (x, cy + m(0.7)), (x - m(0.7), cy)])
        if m(1) > 5:
            d = -1 if kind == "curve_left" else 1
            P(s, (20, 20, 20), [(x - d * m(0.3), cy - m(0.3)), (x + d * m(0.25), cy), (x - d * m(0.3), cy + m(0.3)),
                                (x - d * m(0.1), cy)])


def draw_puppy(s, x, y, sc, facing, now, running, colour):
    """A little side-on puppy with floppy ears and a wagging tail."""
    def m(v):
        return v * sc
    if m(1) < 3:
        return
    dark = darker(colour, 0.6)
    legs = math.sin(now * 22) if running else 0
    for i, lx in enumerate((-0.22, -0.12, 0.12, 0.22)):
        swing = legs * (1 if i % 2 else -1) * 0.08
        pygame.draw.line(s, dark, (x + facing * m(lx), y - m(0.25)), (x + facing * m(lx + swing), y),
                         max(1, int(m(0.06))))
    body = pygame.Rect(0, 0, max(2, int(m(0.6))), max(2, int(m(0.28))))
    body.center = (int(x), int(y - m(0.32)))
    pygame.draw.ellipse(s, colour, body)
    wag = math.sin(now * (18 if not running else 10)) * 0.5
    tx, ty = x - facing * m(0.3), y - m(0.38)
    pygame.draw.line(s, colour, (tx, ty), (tx - facing * m(0.18), ty - m(0.18) + m(wag * 0.1)), max(1, int(m(0.05))))
    hx, hy = int(x + facing * m(0.33)), int(y - m(0.52))
    pygame.draw.circle(s, colour, (hx, hy), max(2, int(m(0.15))))
    pygame.draw.circle(s, colour, (int(hx + facing * m(0.13)), int(hy + m(0.04))), max(1, int(m(0.08))))
    pygame.draw.circle(s, (20, 20, 20), (int(hx + facing * m(0.21)), int(hy + m(0.02))), max(1, int(m(0.035))))
    pygame.draw.ellipse(s, dark, (hx - facing * m(0.05) - m(0.06), hy - m(0.08), max(2, m(0.12)), max(2, m(0.22))))
    pygame.draw.circle(s, (15, 15, 15), (int(hx + facing * m(0.07)), int(hy - m(0.04))), max(1, int(m(0.03))))


def darker(c, f=0.7):
    return tuple(int(v * f) for v in c)


def car_sprite(vid, braking, night):
    """Draw a vehicle from behind on its own see-through picture."""
    s = pygame.Surface((280, 170), pygame.SRCALPHA)
    col = LOOK[vid]
    dark = darker(col)
    glass = (40, 60, 92)
    tyre = (18, 18, 20)
    lamp = (255, 45, 45) if braking else ((200, 30, 30) if night else (140, 22, 22))
    R = pygame.draw.rect
    P = pygame.draw.polygon
    if vid == "hatch":
        R(s, tyre, (40, 138, 42, 24), border_radius=5); R(s, tyre, (198, 138, 42, 24), border_radius=5)
        P(s, dark, [(62, 96), (218, 96), (198, 46), (82, 46)])
        P(s, glass, [(74, 91), (206, 91), (190, 53), (90, 53)])
        R(s, col, (30, 94, 220, 56), border_radius=14)
        R(s, lamp, (38, 104, 42, 16), border_radius=4); R(s, lamp, (200, 104, 42, 16), border_radius=4)
        R(s, (245, 245, 245), (114, 120, 52, 16)); R(s, (40, 40, 40), (114, 120, 52, 16), 2)
        R(s, (55, 55, 60), (32, 140, 216, 10), border_radius=4)
        R(s, lighter(col), (44, 97, 192, 4), border_radius=2)
    elif vid == "pickup":
        R(s, tyre, (24, 136, 50, 28), border_radius=6); R(s, tyre, (206, 136, 50, 28), border_radius=6)
        P(s, dark, [(72, 86), (208, 86), (194, 38), (86, 38)])
        P(s, glass, [(84, 82), (196, 82), (184, 45), (96, 45)])
        R(s, col, (18, 84, 244, 66), border_radius=8)
        R(s, dark, (42, 96, 196, 40), 3, border_radius=4)
        R(s, lamp, (22, 90, 16, 42), border_radius=3); R(s, lamp, (242, 90, 16, 42), border_radius=3)
        R(s, (245, 245, 245), (114, 138, 52, 14))
        R(s, (150, 150, 155), (16, 148, 248, 10), border_radius=3)
        R(s, lighter(col), (24, 87, 232, 4), border_radius=2)
    elif vid == "electric":
        R(s, tyre, (40, 138, 42, 24), border_radius=5); R(s, tyre, (198, 138, 42, 24), border_radius=5)
        P(s, (205, 210, 220), [(56, 98), (224, 98), (196, 48), (84, 48)])
        P(s, glass, [(68, 93), (212, 93), (190, 55), (90, 55)])
        R(s, col, (28, 94, 224, 56), border_radius=24)
        R(s, lamp, (40, 106, 200, 9), border_radius=4)
        R(s, (60, 140, 255), (128, 124, 24, 10), border_radius=3)
        R(s, (90, 90, 100), (34, 142, 212, 8), border_radius=4)
        R(s, (255, 255, 255), (52, 97, 176, 3), border_radius=2)
    elif vid == "sports":
        R(s, tyre, (34, 140, 52, 22), border_radius=5); R(s, tyre, (194, 140, 52, 22), border_radius=5)
        P(s, dark, [(82, 112), (198, 112), (178, 76), (102, 76)])
        P(s, glass, [(92, 108), (188, 108), (172, 82), (108, 82)])
        R(s, col, (20, 108, 240, 44), border_radius=18)
        R(s, lighter(col), (40, 111, 200, 3), border_radius=2)
        R(s, (25, 25, 25), (28, 90, 224, 8), border_radius=3)
        R(s, (25, 25, 25), (60, 96, 8, 14)); R(s, (25, 25, 25), (212, 96, 8, 14))
        R(s, lamp, (30, 118, 62, 10), border_radius=4); R(s, lamp, (188, 118, 62, 10), border_radius=4)
        for x, y in EXHAUST["sports"]:
            pygame.draw.circle(s, (150, 150, 155), (x, y - 2), 7)
            pygame.draw.circle(s, (30, 30, 30), (x, y - 2), 4)
    elif vid == "motorcycle":
        pygame.draw.ellipse(s, tyre, (118, 112, 44, 54))
        R(s, (60, 60, 66), (112, 104, 56, 14), border_radius=6)
        pygame.draw.line(s, (170, 170, 175), (78, 76), (202, 76), 5)
        R(s, (60, 60, 170), (108, 52, 64, 58), border_radius=14)
        pygame.draw.line(s, (60, 60, 170), (112, 70), (86, 78), 10)
        pygame.draw.line(s, (60, 60, 170), (168, 70), (194, 78), 10)
        pygame.draw.circle(s, (215, 35, 35), (140, 38), 22)
        R(s, (30, 30, 40), (124, 32, 32, 10), border_radius=4)
        R(s, lamp, (126, 98, 28, 8), border_radius=3)
        R(s, (150, 150, 155), (172, 128, 22, 8), border_radius=3)
    elif vid == "racecar":
        R(s, tyre, (16, 104, 64, 58), border_radius=8); R(s, tyre, (200, 104, 64, 58), border_radius=8)
        R(s, col, (94, 98, 92, 58), border_radius=10)
        P(s, dark, [(104, 100), (176, 100), (140, 62)])
        R(s, (25, 25, 25), (30, 66, 220, 14), border_radius=3)
        R(s, col, (26, 54, 10, 38)); R(s, col, (244, 54, 10, 38))
        R(s, (255, 255, 255), (118, 112, 44, 20), border_radius=4)
        R(s, lamp, (130, 140, 20, 8), border_radius=2)
    return s


class View:
    """What a sighted helper sees. Everything here is also said aloud."""

    def __init__(self, game):
        self.game = game
        self.surf = pygame.Surface((VW, VH))
        self.f_small = pygame.font.Font(None, 30)
        self.f_med = pygame.font.Font(None, 40)
        self.f_big = pygame.font.Font(None, 64)
        self.f_huge = pygame.font.Font(None, 150)
        rng = random.Random(3)
        self.stars = [(rng.randrange(VW), rng.randrange(HORIZON - 10), rng.choice((1, 1, 2))) for _ in range(90)]
        self.sprites = {}
        self.puffs = []
        self.pops = []
        self.flash = 0.0
        self.shake = 0.0
        self.menu_z = 0.0
        self.puff_t = 0.0
        self.shade = pygame.Surface((VW, VH), pygame.SRCALPHA)
        self.clouds = [[rng.uniform(0, VW), rng.uniform(85, HORIZON - 80), rng.uniform(0.6, 1.3)] for _ in range(6)]
        self.skyline = pygame.Surface((VW, 130), pygame.SRCALPHA)
        x = 0
        while x < VW:
            w, h = rng.randint(30, 70), rng.randint(40, 125)
            pygame.draw.rect(self.skyline, (18, 20, 38), (x, 130 - h, w, h))
            for wy in range(130 - h + 6, 124, 10):
                for wx in range(x + 5, x + w - 6, 9):
                    if rng.random() < 0.35:
                        pygame.draw.rect(self.skyline, (240, 210, 120), (wx, wy, 4, 5))
            x += w + rng.randint(0, 8)
        self.beam = pygame.Surface((VW, VH), pygame.SRCALPHA)
        bands = 12
        for i in range(bands):
            t0, t1 = i / bands, (i + 1) / bands
            y0 = VH - 130 + (HORIZON + 40 - (VH - 130)) * t0
            y1 = VH - 130 + (HORIZON + 40 - (VH - 130)) * t1
            w0, w1 = 80 + 220 * t0, 80 + 220 * t1
            pygame.draw.polygon(self.beam, (255, 240, 190, int(60 * (1 - t0) ** 1.5)),
                                [(VW // 2 - w0, y0), (VW // 2 + w0, y0), (VW // 2 + w1, y1), (VW // 2 - w1, y1)])
        self.shadow = pygame.Surface((260, 34), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (0, 0, 0, 95), (0, 0, 260, 34))
        self.bubble = {}

    # --- little effects the game can trigger
    def pop(self, text, color):
        self.pops.append([text, color, 1.2])

    def crash(self):
        self.flash = 0.5
        self.shake = 0.5

    # --- helpers
    def text(self, s, msg, font, color, pos, center=False, shadow=True):
        img = font.render(msg, True, color)
        r = img.get_rect()
        if center:
            r.center = pos
        else:
            r.topleft = pos
        if shadow:
            s.blit(font.render(msg, True, (0, 0, 0)), r.move(2, 2))
        s.blit(img, r)
        return r

    def wrap(self, msg, font, width):
        lines, line = [], ""
        for w in msg.split():
            test = (line + " " + w).strip()
            if font.size(test)[0] > width and line:
                lines.append(line)
                line = w
            else:
                line = test
        if line:
            lines.append(line)
        return lines

    def panel(self, s, rect, alpha=175):
        p = pygame.Surface(rect.size, pygame.SRCALPHA)
        p.fill((0, 0, 0, alpha))
        s.blit(p, rect.topleft)
        pygame.draw.rect(s, (255, 255, 255), rect, 2, border_radius=6)

    def sprite(self, vid, braking, night):
        key = (vid, braking, night)
        if key not in self.sprites:
            self.sprites[key] = car_sprite(vid, braking, night)
        return self.sprites[key]

    # --- the road
    def scene(self, s, z, car_x, curve_at, night, objects=(), finish=None, dt=0.0, theme="forest", segs=()):
        pal = PALETTE["night" if night else "day"]
        for i in range(14):
            t = i / 13
            c = tuple(int(pal["sky_top"][k] + (pal["sky_bot"][k] - pal["sky_top"][k]) * t) for k in range(3))
            pygame.draw.rect(s, c, (0, int(i * HORIZON / 14), VW, HORIZON // 14 + 2))
        if night:
            for x, y, r in self.stars:
                pygame.draw.circle(s, (230, 230, 255), (x, y), r)
            pygame.draw.circle(s, (240, 240, 220), (660, 110), 28)
        else:
            pygame.draw.circle(s, (255, 240, 170), (660, 110), 34)
            for c in self.clouds:
                c[0] += dt * 7 * c[2]
                if c[0] > VW + 120:
                    c[0] = -120
                cx_, cy_, k = c
                for ox, oy, w, h in ((-40, 0, 90, 34), (0, -14, 90, 44), (36, 2, 80, 30)):
                    pygame.draw.ellipse(s, (248, 248, 252), (cx_ + ox * k - w * k / 2, cy_ + oy * k, w * k, h * k))
        bend = curve_at(z + 60) * 120
        far = [(x - bend * 0.3, HORIZON - 40 - 30 * math.sin(x / 140)) for x in range(-200, VW + 260, 40)]
        pygame.draw.polygon(s, pal["far_hill"], [(-200, HORIZON)] + far + [(VW + 260, HORIZON)])
        near = [(x - bend * 0.6, HORIZON - 14 - 18 * math.sin(x / 90 + 1)) for x in range(-200, VW + 260, 30)]
        if theme == "city":
            s.blit(self.skyline, (-int(bend * 0.4) % VW - VW, HORIZON - 130))
            s.blit(self.skyline, (-int(bend * 0.4) % VW, HORIZON - 130))
        else:
            pygame.draw.polygon(s, pal["hill"], [(-200, HORIZON)] + near + [(VW + 260, HORIZON)])
        s.fill(pal["grass"][0], (0, HORIZON, VW, VH - HORIZON))

        N, D, near_d = 70, 140.0, 1.2
        pts = []
        dx = ddx = 0.0
        prev = near_d
        for i in range(N + 1):
            d = near_d + (D - near_d) * (i / N) ** 1.6
            step = d - prev
            prev = d
            ddx += curve_at(z + d) * 0.012 * step
            dx += ddx * step
            sc = FOCAL / d
            pts.append((HORIZON + CAM_H * sc, VW / 2 + (dx - car_x * ROAD_HALF) * sc, ROAD_HALF * sc, sc, d))
        for i in range(N - 1, -1, -1):
            ay, ax, ah, asc, ad = pts[i]
            by, bx, bh, bsc, bd = pts[i + 1]
            stripe = int((z + ad) / 6) % 2
            if stripe:
                pygame.draw.rect(s, pal["grass"][1], (0, int(by), VW, int(ay - by) + 1))
            rw_a, rw_b = 0.5 * asc, 0.5 * bsc
            for side in (-1, 1):
                pygame.draw.polygon(s, pal["rumble"][stripe], [
                    (ax + side * ah, ay), (ax + side * (ah + rw_a), ay),
                    (bx + side * (bh + rw_b), by), (bx + side * bh, by)])
            pygame.draw.polygon(s, pal["road"][stripe], [(ax - ah, ay), (ax + ah, ay), (bx + bh, by), (bx - bh, by)])
            lw_a, lw_b = 0.12 * asc, 0.12 * bsc
            for side in (-1, 1):
                ea, eb = ah * 0.95, bh * 0.95
                pygame.draw.polygon(s, pal["line"], [(ax + side * ea, ay), (ax + side * (ea - lw_a), ay),
                                                     (bx + side * (eb - lw_b), by), (bx + side * eb, by)])
            if stripe == 0:
                pygame.draw.polygon(s, pal["line"], [(ax - lw_a / 2, ay), (ax + lw_a / 2, ay),
                                                     (bx + lw_b / 2, by), (bx - lw_b / 2, by)])

        def project(dist, x):
            for i in range(N):
                if pts[i][4] <= dist < pts[i + 1][4]:
                    a, b = pts[i], pts[i + 1]
                    t = (dist - a[4]) / (b[4] - a[4])
                    y = a[0] + (b[0] - a[0]) * t
                    cx = a[1] + (b[1] - a[1]) * t
                    sc = a[3] + (b[3] - a[3]) * t
                    return cx + x * ROAD_HALF * sc, y, sc
            return None

        things = []
        density, kinds = THEMES.get(theme, THEMES["forest"])
        spacing = 16
        for k in range(int(z // spacing) + 1, int((z + D) // spacing) + 1):
            for side in (-1, 1):
                rnd = random.Random(k * 7919 + side * 104729 + len(theme) * 31)
                if rnd.random() > density:
                    continue
                kind = rnd.choice(kinds)
                lo, hi = SCENERY_X.get(kind, (1.8, 3.6))
                things.append((k * spacing + rnd.uniform(0, spacing * 0.5) - z, side * rnd.uniform(lo, hi),
                               kind, rnd.random(), side))
        for seg in segs:
            d = seg["start"] - 70 - z
            if near_d < d < D:
                side = 1 if seg["curve"] > 0 else -1
                things.append((d, side * 1.5, "curve_right" if seg["curve"] > 0 else "curve_left", 0.0, side))
        for d, x, kind, r, side in sorted(things, key=lambda t: -t[0]):
            if near_d < d < D:
                p = project(d, x)
                if p:
                    draw_scenery(s, kind, p[0], p[1], p[2], r, night, side)
        if night:
            s.blit(self.beam, (0, 0))

        if finish is not None and near_d < finish * 0.6 < D:
            p = project(finish * 0.6, 0)
            if p:
                cx, y, sc = p
                half = ROAD_HALF * sc
                n = 10
                for k in range(n):
                    for row in range(2):
                        col = (245, 245, 245) if (k + row) % 2 else (20, 20, 20)
                        x0 = cx - half + 2 * half * k / n
                        h = max(2, 0.5 * sc)
                        pygame.draw.rect(s, col, (x0, y - h * (row + 1), 2 * half / n + 1, h + 1))
        pulse = 0.5 + 0.5 * math.sin(self.game.now * 6)
        for ob in sorted(objects, key=lambda o: -(o["z"] - z)):
            dist = (ob["z"] - z) * 0.6   # drawn a little closer and bigger, so they're easy to see
            if ob["done"] or not near_d < dist < D:
                continue
            p = project(dist, ob["x"])
            if not p:
                continue
            x, y, sc = p
            sc = min(sc * 1.8, 90)
            if ob["type"] == "coin":
                r = max(2, int(0.35 * sc))
                cy = int(y - 0.7 * sc)
                pygame.draw.circle(s, (200, 150, 10), (int(x), cy), r)
                pygame.draw.circle(s, YELLOW, (int(x), cy), max(1, int(r * 0.75)))
                if r > 6:
                    pygame.draw.circle(s, (255, 250, 200), (int(x - r * 0.3), int(cy - r * 0.3)), max(1, r // 4))
            elif ob["type"] == "cone":
                h, w = 0.75 * sc, 0.28 * sc
                pygame.draw.polygon(s, ORANGE, [(x - w, y), (x + w, y), (x, y - h)])
                pygame.draw.polygon(s, (250, 250, 250), [(x - w * 0.55, y - h * 0.45), (x + w * 0.55, y - h * 0.45),
                                                         (x + w * 0.35, y - h * 0.62), (x - w * 0.35, y - h * 0.62)])
                pygame.draw.rect(s, (200, 90, 10), (x - w * 1.25, y - 0.06 * sc, w * 2.5, 0.08 * sc + 1))
            elif ob["type"] == "puppy":
                if ob["state"] != "waiting":
                    draw_puppy(s, x, y, min(sc * 2.4, 200), ob["dir"], self.game.now, ob["state"] != "sit", ob["colour"])
            else:
                r = 0.32 * sc * (0.9 + 0.2 * pulse)
                cy = y - 0.8 * sc
                pts_d = [(x, cy - r), (x + r, cy), (x, cy + r), (x - r, cy)]
                pygame.draw.polygon(s, CYAN, pts_d)
                pygame.draw.polygon(s, (255, 255, 255), pts_d, max(1, int(r / 6)))
        return pts

    def vehicle(self, s, vid, x, bottom, steer, braking, engine_on, electric, night, dt, inside=True):
        spr = self.sprite(vid, braking, night)
        if steer:
            spr = pygame.transform.rotate(spr, -steer * 3)
        r = spr.get_rect(midbottom=(x + steer * 8, bottom))
        s.blit(self.shadow, self.shadow.get_rect(center=(r.centerx, bottom - 4)))
        s.blit(spr, r)
        self.car_rect = r
        if engine_on and not electric:
            self.puff_t -= dt
            if self.puff_t <= 0:
                self.puff_t = 0.12
                for ex, ey in EXHAUST.get(vid, []):
                    self.puffs.append([r.left + ex, r.top + ey, 4.0, 1.0])
        alive = []
        for p in self.puffs:
            p[0] += random.uniform(-10, 10) * dt
            p[1] += 18 * dt
            p[2] += 14 * dt
            p[3] -= dt * 1.3
            if p[3] > 0:
                g = int(120 + 100 * (1 - p[3]))
                pygame.draw.circle(s, (g, g, g), (int(p[0]), int(p[1])), int(p[2]))
                alive.append(p)
        self.puffs = alive
        if not inside:
            px, py = r.left - 40, bottom
            pygame.draw.line(s, (40, 40, 60), (px - 8, py), (px - 4, py - 40), 7)
            pygame.draw.line(s, (40, 40, 60), (px + 8, py), (px + 4, py - 40), 7)
            pygame.draw.rect(s, (50, 120, 205), (px - 14, py - 88, 28, 52), border_radius=8)
            pygame.draw.circle(s, (232, 192, 152), (px, py - 102), 15)

    def effects(self, s, gs, vid):
        r = getattr(self, "car_rect", None)
        if not r:
            return
        now = self.game.now
        if gs["turbo"] > 0:
            for ex, ey in EXHAUST.get(vid, []) or [(140, 150)]:
                fx, fy = r.left + ex, r.top + ey
                ln = random.uniform(18, 34)
                pygame.draw.polygon(s, (255, 150, 30), [(fx - 8, fy), (fx + 8, fy), (fx, fy + ln)])
                pygame.draw.polygon(s, (255, 240, 120), [(fx - 4, fy), (fx + 4, fy), (fx, fy + ln * 0.6)])
            rnd = random.Random(int(now * 20))
            for _ in range(14):
                side = rnd.choice((-1, 1))
                a = rnd.uniform(-0.5, 0.9)
                r1, r2 = rnd.uniform(300, 380), rnd.uniform(440, 560)
                cx_, cy_ = VW / 2, HORIZON + 30
                pygame.draw.line(s, (255, 255, 255), (cx_ + side * math.cos(a) * r1, cy_ + math.sin(a) * r1 * 0.5),
                                 (cx_ + side * math.cos(a) * r2, cy_ + math.sin(a) * r2 * 0.5), 2)
        if gs["magnet"] > 0:
            k = 0.5 + 0.5 * math.sin(now * 8)
            ring = r.inflate(60 + 30 * k, 40 + 20 * k)
            pygame.draw.ellipse(s, YELLOW, ring, 3)
        if gs["shield"]:
            box = r.inflate(50, 36)
            key = box.size
            if key not in self.bubble:
                b = pygame.Surface(key, pygame.SRCALPHA)
                pygame.draw.ellipse(b, (90, 230, 255, 55), (0, 0, *key))
                pygame.draw.ellipse(b, (150, 245, 255, 200), (0, 0, *key), 4)
                self.bubble[key] = b
            s.blit(self.bubble[key], box.topleft)

    # --- the whole screen
    def draw(self, dt):
        g, s = self.game, self.surf
        st = g.state
        driving_states = ("ready", "countdown", "driving", "paused", "result")
        if st in driving_states:
            night = g.stage_i == len(STAGES) - 1
            gs = g.g
            finish = g.stage["len"] - g.car["z"]
            self.scene(s, g.car["z"], g.car["x"], g.curve_at, night, g.objects, finish, dt,
                       theme=STAGE_THEME[g.stage_i], segs=g.road)
            v = g.vehicle()
            self.vehicle(s, v["id"], VW // 2, VH - 92, getattr(g, "steer_vis", 0), getattr(g, "braking", False),
                         gs["engine_on"] and st != "paused", v["engine"]["kind"] == "electric", night, dt,
                         inside=gs["in_car"])
            self.effects(s, gs, v["id"])
            self.hud(s)
        else:
            self.menu_z += dt * 9
            m = g.menus[-1]
            v = g.vehicle()
            if m.title in ("Shop", "Garage") and getattr(g, "shown_vehicle", None) in VEHICLE and m.item.focus:
                v = VEHICLE[g.shown_vehicle]
            self.scene(s, self.menu_z, 0.0, lambda zz: 0.6 * math.sin(zz / 90), False, dt=dt, theme="forest")
            self.vehicle(s, v["id"], VW // 2, VH - 92, 0, False, False, True, False, dt)
            self.menu(s)

        # crash flash and floating words
        if self.flash > 0:
            self.shade.fill((255, 30, 30, int(160 * self.flash / 0.5)))
            s.blit(self.shade, (0, 0))
            self.flash -= dt
        self.pops = [p for p in self.pops[-3:] if p[2] - dt > 0]
        for n, p in enumerate(reversed(self.pops)):
            p[2] -= dt
            if st == "driving":
                y = VH // 2 - 60 - n * 60 - int((1.2 - p[2]) * 50)
                self.text(s, p[0], self.f_big, p[1], (VW // 2, y), center=True)
        if st in ("countdown",):
            n = 3 - g.cd_beeps
            self.text(s, str(n) if n > 0 else "GO!", self.f_huge, YELLOW, (VW // 2, VH // 2 - 40), center=True)
        elif st == "driving" and getattr(g, "cd_t", 0) and g.g["time"] < 0.8:
            self.text(s, "GO!", self.f_huge, YELLOW, (VW // 2, VH // 2 - 40), center=True)
        if st == "paused":
            self.text(s, "Paused", self.f_huge, (255, 255, 255), (VW // 2, VH // 2 - 40), center=True)

        self.speech_bar(s)
        self.present()

    def hud(self, s):
        g = self.game
        gs, car, st = g.g, g.car, g.stage
        top = pygame.Rect(0, 0, VW, 64)
        self.panel(s, top, 150)
        self.text(s, f"{round(car['speed'] * 3.6)}", self.f_big, (255, 255, 255), (16, 8))
        self.text(s, "km/h", self.f_small, (200, 200, 200), (100, 30))
        sp = g.vehicle()["engine"]
        gear = "E" if sp["kind"] == "electric" else str(gs["gear"] + 1)
        self.text(s, f"Gear {gear}", self.f_small, (200, 200, 200), (160, 30))
        self.text(s, g.title, self.f_med, YELLOW, (VW // 2, 18), center=True)
        frac = clamp(car["z"] / st["len"], 0, 1)
        bar = pygame.Rect(VW // 2 - 160, 40, 320, 12)
        pygame.draw.rect(s, (70, 70, 70), bar, border_radius=6)
        pygame.draw.rect(s, (90, 220, 110), (bar.x, bar.y, int(bar.w * frac), bar.h), border_radius=6)
        pygame.draw.rect(s, (255, 255, 255), bar, 1, border_radius=6)
        self.text(s, f"Cash {g.progress['cash']}", self.f_med, (120, 255, 140), (VW - 270, 6))
        info = f"Coins {gs['coins']}  Pups {gs['puppies']}"
        if st["cones"]:
            info += f"  Cones {gs['cones']}"
        if g.time_limit:
            info += f"  {max(0, round(g.time_limit - gs['time']))}s"
        self.text(s, info, self.f_small, (255, 255, 255), (VW - 270, 38))
        y = 74
        icons = [(POWERUPS[k][0], f" {math.ceil(gs[k])}s") for k in ("magnet", "turbo", "autopilot") if gs[k] > 0]
        if gs["shield"]:
            icons.append(("Shield", ""))
        for name, left in icons:
            self.text(s, f"{name}{left}", self.f_small, CYAN, (VW - 270, y))
            y += 28
        status = []
        if not gs["in_car"]:
            status.append("Outside: press E to get in")
        elif not gs["engine_on"]:
            status.append("Engine off: press I")
        elif g.state == "ready":
            status.append("Press Enter to race")
        y = 74
        for line in status:
            self.text(s, line, self.f_med, YELLOW, (16, y))
            y += 40
        if g.state == "result":
            box = pygame.Rect(120, 90, VW - 240, 300)
            self.panel(s, box, 200)
            title = "Stage complete!" if g.result_ok else "Stage not passed"
            self.text(s, title, self.f_big, (120, 255, 140) if g.result_ok else (255, 140, 120),
                      (VW // 2, box.y + 40), center=True)
            ly = box.y + 80
            for line in self.wrap(g.speech.last, self.f_small, box.w - 40)[:8]:
                self.text(s, line, self.f_small, (255, 255, 255), (box.x + 20, ly))
                ly += 28

    def menu(self, s):
        g = self.game
        m = g.menus[-1]
        self.text(s, APP, self.f_big, YELLOW, (VW // 2, 34), center=True)
        self.text(s, f"Cash {g.progress['cash']}", self.f_med, (120, 255, 140), (VW - 200, 20))
        box = pygame.Rect(150, 76, VW - 300, 340)
        self.panel(s, box, 185)
        self.text(s, m.title, self.f_med, (255, 255, 255), (box.centerx, box.y + 24), center=True)
        show = 8
        first = clamp(m.i - show // 2, 0, max(0, len(m.items) - show))
        y = box.y + 52
        for idx in range(first, min(len(m.items), first + show)):
            label = m.items[idx].text.split(". ")[0].rstrip(".")
            if self.f_med.size(label)[0] > box.w - 40:
                while self.f_med.size(label + "...")[0] > box.w - 40:
                    label = label[:-1]
                label += "..."
            r = pygame.Rect(box.x + 10, y - 2, box.w - 20, 34)
            if idx == m.i:
                pygame.draw.rect(s, YELLOW, r, border_radius=6)
                self.text(s, label, self.f_med, (0, 0, 0), (r.x + 10, y + 2), shadow=False)
            else:
                self.text(s, label, self.f_med, (235, 235, 235), (r.x + 10, y + 2))
            y += 36
        if len(m.items) > show:
            self.text(s, f"{m.i + 1} of {len(m.items)}", self.f_small, (200, 200, 200), (box.right - 110, box.bottom - 28))

    def speech_bar(self, s):
        msg = self.game.speech.last
        if not msg or self.game.state == "result":
            return
        lines = self.wrap(msg, self.f_small, VW - 40)[-3:]
        h = 14 + 28 * len(lines)
        box = pygame.Rect(0, VH - h, VW, h)
        self.panel(s, box, 190)
        y = box.y + 8
        for line in lines:
            self.text(s, line, self.f_small, (255, 255, 255), (20, y))
            y += 28

    def present(self):
        scr = self.game.screen
        w, h = scr.get_size()
        sx, sy = 0, 0
        if self.shake > 0:
            self.shake -= 1 / 60
            sx, sy = random.randint(-8, 8), random.randint(-8, 8)
        if (w, h) == (VW, VH):
            scr.fill((0, 0, 0))
            scr.blit(self.surf, (sx, sy))
        else:
            k = min(w / VW, h / VH)
            size = (max(1, int(VW * k)), max(1, int(VH * k)))
            img = pygame.transform.smoothscale(self.surf, size)
            scr.fill((0, 0, 0))
            scr.blit(img, ((w - size[0]) // 2 + sx, (h - size[1]) // 2 + sy))
        pygame.display.flip()


# ---------------------------------------------------------------- the game
class Game:
    def __init__(self):
        self.settings = load_settings()
        self.progress = load_progress()
        pygame.mixer.pre_init(SR, 32, 2, 512)
        pygame.init()
        for size in (32, -16):
            try:
                pygame.mixer.quit()
                pygame.mixer.init(SR, size, 2, 512)
                break
            except pygame.error as e:
                print("Sound format not available:", size, e, file=sys.stderr)
        self.screen = pygame.display.set_mode((960, 640), pygame.RESIZABLE)
        pygame.display.set_caption(APP)
        self.view = View(self)
        self.speech = Speech(self.settings["voice"], self.settings["rate"])
        self.audio = Audio(self.settings["volume"])
        self.audio.engine.configure(self.vehicle()["engine"])
        self.running = True
        self.state = "menu"
        self.quit_armed = 0.0
        self.now = 0.0
        self.preview = None
        self.stage_i = 0
        self.stage = STAGES[0]
        self.result_ok = False
        self.title = APP
        self.menus = [Menu("Main menu", self.main_items)]

    # --- helpers
    def say(self, text):
        self.speech.say(text)

    def vehicle(self, vid=None):
        return VEHICLE[vid or self.progress["vehicle"]]

    def levels(self, vid=None):
        vid = vid or self.progress["vehicle"]
        lv = self.progress["upgrades"].get(vid, {})
        return {k: int(lv.get(k, 0)) for k, _, _ in UPGRADES}

    def car_stats(self):
        v, lv = self.vehicle(), self.levels()
        return dict(top=v["top"] * (1 + 0.06 * lv["engine"]), accel=v["accel"] * (1 + 0.2 * lv["engine"]),
                    steer=v["steer"] * (1 + 0.1 * lv["steering"]), grip=v["grip"] * (1 + 0.12 * lv["tires"]),
                    tough=v["tough"] * (1 + 0.25 * lv["bumper"]))

    def save(self):
        _save(progress_path(), self.progress)

    def choice_label(self, key):
        for v, label in CHOICES[key]:
            if v == self.settings[key]:
                return label
        return ""

    # --- menu contents
    def main_items(self):
        s, p = self.settings["stage"], self.progress
        passed = " Passed." if s in p["passed"] else ""
        n_ach = len(p["achievements"])
        return [
            Item(f"Play stage {s + 1}, {STAGES[s]['name']}.{passed} Left and Right arrows pick the stage.",
                 enter=lambda: self.setup_stage(self.settings["stage"]), change=self.change_stage),
            Item(f"Difficulty: {self.choice_label('difficulty')}. Left and Right arrows change it.",
                 enter=lambda: self.change_setting("difficulty", 1),
                 change=lambda step: self.change_setting("difficulty", step)),
            Item(f"Garage. You are driving the {self.vehicle()['name']}.",
                 enter=lambda: self.open(Menu("Garage", self.garage_items))),
            Item(f"Shop. You have {p['cash']} cash.", enter=lambda: self.open(Menu("Shop", self.shop_items))),
            Item(f"Upgrades for the {self.vehicle()['name']}.",
                 enter=lambda: self.open(Menu("Upgrades", self.upgrade_items))),
            Item(f"Achievements, {n_ach} of {len(ACHIEVEMENTS)}.",
                 enter=lambda: self.open(Menu("Achievements", self.achievement_items))),
            Item("Settings", enter=lambda: self.open(Menu("Settings", self.settings_items))),
            Item("How to play", enter=lambda: self.open(Menu("How to play", self.help_items), quiet_title=True)),
            Item("Quit", enter=self.quit),
        ]

    def garage_items(self):
        items = []
        for vid in self.progress["owned"]:
            v = VEHICLE[vid]
            now = ", driving now" if vid == self.progress["vehicle"] else ""
            items.append(Item(f"{v['name']}{now}. {v['desc']}",
                              enter=lambda vid=vid: self.choose_vehicle(vid),
                              focus=lambda vid=vid: self.preview_engine(vid)))
        return items

    def shop_items(self):
        p = self.progress
        items = [Item(f"You have {p['cash']} cash. Use Up and Down to hear each vehicle, and Enter to buy.")]
        for v in VEHICLES:
            if v["id"] in p["owned"]:
                continue
            items.append(Item(f"{v['name']}, {v['price']} cash. {v['desc']}",
                              enter=lambda vid=v["id"]: self.buy_vehicle(vid),
                              focus=lambda vid=v["id"]: self.preview_engine(vid)))
        if len(items) == 1:
            items.append(Item("You own every vehicle!"))
        return items

    def upgrade_items(self):
        lv = self.levels()
        items = [Item(f"Upgrades for the {self.vehicle()['name']}. You have {self.progress['cash']} cash.")]
        for key, label, desc in UPGRADES:
            n = lv[key]
            cost = f" Next level costs {UPGRADE_COST[n]} cash." if n < MAX_LEVEL else " Fully upgraded."
            items.append(Item(f"{label}, level {n} of {MAX_LEVEL}. {desc}{cost}",
                              enter=lambda key=key: self.buy_upgrade(key)))
        return items

    def achievement_items(self):
        have = self.progress["achievements"]
        items = [Item(f"{len(have)} of {len(ACHIEVEMENTS)} achievements unlocked. Each one gives {ACHIEVEMENT_CASH} cash.")]
        for aid, name, desc in ACHIEVEMENTS:
            items.append(Item(f"{'Unlocked' if aid in have else 'Locked'}: {name}. {desc}"))
        return items

    def settings_items(self):
        items = []
        for key in ("voice", "rate", "edge", "guide", "speed", "engine_vol", "volume"):
            ch = (lambda step, key=key: self.change_setting(key, step))
            items.append(Item(f"{SETTING_NAMES[key]}: {self.choice_label(key)}", enter=lambda ch=ch: ch(1), change=ch))
            if key == "edge":
                items.append(Item("Try the edge sound", enter=self.preview_edge))
        items.append(Item("Back", enter=self.back))
        return items

    def help_items(self):
        return [Item(line) for line in HELP_LINES]

    # --- menu actions
    def open(self, menu, quiet_title=False):
        self.menus.append(menu)
        first = menu.item
        self.say(first.text if quiet_title else f"{menu.title}. {first.text}")
        if first.focus:
            first.focus()

    def back(self):
        if len(self.menus) > 1:
            self.menus.pop()
            m = self.menus[-1]
            m.refresh()
            self.say(f"{m.title}. {m.item.text}")

    def to_menu(self, intro):
        self.audio.silence()
        self.state = "menu"
        self.title = APP
        self.menus = self.menus[:1]
        m = self.menus[0]
        m.refresh()
        self.say(f"{intro} {m.item.text}")

    def say_item(self, m):
        self.say(f"{m.item.text.rstrip('.!')}. {m.i + 1} of {len(m.items)}.")
        if m.item.focus:
            m.item.focus()

    def change_stage(self, step):
        self.settings["stage"] = (self.settings["stage"] + step) % len(STAGES)
        _save(config_path(), self.settings)

    def change_setting(self, key, step):
        vals = [v for v, _ in CHOICES[key]]
        i = vals.index(self.settings[key]) if self.settings[key] in vals else 0
        self.settings[key] = vals[(i + step) % len(vals)]
        if key in ("rate", "voice"):
            self.speech.configure(self.settings["voice"], self.settings["rate"])
        if key == "volume":
            self.audio.master = self.settings["volume"]
            self.audio.tone(660, 0.2, 0.35, delay=0.1)
        _save(config_path(), self.settings)

    def choose_vehicle(self, vid):
        self.progress["vehicle"] = vid
        self.save()
        self.audio.engine.configure(self.vehicle()["engine"])
        self.audio.click()
        self.say(f"You are now driving the {self.vehicle()['name']}.")

    def buy_vehicle(self, vid):
        v, p = VEHICLE[vid], self.progress
        if p["cash"] < v["price"]:
            self.audio.denied()
            self.say(f"You need {v['price'] - p['cash']} more cash for the {v['name']}. "
                     "Finish stages and collect coins to earn more.")
            return
        p["cash"] -= v["price"]
        p["owned"].append(vid)
        p["vehicle"] = vid
        self.audio.engine.configure(v["engine"])
        self.audio.cash()
        news = self.check_achievements()
        self.save()
        self.say(f"You bought the {v['name']}! You are now driving it. You have {p['cash']} cash left. {news}")

    def buy_upgrade(self, key):
        p, vid = self.progress, self.progress["vehicle"]
        n = self.levels()[key]
        label = dict((k, l) for k, l, _ in UPGRADES)[key]
        if n >= MAX_LEVEL:
            self.say(f"{label} is already fully upgraded.")
            return
        cost = UPGRADE_COST[n]
        if p["cash"] < cost:
            self.audio.denied()
            self.say(f"You need {cost - p['cash']} more cash for the next {label} level.")
            return
        p["cash"] -= cost
        p["upgrades"].setdefault(vid, {})[key] = n + 1
        self.audio.cash()
        news = self.check_achievements()
        self.save()
        self.say(f"{label} upgraded to level {n + 1}! You have {p['cash']} cash left. {news}")

    def check_achievements(self, result=None):
        p = self.progress
        r = result or {}
        fin = r.get("ok", False)
        st = r.get("stage")
        tests = {
            "first_finish": fin,
            "clean": fin and r.get("off_time", 1) == 0 and r.get("crashes", 1) == 0,
            "coin_sweep": fin and st is not None and st["coins"] > 0 and r.get("coins") == st["coins"],
            "cone_dodger": fin and st is not None and st["cones"] > 0 and r.get("cones") == 0,
            "piggy_bank": p["total_coins"] >= 100,
            "power_up": p["powerups"] >= 1,
            "power_player": p["powerups"] >= 20,
            "new_wheels": len(p["owned"]) >= 2,
            "tuned_up": any(any(v.values()) for v in p["upgrades"].values()),
            "fully_loaded": any(all(v.get(k, 0) >= MAX_LEVEL for k, _, _ in UPGRADES) for v in p["upgrades"].values()),
            "collector": len(p["owned"]) >= len(VEHICLES),
            "night_owl": len(STAGES) - 1 in p["passed"],
            "champion": all(i in p["passed"] for i in range(len(STAGES))),
            "big_saver": p["cash"] >= 1000,
            "puppy_protector": p["puppies"] >= 10,
        }
        new = []
        for aid, name, _ in ACHIEVEMENTS:
            if tests.get(aid) and aid not in p["achievements"]:
                p["achievements"].append(aid)
                p["cash"] += ACHIEVEMENT_CASH
                new.append(name)
        # cash from achievements can unlock Big Saver too
        if not "big_saver" in p["achievements"] and p["cash"] >= 1000:
            p["achievements"].append("big_saver")
            p["cash"] += ACHIEVEMENT_CASH
            new.append("Big Saver")
        if not new:
            return ""
        self.audio.achievement(delay=0.9)
        names = ", ".join(new)
        word = "Achievement" if len(new) == 1 else "Achievements"
        return f"{word} unlocked: {names}! Plus {ACHIEVEMENT_CASH * len(new)} cash."

    def quit(self):
        self.running = False

    # --- previews in menus
    def preview_engine(self, vid):
        self.audio.engine.configure(VEHICLE[vid]["engine"])
        self.preview = dict(kind="engine", t=0.0, dur=2.6, spec=VEHICLE[vid]["engine"], vid=vid)
        self.shown_vehicle = vid

    def preview_edge(self):
        self.say("Left side, then right side.")
        self.preview = dict(kind="edge", t=-1.0, dur=3.4)

    def run_preview(self, dt):
        pv = self.preview
        if not pv:
            return
        pv["t"] += dt
        t = pv["t"]
        a = self.audio
        if t >= pv["dur"]:
            a.silence()
            a.engine.configure(self.vehicle()["engine"])
            self.preview = None
            return
        if pv["kind"] == "engine":
            sp = pv["spec"]
            shape = 0 if t < 0.4 else (min(1, (t - 0.4) / 1.0) if t < 1.6 else max(0, 1 - (t - 1.6) / 0.9))
            if sp["kind"] == "electric":
                a.engine.rpm.target = shape
            else:
                a.engine.rpm.target = sp["idle"] + shape * (sp["redline"] * 0.9 - sp["idle"])
            a.engine.throttle.target = 1.0 if 0.4 < t < 1.6 else 0.15
            a.engine.gain.target = 0.4 * self.settings["engine_vol"]
        elif t >= 0:
            pan = -0.85 if t < 1.6 else 0.85
            on = t < 1.5 or t > 1.8
            self.set_edge(0.8 if on else 0.0, pan, 22.0, False)

    def set_edge(self, close, pan, speed, off):
        a, edge = self.audio, self.settings["edge"]
        moving = min(1.0, speed / 4)
        a.rumble.rate = speed / 0.305
        a.rumble.gain.target = (0.3 + 0.5 * close) * moving if (edge == "rumble" and close > 0) else 0
        a.gravel.rate = 60 + speed * 30
        a.gravel.gain.target = close * 0.7 * moving if edge == "gravel" else 0
        a.edgetone.gain.target = close * 0.15 if edge == "tone" else 0
        a.edgetone.freq.target = 300 + close * 600
        for v in (a.rumble, a.gravel, a.edgetone, a.offroad):
            v.pan.target = pan
        if edge == "beeps" and close > 0 and self.now > getattr(self, "next_beep", 0):
            a.edge_beep(close, pan)
            self.next_beep = self.now + (0.45 - 0.37 * close)
        a.offroad.rate = 150 + speed * 40
        a.offroad.gain.target = 0.9 * max(moving, 0.3) if off else 0

    # --- stage setup
    def build_road(self, st):
        segs = []
        z = 120.0
        while st["curves"] > 0 and z < st["len"] - 80:
            z += random.uniform(80, 200)
            length = random.uniform(110, 240)
            if z + length > st["len"] - 40:
                break
            amount = random.uniform(0.35, 1) * st["curves"] * random.choice((-1, 1))
            segs.append(dict(start=z, len=length, curve=amount, told=False))
            z += length
        return segs

    def curve_at(self, z):
        for s in self.road:
            if s["start"] <= z < s["start"] + s["len"]:
                return s["curve"] * math.sin(math.pi * (z - s["start"]) / s["len"])
        return 0.0

    def build_objects(self, st):
        n_power = DIFFICULTY[self.settings["difficulty"]]["powerups"]
        types = ["coin"] * st["coins"] + ["cone"] * st["cones"] + ["power"] * n_power + \
            ["puppy"] * PUPPIES[STAGES.index(st)]
        random.shuffle(types)
        spacing = (st["len"] - 220) / max(1, len(types))
        return [dict(type=ty, z=160 + i * spacing + random.uniform(0, spacing * 0.4),
                     x=random.choice((-0.4, 0.0, 0.4)), done=False, next=0.0,
                     kind=random.choice(list(POWERUPS)), side=random.choice((-1, 1)), state="waiting",
                     dir=1, wait=0.0, colour=random.choice(PUPPY_COLOURS))
                for i, ty in enumerate(types)]

    def setup_stage(self, i):
        self.preview = None
        self.audio.silence()
        self.view.pops = []
        self.view.puffs = []
        self.stage_i = i
        self.stage = st = STAGES[i]
        self.diff = DIFFICULTY[self.settings["difficulty"]]
        self.cs = self.car_stats()
        v = self.vehicle()
        self.audio.engine.configure(v["engine"])
        self.car = dict(x=0.0, z=0.0, speed=0.0)
        self.road = self.build_road(st)
        self.objects = self.build_objects(st)
        self.time_limit = st["time"] * self.diff["time"] if st["time"] else 0
        self.g = dict(time=0.0, coins=0, cones=0, crashes=0, off_time=0.0, was_off=False, next_guide=0.0,
                      half=False, near=False, s30=False, s10=False, gear=0, shift_until=0.0,
                      powerups=0, puppies=0, scares=0, magnet=0.0, turbo=0.0, autopilot=0.0, shield=False,
                      in_car=False, engine_on=False, crank_until=0.0, eng_level=0.0, flare=0.0)
        self.title = f"Stage {i + 1}: {st['name']}"
        self.state = "ready"
        limit = f" You have {round(self.time_limit)} seconds." if self.time_limit else ""
        self.say(f"Stage {i + 1}, {st['name']}. {st['goal']}{limit} You are standing next to your {v['name']}. "
                 f"Press E to get in.")

    def start_countdown(self):
        self.state = "countdown"
        self.cd_t = 0.0
        self.cd_beeps = 0
        self.say("3, 2, 1, go!")

    # --- per frame
    def step(self, dt):
        self.now += dt
        if self.quit_armed > 0:
            self.quit_armed -= dt
        if self.state == "menu":
            self.run_preview(dt)
        if self.state in ("ready", "countdown"):
            self.tick_vehicle()
            self.engine_sound(dt, 0.0, 0.1)
        if self.state == "countdown":
            self.cd_t += dt
            if self.cd_beeps < 3 and self.cd_t > 0.6 + self.cd_beeps * 0.8:
                self.audio.count(False)
                self.cd_beeps += 1
            if self.cd_t > 3.0:
                self.audio.count(True)
                self.state = "driving"
        elif self.state == "driving":
            self.update(dt)

    def held(self):
        k = pygame.key.get_pressed()
        return dict(left=k[pygame.K_LEFT] or k[pygame.K_a], right=k[pygame.K_RIGHT] or k[pygame.K_d],
                    up=k[pygame.K_UP] or k[pygame.K_w], down=k[pygame.K_DOWN])

    def where(self):
        x = self.car["x"]
        if x < -1: return "off the road on the left"
        if x > 1: return "off the road on the right"
        if x < -0.45: return "near the left edge"
        if x > 0.45: return "near the right edge"
        if x < -0.15: return "a little left of the middle"
        if x > 0.15: return "a little right of the middle"
        return "in the middle of the road"

    def gearbox(self, speed, top):
        """Turn road speed into engine rpm, shifting up like a real car."""
        sp = self.vehicle()["engine"]
        if sp["kind"] == "electric":
            return speed / top
        n = sp["gears"]
        frac = clamp(speed / top, 0, 1.3)
        edges = [(i / n) ** 0.8 for i in range(n + 1)]
        gear = n - 1
        for i in range(n):
            if frac < edges[i + 1]:
                gear = i
                break
        lo, hi = edges[gear], edges[gear + 1]
        within = (frac - lo) / (hi - lo)
        start = sp["idle"] if gear == 0 else sp["redline"] * 0.55
        rpm = start + within * (sp["redline"] * 0.92 - start)
        if gear > self.g["gear"]:
            self.audio.shift()
            self.g["shift_until"] = self.now + 0.18
        self.g["gear"] = gear
        return clamp(rpm, sp["idle"], sp["redline"])

    def is_bike(self):
        return self.progress["vehicle"] == "motorcycle"

    def toggle_in_out(self):
        g, a, v = self.g, self.audio, self.vehicle()
        if g["in_car"]:
            if self.car["speed"] > 1:
                self.say("Stop first before you get off. Hold Down to brake, or press I to turn off the engine."
                         if self.is_bike() else
                         "Stop first before you get out. Hold Down to brake, or press I to turn off the engine.")
                return
            g["in_car"] = False
            if self.is_bike():
                a.kickstand()
                a.seat(0.3)
            else:
                a.seatbelt(buckle=False)
                a.door_open(0.3)
                a.door_close(1.0)
            running = " The engine is still running." if g["engine_on"] else ""
            back = " Press E to get back on." if self.is_bike() else " Press E to get back in."
            self.say(f"You got {'off' if self.is_bike() else 'out of'} the {v['name']}.{running}{back}")
            return
        g["in_car"] = True
        if self.is_bike():
            a.seat()
            a.kickstand(0.5)
        else:
            a.door_open()
            a.seat(0.4)
            a.door_close(0.9)
            a.seatbelt(1.3)
        if g["engine_on"]:
            nxt = " Press Enter to start the race." if self.state == "ready" else ""
            self.say(f"You are {'on' if self.is_bike() else 'in'} the {v['name']}. The engine is running.{nxt}")
        else:
            self.say(f"You are {'on' if self.is_bike() else 'in'} the {v['name']}. Press I to start the engine.")

    def toggle_engine(self):
        g, a, v = self.g, self.audio, self.vehicle()
        electric = v["engine"]["kind"] == "electric"
        if not g["in_car"]:
            self.say("Get in first. Press E.")
            return
        if g["crank_until"]:
            return
        if g["engine_on"]:
            g["engine_on"] = False
            a.key_turn()
            if electric:
                a.ev_off()
            self.say("Engine off." + (" Press I to start it again." if self.state != "ready" else ""))
            return
        a.key_turn()
        if electric:
            a.ev_on()
            g["crank_until"] = self.now + 0.4
        else:
            a.starter()
            g["crank_until"] = self.now + 0.9
        self.say("Starting.")

    def tick_vehicle(self):
        g = self.g
        if g["crank_until"] and self.now >= g["crank_until"]:
            g["crank_until"] = 0.0
            g["engine_on"] = True
            g["flare"] = 1.0
            if self.state == "ready":
                self.say("Engine running. Press Enter to start the race.")
            else:
                self.say("Engine running.")

    def engine_sound(self, dt, rpm, throttle):
        """Fade the engine in and out, with a little rev when it catches, like a real start."""
        g, a, sp = self.g, self.audio, self.vehicle()["engine"]
        target = 1.0 if g["engine_on"] else 0.0
        speed = 6 if target > g["eng_level"] else 2.5
        g["eng_level"] += (target - g["eng_level"]) * min(1, dt * speed)
        g["flare"] = max(0.0, g["flare"] - dt * 1.2)
        if sp["kind"] == "electric":
            a.engine.rpm.target = rpm
        elif g["engine_on"]:
            a.engine.rpm.target = max(rpm, sp["idle"]) * (1 + 0.5 * g["flare"])
        else:
            a.engine.rpm.target = sp["idle"] * (0.3 + 0.7 * g["eng_level"])
        a.engine.throttle.target = throttle if g["engine_on"] else 0.0
        level = g["eng_level"] if g["eng_level"] > 0.01 else 0.0
        a.engine.gain.target = 0.4 * self.settings["engine_vol"] * level

    def update(self, dt, keys=None):
        keys = keys if keys is not None else self.held()
        st, car, g, a, opt, cs, diff = self.stage, self.car, self.g, self.audio, self.settings, self.cs, self.diff
        now = self.now
        top = st["kmh"] / 3.6 * cs["top"] * diff["speed"]
        g["time"] += dt

        # power-up timers
        for kind in ("magnet", "turbo", "autopilot"):
            if g[kind] > 0:
                g[kind] -= dt
                if g[kind] <= 0:
                    a.power_end()
                    self.say(f"{POWERUPS[kind][0]} is over.")
        limit = top * (1.35 if g["turbo"] > 0 else 1.0)

        # speed and throttle
        self.tick_vehicle()
        accel = 5 * cs["accel"] * (2 if g["turbo"] > 0 else 1)
        can_go = g["in_car"] and g["engine_on"]
        if not can_go or (opt["speed"] == "auto" and keys["down"]):
            braking = keys["down"] and g["in_car"]
            car["speed"] = max(0.0, car["speed"] - (12 if braking else 1.5) * dt)
            throttle = 0.0
        elif opt["speed"] == "auto":
            throttle = 1.0 if car["speed"] < limit - 0.3 else 0.35
            car["speed"] = min(limit, car["speed"] + accel * dt) if car["speed"] < limit else max(limit, car["speed"] - 3 * dt)
        else:
            if keys["up"]:
                car["speed"] += accel * 1.2 * dt
                throttle = 1.0
            elif keys["down"]:
                car["speed"] -= 12 * dt
                throttle = 0.0
            else:
                car["speed"] -= 1 * dt
                throttle = 0.15
            car["speed"] = clamp(car["speed"], 0, max(limit, min(car["speed"], top * 1.35)))
            if car["speed"] > limit:
                car["speed"] = max(limit, car["speed"] - 3 * dt)
        ax = abs(car["x"])
        off = ax > 1
        if off:
            cap = top * min(0.8, 0.35 * cs["grip"] * math.sqrt(cs["tough"]))
            if car["speed"] > cap:
                car["speed"] = max(cap, car["speed"] - 15 * dt)

        # steering and curves
        sf = min(1.0, car["speed"] / top)
        steer = ((1 if keys["right"] else 0) - (1 if keys["left"] else 0)) if g["in_car"] else 0
        self.steer_vis = steer
        self.braking = bool(keys["down"] and g["in_car"])
        car["x"] += steer * dt * (0.35 + 0.65 * sf) * cs["steer"]
        push = self.curve_at(car["z"]) * sf * sf * 0.65 * dt * diff["curve"] / cs["grip"]
        if g["autopilot"] > 0:
            car["x"] -= car["x"] * min(1, 2.5 * dt)
        else:
            car["x"] -= push
        car["z"] += car["speed"] * dt

        if abs(car["x"]) > 1.45:
            self.crash()
            return

        if off:
            g["off_time"] += dt
        if off and not g["was_off"]:
            self.say("Off the road, left! Steer right." if car["x"] < 0 else "Off the road, right! Steer left.")
        if not off and g["was_off"]:
            self.say("Back on the road.")
        g["was_off"] = off

        # engine, tires and wind
        rpm = self.gearbox(car["speed"], top)
        if now < g["shift_until"]:
            throttle = 0.05
        self.engine_sound(dt, rpm, throttle)
        a.tires.gain.target = (0.04 + 0.14 * sf) * min(1, car["speed"] / 2)
        a.wind.gain.target = 0.12 * (car["speed"] / 30) ** 2
        a.turbo.gain.target = 0.12 if g["turbo"] > 0 else 0

        # edge of the road
        close = 1.0 if off else clamp((ax - 0.45) / 0.55, 0, 1)
        pan = math.copysign(0.85, car["x"]) if car["x"] else 0.0
        self.set_edge(close, pan, car["speed"], off)

        # guide ping from the middle of the road
        if opt["guide"] != "off" and now > g["next_guide"]:
            a.guide(0.18 if opt["guide"] == "loud" else 0.07, clamp(-car["x"], -1, 1))
            g["next_guide"] = now + 0.8

        # curve warnings
        for s in self.road:
            if not s["told"] and car["z"] > s["start"] - 60:
                s["told"] = True
                side = "left" if s["curve"] < 0 else "right"
                a.curve_tick(-0.8 if s["curve"] < 0 else 0.8)
                self.say(f"Sharp curve {side}." if abs(s["curve"]) > 0.6 else f"Curve {side}.")

        # coins, cones and power ups
        width = diff["width"]
        for ob in self.objects:
            if ob["done"]:
                continue
            dist = ob["z"] - car["z"]
            if ob["type"] == "puppy":
                self.update_puppy(ob, dist, dt, width)
                continue
            if dist < 0:
                ob["done"] = True
                reach = 1.2 if (ob["type"] == "coin" and g["magnet"] > 0) else width
                if abs(car["x"] - ob["x"]) < reach:
                    self.touch(ob)
                continue
            if dist < 90 and now > ob["next"]:
                vol = (1 - dist / 90) ** 1.5
                opan = clamp((ob["x"] - car["x"]) * 1.4, -1, 1)
                if ob["type"] == "coin":
                    a.coin_ahead(0.05 + vol * 0.35, opan)
                elif ob["type"] == "cone":
                    a.cone_ahead(0.05 + vol * 0.35, opan)
                else:
                    a.power_ahead(0.04 + vol * 0.25, opan)
                ob["next"] = now + 0.22 + 0.5 * dist / 90

        # distance and time
        left = st["len"] - car["z"]
        if not g["half"] and car["z"] > st["len"] / 2:
            g["half"] = True
            self.say("Halfway there.")
        if not g["near"] and left < 100:
            g["near"] = True
            self.say("100 meters to the finish.")
        if self.time_limit:
            remain = self.time_limit - g["time"]
            if not g["s30"] and remain < 30:
                g["s30"] = True
                self.say("30 seconds left.")
            if not g["s10"] and remain < 10:
                g["s10"] = True
                self.say("10 seconds left!")
            if remain <= 0:
                self.end_stage(False, "Time is up.")
                return
        if car["z"] >= st["len"]:
            self.end_stage(True)

    def update_puppy(self, ob, dist, dt, width):
        """A puppy runs into the street, sits barking in a lane, then trots off."""
        car, a, now = self.car, self.audio, self.now
        pan = clamp((ob["x"] - car["x"]) * 1.4, -1, 1)
        far = (1 - clamp(dist, 0, 130) / 130) ** 1.3
        if ob["state"] == "waiting":
            if dist > 110:
                return
            ob["state"] = "in"
            ob["lane"] = ob["x"]
            ob["x"] = ob["side"] * 1.7
            ob["dir"] = -ob["side"]
            pan = clamp((ob["x"] - car["x"]) * 1.4, -1, 1)
            a.puppy_bark(0.1 + 0.3 * far, pan)
            ob["next"] = now + 0.6
            self.say(f"Puppy running into the street from the {'left' if ob['side'] < 0 else 'right'}!")
            return
        if ob["state"] in ("in", "leave"):
            goal = ob["lane"] if ob["state"] == "in" else -ob["side"] * 2.0
            step = (1.4 if ob["state"] == "in" else 1.8) * dt
            ob["x"] += clamp(goal - ob["x"], -step, step)
            if now > ob.get("paw", 0) and dist > -5:
                a.paws(0.04 + 0.08 * far, pan)
                ob["paw"] = now + 0.11
            if ob["state"] == "in" and abs(goal - ob["x"]) < 1e-3:
                ob["state"] = "sit"
            if ob["state"] == "leave" and abs(ob["x"]) >= 1.95:
                ob["done"] = True
                return
        if ob["state"] in ("in", "sit") and 0 < dist < 130 and now > ob["next"]:
            a.puppy_bark(0.06 + 0.32 * far, pan)
            ob["next"] = now + random.uniform(0.45, 0.6) + 0.5 * dist / 130
        if ob["state"] == "leave" or ob.get("resolved"):
            return
        # waiting patiently: the puppy finishes crossing
        if 0 < dist < 70 and car["speed"] < 1:
            ob["wait"] += dt
            if ob["wait"] > 1.2:
                self.puppy_safe(ob, "The puppy crossed safely. Thanks for waiting!")
            return
        if dist < 0:
            in_road = abs(ob["x"]) < 1.1
            if in_road and abs(car["x"] - ob["x"]) < width:
                if car["speed"] < 4.2:
                    self.puppy_safe(ob, "You slowed down and the puppy stepped aside. Good driving!")
                else:
                    ob["resolved"] = True
                    ob["state"] = "leave"
                    self.g["scares"] += 1
                    a.yelp(pan)
                    car["speed"] *= 0.4
                    self.view.pop("Whoa!", ORANGE)
                    self.say("Whoa! The puppy jumped out of the way just in time. Slow down for puppies.")
            else:
                self.puppy_safe(ob, "Puppy safe!")

    def puppy_safe(self, ob, msg):
        ob["resolved"] = True
        ob["state"] = "leave"
        self.g["puppies"] += 1
        self.audio.happy_puppy(clamp((ob["x"] - self.car["x"]) * 1.4, -1, 1))
        self.view.pop("Puppy safe!", (255, 150, 200))
        self.say(f"{msg} Plus {PUPPY_CASH} cash.")

    def touch(self, ob):
        g, a, car = self.g, self.audio, self.car
        pan = clamp(ob["x"] - car["x"], -1, 1)
        if ob["type"] == "coin":
            g["coins"] += 1
            a.coin_get()
            self.view.pop(f"+{COIN_CASH}", YELLOW)
            self.say(f"Coin! {g['coins']}.")
        elif ob["type"] == "cone":
            if g["shield"]:
                g["shield"] = False
                a.shield_used(pan)
                self.view.pop("Shield!", CYAN)
                self.say("Your shield bounced the cone away!")
                return
            g["cones"] += 1
            a.cone_hit(pan)
            self.view.pop("Bump!", ORANGE)
            car["speed"] *= 1 - 0.5 / self.cs["tough"]
            self.say(f"Hit a cone! {g['cones']}.")
        else:
            kind = ob["kind"]
            name, desc, secs = POWERUPS[kind]
            g["powerups"] += 1
            if kind == "shield":
                g["shield"] = True
            else:
                g[kind] = secs
            a.power_get(kind)
            self.view.pop(name + "!", CYAN)
            self.say(f"{name}! {desc}")

    def crash(self):
        g = self.g
        if g["shield"]:
            g["shield"] = False
            self.audio.shield_used(0)
            self.car["x"] = math.copysign(0.9, self.car["x"])
            self.car["speed"] *= 0.5
            g["was_off"] = False
            self.say("Your shield saved you from a crash! Back on the road.")
            return
        self.audio.crash()
        self.view.crash()
        g["crashes"] += 1
        self.car["x"] = 0.0
        self.car["speed"] = 0.0
        g["was_off"] = False
        g["gear"] = 0
        limit = self.diff["crashes"]
        if g["crashes"] >= limit:
            self.end_stage(False, f"You crashed {limit} times.")
            return
        left = limit - g["crashes"]
        self.say(f"Crash! You went into the ditch. Back in the middle of the road. "
                 f"{left} {'crash' if left == 1 else 'crashes'} left.")

    def end_stage(self, finished, reason=""):
        self.state = "result"
        self.audio.silence()
        st, g, p = self.stage, self.g, self.progress
        problems = []
        if finished:
            if g["coins"] < st["need"]:
                problems.append(f"You needed {st['need']} coins but got {g['coins']}.")
            if g["cones"] > st["max_cones"]:
                problems.append(f"You hit {g['cones']} cones, the limit was {st['max_cones']}.")
        self.result_ok = ok = finished and not problems

        # cash: coins always count, prizes only for passing
        coin_cash = g["coins"] * COIN_CASH
        prize = bonus = 0
        first = ok and self.stage_i not in p["passed"]
        if ok:
            prize = round(st["prize"] * (2 if first else 1) * self.diff["cash"])
            if g["off_time"] == 0 and g["crashes"] == 0:
                bonus = CLEAN_BONUS
            if first:
                p["passed"].append(self.stage_i)
            if self.stage_i < len(STAGES) - 1 and self.settings["stage"] <= self.stage_i:
                self.settings["stage"] = self.stage_i + 1
                _save(config_path(), self.settings)
        puppy_cash = g["puppies"] * PUPPY_CASH
        earned = coin_cash + prize + bonus + puppy_cash
        p["cash"] += earned
        p["total_coins"] += g["coins"]
        p["powerups"] += g["powerups"]
        p["puppies"] += g["puppies"]
        news = self.check_achievements(dict(ok=ok, stage=st, coins=g["coins"], cones=g["cones"],
                                            crashes=g["crashes"], off_time=g["off_time"]))
        self.save()

        parts = []
        if prize:
            parts.append(f"{prize} for {'passing for the first time' if first else 'passing'}")
        if puppy_cash:
            parts.append(f"{puppy_cash} for puppies")
        if coin_cash:
            parts.append(f"{coin_cash} for coins")
        if bonus:
            parts.append(f"{bonus} for clean driving")
        money = f"You earned {earned} cash" + (f": {', '.join(parts)}." if parts else ".") + f" You have {p['cash']} cash."
        stats = (f"Time {round(g['time'])} seconds. Coins {g['coins']}. Cones hit {g['cones']}. Crashes {g['crashes']}.")
        if ok:
            self.audio.finish()
            last = self.stage_i == len(STAGES) - 1
            more = ("Press R to play again, or Escape for the menu, where you can visit the shop." if last else
                    "Press Enter for the next stage, R to play this one again, or Escape for the menu and the shop.")
            msg = ["Stage complete!", stats, money, news, more]
        else:
            self.audio.fail()
            msg = ["Stage not passed.", reason, *problems, stats, money, news,
                   "Press Enter or R to try again, or Escape for the menu."]
        self.say(" ".join(m for m in msg if m))

    def status(self):
        st, g, car = self.stage, self.g, self.car
        s = (f"Speed {round(car['speed'] * 3.6)}. {max(0, round(st['len'] - car['z']))} meters to go. "
             f"You are {self.where()}.")
        if st["coins"]:
            s += f" Coins {g['coins']}" + (f" of {st['need']} needed." if st["need"] else ".")
        if st["cones"]:
            s += f" Cones hit {g['cones']} of {st['max_cones']} allowed."
        if g["puppies"]:
            s += f" Puppies safe {g['puppies']}."
        if self.time_limit:
            s += f" {max(0, round(self.time_limit - g['time']))} seconds left."
        if not g["in_car"]:
            s += " You are outside your vehicle. Press E to get in."
        elif not g["engine_on"]:
            s += " The engine is off. Press I to start it."
        active = [POWERUPS[k][0] for k in ("magnet", "turbo", "autopilot") if g[k] > 0]
        if g["shield"]:
            active.append("Shield")
        if active:
            s += " Power ups on: " + ", ".join(active) + "."
        self.say(s)

    def pause(self, on):
        if on and self.state == "driving":
            self.state = "paused"
            self.audio.silence()
            self.say("Paused. Press P to keep driving.")
        elif not on and self.state == "paused":
            self.state = "driving"
            self.say("Go!")

    # --- keys
    def key(self, k):
        if k in (pygame.K_LCTRL, pygame.K_RCTRL):
            self.speech.stop()
            return
        if k == pygame.K_TAB:
            self.speech.say(self.speech.last)
            return
        if self.state == "menu":
            self.menu_key(k)
            return
        s = self.state
        if k == pygame.K_ESCAPE:
            self.to_menu("Main menu.")
            return
        if k == pygame.K_h:
            self.say(DRIVE_HELP)
            return
        if k == pygame.K_o:
            self.say(self.stage["goal"])
            return
        if s in ("ready", "countdown", "driving") and k == pygame.K_e:
            self.toggle_in_out()
        elif s in ("ready", "countdown", "driving") and k == pygame.K_i:
            self.toggle_engine()
        elif s == "ready" and k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if not self.g["in_car"]:
                self.say(f"Get in your {self.vehicle()['name']} first. Press E.")
            elif not self.g["engine_on"]:
                self.say("Start the engine first. Press I.")
            else:
                self.start_countdown()
        elif s == "result":
            if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                nxt = self.stage_i + 1 if self.result_ok and self.stage_i < len(STAGES) - 1 else self.stage_i
                self.setup_stage(nxt)
            elif k == pygame.K_r:
                self.setup_stage(self.stage_i)
        elif s in ("driving", "paused"):
            if k == pygame.K_s:
                self.status()
            elif k in (pygame.K_p, pygame.K_SPACE):
                self.pause(s == "driving")

    def menu_key(self, k):
        m = self.menus[-1]
        n = len(m.items)
        if k in (pygame.K_DOWN, pygame.K_UP, pygame.K_HOME, pygame.K_END):
            m.i = {pygame.K_DOWN: (m.i + 1) % n, pygame.K_UP: (m.i - 1) % n,
                   pygame.K_HOME: 0, pygame.K_END: n - 1}[k]
            self.audio.click()
            self.say_item(m)
        elif k in (pygame.K_LEFT, pygame.K_RIGHT):
            if m.item.change:
                m.item.change(1 if k == pygame.K_RIGHT else -1)
                m.refresh()
                self.say(m.item.text)
            else:
                self.say_item(m)
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if m.item.enter:
                m.item.enter()
                if self.state == "menu" and self.menus and self.menus[-1] is m:
                    before = m.item.text
                    m.refresh()
                    if m.item.change and m.item.text != before:
                        self.say(m.item.text)
            else:
                self.say_item(m)
        elif k == pygame.K_ESCAPE:
            if len(self.menus) > 1:
                self.back()
            elif self.quit_armed > 0:
                self.quit()
            else:
                self.quit_armed = 3.0
                self.say("Press Escape again to quit.")

    # --- screen, for anyone watching
    def draw(self, dt=1 / 60):
        self.view.draw(dt)

    # --- main loop
    def run(self):
        clock = pygame.time.Clock()
        p = self.progress
        self.say(f"{APP}. A driving game you play with your ears. You have {p['cash']} cash. "
                 f"Use Up and Down arrows to move, Left and Right to change, and Enter to choose. "
                 f"{self.menus[0].item.text}")
        while self.running:
            dt = min(0.05, clock.tick(60) / 1000)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.quit()
                elif ev.type == pygame.KEYDOWN:
                    self.key(ev.key)
                elif ev.type == pygame.WINDOWFOCUSLOST:
                    self.pause(True)
            self.step(dt)
            self.audio.pump()
            self.draw(dt)
        self.audio.silence()
        self.speech.close()
        pygame.quit()


def main():
    if "--version" in sys.argv:
        print(APP, VERSION)
        return
    Game().run()


if __name__ == "__main__":
    main()
