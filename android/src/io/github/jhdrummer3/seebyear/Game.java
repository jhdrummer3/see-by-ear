package io.github.jhdrummer3.seebyear;

import android.content.SharedPreferences;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.Set;

/** The rules of the game. The same as the computer version. */
final class Game {
    interface Host {
        void say(String text);
        void pop(String text, int color);
        void crashFlash();
        void boom(double z, double x);
        /** Where a profile's progress is kept: slot 1 shares the settings file, as before profiles. */
        SharedPreferences profilePrefs(int slot);
        void stateChanged();
    }

    static final int YELLOW = 0xFFFFDC3C, CYAN = 0xFF5AE6FF, ORANGE = 0xFFFF8C1E, PINK = 0xFFFF96C8;
    static final int[] PUPPY_COLOURS = {0xFFAA6E3C, 0xFFE6C896, 0xFF3C2D23, 0xFFF0F0EB};

    final Synth a;
    final Host host;
    final SharedPreferences prefs;
    final Random rnd = new Random();

    // settings
    int stageSetting;
    String device, askDevice, seated;
    String difficulty, edge, guide, speed, speech, tilt, orientation, steer, echo, bombsOpt, targetsOpt, nitrousRoad, aimHelp, quickStart, conesOpt, puppiesOpt, rivalsOpt, tauntsOpt;
    double nextTaunt;
    /** Where each rival was when they last taunted you, so their words come from that side. */
    final Map<String, Double> tauntPan = new HashMap<>();
    boolean fight;   // rivals shoot in this race
    double engineVol, volume, rate;

    // profiles
    int profileActive = 1;
    final String[] profileNames = new String[Data.MAX_PROFILES + 1];
    SharedPreferences pp;

    // progress
    final Map<String, Map<String, String>> mods = new HashMap<>();
    final Set<String> missions = new HashSet<>(), career = new HashSet<>();
    int careerWins, podiums;
    int cash, totalCoins, powerupsTotal, puppiesTotal, targetsTotal, bombsShotTotal, nitrosTotal, topKmh, rangeBest;
    double distance;
    /** Best time trial times: "difficulty:stage" to {seconds, medal}. */
    final Map<String, Object[]> trials = new HashMap<>();
    List<String> owned = new ArrayList<>();
    String vehicleId;
    Map<String, int[]> upgrades = new HashMap<>();
    Set<String> achievements = new HashSet<>();
    Set<Integer> passed = new HashSet<>();

    // the current stage
    String state = "menu";
    double now;
    int stageI;
    Data.Stage stage = Data.STAGES[0];
    Data.Difficulty diff = Data.DIFFICULTY[0];
    double carX, carZ, carSpeed;
    double timeLimit, cdT;
    int cdBeeps;
    boolean resultOk, trial;
    String resultTitle = "";
    double topStat, accelStat, steerStat, gripStat, toughStat, brakeStat = 1, offroadStat = 1, shiftTime = 0.18, loud = 1;
    boolean turboMod, superMod, exhaustMod;
    int evC = -1, evE = -1;   // the career event being raced, or -1
    int level;                // the level being raced, 1 to 800, or 0
    int levelPick = 1, levelsPassed;

    static final class Rival {
        String name, vid;
        double z, x, speed, skill, finish, stun, wob, chargeAt, nextFire;
        boolean done, ahead = true, wrecked;
        int hp = Data.RIVAL_HP;
    }
    final List<Rival> rivals = new ArrayList<>();
    double steerIn;           // -1..1 from tilt, keys or touch
    boolean brakeHeld, goHeld;
    int steerVis;
    boolean braking;
    String lastSaid = "";

    final List<Seg> road = new ArrayList<>();
    final List<Obj> objects = new ArrayList<>();
    Run g = new Run();

    // menu previews
    Data.Vehicle previewVehicle;
    double previewT = -1;
    double nextBeep;

    static final class Seg { double start, len, curve; boolean told; }

    static final class Obj {
        String type, kind, state = "waiting";
        double z, x, next, wait, lane, paw;
        int side, dir = 1, colour;
        boolean done, resolved, tock;
    }

    static final class Run {
        double time, offTime, nextGuide, shiftUntil, magnet, turbo, autopilot, crankUntil, engLevel, flare,
            nitrous, nextShot, topKmh;
        int coins, cones, crashes, gear, powerups, puppies, scares, bottles, nitros, targets, bombs, bombsShot, shots, pos = 1, rivalHits, wrecks, hp = Data.RIVAL_HP;
        boolean wasOff, half, near, s30, s10, shield, inCar, engineOn, armor;
        double bumpT;
    }

    /** The shooting range. */
    static final class Range {
        double time, aim, nextSpawn = 1.0, nextShot;
        int score, hits, shots, bombs;
        boolean started, done, s10;
        final List<Obj> targets = new ArrayList<>();   // x, z = speed, wait = life, resolved = bomb
    }
    Range rng = new Range();

    Game(Synth synth, Host host, SharedPreferences prefs) {
        this.a = synth;
        this.host = host;
        this.prefs = prefs;
        load();
        a.master = (float) volume;
        a.echo = echo.equals("on");
        a.engine.configure(engineSpec(vehicleId));
    }

    // ------------------------------------------------------------ saving
    // Reading saved values safely: a value saved with the wrong type must never stop the game from starting.
    static String gs(SharedPreferences p, String k, String d) {
        try { return p.getString(k, d); } catch (ClassCastException e) { return d; }
    }
    static int gi(SharedPreferences p, String k, int d) {
        try { return p.getInt(k, d); } catch (ClassCastException e) { return d; }
    }
    static double gd(SharedPreferences p, String k, double d) {
        try { return Double.parseDouble(p.getString(k, Double.toString(d))); } catch (RuntimeException e) { return d; }
    }

    void load() {
        SharedPreferences p = prefs;
        stageSetting = clampI(gi(p, "stage", 0), 0, Data.STAGES.length - 1);
        difficulty = gs(p, "difficulty", "easy");
        edge = gs(p, "edge", "rumble");
        guide = gs(p, "guide", "soft");
        speed = gs(p, "speed", "auto");
        speech = gs(p, "speech", "auto");
        tilt = gs(p, "tilt", "normal");
        steer = gs(p, "steer2", "joystick");
        echo = gs(p, "echo", "on");
        bombsOpt = gs(p, "bombs", "on");
        targetsOpt = gs(p, "targets_on", gs(p, "targets", "on"));   // "targets" once clashed with the count of targets hit
        if (!targetsOpt.equals("off")) targetsOpt = "on";
        nitrousRoad = gs(p, "nitrous_road", "on");
        conesOpt = gs(p, "cones_on", "on");
        puppiesOpt = gs(p, "puppies_on", "on");
        rivalsOpt = gs(p, "rivals_mode", "fight");
        tauntsOpt = gs(p, "taunts", "on");
        aimHelp = gs(p, "aim_help", "on");
        quickStart = gs(p, "quick_start", "off");
        levelPick = clampI(gi(p, "level_pick", 1), 1, Data.LEVELS);
        device = gs(p, "device", "phone");
        askDevice = gs(p, "ask_device", "on");
        seated = gs(p, "seated", "on");
        orientation = gs(p, "orientation", "landscape");
        engineVol = gd(p, "engine_vol", 1.0);
        volume = gd(p, "volume", 0.7);
        rate = gd(p, "rate", 1.0);
        java.util.Arrays.fill(profileNames, null);
        for (String part : gs(p, "profile_names", "").split(";")) {
            String[] kv = part.split("=", 2);
            if (kv.length == 2 && !kv[1].trim().isEmpty()) {
                int n = parseInt(kv[0]);
                if (n >= 1 && n <= Data.MAX_PROFILES) profileNames[n] = kv[1].trim();
            }
        }
        if (profileNames[1] == null) profileNames[1] = "Driver 1";
        profileActive = clampI(gi(p, "profile_active", 1), 1, Data.MAX_PROFILES);
        if (profileNames[profileActive] == null) profileActive = 1;
        pp = host.profilePrefs(profileActive);
        loadProgress(pp);
    }

    void loadProgress(SharedPreferences p) {
        cash = Math.max(0, gi(p, "cash", 0));
        totalCoins = gi(p, "total_coins", 0);
        powerupsTotal = gi(p, "powerups", 0);
        puppiesTotal = gi(p, "puppies", 0);
        targetsTotal = gi(p, "targets_hit", gi(p, "targets", 0));
        bombsShotTotal = gi(p, "bombs_shot", 0);
        nitrosTotal = gi(p, "nitros", 0);
        topKmh = gi(p, "top_kmh", 0);
        rangeBest = gi(p, "range_best", 0);
        careerWins = gi(p, "career_wins", 0);
        levelsPassed = clampI(gi(p, "levels_passed", 0), 0, Data.LEVELS);
        podiums = gi(p, "podiums", 0);
        distance = gd(p, "distance", 0);
        trials.clear();
        for (String part : gs(p, "trials", "").split(";")) {
            String[] kv = part.split("=");
            if (kv.length != 2) continue;
            String[] v = kv[1].split(",");
            if (v.length != 2) continue;
            try { trials.put(kv[0], new Object[]{Double.parseDouble(v[0]), v[1]}); } catch (NumberFormatException ignored) { }
        }
        owned.clear();
        for (String x : gs(p, "owned", "hatch").split(",")) if (!x.isEmpty() && !owned.contains(x)) owned.add(x);
        if (!owned.contains("hatch")) owned.add(0, "hatch");
        vehicleId = gs(p, "vehicle", "hatch");
        if (!owned.contains(vehicleId)) vehicleId = "hatch";
        upgrades.clear();
        for (String part : gs(p, "upgrades", "").split(";")) {
            String[] kv = part.split(":");
            if (kv.length != 2) continue;
            String[] lv = kv[1].split(",");
            int[] levels = new int[Data.N_UPGRADES];
            for (int i = 0; i < Data.N_UPGRADES && i < lv.length; i++) levels[i] = clampI(parseInt(lv[i]), 0, Data.MAX_LEVEL);
            upgrades.put(kv[0], levels);
        }
        mods.clear();
        for (String part : gs(p, "mods", "").split(";")) {   // vehicle:mod=on,mod=off
            String[] kv = part.split(":");
            if (kv.length != 2) continue;
            Map<String, String> m = new HashMap<>();
            for (String one : kv[1].split(",")) {
                String[] ms = one.split("=");
                if (ms.length == 2 && Data.mod(ms[0]) != null) m.put(ms[0], ms[1].equals("on") ? "on" : "off");
            }
            mods.put(kv[0], m);
        }
        achievements.clear();
        for (String x : gs(p, "achievements", "").split(",")) if (!x.isEmpty()) achievements.add(x);
        missions.clear();
        for (String x : gs(p, "missions", "").split(",")) if (!x.isEmpty()) missions.add(x);
        career.clear();
        for (String x : gs(p, "career", "").split(",")) if (!x.isEmpty()) career.add(x);
        passed.clear();
        for (String x : gs(p, "passed", "").split(",")) if (!x.isEmpty()) passed.add(parseInt(x));
    }

    void save() {
        StringBuilder names = new StringBuilder();
        for (int n = 1; n <= Data.MAX_PROFILES; n++) if (profileNames[n] != null) names.append(n).append('=').append(profileNames[n].replace(";", ",")).append(';');
        prefs.edit()
            .putInt("stage", stageSetting).putString("difficulty", difficulty).putString("edge", edge)
            .putString("guide", guide).putString("speed", speed).putString("speech", speech).putString("tilt", tilt).putString("orientation", orientation)
            .putString("steer2", steer).putString("echo", echo).putString("bombs", bombsOpt).putString("targets_on", targetsOpt)
            .putString("nitrous_road", nitrousRoad).putString("cones_on", conesOpt).putString("puppies_on", puppiesOpt).putString("rivals_mode", rivalsOpt).putString("taunts", tauntsOpt).putString("aim_help", aimHelp).putString("quick_start", quickStart).putInt("level_pick", levelPick)
            .putString("device", device).putString("ask_device", askDevice).putString("seated", seated)
            .putString("engine_vol", Double.toString(engineVol)).putString("volume", Double.toString(volume))
            .putString("rate", Double.toString(rate))
            .putInt("profile_active", profileActive).putString("profile_names", names.toString())
            .apply();
        saveProgress(pp);
    }

    void saveProgress(SharedPreferences p) {
        StringBuilder up = new StringBuilder();
        for (Map.Entry<String, int[]> e : upgrades.entrySet()) {
            int[] l = e.getValue();
            up.append(e.getKey()).append(':');
            for (int i = 0; i < l.length; i++) up.append(i > 0 ? "," : "").append(l[i]);
            up.append(';');
        }
        StringBuilder md = new StringBuilder();
        for (Map.Entry<String, Map<String, String>> e : mods.entrySet()) {
            md.append(e.getKey()).append(':');
            boolean first = true;
            for (Map.Entry<String, String> m : e.getValue().entrySet()) { md.append(first ? "" : ",").append(m.getKey()).append('=').append(m.getValue()); first = false; }
            md.append(';');
        }
        StringBuilder tr = new StringBuilder();
        for (Map.Entry<String, Object[]> e : trials.entrySet())
            tr.append(e.getKey()).append('=').append(e.getValue()[0]).append(',').append(e.getValue()[1]).append(';');
        StringBuilder ps = new StringBuilder();
        for (int i : passed) ps.append(i).append(',');
        SharedPreferences.Editor ed = p.edit();
        if (p == prefs) ed.remove("targets");   // the old clashing key
        ed.putInt("cash", cash).putInt("total_coins", totalCoins).putInt("powerups", powerupsTotal)
            .putInt("puppies", puppiesTotal).putString("owned", String.join(",", owned)).putString("vehicle", vehicleId)
            .putString("upgrades", up.toString()).putString("achievements", String.join(",", achievements))
            .putString("passed", ps.toString())
            .putInt("targets_hit", targetsTotal).putInt("bombs_shot", bombsShotTotal).putInt("nitros", nitrosTotal)
            .putInt("top_kmh", topKmh).putInt("range_best", rangeBest).putString("distance", Double.toString(distance))
            .putString("trials", tr.toString()).putString("mods", md.toString())
            .putString("missions", String.join(",", missions)).putString("career", String.join(",", career))
            .putInt("career_wins", careerWins).putInt("podiums", podiums).putInt("levels_passed", levelsPassed)
            .apply();
    }

    // ------------------------------------------------------------ profiles
    String profileName() { return profileNames[profileActive]; }

    /** A short line about a profile: its cash, vehicles and achievements. */
    String profileSummary(int n) {
        SharedPreferences p = n == profileActive ? null : host.profilePrefs(n);
        if (p == null) return cash + " cash, " + owned.size() + " vehicles, " + achievements.size() + " achievements.";
        String o = gs(p, "owned", "hatch"), ach = gs(p, "achievements", "");
        return gi(p, "cash", 0) + " cash, " + Math.max(1, o.split(",").length) + " vehicles, "
            + (ach.isEmpty() ? 0 : ach.split(",").length) + " achievements.";
    }

    void newProfile(int n) {
        profileNames[n] = "Driver " + n;
        host.profilePrefs(n).edit().clear().apply();
        if (n == 1) clearProgressKeys(prefs);
        switchProfile(n);
    }

    void clearProgressKeys(SharedPreferences p) {
        String[] keys = {"cash", "total_coins", "powerups", "puppies", "owned", "vehicle", "upgrades", "achievements", "passed",
            "targets_hit", "bombs_shot", "nitros", "top_kmh", "range_best", "distance", "trials", "mods", "missions", "career",
            "career_wins", "podiums", "levels_passed"};
        SharedPreferences.Editor ed = p.edit();
        for (String k : keys) ed.remove(k);
        ed.apply();
    }

    void switchProfile(int n) {
        saveProgress(pp);
        profileActive = n;
        pp = host.profilePrefs(n);
        loadProgress(pp);
        a.engine.configure(engineSpec(vehicleId));
        save();
    }

    /** Every profile starts over: stage 1, no cash, only the Little Hatchback. Names and settings stay. */
    int deleteAllProgress() {
        int count = 0;
        for (int n = 1; n <= Data.MAX_PROFILES; n++) {
            if (profileNames[n] == null) continue;
            count++;
            if (n == 1) clearProgressKeys(prefs); else host.profilePrefs(n).edit().clear().apply();
        }
        stageSetting = 0;
        levelPick = 1;
        seated = "on";
        loadProgress(pp);
        a.engine.configure(engineSpec(vehicleId));
        save();
        return count;
    }

    void deleteProfile(int n) {
        if (n == profileActive) return;
        profileNames[n] = null;
        if (n == 1) clearProgressKeys(prefs); else host.profilePrefs(n).edit().clear().apply();
        save();
    }

    // ------------------------------------------------------------ mods
    List<String> modsOn(String vid) {
        List<String> out = new ArrayList<>();
        Map<String, String> m = mods.get(vid);
        if (m != null) for (Map.Entry<String, String> e : m.entrySet()) if (e.getValue().equals("on")) out.add(e.getKey());
        return out;
    }

    /** The engine with its mods: a bigger engine sounds deeper and lumpier. */
    Data.Vehicle engineSpec(String vid) {
        Data.Vehicle v = Data.vehicle(vid);
        if (v.electric || !modsOn(vid).contains("big_engine")) return v;
        return new Data.Vehicle(v.id, v.name, v.price, v.desc, false, v.cyl, v.uneven + 0.1, v.idle, v.redline, v.gears,
            v.res * 0.85, v.top, v.accel, v.steer, v.grip, v.tough);
    }

    String useMod(Data.Mod m) {
        Data.Vehicle v = vehicle();
        Map<String, String> have = mods.get(v.id);
        if (have == null) { have = new HashMap<>(); mods.put(v.id, have); }
        if (m.engine && v.electric) return m.name + " is not for electric vehicles.";
        String state = have.get(m.id), msg = "";
        if (state == null) {
            if (cash < m.price) { a.denied(); return "You need " + (m.price - cash) + " more cash for the " + m.name + "."; }
            cash -= m.price;
            a.cash();
            msg = "You bought the " + m.name + " and put it on the " + v.name + ". You have " + cash + " cash left.";
            state = "off";
        }
        if (state.equals("on")) {
            have.put(m.id, "off");
            a.kickstand(0);
            msg = m.name + " taken off.";
        } else {
            String gone = null;
            if (!m.group.isEmpty()) for (Data.Mod o : Data.MODS)
                if (o != m && o.group.equals(m.group) && "on".equals(have.get(o.id))) { have.put(o.id, "off"); gone = o.name; }
            have.put(m.id, "on");
            if (msg.isEmpty()) { a.kickstand(0); msg = m.name + " is on."; }
            if (gone != null) msg += " The " + gone + " came off, because you can only have one.";
        }
        a.engine.configure(engineSpec(v.id));
        String news = checkAchievements(null);
        save();
        return (msg + " " + news).trim();
    }

    // ------------------------------------------------------------ career and missions
    static String careerKey(int c, int e) { return c + "-" + e; }

    boolean chapterOpen(int c) {
        if (c == 0) return true;
        for (int e = 0; e < Data.CAREER[c - 1].length; e++) if (!career.contains(careerKey(c - 1, e))) return false;
        return true;
    }

    Data.Event eventDef() { return evC < 0 ? null : Data.events(evC)[evE]; }

    int careerCount() {
        int n = 0;
        for (String k : career) if (parseInt(k.split("-")[0]) < Data.CAREER.length) n++;
        return n;
    }

    /** Starts a Straightaway challenge, or returns why it cannot start yet. */
    String startChallenge(int e) {
        Data.Event ev = Data.STRAIGHT_EVENTS[e];
        List<String> on = modsOn(vehicleId);
        if (ev.need.equals("boost") && !on.contains("turbo") && !on.contains("supercharger")) {
            a.denied();
            return ev.name + " needs a turbocharger or supercharger on your " + vehicle().name + ". Buy one in Mods on the main menu.";
        }
        if (ev.need.equals("big_engine") && !on.contains("big_engine")) {
            a.denied();
            return ev.name + " needs the bigger engine on your " + vehicle().name + ". Buy it in Mods on the main menu.";
        }
        startEvent(Data.STRAIGHT_C, e);
        return null;
    }

    String eventGoal(Data.Event ev) {
        String st = Data.STAGES[ev.stage].name;
        switch (ev.kind) {
            case "race": return "A race against " + ev.rivals + " rivals on " + st + ". Finish " + (ev.place == 1 ? "first" : "in the top " + ev.place)
                + ". You hear their engines around you. Press Fire to shoot a rival ahead of you and slow them down.";
            case "coins": return "Collect " + ev.target + " coins on " + st + ".";
            case "clean": return "Finish " + st + " without crashing or hitting a cone.";
            case "shoot": return "Shoot " + ev.target + " targets or bombs on " + st + ".";
            case "speed": return "Reach " + ev.target + " kilometers an hour on the " + st
                + (ev.need.equals("boost") ? " with a turbocharger or supercharger on" : ev.need.equals("big_engine") ? " with the bigger engine on" : "")
                + ". Nitrous, turbo and mods help. It ends the moment you reach it.";
            default: return "Finish " + st + " in " + Math.round(medalTimes(ev.stage)[ev.target]) + " seconds or less.";
        }
    }

    String checkMissions(boolean run, boolean ok) {
        int golds = 0, installed = 0;
        for (Object[] t : trials.values()) if ("gold".equals(t[1])) golds++;
        for (Map<String, String> m : mods.values()) for (String st : m.values()) if (st.equals("on")) installed++;
        boolean rookie = true;
        for (int e = 0; e < Data.CAREER[0].length; e++) if (!career.contains(careerKey(0, e))) rookie = false;
        Map<String, Boolean> t = new HashMap<>();
        t.put("coin_collector", run && g.coins >= 8);
        t.put("bomb_disposal", run && g.bombsShot >= 4);
        t.put("sharp_eye", run && g.targets >= 8);
        t.put("speed_trap", topKmh >= 180);
        t.put("nitro_junkie", run && g.nitros >= 3);
        t.put("puppy_pal", run && g.puppies >= 3);
        t.put("flawless_finale", run && ok && stageI == 9 && g.crashes == 0);
        t.put("first_win", careerWins >= 1);
        t.put("podium_regular", podiums >= 5);
        t.put("mechanic", installed >= 3);
        t.put("gold_standard", golds >= 3);
        t.put("marathon", distance >= 25000);
        t.put("range_ace", rangeBest >= 20);
        t.put("full_garage", owned.size() >= 8);
        t.put("rookie_graduate", rookie);
        List<String> fresh = new ArrayList<>();
        int pay = 0;
        for (String[] m : Data.MISSIONS) {
            if (Boolean.TRUE.equals(t.get(m[0])) && !missions.contains(m[0])) {
                missions.add(m[0]);
                int c = parseInt(m[3]);
                cash += c;
                pay += c;
                fresh.add(m[1]);
            }
        }
        if (fresh.isEmpty()) return "";
        return (fresh.size() == 1 ? "Mission" : "Missions") + " done: " + String.join(", ", fresh) + "! Plus " + pay + " cash.";
    }

    static String ordinal(int n) { return n == 1 ? "1st" : n == 2 ? "2nd" : n == 3 ? "3rd" : n + "th"; }

    void updateRivals(double dt) {
        double base = stage.kmh / 3.6 * diff.speed;
        for (int k = 0; k < rivals.size(); k++) {
            Rival r = rivals.get(k);
            Synth.RivalVoice voice = k < a.rivals.length ? a.rivals[k] : null;
            if (!r.done) {
                double target = base * r.skill * (r.stun > 0 ? 0.5 : 1.0), gap = r.z - carZ;
                if (gap < -80) target *= 1.06;       // rivals who fall far behind push harder
                else if (gap > 120) target *= 0.97;
                r.stun = Math.max(0, r.stun - dt);
                r.speed += clamp(target - r.speed, -8 * dt, 4.5 * dt);
                r.z += r.speed * dt;
                double lane = (k % 3 == 0 ? -0.45 : k % 3 == 1 ? 0.45 : 0) + 0.15 * Math.sin(now * 0.4 + r.wob);
                r.x += clamp(lane - r.x, -0.4 * dt, 0.4 * dt);
                if (r.z >= stage.len) {
                    r.done = true;
                    r.finish = g.time;
                    String words = taunt(r, "win", 0.8);
                    if (!words.isEmpty()) say(r.name + " finished." + words);
                }
                if (fight) rivalWeapon(r);
                if (Math.abs(r.z - carZ) < 3.5 && Math.abs(r.x - carX) < 0.3 && now > g.bumpT) {
                    g.bumpT = now + 1.5;
                    carX += (carX >= r.x ? 1 : -1) * 0.15;
                    carSpeed *= 0.85;
                    r.speed *= 0.9;
                    a.bump(clamp((r.x - carX) * 1.4, -1, 1));
                    say("Bump with " + r.name + "!");
                }
            }
            boolean ahead = rivalAhead(r);
            if (ahead != r.ahead && !r.done) {
                r.ahead = ahead;
                int pos = position();
                say(ahead ? r.name + " passed you. " + ordinal(pos) + "." + taunt(r, "pass", 0.6)
                    : "Passed " + r.name + "! " + ordinal(pos) + "." + taunt(r, "passed", 0.6));
            }
            if (voice != null) {
                double dz = r.z - carZ;
                // The Doppler effect: a car coming toward you sounds higher, one going away lower.
                double toward = clamp((carSpeed - r.speed) * dz / Math.sqrt(dz * dz + 4), -60, 60);
                double doppler = clamp(343 / (343 - toward), 0.82, 1.22);
                voice.freq.target = (45 + 110 * clamp(r.speed / Math.max(base, 1), 0, 1.4)) * doppler;
                voice.gain.target = r.done ? 0 : 0.22 * Math.pow(clamp(1 - Math.abs(dz) / 90, 0, 1), 1.5);
                voice.pan.target = clamp((r.x - carX) * 1.4, -1, 1);
                voice.muffle = dz < 0 ? 1.0 : clamp((Math.abs(dz) - 20) / 60, 0, 0.8);
            }
        }
        g.pos = position();
    }

    /** Sometimes a rival mocks you. Returns words to add after the game's own message. */
    String taunt(Rival r, String kind, double chance) {
        if (!(tauntsOpt.equals("on") || tauntsOpt.equals("explicit")) || r == null || now < nextTaunt || rnd.nextDouble() > chance) return "";
        nextTaunt = now + 6;
        tauntPan.put(r.name, clamp((r.x - carX) * 1.4, -1, 1));
        String[][] set = tauntsOpt.equals("explicit") ? Data.TAUNTS_EXPLICIT : Data.TAUNTS;
        String[] lines = set[Arrays.asList(Data.TAUNT_KINDS).indexOf(kind)];
        return " " + r.name + " says: " + lines[rnd.nextInt(lines.length)];
    }

    boolean rivalAhead(Rival r) { return !r.wrecked && (r.done || r.z > carZ); }

    /** A rival charges up, then fires. If you are still lined up with them, you are hit. */
    void rivalWeapon(Rival r) {
        double dz = r.z - carZ, pan = clamp((r.x - carX) * 1.4, -1, 1);
        if (r.chargeAt > 0) {
            if (now >= r.chargeAt) {
                r.chargeAt = 0;
                a.enemyShot(pan);
                if (Math.abs(r.x - carX) < 0.3 && Math.abs(dz) < 70) playerHit(r);
                else {
                    a.miss(pan != 0 ? -pan : 0.5);
                    if (Math.abs(dz) < 70) say("Dodged " + r.name + "'s shot!" + taunt(r, "miss", 0.5));
                }
            }
            return;
        }
        if (now >= r.nextFire && Math.abs(dz) < 60 && r.stun <= 0) {
            r.chargeAt = now + 0.9;
            double gap = difficulty.equals("easy") ? 1.3 : difficulty.equals("hard") ? 0.8 : 1.0;
            r.nextFire = now + (5 + rnd.nextDouble() * 4) * gap;
            a.charge(pan);
        }
    }

    void playerHit(Rival r) {
        if (g.shield) {
            g.shield = false;
            a.shieldUsed(0);
            host.pop("Shield!", CYAN);
            say(r.name + " shot you, but your shield blocked it!");
            return;
        }
        g.hp--;
        a.playerHit();
        host.crashFlash();
        if (g.hp <= 0) {
            g.hp = Data.RIVAL_HP;
            a.explosion(0.8, 0, 0);
            host.boom(carZ + 2, carX);
            crash(true, r.name, taunt(r, "destroy", 0.9));
            return;
        }
        carSpeed *= 0.6;
        say("Hit by " + r.name + "! Health " + g.hp + " of " + Data.RIVAL_HP + "." + taunt(r, "hit", 0.6));
    }

    /** Cash for where you finished among the rivals, in stages and levels, and the words for it. */
    String placeText = "";
    int racePlace(boolean finished) {
        placeText = "";
        if (rivals.isEmpty() || !finished) return 0;
        int pos = 1, wrecked = 0;
        for (Rival r : rivals) { if (r.wrecked) wrecked++; else if (r.done) pos++; }
        placeText = "You finished " + ordinal(pos) + " of " + (rivals.size() + 1 - wrecked) + ". "
            + (wrecked > 0 ? "You blew up " + wrecked + (wrecked == 1 ? " rival. " : " rivals. ") : "");
        return pos < Data.PLACE_CASH.length ? (int) Math.round(Data.PLACE_CASH[pos] * diff.cash) : 0;
    }

    /** On the start line: drive another vehicle you own instead. */
    void switchVehicle() {
        if (owned.size() < 2) { a.denied(); say("You only own one vehicle. Buy more in the Shop on the main menu."); return; }
        vehicleId = owned.get((owned.indexOf(vehicleId) + 1) % owned.size());
        save();
        replay(false);
        if (state.equals("ready")) say("You switched to the " + vehicle().name + ". Press Vehicle again for another. " + lastSaid);
    }

    int position() {
        int n = 1;
        for (Rival r : rivals) if (rivalAhead(r)) n++;
        return n;
    }

    void endEvent(boolean finished, String reason) {
        Data.Event ev = eventDef();
        int pos = 1;
        for (Rival r : rivals) if (r.done && !r.wrecked) pos++;
        boolean ok;
        String why;
        if (!finished) { ok = false; why = reason; }
        else switch (ev.kind) {
            case "race": ok = pos <= ev.place; why = "You finished " + ordinal(pos) + "." + (ok ? "" : " You needed " + ordinal(ev.place) + " or better."); break;
            case "coins": ok = g.coins >= ev.target; why = "You collected " + g.coins + " of " + ev.target + " coins."; break;
            case "clean": ok = g.crashes == 0 && g.cones == 0;
                why = ok ? "A clean run!" : "You crashed " + g.crashes + " times and hit " + g.cones + " cones."; break;
            case "shoot": { int hits = g.targets + g.bombsShot; ok = hits >= ev.target; why = "You shot " + hits + " of " + ev.target + "."; break; }
            case "speed": { int top = (int) Math.round(g.topKmh); ok = top >= ev.target;
                why = ok ? "You reached " + ev.target + " kilometers an hour!" : "Your top speed was " + top + ". You needed " + ev.target + "."; break; }
            default: { double lim = medalTimes(ev.stage)[ev.target]; ok = g.time <= lim;
                why = "Your time was " + String.format(java.util.Locale.US, "%.1f", g.time) + " seconds. You needed " + Math.round(lim) + "."; }
        }
        if (finished && ev.kind.equals("race")) { if (pos == 1) careerWins++; if (pos <= 3) podiums++; }
        String key = careerKey(evC, evE);
        boolean first = ok && !career.contains(key);
        int prize = ok ? (first ? ev.cash : ev.cash / 4) : 0, bonus = 0;
        if (first && evC < Data.CAREER.length) {
            career.add(key);
            boolean all = true;
            for (int e = 0; e < Data.CAREER[evC].length; e++) if (!career.contains(careerKey(evC, e))) all = false;
            if (all) bonus = Data.CHAPTER_BONUS[evC];
        } else if (first) career.add(key);
        resultOk = ok;
        int coinCash = g.coins * Data.COIN_CASH, hitCash = g.targets * Data.TARGET_CASH + g.bombsShot * Data.BOMB_CASH + g.wrecks * Data.WRECK_CASH, puppyCash = g.puppies * Data.PUPPY_CASH;
        int earned = prize + bonus + coinCash + hitCash + puppyCash;
        cash += earned;
        bank();
        String news = checkAchievements(resultMap(finished));
        save();
        List<String> parts = new ArrayList<>();
        if (prize > 0) parts.add(prize + " for the event");
        if (bonus > 0) parts.add(bonus + " for finishing the " + Data.CHAPTERS[evC] + " chapter");
        if (coinCash > 0) parts.add(coinCash + " for coins");
        if (hitCash > 0) parts.add(hitCash + " for shooting");
        if (puppyCash > 0) parts.add(puppyCash + " for puppies");
        String money = "You earned " + earned + " cash" + (parts.isEmpty() ? "." : ": " + String.join(", ", parts) + ".") + " You have " + cash + " cash."
            + (bonus > 0 && evC + 1 < Data.CAREER.length ? " The next chapter is open!" : "");
        List<String> msg = new ArrayList<>();
        if (ok) {
            a.finish();
            resultTitle = "Event complete!";
            msg.addAll(Arrays.asList("Event complete!", why, money, news, evE + 1 < Data.events(evC).length ? "Press Next event, Play again, or Menu." : "Press Play again, or Menu."));
        } else {
            a.fail();
            resultTitle = "Event not passed";
            msg.addAll(Arrays.asList("Event not passed.", why, money, news, "Press Play again, or Menu."));
        }
        StringBuilder sb = new StringBuilder();
        for (String m : msg) if (m != null && !m.isEmpty()) sb.append(sb.length() > 0 ? " " : "").append(m);
        say(sb.toString());
        host.stateChanged();
    }

    /** After a race: the next stage or event, or this one again. */
    void endLevel(boolean finished, String reason) {
        Data.Stage st = stage;
        int n = level;
        List<String> problems = new ArrayList<>();
        if (finished) {
            if (g.coins < st.need) problems.add("You needed " + st.need + " coins but got " + g.coins + ".");
            if (g.cones > st.maxCones && conesOpt.equals("on")) problems.add("You hit " + g.cones + " cones, the limit was " + st.maxCones + ".");
            if (g.targets < needTargets()) problems.add("You needed to hit " + st.needTargets + " targets but hit " + g.targets + ".");
        }
        boolean ok = finished && problems.isEmpty();
        resultOk = ok;
        boolean first = ok && n > levelsPassed;
        int prize = ok ? (int) Math.round(st.prize * (first ? 2 : 1) * diff.cash) : 0;
        int bonus = ok && g.offTime == 0 && g.crashes == 0 ? Data.CLEAN_BONUS : 0;
        if (first) levelsPassed = n;
        int coinCash = g.coins * Data.COIN_CASH, hitCash = g.targets * Data.TARGET_CASH + g.bombsShot * Data.BOMB_CASH + g.wrecks * Data.WRECK_CASH, puppyCash = g.puppies * Data.PUPPY_CASH;
        int placeCash = racePlace(finished);
        int earned = prize + bonus + coinCash + hitCash + puppyCash + placeCash;
        cash += earned;
        bank();
        String news = checkAchievements(resultMap(ok));
        if (ok && n < Data.LEVELS) levelPick = n + 1;
        save();
        List<String> parts = new ArrayList<>();
        if (prize > 0) parts.add(prize + " for " + (first ? "passing for the first time" : "passing"));
        if (bonus > 0) parts.add(bonus + " for clean driving");
        if (coinCash > 0) parts.add(coinCash + " for coins");
        if (hitCash > 0) parts.add(hitCash + " for shooting");
        if (placeCash > 0) parts.add(placeCash + " for your place");
        if (puppyCash > 0) parts.add(puppyCash + " for puppies");
        String money = "You earned " + earned + " cash" + (parts.isEmpty() ? "." : ": " + String.join(", ", parts) + ".") + " You have " + cash + " cash.";
        String stats = placeText + "Time " + Math.round(g.time) + " seconds. Coins " + g.coins + ". Cones hit " + g.cones + ". Crashes " + g.crashes + ".";
        List<String> msg = new ArrayList<>();
        if (ok) {
            a.finish();
            resultTitle = "Level " + n + " complete!";
            msg.addAll(Arrays.asList("Level " + n + " complete!", stats, money, news,
                n < Data.LEVELS ? "Press Next level, Play again, or Menu." : "You passed every level! Press Play again, or Menu."));
        } else {
            a.fail();
            resultTitle = "Level " + n + " not passed";
            msg.add("Level " + n + " not passed.");
            msg.add(reason);
            msg.addAll(problems);
            msg.addAll(Arrays.asList(stats, money, news, "Press Play again, or Menu."));
        }
        StringBuilder sb = new StringBuilder();
        for (String m : msg) if (m != null && !m.isEmpty()) sb.append(sb.length() > 0 ? " " : "").append(m);
        say(sb.toString());
        host.stateChanged();
    }

    void replay(boolean next) {
        if (level > 0) {
            setupLevel(next && resultOk && level < Data.LEVELS ? level + 1 : level);
            return;
        }
        if (evC >= 0) {
            int c = evC, e = evE;
            if (next && resultOk && e + 1 < Data.events(c).length) e++;
            if (c == Data.STRAIGHT_C) {
                String why = startChallenge(e);
                if (why != null) { toMenu(); say(why); }
            } else startEvent(c, e);
            return;
        }
        setupStage(next && resultOk && !trial && stageI < Data.STAGES.length - 1 ? stageI + 1 : stageI, trial);
    }

    void startEvent(int c, int e) {
        evC = c; evE = e;
        setupStage(Data.events(c)[e].stage, false, true);
    }

    static int parseInt(String s) { try { return Integer.parseInt(s.trim()); } catch (Exception e) { return 0; } }
    static int clampI(int v, int a, int b) { return Math.max(a, Math.min(b, v)); }
    static double clamp(double v, double a, double b) { return Math.max(a, Math.min(b, v)); }

    // ------------------------------------------------------------ helpers
    void say(String text) { lastSaid = text; host.say(text); }

    Data.Vehicle vehicle() { return Data.vehicle(vehicleId); }

    int[] levels(String vid) {
        int[] l = upgrades.get(vid);
        return l == null ? new int[Data.N_UPGRADES] : l;
    }

    Data.Difficulty difficultyDef() {
        for (Data.Difficulty d : Data.DIFFICULTY) if (d.id.equals(difficulty)) return d;
        return Data.DIFFICULTY[0];
    }

    boolean isPhone() { return device.equals("phone"); }

    boolean isBike() { return vehicleId.equals("motorcycle"); }

    // ------------------------------------------------------------ shop and garage
    String buyVehicle(String vid) {
        Data.Vehicle v = Data.vehicle(vid);
        if (owned.contains(vid)) return "You already own the " + v.name + ".";
        if (cash < v.price) {
            a.denied();
            return "You need " + (v.price - cash) + " more cash for the " + v.name + ". Finish stages and collect coins to earn more.";
        }
        cash -= v.price;
        owned.add(vid);
        vehicleId = vid;
        a.engine.configure(engineSpec(vid));
        a.cash();
        String news = checkAchievements(null);
        save();
        return ("You bought the " + v.name + "! You are now driving it. You have " + cash + " cash left. " + news).trim();
    }

    String buyUpgrade(int idx) {
        int[] l = upgrades.get(vehicleId);
        if (l == null) { l = new int[Data.N_UPGRADES]; upgrades.put(vehicleId, l); }
        String label = Data.UPGRADES[idx][1];
        if (l[idx] >= Data.MAX_LEVEL) return label + " is already fully upgraded.";
        int cost = Data.UPGRADE_COST[l[idx]];
        if (cash < cost) {
            a.denied();
            return "You need " + (cost - cash) + " more cash for the next " + label + " level.";
        }
        cash -= cost;
        l[idx]++;
        a.cash();
        String news = checkAchievements(null);
        save();
        return (label + " upgraded to level " + l[idx] + "! You have " + cash + " cash left. " + news).trim();
    }

    void getInSound(String vid, double d) {
        if (vid.equals("motorcycle")) { a.seat(d); a.kickstand(d + 0.5); }
        else { a.doorOpen(d); a.seat(d + 0.4); a.doorClose(d + 0.9); a.seatbelt(d + 1.3, true); }
    }

    void getOutSound(String vid, double d) {
        if (vid.equals("motorcycle")) { a.kickstand(d); a.seat(d + 0.3); }
        else { a.seatbelt(d, false); a.doorOpen(d + 0.3); a.doorClose(d + 1.0); }
    }

    /** Get out of the vehicle you drive and walk over to another one in the garage. */
    String chooseVehicle(String vid) {
        previewT = -1;
        a.silence();
        double d = 0;
        if (seated.equals("on")) { getOutSound(vehicleId, 0); d = 1.4; }
        a.footsteps(4, d);
        getInSound(vid, d + 1.9);
        vehicleId = vid;
        seated = "on";
        save();
        a.engine.configure(engineSpec(vid));
        return "You got " + (vid.equals("motorcycle") ? "on" : "in") + " the " + vehicle().name + ". You are now driving it.";
    }

    /** Get in or out of the vehicle you drive, right there in the garage. */
    String garageSeat() {
        previewT = -1;
        a.silence();
        Data.Vehicle v = vehicle();
        boolean bike = vehicleId.equals("motorcycle");
        if (seated.equals("on")) {
            seated = "off";
            save();
            getOutSound(vehicleId, 0);
            return "You got " + (bike ? "off" : "out of") + " the " + v.name + ". Your next race starts with you standing next to it.";
        }
        seated = "on";
        save();
        getInSound(vehicleId, 0);
        return "You got " + (bike ? "on" : "in") + " the " + v.name + ".";
    }

    /** Returns words to say about new achievements, or an empty string. */
    String checkAchievements(Map<String, Object> r) {
        boolean fin = r != null && Boolean.TRUE.equals(r.get("ok"));
        Data.Stage st = r == null ? null : (Data.Stage) r.get("stage");
        Map<String, Boolean> t = new HashMap<>();
        t.put("first_finish", fin);
        t.put("clean", fin && ((Double) r.get("off_time")) == 0 && ((Integer) r.get("crashes")) == 0);
        t.put("coin_sweep", fin && st.coins > 0 && ((Integer) r.get("coins")) == st.coins);
        t.put("cone_dodger", fin && st.cones > 0 && ((Integer) r.get("cones")) == 0 && conesOpt.equals("on"));
        t.put("piggy_bank", totalCoins >= 100);
        t.put("power_up", powerupsTotal >= 1);
        t.put("power_player", powerupsTotal >= 20);
        t.put("new_wheels", owned.size() >= 2);
        boolean tuned = false, full = false;
        for (int[] l : upgrades.values()) {
            boolean all = true;
            for (int i = 0; i < Data.N_UPGRADES; i++) { if (l[i] > 0) tuned = true; if (l[i] < Data.MAX_LEVEL) all = false; }
            if (all) full = true;
        }
        t.put("tuned_up", tuned);
        t.put("fully_loaded", full);
        t.put("collector", owned.size() >= Data.VEHICLES.length);
        t.put("night_owl", passed.contains(4));
        boolean champ = true;
        for (int i = 0; i < Data.STAGES.length; i++) if (!passed.contains(i)) champ = false;
        t.put("champion", champ);
        t.put("big_saver", cash >= 1000);
        t.put("puppy_protector", puppiesTotal >= 10);
        t.put("sharpshooter", targetsTotal >= 10);
        t.put("bomb_squad", bombsShotTotal >= 10);
        t.put("bomb_dodger", fin && st.bombs > 0 && ((Integer) r.get("bombs")) == 0);
        t.put("nitro_rush", nitrosTotal >= 10);
        t.put("speed_demon", topKmh >= 200);
        boolean anyMedal = false, gold = false;
        Set<String> medalStages = new HashSet<>();
        for (Map.Entry<String, Object[]> e : trials.entrySet()) {
            String m = (String) e.getValue()[1];
            if (!m.equals("none")) { anyMedal = true; medalStages.add(e.getKey().substring(e.getKey().indexOf(':') + 1)); }
            if (m.equals("gold")) gold = true;
        }
        t.put("on_the_clock", anyMedal);
        t.put("gold_rush", gold);
        t.put("medal_case", medalStages.size() >= 5);
        t.put("range_rookie", rangeBest >= 10);
        t.put("range_master", rangeBest >= 25);
        t.put("mountain_goat", passed.contains(7));
        t.put("road_warrior", distance >= 100000);
        t.put("high_roller", cash >= 5000);
        t.put("level_50", levelsPassed >= 50);
        t.put("level_100", levelsPassed >= 100);
        t.put("level_400", levelsPassed >= 400);
        t.put("level_800", levelsPassed >= 800);
        t.put("level_1000", levelsPassed >= Data.LEVELS);
        List<String> fresh = new ArrayList<>();
        for (String[] ach : Data.ACHIEVEMENTS) {
            if (Boolean.TRUE.equals(t.get(ach[0])) && !achievements.contains(ach[0])) {
                achievements.add(ach[0]);
                cash += Data.ACHIEVEMENT_CASH;
                fresh.add(ach[1]);
            }
        }
        if (!achievements.contains("big_saver") && cash >= 1000) {
            achievements.add("big_saver");
            cash += Data.ACHIEVEMENT_CASH;
            fresh.add("Big Saver");
        }
        String done = checkMissions(r != null, fin);
        if (fresh.isEmpty()) {
            if (!done.isEmpty()) a.achievement(0.9);
            return done;
        }
        a.achievement(0.9);
        return ((fresh.size() == 1 ? "Achievement" : "Achievements") + " unlocked: " + String.join(", ", fresh)
            + "! Plus " + (Data.ACHIEVEMENT_CASH * fresh.size()) + " cash. " + done).trim();
    }

    // ------------------------------------------------------------ menu previews
    void previewEngine(Data.Vehicle v) {
        a.engine.configure(engineSpec(v.id));
        previewVehicle = v;
        previewT = 0;
    }

    void runPreview(double dt) {
        if (previewT < 0 || previewVehicle == null) return;
        previewT += dt;
        double t = previewT;
        if (t >= 2.6) {
            a.silence();
            a.engine.configure(engineSpec(vehicleId));
            previewT = -1;
            return;
        }
        Data.Vehicle v = previewVehicle;
        double shape = t < 0.4 ? 0 : (t < 1.6 ? Math.min(1, (t - 0.4) / 1.0) : Math.max(0, 1 - (t - 1.6) / 0.9));
        a.engine.rpm.target = v.electric ? shape : v.idle + shape * (v.redline * 0.9 - v.idle);
        a.engine.throttle.target = (t > 0.4 && t < 1.6) ? 1.0 : 0.15;
        a.engine.gain.target = 0.4 * engineVol;
    }

    // ------------------------------------------------------------ stage setup
    String trialKey(int i) { return difficulty + ":" + i; }

    double[] medalTimes(int i) {
        Data.Stage st = Data.STAGES[i];
        double ideal = st.len / (st.kmh / 3.6 * difficultyDef().speed);
        double[] out = new double[3];
        for (int k = 0; k < 3; k++) out[k] = Math.round(ideal * Data.MEDAL_FACTOR[k] * 10) / 10.0;
        return out;
    }

    void setupStage(int i) { setupStage(i, false); }

    void setupStage(int i, boolean asTrial) { setupStage(i, asTrial, false); }

    int levelOpen() { return Math.min(Data.LEVELS, levelsPassed + 1); }

    void setupLevel(int n) {
        levelPick = n;
        save();
        level = n;
        setupStage(-1, false, false);
    }

    void setupStage(int i, boolean asTrial, boolean asEvent) {
        previewT = -1;
        trial = asTrial;
        if (!asEvent) evC = evE = -1;
        if (i >= 0) level = 0;
        a.silence();
        stageI = i;
        stage = level > 0 ? Data.levelStage(level) : Data.STAGES[i];
        diff = difficultyDef();
        Data.Vehicle v = vehicle();
        int[] lv = levels(vehicleId);
        topStat = v.top * (1 + 0.06 * lv[0]);
        accelStat = v.accel * (1 + 0.2 * lv[0]);
        steerStat = v.steer * (1 + 0.1 * lv[1]);
        gripStat = v.grip * (1 + 0.12 * lv[2]);
        toughStat = v.tough * (1 + 0.25 * lv[3]);
        List<String> on = modsOn(vehicleId);
        double addTop = 0, addAccel = 0, addSteer = 0, addTough = 0;
        for (String id : on) { Data.Mod m = Data.mod(id); if (m == null) continue; addTop += m.top; addAccel += m.accel; addSteer += m.steer; addTough += m.tough; }
        topStat *= 1 + addTop; accelStat *= 1 + addAccel; steerStat *= 1 + addSteer; toughStat *= 1 + addTough;
        brakeStat = on.contains("brakes") ? 1.6 : 1;
        offroadStat = on.contains("suspension") ? 1.6 : 1;
        shiftTime = on.contains("gearbox") ? 0.08 : 0.18;
        turboMod = on.contains("turbo"); superMod = on.contains("supercharger"); exhaustMod = on.contains("exhaust");
        loud = (on.contains("big_engine") ? 1.15 : 1) * (exhaustMod ? 1.3 : 1);
        a.engine.configure(engineSpec(vehicleId));
        carX = 0; carZ = 0; carSpeed = 0;
        buildRoad();
        buildObjects();
        timeLimit = stage.time > 0 && !trial && evC < 0 ? stage.time * diff.time : 0;
        g = new Run();
        g.bottles = lv[4];
        g.armor = on.contains("armor");
        rivals.clear();
        Data.Event ev = eventDef();
        double skill = 0;
        if (ev != null && ev.kind.equals("race")) skill = ev.skill;
        else if (ev == null && !trial && !rivalsOpt.equals("off"))
            skill = level > 0 ? 0.85 + 0.25 * (level - 1) / (Data.LEVELS - 1) : 0.85 + 0.02 * i;
        if (skill > 0) {
            List<String> names = new ArrayList<>(Arrays.asList(Data.RIVAL_NAMES));
            Collections.shuffle(names, rnd);
            for (int k = 0; k < 3; k++) {
                Rival r = new Rival();
                r.name = names.get(k);
                r.z = 10.0 * (k + 1);
                r.x = k % 3 == 0 ? -0.45 : k % 3 == 1 ? 0.45 : 0;
                r.skill = skill * (0.97 + rnd.nextDouble() * 0.06);
                r.nextFire = now + 6 + rnd.nextDouble() * 6;
                Data.Vehicle rv;
                do { rv = Data.VEHICLES[rnd.nextInt(Data.VEHICLES.length)]; } while (rv.id.equals("motorcycle"));
                r.vid = rv.id;
                r.wob = rnd.nextDouble() * 6;
                rivals.add(r);
            }
        }
        g.pos = rivals.size() + 1;
        fight = !rivals.isEmpty() && rivalsOpt.equals("fight");
        state = "ready";
        String nitro = g.bottles > 0 ? " You have " + g.bottles + " nitrous " + (g.bottles == 1 ? "bottle" : "bottles") + ". Press Nitrous to fire one." : "";
        String where;
        if ((quickStart.equals("on") || isPhone()) && seated.equals("on")) {
            g.inCar = true; g.engineOn = true; g.engLevel = 1;
            where = " You are " + (isBike() ? "on" : "in") + " your " + v.name + " with the engine running. Press Start race, or tap the screen.";
        } else where = " You are standing next to your " + v.name + ". Press Get in" + (isPhone() ? ", or tap the screen." : ".");
        if (level > 0) {
            String lim = timeLimit > 0 ? " You have " + Math.round(timeLimit) + " seconds." : "";
            String off = "";
            if (stage.bombs > 0 && bombsOpt.equals("off")) off += " Bombs are off in Settings.";
            if (stage.targets > 0 && targetsOpt.equals("off")) off += " Targets are off in Settings, so you don't need to hit any.";
            say("Level " + level + " of " + Data.LEVELS + ", " + stage.name.substring(stage.name.indexOf(": ") + 2) + ". " + stage.goal + off + lim + nitro + where);
        } else if (ev != null) {
            if (evC == Data.STRAIGHT_C) say("Straightaway challenge, " + ev.name + ". " + eventGoal(ev) + nitro + where);
            else say("Career, chapter " + (evC + 1) + ", event " + (evE + 1) + ", " + ev.name + ". " + eventGoal(ev) + nitro + where);
        } else if (trial) {
            double[] mt = medalTimes(i);
            say("Time trial, stage " + (i + 1) + ", " + stage.name + ". Reach the finish as fast as you can. Gold is "
                + Math.round(mt[0]) + " seconds, silver " + Math.round(mt[1]) + ", bronze " + Math.round(mt[2]) + "." + nitro + where);
        } else {
            String limit = timeLimit > 0 ? " You have " + Math.round(timeLimit) + " seconds." : "";
            String off = "";
            if (stage.bombs > 0 && bombsOpt.equals("off")) off += " Bombs are off in Settings.";
            if (stage.targets > 0 && targetsOpt.equals("off")) off += " Targets are off in Settings, so you don't need to hit any.";
            say("Stage " + (i + 1) + ", " + stage.name + ". " + stage.goal + off + limit + nitro + where);
        }
        host.stateChanged();
    }

    void buildRoad() {
        road.clear();
        double z = 120;
        while (stage.curves > 0 && z < stage.len - 80) {
            z += 80 + rnd.nextDouble() * 120;
            double len = 110 + rnd.nextDouble() * 130;
            if (z + len > stage.len - 40) break;
            Seg s = new Seg();
            s.start = z; s.len = len;
            s.curve = (0.35 + rnd.nextDouble() * 0.65) * stage.curves * (rnd.nextBoolean() ? 1 : -1);
            road.add(s);
            z += len;
        }
    }

    double curveAt(double z) {
        for (Seg s : road) if (z >= s.start && z < s.start + s.len) return s.curve * Math.sin(Math.PI * (z - s.start) / s.len);
        return 0;
    }

    void buildObjects() {
        objects.clear();
        List<String> types = new ArrayList<>();
        for (int i = 0; i < stage.coins; i++) types.add("coin");
        if (conesOpt.equals("on")) for (int i = 0; i < stage.cones; i++) types.add("cone");
        for (int i = 0; i < diff.powerups; i++) types.add("power");
        Data.Event ev = eventDef();
        boolean forced = ev != null && ev.kind.equals("shoot");
        if ((ev == null || !ev.kind.equals("race")) && puppiesOpt.equals("on")) for (int i = 0; i < (stage.puppies >= 0 ? stage.puppies : Data.PUPPIES[stageI]); i++) types.add("puppy");
        if (bombsOpt.equals("on") || forced) for (int i = 0; i < stage.bombs; i++) types.add("bomb");
        if (targetsOpt.equals("on") || forced) for (int i = 0; i < stage.targets; i++) types.add("target");
        int kinds = nitrousRoad.equals("on") ? Data.POWER_IDS.length : Data.POWER_IDS.length - 1;   // nitrous is last
        Collections.shuffle(types, rnd);
        double spacing = (stage.len - 220.0) / Math.max(1, types.size());
        double[] lanes = {-0.4, 0, 0.4}, targetLanes = {-0.6, -0.3, 0, 0.3, 0.6};
        for (int i = 0; i < types.size(); i++) {
            Obj o = new Obj();
            o.type = types.get(i);
            o.z = 160 + i * spacing + rnd.nextDouble() * spacing * 0.4;
            o.x = o.type.equals("target") ? targetLanes[rnd.nextInt(5)] : lanes[rnd.nextInt(3)];
            o.kind = Data.POWER_IDS[rnd.nextInt(kinds)];
            o.side = rnd.nextBoolean() ? 1 : -1;
            o.colour = PUPPY_COLOURS[rnd.nextInt(PUPPY_COLOURS.length)];
            objects.add(o);
        }
    }

    // ------------------------------------------------------------ getting in, the engine
    void toggleInOut() {
        if (!(state.equals("ready") || state.equals("countdown") || state.equals("driving"))) return;
        Data.Vehicle v = vehicle();
        if (g.inCar) {
            if (carSpeed > 1) {
                say("Stop first before you get " + (isBike() ? "off" : "out") + ". Press Brake, or press Engine to turn it off.");
                return;
            }
            g.inCar = false;
            seated = "off";
            save();
            if (isBike()) { a.kickstand(0); a.seat(0.3); }
            else { a.seatbelt(0, false); a.doorOpen(0.3); a.doorClose(1.0); }
            say("You got " + (isBike() ? "off" : "out of") + " the " + v.name + "."
                + (g.engineOn ? " The engine is still running." : "") + " Press Get in to get back " + (isBike() ? "on." : "in."));
        } else {
            g.inCar = true;
            if (!seated.equals("on")) { seated = "on"; save(); }
            if (isBike()) { a.seat(0); a.kickstand(0.5); }
            else { a.doorOpen(0); a.seat(0.4); a.doorClose(0.9); a.seatbelt(1.3, true); }
            String where = "You are " + (isBike() ? "on" : "in") + " the " + v.name + ".";
            if (g.engineOn) say(where + " The engine is running." + (state.equals("ready") ? " Press Start race." : ""));
            else say(where + " Press Engine to start it.");
        }
        host.stateChanged();
    }

    void toggleEngine() {
        if (!(state.equals("ready") || state.equals("countdown") || state.equals("driving"))) return;
        if (!g.inCar) { say("Get in first."); return; }
        if (g.crankUntil > 0) return;
        boolean electric = vehicle().electric;
        a.keyTurn();
        if (g.engineOn) {
            g.engineOn = false;
            if (electric) a.evOff();
            say("Engine off." + (state.equals("ready") ? "" : " Press Engine to start it again."));
        } else {
            if (electric) { a.evOn(); g.crankUntil = now + 0.4; }
            else { a.starter(); g.crankUntil = now + 0.9; }
            say("Starting.");
        }
        host.stateChanged();
    }

    void startRace() {
        if (!state.equals("ready")) return;
        if (!g.inCar) { say("Get in your " + vehicle().name + " first."); return; }
        if (!g.engineOn) { say("Start the engine first. Press Engine."); return; }
        state = "countdown";
        cdT = 0;
        cdBeeps = 0;
        say("3, 2, 1, go!");
        host.stateChanged();
    }

    void tickVehicle() {
        if (g.crankUntil > 0 && now >= g.crankUntil) {
            g.crankUntil = 0;
            g.engineOn = true;
            g.flare = 1;
            say(state.equals("ready") ? "Engine running. Press Start race." : "Engine running.");
            host.stateChanged();
        }
    }

    /** Fade the engine in and out, with a little rev when it catches, like a real start. */
    void engineSound(double dt, double rpm, double throttle) {
        Data.Vehicle v = vehicle();
        double target = g.engineOn ? 1 : 0, sp = target > g.engLevel ? 6 : 2.5;
        g.engLevel += (target - g.engLevel) * Math.min(1, dt * sp);
        g.flare = Math.max(0, g.flare - dt * 1.2);
        if (v.electric) a.engine.rpm.target = rpm;
        else if (g.engineOn) a.engine.rpm.target = Math.max(rpm, v.idle) * (1 + 0.5 * g.flare);
        else a.engine.rpm.target = v.idle * (0.3 + 0.7 * g.engLevel);
        a.engine.throttle.target = g.engineOn ? throttle : 0;
        a.engine.gain.target = 0.4 * engineVol * (g.engLevel > 0.01 ? g.engLevel : 0) * (state.equals("menu") ? 1 : loud);
    }

    // ------------------------------------------------------------ every frame
    void step(double dt) {
        now += dt;
        switch (state) {
            case "menu": runPreview(dt); break;
            case "ready": tickVehicle(); engineSound(dt, 0, 0.1); break;
            case "countdown":
                tickVehicle();
                engineSound(dt, 0, 0.1);
                cdT += dt;
                if (cdBeeps < 3 && cdT > 0.6 + cdBeeps * 0.8) { a.count(false); cdBeeps++; }
                if (cdT > 3.0) {
                    a.count(true);
                    state = "driving";
                    nextTaunt = 0;
                    if (!rivals.isEmpty()) {
                        String words = taunt(rivals.get(rnd.nextInt(rivals.size())), "start", 0.9);
                        if (!words.isEmpty()) say(words.trim());
                    }
                    host.stateChanged();
                }
                break;
            case "driving": update(dt); break;
            case "range": updateRange(dt); break;
            default: break;
        }
    }

    String where() {
        double x = carX;
        if (x < -1) return "off the road on the left";
        if (x > 1) return "off the road on the right";
        if (x < -0.45) return "near the left edge";
        if (x > 0.45) return "near the right edge";
        if (x < -0.15) return "a little left of the middle";
        if (x > 0.15) return "a little right of the middle";
        return "in the middle of the road";
    }

    double gearbox(double speed, double top) {
        Data.Vehicle v = vehicle();
        if (v.electric) return speed / top;
        int n = v.gears;
        double frac = clamp(speed / top, 0, 1.3);
        int gear = n - 1;
        for (int i = 0; i < n; i++) if (frac < Math.pow((i + 1.0) / n, 0.8)) { gear = i; break; }
        double lo = Math.pow((double) gear / n, 0.8), hi = Math.pow((gear + 1.0) / n, 0.8);
        double within = (frac - lo) / (hi - lo);
        double start = gear == 0 ? v.idle : v.redline * 0.55;
        double rpm = start + within * (v.redline * 0.92 - start);
        if (gear > g.gear) {
            a.shift();
            g.shiftUntil = now + shiftTime;
            if (turboMod) a.blowoff();
            if (exhaustMod) a.backfire();
        }
        g.gear = gear;
        return clamp(rpm, v.idle, v.redline);
    }

    void setEdge(double close, double pan, double speedMs, boolean off) {
        double moving = Math.min(1, speedMs / 4);
        a.rumble.rate = speedMs / 0.305;
        a.rumble.gain.target = edge.equals("rumble") && close > 0 ? (0.3 + 0.5 * close) * moving : 0;
        a.gravel.rate = 60 + speedMs * 30;
        a.gravel.gain.target = edge.equals("gravel") ? close * 0.7 * moving : 0;
        a.edgeTone.gain.target = edge.equals("tone") ? close * 0.15 : 0;
        a.edgeTone.freq.target = 300 + close * 600;
        a.rumble.pan.target = pan; a.gravel.pan.target = pan; a.edgeTone.pan.target = pan; a.offroad.pan.target = pan;
        if (edge.equals("beeps") && close > 0 && now > nextBeep) {
            a.edgeBeep(close, pan);
            nextBeep = now + (0.45 - 0.37 * close);
        }
        a.offroad.rate = 150 + speedMs * 40;
        a.offroad.gain.target = off ? 0.6 * Math.max(moving, 0.3) : 0;
    }

    void update(double dt) {
        Data.Stage st = stage;
        double top = st.kmh / 3.6 * topStat * diff.speed;
        g.time += dt;
        tickVehicle();

        // power-up timers
        if (g.magnet > 0 && (g.magnet -= dt) <= 0) { a.powerEnd(); say("Magnet is over."); }
        if (g.turbo > 0 && (g.turbo -= dt) <= 0) { a.powerEnd(); say("Turbo is over."); }
        if (g.autopilot > 0 && (g.autopilot -= dt) <= 0) { a.powerEnd(); say("Autopilot is over."); }
        if (g.nitrous > 0 && (g.nitrous -= dt) <= 0) {
            a.powerEnd();
            say("Nitrous is over." + (g.bottles > 0 ? " " + g.bottles + (g.bottles == 1 ? " bottle" : " bottles") + " left." : ""));
        }
        boolean nos = g.nitrous > 0;
        double limit = top * (g.turbo > 0 ? 1.35 : 1.0) * (nos ? 1.6 : 1.0);

        // speed and throttle
        double accel = 5 * accelStat * (g.turbo > 0 ? 2 : 1) * (nos ? 3 : 1), throttle;
        boolean canGo = g.inCar && g.engineOn;
        boolean auto = speed.equals("auto");
        if (!canGo || (auto && brakeHeld)) {
            boolean br = brakeHeld && g.inCar;
            carSpeed = Math.max(0, carSpeed - (br ? 12 * brakeStat : 1.5) * dt);
            throttle = 0;
        } else if (auto) {
            throttle = carSpeed < limit - 0.3 ? 1.0 : 0.35;
            carSpeed = carSpeed < limit ? Math.min(limit, carSpeed + accel * dt) : Math.max(limit, carSpeed - 3 * dt);
        } else {
            if (goHeld) { carSpeed += accel * 1.2 * dt; throttle = 1; }
            else if (brakeHeld) { carSpeed -= 12 * brakeStat * dt; throttle = 0; }
            else { carSpeed -= dt; throttle = 0.15; }
            carSpeed = clamp(carSpeed, 0, Math.max(limit, Math.min(carSpeed, top * 1.35 * (nos ? 1.6 : 1))));
            if (carSpeed > limit) carSpeed = Math.max(limit, carSpeed - 3 * dt);
        }
        double ax = Math.abs(carX);
        boolean off = ax > 1;
        if (off) {
            double cap = top * Math.min(0.9, 0.35 * gripStat * Math.sqrt(toughStat) * offroadStat);
            if (carSpeed > cap) carSpeed = Math.max(cap, carSpeed - 15 * dt);
        }

        // steering and curves
        double sf = Math.min(1, carSpeed / top);
        double steer = g.inCar ? clamp(steerIn, -1, 1) : 0;
        steerVis = steer > 0.2 ? 1 : (steer < -0.2 ? -1 : 0);
        braking = brakeHeld && g.inCar;
        carX += steer * dt * (0.35 + 0.65 * sf) * steerStat;
        double push = curveAt(carZ) * sf * sf * 0.65 * dt * diff.curve / gripStat;
        if (g.autopilot > 0) carX -= carX * Math.min(1, 2.5 * dt);
        else carX -= push;
        carZ += carSpeed * dt;

        if (Math.abs(carX) > 1.45) { crash(); return; }
        if (off) g.offTime += dt;
        if (off && !g.wasOff) say(carX < 0 ? "Off the road, left! Steer right." : "Off the road, right! Steer left.");
        if (!off && g.wasOff) say("Back on the road.");
        g.wasOff = off;

        // engine, tires and wind
        double rpm = gearbox(carSpeed, top);
        if (now < g.shiftUntil) throttle = 0.05;
        engineSound(dt, rpm, throttle);
        a.tires.gain.target = (0.04 + 0.14 * sf) * Math.min(1, carSpeed / 2);
        a.wind.gain.target = 0.12 * Math.pow(carSpeed / 30, 2);
        a.turbo.gain.target = g.turbo > 0 ? 0.12 : 0;
        a.nitro.gain.target = nos ? 0.2 : 0;
        // Tires squeal when you turn hard at speed or brake hard, and not on gravel.
        double lateral = Math.abs(steer) * sf * sf * (Math.abs(curveAt(carZ)) > 0.6 ? 1.3 : 1.0);
        double sq = clamp((lateral - 0.55) / 0.45, 0, 1) * 0.1;
        if (brakeHeld && carSpeed > 8 && g.inCar) sq = Math.max(sq, 0.08 * clamp(carSpeed / 30, 0, 1));
        if (off) sq = 0;
        a.squeal.gain.target = sq;
        a.squealTone.gain.target = sq * 0.25;
        a.squealTone.freq.target = 900 + 400 * clamp(lateral, 0, 1);
        Data.Vehicle ve = vehicle();
        double rfrac = ve.electric ? 0 : clamp(rpm / ve.redline, 0, 1);
        boolean piston = g.engineOn && !ve.electric;
        a.whistle.freq.target = 1800 + 2600 * rfrac * (0.4 + 0.6 * throttle);
        a.whistle.gain.target = piston && turboMod ? 0.035 * rfrac * throttle : 0;
        a.whine.freq.target = 300 + rpm * 0.25;
        a.whine.gain.target = piston && superMod ? (0.02 + 0.03 * throttle) * rfrac : 0;
        if (!rivals.isEmpty()) updateRivals(dt);
        g.topKmh = Math.max(g.topKmh, carSpeed * 3.6);
        Data.Event sev = eventDef();
        if (sev != null && sev.kind.equals("speed") && g.topKmh >= sev.target) { endStage(true, ""); return; }

        // edge of the road
        double close = off ? 1 : clamp((ax - 0.45) / 0.55, 0, 1);
        double pan = carX > 0 ? 0.85 : (carX < 0 ? -0.85 : 0);
        setEdge(close, pan, carSpeed, off);

        // guide ping from the middle of the road
        if (!guide.equals("off") && now > g.nextGuide) {
            a.guide(guide.equals("loud") ? 0.18 : 0.07, clamp(-carX, -1, 1));
            g.nextGuide = now + 0.8;
        }

        // curve warnings
        for (Seg s : road) {
            if (!s.told && carZ > s.start - 60) {
                s.told = true;
                String side = s.curve < 0 ? "left" : "right";
                a.curveTick(s.curve < 0 ? -0.8 : 0.8);
                say(Math.abs(s.curve) > 0.6 ? "Sharp curve " + side + "." : "Curve " + side + ".");
            }
        }

        // coins, cones, power ups and puppies
        double width = diff.width;
        for (Obj ob : objects) {
            if (ob.done) continue;
            double dist = ob.z - carZ;
            if (ob.type.equals("puppy")) { updatePuppy(ob, dist, dt, width); continue; }
            if (ob.type.equals("target")) {   // targets stand beside and above the road: you can only shoot them
                if (dist < -3) ob.done = true;
                else if (dist < 90 && now > ob.next) {
                    double d = Math.max(0, dist), vol = Math.pow(1 - d / 90, 1.5);
                    a.targetAhead(0.05 + vol * 0.3, clamp((ob.x - carX) * 1.4, -1, 1), linedUp(ob) && aimHelp.equals("on"));
                    ob.next = now + 0.3 + 0.4 * d / 90;
                }
                continue;
            }
            if (dist < 0) {
                ob.done = true;
                double reach = ob.type.equals("coin") && g.magnet > 0 ? 1.2 : width;
                if (Math.abs(carX - ob.x) < reach) {
                    if (ob.type.equals("bomb")) { bombHit(ob); if (!state.equals("driving")) return; }
                    else touch(ob);
                }
                continue;
            }
            if (dist < 90 && now > ob.next) {
                double vol = Math.pow(1 - dist / 90, 1.5), opan = clamp((ob.x - carX) * 1.4, -1, 1), gap = 0.22 + 0.5 * dist / 90;
                if (ob.type.equals("coin")) a.coinAhead(0.05 + vol * 0.35, opan);
                else if (ob.type.equals("cone")) a.coneAhead(0.05 + vol * 0.35, opan);
                else if (ob.type.equals("bomb")) {
                    ob.tock = !ob.tock;
                    a.bombTick(0.05 + vol * 0.35, opan, ob.tock);
                    if (dist < 30) a.bombBeep(0.04 + vol * 0.12, opan);
                    gap = 0.1 + 0.45 * dist / 90;
                }
                else a.powerAhead(0.04 + vol * 0.25, opan);
                ob.next = now + gap;
            }
        }

        // distance and time
        double left = st.len - carZ;
        if (!g.half && carZ > st.len / 2.0) { g.half = true; say("Halfway there."); }
        if (!g.near && left < 100) { g.near = true; say("100 meters to the finish."); }
        if (timeLimit > 0) {
            double remain = timeLimit - g.time;
            if (!g.s30 && remain < 30) { g.s30 = true; say("30 seconds left."); }
            if (!g.s10 && remain < 10) { g.s10 = true; say("10 seconds left!"); }
            if (remain <= 0) { endStage(false, "Time is up."); return; }
        }
        if (carZ >= st.len) endStage(true, "");
    }

    void updatePuppy(Obj ob, double dist, double dt, double width) {
        double pan = clamp((ob.x - carX) * 1.4, -1, 1);
        double far = Math.pow(1 - clamp(dist, 0, 130) / 130, 1.3);
        if (ob.state.equals("waiting")) {
            if (dist > 110) return;
            ob.state = "in";
            ob.lane = ob.x;
            ob.x = ob.side * 1.7;
            ob.dir = -ob.side;
            a.puppyBark(0.1 + 0.3 * far, clamp((ob.x - carX) * 1.4, -1, 1));
            ob.next = now + 0.6;
            say("Puppy running into the street from the " + (ob.side < 0 ? "left" : "right") + "!");
            return;
        }
        if (ob.state.equals("in") || ob.state.equals("leave")) {
            boolean in = ob.state.equals("in");
            double goal = in ? ob.lane : -ob.side * 2.0, stepX = (in ? 1.4 : 1.8) * dt;
            ob.x += clamp(goal - ob.x, -stepX, stepX);
            if (now > ob.paw && dist > -5) { a.paws(0.04 + 0.08 * far, pan); ob.paw = now + 0.11; }
            if (in && Math.abs(goal - ob.x) < 1e-3) ob.state = "sit";
            if (!in && Math.abs(ob.x) >= 1.95) { ob.done = true; return; }
        }
        if ((ob.state.equals("in") || ob.state.equals("sit")) && dist > 0 && dist < 130 && now > ob.next) {
            a.puppyBark(0.06 + 0.32 * far, pan);
            ob.next = now + 0.45 + rnd.nextDouble() * 0.15 + 0.5 * dist / 130;
        }
        if (ob.state.equals("leave") || ob.resolved) return;
        if (dist > 0 && dist < 70 && carSpeed < 1) {
            ob.wait += dt;
            if (ob.wait > 1.2) puppySafe(ob, "The puppy crossed safely. Thanks for waiting!");
            return;
        }
        if (dist < 0) {
            boolean inRoad = Math.abs(ob.x) < 1.1;
            if (inRoad && Math.abs(carX - ob.x) < width) {
                if (carSpeed < 4.2) puppySafe(ob, "You slowed down and the puppy stepped aside. Good driving!");
                else {
                    ob.resolved = true;
                    ob.state = "leave";
                    g.scares++;
                    a.yelp(pan);
                    carSpeed *= 0.4;
                    host.pop("Whoa!", ORANGE);
                    say("Whoa! The puppy jumped out of the way just in time. Slow down for puppies.");
                }
            } else puppySafe(ob, "Puppy safe!");
        }
    }

    void puppySafe(Obj ob, String msg) {
        ob.resolved = true;
        ob.state = "leave";
        g.puppies++;
        a.happyPuppy(clamp((ob.x - carX) * 1.4, -1, 1));
        host.pop("Puppy safe!", PINK);
        say(msg + " Plus " + Data.PUPPY_CASH + " cash.");
    }

    void touch(Obj ob) {
        double pan = clamp(ob.x - carX, -1, 1);
        switch (ob.type) {
            case "coin":
                g.coins++;
                a.coinGet();
                host.pop("+" + Data.COIN_CASH, YELLOW);
                say("Coin! " + g.coins + ".");
                break;
            case "cone":
                if (g.shield) {
                    g.shield = false;
                    a.shieldUsed(pan);
                    host.pop("Shield!", CYAN);
                    say("Your shield bounced the cone away!");
                    return;
                }
                g.cones++;
                a.coneHit(pan);
                carSpeed *= 1 - 0.5 / toughStat;
                host.pop("Bump!", ORANGE);
                say("Hit a cone! " + g.cones + ".");
                break;
            default: {
                int k = Arrays.asList(Data.POWER_IDS).indexOf(ob.kind);
                g.powerups++;
                String desc = Data.POWER_DESC[k];
                if (ob.kind.equals("shield")) g.shield = true;
                else if (ob.kind.equals("magnet")) g.magnet = Data.POWER_SECS[k];
                else if (ob.kind.equals("turbo")) g.turbo = Data.POWER_SECS[k];
                else if (ob.kind.equals("nitrous")) {
                    g.bottles = Math.min(Data.NITROUS_MAX, g.bottles + 1);
                    desc = "You have " + g.bottles + ". Press Nitrous to fire it.";
                }
                else g.autopilot = Data.POWER_SECS[k];
                a.powerGet(ob.kind);
                host.pop(Data.POWER_NAMES[k] + "!", CYAN);
                say(Data.POWER_NAMES[k] + "! " + desc);
            }
        }
    }

    // ------------------------------------------------------------ shooting, bombs and nitrous
    int needTargets() { return targetsOpt.equals("on") && !trial && evC < 0 ? stage.needTargets : 0; }

    /** One button for everything before the race: get in, start the engine, start the race, then nitrous. */
    void nextStep() {
        if (state.equals("range")) { rangeFire(); return; }
        if (state.equals("driving")) { fireNitrous(); return; }
        if (!state.equals("ready")) return;
        if (!g.inCar) toggleInOut();
        else if (!g.engineOn) { if (g.crankUntil == 0) toggleEngine(); }
        else startRace();
    }

    double aimWidth() { return 0.15 + 0.5 * diff.width; }
    boolean linedUp(Obj ob) { return Math.abs(ob.x - carX) < aimWidth(); }

    void fire() {
        if (!state.equals("driving")) return;
        if (!g.inCar) { say("Get in first."); return; }
        if (now < g.nextShot) return;
        g.nextShot = now + Data.SHOT_GAP;
        g.shots++;
        a.shoot();
        Obj best = null;
        double bestD = Data.SHOT_RANGE;
        for (Obj ob : objects) {
            if (ob.done || !(ob.type.equals("target") || ob.type.equals("bomb"))) continue;
            double d = ob.z - carZ;
            if (d > 0 && d < bestD && linedUp(ob)) { best = ob; bestD = d; }
        }
        if (best == null) {
            Rival hit = null;
            for (Rival r : rivals) {
                double d = r.z - carZ;
                if (!r.done && d > 0 && d < bestD && Math.abs(r.x - carX) < aimWidth()) { hit = r; bestD = d; }
            }
            if (hit != null) {
                g.rivalHits++;
                double hp = clamp((hit.x - carX) * 1.4, -1, 1);
                hit.hp--;
                hit.chargeAt = 0;
                if (hit.hp <= 0) {
                    hit.done = hit.wrecked = true;
                    g.wrecks++;
                    a.explosion(0.75, hp, 0);
                    host.boom(hit.z, hit.x);
                    host.pop("+" + Data.WRECK_CASH, ORANGE);
                    say(hit.name + "'s vehicle explodes! They are out of the race. Plus " + Data.WRECK_CASH + " cash." + taunt(hit, "wreck", 0.8));
                    return;
                }
                hit.stun = 2.0;
                a.rivalHit(hp);
                host.pop("Hit!", YELLOW);
                say("Hit " + hit.name + "! They slow down. " + hit.hp + (hit.hp == 1 ? " more hit" : " more hits") + " to blow them up." + taunt(hit, "hurt", 0.5));
                return;
            }
            a.miss(rnd.nextBoolean() ? 0.6 : -0.6);
            return;
        }
        best.done = true;
        double pan = clamp((best.x - carX) * 1.4, -1, 1);
        if (best.type.equals("target")) {
            g.targets++;
            a.targetHit(pan);
            host.pop("+" + Data.TARGET_CASH, YELLOW);
            say("Hit! " + g.targets + (needTargets() > 0 ? " of " + needTargets() + "." : "."));
        } else {
            g.bombsShot++;
            a.explosion(0.35 + 0.4 * (1 - bestD / Data.SHOT_RANGE), pan, 0.05);
            host.boom(best.z, best.x);
            host.pop("+" + Data.BOMB_CASH, ORANGE);
            say("Bomb destroyed! Plus " + Data.BOMB_CASH + " cash.");
        }
    }

    void fireNitrous() {
        if (!state.equals("driving")) { say("Nitrous works once the race has started."); return; }
        if (!g.inCar || !g.engineOn) { say("Start the engine first."); return; }
        if (g.nitrous > 0) return;
        if (g.bottles <= 0) { a.denied(); say("No nitrous bottles. Grab a nitrous power up, or buy the Nitrous tank upgrade."); return; }
        g.bottles--;
        g.nitros++;
        g.nitrous = Data.NITROUS_SECS;
        a.nitroFire();
        host.pop("NITROUS!", CYAN);
        say("Nitrous!");
    }

    void bombHit(Obj ob) {
        double pan = clamp((ob.x - carX) * 1.4, -1, 1);
        host.boom(ob.z, ob.x);
        if (g.shield) {
            g.shield = false;
            a.shieldUsed(pan);
            a.explosion(0.5, pan, 0);
            host.pop("Shield!", CYAN);
            say("Boom! Your shield blocked the blast!");
            return;
        }
        if (g.armor) {
            g.armor = false;
            a.explosion(0.6, pan, 0);
            a.bump(pan);
            carSpeed *= 0.5;
            host.pop("Armor!", CYAN);
            say("Boom! Your armor took the blast. It will not save you again this race.");
            return;
        }
        g.bombs++;
        a.explosion(0.8, pan, 0);
        crash(true);
    }

    void crash() { crash(false); }

    void crash(boolean bomb) { crash(bomb, null); }

    void crash(boolean bomb, String by) { crash(bomb, by, ""); }

    void crash(boolean bomb, String by, String words) {
        if (g.shield && !bomb) {
            g.shield = false;
            a.shieldUsed(0);
            carX = Math.copySign(0.9, carX);
            carSpeed *= 0.5;
            g.wasOff = false;
            say("Your shield saved you from a crash! Back on the road.");
            return;
        }
        a.crash();
        host.crashFlash();
        g.crashes++;
        carX = 0;
        carSpeed = 0;
        g.wasOff = false;
        g.gear = 0;
        int limit = diff.crashes;
        if (g.crashes >= limit) { endStage(false, "You crashed " + limit + " times."); return; }
        int left = limit - g.crashes;
        say((by != null ? "Boom! " + by + " destroyed your vehicle." : bomb ? "Boom! You hit a bomb." : "Crash! You went into the ditch.") + " Back in the middle of the road. " + left + (left == 1 ? " crash" : " crashes") + " left." + words);
    }

    /** Add this run's coins, hits and distance to the totals. */
    void bank() {
        totalCoins += g.coins;
        powerupsTotal += g.powerups;
        puppiesTotal += g.puppies;
        targetsTotal += g.targets;
        bombsShotTotal += g.bombsShot;
        nitrosTotal += g.nitros;
        topKmh = Math.max(topKmh, (int) g.topKmh);
        distance += Math.min(carZ, stage.len);
    }

    Map<String, Object> resultMap(boolean ok) {
        Map<String, Object> r = new HashMap<>();
        r.put("ok", ok); r.put("stage", stage); r.put("coins", g.coins); r.put("cones", g.cones);
        r.put("crashes", g.crashes); r.put("off_time", g.offTime); r.put("bombs", g.bombs);
        return r;
    }

    void endStage(boolean finished, String reason) {
        state = "result";
        a.silence();
        for (Synth.RivalVoice v : a.rivals) v.gain.target = 0;
        if (trial) { endTrial(finished, reason); return; }
        if (evC >= 0) { endEvent(finished, reason); return; }
        if (level > 0) { endLevel(finished, reason); return; }
        Data.Stage st = stage;
        List<String> problems = new ArrayList<>();
        if (finished) {
            if (g.coins < st.need) problems.add("You needed " + st.need + " coins but got " + g.coins + ".");
            if (g.cones > st.maxCones && conesOpt.equals("on")) problems.add("You hit " + g.cones + " cones, the limit was " + st.maxCones + ".");
            if (g.targets < needTargets()) problems.add("You needed to hit " + st.needTargets + " targets but hit " + g.targets + ".");
        }
        boolean ok = finished && problems.isEmpty();
        resultOk = ok;
        resultTitle = ok ? "Stage complete!" : "Stage not passed";
        int coinCash = g.coins * Data.COIN_CASH, prize = 0, bonus = 0, puppyCash = g.puppies * Data.PUPPY_CASH;
        int hitCash = g.targets * Data.TARGET_CASH + g.bombsShot * Data.BOMB_CASH + g.wrecks * Data.WRECK_CASH;
        boolean first = ok && !passed.contains(stageI);
        if (ok) {
            prize = (int) Math.round(st.prize * (first ? 2 : 1) * diff.cash);
            if (g.offTime == 0 && g.crashes == 0) bonus = Data.CLEAN_BONUS;
            if (first) passed.add(stageI);
            if (stageI < Data.STAGES.length - 1 && stageSetting <= stageI) stageSetting = stageI + 1;
        }
        int placeCash = racePlace(finished);
        int earned = coinCash + prize + bonus + puppyCash + hitCash + placeCash;
        cash += earned;
        bank();
        String news = checkAchievements(resultMap(ok));
        save();
        List<String> parts = new ArrayList<>();
        if (prize > 0) parts.add(prize + " for " + (first ? "passing for the first time" : "passing"));
        if (puppyCash > 0) parts.add(puppyCash + " for puppies");
        if (hitCash > 0) parts.add(hitCash + " for shooting");
        if (placeCash > 0) parts.add(placeCash + " for your place");
        if (coinCash > 0) parts.add(coinCash + " for coins");
        if (bonus > 0) parts.add(bonus + " for clean driving");
        String money = "You earned " + earned + " cash" + (parts.isEmpty() ? "." : ": " + String.join(", ", parts) + ".")
            + " You have " + cash + " cash.";
        String stats = placeText + "Time " + Math.round(g.time) + " seconds. Coins " + g.coins + ". Cones hit " + g.cones
            + ". Crashes " + g.crashes + ".";
        if (st.targets > 0) stats += " Targets hit " + g.targets + ".";
        if (st.bombs > 0) stats += " Bombs shot " + g.bombsShot + ", bombs hit " + g.bombs + ".";
        List<String> msg = new ArrayList<>();
        if (ok) {
            a.finish();
            boolean last = stageI == Data.STAGES.length - 1;
            msg.addAll(Arrays.asList("Stage complete!", stats, money, news,
                last ? "Press Play again, or Menu to visit the shop." : "Press Next stage, Play again, or Menu."));
        } else {
            a.fail();
            msg.add("Stage not passed.");
            msg.add(reason);
            msg.addAll(problems);
            msg.addAll(Arrays.asList(stats, money, news, "Press Play again, or Menu."));
        }
        StringBuilder sb = new StringBuilder();
        for (String m : msg) if (m != null && !m.isEmpty()) sb.append(sb.length() > 0 ? " " : "").append(m);
        say(sb.toString());
        host.stateChanged();
    }

    void endTrial(boolean finished, String reason) {
        double t = g.time;
        double[] mt = medalTimes(stageI);
        int medal = -1, medalCash = 0, bestCash = 0;
        boolean newBest = false;
        if (finished) {
            for (int k = 0; k < 3; k++) if (t <= mt[k]) { medal = k; medalCash = (int) Math.round(Data.MEDAL_CASH[k] * diff.cash); break; }
            String key = trialKey(stageI);
            Object[] rec = trials.get(key);
            newBest = rec == null || t < (Double) rec[0];
            if (rec != null && newBest) bestCash = Data.NEW_BEST_CASH;
            if (newBest) trials.put(key, new Object[]{Math.round(t * 100) / 100.0, medal >= 0 ? Data.MEDAL_IDS[medal] : "none"});
        }
        resultOk = finished;
        int coinCash = g.coins * Data.COIN_CASH, hitCash = g.targets * Data.TARGET_CASH + g.bombsShot * Data.BOMB_CASH + g.wrecks * Data.WRECK_CASH;
        int puppyCash = g.puppies * Data.PUPPY_CASH;
        int earned = coinCash + hitCash + puppyCash + medalCash + bestCash;
        cash += earned;
        bank();
        String news = checkAchievements(resultMap(finished));
        save();
        List<String> parts = new ArrayList<>();
        if (medalCash > 0) parts.add(medalCash + " for the medal");
        if (bestCash > 0) parts.add(bestCash + " for your new best time");
        if (coinCash > 0) parts.add(coinCash + " for coins");
        if (hitCash > 0) parts.add(hitCash + " for shooting");
        if (puppyCash > 0) parts.add(puppyCash + " for puppies");
        String money = "You earned " + earned + " cash" + (parts.isEmpty() ? "." : ": " + String.join(", ", parts) + ".")
            + " You have " + cash + " cash.";
        List<String> msg = new ArrayList<>();
        if (finished) {
            a.finish();
            resultTitle = medal >= 0 ? Data.MEDAL_NAMES[medal] + " medal!" : "Finished";
            msg.add("Time trial finished in " + String.format(java.util.Locale.US, "%.1f", t) + " seconds.");
            msg.add((medal >= 0 ? Data.MEDAL_NAMES[medal] + " medal!" : "No medal this time. Bronze needs " + Math.round(mt[2]) + " seconds.")
                + (newBest ? " New best time!" : ""));
            msg.addAll(Arrays.asList(money, news, "Press Play again, or Menu."));
        } else {
            a.fail();
            resultTitle = "Not finished";
            msg.addAll(Arrays.asList("Time trial not finished.", reason, money, news, "Press Play again, or Menu."));
        }
        StringBuilder sb = new StringBuilder();
        for (String m : msg) if (m != null && !m.isEmpty()) sb.append(sb.length() > 0 ? " " : "").append(m);
        say(sb.toString());
        host.stateChanged();
    }

    // ------------------------------------------------------------ the shooting range
    void setupRange() {
        previewT = -1;
        trial = false;
        a.silence();
        diff = difficultyDef();
        rng = new Range();
        state = "range";
        say("Shooting range. You have " + Data.RANGE_SECS + " seconds. Tilt the phone to turn your aim. Targets hum "
            + "from where they stand, and the hum goes higher when you are lined up. Press Fire to shoot. Do not shoot "
            + "the ticking bombs, they take away 2 points. Press Fire to begin.");
        host.stateChanged();
    }

    double rangeTol() { return 0.07 + 0.2 * diff.width; }

    boolean rangeLocked() {
        for (Obj t : rng.targets) if (!t.resolved && Math.abs(t.x - rng.aim) < rangeTol()) return true;
        return false;
    }

    void updateRange(double dt) {
        Range r = rng;
        if (!r.started || r.done) return;
        r.time += dt;
        r.aim = clamp(r.aim + clamp(steerIn, -1, 1) * dt * 1.1, -1, 1);
        if (!r.s10 && Data.RANGE_SECS - r.time < 10) { r.s10 = true; say("10 seconds left!"); }
        if (r.time >= Data.RANGE_SECS) { endRange(); return; }
        boolean target = false, bomb = false;
        for (int i = r.targets.size() - 1; i >= 0; i--) {
            Obj t = r.targets.get(i);
            t.wait -= dt;
            t.x += t.z * dt;
            if (Math.abs(t.x) > 0.95) { t.z = -t.z; t.x = clamp(t.x, -0.95, 0.95); }
            double pan = clamp((t.x - r.aim) * 1.6, -1, 1);
            if (t.wait <= 0) {
                if (!t.resolved) a.sweep(600, 300, 0.15, 0.06, pan, 0);
                r.targets.remove(i);
                continue;
            }
            if (now > t.next) {
                if (t.resolved) { t.tock = !t.tock; a.bombTick(0.3, pan, t.tock); t.next = now + 0.22; }
                else { a.targetAhead(0.35, pan, Math.abs(t.x - r.aim) < rangeTol() && aimHelp.equals("on")); t.next = now + 0.3; }
            }
            if (t.resolved) bomb = true; else target = true;
        }
        if (!target && r.time >= r.nextSpawn) {
            int sc = r.score;
            double x;
            do { x = rnd.nextDouble() * 1.8 - 0.9; } while (Math.abs(x - r.aim) < 0.35);
            Obj t = new Obj();
            t.x = x;
            t.z = sc >= 12 ? (rnd.nextBoolean() ? 1 : -1) * (0.12 + rnd.nextDouble() * 0.18) : 0;
            t.wait = Math.max(1.8, 4.0 - 0.09 * sc);
            r.targets.add(t);
            if (sc >= 6 && rnd.nextDouble() < 0.35 && !bomb) {
                Obj b = new Obj();
                b.x = clamp(x + (rnd.nextBoolean() ? 1 : -1) * (0.3 + rnd.nextDouble() * 0.3), -0.9, 0.9);
                b.wait = 3.0;
                b.resolved = true;
                b.next = now + 0.1;
                r.targets.add(b);
            }
            r.nextSpawn = r.time + 0.4 + rnd.nextDouble() * 0.6;
        }
    }

    void rangeFire() {
        Range r = rng;
        if (r.done) { setupRange(); return; }
        if (!r.started) { r.started = true; a.count(true); say("Go!"); return; }
        if (now < r.nextShot) return;
        r.nextShot = now + 0.25;
        r.shots++;
        a.shoot();
        Obj hit = null;
        for (Obj t : r.targets)
            if (Math.abs(t.x - r.aim) < rangeTol() && (hit == null || (hit.resolved && !t.resolved))) hit = t;
        if (hit == null) { a.miss(rnd.nextBoolean() ? 0.6 : -0.6); return; }
        r.targets.remove(hit);
        if (hit.resolved) {
            r.bombs++;
            r.score = Math.max(0, r.score - 2);
            a.explosion(0.6, 0, 0);
            host.pop("-2", ORANGE);
            say("Bomb! Minus 2. Score " + r.score + ".");
        } else {
            r.hits++;
            r.score++;
            a.targetHit(0);
            host.pop("+1", YELLOW);
            say(Integer.toString(r.score));
            r.nextSpawn = r.time + 0.3 + rnd.nextDouble() * 0.5;
        }
    }

    void endRange() {
        Range r = rng;
        r.done = true;
        r.targets.clear();
        int earned = (int) Math.round(r.score * Data.RANGE_HIT_CASH * diff.cash);
        cash += earned;
        boolean best = r.score > rangeBest;
        if (best) rangeBest = r.score;
        String news = checkAchievements(null);
        save();
        a.finish();
        StringBuilder sb = new StringBuilder("Time is up! Your score is " + r.score + ".");
        if (r.shots > 0) sb.append(" You hit ").append(r.hits).append(" of ").append(r.shots).append(" shots.");
        if (r.bombs > 0) sb.append(" You shot ").append(r.bombs).append(r.bombs == 1 ? " bomb." : " bombs.");
        sb.append(best ? " New best score!" : " Your best is " + rangeBest + ".");
        sb.append(" You earned ").append(earned).append(" cash. You have ").append(cash).append(" cash.");
        if (!news.isEmpty()) sb.append(' ').append(news);
        sb.append(" Press Play again, or Menu.");
        say(sb.toString());
        host.stateChanged();
    }

    String rangeStatus() {
        return "Score " + rng.score + ". " + Math.max(0, (int) Math.ceil(Data.RANGE_SECS - rng.time)) + " seconds left. Your best is " + rangeBest + ".";
    }

    String status() {
        Data.Stage st = stage;
        StringBuilder s = new StringBuilder();
        if (!rivals.isEmpty()) {
            int out = 0;
            for (Rival r : rivals) if (r.wrecked) out++;
            s.append("You are ").append(ordinal(g.pos)).append(" of ").append(rivals.size() + 1 - out).append(".");
            if (fight) s.append(" Health ").append(g.hp).append(" of ").append(Data.RIVAL_HP).append(".");
            Rival ahead = null, behind = null;
            for (Rival r : rivals) {
                if (r.done) continue;
                if (r.z > carZ && (ahead == null || r.z < ahead.z)) ahead = r;
                if (r.z <= carZ && (behind == null || r.z > behind.z)) behind = r;
            }
            if (ahead != null) s.append(" ").append(ahead.name).append(" is ").append(Math.round(ahead.z - carZ)).append(" meters ahead.");
            if (behind != null) s.append(" ").append(behind.name).append(" is ").append(Math.round(carZ - behind.z)).append(" meters behind.");
            s.append(" ");
        }
        s.append("Speed " + Math.round(carSpeed * 3.6) + ". "
            + Math.max(0, Math.round(st.len - carZ)) + " meters to go. You are " + where() + ".");
        if (st.coins > 0) s.append(" Coins ").append(g.coins).append(st.need > 0 ? " of " + st.need + " needed." : ".");
        if (st.cones > 0 && conesOpt.equals("on")) s.append(" Cones hit ").append(g.cones).append(" of ").append(st.maxCones).append(" allowed.");
        if (g.puppies > 0) s.append(" Puppies safe ").append(g.puppies).append(".");
        if (st.targets > 0) s.append(" Targets hit ").append(g.targets).append(needTargets() > 0 ? " of " + needTargets() + " needed." : ".");
        if (st.bombs > 0) s.append(" Bombs hit ").append(g.bombs).append(".");
        if (trial) s.append(" Time ").append(String.format(java.util.Locale.US, "%.1f", g.time)).append(" seconds.");
        if (g.bottles > 0) s.append(" Nitrous bottles ").append(g.bottles).append(".");
        if (timeLimit > 0) s.append(" ").append(Math.max(0, Math.round(timeLimit - g.time))).append(" seconds left.");
        if (!g.inCar) s.append(" You are outside your vehicle. Press Get in.");
        else if (!g.engineOn) s.append(" The engine is off. Press Engine to start it.");
        List<String> on = new ArrayList<>();
        if (g.magnet > 0) on.add("Magnet");
        if (g.turbo > 0) on.add("Turbo");
        if (g.autopilot > 0) on.add("Autopilot");
        if (g.nitrous > 0) on.add("Nitrous");
        if (g.shield) on.add("Shield");
        if (!on.isEmpty()) s.append(" Power ups on: ").append(String.join(", ", on)).append(".");
        return s.toString();
    }

    void pause(boolean on) {
        if (on && state.equals("driving")) {
            state = "paused";
            a.silence();
            say("Paused. Press Pause again to keep driving.");
            host.stateChanged();
        } else if (!on && state.equals("paused")) {
            state = "driving";
            say("Go!");
            host.stateChanged();
        }
    }

    void toMenu() {
        a.silence();
        for (Synth.RivalVoice v : a.rivals) v.gain.target = 0;
        trial = false;
        evC = evE = -1;
        level = 0;
        state = "menu";
        brakeHeld = goHeld = false;
        host.stateChanged();
    }
}
