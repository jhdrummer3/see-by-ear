# See by Ear

A driving game you play with your ears. Made for blind and sighted players.

By Joshua Hildebrand (jhdrummer3), Tanya Marie Powers and Jackson Walker Greenwood.

Steer by sound. When you drift toward the edge of the road you hear it on
that side: a rumble strip, gravel, warning beeps or a rising tone, your
choice. Coins ring like little bells, traffic cones knock, power ups go
bloop bloop, and a soft ping comes from the middle of the road. The game
talks to you through Speech Dispatcher.

## Sound

There are no sound files. Every sound is made live at 48,000 samples a
second in 32-bit floating point stereo, which is 3072 kbps, more than nine
times the data rate of a 320 kbps MP3, with no compression loss. A soft
limiter keeps loud moments from distorting. The sounds follow the
patterns of the real thing:

- Engines are built from their firing pulses: a four-stroke engine fires
  each cylinder once every two turns. An inline four is smooth, a V8 burbles,
  a V-twin motorcycle goes potato-potato, and a race engine screams to
  12,000 rpm. Engines shift through their gears as you speed up.
- The electric car whines like a real motor and plays a soft hum at low
  speed, like real electric cars do so people can hear them.
- Tire roar and wind grow with speed.
- Rumble strip grooves are 30 centimetres apart, so you hear separate thumps
  when slow and a buzzing brrr that rises in pitch when fast.
- Gravel is thousands of tiny stone clicks at random.
- Coins use the pitch ratios of a real small bell. A crash is a thump,
  crunching metal and bits of glass.

## Playing

- Each stage starts with you standing next to your vehicle. Press E to get
  in (you hear the door, the seat and the seatbelt), I to start the engine,
  then Enter to race. Press I at any time to turn the engine off or on, and
  E to get out when you are stopped.

- Five stages: First drive, Country curves, Coin hunt, Cone alley, Night run.
- Earn cash: 10 for each coin, a prize for passing a stage (double the first
  time), and a bonus for clean driving.
- Shop: six vehicles, from the Little Hatchback to the Race Car.
- Upgrades for each vehicle: engine, steering, tires and bumper.
- Power ups on the road: magnet, shield, turbo and autopilot.
- Puppies run out into the street. You hear them bark from their side and
  their paws on the road. Steer around them, or slow down and wait while
  they cross, for 15 cash each. No puppy is ever hurt: if you come too
  fast, it jumps out of the way and the game asks you to slow down.
- 15 achievements, each worth 50 cash, including Puppy Protector.
- Difficulty on the main menu: Easy (the default), Medium or Hard. Hard pays the most cash.

## Install

    ./install.sh

Then open See by Ear from the applications menu, under Games.
To remove it: ./uninstall.sh

## Visuals

For sighted players and helpers, the window shows a 3D road with curves,
rumble strips, coins, cones, power ups and a checkered finish line, with
your vehicle seen from behind. Each vehicle has its own look, with a shadow
underneath, and the engine puffs exhaust. Every stage has its own scenery:
a meadow with bushes and flowers, a forest of pines, farmland with fences,
hay bales and a red barn, a construction zone with barriers and warning
signs, and a night city with street lamps, lit windows and headlights.
Yellow signs warn of curves ahead, clouds drift across the sky, and power
ups show on screen: a shield bubble, a magnet glow, and turbo flames with
speed lines. A dashboard shows speed,
gear, a progress bar, cash, coins and power ups. Menus show the full list
with the chosen item highlighted, and the bottom of the screen always shows
what the game just said. The window can be made any size.

## Screen readers

The game talks through Speech Dispatcher with the same voice and speed as
the Linda screen reader, read from Linda's settings. You can pick another
voice or speed in Settings. The screen reader waits while the game talks
instead of cutting it off. Control stops the speech and Tab repeats it,
anywhere in the game.

## Keys

- Menus: Up and Down move, Left and Right change a setting, Enter chooses,
  Escape goes back. Escape twice on the main menu quits.
- Driving: E get in or out, I engine on or off, Left and Right steer,
  Down brakes, Up speeds up if speed control is set to arrow keys,
  S status, O goal, P or Space pause, H keys, Escape back to the menu.
- Anywhere: Control stops speech, Tab repeats the last thing said.

Settings are saved in ~/.config/see-by-ear/settings.json and your cash,
vehicles and achievements in ~/.local/share/see-by-ear/progress.json.

## Android

The android folder has an Android version of the same game, written in
Java. Tilt the phone like a steering wheel to steer. Settings has a Screen
direction choice: landscape (sideways, the default), portrait (upright,
with the road picture at the top and the menus and buttons below), or
turning with the phone.
Buttons along the bottom get in and out, start and stop the engine, start
the race, brake, give the status and pause. Menus are normal Android
buttons that TalkBack reads, and while TalkBack is on the game speaks
through it; otherwise it uses the phone's voice. A Bluetooth or USB
keyboard works with the same keys as the computer version.

Build it with:

    cd android && nix-shell sdk.nix --run ./build.sh

Then install build/SeeByEar.apk, for example with
adb install -r android/build/SeeByEar.apk.
Keep android/release.keystore safe: updates must be signed with it.

## License

GPL-3.0 or later. Copyright (C) 2026 Joshua Hildebrand, Tanya Marie Powers
and Jackson Walker Greenwood. See the LICENSE file.
