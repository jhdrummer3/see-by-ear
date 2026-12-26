package io.github.jhdrummer3.seebyear;

/** Everything that defines the game: stages, vehicles, upgrades and so on. Same as the computer version. */
final class Data {
    private Data() {}

    static final class Stage {
        final String name, goal, theme;
        final int len, kmh, coins, cones, need, maxCones, time, prize, bombs, targets, needTargets;
        final double curves;
        final boolean night;
        int puppies = -1;   // -1: use the PUPPIES table
        Stage(String name, int len, int kmh, double curves, int coins, int cones, int need, int maxCones,
              int time, int prize, String theme, boolean night, int bombs, int targets, int needTargets, String goal) {
            this.name = name; this.len = len; this.kmh = kmh; this.curves = curves; this.coins = coins;
            this.cones = cones; this.need = need; this.maxCones = maxCones; this.time = time;
            this.prize = prize; this.theme = theme; this.night = night; this.bombs = bombs; this.targets = targets;
            this.needTargets = needTargets; this.goal = goal;
        }
    }

    // Bombs tick on the road; targets hum and can be shot.
    static final Stage[] STAGES = {
        new Stage("First drive", 600, 50, 0, 4, 0, 0, 99, 0, 40, "meadow", false, 0, 0, 0,
            "A straight road. Stay between the edges and reach the finish. Grab coins if you can."),
        new Stage("Country curves", 1200, 70, 0.5, 5, 0, 0, 99, 0, 60, "forest", false, 0, 0, 0,
            "The road bends left and right. A curve pushes you to the outside, so steer into the curve. Reach the finish."),
        new Stage("Coin hunt", 1500, 70, 0.5, 10, 0, 5, 99, 0, 80, "farm", false, 0, 0, 0,
            "Coins chime ahead of you. Steer toward the chime to grab them. Collect at least 5 coins."),
        new Stage("Cone alley", 1600, 80, 0.6, 8, 10, 3, 2, 0, 100, "works", false, 0, 0, 0,
            "Traffic cones make a hollow knock. Steer away from them. Collect 3 coins and hit no more than 2 cones."),
        new Stage("Night run", 2200, 110, 0.9, 12, 14, 5, 3, 95, 150, "city", true, 0, 0, 0,
            "Fast and twisty. Reach the finish before time runs out, collect 5 coins, and hit no more than 3 cones."),
        new Stage("Desert highway", 2000, 100, 0.5, 10, 0, 4, 99, 0, 170, "desert", false, 6, 0, 0,
            "Bombs tick on the road, faster as you get close. Steer away from the ticking, or press Fire to shoot a bomb for cash. Collect 4 coins."),
        new Stage("Target practice", 1800, 80, 0.4, 6, 0, 0, 99, 0, 180, "farm", false, 0, 10, 5,
            "Targets hum ahead of you. Steer until the hum is straight ahead, then press Fire to shoot. Hit at least 5 targets."),
        new Stage("Mountain pass", 2400, 95, 1.1, 12, 8, 6, 3, 0, 200, "mountain", false, 0, 0, 0,
            "Sharp curves up and over the mountain. Collect 6 coins and hit no more than 3 cones."),
        new Stage("Bomb alley", 2400, 105, 0.8, 10, 8, 4, 3, 0, 230, "works", false, 10, 4, 0,
            "Bombs, cones and targets. Shoot or dodge the bombs, collect 4 coins and hit no more than 3 cones."),
        new Stage("Grand finale", 3000, 120, 1.0, 15, 12, 6, 4, 125, 300, "city", true, 10, 8, 3,
            "Everything at once, at night, against the clock. Collect 6 coins, hit 3 targets, and hit no more than 4 cones before time runs out."),
        new Stage("Straightaway", 3000, 160, 0, 16, 0, 10, 99, 0, 200, "desert", false, 0, 0, 0,
            "A long, straight road with no curves, cones or bombs. Go as fast as your vehicle can, and collect at least 10 coins."),
    };
    static final int STRAIGHT = 10;   // the Straightaway's place in STAGES

    // ------------------------------------------------------------ the 1000 levels
    // Levels are made from their number, the same way every time and on every device: longer,
    // faster and twistier as you go, with cones from level 6, bombs from 30 and targets from 40.
    // Every 25th level is a straight sprint, every 50th a boss level. The computer version uses
    // the same recipe, so level 123 is the same everywhere.
    static final int LEVELS = 1000;
    static final String[] LEVEL_THEMES = {"meadow", "forest", "farm", "works", "city", "desert", "mountain"};
    static final String[] THEME_NAMES = {"Meadow", "Forest", "Farmland", "Road works", "City", "Desert", "Mountains"};

    /** A number from 0 to 1 that is always the same for a level and a question k. */
    static double levelHash(int n, int k) {
        long x = (n * 7919L + k * 104729L + 12345L) & 0xFFFFFFFFL;
        x ^= x >>> 16;
        x = (x * 0x45D9F3BL) & 0xFFFFFFFFL;
        x ^= x >>> 16;
        x = (x * 0x45D9F3BL) & 0xFFFFFFFFL;
        x ^= x >>> 16;
        return x / 4294967296.0;
    }

    static Stage levelStage(int n) {
        double t = (n - 1) / (double) (LEVELS - 1), ease = t * (2 - t);
        int ti = n <= 3 ? 0 : (int) (levelHash(n, 1) * LEVEL_THEMES.length);
        boolean night = n > 10 && levelHash(n, 2) < 0.1 + 0.25 * t;
        boolean boss = n % 50 == 0, straight = n % 25 == 0 && !boss;
        int length = (int) ((600 + 2400 * ease + 400 * levelHash(n, 3)) / 50) * 50;
        int kmh = (int) (50 + 110 * t + 15 * levelHash(n, 4));
        double curves = straight ? 0.0 : Math.min(1.3, 0.1 + 1.1 * ease + 0.2 * levelHash(n, 5));
        int coins = 4 + length / 150;
        int cones = (n <= 5 || straight) ? 0 : (int) (length / 200.0 * (0.2 + 0.8 * ease) * (0.5 + levelHash(n, 6)));
        int bombs = 0;
        if (n >= 30 && !straight && (boss || levelHash(n, 7) < 0.35 + 0.4 * t)) bombs = (int) (length / 300.0 * (0.3 + 0.7 * t));
        int targets = 0;
        if (n >= 40 && !straight && (boss || levelHash(n, 8) < 0.4)) targets = (int) (length / 300.0 * 0.5);
        int puppies = straight ? 0 : (int) (levelHash(n, 9) * 3);
        String[] kinds = {"finish", "coins", "cones", "time", "targets"};
        String kind = boss ? "boss" : (straight ? "straight" : kinds[n % 5]);
        if ((kind.equals("targets") && targets == 0) || (kind.equals("cones") && cones == 0)) kind = "coins";
        boolean b = kind.equals("boss");
        int need = (kind.equals("coins") || b || kind.equals("straight")) ? coins / 2 : 0;
        int maxCones = (kind.equals("cones") || b) ? Math.max(1, cones / 4) : 99;
        int secs = (kind.equals("time") || b) ? (int) (length / (kmh / 3.6) * 1.35) + 10 : 0;
        int needTargets = (kind.equals("targets") || b) && targets > 0 ? Math.max(1, targets / 2) : 0;
        StringBuilder goal = new StringBuilder();
        if (boss) goal.append("Boss level! Everything at once. ");
        else if (straight) goal.append("A straight sprint with no curves, cones or bombs. Go fast. ");
        goal.append("Reach the finish.");
        if (need > 0) goal.append(" Collect ").append(need).append(" coins.");
        if (maxCones < 99) goal.append(" Hit no more than ").append(maxCones).append(maxCones == 1 ? " cone." : " cones.");
        if (secs > 0) goal.append(" Beat the clock.");
        if (needTargets > 0) goal.append(" Hit ").append(needTargets).append(needTargets == 1 ? " target." : " targets.");
        if (bombs > 0) goal.append(" Bombs tick on this road.");
        String name = boss ? "Boss level" : (straight ? "Straight sprint" : THEME_NAMES[ti]);
        Stage st = new Stage("Level " + n + ": " + name + (night ? " at night" : ""), length, kmh, curves, coins, cones, need, maxCones,
            secs, (40 + 2 * n) * (boss ? 3 : 1), LEVEL_THEMES[ti], night, bombs, targets, needTargets, goal.toString());
        st.puppies = puppies;
        return st;
    }
    static final int[] PUPPIES = {1, 2, 2, 2, 3, 2, 2, 3, 2, 3, 0};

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
        final double uneven, top, accel, steer, grip, tough, res;
        Vehicle(String id, String name, int price, String desc, boolean electric, int cyl, double uneven, int idle,
                int redline, int gears, double res, double top, double accel, double steer, double grip, double tough) {
            this.id = id; this.name = name; this.price = price; this.desc = desc; this.electric = electric;
            this.cyl = cyl; this.uneven = uneven; this.idle = idle; this.redline = redline; this.gears = gears;
            this.res = res; this.top = top; this.accel = accel; this.steer = steer; this.grip = grip; this.tough = tough;
        }
    }

    // Engine patterns follow real engines: a four-stroke engine fires each cylinder once
    // every two turns. "uneven" is how lumpy the firing is. "res" is the pitch the exhaust rings at.
    static final Vehicle[] VEHICLES = {
        new Vehicle("hatch", "Little Hatchback", 0, "A friendly little 4 cylinder car. Easy to drive.",
            false, 4, 0.08, 850, 6500, 5, 170, 1.0, 1.0, 1.0, 1.0, 1.0),
        new Vehicle("pickup", "Pickup Truck", 250,
            "A big V8 that burbles and rumbles. Tough, so cones and gravel slow it down less.",
            false, 8, 0.45, 650, 5500, 4, 110, 1.0, 0.9, 0.95, 1.1, 1.6),
        new Vehicle("electric", "Electric Car", 400,
            "A quiet electric motor whine and very quick speed up. Steers smoothly.",
            true, 0, 0, 0, 0, 1, 0, 1.05, 2.0, 1.15, 1.1, 1.0),
        new Vehicle("sports", "Sports Car", 700, "A high revving 6 cylinder with 6 gears. Fast, with sharp steering.",
            false, 6, 0.12, 950, 8000, 6, 270, 1.15, 1.4, 1.2, 1.2, 1.0),
        new Vehicle("motorcycle", "Motorcycle", 900, "A V twin motorcycle that goes potato potato. The best steering of all.",
            false, 2, 1.0, 1000, 9000, 5, 140, 1.15, 1.6, 1.4, 1.0, 0.8),
        new Vehicle("racecar", "Race Car", 1500, "A screaming race engine that revs to 12000. Very fast, with super grip.",
            false, 8, 0.04, 1500, 12000, 6, 420, 1.3, 1.8, 1.3, 1.4, 1.0),
        new Vehicle("muscle", "Muscle Car", 1100, "A loud V8 with a lumpy idle that shakes the windows. Big power, heavy steering.",
            false, 8, 0.7, 700, 6500, 4, 95, 1.2, 1.5, 1.0, 1.0, 1.2),
        new Vehicle("rally", "Rally Car", 1300, "A tough turbo 4 cylinder rally car. Amazing grip in curves and off the road.",
            false, 4, 0.12, 1000, 8500, 6, 230, 1.15, 1.6, 1.35, 1.6, 1.3),
        new Vehicle("monster", "Monster Truck", 1800, "Giant tires and a huge supercharged V8. Cones and gravel barely slow it down.",
            false, 8, 0.5, 600, 5000, 3, 80, 1.05, 1.1, 0.9, 1.3, 3.0),
        new Vehicle("supercar", "Supercar", 3000, "A smooth V12 that howls all the way to 9500.",
            false, 12, 0.03, 1000, 9500, 7, 330, 1.45, 2.1, 1.35, 1.5, 1.0),
        new Vehicle("roadster", "Classic Roadster", 800, "An old open top 4 cylinder with a happy, raspy little engine. Light and nimble.",
            false, 4, 0.2, 800, 6000, 4, 150, 1.05, 1.1, 1.25, 1.05, 0.9),
        new Vehicle("buggy", "Off-road Buggy", 1200, "A rattly 4 cylinder buggy with long legs. Gravel and cones hardly slow it down.",
            false, 4, 0.3, 900, 7000, 5, 190, 1.05, 1.4, 1.2, 1.3, 2.0),
        new Vehicle("drift", "Drift Coupe", 1600, "A turbo 6 cylinder coupe made to slide. The sharpest steering of any car.",
            false, 6, 0.15, 900, 8500, 6, 250, 1.2, 1.5, 1.45, 1.1, 1.0),
        new Vehicle("hyper_ev", "Electric Hypercar", 5000, "Four electric motors. Silent, and it leaps forward faster than anything else.",
            true, 0, 0, 0, 0, 1, 0, 1.5, 3.0, 1.4, 1.6, 1.0),
        new Vehicle("hypercar", "Hypercar", 8000, "A V10 that shrieks to 10500. The fastest vehicle in the game.",
            false, 10, 0.05, 1100, 10500, 7, 380, 1.6, 2.4, 1.4, 1.7, 1.1),
    };

    /** New vehicles are drawn with the shape of an older one, in their own colour. */
    static String base(String id) {
        switch (id) {
            case "roadster": return "hatch";
            case "buggy": return "rally";
            case "drift": return "sports";
            case "hyper_ev": return "electric";
            case "hypercar": return "supercar";
            default: return id;
        }
    }

    // Mods: parts bought once for a vehicle, then put on or taken off for free.
    // id, name, price, engine part (1) or not, exclusive group, top, accel, steer, tough, description
    static final class Mod {
        final String id, name, group, desc;
        final int price;
        final boolean engine;
        final double top, accel, steer, tough;
        Mod(String id, String name, int price, boolean engine, String group, double top, double accel, double steer, double tough, String desc) {
            this.id = id; this.name = name; this.price = price; this.engine = engine; this.group = group;
            this.top = top; this.accel = accel; this.steer = steer; this.tough = tough; this.desc = desc;
        }
    }
    static final Mod[] MODS = {
        new Mod("big_engine", "Bigger engine", 600, true, "", 0.08, 0.2, 0, 0,
            "8 percent more top speed and 20 percent quicker speed up. A deeper, louder engine."),
        new Mod("turbo", "Turbocharger", 900, true, "boost", 0.06, 0.3, 0, 0,
            "6 percent more top speed and 30 percent quicker speed up. It whistles as it spools up, and goes pssh when you shift."),
        new Mod("supercharger", "Supercharger", 1000, true, "boost", 0.05, 0.35, 0, 0,
            "5 percent more top speed and 35 percent quicker speed up. A whine that rises with the engine. You can have a turbocharger or a supercharger, not both."),
        new Mod("exhaust", "Sport exhaust", 350, true, "", 0.03, 0, 0, 0,
            "3 percent more top speed. A louder, rougher exhaust that pops and crackles when you shift."),
        new Mod("gearbox", "Racing gearbox", 500, false, "", 0, 0.1, 0, 0, "Faster gear changes and 10 percent quicker speed up."),
        new Mod("lightweight", "Lightweight body", 700, false, "", 0, 0.15, 0.1, -0.15,
            "15 percent quicker speed up and 10 percent sharper steering, but cones slow you down more."),
        new Mod("brakes", "Racing brakes", 300, false, "", 0, 0, 0, 0, "Stops much faster when you brake."),
        new Mod("suspension", "Off-road suspension", 450, false, "", 0, 0, 0, 0, "Keeps much more speed off the road and on gravel."),
        new Mod("armor", "Armor plating", 800, false, "", 0, 0, 0, 0, "The first bomb in each race only slows you down instead of crashing you."),
    };
    static Mod mod(String id) { for (Mod m : MODS) if (m.id.equals(id)) return m; return null; }

    // Career: chapters of events. kind: race, coins, clean, shoot or time.
    static final class Event {
        final String name, kind, need;
        final int stage, place, rivals, target, cash;
        final double skill;
        Event(String name, int stage, String kind, int place, int rivals, double skill, int target, int cash) {
            this(name, stage, kind, place, rivals, skill, target, cash, "");
        }
        Event(String name, int stage, String kind, int place, int rivals, double skill, int target, int cash, String need) {
            this.name = name; this.stage = stage; this.kind = kind; this.place = place; this.rivals = rivals;
            this.skill = skill; this.target = target; this.cash = cash; this.need = need;
        }
    }
    // Straightaway challenges work like career events, as a fifth group after the chapters.
    // A speed challenge ends the moment you reach the speed. "need" is a mod that must be on.
    static final int STRAIGHT_C = 4;
    static Event speed(String n, int kmh, String need, int cash) { return new Event(n, STRAIGHT, "speed", 0, 0, 0, kmh, cash, need); }
    static final Event[] STRAIGHT_EVENTS = {
        new Event("Coin run", STRAIGHT, "coins", 0, 0, 0, 14, 200), speed("Speed run", 150, "", 150), speed("Fast lane", 200, "", 250),
        speed("Boost run", 220, "boost", 400), speed("Big engine run", 240, "big_engine", 450), speed("Top speed", 300, "", 600),
    };
    static Event[] events(int c) { return c == STRAIGHT_C ? STRAIGHT_EVENTS : CAREER[c]; }
    static Event race(String n, int st, int place, double skill, int cash) { return new Event(n, st, "race", place, 3, skill, 0, cash); }
    static Event goal(String n, int st, String kind, int target, int cash) { return new Event(n, st, kind, 0, 0, 0, target, cash); }
    static final String[] CHAPTERS = {"Rookie", "Street", "Pro", "Legend"};
    static final int[] CHAPTER_BONUS = {500, 1000, 2000, 5000};
    static final Event[][] CAREER = {
        {race("First rivals", 0, 3, 0.82, 150), goal("Coin dash", 2, "coins", 6, 120), goal("Clean lap", 1, "clean", 0, 150),
         race("Country showdown", 1, 1, 0.88, 250)},
        {race("Cone weaver", 3, 2, 0.92, 300), goal("Bomb squad", 5, "shoot", 4, 300), goal("Against the clock", 2, "time", 1, 300),
         race("Night street race", 4, 1, 0.96, 450)},
        {race("Desert duel", 5, 1, 1.0, 550), goal("Marksman", 6, "shoot", 8, 500), goal("Mountain clean run", 7, "clean", 0, 550),
         race("Bomb alley brawl", 8, 1, 1.03, 700)},
        {goal("Golden mountain", 7, "time", 0, 800), race("King of the mountain", 7, 1, 1.06, 900),
         goal("Demolition expert", 8, "shoot", 10, 800), race("Final showdown", 9, 1, 1.1, 1500)},
    };
    static final String[] RIVAL_NAMES = {"Ace", "Blaze", "Viper", "Nova", "Diesel", "Ghost", "Jet", "Rocket", "Storm", "Flash", "Tank", "Comet"};

    static final String[][] MISSIONS = {
        {"coin_collector", "Coin Collector", "Collect 8 coins in one race.", "150"},
        {"bomb_disposal", "Bomb Disposal", "Shoot 4 bombs in one race.", "200"},
        {"sharp_eye", "Sharp Eye", "Hit 8 targets in one race.", "250"},
        {"speed_trap", "Speed Trap", "Reach 180 kilometers an hour.", "250"},
        {"nitro_junkie", "Nitro Junkie", "Fire 3 nitrous bottles in one race.", "150"},
        {"puppy_pal", "Puppy Pal", "Help 3 puppies cross in one race.", "150"},
        {"flawless_finale", "Flawless Finale", "Pass the Grand finale without crashing.", "400"},
        {"first_win", "First Win", "Win a career race.", "200"},
        {"podium_regular", "Podium Regular", "Finish in the top 3 in 5 career races.", "300"},
        {"mechanic", "Mechanic", "Put on 3 mods.", "150"},
        {"gold_standard", "Gold Standard", "Win gold in 3 time trials.", "400"},
        {"marathon", "Marathon", "Drive 25 kilometers in total.", "200"},
        {"range_ace", "Range Ace", "Score 20 in the shooting range.", "250"},
        {"full_garage", "Full Garage", "Own 8 vehicles.", "500"},
        {"rookie_graduate", "Rookie Graduate", "Finish the Rookie chapter of the career.", "300"},
    };
    static final int MAX_PROFILES = 4;

    static Vehicle vehicle(String id) {
        for (Vehicle v : VEHICLES) if (v.id.equals(id)) return v;
        return VEHICLES[0];
    }

    static final String[][] UPGRADES = {
        {"engine", "Engine", "Higher top speed and quicker speed up."},
        {"steering", "Steering", "Turns faster."},
        {"tires", "Tires", "Curves push you less, and you keep more speed off the road."},
        {"bumper", "Bumper", "Cones and gravel slow you down less."},
        {"nitrous", "Nitrous tank", "Start each stage with one more nitrous bottle for each level."},
    };
    static final int N_UPGRADES = 5;
    static final int[] UPGRADE_COST = {80, 160, 300};
    static final int MAX_LEVEL = 3;

    static final String[] POWER_IDS = {"magnet", "shield", "turbo", "autopilot", "nitrous"};
    static final String[] POWER_NAMES = {"Magnet", "Shield", "Turbo", "Autopilot", "Nitrous"};
    static final String[] POWER_DESC = {"Coins come to you for 10 seconds.", "Your next cone or crash will not count.",
        "Extra speed for 6 seconds.", "The car steers itself to the middle for 8 seconds.",
        "A nitrous bottle. Press Nitrous to fire it for a huge burst of speed."};
    static final int[] POWER_SECS = {10, 0, 6, 8, 0};
    static final double NITROUS_SECS = 3.0, SHOT_RANGE = 75, SHOT_GAP = 0.35;
    static final int NITROUS_MAX = 5, TARGET_CASH = 20, BOMB_CASH = 25, NEW_BEST_CASH = 40, RANGE_SECS = 45, RANGE_HIT_CASH = 10;
    static final String[] MEDAL_IDS = {"gold", "silver", "bronze"};
    static final String[] MEDAL_NAMES = {"Gold", "Silver", "Bronze"};
    static final double[] MEDAL_FACTOR = {0.95, 1.05, 1.2};
    static final int[] MEDAL_CASH = {150, 90, 50};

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
        {"sharpshooter", "Sharpshooter", "Shoot 10 targets on the road."},
        {"bomb_squad", "Bomb Squad", "Shoot 10 bombs."},
        {"bomb_dodger", "Bomb Dodger", "Pass a stage that has bombs without hitting any."},
        {"nitro_rush", "Nitro Rush", "Fire nitrous 10 times."},
        {"speed_demon", "Speed Demon", "Reach 200 kilometers an hour."},
        {"on_the_clock", "On the Clock", "Win any medal in a time trial."},
        {"gold_rush", "Gold Rush", "Win a gold medal in a time trial."},
        {"medal_case", "Medal Case", "Win a medal in 5 different time trials."},
        {"range_rookie", "Range Rookie", "Score 10 in the shooting range."},
        {"range_master", "Range Master", "Score 25 in the shooting range."},
        {"mountain_goat", "Mountain Goat", "Pass the Mountain pass."},
        {"road_warrior", "Road Warrior", "Drive 100 kilometers in total."},
        {"high_roller", "High Roller", "Have 5000 cash at once."},
        {"level_50", "Road Tripper", "Pass level 50."},
        {"level_100", "Century Driver", "Pass level 100."},
        {"level_400", "Long Hauler", "Pass level 400."},
        {"level_800", "Highway Hero", "Pass level 800."},
        {"level_1000", "Road Legend", "Pass all 1000 levels."},
    };
    static final int ACHIEVEMENT_CASH = 50, COIN_CASH = 10, CLEAN_BONUS = 25, PUPPY_CASH = 15;

    static final String[][] EDGE = {
        {"rumble", "Rumble strip, a bumpy brrr"}, {"gravel", "Gravel, a crunchy crackle"},
        {"beeps", "Warning beeps, faster when closer"}, {"tone", "Rising tone, higher when closer"}};
    static final String[][] GUIDE = {{"soft", "Soft"}, {"loud", "Loud"}, {"off", "Off"}};
    static final String[][] SPEED = {{"auto", "Automatic, you only steer"}, {"manual", "Buttons, Go and Brake"}};
    static final String[][] ENGINE_VOL = {{"1.0", "Full"}, {"0.5", "Quiet"}, {"0.0", "Off"}};
    static final String[][] VOLUME = {{"0.45", "Low"}, {"0.7", "Medium"}, {"1.0", "High"}};
    // Self voicing: whether the game speaks for itself, or TalkBack speaks for it.
    static final String[][] SPEECH = {{"auto", "Automatic: on when TalkBack is off, off when TalkBack is on"},
        {"voice", "On: the game always speaks for itself, with the phone's voice"},
        {"talkback", "Off: TalkBack speaks for the game"}};
    // Explicit trash talk, only when Rival taunts is set to Explicit. Swearing and insults, for adults.
    static final String[][] TAUNTS_EXPLICIT = {
        {"You are going down, asshole!", "Get ready to eat my exhaust, you slow piece of shit!", "I am gonna kick your ass!", "Hope you said goodbye to your crappy car!", "Come on, dumbass!"},
        {"Eat my dust, jackass!", "Move your ass!", "Later, loser! Damn, you are slow!", "See ya, sucker!", "Out of my way, dipshit!", "What the hell are you driving, a shopping cart?"},
        {"Son of a bitch!", "Oh, hell no!", "You lucky bastard!", "Damn it! I will get you!", "That was bullshit!"},
        {"Take that, asshole!", "Boom, bitch!", "How did that feel, dumbass?", "Right in your stupid bumper!", "Suck on that!"},
        {"Burn, baby, burn!", "Blew your ass up!", "Go cry to your mommy, loser!", "That is what you get, jackass!", "Rest in pieces, sucker!"},
        {"What the hell, man?", "Son of a bitch, my car!", "You will pay for that, asshole!", "Ow! Damn it!", "Cheap shot, you bastard!"},
        {"Oh, shit! My car!", "God damn it!", "You son of a bitch!", "Well, fuck me!", "This is bullshit!"},
        {"Hold still, damn it!", "Shit, missed!", "Quit dodging, you coward!", "Damn, you are slippery!"},
        {"Suck it, loser!", "Winner, bitches!", "Damn, that was easy!", "Too slow, dumbass!"},
    };
    static final String[][] TAUNT_OPTS = {{"on", "Friendly: rivals mock you, fit for every age"},
        {"explicit", "Explicit: rivals swear and talk crude trash, for adults"}, {"off", "Off"}};
    // What rivals say to mock you. Friendly trash talk, fit for every age.
    static final String[] TAUNT_KINDS = {"start", "pass", "passed", "hit", "destroy", "hurt", "wreck", "miss", "win"};
    static final String[][] TAUNTS = {
        {"Ready to lose?", "Try to keep up!", "This will be easy!", "Hope you brought a map, you will be behind me!", "I have seen faster turtles!"},
        {"Eat my dust!", "Too slow!", "See you at the finish!", "Later, slowpoke!", "Is that all you have got?", "Bye bye!", "Beep beep, coming through!"},
        {"No fair!", "I will catch you!", "Do not get comfy up there!", "Lucky break!", "Enjoy it while it lasts!"},
        {"Got you!", "Bullseye!", "Did not see that coming, did you?", "Right on target!", "Ha! Felt that one?"},
        {"Boom! Better luck next time!", "Ooh, that has got to hurt!", "Call a tow truck!", "Too easy!", "Hope you have insurance!"},
        {"Hey, watch it!", "That was a cheap shot!", "Lucky hit!", "You will pay for that!", "My paint job!"},
        {"Nooo, my car!", "I will be back!", "Not fair! I just washed it!", "Somebody call my mechanic!"},
        {"Hold still!", "Missed? Impossible!", "The next one will not miss!", "Stop wiggling!"},
        {"Winner, winner!", "Too easy!", "Did you even try?", "First place, as always!"},
    };
    static final String[][] ORIENTATION = {{"landscape", "Landscape, held sideways"},
        {"portrait", "Portrait, held upright"}, {"auto", "Turns with the phone"}};
    static final String[][] TILT = {{"normal", "Normal"}, {"reversed", "Reversed"}};
    static final String[][] STEER = {
        {"joystick", "Joystick: put a finger anywhere, slide left or right to steer, down to brake, tap to shoot"},
        {"tilt_touch", "Tilt the phone, or hold the left or right side of the screen when TalkBack is off"},
        {"touch", "Touch screen: the left half of the screen steers left, the right half steers right"},
        {"tilt", "Tilt the phone only"}};
    static final String[][] ONOFF = {{"on", "On"}, {"off", "Off"}};
    static final String[][] RIVALS = {{"fight", "Race and fight: 3 rivals race you in every stage and level, and shoot at you"},
        {"race", "Race only: rivals race you but do not shoot"}, {"off", "Off: rivals only in career races"}};
    static final int RIVAL_HP = 3, WRECK_CASH = 50;   // hits a vehicle takes before it explodes; cash for blowing up a rival
    static final int[] PLACE_CASH = {0, 100, 50, 25};  // for finishing 1st, 2nd or 3rd in a stage or level
    static final String[][] DEVICE = {{"phone", "Phone, touch controls with no getting in or starting the engine"},
        {"computer", "Computer, keyboard controls with E to get in and I to start the engine"}};
    static final String[][] YESNO = {{"on", "Yes"}, {"off", "No"}};
    static final String[][] ECHO = {{"on", "On, crashes, shots and doors echo as if outdoors"}, {"off", "Off, every sound dry"}};
    static final String[][] AIM_HELP = {{"on", "On, the hum goes higher when you are lined up"}, {"off", "Off"}};
    static final String[][] QUICK = {{"off", "Off, get in and start the engine yourself"},
        {"on", "On, you start in your vehicle with the engine running"}};
    static final String[][] RATE = {{"1.0", "Normal"}, {"1.4", "Fast"}, {"1.8", "Very fast"}, {"0.8", "Slow"}};

    static final String[] HELP = {
        "See by Ear is a driving game you play with your ears. Headphones work best, because sounds come from the left or the right.",
        "Tilt the phone left or right to steer, like a steering wheel. You can hold it sideways or upright: change Screen direction in Settings.",
        "Phone or computer: the game asks when it starts, and you can change it in Settings under Playing on. On Phone, each stage starts with you in your vehicle with the engine running: press Start race, or tap the screen. The Engine button turns the engine off, and on again; with it off you slow down and stop. When the engine is off, a tap on the screen starts it. The Get out button gets you out when you are stopped, and Get in gets you back in. In the Garage you can get out of your vehicle, get back in, or get into another one. If you got out, your next race starts with you standing next to your vehicle: tap the screen or press Get in. On Computer, you use a keyboard: E gets in, I starts the engine, Enter starts the race, and the Get in and Engine buttons are back.",
        "Joystick steering is the default. Put a finger down anywhere on the road picture: that spot becomes the middle of the stick. Slide left or right to steer, further for sharper. Slide down to brake. A quick tap starts the race, and while racing a tap shoots. A tap with two fingers shoots too. With TalkBack, double tap and hold, then slide. You can change steering in Settings.",
        "Game controllers work too. The left stick or the D-pad steers. The right trigger speeds up and the left trigger brakes. A starts the race and shoots, B fires nitrous, X tells your status, Y repeats the last thing said, and Start pauses. In menus, the D-pad moves and A chooses.",
        "Touch screen steering: choose it in Settings, under Steering. Two big buttons cover the screen: the left half steers left and the right half steers right. Hold one down to steer. With TalkBack, touch the side you want and double tap, or keep your finger on it and tap with a second finger. Each tap steers a little.",
        "Touch gestures when TalkBack is off: swipe up does the next step, like get in, start the engine, start the race, then fire nitrous. Tap with two fingers to shoot.",
        "In Settings you can turn the room echo, cones, bombs, targets, puppies, nitrous bottles on the road and aim help on or off.",
        "Stage 11 is the Straightaway: a long, straight road with no curves, cones or bombs. Straightaway challenges on the main menu ask you to reach a speed, sometimes with a certain mod on, or to collect coins.",
        "Career: four chapters, Rookie, Street, Pro and Legend, with four events each. Some are races against rivals. You hear each rival's engine from where they are: ahead of you it is clear, behind you it is muffled, and it pans to their side. The game tells you when you pass someone or they pass you, and Status tells your place. Press Fire to shoot a rival ahead of you and slow them down. Other events ask you to collect coins, shoot, drive a clean run or beat a time. Finishing a chapter pays a big bonus and opens the next one.",
        "Rival racers: 3 rivals race you in every stage and level. You hear each one's engine from where they are, and finishing 1st, 2nd or 3rd pays extra cash. In Race and fight, the default, they shoot at you: you hear a rising charge-up whine from their direction, then the shot. Steer out of line with them to dodge. Three hits and your vehicle explodes, which counts as a crash. You can shoot them too with Fire: three hits and their vehicle explodes and they are out of the race, for 50 cash. Change this in Settings under Rival racers.",
        "Before any race, on the start line, press Vehicle to switch to another vehicle you own.",
        "Rivals mock you with friendly trash talk when they pass you, hit you or beat you. In Settings under Rival taunts you can turn them off, or choose Explicit, where they swear and talk crude trash, for adults.",
        "The game speaks for itself. With TalkBack off, tap a menu item once to hear it and again to choose it. Tap a line of text to hear it. Self voicing in Settings can be Automatic (on when TalkBack is off), On, or Off, where TalkBack speaks for the game.",
        "Missions are goals that pay cash once, like shooting 4 bombs in one race.",
        "Levels: there are 1000 of them, on the main menu. They get longer, faster and twistier as you go, with cones from level 6, bombs from level 30 and targets from level 40. Every 25th level is a straight sprint, and every 50th is a boss level with everything at once that pays triple. Pass a level to open the next one.",
        "Mods change your vehicle: a bigger engine, a turbocharger or supercharger, a sport exhaust, a racing gearbox, a lightweight body, racing brakes, off-road suspension and armor plating. Buy a part once, then put it on or take it off for free. The turbo whistles and goes pssh when you shift, the supercharger whines, and the exhaust pops.",
        "Profiles: up to 4 people can each have their own name, cash, vehicles and progress. Choose Profiles on the main menu.",
        "You can press Engine at any time to turn the engine off or on. With the engine off you slow down and stop. Press Get out when you are stopped.",
        "Brake slows you down. With TalkBack on, double tap Brake to hold it, and again to let go.",
        "If you drift toward the edge of the road, you hear the edge sound on that side. Steer away from it.",
        "If you leave the road, you hear gravel crunching and slow down. Go too far and you crash.",
        "A soft ping comes from the middle of the road. Keep it in front of you.",
        "Before a curve, the game says curve left or curve right. A curve pushes you outward, so steer into it.",
        "Coins ring like little bells. Steer toward them. Each coin is worth 10 cash.",
        "Traffic cones make a hollow knock. Steer away from them.",
        "Puppies sometimes run out into the street. You hear them bark from their side, and their little paws. Steer around them, or slow down and wait while they cross. Each puppy that crosses safely gives 15 cash.",
        "Power ups make a bloop bloop sound. Steer into them. You might get a magnet, a shield, turbo, autopilot or a nitrous bottle.",
        "Nitrous: press Nitrous to fire a bottle for 3 seconds of huge speed. You hear it hiss. Buy the Nitrous tank upgrade to start each stage with bottles.",
        "Bombs tick on the road, faster as you get closer, and beep when they are very close. Hitting a bomb counts as a crash. Steer away, or shoot it.",
        "Targets hum ahead of you. Steer until the hum is in the middle, then press Fire. When you are lined up the hum goes higher. A target is worth 20 cash and a bomb 25.",
        "Finishing a stage wins cash. Passing a stage for the first time pays double.",
        "Time trials are on the main menu. Race a stage you have passed against the clock for a gold, silver or bronze medal and extra cash. Beating your best time pays a bonus.",
        "The shooting range is on the main menu. You stand still for 45 seconds. Tilt the phone to turn your aim. Targets hum from where they are, and the hum goes higher when you are lined up. Press Fire to shoot. Do not shoot the ticking bombs.",
        "Spend cash in the Shop on new vehicles, and in Upgrades to make your vehicle better. Pick which vehicle to drive in the Garage.",
        "Achievements are special goals. Each one gives 50 cash.",
        "Status tells your speed, where you are on the road, and how far to go.",
        "With a keyboard: arrows steer, E gets in or out, I starts the engine, Enter starts the race, F shoots, N fires nitrous, S status, P pause, Control stops speech, Tab repeats, Escape goes back.",
    };
}
