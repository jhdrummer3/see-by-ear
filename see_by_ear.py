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
import threading
from collections import deque

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

APP = "See by Ear"
VERSION = "3.20.0"
SR = 48000
CHUNK = 2048
TWO_PI = 2 * math.pi

# ---------------------------------------------------------------- game data
# bombs tick on the road; targets hum and can be shot with F. Stages without
# those keys have none. "night" stages are dark, "theme" picks the scenery.
STAGES = [
    dict(name="First drive", len=600, kmh=50, curves=0, coins=4, cones=0, need=0, max_cones=99, time=0, prize=40,
         theme="meadow",
         goal="A straight road. Stay between the edges and reach the finish. Grab coins if you can."),
    dict(name="Country curves", len=1200, kmh=70, curves=0.5, coins=5, cones=0, need=0, max_cones=99, time=0, prize=60,
         theme="forest",
         goal="The road bends left and right. A curve pushes you to the outside, so steer into the curve. Reach the finish."),
    dict(name="Coin hunt", len=1500, kmh=70, curves=0.5, coins=10, cones=0, need=5, max_cones=99, time=0, prize=80,
         theme="farm",
         goal="Coins chime ahead of you. Steer toward the chime to grab them. Collect at least 5 coins."),
    dict(name="Cone alley", len=1600, kmh=80, curves=0.6, coins=8, cones=10, need=3, max_cones=2, time=0, prize=100,
         theme="works",
         goal="Traffic cones make a hollow knock. Steer away from them. Collect 3 coins and hit no more than 2 cones."),
    dict(name="Night run", len=2200, kmh=110, curves=0.9, coins=12, cones=14, need=5, max_cones=3, time=95, prize=150,
         theme="city", night=True,
         goal="Fast and twisty. Reach the finish before time runs out, collect 5 coins, and hit no more than 3 cones."),
    dict(name="Desert highway", len=2000, kmh=100, curves=0.5, coins=10, cones=0, bombs=6, need=4, max_cones=99,
         time=0, prize=170, theme="desert",
         goal="Bombs tick on the road, faster as you get close. Steer away from the ticking, or press F to shoot "
              "a bomb for cash. Collect 4 coins."),
    dict(name="Target practice", len=1800, kmh=80, curves=0.4, coins=6, cones=0, targets=10, need_targets=5, need=0,
         max_cones=99, time=0, prize=180, theme="farm",
         goal="Targets hum ahead of you. Steer until the hum is straight ahead, then press F to shoot. "
              "Hit at least 5 targets."),
    dict(name="Mountain pass", len=2400, kmh=95, curves=1.1, coins=12, cones=8, need=6, max_cones=3, time=0, prize=200,
         theme="mountain",
         goal="Sharp curves up and over the mountain. Collect 6 coins and hit no more than 3 cones."),
    dict(name="Bomb alley", len=2400, kmh=105, curves=0.8, coins=10, cones=8, bombs=10, targets=4, need=4, max_cones=3,
         time=0, prize=230, theme="works",
         goal="Bombs, cones and targets. Shoot or dodge the bombs, collect 4 coins and hit no more than 3 cones."),
    dict(name="Grand finale", len=3000, kmh=120, curves=1.0, coins=15, cones=12, bombs=10, targets=8, need_targets=3,
         need=6, max_cones=4, time=125, prize=300, theme="city", night=True,
         goal="Everything at once, at night, against the clock. Collect 6 coins, hit 3 targets, and hit no more "
              "than 4 cones before time runs out."),
    dict(name="Straightaway", len=3000, kmh=160, curves=0, coins=16, cones=0, need=10, max_cones=99, time=0, prize=200,
         theme="desert",
         goal="A long, straight road with no curves, cones or bombs. Go as fast as your vehicle can, and collect at "
              "least 10 coins."),
]
STRAIGHT = 10     # the Straightaway's place in STAGES

# ---------------------------------------------------------------- the 1000 levels
# Levels are made from their number, the same way every time and on every device:
# longer, faster and twistier as you go, with cones from level 6, bombs from 30 and
# targets from 40. Every 25th level is a straight sprint, every 50th a boss level.
# The phone version uses the same recipe, so level 123 is the same everywhere.
LEVELS = 1000
LEVEL_THEMES = ["meadow", "forest", "farm", "works", "city", "desert", "mountain"]
THEME_NAMES = {"meadow": "Meadow", "forest": "Forest", "farm": "Farmland", "works": "Road works", "city": "City",
               "desert": "Desert", "mountain": "Mountains"}


def level_hash(n, k):
    """A number from 0 to 1 that is always the same for a level and a question k."""
    x = (n * 7919 + k * 104729 + 12345) & 0xFFFFFFFF
    x ^= x >> 16
    x = (x * 0x45D9F3B) & 0xFFFFFFFF
    x ^= x >> 16
    x = (x * 0x45D9F3B) & 0xFFFFFFFF
    x ^= x >> 16
    return x / 4294967296.0


def level_stage(n):
    t = (n - 1) / (LEVELS - 1)
    ease = t * (2 - t)
    theme = "meadow" if n <= 3 else LEVEL_THEMES[int(level_hash(n, 1) * len(LEVEL_THEMES))]
    night = n > 10 and level_hash(n, 2) < 0.1 + 0.25 * t
    boss = n % 50 == 0
    straight = n % 25 == 0 and not boss
    length = int((600 + 2400 * ease + 400 * level_hash(n, 3)) / 50) * 50
    kmh = int(50 + 110 * t + 15 * level_hash(n, 4))
    curves = 0.0 if straight else min(1.3, 0.1 + 1.1 * ease + 0.2 * level_hash(n, 5))
    coins = 4 + length // 150
    cones = 0 if (n <= 5 or straight) else int(length / 200 * (0.2 + 0.8 * ease) * (0.5 + level_hash(n, 6)))
    bombs = 0
    if n >= 30 and not straight and (boss or level_hash(n, 7) < 0.35 + 0.4 * t):
        bombs = int(length / 300 * (0.3 + 0.7 * t))
    targets = 0
    if n >= 40 and not straight and (boss or level_hash(n, 8) < 0.4):
        targets = int(length / 300 * 0.5)
    puppies = 0 if straight else int(level_hash(n, 9) * 3)
    kind = "boss" if boss else ("straight" if straight else ["finish", "coins", "cones", "time", "targets"][n % 5])
    if (kind == "targets" and targets == 0) or (kind == "cones" and cones == 0):
        kind = "coins"
    need = coins // 2 if kind in ("coins", "boss", "straight") else 0
    max_cones = max(1, cones // 4) if kind in ("cones", "boss") else 99
    secs = int(length / (kmh / 3.6) * 1.35) + 10 if kind in ("time", "boss") else 0
    need_targets = max(1, targets // 2) if kind in ("targets", "boss") and targets else 0
    goal = []
    if boss:
        goal.append("Boss level! Everything at once.")
    elif straight:
        goal.append("A straight sprint with no curves, cones or bombs. Go fast.")
    goal.append("Reach the finish.")
    if need:
        goal.append(f"Collect {need} coins.")
    if max_cones < 99:
        goal.append(f"Hit no more than {max_cones} {'cone' if max_cones == 1 else 'cones'}.")
    if secs:
        goal.append("Beat the clock.")
    if need_targets:
        goal.append(f"Hit {need_targets} {'target' if need_targets == 1 else 'targets'}.")
    if bombs:
        goal.append("Bombs tick on this road.")
    name = "Boss level" if boss else ("Straight sprint" if straight else THEME_NAMES[theme])
    return dict(name=f"Level {n}: {name}" + (" at night" if night else ""), len=length, kmh=kmh, curves=curves,
                coins=coins, cones=cones, need=need, max_cones=max_cones, time=secs,
                prize=(40 + 2 * n) * (3 if boss else 1), theme=theme, night=night, bombs=bombs, targets=targets,
                need_targets=need_targets, puppies=puppies, goal=" ".join(goal))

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
         engine=dict(kind="piston", cyl=4, uneven=0.08, idle=850, redline=6500, gears=5, res=170),
         top=1.0, accel=1.0, steer=1.0, grip=1.0, tough=1.0),
    dict(id="pickup", name="Pickup Truck", price=250,
         desc="A big V8 that burbles and rumbles. Tough, so cones and gravel slow it down less.",
         engine=dict(kind="piston", cyl=8, uneven=0.45, idle=650, redline=5500, gears=4, res=110),
         top=1.0, accel=0.9, steer=0.95, grip=1.1, tough=1.6),
    dict(id="electric", name="Electric Car", price=400,
         desc="A quiet electric motor whine and very quick speed up. Steers smoothly.",
         engine=dict(kind="electric"),
         top=1.05, accel=2.0, steer=1.15, grip=1.1, tough=1.0),
    dict(id="sports", name="Sports Car", price=700,
         desc="A high revving 6 cylinder with 6 gears. Fast, with sharp steering.",
         engine=dict(kind="piston", cyl=6, uneven=0.12, idle=950, redline=8000, gears=6, res=270),
         top=1.15, accel=1.4, steer=1.2, grip=1.2, tough=1.0),
    dict(id="motorcycle", name="Motorcycle", price=900,
         desc="A V twin motorcycle that goes potato potato. The best steering of all.",
         engine=dict(kind="piston", cyl=2, uneven=1.0, idle=1000, redline=9000, gears=5, res=140),
         top=1.15, accel=1.6, steer=1.4, grip=1.0, tough=0.8),
    dict(id="racecar", name="Race Car", price=1500,
         desc="A screaming race engine that revs to 12000. Very fast, with super grip.",
         engine=dict(kind="piston", cyl=8, uneven=0.04, idle=1500, redline=12000, gears=6, res=420),
         top=1.3, accel=1.8, steer=1.3, grip=1.4, tough=1.0),
    dict(id="muscle", name="Muscle Car", price=1100,
         desc="A loud V8 with a lumpy idle that shakes the windows. Big power, heavy steering.",
         engine=dict(kind="piston", cyl=8, uneven=0.7, idle=700, redline=6500, gears=4, res=95),
         top=1.2, accel=1.5, steer=1.0, grip=1.0, tough=1.2),
    dict(id="rally", name="Rally Car", price=1300,
         desc="A tough turbo 4 cylinder rally car. Amazing grip in curves and off the road.",
         engine=dict(kind="piston", cyl=4, uneven=0.12, idle=1000, redline=8500, gears=6, res=230),
         top=1.15, accel=1.6, steer=1.35, grip=1.6, tough=1.3),
    dict(id="monster", name="Monster Truck", price=1800,
         desc="Giant tires and a huge supercharged V8. Cones and gravel barely slow it down.",
         engine=dict(kind="piston", cyl=8, uneven=0.5, idle=600, redline=5000, gears=3, res=80),
         top=1.05, accel=1.1, steer=0.9, grip=1.3, tough=3.0),
    dict(id="supercar", name="Supercar", price=3000,
         desc="A smooth V12 that howls all the way to 9500.",
         engine=dict(kind="piston", cyl=12, uneven=0.03, idle=1000, redline=9500, gears=7, res=330),
         top=1.45, accel=2.1, steer=1.35, grip=1.5, tough=1.0),
    dict(id="roadster", name="Classic Roadster", price=800,
         desc="An old open top 4 cylinder with a happy, raspy little engine. Light and nimble.",
         engine=dict(kind="piston", cyl=4, uneven=0.2, idle=800, redline=6000, gears=4, res=150),
         top=1.05, accel=1.1, steer=1.25, grip=1.05, tough=0.9),
    dict(id="buggy", name="Off-road Buggy", price=1200,
         desc="A rattly 4 cylinder buggy with long legs. Gravel and cones hardly slow it down.",
         engine=dict(kind="piston", cyl=4, uneven=0.3, idle=900, redline=7000, gears=5, res=190),
         top=1.05, accel=1.4, steer=1.2, grip=1.3, tough=2.0),
    dict(id="drift", name="Drift Coupe", price=1600,
         desc="A turbo 6 cylinder coupe made to slide. The sharpest steering of any car.",
         engine=dict(kind="piston", cyl=6, uneven=0.15, idle=900, redline=8500, gears=6, res=250),
         top=1.2, accel=1.5, steer=1.45, grip=1.1, tough=1.0),
    dict(id="hyper_ev", name="Electric Hypercar", price=5000,
         desc="Four electric motors. Silent, and it leaps forward faster than anything else.",
         engine=dict(kind="electric"),
         top=1.5, accel=3.0, steer=1.4, grip=1.6, tough=1.0),
    dict(id="hypercar", name="Hypercar", price=8000,
         desc="A V10 that shrieks to 10500. The fastest vehicle in the game.",
         engine=dict(kind="piston", cyl=10, uneven=0.05, idle=1100, redline=10500, gears=7, res=380),
         top=1.6, accel=2.4, steer=1.4, grip=1.7, tough=1.1),
]
# New vehicles are drawn with the shape of an older one, in their own colour.
BASE = {"roadster": "hatch", "buggy": "rally", "drift": "sports", "hyper_ev": "electric", "hypercar": "supercar"}

# Mods: parts you buy once for a vehicle, then put on or take off for free.
# The numbers add to the vehicle's own: top speed, speed up, steering, toughness.
MODS = [
    dict(id="big_engine", name="Bigger engine", price=600, engine=True, top=0.08, accel=0.2,
         desc="8 percent more top speed and 20 percent quicker speed up. A deeper, louder engine."),
    dict(id="turbo", name="Turbocharger", price=900, engine=True, group="boost", top=0.06, accel=0.3,
         desc="6 percent more top speed and 30 percent quicker speed up. It whistles as it spools up, "
              "and goes pssh when you shift."),
    dict(id="supercharger", name="Supercharger", price=1000, engine=True, group="boost", top=0.05, accel=0.35,
         desc="5 percent more top speed and 35 percent quicker speed up. A whine that rises with the engine. "
              "You can have a turbocharger or a supercharger, not both."),
    dict(id="exhaust", name="Sport exhaust", price=350, engine=True, top=0.03,
         desc="3 percent more top speed. A louder, rougher exhaust that pops and crackles when you shift."),
    dict(id="gearbox", name="Racing gearbox", price=500, accel=0.1,
         desc="Faster gear changes and 10 percent quicker speed up."),
    dict(id="lightweight", name="Lightweight body", price=700, accel=0.15, steer=0.1, tough=-0.15,
         desc="15 percent quicker speed up and 10 percent sharper steering, but cones slow you down more."),
    dict(id="brakes", name="Racing brakes", price=300,
         desc="Stops much faster when you brake."),
    dict(id="suspension", name="Off-road suspension", price=450,
         desc="Keeps much more speed off the road and on gravel."),
    dict(id="armor", name="Armor plating", price=800,
         desc="The first bomb in each race only slows you down instead of crashing you."),
]
MOD = {m["id"]: m for m in MODS}

# Career: chapters of events. kind: race (against rivals), coins, clean, shoot or time.
# A race needs you to finish in "place" or better; skill is how fast the rivals are.
CAREER = [
    dict(name="Rookie", bonus=500, events=[
        dict(name="First rivals", stage=0, kind="race", place=3, rivals=3, skill=0.82, cash=150),
        dict(name="Coin dash", stage=2, kind="coins", target=6, cash=120),
        dict(name="Clean lap", stage=1, kind="clean", cash=150),
        dict(name="Country showdown", stage=1, kind="race", place=1, rivals=3, skill=0.88, cash=250)]),
    dict(name="Street", bonus=1000, events=[
        dict(name="Cone weaver", stage=3, kind="race", place=2, rivals=3, skill=0.92, cash=300),
        dict(name="Bomb squad", stage=5, kind="shoot", target=4, cash=300),
        dict(name="Against the clock", stage=2, kind="time", target=1, cash=300),
        dict(name="Night street race", stage=4, kind="race", place=1, rivals=3, skill=0.96, cash=450)]),
    dict(name="Pro", bonus=2000, events=[
        dict(name="Desert duel", stage=5, kind="race", place=1, rivals=3, skill=1.0, cash=550),
        dict(name="Marksman", stage=6, kind="shoot", target=8, cash=500),
        dict(name="Mountain clean run", stage=7, kind="clean", cash=550),
        dict(name="Bomb alley brawl", stage=8, kind="race", place=1, rivals=3, skill=1.03, cash=700)]),
    dict(name="Legend", bonus=5000, events=[
        dict(name="Golden mountain", stage=7, kind="time", target=0, cash=800),
        dict(name="King of the mountain", stage=7, kind="race", place=1, rivals=3, skill=1.06, cash=900),
        dict(name="Demolition expert", stage=8, kind="shoot", target=10, cash=800),
        dict(name="Final showdown", stage=9, kind="race", place=1, rivals=3, skill=1.1, cash=1500)]),
]
# Straightaway challenges work like career events, as a fifth group after the chapters.
# A speed challenge ends the moment you reach the speed. "need" is a mod that must be on.
STRAIGHT_EVENTS = [
    dict(name="Coin run", stage=STRAIGHT, kind="coins", target=14, cash=200),
    dict(name="Speed run", stage=STRAIGHT, kind="speed", target=150, cash=150),
    dict(name="Fast lane", stage=STRAIGHT, kind="speed", target=200, cash=250),
    dict(name="Boost run", stage=STRAIGHT, kind="speed", target=220, need="boost", cash=400),
    dict(name="Big engine run", stage=STRAIGHT, kind="speed", target=240, need="big_engine", cash=450),
    dict(name="Top speed", stage=STRAIGHT, kind="speed", target=300, cash=600),
]
STRAIGHT_C = 4    # the group number of the Straightaway challenges
RIVAL_HP = 3          # hits a vehicle takes before it explodes, yours or a rival's
# Explicit trash talk, only when Rival taunts is set to Explicit. Swearing and insults, for adults.
TAUNTS_EXPLICIT = {
    "start": ["You are going down, asshole!", "Get ready to eat my exhaust, you slow piece of shit!", "I am gonna kick your ass!", "Hope you said goodbye to your crappy car!", "Come on, dumbass!"],
    "pass": ["Eat my dust, jackass!", "Move your ass!", "Later, loser! Damn, you are slow!", "See ya, sucker!", "Out of my way, dipshit!", "What the hell are you driving, a shopping cart?"],
    "passed": ["Son of a bitch!", "Oh, hell no!", "You lucky bastard!", "Damn it! I will get you!", "That was bullshit!"],
    "hit": ["Take that, asshole!", "Boom, bitch!", "How did that feel, dumbass?", "Right in your stupid bumper!", "Suck on that!"],
    "destroy": ["Burn, baby, burn!", "Blew your ass up!", "Go cry to your mommy, loser!", "That is what you get, jackass!", "Rest in pieces, sucker!"],
    "hurt": ["What the hell, man?", "Son of a bitch, my car!", "You will pay for that, asshole!", "Ow! Damn it!", "Cheap shot, you bastard!"],
    "wreck": ["Oh, shit! My car!", "God damn it!", "You son of a bitch!", "Well, fuck me!", "This is bullshit!"],
    "miss": ["Hold still, damn it!", "Shit, missed!", "Quit dodging, you coward!", "Damn, you are slippery!"],
    "win": ["Suck it, loser!", "Winner, bitches!", "Damn, that was easy!", "Too slow, dumbass!"],
}
# What rivals say to mock you. Friendly trash talk, fit for every age.
TAUNTS = {
    "start": ["Ready to lose?", "Try to keep up!", "This will be easy!", "Hope you brought a map, you will be behind me!",
              "I have seen faster turtles!"],
    "pass": ["Eat my dust!", "Too slow!", "See you at the finish!", "Later, slowpoke!", "Is that all you have got?",
             "Bye bye!", "Beep beep, coming through!"],
    "passed": ["No fair!", "I will catch you!", "Do not get comfy up there!", "Lucky break!", "Enjoy it while it lasts!"],
    "hit": ["Got you!", "Bullseye!", "Did not see that coming, did you?", "Right on target!", "Ha! Felt that one?"],
    "destroy": ["Boom! Better luck next time!", "Ooh, that has got to hurt!", "Call a tow truck!", "Too easy!",
                "Hope you have insurance!"],
    "hurt": ["Hey, watch it!", "That was a cheap shot!", "Lucky hit!", "You will pay for that!", "My paint job!"],
    "wreck": ["Nooo, my car!", "I will be back!", "Not fair! I just washed it!", "Somebody call my mechanic!"],
    "miss": ["Hold still!", "Missed? Impossible!", "The next one will not miss!", "Stop wiggling!"],
    "win": ["Winner, winner!", "Too easy!", "Did you even try?", "First place, as always!"],
}
WRECK_CASH = 50       # for blowing up a rival's vehicle
PLACE_CASH = {1: 100, 2: 50, 3: 25}   # for finishing a stage or level ahead of the rivals
RIVAL_NAMES = ["Ace", "Blaze", "Viper", "Nova", "Diesel", "Ghost", "Jet", "Rocket", "Storm", "Flash", "Tank", "Comet"]

# Missions: one-time goals that pay cash.
MISSIONS = [
    ("coin_collector", "Coin Collector", "Collect 8 coins in one race.", 150),
    ("bomb_disposal", "Bomb Disposal", "Shoot 4 bombs in one race.", 200),
    ("sharp_eye", "Sharp Eye", "Hit 8 targets in one race.", 250),
    ("speed_trap", "Speed Trap", "Reach 180 kilometers an hour.", 250),
    ("nitro_junkie", "Nitro Junkie", "Fire 3 nitrous bottles in one race.", 150),
    ("puppy_pal", "Puppy Pal", "Help 3 puppies cross in one race.", 150),
    ("flawless_finale", "Flawless Finale", "Pass the Grand finale without crashing.", 400),
    ("first_win", "First Win", "Win a career race.", 200),
    ("podium_regular", "Podium Regular", "Finish in the top 3 in 5 career races.", 300),
    ("mechanic", "Mechanic", "Put on 3 mods.", 150),
    ("gold_standard", "Gold Standard", "Win gold in 3 time trials.", 400),
    ("marathon", "Marathon", "Drive 25 kilometers in total.", 200),
    ("range_ace", "Range Ace", "Score 20 in the shooting range.", 250),
    ("full_garage", "Full Garage", "Own 8 vehicles.", 500),
    ("rookie_graduate", "Rookie Graduate", "Finish the Rookie chapter of the career.", 300),
]
MAX_PROFILES = 4
VEHICLE = {v["id"]: v for v in VEHICLES}

UPGRADES = [
    ("engine", "Engine", "Higher top speed and quicker speed up."),
    ("steering", "Steering", "Turns faster."),
    ("tires", "Tires", "Curves push you less, and you keep more speed off the road."),
    ("bumper", "Bumper", "Cones and gravel slow you down less."),
    ("nitrous", "Nitrous tank", "Start each stage with one more nitrous bottle for each level."),
]
UPGRADE_COST = [80, 160, 300]
MAX_LEVEL = 3

POWERUPS = {
    "magnet": ("Magnet", "Coins come to you for 10 seconds.", 10),
    "shield": ("Shield", "Your next cone or crash will not count.", 0),
    "turbo": ("Turbo", "Extra speed for 6 seconds.", 6),
    "autopilot": ("Autopilot", "The car steers itself to the middle for 8 seconds.", 8),
    "nitrous": ("Nitrous", "A nitrous bottle. Press N to fire it for a huge burst of speed.", 0),
}
NITROUS_SECS = 3.0
NITROUS_MAX = 5
SHOT_RANGE = 75.0       # metres ahead you can hit a target or a bomb
SHOT_GAP = 0.35         # seconds between shots
TARGET_CASH = 20
BOMB_CASH = 25
MEDALS = [("gold", "Gold", 0.95, 150), ("silver", "Silver", 1.05, 90), ("bronze", "Bronze", 1.2, 50)]
NEW_BEST_CASH = 40
RANGE_SECS = 45
RANGE_HIT_CASH = 10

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
    ("sharpshooter", "Sharpshooter", "Shoot 10 targets on the road."),
    ("bomb_squad", "Bomb Squad", "Shoot 10 bombs."),
    ("bomb_dodger", "Bomb Dodger", "Pass a stage that has bombs without hitting any."),
    ("nitro_rush", "Nitro Rush", "Fire nitrous 10 times."),
    ("speed_demon", "Speed Demon", "Reach 200 kilometers an hour."),
    ("on_the_clock", "On the Clock", "Win any medal in a time trial."),
    ("gold_rush", "Gold Rush", "Win a gold medal in a time trial."),
    ("medal_case", "Medal Case", "Win a medal in 5 different time trials."),
    ("range_rookie", "Range Rookie", "Score 10 in the shooting range."),
    ("range_master", "Range Master", "Score 25 in the shooting range."),
    ("mountain_goat", "Mountain Goat", "Pass the Mountain pass."),
    ("road_warrior", "Road Warrior", "Drive 100 kilometers in total."),
    ("high_roller", "High Roller", "Have 5000 cash at once."),
    ("level_50", "Road Tripper", "Pass level 50."),
    ("level_100", "Century Driver", "Pass level 100."),
    ("level_400", "Long Hauler", "Pass level 400."),
    ("level_800", "Highway Hero", "Pass level 800."),
    ("level_1000", "Road Legend", "Pass all 1000 levels."),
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
    "voice": ([("natural", "Natural voice, built into the game, with a different voice for each rival"),
               ("reader", "My screen reader, NVDA, when it is running, otherwise the Windows voice"),
               ("default", "Always the Windows voice")] if sys.platform == "win32" else
              [("natural", "Natural voice, built into the game, with a different voice for each rival"),
               ("reader", "Same as my screen reader"), ("default", "Speech Dispatcher default"), ("rhvoice", "RHVoice"),
               ("openevv", "OpenEVV"), ("espeak-ng", "eSpeak NG")]),
    "self_voicing": [("on", "On: the game speaks for itself, with its own voice"),
                     ("off", "Off: your screen reader speaks for the game")],
    "device": [("computer", "Computer, keyboard controls"),
               ("phone", "Phone, touch controls with no getting in or starting the engine")],
    "ask_device": [("on", "Yes"), ("off", "No")],
    "echo": [("on", "On, crashes, shots and doors echo as if outdoors"), ("off", "Off, every sound dry")],
    "bombs": [("on", "On"), ("off", "Off")],
    "targets": [("on", "On"), ("off", "Off")],
    "nitrous_road": [("on", "On"), ("off", "Off")],
    "cones": [("on", "On"), ("off", "Off, no cones, and stages do not count them")],
    "puppies": [("on", "On"), ("off", "Off")],
    "taunts": [("on", "Friendly: rivals mock you, fit for every age"),
               ("explicit", "Explicit: rivals swear and talk crude trash, for adults"), ("off", "Off")],
    "rivals": [("fight", "Race and fight: 3 rivals race you in every stage and level, and shoot at you"),
               ("race", "Race only: rivals race you but do not shoot"), ("off", "Off: rivals only in career races")],
    "aim_help": [("on", "On, the hum goes higher when you are lined up"), ("off", "Off")],
    "touch_steer": [("joystick", "Joystick: put a finger anywhere, slide left or right to steer, down to brake"),
                    ("sides", "Hold the left or right side of the screen")],
    "quick_start": [("off", "Off, get in and start the engine yourself"),
                    ("on", "On, you start in your vehicle with the engine running")],
}
SETTING_NAMES = {
    "difficulty": "Difficulty", "edge": "Edge of the road sound", "guide": "Guide ping from the middle of the road",
    "speed": "Speed control", "engine_vol": "Engine sound", "volume": "Game volume", "rate": "Speech speed", "voice": "Game voice",
    "self_voicing": "Self voicing", "device": "Playing on", "ask_device": "Ask phone or computer at launch", "touch_steer": "Touch steering",
    "echo": "Room echo", "bombs": "Bombs on the road", "targets": "Targets on the road",
    "nitrous_road": "Nitrous bottles on the road", "aim_help": "Aim help", "quick_start": "Quick start",
    "cones": "Cones on the road", "puppies": "Puppies crossing the street", "rivals": "Rival racers", "taunts": "Rival taunts",
}
DEFAULTS = dict(stage=0, edge="rumble", guide="soft", speed="auto", difficulty="easy", voice="natural", voice_v2=0,
                engine_vol=1.0, volume=0.7, rate="reader", echo="on", bombs="on", targets="on", nitrous_road="on", cones="on", puppies="on", rivals="fight", taunts="on",
                aim_help="on", quick_start="off", device="computer", ask_device="on", seated="on", touch_steer="joystick", level_pick=1,
                self_voicing="on")
PROGRESS = dict(cash=0, owned=["hatch"], vehicle="hatch", upgrades={}, achievements=[], passed=[],
                total_coins=0, powerups=0, puppies=0, targets=0, bombs_shot=0, nitros=0, top_kmh=0,
                distance=0.0, trials={}, range_best=0, mods={}, missions=[], career={}, career_wins=0,
                podiums=0, level=0)
PUPPIES = [1, 2, 2, 2, 3, 2, 2, 3, 2, 3, 0]    # puppies that run into the street on each stage
PUPPY_CASH = 15
PUPPY_COLOURS = [(170, 110, 60), (230, 200, 150), (60, 45, 35), (240, 240, 235)]

HELP_LINES = [
    "How to play. Use Up and Down arrows to read these lines. Press Escape to go back.",
    "See by Ear is a driving game you play with your ears. Headphones work best, because sounds come from the left or the right.",
    "Control stops the speech. Tab repeats the last thing said.",
    "Each stage starts with you standing next to your vehicle. Press E to get in, I to start the engine, then Enter to start the race. Turn on Quick start in Settings to start in your vehicle with the engine running.",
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
    "Power ups make a bloop bloop sound. Steer into them. You might get a magnet, a shield, turbo, autopilot or a nitrous bottle.",
    "Nitrous: press N to fire a nitrous bottle for 3 seconds of huge speed. You hear it hiss. Buy the Nitrous tank upgrade to start each stage with bottles.",
    "Bombs tick on the road, faster as you get closer, and beep when they are very close. Hitting a bomb counts as a crash. Steer away, or shoot it.",
    "Targets hum ahead of you. Steer until the hum is in the middle of your head, then press F to shoot. A target is worth 20 cash and a bomb 25. A higher hum means you are lined up.",
    "Finishing a stage wins cash. Passing a stage for the first time pays double.",
    "Time trials are on the main menu. Race a stage you have passed against the clock for a gold, silver or bronze medal and extra cash. Beating your best time pays a bonus.",
    "The shooting range is on the main menu. You stand still for 45 seconds. Left and Right turn your aim. Targets hum from where they are. When you are lined up the hum goes higher. Press F, Space or Enter to shoot. Do not shoot the ticking bombs.",
    "Spend cash in the Shop on new vehicles, and in Upgrades to make your vehicle better. Pick which vehicle to drive in the Garage. In the Garage you can also get out of your vehicle and back in, or walk over and get into another one. If you got out, your next race starts with you standing next to your vehicle.",
    "Achievements are special goals. Each one gives 50 cash.",
    "Career is on the main menu: four chapters, Rookie, Street, Pro and Legend, with four events each. Some events are races against rivals. You hear each rival's engine from where they are: ahead of you it is clear, behind you it is muffled, and it pans to their side of the road. The game tells you when you pass someone or they pass you, and S tells your place. Shoot a rival ahead of you with F to slow them down for 2 seconds. Other events ask you to collect coins, shoot targets and bombs, drive a clean run, or beat a time. Finishing every event in a chapter pays a big bonus and opens the next one.",
    "Rival racers: 3 rivals race you in every stage and level. You hear each one's engine from where they are, and finishing 1st, 2nd or 3rd pays extra cash. In Race and fight, the default, they shoot at you: you hear a rising charge-up whine from their direction, then the shot. Steer out of line with them to dodge. Three hits and your vehicle explodes, which counts as a crash. You can shoot them too with F: three hits and their vehicle explodes and they are out of the race, for 50 cash. Change this in Settings under Rival racers.",
    "Rivals mock you with friendly trash talk when they pass you, hit you or beat you. In Settings under Rival taunts you can turn them off, or choose Explicit, where they swear and talk crude trash, for adults.",
    "The game speaks for itself: you do not need a screen reader. Self voicing in Settings turns this off, so that your screen reader speaks for the game instead: Linda or Orca's voice through Speech Dispatcher on Linux, and NVDA on Windows.",
    "Before any race, on the start line, press V, or the Vehicle button, to switch to another vehicle you own.",
    "Missions are goals that pay cash once, like shooting 4 bombs in one race. See them in Missions on the main menu.",
    "Levels: there are 1000 of them, on the main menu. They get longer, faster and twistier as you go, with cones from level 6, bombs from level 30 and targets from level 40. Every 25th level is a straight sprint, and every 50th is a boss level with everything at once that pays triple. Pass a level to open the next one.",
    "Mods change your vehicle: a bigger engine, a turbocharger or supercharger, a sport exhaust, a racing gearbox, a lightweight body, racing brakes, off-road suspension and armor plating. Buy a part once, then put it on or take it off for free. The turbo whistles and goes pssh when you shift, the supercharger whines, and the sport exhaust pops.",
    "Profiles: up to 4 people can each have their own name, cash, vehicles and progress. Choose Profiles on the main menu to make, switch, rename or delete one.",
    "While driving: F shoots. N fires nitrous. S tells your speed, where you are and how far to go. O tells the goal. P or Space pauses. H tells the keys. Escape goes back to the menu.",
    "In menus: Up and Down move, Left and Right change a setting, Enter chooses, Escape goes back.",
    "Game controllers work: the left stick or D-pad steers, the right trigger speeds up and the left trigger brakes. A starts the race and shoots, B fires nitrous, X tells your status, Y repeats the last thing said, Start pauses and Back goes to the menu. In menus the D-pad moves, A chooses and B goes back.",
    "In Phone mode, buttons along the bottom of the screen get in and out, start and stop the engine, start the race, brake, shoot, fire nitrous, give the status, pause and go to the menu. Touch steering is a joystick: put a finger anywhere, slide left or right to steer and down to brake. A tap with two fingers shoots. You can switch to holding the left or right side of the screen in Settings.",
    "Phone or computer: the game asks when it starts, and you can change it in Settings under Playing on. On a phone, or a touch screen, you start in your vehicle with the engine running. Hold the left or right side of the screen to steer. Tap to start the race and to shoot. In menus, tap an item once to hear it and again to choose it. Before or after a race, hold your finger still for a second to go back to the menu. Press I to stop or start the engine; when it is off, a tap starts it again.",
    "Difficulty is on the main menu: Easy, Medium or Hard. It starts on Easy. Hard pays the most cash.",
    "In Settings you can turn the room echo, cones, bombs, targets, puppies, nitrous bottles on the road and aim help on or off.",
    "Stage 11 is the Straightaway: a long, straight road with no curves, cones or bombs. Straightaway challenges on the main menu ask you to reach a speed, sometimes with a certain mod on, or to collect coins.",
]

DRIVE_HELP = ("V on the start line changes your vehicle. "
              "E gets in or out. I starts or stops the engine. Left and Right arrows steer. Down brakes. "
              "Up speeds up if speed control is on arrow keys. F shoots. N fires nitrous. Control stops speech. Tab repeats. "
              "S tells your status. O tells the goal. P or Space pauses. Escape goes back to the menu.")


def clamp(v, a, b):
    return max(a, min(b, v))


# ---------------------------------------------------------------- saving
WINDOWS = sys.platform == "win32"


def _path(env, fallback, name):
    if WINDOWS:   # settings and progress live in the user's AppData folder
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "See by Ear", name)
    base = os.environ.get(env) or os.path.expanduser(fallback)
    return os.path.join(base, "see-by-ear", name)


def config_path():
    return _path("XDG_CONFIG_HOME", "~/.config", "settings.json")


def progress_path(slot=1):
    """Each profile has its own file; slot 1 keeps the old name, so older progress carries over."""
    return _path("XDG_DATA_HOME", "~/.local/share", "progress.json" if slot == 1 else f"progress-{slot}.json")


def profiles_path():
    return _path("XDG_DATA_HOME", "~/.local/share", "profiles.json")


def load_profiles():
    """Which slot is playing, and the name in each slot that has a profile."""
    raw = _load(profiles_path())
    names = {}
    for k, v in (raw.get("names") or {}).items():
        if str(k).isdigit() and 1 <= int(k) <= MAX_PROFILES and isinstance(v, str) and v.strip():
            names[int(k)] = v.strip()[:30]
    if 1 not in names and (os.path.exists(progress_path(1)) or not names):
        names[1] = "Driver 1"
    active = raw.get("active", 1)
    if active not in names:
        active = min(names)
    return dict(active=active, names=names)


def save_profiles(prof):
    _save(profiles_path(), dict(active=prof["active"], names={str(k): v for k, v in prof["names"].items()}))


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
    if s["voice_v2"] != 1:      # the natural voice is new: switch to it once; it can be changed back in Settings
        s["voice"], s["voice_v2"] = "natural", 1
    for key, opts in CHOICES.items():
        if s[key] not in [o[0] for o in opts]:
            s[key] = DEFAULTS[key]
    if not isinstance(s["level_pick"], int) or not 1 <= s["level_pick"] <= LEVELS:
        s["level_pick"] = 1
    if not isinstance(s["stage"], int) or not 0 <= s["stage"] < len(STAGES):
        s["stage"] = 0
    return s


def load_progress(slot=1):
    p = json.loads(json.dumps(PROGRESS))
    for k, v in _load(progress_path(slot)).items():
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


NARRATOR_VOICE = "en_US-ljspeech-medium"     # public domain (LJ Speech)
RIVAL_VOICES = "en_US-libritts_r-medium"     # 904 speakers, CC BY 4.0 (LibriTTS-R)


def voices_dir():
    """Where the natural voices are: set by the installer, or a voices folder next to the game."""
    for d in (os.environ.get("SEE_BY_EAR_VOICES"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices")):
        if d and os.path.exists(os.path.join(d, NARRATOR_VOICE + ".onnx")):
            return d
    return None


def resample(x, sr, to=SR):
    """Change a sound's sample rate with the FFT, which keeps it clean (no aliasing)."""
    n = len(x)
    m = int(n * to / sr)
    if n < 2 or m < 2:
        return np.zeros(max(m, 1), np.float32)
    X = np.fft.rfft(x)
    Y = np.zeros(m // 2 + 1, complex)
    k = min(len(X), len(Y))
    Y[:k] = X[:k]
    return (np.fft.irfft(Y, m) * (m / n)).astype(np.float32)


class NaturalVoice:
    """A natural, human-sounding voice built into the game: Piper neural speech, offline.
    The narrator is the public domain LJ Speech voice. Each rival gets one of the 904 voices
    of the LibriTTS-R model, so every rival sounds like a different person, and their words
    come from their side of the road. Speech is made a sentence at a time in the background
    and played as soon as the first sentence is ready."""

    def __init__(self):
        self.ready = False
        self.failed = False
        self.cv = threading.Condition()
        self.job = None
        self.job_id = 0
        self.out = deque()
        self.channel = None
        self.pans = {}
        self.length = 1.0
        d = voices_dir()
        if d:
            threading.Thread(target=self.run, args=(d,), daemon=True).start()
        else:
            self.failed = True

    def run(self, d):
        try:
            from piper import PiperVoice, SynthesisConfig
            self.config = SynthesisConfig
            self.narrator = PiperVoice.load(os.path.join(d, NARRATOR_VOICE + ".onnx"))
            self.rivals = PiperVoice.load(os.path.join(d, RIVAL_VOICES + ".onnx"))
            self.speakers = self.rivals.config.num_speakers
        except Exception as e:
            print("The natural voice is not available:", e, file=sys.stderr)
            self.failed = True
            return
        self.ready = True
        while True:
            with self.cv:
                while self.job is None:
                    self.cv.wait()
                job, jid = self.job, self.job_id
                self.job = None
            for who, text, pan in job:
                try:
                    if who is None:
                        voice, conf = self.narrator, self.config(length_scale=self.length)
                    else:   # the same rival always has the same voice
                        spk = sum(ord(c) * (i + 7) for i, c in enumerate(who)) * 37 % self.speakers
                        voice, conf = self.rivals, self.config(speaker_id=spk, length_scale=self.length * 0.95)
                    for chunk in voice.synthesize(text, conf):
                        if jid != self.job_id:
                            break
                        x = resample(chunk.audio_float_array.astype(np.float32), chunk.sample_rate)
                        x = np.concatenate([x * 0.8, np.zeros(int(0.08 * SR), np.float32)])
                        pl, pr = pan_lr(pan)
                        data = np.stack([x * pl * 1.414, x * pr * 1.414], axis=1) if who else np.stack([x, x], axis=1)
                        with self.cv:
                            if jid == self.job_id:
                                self.out.append(np.clip(data, -1, 1).astype(np.float32))
                except Exception as e:
                    print("Natural speech failed:", e, file=sys.stderr)
                if jid != self.job_id:
                    break

    def split(self, text):
        """The game's words for the narrator, and a rival's taunt for that rival's own voice."""
        for name in RIVAL_NAMES:
            marker = f"{name} says: "
            i = text.find(marker)
            if i >= 0 and (i == 0 or text[i - 1] == " "):
                before = text[:i].strip()   # the narrator names the rival, then the rival speaks
                return [(None, f"{before} {name}:".strip(), 0.0), (name, text[i + len(marker):], self.pans.get(name, 0.0) * 0.7)]
        return [(None, text, 0.0)]

    def say(self, text):
        with self.cv:
            self.job_id += 1
            self.job = self.split(text)
            self.out.clear()
            self.cv.notify()
        if self.channel:
            self.channel.stop()

    def stop(self):
        with self.cv:
            self.job_id += 1
            self.job = None
            self.out.clear()
        if self.channel:
            self.channel.stop()

    def pump(self):
        """Keep the speech channel fed, one sentence playing and one waiting."""
        if not self.ready or not pygame.mixer.get_init():
            return
        if self.channel is None:
            self.channel = pygame.mixer.Channel(1)
        while self.out and (not self.channel.get_busy() or self.channel.get_queue() is None):
            with self.cv:
                if not self.out:
                    break
                data = self.out.popleft()
            size = pygame.mixer.get_init()[1]
            snd = pygame.sndarray.make_sound(np.ascontiguousarray(data) if abs(size) == 32
                                             else (data * 32000).astype(np.int16))
            if not self.channel.get_busy():
                self.channel.play(snd)
            else:
                self.channel.queue(snd)


class Speech:
    """Talks with the natural voice built into the game, or through Speech Dispatcher, the
    same service the screen reader uses.

    Messages use the "message" priority, so the screen reader's own chatter
    waits for the game instead of cutting it off."""

    def __init__(self, voice="reader", rate="reader"):
        self.mode = os.environ.get("SEE_BY_EAR_SPEECH", "windows" if WINDOWS else "speechd")
        self.client = None
        self.nvda = self.sapi = None
        self.last = ""
        self.voice, self.rate = voice, rate
        # SEE_BY_EAR_SPEECH=natural uses only the built-in voice, for tests that must not touch Speech Dispatcher.
        self.natural = NaturalVoice() if self.mode in ("speechd", "windows", "natural") else None
        self.set_length()
        self.connect()

    def set_length(self):
        """The natural voice's speed follows the speech speed setting (and Linda's, for Same as my screen reader)."""
        if not self.natural:
            return
        r = screen_reader_voice().get("rate", 0) if self.rate == "reader" else self.rate
        self.natural.length = clamp(1.0 / (1 + int(r) / 100), 0.45, 1.6)

    def use_natural(self):
        return self.voice == "natural" and self.natural is not None and self.natural.ready

    def pump(self):
        if self.natural:
            self.natural.pump()

    def connect_windows(self):
        """On Windows: NVDA when it is running (through its controller library, shipped with the
        game), otherwise the Windows voice (SAPI)."""
        import ctypes
        here = os.path.dirname(os.path.abspath(__file__))
        if self.nvda is None:
            try:
                self.nvda = ctypes.windll.LoadLibrary(os.path.join(here, "nvdaControllerClient.dll"))
            except OSError as e:
                print("NVDA support is not available:", e, file=sys.stderr)
                self.nvda = False
        try:
            if self.sapi is None:
                import comtypes.client
                self.sapi = comtypes.client.CreateObject("SAPI.SpVoice", dynamic=True)
        except Exception as e:
            print("The Windows voice is not available:", e, file=sys.stderr)
            self.sapi = False
        if self.sapi:
            try:
                rate = 0 if self.rate == "reader" else int(self.rate)
                self.sapi.Rate = max(-10, min(10, round(rate / 10)))
            except Exception as e:
                print("Could not set the Windows voice speed:", e, file=sys.stderr)

    def use_nvda(self):
        try:
            return bool(self.nvda) and self.voice in ("reader", "natural") and self.nvda.nvdaController_testIfRunning() == 0
        except Exception:
            return False

    def connect(self):
        if self.mode == "windows":
            self.connect_windows()
            return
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
        like_reader = self.voice in ("reader", "natural")     # the natural voice falls back to the screen reader's
        reader = screen_reader_voice() if like_reader or self.rate == "reader" else {}
        module = reader.get("module") if like_reader else (None if self.voice == "default" else self.voice)
        try:
            if module:
                self.client.set_output_module(module)
            if like_reader and reader.get("voice"):
                self.client.set_synthesis_voice(reader["voice"])
            rate = reader.get("rate", 0) if self.rate == "reader" else self.rate
            self.client.set_rate(int(rate))
        except Exception as e:
            print("Could not set the voice:", e, file=sys.stderr)

    def configure(self, voice, rate):
        if (voice, rate) != (self.voice, self.rate):
            self.voice, self.rate = voice, rate
            self.set_length()
            self.connect()

    def say(self, text):
        self.last = text
        if self.use_natural():
            self.natural.say(text)
            return
        if self.mode == "windows":
            try:
                if self.use_nvda():
                    self.nvda.nvdaController_cancelSpeech()
                    self.nvda.nvdaController_speakText(text)
                elif self.sapi:
                    self.sapi.Speak(text, 3)   # speak now, without waiting, cutting off the last message
            except Exception as e:
                print("Speech failed:", e, file=sys.stderr)
            return
        if self.client:
            try:
                self.client.cancel()
                self.client.speak(text)
            except Exception as e:
                print("Speech failed:", e, file=sys.stderr)
        elif self.mode == "print":
            print("SAY:", text, flush=True)

    def stop(self):
        if self.natural:
            self.natural.stop()
        if self.mode == "windows":
            try:
                if self.use_nvda():
                    self.nvda.nvdaController_cancelSpeech()
                elif self.sapi:
                    self.sapi.Speak("", 3)
            except Exception:
                pass
            return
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
        res = sp.get("res", 0)
        if res:   # the exhaust pipe rings at its own pitch, like a real muffler
            w = w * (1 + 1.6 * np.exp(-((fk - res) / (res * 0.45)) ** 2))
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


class Reverb:
    """The space around one-shot sounds: each sound is convolved with a made-up stereo
    echo tail, so a crash or a door sounds like it happens outdoors among buildings and
    trees instead of inside your head. High pitches die away faster than low ones, as
    they do in real places. The left and right tails differ, which makes the sound wide."""
    SECS = 1.0

    def __init__(self, seed=21):
        n = int(self.SECS * SR)
        t = np.arange(n) / SR
        self.N = 1 << int(math.ceil(math.log2(CHUNK + n)))
        self.H = []
        rng = np.random.default_rng(seed)
        for ch in range(2):
            ir = np.zeros(n)
            for k, (lo, hi, rt60) in enumerate(((60, 500, 0.9), (500, 2500, 0.65), (2500, 9000, 0.32))):
                band = make_noise(lo, hi, seed + 10 * ch + k, n=n).astype(np.float64)
                ir += band * np.exp(-6.9 * t / rt60)
            ir[:int(0.012 * SR)] = 0              # sound takes a moment to come back
            for _ in range(6):                    # a few early echoes off nearby walls
                ir[int(rng.uniform(0.012, 0.045) * SR)] += rng.uniform(0.6, 1.4) * (1 if ch else -1)
            ir /= np.sqrt(np.sum(ir * ir)) + 1e-9
            self.H.append(np.fft.rfft(ir, self.N))
        self.tail = np.zeros((self.N, 2), np.float32)
        self.left = 0          # samples of tail still ringing

    def process(self, x):
        """x is the mono send for one chunk; returns the stereo echo for that chunk."""
        n = len(x)
        if np.any(x):
            X = np.fft.rfft(x, self.N)
            for ch in range(2):
                self.tail[:, ch] += np.fft.irfft(X * self.H[ch], self.N).astype(np.float32)
            self.left = self.N
        if self.left <= 0:
            return None
        out = self.tail[:n].copy()
        self.tail[:-n] = self.tail[n:]
        self.tail[-n:] = 0
        self.left -= n
        return out


def dry(fn):
    """Sounds that must stay crisp and exactly placed, with no echo: cues you steer by,
    menu clicks, and the power up sounds."""
    def wrapper(self, *a, **k):
        old, self.send = self.send, 0.0
        try:
            return fn(self, *a, **k)
        finally:
            self.send = old
    return wrapper


COIN = [(1, 1, 1), (1.59, 0.6, 0.8), (2.14, 0.45, 0.6), (2.65, 0.3, 0.5), (3.16, 0.2, 0.35)]


class RivalVoice:
    """A rival's engine: a buzzy tone that rises with their speed. From behind it sounds
    muffled, because you hear it through your own car, and it pans to their side of the road."""

    def __init__(self):
        self.freq = Ramp(60)
        self.gain = Ramp(0)
        self.pan = Ramp(0)
        self.muffle = 0.0     # 0 clear, 1 muffled: behind you, or far away, as distance softens real sounds
        self.phase = 0.0
        self.ks = np.arange(1, 9)

    def render(self, n):
        if self.gain.silent():
            self.freq.take(n)
            self.pan.take(n)
            return None, 0
        f = np.broadcast_to(np.asarray(self.freq.take(n), dtype=np.float64), (n,))
        ph = self.phase + np.cumsum(TWO_PI * f / SR)
        self.phase = float(ph[-1] % TWO_PI)
        w = 1.0 / self.ks
        if self.muffle:
            w = w * np.where(self.ks > 3, 1.0 - 0.8 * self.muffle, 1.0)
        sig = (w[:, None] * np.sin(np.outer(self.ks, ph))).sum(axis=0) / w.sum()
        sig *= 0.75 + 0.25 * np.sin(ph * 2)      # the firing pulses
        return (sig * self.gain.take(n)).astype(np.float32), self.pan.take(n)


# ---------------------------------------------------------------- the mixer and sound effects
class Audio:
    WET = 0.32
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
        self.nitro = NoiseLoop(self.high, "sine", 0.25, 11.0)
        self.whistle = ToneLoop()   # a turbocharger spooling up
        self.whine = ToneLoop()     # a supercharger
        self.squeal = NoiseLoop(make_noise(1100, 3200, 12), "sine", 0.5, 13.0)   # tires sliding
        self.squeal_tone = ToneLoop()
        self.rival_voices = [RivalVoice() for _ in range(3)]
        self.voices = [self.tires, self.wind, self.rumble, self.gravel, self.offroad, self.edgetone, self.turbo,
                       self.nitro, self.whistle, self.whine, self.squeal, self.squeal_tone] + self.rival_voices
        self.send = 1.0
        self.echo = True
        self.reverb = Reverb()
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
        wet = np.zeros(n, np.float32)
        for start, data, send in self.shots:
            rel = start - self.clock
            if rel < n:
                a = max(0, -rel)
                b = min(len(data), n - rel)
                lo = max(0, rel)
                if b > a:
                    L[lo:lo + b - a] += data[a:b, 0]
                    R[lo:lo + b - a] += data[a:b, 1]
                    if send:
                        wet[lo:lo + b - a] += (data[a:b, 0] + data[a:b, 1]) * (0.5 * send)
            if start + len(data) > self.clock + n:
                keep.append((start, data, send))
        self.shots = keep
        echo = self.reverb.process(wet * (self.WET if self.echo else 0.0))
        if echo is not None:
            L += echo[:, 0]
            R += echo[:, 1]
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
        self.nitro.gain.target = 0
        self.squeal.gain.target = 0
        self.squeal_tone.gain.target = 0

    # --- one-shot building blocks
    def add(self, mono, pan=0.0, delay=0.0):
        pl, pr = pan_lr(pan)
        data = np.stack([mono * pl, mono * pr], axis=1).astype(np.float32)
        self.shots.append((self.clock + int(delay * SR), data, self.send))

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

    def clicks(self, count, dur, centre, vol, pan=0.0, delay=0.0, spread=0.0):
        """Many tiny clicks at random over a stretch of time: claps, crackle, tinkling glass."""
        n = int((dur + 0.02) * SR)
        out = np.zeros(n, np.float32)
        for _ in range(count):
            m = int(SR * random.uniform(0.003, 0.012))
            c = centre * random.uniform(1 - spread, 1 + spread)
            s = random.randrange(0, n - m)
            out[s:s + m] += (band_click(m, c, c * 0.5, RNG) * random.uniform(0.3, 1.0)).astype(np.float32)
        self.add(out * vol, pan, delay)

    def scrape(self, dur, vol, pan=0.0, delay=0.0, rate=23.0):
        """Metal or plastic dragged along the road: rough noise that judders."""
        n = int(dur * SR)
        t = np.arange(n) / SR
        start = random.randrange(len(self.mid))
        x = self.mid[(start + np.arange(n)) % len(self.mid)]
        x = x * (0.6 + 0.4 * np.sin(TWO_PI * rate * t)) * np.exp(-t / (dur * 0.35)) * np.minimum(1, t / 0.01)
        self.add((x * vol).astype(np.float32), pan, delay)

    # --- game sounds
    @dry
    def coin_ahead(self, vol, pan):
        # A coin is a little metal disc: its ring has the uneven overtones of a plate.
        self.partials(2600, 0.3, vol, COIN, pan)
        self.partials(3300, 0.22, vol * 0.5, COIN, pan, 0.05)

    def coin_get(self):
        self.partials(2900, 0.35, 0.22, COIN)
        self.partials(3700, 0.3, 0.18, COIN, 0.2, 0.04)
        self.bell(1568, 0.5, 0.22, delay=0.07)
        self.bell(2093, 0.7, 0.24, delay=0.15)

    @dry
    def cone_ahead(self, vol, pan):
        # A hollow plastic knock: low partials that die away fast.
        self.partials(190, 0.14, vol, [(1, 1, 0.6), (2.3, 0.5, 0.35), (3.9, 0.2, 0.2)], pan)

    def cone_hit(self, pan):
        # A hollow plastic bonk, the cone scraping away, then one bounce.
        self.partials(160, 0.35, 0.5, [(1, 1, 0.5), (2.2, 0.6, 0.3), (3.6, 0.3, 0.2)], pan)
        self.noise(0.25, 0.4, self.mid, pan, then=self.low)
        self.scrape(0.45, 0.18, clamp(pan * 1.3, -1, 1), 0.06, rate=31)
        self.partials(210, 0.2, 0.25, [(1, 1, 0.5), (2.3, 0.5, 0.3)], clamp(pan * 1.5, -1, 1), 0.3)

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
        self.noise(0.9, 0.3, self.low, delay=0.03)   # the deep boom of the body
        self.scrape(0.8, 0.22, 0.0, 0.08)            # metal dragging on the road

    def explosion(self, vol=1.0, pan=0.0, delay=0.0):
        """A bomb: a deep boom, the blast, crackling, then bits landing all around."""
        vol *= 0.55
        self.sweep(75, 22, 1.2, 0.8 * vol, pan, delay)
        self.noise(1.6, 0.9 * vol, self.low, pan, delay)
        self.noise(0.5, 0.6 * vol, self.high, pan, delay, then=self.low)
        self.clicks(160, 1.2, 2500, 0.5 * vol, pan, delay + 0.02, 0.6)
        for _ in range(10):
            self.partials(random.uniform(300, 1500), 0.15, 0.08 * vol, [(1, 1, 1), (1.7, 0.5, 0.6), (2.9, 0.3, 0.4)],
                          clamp(pan + random.uniform(-0.5, 0.5), -1, 1), delay + random.uniform(0.3, 1.3))

    def shoot(self):
        """A blaster shot: a sharp crack, a falling pew, and a thump you feel."""
        self.noise(0.05, 0.45, self.high)
        self.sweep(1800, 250, 0.16, 0.3)
        self.partials(90, 0.12, 0.35, [(1, 1, 1), (2.1, 0.4, 0.5)])

    def miss(self, pan):
        self.sweep(3200, 1700, 0.28, 0.1, pan, 0.08)

    @dry
    def target_ahead(self, vol, pan, locked):
        """A target hums. When you are lined up with it, the hum jumps higher."""
        f = 660.0 if locked else 440.0
        n = int(0.14 * SR)
        t = np.arange(n) / SR
        s = np.sin(TWO_PI * f * t) + np.sin(TWO_PI * f * 1.012 * t) + 0.3 * np.sin(TWO_PI * 2 * f * t)
        self.add((s * np.sin(np.pi * t / 0.14) ** 2 * vol * 0.4).astype(np.float32), pan)

    def target_hit(self, pan):
        self.bell(1760, 0.6, 0.3, pan)
        self.bell(2637, 0.5, 0.2, pan, 0.08)
        self.clicks(60, 0.35, 5000, 0.25, pan, 0.02, 0.4)

    @dry
    def bomb_tick(self, vol, pan, tock):
        self.partials(2600 if tock else 3100, 0.03, vol, [(1, 1, 1), (2.4, 0.5, 0.5)], pan)

    @dry
    def bomb_beep(self, vol, pan):
        self.tone(1900, 0.05, vol, pan, "square")

    def nitro_fire(self):
        self.noise(0.35, 0.3, self.high)
        self.whoosh(1.4, 0.5, delay=0.05)
        self.sweep(90, 45, 0.5, 0.35)

    def blowoff(self):
        """A turbo's blow-off valve when you shift: pssh."""
        self.noise(0.25, 0.2, self.high)

    def backfire(self):
        """A sport exhaust popping and crackling when you shift."""
        for i in range(random.randint(2, 4)):
            d = i * random.uniform(0.05, 0.09)
            self.partials(random.uniform(90, 140), 0.06, 0.3, [(1, 1, 1), (2.2, 0.5, 0.4)], random.uniform(-0.2, 0.2), d)
            self.noise(0.04, 0.18, self.low, 0.0, d)

    def bump(self, pan):
        """Two cars touching: a thud and a scrape of paint."""
        self.partials(140, 0.25, 0.45, [(1, 1, 0.6), (2.1, 0.5, 0.4), (3.3, 0.2, 0.3)], pan)
        self.scrape(0.3, 0.15, pan)

    @dry
    def charge(self, pan):
        """A rival's weapon charging up: a rising whine from their direction. Steer out of line to dodge."""
        self.sweep(300, 900, 0.8, 0.16, pan)
        self.sweep(310, 920, 0.8, 0.1, pan)

    def enemy_shot(self, pan):
        self.noise(0.05, 0.35, self.high, pan)
        self.sweep(1200, 200, 0.18, 0.25, pan)

    def player_hit(self):
        """Your vehicle takes a hit: a hard metal clang and a scrape."""
        self.partials(330, 0.4, 0.4, [(1, 1, 0.7), (2.4, 0.6, 0.5), (3.9, 0.4, 0.4), (5.6, 0.2, 0.3)])
        self.scrape(0.35, 0.18)

    def rival_hit(self, pan):
        self.target_hit(pan)
        self.sweep(900, 300, 0.4, 0.12, pan, 0.05)

    def cheer(self, delay=0.0, dur=2.6):
        """A crowd at the finish line: voices as a swelling roar, and lots of clapping."""
        n = int(dur * SR)
        t = np.arange(n) / SR
        start = random.randrange(len(self.mid))
        idx = (start + np.arange(n)) % len(self.mid)
        env = np.minimum(1, t / 0.35) * np.minimum(1, (dur - t) / 1.2)
        wobble = 0.75 + 0.25 * np.sin(TWO_PI * 1.3 * t) * np.sin(TWO_PI * 0.7 * t + 1)
        roar = (self.mid[idx] * 0.7 + self.breathn[idx] * 0.5) * env * wobble
        self.add((roar * 0.22).astype(np.float32), -0.3, delay)
        self.add((np.roll(roar, 4800) * 0.22).astype(np.float32), 0.3, delay)
        self.clicks(130, dur - 0.4, 1400, 0.3, -0.6, delay + 0.1, 0.5)
        self.clicks(130, dur - 0.4, 1600, 0.3, 0.6, delay + 0.15, 0.5)

    def shift(self):
        self.partials(95, 0.08, 0.12, [(1, 1, 1), (2.6, 0.4, 0.5)])

    @dry
    def curve_tick(self, pan):
        self.tone(1000, 0.04, 0.25, pan)
        self.tone(1000, 0.04, 0.25, pan, delay=0.12)

    @dry
    def power_ahead(self, vol, pan):
        self.sweep(700, 1400, 0.07, vol, pan)
        self.sweep(900, 1800, 0.07, vol, pan, delay=0.1)

    @dry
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
        elif kind == "nitrous":
            self.noise(0.5, 0.25, self.high, delay=0.35)
        else:
            self.tone(880, 0.1, 0.25, delay=0.4)
            self.tone(1320, 0.15, 0.25, delay=0.55)

    @dry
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

    @dry
    def shield_used(self, pan):
        self.sweep(320, 120, 0.25, 0.4, pan)
        self.bell(2637, 0.5, 0.2, pan, 0.05)

    def finish(self):
        for i, f in enumerate([523, 659, 784, 1047]):
            self.tone(f, 0.6 if i == 3 else 0.18, 0.3, wave="triangle", delay=i * 0.15)
            self.bell(f * 2, 0.5, 0.12, delay=i * 0.15)
        for f in (523, 659, 784):   # the last note becomes a full chord
            self.tone(f, 0.9, 0.12, wave="triangle", delay=0.45)
        self.cheer(0.3)

    def fail(self):
        for i, f in enumerate([392, 330, 262]):
            self.tone(f, 0.35, 0.35, wave="triangle", delay=i * 0.3)
        self.sweep(180, 90, 0.6, 0.15, delay=0.9)

    def achievement(self, delay=0.0):
        for i, f in enumerate([784, 988, 1175, 1568]):
            self.bell(f, 0.9, 0.25, delay=delay + i * 0.1)
        self.clicks(30, 0.8, 6500, 0.08, 0.0, delay + 0.15, 0.3)

    def cash(self):
        self.noise(0.12, 0.25, self.mid)
        self.bell(2093, 0.6, 0.3, delay=0.06)
        self.bell(2637, 0.8, 0.3, delay=0.16)

    @dry
    def denied(self):
        self.tone(220, 0.25, 0.25, wave="triangle")
        self.tone(207, 0.25, 0.15, wave="triangle")

    def count(self, go):
        # Start lights: a clean beep with a little ring, higher and longer for go.
        f, d = (880, 0.5) if go else (440, 0.2)
        self.tone(f, d, 0.28, wave="triangle")
        self.tone(f * 2, d, 0.08)
        self.bell(f * 2, d + 0.2, 0.06)

    @dry
    def guide(self, vol, pan):
        self.tone(660, 0.07, vol, pan)

    @dry
    def edge_beep(self, close, pan):
        self.tone(700 + close * 500, 0.05, 0.22, pan, "square")

    @dry
    def click(self):
        # A soft tick, like a good switch.
        self.partials(1700, 0.03, 0.12, [(1, 1, 1), (2.6, 0.35, 0.4)])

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

    def footsteps(self, n=4, delay=0.0):
        """Walking across a garage floor: soft heel thumps with a little scuff, left and right."""
        for i in range(n):
            pan = -0.2 if i % 2 else 0.2
            self.partials(random.uniform(110, 140), 0.09, 0.22, [(1, 1, 1), (2.3, 0.4, 0.5), (3.7, 0.2, 0.3)],
                          pan, delay + i * 0.45)
            self.noise(0.07, 0.05, self.mid, pan, delay + i * 0.45 + 0.01)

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
    "desert": dict(sky_top=(90, 150, 225), sky_bot=(240, 215, 170), grass=((222, 190, 120), (210, 176, 106)),
                   road=((98, 96, 96), (90, 88, 88)), rumble=((215, 40, 40), (242, 242, 242)),
                   line=(250, 225, 90), hill=(196, 130, 80), far_hill=(215, 165, 120), text=(255, 255, 255)),
    "mountain": dict(sky_top=(60, 115, 210), sky_bot=(195, 225, 250), grass=((58, 128, 70), (50, 114, 62)),
                     road=((104, 104, 110), (96, 96, 102)), rumble=((215, 40, 40), (242, 242, 242)),
                     line=(245, 245, 245), hill=(110, 120, 130), far_hill=(160, 175, 195), text=(255, 255, 255)),
}
LOOK = {"hatch": (205, 45, 45), "pickup": (40, 90, 195), "electric": (236, 236, 242), "sports": (246, 200, 30),
        "motorcycle": (32, 32, 38), "racecar": (30, 170, 82), "muscle": (150, 20, 30), "rally": (30, 80, 200),
        "monster": (120, 40, 170), "supercar": (255, 120, 0), "roadster": (20, 130, 130), "buggy": (235, 180, 30),
        "drift": (240, 240, 240), "hyper_ev": (60, 60, 90), "hypercar": (200, 0, 40)}
EXHAUST = {"hatch": [(80, 152)], "pickup": [(62, 156)], "sports": [(122, 152), (158, 152)],
           "motorcycle": [(178, 138)], "racecar": [(140, 152)], "electric": [],
           "muscle": [(70, 152), (210, 152)], "rally": [(196, 150)], "monster": [(40, 112), (240, 112)],
           "supercar": [(124, 146), (140, 146), (156, 146)]}
YELLOW = (255, 220, 60)
CYAN = (90, 230, 255)
ORANGE = (255, 140, 30)


# Each stage has its own countryside.
THEMES = {
    "desert": (0.45, ["cactus", "cactus", "rock", "rock", "bush"]),
    "mountain": (0.8, ["pine", "pine", "rock", "rock", "tree"]),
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
    elif kind == "cactus":
        g = darker((60, 140, 70), shade)
        R(s, g, (x - m(0.25), y - m(3.0), m(0.5) + 1, m(3.0)), border_radius=max(1, int(m(0.25))))
        R(s, g, (x - m(1.0), y - m(2.2), m(0.35) + 1, m(1.1)), border_radius=max(1, int(m(0.17))))
        R(s, g, (x - m(1.0), y - m(1.3), m(0.9), m(0.3) + 1))
        R(s, g, (x + m(0.6), y - m(2.6), m(0.35) + 1, m(1.2)), border_radius=max(1, int(m(0.17))))
        R(s, g, (x + m(0.1), y - m(1.7), m(0.8), m(0.3) + 1))
    elif kind == "rock":
        g = darker((150 + int(30 * r), 130 + int(20 * r), 115), shade)
        pygame.draw.ellipse(s, g, (x - m(0.9), y - m(0.9), m(1.8) + 1, m(1.0) + 1))
        pygame.draw.ellipse(s, lighter(g, 1.05, 12), (x - m(0.5), y - m(0.85), m(0.6) + 1, m(0.3) + 1))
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
    vid = BASE.get(vid, vid)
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
    elif vid == "muscle":
        R(s, tyre, (28, 138, 56, 26), border_radius=5); R(s, tyre, (196, 138, 56, 26), border_radius=5)
        P(s, dark, [(76, 104), (204, 104), (186, 64), (94, 64)])
        P(s, glass, [(86, 100), (194, 100), (180, 70), (100, 70)])
        R(s, col, (16, 100, 248, 52), border_radius=10)
        R(s, (245, 245, 245), (118, 64, 14, 88)); R(s, (245, 245, 245), (148, 64, 14, 88))
        R(s, lamp, (24, 110, 70, 12), border_radius=3); R(s, lamp, (186, 110, 70, 12), border_radius=3)
        R(s, (160, 160, 165), (14, 144, 252, 8), border_radius=3)
    elif vid == "rally":
        R(s, tyre, (36, 136, 48, 26), border_radius=5); R(s, tyre, (196, 136, 48, 26), border_radius=5)
        P(s, dark, [(64, 96), (216, 96), (196, 48), (84, 48)])
        P(s, glass, [(76, 91), (204, 91), (188, 55), (92, 55)])
        R(s, col, (28, 94, 224, 56), border_radius=12)
        R(s, (250, 250, 250), (28, 116, 224, 8))
        R(s, (25, 25, 25), (40, 38, 200, 10), border_radius=3)
        R(s, (25, 25, 25), (56, 44, 8, 16)); R(s, (25, 25, 25), (216, 44, 8, 16))
        R(s, lamp, (36, 102, 40, 12), border_radius=3); R(s, lamp, (204, 102, 40, 12), border_radius=3)
        pygame.draw.circle(s, (250, 250, 250), (140, 132), 13)
        R(s, (25, 25, 25), (136, 124, 8, 16))
    elif vid == "monster":
        R(s, tyre, (6, 86, 74, 82), border_radius=16); R(s, tyre, (200, 86, 74, 82), border_radius=16)
        for tx in (12, 206):
            for ty in range(92, 162, 12):
                R(s, (40, 40, 44), (tx, ty, 62, 4))
        R(s, (70, 70, 76), (70, 96, 140, 10))
        P(s, dark, [(78, 64), (202, 64), (190, 18), (90, 18)])
        P(s, glass, [(88, 60), (192, 60), (182, 25), (98, 25)])
        R(s, col, (36, 60, 208, 44), border_radius=8)
        R(s, lamp, (40, 66, 18, 30), border_radius=3); R(s, lamp, (222, 66, 18, 30), border_radius=3)
        R(s, (230, 230, 60), (90, 72, 100, 8), border_radius=3)
    elif vid == "supercar":
        R(s, tyre, (24, 142, 60, 22), border_radius=5); R(s, tyre, (196, 142, 60, 22), border_radius=5)
        P(s, dark, [(90, 118), (190, 118), (172, 88), (108, 88)])
        P(s, glass, [(98, 114), (182, 114), (168, 93), (112, 93)])
        P(s, col, [(10, 156), (270, 156), (256, 114), (24, 114)])
        R(s, (25, 25, 25), (20, 98, 240, 7), border_radius=3)
        R(s, (25, 25, 25), (40, 104, 6, 12)); R(s, (25, 25, 25), (234, 104, 6, 12))
        R(s, lamp, (30, 122, 220, 6), border_radius=3)
        R(s, (30, 30, 30), (100, 136, 80, 14), border_radius=4)
        for x, y in EXHAUST["supercar"]:
            pygame.draw.circle(s, (150, 150, 155), (x, y - 2), 5)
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
        self.booms = []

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
        pal = PALETTE["night" if night else (theme if theme in PALETTE else "day")]
        for i in range(14):
            t = i / 13
            c = tuple(int(pal["sky_top"][k] + (pal["sky_bot"][k] - pal["sky_top"][k]) * t) for k in range(3))
            pygame.draw.rect(s, c, (0, int(i * HORIZON / 14), VW, HORIZON // 14 + 2))
        if night:
            for x, y, r in self.stars:
                pygame.draw.circle(s, (230, 230, 255), (x, y), r)
            pygame.draw.circle(s, (240, 240, 220), (660, 110), 28)
        else:
            if theme == "mountain":
                peaks = [(-100, HORIZON), (60, HORIZON - 150), (200, HORIZON - 60), (330, HORIZON - 190),
                         (480, HORIZON - 80), (640, HORIZON - 170), (800, HORIZON - 70), (960, HORIZON - 160),
                         (1100, HORIZON)]
                pygame.draw.polygon(s, (130, 140, 155), peaks)
                for (x0, y0), (x1, y1), (x2, y2) in zip(peaks, peaks[1:], peaks[2:]):
                    if y1 < y0 and y1 < y2 and HORIZON - y1 > 120:
                        pygame.draw.polygon(s, (245, 248, 252), [(x1, y1), (x1 - 28, y1 + 34), (x1 + 28, y1 + 34)])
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
            elif ob["type"] == "bomb":
                r = max(2, int(0.32 * sc))
                cy = int(y - 0.35 * sc)
                pygame.draw.circle(s, (25, 25, 30), (int(x), cy), r)
                if r > 5:
                    pygame.draw.circle(s, (90, 90, 100), (int(x - r * 0.35), int(cy - r * 0.35)), max(1, r // 4))
                    pygame.draw.line(s, (160, 120, 60), (x + r * 0.5, cy - r * 0.8), (x + r * 0.9, cy - r * 1.3),
                                     max(1, r // 6))
                spark = (255, 230, 80) if pulse > 0.5 else (255, 120, 30)
                pygame.draw.circle(s, spark, (int(x + r * 0.9), int(cy - r * 1.3)), max(1, int(r * 0.25)))
            elif ob["type"] == "target":
                r = max(2, int(0.42 * sc))
                cy = int(y - 1.4 * sc)
                pygame.draw.line(s, (90, 90, 95), (x, y), (x, cy), max(1, int(0.05 * sc)))
                for k, col in enumerate(((230, 30, 30), (250, 250, 250), (230, 30, 30), (250, 250, 250))):
                    pygame.draw.circle(s, col, (int(x), cy), max(1, int(r * (1 - k * 0.24))))
            elif ob["type"] == "puppy":
                if ob["state"] != "waiting":
                    draw_puppy(s, x, y, min(sc * 2.4, 200), ob["dir"], self.game.now, ob["state"] != "sit", ob["colour"])
            else:
                r = 0.32 * sc * (0.9 + 0.2 * pulse)
                cy = y - 0.8 * sc
                pts_d = [(x, cy - r), (x + r, cy), (x, cy + r), (x - r, cy)]
                pygame.draw.polygon(s, CYAN, pts_d)
                pygame.draw.polygon(s, (255, 255, 255), pts_d, max(1, int(r / 6)))
        for r in sorted(getattr(self.game, "rivals", []) if objects else [], key=lambda r: -r["z"]):
            dist = (r["z"] - z) * 0.6
            if near_d < dist < D and not r["done"]:
                p = project(dist, r["x"])
                if p:
                    w = max(6, int(p[2] * 2.4))
                    spr = pygame.transform.smoothscale(self.sprite(r["vid"], r["stun"] > 0, night), (w, int(w * 170 / 280)))
                    s.blit(spr, spr.get_rect(midbottom=(int(p[0]), int(p[1]))))
                    if w > 40:
                        self.text(s, r["name"], self.f_small, (255, 255, 255), (int(p[0]), int(p[1] - w * 0.7)), center=True)
        for b in self.booms:
            dist = (b[0] - z) * 0.6
            if near_d < dist < D:
                p = project(dist, b[1])
                if p:
                    k = b[2] / 0.6
                    rr = max(3, int(p[2] * 3.0 * (1.2 - k)))
                    pygame.draw.circle(s, (255, 200, 60), (int(p[0]), int(p[1] - p[2])), rr)
                    pygame.draw.circle(s, (255, 90, 20), (int(p[0]), int(p[1] - p[2])), max(1, int(rr * 0.6)))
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
                for ex, ey in EXHAUST.get(BASE.get(vid, vid), []):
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
            for ex, ey in EXHAUST.get(BASE.get(vid, vid), []) or [(140, 150)]:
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
        if gs.get("nitrous", 0) > 0:
            for ex, ey in EXHAUST.get(BASE.get(vid, vid), []) or [(140, 150)]:
                fx, fy = r.left + ex, r.top + ey
                ln = random.uniform(30, 52)
                pygame.draw.polygon(s, (60, 120, 255), [(fx - 9, fy), (fx + 9, fy), (fx, fy + ln)])
                pygame.draw.polygon(s, (190, 230, 255), [(fx - 4, fy), (fx + 4, fy), (fx, fy + ln * 0.6)])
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
        for b in self.booms:
            b[2] -= dt
        self.booms = [b for b in self.booms if b[2] > 0]
        if st == "range":
            self.range(s, dt)
        elif st in driving_states:
            night = bool(g.stage.get("night"))
            gs = g.g
            finish = g.stage["len"] - g.car["z"]
            self.scene(s, g.car["z"], g.car["x"], g.curve_at, night, g.objects, finish, dt,
                       theme=g.stage.get("theme", "forest"), segs=g.road)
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
            if st in ("driving", "range"):
                y = VH // 2 - 60 - n * 60 - int((1.2 - p[2]) * 50)
                self.text(s, p[0], self.f_big, p[1], (VW // 2, y), center=True)
        if st == "range" and g.rng["done"]:
            box = pygame.Rect(120, 90, VW - 240, 300)
            self.panel(s, box, 200)
            self.text(s, "Time is up!", self.f_big, (120, 255, 140), (VW // 2, box.y + 40), center=True)
            ly = box.y + 80
            for line in self.wrap(g.speech.last, self.f_small, box.w - 40)[:8]:
                self.text(s, line, self.f_small, (255, 255, 255), (box.x + 20, ly))
                ly += 28
        if st in ("countdown",):
            n = 3 - g.cd_beeps
            self.text(s, str(n) if n > 0 else "GO!", self.f_huge, YELLOW, (VW // 2, VH // 2 - 40), center=True)
        elif st == "driving" and getattr(g, "cd_t", 0) and g.g["time"] < 0.8:
            self.text(s, "GO!", self.f_huge, YELLOW, (VW // 2, VH // 2 - 40), center=True)
        if st == "paused":
            self.text(s, "Paused", self.f_huge, (255, 255, 255), (VW // 2, VH // 2 - 40), center=True)

        self.touch_bar(s)
        self.naming_box(s)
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
        title = g.title + (f"  {gs['time']:.1f}s" if g.trial else "")
        self.text(s, title, self.f_med, YELLOW, (VW // 2, 18), center=True)
        frac = clamp(car["z"] / st["len"], 0, 1)
        bar = pygame.Rect(VW // 2 - 160, 40, 320, 12)
        pygame.draw.rect(s, (70, 70, 70), bar, border_radius=6)
        pygame.draw.rect(s, (90, 220, 110), (bar.x, bar.y, int(bar.w * frac), bar.h), border_radius=6)
        pygame.draw.rect(s, (255, 255, 255), bar, 1, border_radius=6)
        self.text(s, f"Cash {g.progress['cash']}", self.f_med, (120, 255, 140), (VW - 270, 6))
        info = f"Coins {gs['coins']}  Pups {gs['puppies']}"
        if st["cones"]:
            info += f"  Cones {gs['cones']}"
        if st.get("targets"):
            info += f"  Hits {gs['targets']}"
        if g.rivals:
            info = f"Pos {gs['pos']}/{len(g.rivals) + 1 - sum(1 for r in g.rivals if r['wrecked'])}  " + info
            if g.fight:
                info = f"HP {gs['hp']}  " + info
        if g.time_limit:
            info += f"  {max(0, round(g.time_limit - gs['time']))}s"
        self.text(s, info, self.f_small, (255, 255, 255), (VW - 270, 38))
        y = 74
        icons = [(POWERUPS[k][0], f" {math.ceil(gs[k])}s") for k in ("magnet", "turbo", "autopilot") if gs[k] > 0]
        if gs["shield"]:
            icons.append(("Shield", ""))
        if gs["nitrous"] > 0:
            icons.append(("NITROUS", f" {math.ceil(gs['nitrous'])}s"))
        if gs["bottles"]:
            icons.append(("Nitrous bottles", f" {gs['bottles']}"))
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
            title = g.result_title
            self.text(s, title, self.f_big, (120, 255, 140) if g.result_ok else (255, 140, 120),
                      (VW // 2, box.y + 40), center=True)
            ly = box.y + 80
            for line in self.wrap(g.speech.last, self.f_small, box.w - 40)[:8]:
                self.text(s, line, self.f_small, (255, 255, 255), (box.x + 20, ly))
                ly += 28

    def range(self, s, dt):
        """The shooting range: targets standing in a field, and your aim."""
        g = self.game
        r = g.rng
        self.scene(s, 0.0, 0.0, lambda zz: 0.0, False, dt=dt, theme="farm")
        cx = VW / 2
        for t in r["targets"]:
            x = cx + t["x"] * 380
            y = HORIZON + 120
            col = (25, 25, 30) if t["bomb"] else None
            pygame.draw.line(s, (90, 90, 95), (x, y + 60), (x, y), 4)
            if col:
                pygame.draw.circle(s, col, (int(x), y), 26)
                pygame.draw.circle(s, (255, 200, 60), (int(x + 22), y - 26), 6)
            else:
                for k, c in enumerate(((230, 30, 30), (250, 250, 250), (230, 30, 30), (250, 250, 250))):
                    pygame.draw.circle(s, c, (int(x), y), int(34 * (1 - k * 0.24)))
        ax = cx + r["aim"] * 380
        ay = HORIZON + 120
        lock = (90, 255, 120) if g.range_locked() else (255, 255, 255)
        pygame.draw.circle(s, lock, (int(ax), ay), 44, 3)
        pygame.draw.line(s, lock, (ax - 60, ay), (ax + 60, ay), 3)
        pygame.draw.line(s, lock, (ax, ay - 60), (ax, ay + 60), 3)
        top = pygame.Rect(0, 0, VW, 64)
        self.panel(s, top, 150)
        self.text(s, "Shooting range", self.f_med, YELLOW, (VW // 2, 18), center=True)
        self.text(s, f"Score {r['score']}", self.f_big, (255, 255, 255), (16, 8))
        self.text(s, f"{max(0, math.ceil(RANGE_SECS - r['time']))}s", self.f_big, (255, 255, 255), (VW - 120, 8))
        self.text(s, f"Best {self.game.progress['range_best']}", self.f_small, (200, 200, 200), (VW // 2 - 40, 40))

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
        self.item_rects = []
        for idx in range(first, min(len(m.items), first + show)):
            label = m.items[idx].text.split(". ")[0].rstrip(".")
            if self.f_med.size(label)[0] > box.w - 40:
                while self.f_med.size(label + "...")[0] > box.w - 40:
                    label = label[:-1]
                label += "..."
            r = pygame.Rect(box.x + 10, y - 2, box.w - 20, 34)
            self.item_rects.append((r, idx))
            if idx == m.i:
                pygame.draw.rect(s, YELLOW, r, border_radius=6)
                self.text(s, label, self.f_med, (0, 0, 0), (r.x + 10, y + 2), shadow=False)
            else:
                self.text(s, label, self.f_med, (235, 235, 235), (r.x + 10, y + 2))
            y += 36
        if len(m.items) > show:
            self.text(s, f"{m.i + 1} of {len(m.items)}", self.f_small, (200, 200, 200), (box.right - 110, box.bottom - 28))

    def touch_bar(self, s):
        """Buttons along the bottom in Phone mode, and the joystick under your finger."""
        g = self.game
        self.button_rects = []
        buttons = g.touch_buttons()
        t = g.finger
        if t and g.phone() and g.state != "menu" and g.settings["touch_steer"] == "joystick":
            kx = t["x0"] + clamp(t["x"] - t["x0"], -70, 70)
            ky = t["y0"] + clamp(t["y"] - t["y0"], -70, 70)
            pygame.draw.circle(s, (255, 255, 255), (int(t["x0"]), int(t["y0"])), 70, 3)
            pygame.draw.circle(s, YELLOW, (int(kx), int(ky)), 28)
        if not buttons:
            return
        w = VW / len(buttons)
        for i, (label, what) in enumerate(buttons):
            r = pygame.Rect(int(i * w) + 3, VH - 58, int(w) - 6, 54)
            pressed = g.button_hold in ("brake",) and what == "brake"
            self.panel(s, r, 230 if pressed else 170)
            font = self.f_small if self.f_small.size(label)[0] < r.w - 8 else pygame.font.Font(None, 22)
            self.text(s, label, font, YELLOW if pressed else (255, 255, 255), r.center, center=True)
            self.button_rects.append((r, label, what))

    def naming_box(self, s):
        nm = self.game.naming
        if not nm:
            return
        box = pygame.Rect(150, 200, VW - 300, 120)
        self.panel(s, box, 220)
        self.text(s, "Type a name, then press Enter", self.f_med, YELLOW, (box.centerx, box.y + 30), center=True)
        self.text(s, nm["text"] + "_", self.f_big, (255, 255, 255), (box.centerx, box.y + 80), center=True)

    def speech_bar(self, s):
        msg = self.game.speech.last
        g = self.game
        if not msg or g.state == "result" or (g.state == "range" and g.rng["done"]):
            return
        lines = self.wrap(msg, self.f_small, VW - 40)[-3:]
        h = 14 + 28 * len(lines)
        bottom = VH - 62 if g.touch_buttons() else VH
        box = pygame.Rect(0, bottom - h, VW, h)
        self.panel(s, box, 190)
        y = box.y + 8
        for line in lines:
            self.text(s, line, self.f_small, (255, 255, 255), (20, y))
            y += 28

    def to_view(self, pos):
        """Turn a point in the window into a point on the game picture."""
        k, ox, oy = getattr(self, "place", (1.0, 0, 0))
        return (pos[0] - ox) / k, (pos[1] - oy) / k

    def present(self):
        scr = self.game.screen
        w, h = scr.get_size()
        sx, sy = 0, 0
        if self.shake > 0:
            self.shake -= 1 / 60
            sx, sy = random.randint(-8, 8), random.randint(-8, 8)
        if (w, h) == (VW, VH):
            self.place = (1.0, 0, 0)
            scr.fill((0, 0, 0))
            scr.blit(self.surf, (sx, sy))
        else:
            k = min(w / VW, h / VH)
            size = (max(1, int(VW * k)), max(1, int(VH * k)))
            self.place = (k, (w - size[0]) // 2, (h - size[1]) // 2)
            img = pygame.transform.smoothscale(self.surf, size)
            scr.fill((0, 0, 0))
            scr.blit(img, ((w - size[0]) // 2 + sx, (h - size[1]) // 2 + sy))
        pygame.display.flip()


# ---------------------------------------------------------------- the game
class Game:
    def __init__(self):
        self.settings = load_settings()
        self.profiles = load_profiles()
        self.progress = load_progress(self.profiles["active"])
        self.event = None
        self.level = None
        self.fight = False
        self.rivals = []
        self.naming = None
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
        self.speech = Speech(self.speech_voice(), self.settings["rate"])
        self.audio = Audio(self.settings["volume"])
        self.audio.echo = self.settings["echo"] == "on"
        self.audio.engine.configure(self.engine_spec())
        self.running = True
        self.state = "menu"
        self.quit_armed = 0.0
        self.now = 0.0
        self.preview = None
        self.stage_i = 0
        self.stage = STAGES[0]
        self.result_ok = False
        self.result_title = ""
        self.trial = False
        self.rng = None
        self.title = APP
        self.menus = [Menu("Main menu", self.main_items)]
        if self.settings["ask_device"] == "on":
            self.menus.append(Menu("Where are you playing?", self.launch_items))
        self.finger = None
        self.fingers = set()
        self.pad = dict(x=0.0, gas=False, brake=False, hat=0, hatv=0)
        self.pads = {}
        self.button_hold = None
        try:
            from pygame._sdl2 import controller
            controller.init()
            self.controller = controller
            for i in range(controller.get_count()):
                self.pads[i] = controller.Controller(i)
        except Exception as e:  # no game controller support: keyboard and touch still work
            print("Game controllers are not available:", e, file=sys.stderr)
            self.controller = None

    # --- helpers
    def say(self, text):
        self.speech.say(text)

    def vehicle(self, vid=None):
        return VEHICLE[vid or self.progress["vehicle"]]

    def levels(self, vid=None):
        vid = vid or self.progress["vehicle"]
        lv = self.progress["upgrades"].get(vid, {})
        return {k: int(lv.get(k, 0)) for k, _, _ in UPGRADES}

    def mods_on(self, vid=None):
        """The mods put on a vehicle right now."""
        vid = vid or self.progress["vehicle"]
        return [m for m, state in self.progress["mods"].get(vid, {}).items() if state == "on" and m in MOD]

    def car_stats(self):
        v, lv = self.vehicle(), self.levels()
        on = self.mods_on()
        add = {k: sum(MOD[m].get(k, 0) for m in on) for k in ("top", "accel", "steer", "tough")}
        return dict(top=v["top"] * (1 + 0.06 * lv["engine"]) * (1 + add["top"]),
                    accel=v["accel"] * (1 + 0.2 * lv["engine"]) * (1 + add["accel"]),
                    steer=v["steer"] * (1 + 0.1 * lv["steering"]) * (1 + add["steer"]),
                    grip=v["grip"] * (1 + 0.12 * lv["tires"]),
                    tough=v["tough"] * (1 + 0.25 * lv["bumper"]) * (1 + add["tough"]),
                    brake=1.6 if "brakes" in on else 1.0, offroad=1.6 if "suspension" in on else 1.0,
                    shift=0.08 if "gearbox" in on else 0.18, armor="armor" in on,
                    turbo="turbo" in on, supercharger="supercharger" in on, exhaust="exhaust" in on,
                    loud=(1.15 if "big_engine" in on else 1.0) * (1.3 if "exhaust" in on else 1.0))

    def engine_spec(self, vid=None):
        """The engine with its mods: a bigger engine sounds deeper and lumpier."""
        vid = vid or self.progress["vehicle"]
        spec = dict(VEHICLE[vid]["engine"])
        if spec["kind"] == "piston" and "big_engine" in self.mods_on(vid):
            spec["res"] = spec.get("res", 150) * 0.85
            spec["uneven"] = spec["uneven"] + 0.1
        return spec

    def save(self):
        _save(progress_path(self.profiles["active"]), self.progress)

    def speech_voice(self):
        """With self voicing off, the screen reader speaks for the game: Speech Dispatcher with the
        screen reader's voice on Linux, NVDA on Windows (or the Windows voice when NVDA is not running)."""
        return self.settings["voice"] if self.settings["self_voicing"] == "on" else "reader"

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
        ] + ([Item(f"Choose stage: {s + 1}, {STAGES[s]['name']}. Tap again for the next stage.",
                    enter=self.next_stage_choice)] if self.phone() else []) + [
            Item(f"Levels: {LEVELS} levels. You have passed {p['level']}. Next up is level "
                 f"{min(LEVELS, p['level'] + 1)}.", enter=lambda: self.open(Menu("Levels", self.level_items))),
            Item("Time trials. Race a stage you have passed against the clock, for medals and cash.",
                 enter=lambda: self.open(Menu("Time trials", self.trial_items))),
            Item(f"Shooting range. Your best score is {p['range_best']}.", enter=self.setup_range),
            Item(f"Difficulty: {self.choice_label('difficulty')}. Left and Right arrows change it.",
                 enter=lambda: self.change_setting("difficulty", 1),
                 change=lambda step: self.change_setting("difficulty", step)),
            Item(f"Garage. You are driving the {self.vehicle()['name']}.",
                 enter=lambda: self.open(Menu("Garage", self.garage_items))),
            Item(f"Shop. You have {p['cash']} cash.", enter=lambda: self.open(Menu("Shop", self.shop_items))),
            Item(f"Upgrades for the {self.vehicle()['name']}.",
                 enter=lambda: self.open(Menu("Upgrades", self.upgrade_items))),
            Item(f"Mods for the {self.vehicle()['name']}: bigger engine, turbo, exhaust and more. "
                 f"{len(self.mods_on())} on.", enter=lambda: self.open(Menu("Mods", self.mod_items))),
            Item(f"Career, {self.career_done_count()} of {sum(len(c['events']) for c in CAREER)} events done.",
                 enter=lambda: self.open(Menu("Career", self.career_items))),
            Item("Straightaway challenges: reach a speed, or collect coins, on a long straight road.",
                 enter=lambda: self.open(Menu("Straightaway challenges", self.straight_items))),
            Item(f"Missions, {len(p['missions'])} of {len(MISSIONS)} done.",
                 enter=lambda: self.open(Menu("Missions", self.mission_items))),
            Item(f"Achievements, {n_ach} of {len(ACHIEVEMENTS)}.",
                 enter=lambda: self.open(Menu("Achievements", self.achievement_items))),
            Item(f"Profiles. You are playing as {self.profile_name()}.",
                 enter=lambda: self.open(Menu("Profiles", self.profile_items))),
            Item("Settings", enter=lambda: self.open(Menu("Settings", self.settings_items))),
            Item("How to play", enter=lambda: self.open(Menu("How to play", self.help_items), quiet_title=True)),
            Item("Quit", enter=self.quit),
        ]

    # --- profiles
    def profile_name(self, slot=None):
        return self.profiles["names"].get(slot or self.profiles["active"], "Driver")

    def profile_items(self):
        items = [Item(f"Profiles. Up to {MAX_PROFILES} people can each have their own cash, vehicles and progress.")]
        for n in range(1, MAX_PROFILES + 1):
            name = self.profiles["names"].get(n)
            if not name:
                items.append(Item(f"Slot {n}: empty. Choose it to make a new profile.",
                                  enter=lambda n=n: self.new_profile(n)))
                continue
            p = self.progress if n == self.profiles["active"] else load_progress(n)
            now = " Playing now." if n == self.profiles["active"] else ""
            items.append(Item(f"Slot {n}: {name}. {p['cash']} cash, {len(p['owned'])} vehicles, "
                              f"{len(p['achievements'])} achievements.{now}",
                              enter=lambda n=n: self.open(Menu(f"Slot {n}", lambda n=n: self.slot_items(n)))))
        return items

    def slot_items(self, n):
        name = self.profiles["names"].get(n, "")
        items = []
        if n != self.profiles["active"]:
            items.append(Item(f"Play as {name}.", enter=lambda: self.switch_profile(n)))
        if self.phone():
            items.append(Item("Rename: plug in a keyboard to type a new name."))
        else:
            items.append(Item(f"Rename {name}. Type a new name, then press Enter.", enter=lambda: self.start_naming(n)))
        if n == self.profiles["active"]:
            items.append(Item("You are playing as this profile, so it cannot be deleted. Switch to another one first."))
        else:
            items.append(Item(f"Delete {name}. Choose it twice to delete.", enter=lambda: self.delete_profile(n)))
        return items

    def new_profile(self, n):
        self.profiles["names"][n] = f"Driver {n}"
        _save(progress_path(n), json.loads(json.dumps(PROGRESS)))
        save_profiles(self.profiles)
        self.switch_profile(n, quiet=True)
        if self.phone():
            self.say(f"New profile in slot {n}, Driver {n}. You are playing as Driver {n}. Main menu.")
            self.menus = self.menus[:1]
        else:
            self.start_naming(n, new=True)

    def switch_profile(self, n, quiet=False):
        self.save()
        self.profiles["active"] = n
        save_profiles(self.profiles)
        self.progress = load_progress(n)
        self.audio.engine.configure(self.engine_spec())
        if not quiet:
            self.audio.cash()
            self.menus = self.menus[:1]
            self.menus[0].refresh()
            self.say(f"You are playing as {self.profile_name()}, with {self.progress['cash']} cash. Main menu. "
                     f"{self.menus[0].item.text}")

    def delete_profile(self, n):
        if getattr(self, "delete_armed", None) != n:
            self.delete_armed = n
            self.say(f"Choose it again to delete {self.profile_name(n)} and all their progress.")
            return
        self.delete_armed = None
        name = self.profiles["names"].pop(n, "")
        save_profiles(self.profiles)
        try:
            os.remove(progress_path(n))
        except OSError:
            pass
        self.audio.denied()
        self.back()
        self.menus[-1].refresh()
        self.say(f"{name} is deleted. {self.menus[-1].item.text}")

    def start_naming(self, n, new=False):
        self.naming = dict(slot=n, text="", new=new)
        pygame.key.start_text_input()
        self.say(("New profile. " if new else "") + "Type a name, then press Enter. Escape keeps "
                 f"{self.profile_name(n)}.")

    def naming_key(self, k):
        nm = self.naming
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if nm["text"].strip():
                self.profiles["names"][nm["slot"]] = nm["text"].strip()[:30]
                save_profiles(self.profiles)
            self.naming = None
            pygame.key.stop_text_input()
            self.menus = self.menus[:1]
            self.menus[0].refresh()
            self.say(f"The profile is called {self.profile_name(nm['slot'])}. Main menu. {self.menus[0].item.text}")
        elif k == pygame.K_ESCAPE:
            self.naming = None
            pygame.key.stop_text_input()
            self.menus = self.menus[:1]
            self.menus[0].refresh()
            self.say(f"Kept the name {self.profile_name(nm['slot'])}. Main menu. {self.menus[0].item.text}")
        elif k == pygame.K_BACKSPACE:
            if nm["text"]:
                gone = nm["text"][-1]
                nm["text"] = nm["text"][:-1]
                self.say(f"{gone} deleted")
        elif k in (pygame.K_UP, pygame.K_DOWN):
            self.say(nm["text"] or "Nothing typed yet.")

    def naming_text(self, text):
        nm = self.naming
        if len(nm["text"]) < 30:
            nm["text"] += text
            self.say("space" if text == " " else text)

    # --- mods
    def mod_items(self):
        v, p = self.vehicle(), self.progress
        have = p["mods"].get(v["id"], {})
        items = [Item(f"Mods for the {v['name']}. You have {p['cash']} cash. Buy a part once, then put it on or "
                      "take it off for free.")]
        electric = v["engine"]["kind"] == "electric"
        for m in MODS:
            state = have.get(m["id"])
            if m.get("engine") and electric:
                items.append(Item(f"{m['name']}: not for electric vehicles."))
                continue
            if state == "on":
                tail = "On. Choose it to take it off."
            elif state == "off":
                tail = "Off. Choose it to put it back on, for free."
            else:
                tail = f"{m['price']} cash."
            items.append(Item(f"{m['name']}, {tail} {m['desc']}", enter=lambda m=m: self.use_mod(m)))
        return items

    def use_mod(self, m):
        p, v = self.progress, self.vehicle()
        have = p["mods"].setdefault(v["id"], {})
        state = have.get(m["id"])
        if state is None:
            if p["cash"] < m["price"]:
                self.audio.denied()
                self.say(f"You need {m['price'] - p['cash']} more cash for the {m['name']}.")
                return
            p["cash"] -= m["price"]
            self.audio.cash()
            msg = f"You bought the {m['name']} and put it on the {v['name']}. You have {p['cash']} cash left."
            state = "off"
        else:
            msg = ""
        if state == "on":
            have[m["id"]] = "off"
            self.audio.kickstand()
            msg = msg or f"{m['name']} taken off."
        else:
            off = [o for o in MODS if m.get("group") and o.get("group") == m["group"] and o["id"] != m["id"]
                   and have.get(o["id"]) == "on"]
            for o in off:
                have[o["id"]] = "off"
            have[m["id"]] = "on"
            if not msg:
                self.audio.kickstand()
                msg = f"{m['name']} is on."
            if off:
                msg += f" The {off[0]['name']} came off, because you can only have one."
        self.audio.engine.configure(self.engine_spec())
        news = self.check_achievements()
        self.save()
        self.say(f"{msg} {news}".strip())

    # --- career
    def career_key(self, c, e):
        return f"{c}-{e}"

    def career_done_count(self):
        return sum(1 for k in self.progress["career"] if int(k.split("-")[0]) < len(CAREER))

    def chapter_open(self, c):
        return c == 0 or all(self.career_key(c - 1, e) in self.progress["career"]
                             for e in range(len(CAREER[c - 1]["events"])))

    def event_goal(self, ev):
        st = STAGES[ev["stage"]]["name"]
        k = ev["kind"]
        if k == "race":
            place = "first" if ev["place"] == 1 else f"in the top {ev['place']}"
            return (f"A race against {ev['rivals']} rivals on {st}. Finish {place}. You hear their engines around "
                    "you. Shoot a rival ahead of you with F to slow them down.")
        if k == "coins":
            return f"Collect {ev['target']} coins on {st}."
        if k == "clean":
            return f"Finish {st} without crashing or hitting a cone."
        if k == "shoot":
            return f"Shoot {ev['target']} targets or bombs on {st}."
        if k == "speed":
            need = {"boost": " with a turbocharger or supercharger on", "big_engine": " with the bigger engine on"}.get(
                ev.get("need"), "")
            return (f"Reach {ev['target']} kilometers an hour on the {st}{need}. Nitrous, turbo and mods help. "
                    "It ends the moment you reach it.")
        limit = self.medal_times(ev["stage"])[ev["target"]]
        return f"Finish {st} in {limit:.0f} seconds or less."

    def level_open(self):
        return min(LEVELS, self.progress["level"] + 1)

    def level_items(self):
        n = min(self.settings["level_pick"], self.level_open())
        st = level_stage(n)
        done = " Passed." if n <= self.progress["level"] else ""
        steer = "Tap the items below to choose another level." if self.phone() else \
            "Left and Right arrows choose the level."
        items = [Item(f"Play level {n}, {st['name'].split(': ', 1)[1]}.{done} {st['goal']} {steer}",
                      enter=lambda: self.setup_level(min(self.settings["level_pick"], self.level_open())),
                      change=lambda step: self.pick_level(self.settings["level_pick"] + step))]
        for label, step in (("Up 1 level", 1), ("Down 1 level", -1), ("Up 10 levels", 10), ("Down 10 levels", -10),
                            ("Up 100 levels", 100), ("Down 100 levels", -100)):
            items.append(Item(label, enter=lambda step=step: self.pick_level(self.settings["level_pick"] + step, True)))
        items.append(Item(f"Go to level {self.level_open()}, the highest open level.",
                          enter=lambda: self.pick_level(self.level_open(), True)))
        items.append(Item("Go to level 1.", enter=lambda: self.pick_level(1, True)))
        return items

    def pick_level(self, n, speak=False):
        top = self.level_open()
        if n > top:
            self.audio.denied()
            n = top
            note = f"Levels above {top} are locked until you pass level {top}. "
        else:
            note = ""
        n = max(1, n)
        self.settings["level_pick"] = n
        _save(config_path(), self.settings)
        if speak:
            st = level_stage(n)
            self.say(f"{note}Level {n}, {st['name'].split(': ', 1)[1]}. {st['goal']}")
        elif note:
            self.say(note)

    def straight_items(self):
        done = sum(self.career_key(STRAIGHT_C, e) in self.progress["career"] for e in range(len(STRAIGHT_EVENTS)))
        items = [Item(f"Straightaway challenges: {done} of {len(STRAIGHT_EVENTS)} done. A long, straight road with "
                      "no curves, cones or bombs.")]
        for e, ev in enumerate(STRAIGHT_EVENTS):
            got = self.career_key(STRAIGHT_C, e) in self.progress["career"]
            pay = f"Done. Playing again pays {ev['cash'] // 4} cash." if got else f"Pays {ev['cash']} cash."
            items.append(Item(f"{ev['name']}. {self.event_goal(ev)} {pay}", enter=lambda e=e: self.start_challenge(e)))
        return items

    def start_challenge(self, e):
        ev = STRAIGHT_EVENTS[e]
        need = ev.get("need")
        on = self.mods_on()
        if need == "boost" and not ("turbo" in on or "supercharger" in on):
            self.audio.denied()
            self.say(f"{ev['name']} needs a turbocharger or supercharger on your {self.vehicle()['name']}. "
                     "Buy one in Mods on the main menu.")
            return
        if need == "big_engine" and "big_engine" not in on:
            self.audio.denied()
            self.say(f"{ev['name']} needs the bigger engine on your {self.vehicle()['name']}. "
                     "Buy it in Mods on the main menu.")
            return
        self.setup_stage(STRAIGHT, event=(STRAIGHT_C, e))

    def career_items(self):
        items = [Item("Career. Win every event in a chapter to open the next one and win a big bonus.")]
        for c, ch in enumerate(CAREER):
            done = sum(self.career_key(c, e) in self.progress["career"] for e in range(len(ch["events"])))
            if not self.chapter_open(c):
                items.append(Item(f"Chapter {c + 1}, {ch['name']}. Locked: finish chapter {c} first.",
                                  enter=lambda c=c: self.say(f"Finish every event in chapter {c} first.")))
                continue
            items.append(Item(f"Chapter {c + 1}, {ch['name']}. {done} of {len(ch['events'])} events done. "
                              f"Finishing it pays a {ch['bonus']} cash bonus.",
                              enter=lambda c=c: self.open(Menu(f"Chapter {c + 1}, {CAREER[c]['name']}",
                                                               lambda c=c: self.chapter_items(c)))))
        return items

    def chapter_items(self, c):
        items = []
        for e, ev in enumerate(CAREER[c]["events"]):
            done = self.career_key(c, e) in self.progress["career"]
            pay = f"Pays {ev['cash']} cash." if not done else f"Done. Playing again pays {ev['cash'] // 4} cash."
            items.append(Item(f"Event {e + 1}, {ev['name']}. {self.event_goal(ev)} {pay}",
                              enter=lambda e=e: self.setup_stage(CAREER[c]["events"][e]["stage"], event=(c, e))))
        return items

    # --- missions
    def mission_items(self):
        have = self.progress["missions"]
        items = [Item(f"Missions: {len(have)} of {len(MISSIONS)} done. Each one pays cash once.")]
        for mid, name, desc, cash in MISSIONS:
            items.append(Item(f"{'Done' if mid in have else 'To do'}: {name}. {desc} Pays {cash} cash."))
        return items

    def check_missions(self, result=None):
        p = self.progress
        r = result or {}
        g = self.g if result is not None and hasattr(self, "g") else {}
        st_i = r.get("stage_i")
        golds = sum(1 for v in p["trials"].values() if v.get("medal") == "gold")
        installed = sum(1 for mods in p["mods"].values() for state in mods.values() if state == "on")
        rookie = all(self.career_key(0, e) in p["career"] for e in range(len(CAREER[0]["events"])))
        tests = {
            "coin_collector": g.get("coins", 0) >= 8,
            "bomb_disposal": g.get("bombs_shot", 0) >= 4,
            "sharp_eye": g.get("targets", 0) >= 8,
            "speed_trap": p["top_kmh"] >= 180,
            "nitro_junkie": g.get("nitros", 0) >= 3,
            "puppy_pal": g.get("puppies", 0) >= 3,
            "flawless_finale": r.get("ok") and st_i == 9 and g.get("crashes", 1) == 0,
            "first_win": p["career_wins"] >= 1,
            "podium_regular": p["podiums"] >= 5,
            "mechanic": installed >= 3,
            "gold_standard": golds >= 3,
            "marathon": p["distance"] >= 25000,
            "range_ace": p["range_best"] >= 20,
            "full_garage": len(p["owned"]) >= 8,
            "rookie_graduate": rookie,
        }
        new, cash = [], 0
        for mid, name, _, pay in MISSIONS:
            if tests.get(mid) and mid not in p["missions"]:
                p["missions"].append(mid)
                p["cash"] += pay
                cash += pay
                new.append(name)
        if not new:
            return ""
        word = "Mission" if len(new) == 1 else "Missions"
        return f"{word} done: {', '.join(new)}! Plus {cash} cash."

    def garage_items(self):
        items = []
        seated = self.settings["seated"] == "on"
        tap = "Tap again" if self.phone() else "Enter"
        for vid in self.progress["owned"]:
            v = VEHICLE[vid]
            on = "on" if vid == "motorcycle" else "in"
            if vid == self.progress["vehicle"]:
                if seated:
                    text = f"{v['name']}, you are {on} it. {tap} gets you {'off' if on == 'on' else 'out'}. {v['desc']}"
                else:
                    text = f"{v['name']}, you are standing next to it. {tap} gets you {on}. {v['desc']}"
                enter = self.garage_seat
            else:
                text = f"{v['name']}. {tap} gets you {on} it to drive it. {v['desc']}"
                enter = (lambda vid=vid: self.choose_vehicle(vid))
            items.append(Item(text, enter=enter, focus=lambda vid=vid: self.preview_engine(vid)))
        return items

    def get_in_sound(self, vid, delay=0.0):
        a = self.audio
        if vid == "motorcycle":
            a.seat(delay)
            a.kickstand(delay + 0.5)
        else:
            a.door_open(delay)
            a.seat(delay + 0.4)
            a.door_close(delay + 0.9)
            a.seatbelt(delay + 1.3)

    def get_out_sound(self, vid, delay=0.0):
        a = self.audio
        if vid == "motorcycle":
            a.kickstand(delay)
            a.seat(delay + 0.3)
        else:
            a.seatbelt(delay, buckle=False)
            a.door_open(delay + 0.3)
            a.door_close(delay + 1.0)

    def garage_seat(self):
        """Get in or out of the vehicle you drive, right there in the garage."""
        vid = self.progress["vehicle"]
        v = VEHICLE[vid]
        self.preview = None
        if self.settings["seated"] == "on":
            self.settings["seated"] = "off"
            self.get_out_sound(vid)
            self.say(f"You got {'off' if vid == 'motorcycle' else 'out of'} the {v['name']}. "
                     "Your next race starts with you standing next to it.")
        else:
            self.settings["seated"] = "on"
            self.get_in_sound(vid)
            self.say(f"You got {'on' if vid == 'motorcycle' else 'in'} the {v['name']}.")
        _save(config_path(), self.settings)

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

    def trial_key(self, i):
        return f"{self.settings['difficulty']}:{i}"

    def medal_times(self, i):
        """Medal times for a stage: how long it takes at the stage's own speed, times a factor."""
        st = STAGES[i]
        ideal = st["len"] / (st["kmh"] / 3.6 * DIFFICULTY[self.settings["difficulty"]]["speed"])
        return [round(ideal * f, 1) for _, _, f, _ in MEDALS]

    def trial_items(self):
        p = self.progress
        diff = self.choice_label("difficulty").split(",")[0]
        items = [Item(f"Time trials on {diff}. Beat the clock for a medal: gold pays 150 cash, silver 90 and bronze 50, "
                      f"more on harder difficulty. Beating your best time pays {NEW_BEST_CASH} more. "
                      "Nitrous and turbo help a lot.")]
        for i, st in enumerate(STAGES):
            if i not in p["passed"]:
                items.append(Item(f"Stage {i + 1}, {st['name']}. Locked: pass this stage first.",
                                  enter=lambda: self.say("Pass this stage first, then you can race it against the clock.")))
                continue
            gold, silver, bronze = self.medal_times(i)
            rec = p["trials"].get(self.trial_key(i))
            if rec:
                medal = "no medal" if rec["medal"] == "none" else rec["medal"]
                best = f" Your best is {rec['best']:.1f} seconds, {medal}."
            else:
                best = " Not raced yet."
            items.append(Item(f"Stage {i + 1}, {st['name']}.{best} Gold {gold:.0f}, silver {silver:.0f}, "
                              f"bronze {bronze:.0f} seconds.", enter=lambda i=i: self.setup_stage(i, trial=True)))
        return items

    def achievement_items(self):
        have = self.progress["achievements"]
        items = [Item(f"{len(have)} of {len(ACHIEVEMENTS)} achievements unlocked. Each one gives {ACHIEVEMENT_CASH} cash.")]
        for aid, name, desc in ACHIEVEMENTS:
            items.append(Item(f"{'Unlocked' if aid in have else 'Locked'}: {name}. {desc}"))
        return items

    def settings_items(self):
        items = []
        for key in ("self_voicing", "device", "ask_device", "touch_steer", "voice", "rate", "edge", "guide", "speed", "engine_vol", "volume", "echo",
                    "quick_start",
                    "rivals", "taunts", "cones", "bombs", "targets", "puppies", "nitrous_road", "aim_help"):
            ch = (lambda step, key=key: self.change_setting(key, step))
            items.append(Item(f"{SETTING_NAMES[key]}: {self.choice_label(key)}", enter=lambda ch=ch: ch(1), change=ch))
            if key == "edge":
                items.append(Item("Try the edge sound", enter=self.preview_edge))
        items.append(Item("Delete all progress on every profile, back to stage 1. Choose it twice.",
                          enter=self.delete_all_progress))
        items.append(Item("Back", enter=self.back))
        return items

    def delete_all_progress(self):
        """Every profile starts over: stage 1, no cash, only the Little Hatchback. Names and settings stay."""
        if not getattr(self, "reset_armed", False) or self.now > self.reset_until:
            self.reset_armed, self.reset_until = True, self.now + 8
            self.audio.denied()
            self.say("This deletes all progress on every profile: cash, vehicles, upgrades, mods, achievements, "
                     "missions, career, levels and best times. Everyone goes back to stage 1. "
                     "Choose it again to delete it all.")
            return
        self.reset_armed = False
        for n in self.profiles["names"]:
            _save(progress_path(n), json.loads(json.dumps(PROGRESS)))
        self.progress = load_progress(self.profiles["active"])
        self.settings.update(stage=0, level_pick=1, seated="on")
        _save(config_path(), self.settings)
        self.audio.engine.configure(self.engine_spec())
        self.audio.explosion(0.5)
        count = len(self.profiles["names"])
        self.say(f"All progress is deleted on {count} {'profile' if count == 1 else 'profiles'}. "
                 "Everyone starts again at stage 1 with the Little Hatchback.")

    def phone(self):
        return self.settings["device"] == "phone"

    def launch_items(self):
        return [Item("Phone. Touch controls: hold the left or right side of the screen to steer, and tap to start the "
                     "race and to shoot. You start in your vehicle with the engine running.",
                     enter=lambda: self.choose_device("phone")),
                Item("Computer. Keyboard controls: arrow keys steer, E gets in, I starts the engine, F shoots.",
                     enter=lambda: self.choose_device("computer"))]

    def choose_device(self, d):
        self.settings["device"] = d
        _save(config_path(), self.settings)
        self.menus = self.menus[:1]
        m = self.menus[0]
        m.refresh()
        self.audio.click()
        tip = (" Tap an item once to hear it, and again to choose it." if d == "phone" else "")
        self.say(f"{'Phone' if d == 'phone' else 'Computer'}. You can change this in Settings.{tip} Main menu. {m.item.text}")

    def help_items(self):
        return [Item(line) for line in HELP_LINES]

    # --- menu actions
    def open(self, menu, quiet_title=False):
        build = menu.build

        def with_back():   # every menu ends with Back, so touch players can always get out
            items = build()
            if not items or items[-1].text != "Back":
                items.append(Item("Back", enter=self.back))
            return items
        menu.build = with_back
        menu.items = with_back()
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
        self.trial = False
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

    def next_stage_choice(self):
        self.change_stage(1)
        st = self.settings["stage"]
        self.say(f"Stage {st + 1}, {STAGES[st]['name']}.")

    def change_stage(self, step):
        self.settings["stage"] = (self.settings["stage"] + step) % len(STAGES)
        _save(config_path(), self.settings)

    def change_setting(self, key, step):
        vals = [v for v, _ in CHOICES[key]]
        i = vals.index(self.settings[key]) if self.settings[key] in vals else 0
        self.settings[key] = vals[(i + step) % len(vals)]
        if key in ("rate", "voice", "self_voicing"):
            self.speech.configure(self.speech_voice(), self.settings["rate"])
        if key == "echo":
            self.audio.echo = self.settings["echo"] == "on"
            self.audio.door_close()
        if key == "volume":
            self.audio.master = self.settings["volume"]
            self.audio.tone(660, 0.2, 0.35, delay=0.1)
        _save(config_path(), self.settings)

    def choose_vehicle(self, vid):
        old = self.progress["vehicle"]
        self.preview = None
        self.audio.silence()
        delay = 0.0
        if self.settings["seated"] == "on":       # get out of the old one and walk over
            self.get_out_sound(old)
            delay = 1.4
        self.audio.footsteps(4, delay)
        self.get_in_sound(vid, delay + 1.9)
        self.progress["vehicle"] = vid
        self.settings["seated"] = "on"
        _save(config_path(), self.settings)
        self.save()
        self.audio.engine.configure(self.engine_spec())
        self.say(f"You got {'on' if vid == 'motorcycle' else 'in'} the {self.vehicle()['name']}. You are now driving it.")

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
        self.audio.engine.configure(self.engine_spec())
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
            "cone_dodger": fin and st is not None and st["cones"] > 0 and r.get("cones") == 0
                           and self.settings["cones"] == "on",
            "piggy_bank": p["total_coins"] >= 100,
            "power_up": p["powerups"] >= 1,
            "power_player": p["powerups"] >= 20,
            "new_wheels": len(p["owned"]) >= 2,
            "tuned_up": any(any(v.values()) for v in p["upgrades"].values()),
            "fully_loaded": any(all(v.get(k, 0) >= MAX_LEVEL for k, _, _ in UPGRADES) for v in p["upgrades"].values()),
            "collector": len(p["owned"]) >= len(VEHICLES),
            "night_owl": 4 in p["passed"],
            "champion": all(i in p["passed"] for i in range(len(STAGES))),
            "big_saver": p["cash"] >= 1000,
            "puppy_protector": p["puppies"] >= 10,
            "sharpshooter": p["targets"] >= 10,
            "bomb_squad": p["bombs_shot"] >= 10,
            "bomb_dodger": fin and st is not None and st.get("bombs", 0) > 0 and r.get("bombs") == 0,
            "nitro_rush": p["nitros"] >= 10,
            "speed_demon": p["top_kmh"] >= 200,
            "on_the_clock": any(v.get("medal", "none") != "none" for v in p["trials"].values()),
            "gold_rush": any(v.get("medal") == "gold" for v in p["trials"].values()),
            "medal_case": len({k.split(":")[-1] for k, v in p["trials"].items() if v.get("medal", "none") != "none"}) >= 5,
            "range_rookie": p["range_best"] >= 10,
            "range_master": p["range_best"] >= 25,
            "mountain_goat": 7 in p["passed"],
            "road_warrior": p["distance"] >= 100000,
            "high_roller": p["cash"] >= 5000,
            "level_50": p["level"] >= 50,
            "level_100": p["level"] >= 100,
            "level_400": p["level"] >= 400,
            "level_800": p["level"] >= 800,
            "level_1000": p["level"] >= LEVELS,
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
        missions = self.check_missions(result)
        if not new:
            if missions:
                self.audio.achievement(delay=0.9)
            return missions
        self.audio.achievement(delay=0.9)
        names = ", ".join(new)
        word = "Achievement" if len(new) == 1 else "Achievements"
        return f"{word} unlocked: {names}! Plus {ACHIEVEMENT_CASH * len(new)} cash. {missions}".strip()

    def quit(self):
        self.running = False

    # --- previews in menus
    def preview_engine(self, vid):
        self.audio.engine.configure(self.engine_spec(vid))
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
            a.engine.configure(self.engine_spec())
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
        a.offroad.gain.target = 0.6 * max(moving, 0.3) if off else 0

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
        no_pups = self.settings["puppies"] == "off" or (self.event and self.event_def()["kind"] == "race")
        types = ["coin"] * st["coins"] + ["cone"] * (st["cones"] if self.settings["cones"] == "on" else 0) + \
            ["power"] * n_power + ["puppy"] * (0 if no_pups else st["puppies"] if "puppies" in st else PUPPIES[STAGES.index(st)]) + ["bomb"] * self.n_bombs(st) + ["target"] * self.n_targets(st)
        kinds = [k for k in POWERUPS if k != "nitrous" or self.settings["nitrous_road"] == "on"]
        random.shuffle(types)
        spacing = (st["len"] - 220) / max(1, len(types))
        lanes = {"target": (-0.6, -0.3, 0.0, 0.3, 0.6)}
        return [dict(type=ty, z=160 + i * spacing + random.uniform(0, spacing * 0.4),
                     x=random.choice(lanes.get(ty, (-0.4, 0.0, 0.4))), done=False, next=0.0, tock=False,
                     kind=random.choice(kinds), side=random.choice((-1, 1)), state="waiting",
                     dir=1, wait=0.0, colour=random.choice(PUPPY_COLOURS))
                for i, ty in enumerate(types)]

    def n_bombs(self, st):
        forced = self.event_def() and self.event_def()["kind"] == "shoot"
        return st.get("bombs", 0) if self.settings["bombs"] == "on" or forced else 0

    def n_targets(self, st):
        forced = self.event_def() and self.event_def()["kind"] == "shoot"
        return st.get("targets", 0) if self.settings["targets"] == "on" or forced else 0

    def event_def(self):
        return self.events_of(self.event[0])[self.event[1]] if self.event else None

    @staticmethod
    def events_of(c):
        return STRAIGHT_EVENTS if c == STRAIGHT_C else CAREER[c]["events"]

    def need_targets(self, st=None):
        st = st or self.stage
        return st.get("need_targets", 0) if self.settings["targets"] == "on" and not self.trial else 0

    def off_note(self, st):
        """Tell the player when a setting takes something out of this stage."""
        notes = []
        if st.get("bombs") and self.settings["bombs"] == "off":
            notes.append("Bombs are off in Settings.")
        if st.get("targets") and self.settings["targets"] == "off":
            notes.append("Targets are off in Settings, so you don't need to hit any.")
        return (" " + " ".join(notes)) if notes else ""

    def setup_level(self, n):
        self.settings["level_pick"] = n
        _save(config_path(), self.settings)
        self.setup_stage(-1, level=n)

    def setup_stage(self, i, trial=False, event=None, level=None):
        self.preview = None
        self.trial = trial
        self.event = event
        self.audio.silence()
        self.view.pops = []
        self.view.puffs = []
        self.view.booms = []
        self.level = level
        self.stage_i = i
        self.stage = st = level_stage(level) if level else STAGES[i]
        self.diff = DIFFICULTY[self.settings["difficulty"]]
        self.cs = self.car_stats()
        v = self.vehicle()
        self.audio.engine.configure(self.engine_spec())
        self.car = dict(x=0.0, z=0.0, speed=0.0)
        self.road = self.build_road(st)
        self.objects = self.build_objects(st)
        self.time_limit = st["time"] * self.diff["time"] if st["time"] and not trial and not event else 0
        self.rivals = []
        ev = self.event_def()
        skill = None
        if ev and ev["kind"] == "race":
            skill = ev["skill"]
        elif not ev and not trial and self.settings["rivals"] != "off":
            skill = 0.85 + 0.25 * (level - 1) / (LEVELS - 1) if level else 0.85 + 0.02 * i
        if skill:
            names = random.sample(RIVAL_NAMES, 3)
            cars = [x["id"] for x in VEHICLES if x["id"] != "motorcycle"]
            for k, name in enumerate(names):
                self.rivals.append(dict(name=name, z=10.0 * (k + 1), x=(-0.45, 0.45, 0.0)[k % 3], speed=0.0,
                                        skill=skill * random.uniform(0.97, 1.03), done=False, finish=0.0,
                                        stun=0.0, ahead=True, vid=random.choice(cars), wob=random.uniform(0, 6),
                                        hp=RIVAL_HP, wrecked=False, charge_at=0.0,
                                        next_fire=self.now + random.uniform(6, 12)))
        self.fight = bool(self.rivals) and self.settings["rivals"] == "fight"
        bottles = self.levels()["nitrous"]
        self.g = dict(time=0.0, coins=0, cones=0, crashes=0, off_time=0.0, was_off=False, next_guide=0.0,
                      half=False, near=False, s30=False, s10=False, gear=0, shift_until=0.0,
                      powerups=0, puppies=0, scares=0, magnet=0.0, turbo=0.0, autopilot=0.0, shield=False,
                      in_car=False, engine_on=False, crank_until=0.0, eng_level=0.0, flare=0.0,
                      bottles=bottles, nitrous=0.0, nitros=0, targets=0, bombs=0, bombs_shot=0, shots=0,
                      next_shot=0.0, top_kmh=0.0, pos=len(self.rivals) + 1, bump_t=0.0, rival_hits=0, hp=RIVAL_HP, wrecks=0,
                      armor=self.cs["armor"])
        nitro = (f" You have {bottles} nitrous {'bottle' if bottles == 1 else 'bottles'}. Press N to fire one."
                 if bottles else "")
        if (self.settings["quick_start"] == "on" or self.phone()) and self.settings["seated"] == "on":
            self.g.update(in_car=True, engine_on=True, eng_level=1.0)
            where = (f" You are {'on' if self.is_bike() else 'in'} your {v['name']} with the engine running. "
                     + ("Tap the screen to start the race." if self.phone() else "Press Enter to start the race."))
        else:
            where = f" You are standing next to your {v['name']}. " + ("Tap the screen to get in." if self.phone()
                                                                       else "Press E to get in.")
        if level:
            self.title = st["name"]
            self.state = "ready"
            limit = f" You have {round(self.time_limit)} seconds." if self.time_limit else ""
            self.say(f"Level {level} of {LEVELS}, {st['name'].split(': ', 1)[1]}. {st['goal']}{self.off_note(st)}{limit}"
                     f"{nitro}{where}")
            return
        if ev:
            c, e = event
            self.state = "ready"
            if c == STRAIGHT_C:
                self.title = f"Straightaway: {ev['name']}"
                self.say(f"Straightaway challenge, {ev['name']}. {self.event_goal(ev)}{nitro}{where}")
                return
            self.title = f"Career: {ev['name']}"
            self.say(f"Career, chapter {c + 1}, event {e + 1}, {ev['name']}. {self.event_goal(ev)}{nitro}{where}")
            return
        if trial:
            gold, silver, bronze = self.medal_times(i)
            self.title = f"Time trial: {st['name']}"
            self.state = "ready"
            self.say(f"Time trial, stage {i + 1}, {st['name']}. Reach the finish as fast as you can. Gold is "
                     f"{gold:.0f} seconds, silver {silver:.0f}, bronze {bronze:.0f}.{nitro}{where}")
            return
        self.title = f"Stage {i + 1}: {st['name']}"
        self.state = "ready"
        limit = f" You have {round(self.time_limit)} seconds." if self.time_limit else ""
        self.say(f"Stage {i + 1}, {st['name']}. {st['goal']}{self.off_note(st)}{limit}{nitro}{where}")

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
        if self.state == "range":
            self.update_range(dt)
        if self.state == "countdown":
            self.cd_t += dt
            if self.cd_beeps < 3 and self.cd_t > 0.6 + self.cd_beeps * 0.8:
                self.audio.count(False)
                self.cd_beeps += 1
            if self.cd_t > 3.0:
                self.audio.count(True)
                self.state = "driving"
                self.next_taunt = 0
                if self.rivals:
                    words = self.taunt(random.choice(self.rivals), "start", 0.9)
                    if words:
                        self.say(words.strip())
        elif self.state == "driving":
            self.update(dt)

    def held(self):
        k = pygame.key.get_pressed()
        pad = self.pad
        keys = dict(left=k[pygame.K_LEFT] or k[pygame.K_a] or pad["hat"] < 0,
                    right=k[pygame.K_RIGHT] or k[pygame.K_d] or pad["hat"] > 0,
                    up=k[pygame.K_UP] or k[pygame.K_w] or pad["gas"],
                    down=k[pygame.K_DOWN] or pad["brake"] or pad["hatv"] > 0 or self.button_hold == "brake",
                    axis=None)
        if pad["x"]:
            keys["axis"] = pad["x"]
        t = self.finger
        if t and self.phone() and self.state != "menu":
            if self.settings["touch_steer"] == "joystick":
                dx, dy = (t["x"] - t["x0"]) / 70, (t["y"] - t["y0"]) / 70
                if keys["axis"] is None and abs(dx) > 0.12:
                    keys["axis"] = math.copysign(min(1.0, (abs(dx) - 0.12) / 0.88), dx)
                keys["down"] = keys["down"] or dy > 0.5
                if self.settings["speed"] == "manual":
                    keys["up"] = keys["up"] or dy < -0.5
            elif self.now - t["t0"] > 0.12 or t["moved"]:
                keys["left"] = keys["left"] or t["x"] < VW / 2
                keys["right"] = keys["right"] or t["x"] >= VW / 2
        return keys

    @staticmethod
    def steer_of(keys):
        """-1 to 1: keys win, then a stick or the touch joystick."""
        d = (1 if keys["right"] else 0) - (1 if keys["left"] else 0)
        if d == 0 and keys.get("axis") is not None:
            return keys["axis"]
        return d

    # --- buttons on the screen, for touch screens
    def touch_buttons(self):
        """The buttons along the bottom in Phone mode: (label, what it does)."""
        s = self.state
        if not self.phone() or s == "menu":
            return []
        if s == "range":
            r = self.rng
            return ([("Play again", self.setup_range)] if r["done"] else
                    [("Fire" if r["started"] else "Begin", self.range_fire)]) + \
                [("Status", lambda: self.range_key(pygame.K_s)), ("Menu", lambda: self.to_menu("Main menu."))]
        if s == "result":
            out = []
            if self.event and self.result_ok and self.event[1] + 1 < len(self.events_of(self.event[0])):
                out.append(("Next event", lambda: self.replay(True)))
            elif self.level and self.result_ok and self.level < LEVELS:
                out.append(("Next level", lambda: self.replay(True)))
            elif not self.event and not self.level and not self.trial and self.result_ok and self.stage_i < len(STAGES) - 1:
                out.append(("Next stage", lambda: self.replay(True)))
            return out + [("Play again", lambda: self.replay(False)),
                          ("Menu", lambda: self.to_menu("Main menu."))]
        g, bike = self.g, self.is_bike()
        out = [(("Get off" if bike else "Get out") if g["in_car"] else ("Get on" if bike else "Get in"), self.toggle_in_out),
               ("Engine off" if g["engine_on"] else "Engine on", self.toggle_engine)]
        if s == "ready":
            out.append(("Start race", self.action))
            out.append(("Vehicle", self.switch_vehicle))
        if s in ("driving", "countdown"):
            out += [("Brake", "brake"), ("Fire", self.fire), ("Nitrous", self.fire_nitrous)]
        out.append(("Status", lambda: self.say(self.stage["goal"]) if s == "ready" else self.status()))
        if s in ("driving", "paused"):
            out.append(("Keep driving" if s == "paused" else "Pause", lambda: self.pause(s == "driving")))
        out.append(("Menu", lambda: self.to_menu("Main menu.")))
        return out

    def button_at(self, x, y):
        for rect, label, what in getattr(self.view, "button_rects", []):
            if rect.collidepoint(x, y):
                return label, what
        return None

    # --- game controllers
    def pad_event(self, ev):
        c = self.controller
        if c is None:
            return
        if ev.type == pygame.CONTROLLERDEVICEADDED:
            try:
                self.pads[ev.device_index] = c.Controller(ev.device_index)
                self.say("Game controller connected.")
            except Exception:
                pass
            return
        if ev.type == pygame.CONTROLLERDEVICEREMOVED:
            self.pad.update(x=0.0, gas=False, brake=False, hat=0, hatv=0)
            self.say("Game controller disconnected.")
            return
        if ev.type == pygame.CONTROLLERAXISMOTION:
            v = ev.value / 32767
            if ev.axis == pygame.CONTROLLER_AXIS_LEFTX:
                a = abs(v)
                self.pad["x"] = 0.0 if a < 0.15 else math.copysign(min(1.0, (a - 0.15) / 0.85), v)
            elif ev.axis == pygame.CONTROLLER_AXIS_TRIGGERRIGHT:
                self.pad["gas"] = v > 0.3
            elif ev.axis == pygame.CONTROLLER_AXIS_TRIGGERLEFT:
                self.pad["brake"] = v > 0.3
            return
        down = ev.type == pygame.CONTROLLERBUTTONDOWN
        b = ev.button
        dpad = {pygame.CONTROLLER_BUTTON_DPAD_LEFT: ("hat", -1, pygame.K_LEFT),
                pygame.CONTROLLER_BUTTON_DPAD_RIGHT: ("hat", 1, pygame.K_RIGHT),
                pygame.CONTROLLER_BUTTON_DPAD_UP: ("hatv", -1, pygame.K_UP),
                pygame.CONTROLLER_BUTTON_DPAD_DOWN: ("hatv", 1, pygame.K_DOWN)}
        if b in dpad:
            field, val, key = dpad[b]
            if self.state == "menu":
                if down:
                    self.menu_key(key)
            else:
                self.pad[field] = val if down else 0
            return
        if not down:
            return
        s = self.state
        if b == pygame.CONTROLLER_BUTTON_A:
            self.menu_key(pygame.K_RETURN) if s == "menu" else self.action()
        elif b == pygame.CONTROLLER_BUTTON_B:
            if s == "menu":
                self.menu_key(pygame.K_ESCAPE)
            elif s == "driving":
                self.fire_nitrous()
            elif s != "paused":
                self.to_menu("Main menu.")
        elif b == pygame.CONTROLLER_BUTTON_X:
            if s == "range":
                self.range_key(pygame.K_s)
            elif s != "menu":
                self.say(self.stage["goal"]) if s == "ready" else self.status()
        elif b == pygame.CONTROLLER_BUTTON_Y:
            self.speech.say(self.speech.last)
        elif b == pygame.CONTROLLER_BUTTON_START:
            if s in ("driving", "paused"):
                self.pause(s == "driving")
        elif b == pygame.CONTROLLER_BUTTON_BACK:
            if s != "menu":
                self.to_menu("Main menu.")
        elif b == pygame.CONTROLLER_BUTTON_RIGHTSHOULDER:
            if s == "driving":
                self.fire()
            elif s == "range":
                self.range_fire()
        elif b == pygame.CONTROLLER_BUTTON_LEFTSHOULDER:
            if s == "driving":
                self.fire_nitrous()

    # --- touch and mouse
    def pointer(self, kind, pos):
        """Touch or mouse: hold a side to steer, tap to act, tap menu items to hear and choose them,
        and hold still for a second before or after a race to go back to the menu."""
        x, y = self.view.to_view(pos)
        if kind == "down":
            hit = self.button_at(x, y)
            if hit:
                if hit[1] == "brake":
                    self.button_hold = "brake"
                else:
                    self.button_hold = hit
                return
            self.finger = dict(x=x, y=y, x0=x, y0=y, t0=self.now, moved=False)
            return
        if self.button_hold:
            if kind == "up":
                held, self.button_hold = self.button_hold, None
                if held != "brake" and self.button_at(x, y) == held:
                    self.audio.click()
                    held[1]()
            return
        t = self.finger
        if not t:
            return
        t["x"], t["y"] = x, y
        if math.hypot(x - t["x0"], y - t["y0"]) > 25:
            t["moved"] = True
        if kind != "up":
            return
        self.finger = None
        dur = self.now - t["t0"]
        if t["moved"]:
            return
        if self.state == "menu":
            if dur < 0.6:
                self.menu_click(x, y)
        elif dur >= 1.0 and self.state in ("ready", "result", "paused"):
            self.to_menu("Main menu.")
        elif dur < 0.3:
            self.action()

    def action(self):
        """The one tap: start the race, shoot, go on after a result, or keep driving after a pause."""
        s = self.state
        if s == "ready":
            if not self.g["in_car"]:
                self.toggle_in_out()
            elif not self.g["engine_on"]:
                self.toggle_engine()
            else:
                self.start_countdown()
        elif s == "driving":
            if self.g["engine_on"] or self.g["crank_until"]:
                self.fire()
            else:
                self.toggle_engine()
        elif s == "paused":
            self.pause(False)
        elif s == "range":
            self.range_fire()
        elif s == "result":
            self.key(pygame.K_RETURN)

    def menu_click(self, x, y):
        m = self.menus[-1]
        for rect, idx in getattr(self.view, "item_rects", []):
            if rect.collidepoint(x, y):
                # The first tap on an item reads it; a second tap on the same item chooses it.
                if getattr(self, "tap_armed", None) == (id(m), idx) and idx == m.i:
                    self.tap_armed = None
                    self.menu_key(pygame.K_RETURN)
                else:
                    self.tap_armed = (id(m), idx)
                    m.i = idx
                    self.audio.click()
                    self.say_item(m)
                return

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
            cs = getattr(self, "cs", {})
            self.g["shift_until"] = self.now + cs.get("shift", 0.18)
            if cs.get("turbo"):
                self.audio.blowoff()
            if cs.get("exhaust"):
                self.audio.backfire()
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
            self.settings["seated"] = "off"
            _save(config_path(), self.settings)
            if self.is_bike():
                a.kickstand()
                a.seat(0.3)
            else:
                a.seatbelt(buckle=False)
                a.door_open(0.3)
                a.door_close(1.0)
            running = " The engine is still running." if g["engine_on"] else ""
            key = "Tap the screen" if self.phone() else "Press E"
            back = f" {key} to get back on." if self.is_bike() else f" {key} to get back in."
            self.say(f"You got {'off' if self.is_bike() else 'out of'} the {v['name']}.{running}{back}")
            return
        g["in_car"] = True
        if self.settings["seated"] != "on":
            self.settings["seated"] = "on"
            _save(config_path(), self.settings)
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
                self.say("Engine running. " + ("Tap the screen to start the race." if self.phone()
                                               else "Press Enter to start the race."))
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
        a.engine.gain.target = 0.4 * self.settings["engine_vol"] * level * getattr(self, "cs", {}).get("loud", 1.0)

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
        if g["nitrous"] > 0:
            g["nitrous"] -= dt
            if g["nitrous"] <= 0:
                a.power_end()
                left = g["bottles"]
                self.say("Nitrous is over." + (f" {left} {'bottle' if left == 1 else 'bottles'} left." if left else ""))
        nos = g["nitrous"] > 0
        limit = top * (1.35 if g["turbo"] > 0 else 1.0) * (1.6 if nos else 1.0)

        # speed and throttle
        self.tick_vehicle()
        accel = 5 * cs["accel"] * (2 if g["turbo"] > 0 else 1) * (3 if nos else 1)
        can_go = g["in_car"] and g["engine_on"]
        if not can_go or (opt["speed"] == "auto" and keys["down"]):
            braking = keys["down"] and g["in_car"]
            car["speed"] = max(0.0, car["speed"] - (12 * cs["brake"] if braking else 1.5) * dt)
            throttle = 0.0
        elif opt["speed"] == "auto":
            throttle = 1.0 if car["speed"] < limit - 0.3 else 0.35
            car["speed"] = min(limit, car["speed"] + accel * dt) if car["speed"] < limit else max(limit, car["speed"] - 3 * dt)
        else:
            if keys["up"]:
                car["speed"] += accel * 1.2 * dt
                throttle = 1.0
            elif keys["down"]:
                car["speed"] -= 12 * cs["brake"] * dt
                throttle = 0.0
            else:
                car["speed"] -= 1 * dt
                throttle = 0.15
            car["speed"] = clamp(car["speed"], 0, max(limit, min(car["speed"], top * 1.35 * (1.6 if nos else 1))))
            if car["speed"] > limit:
                car["speed"] = max(limit, car["speed"] - 3 * dt)
        ax = abs(car["x"])
        off = ax > 1
        if off:
            cap = top * min(0.9, 0.35 * cs["grip"] * math.sqrt(cs["tough"]) * cs["offroad"])
            if car["speed"] > cap:
                car["speed"] = max(cap, car["speed"] - 15 * dt)

        # steering and curves
        sf = min(1.0, car["speed"] / top)
        steer = self.steer_of(keys) if g["in_car"] else 0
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
        a.nitro.gain.target = 0.2 if nos else 0
        # Tires squeal when you turn hard at speed or brake hard, and not on gravel.
        lateral = abs(steer) * sf * sf * (1.3 if abs(self.curve_at(car["z"])) > 0.6 else 1.0)
        sq = clamp((lateral - 0.55) / 0.45, 0, 1) * 0.1
        if keys["down"] and car["speed"] > 8 and g["in_car"]:
            sq = max(sq, 0.08 * clamp(car["speed"] / 30, 0, 1))
        if off:
            sq = 0.0
        a.squeal.gain.target = sq
        a.squeal_tone.gain.target = sq * 0.25
        a.squeal_tone.freq.target = 900 + 400 * clamp(lateral, 0, 1)
        sp_e = self.vehicle()["engine"]
        rfrac = clamp(rpm / sp_e["redline"], 0, 1) if sp_e["kind"] == "piston" else 0.0
        on = g["engine_on"] and sp_e["kind"] == "piston"
        a.whistle.freq.target = 1800 + 2600 * rfrac * (0.4 + 0.6 * throttle)
        a.whistle.gain.target = 0.035 * rfrac * throttle if (on and cs["turbo"]) else 0
        a.whine.freq.target = 300 + rpm * 0.25
        a.whine.gain.target = (0.02 + 0.03 * throttle) * rfrac if (on and cs["supercharger"]) else 0
        if self.rivals:
            self.update_rivals(dt)
        g["top_kmh"] = max(g["top_kmh"], car["speed"] * 3.6)
        ev = self.event_def()
        if ev and ev["kind"] == "speed" and g["top_kmh"] >= ev["target"]:
            self.end_stage(True)
            return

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
            if ob["type"] == "target":   # targets stand beside and above the road: you can only shoot them
                if dist < -3:
                    ob["done"] = True
                elif dist < 90 and now > ob["next"]:
                    vol = (1 - max(0, dist) / 90) ** 1.5
                    a.target_ahead(0.05 + vol * 0.3, clamp((ob["x"] - car["x"]) * 1.4, -1, 1), self.lined_up(ob) and self.settings["aim_help"] == "on")
                    ob["next"] = now + 0.3 + 0.4 * max(0, dist) / 90
                continue
            if dist < 0:
                ob["done"] = True
                reach = 1.2 if (ob["type"] == "coin" and g["magnet"] > 0) else width
                if abs(car["x"] - ob["x"]) < reach:
                    if ob["type"] == "bomb":
                        self.bomb_hit(ob)
                        if self.state != "driving":
                            return
                    else:
                        self.touch(ob)
                continue
            if dist < 90 and now > ob["next"]:
                vol = (1 - dist / 90) ** 1.5
                opan = clamp((ob["x"] - car["x"]) * 1.4, -1, 1)
                gap = 0.22 + 0.5 * dist / 90
                if ob["type"] == "coin":
                    a.coin_ahead(0.05 + vol * 0.35, opan)
                elif ob["type"] == "cone":
                    a.cone_ahead(0.05 + vol * 0.35, opan)
                elif ob["type"] == "bomb":
                    ob["tock"] = not ob["tock"]
                    a.bomb_tick(0.05 + vol * 0.35, opan, ob["tock"])
                    if dist < 30:
                        a.bomb_beep(0.04 + vol * 0.12, opan)
                    gap = 0.1 + 0.45 * dist / 90
                else:
                    a.power_ahead(0.04 + vol * 0.25, opan)
                ob["next"] = now + gap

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

    @staticmethod
    def ordinal(n):
        return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")

    def update_rivals(self, dt):
        """Rivals drive the course at their own pace. You hear each one's engine from where they are."""
        car, g, a, st = self.car, self.g, self.audio, self.stage
        base = st["kmh"] / 3.6 * self.diff["speed"]
        for k, r in enumerate(self.rivals):
            voice = a.rival_voices[k] if k < len(a.rival_voices) else None
            if not r["done"]:
                target = base * r["skill"] * (0.5 if r["stun"] > 0 else 1.0)
                gap = r["z"] - car["z"]
                if gap < -80:
                    target *= 1.06       # rivals who fall far behind push harder
                elif gap > 120:
                    target *= 0.97
                r["stun"] = max(0.0, r["stun"] - dt)
                r["speed"] += clamp(target - r["speed"], -8 * dt, 4.5 * dt)
                r["z"] += r["speed"] * dt
                lane = (-0.45, 0.45, 0.0)[k % 3] + 0.15 * math.sin(self.now * 0.4 + r["wob"])
                r["x"] += clamp(lane - r["x"], -0.4 * dt, 0.4 * dt)
                if r["z"] >= st["len"]:
                    r["done"] = True
                    r["finish"] = g["time"]
                    words = self.taunt(r, "win", 0.8)
                    if words:
                        self.say(f"{r['name']} finished.{words}")
                # bumping into a rival
                if self.fight:
                    self.rival_weapon(r)
                if abs(r["z"] - car["z"]) < 3.5 and abs(r["x"] - car["x"]) < 0.3 and self.now > g["bump_t"]:
                    g["bump_t"] = self.now + 1.5
                    side = 1 if car["x"] >= r["x"] else -1
                    car["x"] += side * 0.15
                    car["speed"] *= 0.85
                    r["speed"] *= 0.9
                    a.bump(clamp((r["x"] - car["x"]) * 1.4, -1, 1))
                    self.say(f"Bump with {r['name']}!")
            # passing
            ahead = self.rival_ahead(r)
            if ahead != r["ahead"] and not r["done"]:
                r["ahead"] = ahead
                pos = 1 + sum(1 for x in self.rivals if self.rival_ahead(x))
                self.say(f"{r['name']} passed you. {self.ordinal(pos)}.{self.taunt(r, 'pass')}" if ahead
                         else f"Passed {r['name']}! {self.ordinal(pos)}.{self.taunt(r, 'passed')}")
            if voice:
                dz = r["z"] - car["z"]
                # The Doppler effect: a car coming toward you sounds higher, one going away lower.
                toward = (car["speed"] - r["speed"]) * dz / math.sqrt(dz * dz + 4)
                doppler = clamp(343 / (343 - clamp(toward, -60, 60)), 0.82, 1.22)
                voice.freq.target = (45 + 110 * clamp(r["speed"] / max(base, 1), 0, 1.4)) * doppler
                voice.gain.target = 0 if r["done"] else 0.22 * clamp(1 - abs(dz) / 90, 0, 1) ** 1.5
                voice.pan.target = clamp((r["x"] - car["x"]) * 1.4, -1, 1)
                voice.muffle = 1.0 if dz < 0 else clamp((abs(dz) - 20) / 60, 0, 0.8)
        g["pos"] = 1 + sum(1 for x in self.rivals if self.rival_ahead(x))

    def taunt(self, r, kind, chance=0.6):
        """Sometimes a rival mocks you. Returns words to add after the game's own message."""
        if self.settings["taunts"] not in ("on", "explicit") or not r or self.now < getattr(self, "next_taunt", 0) or random.random() > chance:
            return ""
        self.next_taunt = self.now + 6
        if self.speech.natural:   # the rival's own voice comes from where they are
            self.speech.natural.pans[r["name"]] = clamp((r["x"] - self.car["x"]) * 1.4 + (0 if r["z"] >= self.car["z"] else 0), -1, 1)
        lines = TAUNTS_EXPLICIT if self.settings["taunts"] == "explicit" else TAUNTS
        return f" {r['name']} says: {random.choice(lines[kind])}"

    def rival_ahead(self, r):
        return not r["wrecked"] and (r["done"] or r["z"] > self.car["z"])

    def rival_weapon(self, r):
        """A rival charges up, then fires. If you are still lined up with them, you are hit."""
        car, g, a, now = self.car, self.g, self.audio, self.now
        dz = r["z"] - car["z"]
        pan = clamp((r["x"] - car["x"]) * 1.4, -1, 1)
        if r["charge_at"]:
            if now >= r["charge_at"]:
                r["charge_at"] = 0.0
                a.enemy_shot(pan)
                if abs(r["x"] - car["x"]) < 0.3 and abs(dz) < 70:
                    self.player_hit(r)
                else:
                    a.miss(-pan if pan else 0.5)
                    if abs(dz) < 70:
                        self.say(f"Dodged {r['name']}'s shot!{self.taunt(r, 'miss', 0.5)}")
            return
        if now >= r["next_fire"] and abs(dz) < 60 and r["stun"] <= 0:
            r["charge_at"] = now + 0.9
            gap = {"easy": 1.3, "medium": 1.0, "hard": 0.8}.get(self.settings["difficulty"], 1.0)
            r["next_fire"] = now + random.uniform(5, 9) * gap
            a.charge(pan)

    def player_hit(self, r):
        g, a = self.g, self.audio
        if g["shield"]:
            g["shield"] = False
            a.shield_used(0)
            self.view.pop("Shield!", CYAN)
            self.say(f"{r['name']} shot you, but your shield blocked it!")
            return
        g["hp"] -= 1
        a.player_hit()
        self.view.crash()
        if g["hp"] <= 0:
            g["hp"] = RIVAL_HP
            a.explosion(0.8, 0.0)
            self.view.booms.append([self.car["z"] + 2, self.car["x"], 0.6])
            self.crash(bomb=True, by=r["name"], words=self.taunt(r, "destroy", 0.9))
            return
        self.car["speed"] *= 0.6
        self.say(f"Hit by {r['name']}! Health {g['hp']} of {RIVAL_HP}.{self.taunt(r, 'hit')}")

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
            elif kind == "nitrous":
                g["bottles"] = min(NITROUS_MAX, g["bottles"] + 1)
                desc = f"You have {g['bottles']}. Press N to fire it."
            else:
                g[kind] = secs
            a.power_get(kind)
            self.view.pop(name + "!", CYAN)
            self.say(f"{name}! {desc}")

    # --- shooting, bombs and nitrous
    def aim_width(self):
        return 0.15 + 0.5 * self.diff["width"]

    def lined_up(self, ob):
        return abs(ob["x"] - self.car["x"]) < self.aim_width()

    def fire(self):
        g, a, car = self.g, self.audio, self.car
        if not g["in_car"]:
            self.say("Get in first. Press E.")
            return
        if self.now < g["next_shot"]:
            return
        g["next_shot"] = self.now + SHOT_GAP
        g["shots"] += 1
        a.shoot()
        best, best_d = None, SHOT_RANGE
        for ob in self.objects:
            if ob["done"] or ob["type"] not in ("target", "bomb"):
                continue
            d = ob["z"] - car["z"]
            if 0 < d < best_d and self.lined_up(ob):
                best, best_d = ob, d
        if best is None:
            for r in self.rivals:
                d = r["z"] - car["z"]
                if not r["done"] and 0 < d < SHOT_RANGE and abs(r["x"] - car["x"]) < self.aim_width() and d < best_d:
                    best, best_d = r, d
            if best is not None:
                g["rival_hits"] += 1
                pan = clamp((best["x"] - car["x"]) * 1.4, -1, 1)
                best["hp"] -= 1
                best["charge_at"] = 0.0
                if best["hp"] <= 0:
                    best["done"] = best["wrecked"] = True
                    g["wrecks"] += 1
                    a.explosion(0.75, pan)
                    self.view.booms.append([best["z"], best["x"], 0.6])
                    self.view.pop(f"+{WRECK_CASH}", ORANGE)
                    self.say(f"{best['name']}'s vehicle explodes! They are out of the race. Plus {WRECK_CASH} cash."
                             f"{self.taunt(best, 'wreck', 0.8)}")
                    return
                best["stun"] = 2.0
                a.rival_hit(pan)
                self.view.pop("Hit!", YELLOW)
                left = best["hp"]
                self.say(f"Hit {best['name']}! They slow down. {left} more {'hit' if left == 1 else 'hits'} to blow them up."
                         f"{self.taunt(best, 'hurt', 0.5)}")
                return
            a.miss(random.choice((-0.6, 0.6)))
            return
        best["done"] = True
        pan = clamp((best["x"] - car["x"]) * 1.4, -1, 1)
        if best["type"] == "target":
            g["targets"] += 1
            a.target_hit(pan)
            self.view.pop(f"+{TARGET_CASH}", YELLOW)
            need = self.need_targets()
            self.say(f"Hit! {g['targets']}" + (f" of {need}." if need else "."))
        else:
            g["bombs_shot"] += 1
            a.explosion(0.35 + 0.4 * (1 - best_d / SHOT_RANGE), pan, 0.05)
            self.view.booms.append([best["z"], best["x"], 0.6])
            self.view.pop(f"+{BOMB_CASH}", ORANGE)
            self.say(f"Bomb destroyed! Plus {BOMB_CASH} cash.")

    def fire_nitrous(self):
        g, a = self.g, self.audio
        if self.state != "driving":
            self.say("Nitrous works once the race has started.")
            return
        if not g["in_car"] or not g["engine_on"]:
            self.say("Start the engine first. Press I.")
            return
        if g["nitrous"] > 0:
            return
        if g["bottles"] <= 0:
            a.denied()
            self.say("No nitrous bottles. Grab a nitrous power up, or buy the Nitrous tank upgrade.")
            return
        g["bottles"] -= 1
        g["nitros"] += 1
        g["nitrous"] = NITROUS_SECS
        a.nitro_fire()
        self.view.pop("NITROUS!", CYAN)
        self.say("Nitrous!")

    def bomb_hit(self, ob):
        g, a = self.g, self.audio
        pan = clamp((ob["x"] - self.car["x"]) * 1.4, -1, 1)
        self.view.booms.append([ob["z"], ob["x"], 0.6])
        if g["shield"]:
            g["shield"] = False
            a.shield_used(pan)
            a.explosion(0.5, pan)
            self.view.pop("Shield!", CYAN)
            self.say("Boom! Your shield blocked the blast!")
            return
        if g["armor"]:
            g["armor"] = False
            a.explosion(0.6, pan)
            a.bump(pan)
            self.car["speed"] *= 0.5
            self.view.pop("Armor!", CYAN)
            self.say("Boom! Your armor took the blast. It will not save you again this race.")
            return
        g["bombs"] += 1
        a.explosion(0.8, pan)
        self.crash(bomb=True)

    def crash(self, bomb=False, by=None, words=""):
        g = self.g
        if g["shield"] and not bomb:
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
        what = (f"Boom! {by} destroyed your vehicle." if by else
                "Boom! You hit a bomb." if bomb else "Crash! You went into the ditch.")
        self.say(f"{what} Back in the middle of the road. {left} {'crash' if left == 1 else 'crashes'} left.{words}")

    def bank(self):
        """Add this run's coins, hits and distance to the totals."""
        g, p = self.g, self.progress
        p["total_coins"] += g["coins"]
        p["powerups"] += g["powerups"]
        p["puppies"] += g["puppies"]
        p["targets"] += g["targets"]
        p["bombs_shot"] += g["bombs_shot"]
        p["nitros"] += g["nitros"]
        p["top_kmh"] = max(p["top_kmh"], int(g["top_kmh"]))
        p["distance"] = float(p["distance"]) + min(self.car["z"], self.stage["len"])

    def end_stage(self, finished, reason=""):
        self.state = "result"
        self.audio.silence()
        for v in self.audio.rival_voices:
            v.gain.target = 0
        if self.trial:
            self.end_trial(finished, reason)
            return
        if self.event:
            self.end_event(finished, reason)
            return
        if self.level:
            self.end_level(finished, reason)
            return
        st, g, p = self.stage, self.g, self.progress
        problems = []
        if finished:
            if g["coins"] < st["need"]:
                problems.append(f"You needed {st['need']} coins but got {g['coins']}.")
            if g["cones"] > st["max_cones"] and self.settings["cones"] == "on":
                problems.append(f"You hit {g['cones']} cones, the limit was {st['max_cones']}.")
            if g["targets"] < self.need_targets(st):
                problems.append(f"You needed to hit {st['need_targets']} targets but hit {g['targets']}.")
        self.result_ok = ok = finished and not problems
        self.result_title = "Stage complete!" if ok else "Stage not passed"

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
        hit_cash = g["targets"] * TARGET_CASH + g["bombs_shot"] * BOMB_CASH + g["wrecks"] * WRECK_CASH
        place_cash, place = self.race_place(finished)
        earned = coin_cash + prize + bonus + puppy_cash + hit_cash + place_cash
        p["cash"] += earned
        self.bank()
        news = self.check_achievements(dict(ok=ok, stage=st, coins=g["coins"], cones=g["cones"],
                                            crashes=g["crashes"], off_time=g["off_time"], bombs=g["bombs"]))
        self.save()

        parts = []
        if prize:
            parts.append(f"{prize} for {'passing for the first time' if first else 'passing'}")
        if puppy_cash:
            parts.append(f"{puppy_cash} for puppies")
        if hit_cash:
            parts.append(f"{hit_cash} for shooting")
        if place_cash:
            parts.append(f"{place_cash} for your place")
        if coin_cash:
            parts.append(f"{coin_cash} for coins")
        if bonus:
            parts.append(f"{bonus} for clean driving")
        money = f"You earned {earned} cash" + (f": {', '.join(parts)}." if parts else ".") + f" You have {p['cash']} cash."
        stats = (f"Time {round(g['time'])} seconds. Coins {g['coins']}. Cones hit {g['cones']}. Crashes {g['crashes']}.")
        if st.get("targets"):
            stats += f" Targets hit {g['targets']}."
        if st.get("bombs"):
            stats += f" Bombs shot {g['bombs_shot']}, bombs hit {g['bombs']}."
        stats = place + stats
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

    def end_event(self, finished, reason):
        st, g, p = self.stage, self.g, self.progress
        c, e = self.event
        ev = self.event_def()
        k = ev["kind"]
        pos = 1 + sum(1 for r in self.rivals if r["done"] and not r["wrecked"])
        if not finished:
            ok, why = False, reason
        elif k == "race":
            ok = pos <= ev["place"]
            why = f"You finished {self.ordinal(pos)}." + ("" if ok else f" You needed {self.ordinal(ev['place'])} or better.")
        elif k == "coins":
            ok, why = g["coins"] >= ev["target"], f"You collected {g['coins']} of {ev['target']} coins."
        elif k == "clean":
            ok = g["crashes"] == 0 and g["cones"] == 0
            why = "A clean run!" if ok else f"You crashed {g['crashes']} times and hit {g['cones']} cones."
        elif k == "shoot":
            hits = g["targets"] + g["bombs_shot"]
            ok, why = hits >= ev["target"], f"You shot {hits} of {ev['target']}."
        elif k == "speed":
            top = round(g["top_kmh"])
            ok = top >= ev["target"]
            why = (f"You reached {ev['target']} kilometers an hour!" if ok else
                   f"Your top speed was {top}. You needed {ev['target']}.")
        else:
            limit = self.medal_times(ev["stage"])[ev["target"]]
            ok, why = g["time"] <= limit, f"Your time was {g['time']:.1f} seconds. You needed {limit:.0f}."
        if finished and k == "race":
            if pos == 1:
                p["career_wins"] += 1
            if pos <= 3:
                p["podiums"] += 1
        key = self.career_key(c, e)
        first = ok and key not in p["career"]
        prize = (ev["cash"] if first else ev["cash"] // 4) if ok else 0
        bonus = 0
        if first:
            p["career"][key] = True
            if c < len(CAREER) and all(self.career_key(c, x) in p["career"] for x in range(len(CAREER[c]["events"]))):
                bonus = CAREER[c]["bonus"]
        self.result_ok = ok
        coin_cash = g["coins"] * COIN_CASH
        hit_cash = g["targets"] * TARGET_CASH + g["bombs_shot"] * BOMB_CASH + g["wrecks"] * WRECK_CASH
        puppy_cash = g["puppies"] * PUPPY_CASH
        earned = prize + bonus + coin_cash + hit_cash + puppy_cash
        p["cash"] += earned
        self.bank()
        news = self.check_achievements(dict(ok=finished, stage=st, coins=g["coins"], cones=g["cones"], crashes=g["crashes"],
                                            off_time=g["off_time"], bombs=g["bombs"], stage_i=self.stage_i))
        self.save()
        chapter = CAREER[c]["name"] if c < len(CAREER) else ""
        parts = [f"{v} for {w}" for v, w in ((prize, "the event"), (bonus, f"finishing the {chapter} chapter"),
                                             (coin_cash, "coins"), (hit_cash, "shooting"), (puppy_cash, "puppies")) if v]
        money = f"You earned {earned} cash" + (f": {', '.join(parts)}." if parts else ".") + f" You have {p['cash']} cash."
        if ok:
            self.audio.finish()
            self.result_title = "Event complete!"
            more = " The next chapter is open!" if bonus and c + 1 < len(CAREER) else ""
            nxt = "Press Enter for the next event" if e + 1 < len(self.events_of(c)) else "Press Enter to race it again"
            msg = ["Event complete!", why, money + more, news, f"{nxt}, R to race this one again, or Escape for the menu."]
        else:
            self.audio.fail()
            self.result_title = "Event not passed"
            msg = ["Event not passed.", why, money, news, "Press Enter or R to try again, or Escape for the menu."]
        self.say(" ".join(m for m in msg if m))

    def switch_vehicle(self):
        """On the start line: drive another vehicle you own instead."""
        own = self.progress["owned"]
        if len(own) < 2:
            self.audio.denied()
            self.say("You only own one vehicle. Buy more in the Shop on the main menu.")
            return
        nxt = own[(own.index(self.progress["vehicle"]) + 1) % len(own)]
        self.progress["vehicle"] = nxt
        self.save()
        self.replay(False)
        if self.state == "ready":
            self.say(f"You switched to the {VEHICLE[nxt]['name']}. Press V again for another. {self.speech.last}")

    def race_place(self, finished):
        """Cash and words for where you finished among the rivals, in stages and levels."""
        if not self.rivals or not finished:
            return 0, ""
        pos = 1 + sum(1 for r in self.rivals if r["done"] and not r["wrecked"])
        wrecked = sum(1 for r in self.rivals if r["wrecked"])
        cash = round(PLACE_CASH.get(pos, 0) * self.diff["cash"])
        out = f"You finished {self.ordinal(pos)} of {len(self.rivals) + 1 - wrecked}. "
        if wrecked:
            out += f"You blew up {wrecked} {'rival' if wrecked == 1 else 'rivals'}. "
        return cash, out

    def end_level(self, finished, reason):
        st, g, p, n = self.stage, self.g, self.progress, self.level
        problems = []
        if finished:
            if g["coins"] < st["need"]:
                problems.append(f"You needed {st['need']} coins but got {g['coins']}.")
            if g["cones"] > st["max_cones"] and self.settings["cones"] == "on":
                problems.append(f"You hit {g['cones']} cones, the limit was {st['max_cones']}.")
            if g["targets"] < self.need_targets(st):
                problems.append(f"You needed to hit {st['need_targets']} targets but hit {g['targets']}.")
        self.result_ok = ok = finished and not problems
        first = ok and n > p["level"]
        prize = round(st["prize"] * (2 if first else 1) * self.diff["cash"]) if ok else 0
        bonus = CLEAN_BONUS if ok and g["off_time"] == 0 and g["crashes"] == 0 else 0
        if first:
            p["level"] = n
        coin_cash = g["coins"] * COIN_CASH
        hit_cash = g["targets"] * TARGET_CASH + g["bombs_shot"] * BOMB_CASH + g["wrecks"] * WRECK_CASH
        puppy_cash = g["puppies"] * PUPPY_CASH
        place_cash, place = self.race_place(finished)
        earned = prize + bonus + coin_cash + hit_cash + puppy_cash + place_cash
        p["cash"] += earned
        self.bank()
        news = self.check_achievements(dict(ok=ok, stage=st, coins=g["coins"], cones=g["cones"], crashes=g["crashes"],
                                            off_time=g["off_time"], bombs=g["bombs"], stage_i=-1))
        if ok and n < LEVELS:
            self.settings["level_pick"] = n + 1
            _save(config_path(), self.settings)
        self.save()
        parts = [f"{v} for {w}" for v, w in ((prize, "passing for the first time" if first else "passing"),
                                             (bonus, "clean driving"), (coin_cash, "coins"), (hit_cash, "shooting"),
                                             (puppy_cash, "puppies"), (place_cash, "your place")) if v]
        money = f"You earned {earned} cash" + (f": {', '.join(parts)}." if parts else ".") + f" You have {p['cash']} cash."
        stats = place + f"Time {round(g['time'])} seconds. Coins {g['coins']}. Cones hit {g['cones']}. Crashes {g['crashes']}."
        if ok:
            self.audio.finish()
            self.result_title = f"Level {n} complete!"
            more = (f"Press Enter for level {n + 1}, R to play this one again, or Escape for the menu."
                    if n < LEVELS else "You passed every level! Press R to play it again, or Escape for the menu.")
            msg = [f"Level {n} complete!", stats, money, news, more]
        else:
            self.audio.fail()
            self.result_title = f"Level {n} not passed"
            msg = [f"Level {n} not passed.", reason, *problems, stats, money, news,
                   "Press Enter or R to try again, or Escape for the menu."]
        self.say(" ".join(m for m in msg if m))

    def replay(self, next_one=True):
        """After a race: go on to the next stage or event, or race this one again."""
        if self.level:
            n = self.level + 1 if (next_one and self.result_ok and self.level < LEVELS) else self.level
            self.setup_level(n)
            return
        if self.event:
            c, e = self.event
            if next_one and self.result_ok and e + 1 < len(self.events_of(c)):
                e += 1
            if c == STRAIGHT_C:
                self.start_challenge(e)
                if self.state == "result":     # the mod it needs is not on
                    self.to_menu(self.speech.last)
            else:
                self.setup_stage(CAREER[c]["events"][e]["stage"], event=(c, e))
            return
        nxt = self.stage_i + 1 if (next_one and self.result_ok and not self.trial and self.stage_i < len(STAGES) - 1) \
            else self.stage_i
        self.setup_stage(nxt, self.trial)

    def end_trial(self, finished, reason):
        st, g, p = self.stage, self.g, self.progress
        t = g["time"]
        medal, medal_cash, best_cash, new_best = None, 0, 0, False
        times = self.medal_times(self.stage_i)
        if finished:
            for (mid, name, _, cash), limit in zip(MEDALS, times):
                if t <= limit:
                    medal = (mid, name)
                    medal_cash = round(cash * self.diff["cash"])
                    break
            key = self.trial_key(self.stage_i)
            rec = p["trials"].get(key)
            new_best = rec is None or t < rec["best"]
            if rec is not None and new_best:
                best_cash = NEW_BEST_CASH
            if new_best:
                p["trials"][key] = dict(best=round(t, 2), medal=medal[0] if medal else "none")
        self.result_ok = finished
        coin_cash = g["coins"] * COIN_CASH
        hit_cash = g["targets"] * TARGET_CASH + g["bombs_shot"] * BOMB_CASH + g["wrecks"] * WRECK_CASH
        puppy_cash = g["puppies"] * PUPPY_CASH
        earned = coin_cash + hit_cash + puppy_cash + medal_cash + best_cash
        p["cash"] += earned
        self.bank()
        news = self.check_achievements(dict(ok=finished, stage=st, coins=g["coins"], cones=g["cones"],
                                            crashes=g["crashes"], off_time=g["off_time"], bombs=g["bombs"]))
        self.save()
        parts = [f"{v} for {w}" for v, w in ((medal_cash, "the medal"), (best_cash, "your new best time"),
                                             (coin_cash, "coins"), (hit_cash, "shooting"), (puppy_cash, "puppies")) if v]
        money = f"You earned {earned} cash" + (f": {', '.join(parts)}." if parts else ".") + f" You have {p['cash']} cash."
        if finished:
            self.audio.finish()
            self.result_title = f"{medal[1]} medal!" if medal else "Finished"
            head = f"Time trial finished in {t:.1f} seconds."
            if medal:
                got = f"{medal[1]} medal!"
            else:
                got = f"No medal this time. Bronze needs {times[2]:.0f} seconds."
            best = " New best time!" if new_best else ""
            msg = [head, got + best, money, news, "Press Enter or R to race again, or Escape for the menu."]
        else:
            self.audio.fail()
            self.result_title = "Not finished"
            msg = ["Time trial not finished.", reason, money, news, "Press Enter or R to try again, or Escape for the menu."]
        self.say(" ".join(m for m in msg if m))

    # --- the shooting range
    def setup_range(self):
        self.preview = None
        self.audio.silence()
        self.view.pops = []
        self.view.booms = []
        self.diff = DIFFICULTY[self.settings["difficulty"]]
        self.state = "range"
        self.title = "Shooting range"
        self.rng = dict(time=0.0, aim=0.0, score=0, hits=0, shots=0, bombs=0, targets=[], next_spawn=1.0,
                        next_shot=0.0, started=False, done=False, s10=False)
        self.say(f"Shooting range. You have {RANGE_SECS} seconds. Left and Right arrows turn your aim. Targets hum "
                 "from where they stand, and the hum goes higher when you are lined up. Press F, Space or Enter "
                 "to shoot. Do not shoot the ticking bombs, they take away 2 points. Press Enter to begin.")

    def range_tol(self):
        return 0.07 + 0.2 * self.diff["width"]

    def range_locked(self, bombs=False):
        r = self.rng
        return any(abs(t["x"] - r["aim"]) < self.range_tol() and t["bomb"] == bombs for t in r["targets"])

    def update_range(self, dt, keys=None):
        r, a = self.rng, self.audio
        if not r["started"] or r["done"]:
            return
        keys = keys if keys is not None else self.held()
        r["time"] += dt
        turn = self.steer_of(keys)
        r["aim"] = clamp(r["aim"] + turn * dt * 1.1, -1, 1)
        if not r["s10"] and RANGE_SECS - r["time"] < 10:
            r["s10"] = True
            self.say("10 seconds left!")
        if r["time"] >= RANGE_SECS:
            self.end_range()
            return
        # targets come and go
        alive = []
        for t in r["targets"]:
            t["life"] -= dt
            t["x"] += t["vx"] * dt
            if abs(t["x"]) > 0.95:
                t["vx"] = -t["vx"]
                t["x"] = clamp(t["x"], -0.95, 0.95)
            if t["life"] <= 0:
                if not t["bomb"]:
                    a.sweep(600, 300, 0.15, 0.06, clamp((t["x"] - r["aim"]) * 1.6, -1, 1))
                continue
            if self.now > t["next"]:
                pan = clamp((t["x"] - r["aim"]) * 1.6, -1, 1)
                if t["bomb"]:
                    t["tock"] = not t["tock"]
                    a.bomb_tick(0.3, pan, t["tock"])
                    t["next"] = self.now + 0.22
                else:
                    a.target_ahead(0.35, pan, abs(t["x"] - r["aim"]) < self.range_tol() and self.settings["aim_help"] == "on")
                    t["next"] = self.now + 0.3
            alive.append(t)
        r["targets"] = alive
        if not any(not t["bomb"] for t in alive) and r["time"] >= r["next_spawn"]:
            sc = r["score"]
            x = random.uniform(-0.9, 0.9)
            while abs(x - r["aim"]) < 0.35:
                x = random.uniform(-0.9, 0.9)
            vx = random.choice((-1, 1)) * random.uniform(0.12, 0.3) if sc >= 12 else 0.0
            r["targets"].append(dict(x=x, vx=vx, life=max(1.8, 4.0 - 0.09 * sc), bomb=False, next=0.0, tock=False))
            if sc >= 6 and random.random() < 0.35 and not any(t["bomb"] for t in alive):
                bx = clamp(x + random.choice((-1, 1)) * random.uniform(0.3, 0.6), -0.9, 0.9)
                r["targets"].append(dict(x=bx, vx=0.0, life=3.0, bomb=True, next=0.1, tock=False))
            r["next_spawn"] = r["time"] + random.uniform(0.4, 1.0)

    def range_fire(self):
        r, a = self.rng, self.audio
        if r["done"]:
            self.setup_range()
            return
        if not r["started"]:
            r["started"] = True
            a.count(True)
            self.say("Go!")
            return
        if self.now < r["next_shot"]:
            return
        r["next_shot"] = self.now + 0.25
        r["shots"] += 1
        a.shoot()
        tol = self.range_tol()
        hit = None
        for t in r["targets"]:
            if abs(t["x"] - r["aim"]) < tol and (hit is None or (hit["bomb"] and not t["bomb"])):
                hit = t
        if hit is None:
            a.miss(random.choice((-0.6, 0.6)))
            return
        r["targets"].remove(hit)
        if hit["bomb"]:
            r["bombs"] += 1
            r["score"] = max(0, r["score"] - 2)
            a.explosion(0.6, 0.0)
            self.view.pop("-2", ORANGE)
            self.say(f"Bomb! Minus 2. Score {r['score']}.")
        else:
            r["hits"] += 1
            r["score"] += 1
            a.target_hit(0.0)
            self.view.pop("+1", YELLOW)
            self.say(str(r["score"]))
            r["next_spawn"] = r["time"] + random.uniform(0.3, 0.8)

    def end_range(self):
        r, p = self.rng, self.progress
        r["done"] = True
        r["targets"] = []
        cash = round(r["score"] * RANGE_HIT_CASH * self.diff["cash"])
        p["cash"] += cash
        best = r["score"] > p["range_best"]
        if best:
            p["range_best"] = r["score"]
        news = self.check_achievements()
        self.save()
        self.audio.finish()
        acc = f" You hit {r['hits']} of {r['shots']} shots." if r["shots"] else ""
        bombs = f" You shot {r['bombs']} {'bomb' if r['bombs'] == 1 else 'bombs'}." if r["bombs"] else ""
        self.say(" ".join(m for m in [f"Time is up! Your score is {r['score']}.{acc}{bombs}",
                                      "New best score!" if best else f"Your best is {p['range_best']}.",
                                      f"You earned {cash} cash. You have {p['cash']} cash.", news,
                                      "Press Enter or R to play again, or Escape for the menu."] if m))

    def status(self):
        st, g, car = self.stage, self.g, self.car
        if self.rivals:
            ahead = [r for r in self.rivals if not r["done"] and r["z"] > car["z"]]
            behind = [r for r in self.rivals if not r["done"] and r["z"] <= car["z"]]
            near = ""
            if ahead:
                r = min(ahead, key=lambda r: r["z"])
                near += f" {r['name']} is {round(r['z'] - car['z'])} meters ahead."
            if behind:
                r = max(behind, key=lambda r: r["z"])
                near += f" {r['name']} is {round(car['z'] - r['z'])} meters behind."
            health = f" Health {g['hp']} of {RIVAL_HP}." if self.fight else ""
            out = sum(1 for r in self.rivals if r["wrecked"])
            self.say(f"You are {self.ordinal(g['pos'])} of {len(self.rivals) + 1 - out}.{health}{near} {self.status_text()}")
            return
        self.say(self.status_text())

    def status_text(self):
        st, g, car = self.stage, self.g, self.car
        s = (f"Speed {round(car['speed'] * 3.6)}. {max(0, round(st['len'] - car['z']))} meters to go. "
             f"You are {self.where()}.")
        if st["coins"]:
            s += f" Coins {g['coins']}" + (f" of {st['need']} needed." if st["need"] else ".")
        if st["cones"] and self.settings["cones"] == "on":
            s += f" Cones hit {g['cones']} of {st['max_cones']} allowed."
        if g["puppies"]:
            s += f" Puppies safe {g['puppies']}."
        if st.get("targets"):
            need = self.need_targets(st)
            s += f" Targets hit {g['targets']}" + (f" of {need} needed." if need else ".")
        if st.get("bombs"):
            s += f" Bombs hit {g['bombs']}."
        if self.trial:
            s += f" Time {g['time']:.1f} seconds."
        if g["bottles"]:
            s += f" Nitrous bottles {g['bottles']}."
        if self.time_limit:
            s += f" {max(0, round(self.time_limit - g['time']))} seconds left."
        if not g["in_car"]:
            s += " You are outside your vehicle. Press E to get in."
        elif not g["engine_on"]:
            s += " The engine is off. Press I to start it."
        active = [POWERUPS[k][0] for k in ("magnet", "turbo", "autopilot", "nitrous") if g[k] > 0]
        if g["shield"]:
            active.append("Shield")
        if active:
            s += " Power ups on: " + ", ".join(active) + "."
        return s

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
        if self.naming:
            self.naming_key(k)
            return
        if k == pygame.K_TAB:
            self.speech.say(self.speech.last)
            return
        if self.state == "menu":
            self.menu_key(k)
            return
        if self.state == "range":
            self.range_key(k)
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
        if s == "ready" and k == pygame.K_v:
            self.switch_vehicle()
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
                self.replay(True)
            elif k == pygame.K_r:
                self.replay(False)
        elif s in ("driving", "paused"):
            if s == "driving" and k == pygame.K_f:
                self.fire()
            elif s == "driving" and k == pygame.K_n:
                self.fire_nitrous()
            elif k == pygame.K_s:
                self.status()
            elif k in (pygame.K_p, pygame.K_SPACE):
                self.pause(s == "driving")

    def range_key(self, k):
        r = self.rng
        if k == pygame.K_ESCAPE:
            self.to_menu("Main menu.")
        elif k in (pygame.K_f, pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
            self.range_fire()
        elif k == pygame.K_r and r["done"]:
            self.setup_range()
        elif k == pygame.K_s:
            left = max(0, math.ceil(RANGE_SECS - r["time"]))
            self.say(f"Score {r['score']}. {left} seconds left. Your best is {self.progress['range_best']}.")
        elif k == pygame.K_h:
            self.say("Left and Right arrows turn your aim. F, Space or Enter shoots. S tells your score. "
                     "Escape goes back to the menu.")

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
        nv = self.speech.natural
        if self.settings["voice"] == "natural" and nv:   # give the natural voice a moment to load, so it says the first words
            start = pygame.time.get_ticks()
            while not nv.ready and not nv.failed and pygame.time.get_ticks() - start < 4000:
                pygame.event.pump()
                self.draw(1 / 60)
                pygame.time.wait(50)
        if len(self.menus) > 1:
            self.say(f"{APP}. A driving game you play with your ears. You have {p['cash']} cash. "
                     f"Are you playing on a phone or a computer? Use Up and Down arrows, or tap, then Enter, "
                     f"or tap again. {self.menus[-1].item.text}")
        else:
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
                elif ev.type == pygame.TEXTINPUT and self.naming:
                    self.naming_text(ev.text)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self.pointer("down", ev.pos)
                elif ev.type == pygame.MOUSEMOTION and ev.buttons[0]:
                    self.pointer("move", ev.pos)
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                    self.pointer("up", ev.pos)
                elif ev.type == pygame.FINGERDOWN:
                    self.fingers.add(ev.finger_id)
                    if len(self.fingers) == 2 and self.state in ("driving", "range"):
                        self.finger = None   # a tap with two fingers shoots
                        self.fire() if self.state == "driving" else self.range_fire()
                elif ev.type == pygame.FINGERUP:
                    self.fingers.discard(ev.finger_id)
                elif ev.type in (getattr(pygame, "CONTROLLERDEVICEADDED", -1), getattr(pygame, "CONTROLLERDEVICEREMOVED", -1),
                                 getattr(pygame, "CONTROLLERAXISMOTION", -1), getattr(pygame, "CONTROLLERBUTTONDOWN", -1),
                                 getattr(pygame, "CONTROLLERBUTTONUP", -1)):
                    self.pad_event(ev)
                elif ev.type == pygame.WINDOWFOCUSLOST:
                    self.pause(True)
            self.step(dt)
            self.audio.pump()
            self.speech.pump()
            self.draw(dt)
        self.audio.silence()
        self.speech.close()
        pygame.quit()


def main():
    if "--version" in sys.argv:
        print(APP, VERSION)
        return
    Game().run()
    # Leave at once: everything is saved, and waiting for the natural voice's
    # background thread to wind down can make some systems report a crash.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
