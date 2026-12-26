package io.github.jhdrummer3.seebyear;

/** Everything that defines the game: stages, vehicles, upgrades and so on. Same as the computer version. */
final class Data {
    private Data() {}

    static final class Stage {
        final String name, goal;
        final int len, kmh, coins, cones, need, maxCones, time, prize;
        final double curves;
        Stage(String name, int len, int kmh, double curves, int coins, int cones, int need, int maxCones,
              int time, int prize, String goal) {
            this.name = name; this.len = len; this.kmh = kmh; this.curves = curves; this.coins = coins;
            this.cones = cones; this.need = need; this.maxCones = maxCones; this.time = time;
            this.prize = prize; this.goal = goal;
        }
    }

    static final Stage[] STAGES = {
        new Stage("First drive", 600, 50, 0, 4, 0, 0, 99, 0, 40,
            "A straight road. Stay between the edges and reach the finish. Grab coins if you can."),
        new Stage("Country curves", 1200, 70, 0.5, 5, 0, 0, 99, 0, 60,
            "The road bends left and right. A curve pushes you to the outside, so steer into the curve. Reach the finish."),
        new Stage("Coin hunt", 1500, 70, 0.5, 10, 0, 5, 99, 0, 80,
            "Coins chime ahead of you. Steer toward the chime to grab them. Collect at least 5 coins."),
        new Stage("Cone alley", 1600, 80, 0.6, 8, 10, 3, 2, 0, 100,
            "Traffic cones make a hollow knock. Steer away from them. Collect 3 coins and hit no more than 2 cones."),
        new Stage("Night run", 2200, 110, 0.9, 12, 14, 5, 3, 95, 150,
            "Fast and twisty. Reach the finish before time runs out, collect 5 coins, and hit no more than 3 cones."),
    };
    static final int[] PUPPIES = {1, 2, 2, 2, 3};
    static final String[] THEME = {"meadow", "forest", "farm", "works", "city"};

    static final class Difficulty {
        final String id, label;
        final double speed, curve, width, time, cash;
        final int crashes, powerups;
        Difficulty(String id, String label, double speed, double curve, double width, int crashes, double time,
                   int powerups, double cash) {
            this.id = id; this.label = label; this.speed = speed; this.curve = curve; this.width = width;
            this.crashes = crashes; this.time = time; this.powerups = powerups; this.cash = cash;
        }
    }

    static final Difficulty[] DIFFICULTY = {
        new Difficulty("easy", "Easy, slower and more forgiving", 0.8, 0.7, 0.36, 5, 1.3, 4, 1.0),
        new Difficulty("medium", "Medium", 1.0, 1.0, 0.28, 3, 1.0, 3, 1.25),
        new Difficulty("hard", "Hard, faster and more cash", 1.15, 1.15, 0.22, 2, 0.9, 2, 1.5),
    };

    static final class Vehicle {
        final String id, name, desc;
        final int price;
        final boolean electric;
        final int cyl, idle, redline, gears;
        final double uneven, top, accel, steer, grip, tough;
        Vehicle(String id, String name, int price, String desc, boolean electric, int cyl, double uneven, int idle,
                int redline, int gears, double top, double accel, double steer, double grip, double tough) {
            this.id = id; this.name = name; this.price = price; this.desc = desc; this.electric = electric;
            this.cyl = cyl; this.uneven = uneven; this.idle = idle; this.redline = redline; this.gears = gears;
            this.top = top; this.accel = accel; this.steer = steer; this.grip = grip; this.tough = tough;
        }
    }

    // Engine patterns follow real engines: a four-stroke engine fires each cylinder once
    // every two turns. "uneven" is how lumpy the firing is.
    static final Vehicle[] VEHICLES = {
        new Vehicle("hatch", "Little Hatchback", 0, "A friendly little 4 cylinder car. Easy to drive.",
            false, 4, 0.08, 850, 6500, 5, 1.0, 1.0, 1.0, 1.0, 1.0),
        new Vehicle("pickup", "Pickup Truck", 250,
            "A big V8 that burbles and rumbles. Tough, so cones and gravel slow it down less.",
            false, 8, 0.45, 650, 5500, 4, 1.0, 0.9, 0.95, 1.1, 1.6),
        new Vehicle("electric", "Electric Car", 400,
            "A quiet electric motor whine and very quick speed up. Steers smoothly.",
            true, 0, 0, 0, 0, 1, 1.05, 2.0, 1.15, 1.1, 1.0),
        new Vehicle("sports", "Sports Car", 700, "A high revving 6 cylinder with 6 gears. Fast, with sharp steering.",
            false, 6, 0.12, 950, 8000, 6, 1.15, 1.4, 1.2, 1.2, 1.0),
        new Vehicle("motorcycle", "Motorcycle", 900, "A V twin motorcycle that goes potato potato. The best steering of all.",
            false, 2, 1.0, 1000, 9000, 5, 1.15, 1.6, 1.4, 1.0, 0.8),
        new Vehicle("racecar", "Race Car", 1500, "A screaming race engine that revs to 12000. The fastest vehicle in the game.",
            false, 8, 0.04, 1500, 12000, 6, 1.3, 1.8, 1.3, 1.4, 1.0),
    };

    static Vehicle vehicle(String id) {
        for (Vehicle v : VEHICLES) if (v.id.equals(id)) return v;
        return VEHICLES[0];
    }

    static final String[][] UPGRADES = {
        {"engine", "Engine", "Higher top speed and quicker speed up."},
        {"steering", "Steering", "Turns faster."},
        {"tires", "Tires", "Curves push you less, and you keep more speed off the road."},
        {"bumper", "Bumper", "Cones and gravel slow you down less."},
    };
    static final int[] UPGRADE_COST = {80, 160, 300};
    static final int MAX_LEVEL = 3;

    static final String[] POWER_IDS = {"magnet", "shield", "turbo", "autopilot"};
    static final String[] POWER_NAMES = {"Magnet", "Shield", "Turbo", "Autopilot"};
    static final String[] POWER_DESC = {"Coins come to you for 10 seconds.", "Your next cone or crash will not count.",
        "Extra speed for 6 seconds.", "The car steers itself to the middle for 8 seconds."};
    static final int[] POWER_SECS = {10, 0, 6, 8};

    static final String[][] ACHIEVEMENTS = {
        {"first_finish", "First Finish", "Finish any stage."},
        {"clean", "Clean Driver", "Finish a stage without leaving the road or crashing."},
        {"coin_sweep", "Coin Sweep", "Collect every coin in a stage."},
        {"cone_dodger", "Cone Dodger", "Finish a stage that has cones without hitting any."},
        {"piggy_bank", "Piggy Bank", "Collect 100 coins in total."},
        {"power_up", "Power Up", "Pick up your first power up."},
        {"power_player", "Power Player", "Pick up 20 power ups in total."},
        {"new_wheels", "New Wheels", "Buy a new vehicle."},
        {"tuned_up", "Tuned Up", "Buy your first upgrade."},
        {"fully_loaded", "Fully Loaded", "Upgrade everything on one vehicle to the top level."},
        {"collector", "Car Collector", "Own every vehicle."},
        {"night_owl", "Night Owl", "Pass the Night run."},
        {"champion", "Champion", "Pass every stage."},
        {"big_saver", "Big Saver", "Have 1000 cash at once."},
        {"puppy_protector", "Puppy Protector", "Help 10 puppies cross the street safely."},
    };
    static final int ACHIEVEMENT_CASH = 50, COIN_CASH = 10, CLEAN_BONUS = 25, PUPPY_CASH = 15;

    static final String[][] EDGE = {
        {"rumble", "Rumble strip, a bumpy brrr"}, {"gravel", "Gravel, a crunchy crackle"},
        {"beeps", "Warning beeps, faster when closer"}, {"tone", "Rising tone, higher when closer"}};
    static final String[][] GUIDE = {{"soft", "Soft"}, {"loud", "Loud"}, {"off", "Off"}};
    static final String[][] SPEED = {{"auto", "Automatic, you only steer"}, {"manual", "Buttons, Go and Brake"}};
    static final String[][] ENGINE_VOL = {{"1.0", "Full"}, {"0.5", "Quiet"}, {"0.0", "Off"}};
    static final String[][] VOLUME = {{"0.45", "Low"}, {"0.7", "Medium"}, {"1.0", "High"}};
    static final String[][] SPEECH = {{"auto", "TalkBack when it is on, otherwise the phone voice"},
        {"voice", "Always the phone voice"}, {"talkback", "Always TalkBack"}};
    static final String[][] ORIENTATION = {{"landscape", "Landscape, held sideways"},
        {"portrait", "Portrait, held upright"}, {"auto", "Turns with the phone"}};
    static final String[][] TILT = {{"normal", "Normal"}, {"reversed", "Reversed"}};
    static final String[][] RATE = {{"1.0", "Normal"}, {"1.4", "Fast"}, {"1.8", "Very fast"}, {"0.8", "Slow"}};

    static final String[] HELP = {
        "See by Ear is a driving game you play with your ears. Headphones work best, because sounds come from the left or the right.",
        "Tilt the phone left or right to steer, like a steering wheel. You can hold it sideways or upright: change Screen direction in Settings.",
        "Each stage starts with you standing next to your vehicle. Press Get in, then Engine, then Start race.",
        "You can press Engine at any time to turn the engine off or on. With the engine off you slow down and stop. Press Get out when you are stopped.",
        "Brake slows you down. With TalkBack on, double tap Brake to hold it, and again to let go.",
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
        "Status tells your speed, where you are on the road, and how far to go.",
        "With a keyboard: arrows steer, E gets in or out, I starts the engine, Enter starts the race, S status, P pause, Control stops speech, Tab repeats, Escape goes back.",
    };
}
