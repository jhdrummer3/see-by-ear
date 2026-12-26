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
    String difficulty, edge, guide, speed, speech, tilt, orientation;
    double engineVol, volume, rate;

    // progress
    int cash, totalCoins, powerupsTotal, puppiesTotal;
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
    boolean resultOk;
    double topStat, accelStat, steerStat, gripStat, toughStat;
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
        boolean done, resolved;
    }

    static final class Run {
        double time, offTime, nextGuide, shiftUntil, magnet, turbo, autopilot, crankUntil, engLevel, flare;
        int coins, cones, crashes, gear, powerups, puppies, scares;
        boolean wasOff, half, near, s30, s10, shield, inCar, engineOn;
    }

    Game(Synth synth, Host host, SharedPreferences prefs) {
        this.a = synth;
        this.host = host;
        this.prefs = prefs;
        load();
        a.master = (float) volume;
        a.engine.configure(vehicle());
    }

    // ------------------------------------------------------------ saving
    void load() {
        SharedPreferences p = prefs;
        stageSetting = clampI(p.getInt("stage", 0), 0, Data.STAGES.length - 1);
        difficulty = p.getString("difficulty", "easy");
        edge = p.getString("edge", "rumble");
        guide = p.getString("guide", "soft");
        speed = p.getString("speed", "auto");
        speech = p.getString("speech", "auto");
        tilt = p.getString("tilt", "normal");
        orientation = p.getString("orientation", "landscape");
        engineVol = Double.parseDouble(p.getString("engine_vol", "1.0"));
        volume = Double.parseDouble(p.getString("volume", "0.7"));
        rate = Double.parseDouble(p.getString("rate", "1.0"));
        cash = Math.max(0, p.getInt("cash", 0));
        totalCoins = p.getInt("total_coins", 0);
        powerupsTotal = p.getInt("powerups", 0);
        puppiesTotal = p.getInt("puppies", 0);
        owned.clear();
        for (String s : p.getString("owned", "hatch").split(",")) if (!s.isEmpty() && !owned.contains(s)) owned.add(s);
        if (!owned.contains("hatch")) owned.add(0, "hatch");
        vehicleId = p.getString("vehicle", "hatch");
        if (!owned.contains(vehicleId)) vehicleId = "hatch";
        upgrades.clear();
        for (String part : p.getString("upgrades", "").split(";")) {
            String[] kv = part.split(":");
            if (kv.length != 2) continue;
            String[] lv = kv[1].split(",");
            int[] levels = new int[4];
            for (int i = 0; i < 4 && i < lv.length; i++) levels[i] = clampI(parseInt(lv[i]), 0, Data.MAX_LEVEL);
            upgrades.put(kv[0], levels);
        }
        achievements.clear();
        for (String s : p.getString("achievements", "").split(",")) if (!s.isEmpty()) achievements.add(s);
        passed.clear();
        for (String s : p.getString("passed", "").split(",")) if (!s.isEmpty()) passed.add(parseInt(s));
    }

    void save() {
        StringBuilder up = new StringBuilder();
        for (Map.Entry<String, int[]> e : upgrades.entrySet()) {
            int[] l = e.getValue();
            up.append(e.getKey()).append(':').append(l[0]).append(',').append(l[1]).append(',').append(l[2]).append(',').append(l[3]).append(';');
        }
        StringBuilder ps = new StringBuilder();
        for (int i : passed) ps.append(i).append(',');
        prefs.edit()
            .putInt("stage", stageSetting).putString("difficulty", difficulty).putString("edge", edge)
            .putString("guide", guide).putString("speed", speed).putString("speech", speech).putString("tilt", tilt).putString("orientation", orientation)
            .putString("engine_vol", Double.toString(engineVol)).putString("volume", Double.toString(volume))
            .putString("rate", Double.toString(rate))
            .putInt("cash", cash).putInt("total_coins", totalCoins).putInt("powerups", powerupsTotal)
            .putInt("puppies", puppiesTotal).putString("owned", String.join(",", owned)).putString("vehicle", vehicleId)
            .putString("upgrades", up.toString()).putString("achievements", String.join(",", achievements))
            .putString("passed", ps.toString())
            .apply();
    }

    static int parseInt(String s) { try { return Integer.parseInt(s.trim()); } catch (Exception e) { return 0; } }
    static int clampI(int v, int a, int b) { return Math.max(a, Math.min(b, v)); }
    static double clamp(double v, double a, double b) { return Math.max(a, Math.min(b, v)); }

    // ------------------------------------------------------------ helpers
    void say(String text) { lastSaid = text; host.say(text); }

    Data.Vehicle vehicle() { return Data.vehicle(vehicleId); }

    int[] levels(String vid) {
        int[] l = upgrades.get(vid);
        return l == null ? new int[4] : l;
    }

    Data.Difficulty difficultyDef() {
        for (Data.Difficulty d : Data.DIFFICULTY) if (d.id.equals(difficulty)) return d;
        return Data.DIFFICULTY[0];
    }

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
        a.engine.configure(v);
        a.cash();
        String news = checkAchievements(null);
        save();
        return ("You bought the " + v.name + "! You are now driving it. You have " + cash + " cash left. " + news).trim();
    }

    String buyUpgrade(int idx) {
        int[] l = upgrades.get(vehicleId);
        if (l == null) { l = new int[4]; upgrades.put(vehicleId, l); }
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

    String chooseVehicle(String vid) {
        vehicleId = vid;
        save();
        a.engine.configure(vehicle());
        a.click();
        return "You are now driving the " + vehicle().name + ".";
    }

    /** Returns words to say about new achievements, or an empty string. */
    String checkAchievements(Map<String, Object> r) {
        boolean fin = r != null && Boolean.TRUE.equals(r.get("ok"));
        Data.Stage st = r == null ? null : (Data.Stage) r.get("stage");
        Map<String, Boolean> t = new HashMap<>();
        t.put("first_finish", fin);
        t.put("clean", fin && ((Double) r.get("off_time")) == 0 && ((Integer) r.get("crashes")) == 0);
        t.put("coin_sweep", fin && st.coins > 0 && ((Integer) r.get("coins")) == st.coins);
        t.put("cone_dodger", fin && st.cones > 0 && ((Integer) r.get("cones")) == 0);
        t.put("piggy_bank", totalCoins >= 100);
        t.put("power_up", powerupsTotal >= 1);
        t.put("power_player", powerupsTotal >= 20);
        t.put("new_wheels", owned.size() >= 2);
        boolean tuned = false, full = false;
        for (int[] l : upgrades.values()) {
            if (l[0] + l[1] + l[2] + l[3] > 0) tuned = true;
            if (l[0] >= 3 && l[1] >= 3 && l[2] >= 3 && l[3] >= 3) full = true;
        }
        t.put("tuned_up", tuned);
        t.put("fully_loaded", full);
        t.put("collector", owned.size() >= Data.VEHICLES.length);
        t.put("night_owl", passed.contains(Data.STAGES.length - 1));
        boolean champ = true;
        for (int i = 0; i < Data.STAGES.length; i++) if (!passed.contains(i)) champ = false;
        t.put("champion", champ);
        t.put("big_saver", cash >= 1000);
        t.put("puppy_protector", puppiesTotal >= 10);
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
        if (fresh.isEmpty()) return "";
        a.achievement(0.9);
        return (fresh.size() == 1 ? "Achievement" : "Achievements") + " unlocked: " + String.join(", ", fresh)
            + "! Plus " + (Data.ACHIEVEMENT_CASH * fresh.size()) + " cash.";
    }

    // ------------------------------------------------------------ menu previews
    void previewEngine(Data.Vehicle v) {
        a.engine.configure(v);
        previewVehicle = v;
        previewT = 0;
    }

    void runPreview(double dt) {
        if (previewT < 0 || previewVehicle == null) return;
        previewT += dt;
        double t = previewT;
        if (t >= 2.6) {
            a.silence();
            a.engine.configure(vehicle());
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
    void setupStage(int i) {
        previewT = -1;
        a.silence();
        stageI = i;
        stage = Data.STAGES[i];
        diff = difficultyDef();
        Data.Vehicle v = vehicle();
        int[] lv = levels(vehicleId);
        topStat = v.top * (1 + 0.06 * lv[0]);
        accelStat = v.accel * (1 + 0.2 * lv[0]);
        steerStat = v.steer * (1 + 0.1 * lv[1]);
        gripStat = v.grip * (1 + 0.12 * lv[2]);
        toughStat = v.tough * (1 + 0.25 * lv[3]);
        a.engine.configure(v);
        carX = 0; carZ = 0; carSpeed = 0;
        buildRoad();
        buildObjects();
        timeLimit = stage.time > 0 ? stage.time * diff.time : 0;
        g = new Run();
        state = "ready";
        String limit = timeLimit > 0 ? " You have " + Math.round(timeLimit) + " seconds." : "";
        say("Stage " + (i + 1) + ", " + stage.name + ". " + stage.goal + limit + " You are standing next to your "
            + v.name + ". Press Get in.");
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
        for (int i = 0; i < stage.cones; i++) types.add("cone");
        for (int i = 0; i < diff.powerups; i++) types.add("power");
        for (int i = 0; i < Data.PUPPIES[stageI]; i++) types.add("puppy");
        Collections.shuffle(types, rnd);
        double spacing = (stage.len - 220.0) / Math.max(1, types.size());
        double[] lanes = {-0.4, 0, 0.4};
        for (int i = 0; i < types.size(); i++) {
            Obj o = new Obj();
            o.type = types.get(i);
            o.z = 160 + i * spacing + rnd.nextDouble() * spacing * 0.4;
            o.x = lanes[rnd.nextInt(3)];
            o.kind = Data.POWER_IDS[rnd.nextInt(Data.POWER_IDS.length)];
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
            if (isBike()) { a.kickstand(0); a.seat(0.3); }
            else { a.seatbelt(0, false); a.doorOpen(0.3); a.doorClose(1.0); }
            say("You got " + (isBike() ? "off" : "out of") + " the " + v.name + "."
                + (g.engineOn ? " The engine is still running." : "") + " Press Get in to get back " + (isBike() ? "on." : "in."));
        } else {
            g.inCar = true;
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
        a.engine.gain.target = 0.4 * engineVol * (g.engLevel > 0.01 ? g.engLevel : 0);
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
                if (cdT > 3.0) { a.count(true); state = "driving"; host.stateChanged(); }
                break;
            case "driving": update(dt); break;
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
        if (gear > g.gear) { a.shift(); g.shiftUntil = now + 0.18; }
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
        a.offroad.gain.target = off ? 0.9 * Math.max(moving, 0.3) : 0;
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
        double limit = top * (g.turbo > 0 ? 1.35 : 1.0);

        // speed and throttle
        double accel = 5 * accelStat * (g.turbo > 0 ? 2 : 1), throttle;
        boolean canGo = g.inCar && g.engineOn;
        boolean auto = speed.equals("auto");
        if (!canGo || (auto && brakeHeld)) {
            boolean br = brakeHeld && g.inCar;
            carSpeed = Math.max(0, carSpeed - (br ? 12 : 1.5) * dt);
            throttle = 0;
        } else if (auto) {
            throttle = carSpeed < limit - 0.3 ? 1.0 : 0.35;
            carSpeed = carSpeed < limit ? Math.min(limit, carSpeed + accel * dt) : Math.max(limit, carSpeed - 3 * dt);
        } else {
            if (goHeld) { carSpeed += accel * 1.2 * dt; throttle = 1; }
            else if (brakeHeld) { carSpeed -= 12 * dt; throttle = 0; }
            else { carSpeed -= dt; throttle = 0.15; }
            carSpeed = clamp(carSpeed, 0, Math.max(limit, Math.min(carSpeed, top * 1.35)));
            if (carSpeed > limit) carSpeed = Math.max(limit, carSpeed - 3 * dt);
        }
        double ax = Math.abs(carX);
        boolean off = ax > 1;
        if (off) {
            double cap = top * Math.min(0.8, 0.35 * gripStat * Math.sqrt(toughStat));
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
            if (dist < 0) {
                ob.done = true;
                double reach = ob.type.equals("coin") && g.magnet > 0 ? 1.2 : width;
                if (Math.abs(carX - ob.x) < reach) touch(ob);
                continue;
            }
            if (dist < 90 && now > ob.next) {
                double vol = Math.pow(1 - dist / 90, 1.5), opan = clamp((ob.x - carX) * 1.4, -1, 1);
                if (ob.type.equals("coin")) a.coinAhead(0.05 + vol * 0.35, opan);
                else if (ob.type.equals("cone")) a.coneAhead(0.05 + vol * 0.35, opan);
                else a.powerAhead(0.04 + vol * 0.25, opan);
                ob.next = now + 0.22 + 0.5 * dist / 90;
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
                if (ob.kind.equals("shield")) g.shield = true;
                else if (ob.kind.equals("magnet")) g.magnet = Data.POWER_SECS[k];
                else if (ob.kind.equals("turbo")) g.turbo = Data.POWER_SECS[k];
                else g.autopilot = Data.POWER_SECS[k];
                a.powerGet(ob.kind);
                host.pop(Data.POWER_NAMES[k] + "!", CYAN);
                say(Data.POWER_NAMES[k] + "! " + Data.POWER_DESC[k]);
            }
        }
    }

    void crash() {
        if (g.shield) {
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
        say("Crash! You went into the ditch. Back in the middle of the road. " + left + (left == 1 ? " crash" : " crashes") + " left.");
    }

    void endStage(boolean finished, String reason) {
        state = "result";
        a.silence();
        Data.Stage st = stage;
        List<String> problems = new ArrayList<>();
        if (finished) {
            if (g.coins < st.need) problems.add("You needed " + st.need + " coins but got " + g.coins + ".");
            if (g.cones > st.maxCones) problems.add("You hit " + g.cones + " cones, the limit was " + st.maxCones + ".");
        }
        boolean ok = finished && problems.isEmpty();
        resultOk = ok;
        int coinCash = g.coins * Data.COIN_CASH, prize = 0, bonus = 0, puppyCash = g.puppies * Data.PUPPY_CASH;
        boolean first = ok && !passed.contains(stageI);
        if (ok) {
            prize = (int) Math.round(st.prize * (first ? 2 : 1) * diff.cash);
            if (g.offTime == 0 && g.crashes == 0) bonus = Data.CLEAN_BONUS;
            if (first) passed.add(stageI);
            if (stageI < Data.STAGES.length - 1 && stageSetting <= stageI) stageSetting = stageI + 1;
        }
        int earned = coinCash + prize + bonus + puppyCash;
        cash += earned;
        totalCoins += g.coins;
        powerupsTotal += g.powerups;
        puppiesTotal += g.puppies;
        Map<String, Object> r = new HashMap<>();
        r.put("ok", ok); r.put("stage", st); r.put("coins", g.coins); r.put("cones", g.cones);
        r.put("crashes", g.crashes); r.put("off_time", g.offTime);
        String news = checkAchievements(r);
        save();
        List<String> parts = new ArrayList<>();
        if (prize > 0) parts.add(prize + " for " + (first ? "passing for the first time" : "passing"));
        if (puppyCash > 0) parts.add(puppyCash + " for puppies");
        if (coinCash > 0) parts.add(coinCash + " for coins");
        if (bonus > 0) parts.add(bonus + " for clean driving");
        String money = "You earned " + earned + " cash" + (parts.isEmpty() ? "." : ": " + String.join(", ", parts) + ".")
            + " You have " + cash + " cash.";
        String stats = "Time " + Math.round(g.time) + " seconds. Coins " + g.coins + ". Cones hit " + g.cones
            + ". Crashes " + g.crashes + ".";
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

    String status() {
        Data.Stage st = stage;
        StringBuilder s = new StringBuilder("Speed " + Math.round(carSpeed * 3.6) + ". "
            + Math.max(0, Math.round(st.len - carZ)) + " meters to go. You are " + where() + ".");
        if (st.coins > 0) s.append(" Coins ").append(g.coins).append(st.need > 0 ? " of " + st.need + " needed." : ".");
        if (st.cones > 0) s.append(" Cones hit ").append(g.cones).append(" of ").append(st.maxCones).append(" allowed.");
        if (g.puppies > 0) s.append(" Puppies safe ").append(g.puppies).append(".");
        if (timeLimit > 0) s.append(" ").append(Math.max(0, Math.round(timeLimit - g.time))).append(" seconds left.");
        if (!g.inCar) s.append(" You are outside your vehicle. Press Get in.");
        else if (!g.engineOn) s.append(" The engine is off. Press Engine to start it.");
        List<String> on = new ArrayList<>();
        if (g.magnet > 0) on.add("Magnet");
        if (g.turbo > 0) on.add("Turbo");
        if (g.autopilot > 0) on.add("Autopilot");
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
        state = "menu";
        brakeHeld = goHeld = false;
        host.stateChanged();
    }
}
