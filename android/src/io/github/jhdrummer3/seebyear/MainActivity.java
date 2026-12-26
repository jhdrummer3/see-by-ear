package io.github.jhdrummer3.seebyear;

import android.app.Activity;
import android.content.Context;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.EditText;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

public final class MainActivity extends Activity implements Game.Host, SensorEventListener {
    Synth synth;
    Game game;
    GameView view;
    FrameLayout root;
    ScrollView menuScroll;
    LinearLayout menuBox;
    LinearLayout controls;
    TextToSpeech tts;
    boolean ttsReady;
    AccessibilityManager am;
    SensorManager sensors;
    double tiltSteer, keySteer, touchSteer;
    LinearLayout pad;
    Joystick joystick;
    double padSteer;
    boolean padGas, padBrake;
    float downX, downY;
    long downAt;
    boolean multi;
    boolean keyLeft, keyRight;
    String menuName = "main";
    final List<String> menuStack = new ArrayList<>();
    String armed = "";
    double armedUntil;
    long backAt;
    double tiltTestUntil;
    String lastTiltWord = "";

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        am = (AccessibilityManager) getSystemService(Context.ACCESSIBILITY_SERVICE);
        sensors = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        synth = new Synth();
        game = new Game(synth, this, getSharedPreferences("see-by-ear", MODE_PRIVATE));
        applyOrientation();
        view = new GameView(this, game);
        root = new FrameLayout(this);
        root.addView(view, new FrameLayout.LayoutParams(-1, -1));
        view.setOnTouchListener((v, e) -> {
            if (talkBack()) return false;
            gesture(e, game.steer.equals("tilt") ? 0 : (e.getX() < v.getWidth() / 2f ? -1 : 1));
            return true;
        });

        // Touch screen steering: the left half of the screen steers left, the right half right.
        pad = new LinearLayout(this);
        pad.setOrientation(LinearLayout.HORIZONTAL);
        pad.addView(padButton("Steer left", -1), new LinearLayout.LayoutParams(0, -1, 1));
        pad.addView(padButton("Steer right", 1), new LinearLayout.LayoutParams(0, -1, 1));
        FrameLayout.LayoutParams plp = new FrameLayout.LayoutParams(-1, -1);
        plp.topMargin = dp(70);
        plp.bottomMargin = dp(72);
        root.addView(pad, plp);
        pad.setVisibility(View.GONE);
        joystick = new Joystick(this, new Joystick.Listener() {
            @Override public void stick(double x, double y, boolean held) {
                touchSteer = x;
                game.brakeHeld = held && y > 0.5;
                if (game.speed.equals("manual")) game.goHeld = held && y < -0.5;
                updateSteer();
            }
            @Override public void tap() { action(); }
        });
        root.addView(joystick, new FrameLayout.LayoutParams(plp));
        joystick.setVisibility(View.GONE);

        menuScroll = new ScrollView(this);
        menuBox = new LinearLayout(this);
        menuBox.setOrientation(LinearLayout.VERTICAL);
        menuBox.setPadding(dp(16), dp(10), dp(16), dp(10));
        menuBox.setBackgroundColor(0xCC000000);
        menuScroll.addView(menuBox, new FrameLayout.LayoutParams(-1, -2));
        root.addView(menuScroll, new FrameLayout.LayoutParams(dp(520), -1, Gravity.CENTER_HORIZONTAL));
        layoutForScreen();

        HorizontalScrollView hs = new HorizontalScrollView(this);
        controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        controls.setBackgroundColor(0xAA000000);
        hs.addView(controls);
        root.addView(hs, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
        setContentView(root);

        tts = new TextToSpeech(this, status -> {
            ttsReady = status == TextToSpeech.SUCCESS;
            if (ttsReady) { tts.setLanguage(Locale.getDefault()); tts.setSpeechRate((float) game.rate); pickBestVoice(); }
            say("See by Ear. A driving game you play with your ears. You have " + game.cash + " cash."
                + (menuName.equals("launch") ? " Are you playing on a phone or a computer?" : ""));
        });
        showMenu(game.askDevice.equals("on") ? "launch" : "main");
    }

    void applyOrientation() {
        switch (game.orientation) {
            case "portrait": setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT); break;
            case "auto": setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_FULL_SENSOR); break;
            default: setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        }
    }

    /** Sideways: the menu is a panel in the middle. Upright: it sits under the road picture. */
    void layoutForScreen() {
        if (menuScroll == null) return;
        boolean tall = getResources().getConfiguration().orientation == Configuration.ORIENTATION_PORTRAIT;
        FrameLayout.LayoutParams lp;
        if (tall) {
            int w = getResources().getDisplayMetrics().widthPixels, h = getResources().getDisplayMetrics().heightPixels;
            int top = Math.min((int) (w * 1000f / 960f), h / 2);
            lp = new FrameLayout.LayoutParams(-1, -1);
            lp.topMargin = top;
        } else {
            lp = new FrameLayout.LayoutParams(dp(520), -1, Gravity.CENTER_HORIZONTAL);
        }
        menuScroll.setLayoutParams(lp);
    }

    @Override public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        layoutForScreen();
        hideBars();
    }

    int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()); }

    boolean talkBack() {
        switch (game.speech) {
            case "voice": return false;
            case "talkback": return true;
            default: return am != null && am.isEnabled() && am.isTouchExplorationEnabled();
        }
    }

    // ------------------------------------------------------------ Game.Host
    /** The most natural voice on the phone for its language: highest quality, and one that works offline. */
    void pickBestVoice() {
        try {
            android.speech.tts.Voice best = null;
            String lang = Locale.getDefault().getLanguage(), country = Locale.getDefault().getCountry();
            for (android.speech.tts.Voice v : tts.getVoices()) {
                if (!v.getLocale().getLanguage().equals(lang) || v.isNetworkConnectionRequired()) continue;
                if (v.getFeatures() != null && v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)) continue;
                int score = v.getQuality() * 10 + (v.getLocale().getCountry().equals(country) ? 5 : 0) - v.getLatency();
                int bestScore = best == null ? Integer.MIN_VALUE
                    : best.getQuality() * 10 + (best.getLocale().getCountry().equals(country) ? 5 : 0) - best.getLatency();
                if (score > bestScore) best = v;
            }
            if (best != null) tts.setVoice(best);
        } catch (RuntimeException ignored) { }
    }

    @Override public void say(String text) {
        game.lastSaid = text;
        if (talkBack()) {
            root.announceForAccessibility(text);
        } else if (ttsReady) {
            tts.setSpeechRate((float) game.rate);
            // A rival's taunt is spoken after the game's words, at that rival's own pitch, from their side.
            for (String name : Data.RIVAL_NAMES) {
                String marker = name + " says: ";
                int i = text.indexOf(marker);
                if (i < 0 || (i > 0 && text.charAt(i - 1) != ' ')) continue;
                tts.setPitch(1f);
                tts.speak((text.substring(0, i).trim() + " " + name + ":").trim(), TextToSpeech.QUEUE_FLUSH, null, "see-by-ear");
                int h = 0;
                for (char ch : name.toCharArray()) h = h * 31 + ch;
                tts.setPitch(0.75f + (Math.abs(h) % 60) / 100f);
                Bundle p = new Bundle();
                Double pan = game.tauntPan.get(name);
                p.putFloat(TextToSpeech.Engine.KEY_PARAM_PAN, (float) (pan == null ? 0 : pan * 0.7));
                tts.speak(text.substring(i + marker.length()), TextToSpeech.QUEUE_ADD, p, "see-by-ear-rival");
                tts.setPitch(1f);
                return;
            }
            tts.setPitch(1f);
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "see-by-ear");
        }
    }

    void stopSpeech() {
        if (ttsReady) tts.stop();
        if (am != null && am.isEnabled()) am.interrupt();
    }

    @Override public void pop(String text, int color) { view.pop(text, color); }
    @Override public void crashFlash() { view.crashFlash(); }
    @Override public void boom(double z, double x) { view.boom(z, x); }
    @Override public SharedPreferences profilePrefs(int slot) {
        return getSharedPreferences(slot == 1 ? "see-by-ear" : "see-by-ear-p" + slot, MODE_PRIVATE);
    }
    int menuArg;      // which chapter or profile slot a menu is about
    boolean resetArmed;
    long resetUntil;
    int deleteArmed;
    @Override public void stateChanged() { runOnUiThread(this::refreshControls); }

    // ------------------------------------------------------------ lifecycle
    @Override protected void onResume() {
        super.onResume();
        hideBars();
        synth.start();
        view.startLoop();
        Sensor s = sensors.getDefaultSensor(Sensor.TYPE_GRAVITY);
        if (s == null) s = sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (s != null) sensors.registerListener(this, s, SensorManager.SENSOR_DELAY_GAME);
    }

    @Override protected void onPause() {
        game.pause(true);
        sensors.unregisterListener(this);
        view.stopLoop();
        synth.stop();
        if (ttsReady) tts.stop();
        super.onPause();
    }

    @Override protected void onDestroy() {
        if (tts != null) tts.shutdown();
        super.onDestroy();
    }

    @SuppressWarnings("deprecation")
    void hideBars() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
    }

    // ------------------------------------------------------------ steering
    @SuppressWarnings("deprecation")
    @Override public void onSensorChanged(SensorEvent e) {
        float ax = e.values[0], ay = e.values[1], sx;
        switch (getWindowManager().getDefaultDisplay().getRotation()) {
            case Surface.ROTATION_90: sx = -ay; break;
            case Surface.ROTATION_180: sx = -ax; break;
            case Surface.ROTATION_270: sx = ay; break;
            default: sx = ax;
        }
        // Tilting the right side down points "up" toward the left of the screen.
        double raw = -sx / 4.2;
        if (game.tilt.equals("reversed")) raw = -raw;
        if (Math.abs(raw) < 0.08) raw = 0;
        tiltSteer += (Game.clamp(raw, -1, 1) - tiltSteer) * 0.3;
        updateSteer();
        if (game.now < tiltTestUntil) {
            String word = tiltSteer < -0.3 ? "Left" : (tiltSteer > 0.3 ? "Right" : "Straight");
            if (!word.equals(lastTiltWord)) { lastTiltWord = word; say(word); }
        }
    }

    @Override public void onAccuracyChanged(Sensor s, int a) { }

    void updateSteer() {
        double tilt = game.steer.startsWith("tilt") && game.isPhone() ? tiltSteer : 0;
        double s = keySteer != 0 ? keySteer : (padSteer != 0 ? padSteer : (touchSteer != 0 ? touchSteer : tilt));
        game.steerIn = s;
    }

    /**
     * Touches when TalkBack is off: hold a side to steer that way, swipe up for the next
     * step (get in, start the engine, start the race, then nitrous), tap with two fingers to shoot.
     */
    void gesture(MotionEvent e, int side) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                downX = e.getX(); downY = e.getY(); downAt = e.getEventTime(); multi = false;
                touchSteer = side; break;
            case MotionEvent.ACTION_POINTER_DOWN:
                if (!multi) { multi = true; touchSteer = 0; shoot(); }
                break;
            case MotionEvent.ACTION_MOVE:
                if (!multi && downY - e.getY() < dp(40)) touchSteer = side;
                else touchSteer = 0;
                break;
            case MotionEvent.ACTION_UP: case MotionEvent.ACTION_CANCEL:
                touchSteer = 0;
                if (!multi && e.getActionMasked() == MotionEvent.ACTION_UP && downY - e.getY() > dp(80)
                    && Math.abs(e.getX() - downX) < dp(80) && e.getEventTime() - downAt < 600) { game.nextStep(); refreshControls(); }
                break;
            default: break;
        }
        updateSteer();
    }

    /** The one action button: start the race, shoot, fire in the range, or go on after a result. */
    void action() {
        Game g = game;
        switch (g.state) {
            case "ready": if (!g.g.inCar) g.toggleInOut(); else if (g.g.engineOn) g.startRace(); else g.toggleEngine(); break;
            case "driving": if (g.g.engineOn || g.g.crankUntil > 0) g.fire(); else g.toggleEngine(); break;
            case "range": g.rangeFire(); break;
            case "result": replay(true); return;
            default: return;
        }
        refreshControls();
    }

    void shoot() {
        if (game.state.equals("range")) { game.rangeFire(); refreshControls(); }
        else game.fire();
    }

    /** A big button covering half the screen. Hold it to steer; with TalkBack each double tap steers a little. */
    Button padButton(String label, int dir) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        b.setTextColor(0xCCFFFFFF);
        b.setBackgroundColor(0x22FFFFFF);
        b.setGravity(Gravity.CENTER_HORIZONTAL | Gravity.BOTTOM);
        b.setOnClickListener(x -> {
            if (!talkBack()) return;
            touchSteer = dir;
            updateSteer();
            b.postDelayed(() -> { touchSteer = 0; updateSteer(); }, 350);
        });
        b.setOnTouchListener((v, e) -> {
            if (talkBack()) return false;
            gesture(e, dir);
            return true;
        });
        return b;
    }

    // ------------------------------------------------------------ menus
    // Self voicing: with TalkBack off, the game reads its own menus. The first tap on an item
    // reads it, a second tap on the same item chooses it. Moving to an item with a keyboard or
    // game controller reads it too, so Enter or A chooses it straight away.
    View armedView;
    long armedAt;
    boolean hinted;

    boolean armed(View v) { return armedView == v && System.currentTimeMillis() - armedAt < 8000; }

    void arm(View v, String label) {
        armedView = v;
        armedAt = System.currentTimeMillis();
        say(label);
    }

    Button button(String label, View.OnClickListener click) { return button(label, click, true); }

    /** A menu button. Shop and garage buttons pass false: their first press already speaks and previews. */
    Button button(String label, View.OnClickListener click, boolean tapToHear) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 19);
        b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        b.setPadding(dp(14), dp(10), dp(14), dp(10));
        b.setOnClickListener(v -> {
            synth.click();
            if (tapToHear && !talkBack() && !armed(v)) { arm(v, label); return; }
            armedView = null;
            click.onClick(v);
        });
        b.setOnFocusChangeListener((v, has) -> { if (has && !talkBack() && !v.isInTouchMode()) arm(v, label); });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(0, dp(3), 0, dp(3));
        b.setLayoutParams(lp);
        return b;
    }

    TextView heading(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 26);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setTextColor(0xFFFFDC3C);
        t.setPadding(0, dp(6), 0, dp(8));
        t.setAccessibilityHeading(true);
        return t;
    }

    TextView line(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        t.setTextColor(Color.WHITE);
        t.setPadding(dp(4), dp(8), dp(4), dp(8));
        t.setFocusable(true);
        t.setOnClickListener(v -> { if (!talkBack()) say(s); });
        t.setOnFocusChangeListener((v, has) -> { if (has && !talkBack() && !v.isInTouchMode()) say(s); });
        return t;
    }

    String label(String[][] choices, String value) {
        for (String[] c : choices) if (c[0].equals(value)) return c[1];
        return choices[0][1];
    }

    String cycle(String[][] choices, String value) {
        for (int i = 0; i < choices.length; i++) if (choices[i][0].equals(value)) return choices[(i + 1) % choices.length][0];
        return choices[0][0];
    }

    String num(double v) { return Double.toString(v); }

    void openMenu(String name) {
        menuStack.add(menuName);
        showMenu(name);
    }

    void back() {
        if (!menuStack.isEmpty()) showMenu(menuStack.remove(menuStack.size() - 1));
    }

    void showMenu(String name) {
        menuName = name;
        armed = "";
        menuBox.removeAllViews();
        Game g = game;
        TextView title;
        switch (name) {
            case "garage":
                title = heading("Garage");
                menuBox.addView(title);
                for (String vid : g.owned) {
                    Data.Vehicle v = Data.vehicle(vid);
                    boolean now = vid.equals(g.vehicleId), bike = vid.equals("motorcycle");
                    String in = bike ? "on" : "in", out = bike ? "off" : "out";
                    String text;
                    if (!now) text = v.name + ". Press to get " + in + " it and drive it. " + v.desc;
                    else if (g.seated.equals("on")) text = v.name + ", you are " + in + " it. Press to get " + out + ". " + v.desc;
                    else text = v.name + ", you are standing next to it. Press to get " + in + ". " + v.desc;
                    menuBox.addView(button(text, x -> {
                        if (now) {
                            if (!talkBack() && !armed(x)) { arm(x, text); return; }
                            view.shownVehicle = v; say(g.garageSeat()); showMenu("garage"); return;
                        }
                        if (armed.equals(vid) && g.now < armedUntil) { say(g.chooseVehicle(vid)); view.shownVehicle = null; showMenu("garage"); }
                        else {
                            g.previewEngine(v); view.shownVehicle = v; armed = vid; armedUntil = g.now + 6;
                            say(v.name + ". Listen to the engine. Press again to get " + in + " it.");
                        }
                    }, false));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            case "shop": {
                title = heading("Shop");
                menuBox.addView(title);
                menuBox.addView(line("You have " + g.cash + " cash. Press a vehicle once to hear it, and again to buy it."));
                int count = 0;
                for (Data.Vehicle v : Data.VEHICLES) {
                    if (g.owned.contains(v.id)) continue;
                    count++;
                    menuBox.addView(button(v.name + ", " + v.price + " cash. " + v.desc, x -> {
                        if (armed.equals(v.id) && g.now < armedUntil) { say(g.buyVehicle(v.id)); view.shownVehicle = null; showMenu("shop"); }
                        else {
                            g.previewEngine(v); view.shownVehicle = v; armed = v.id; armedUntil = g.now + 6;
                            say(v.name + ", " + v.price + " cash. Listen to the engine. Press again to buy it.");
                        }
                    }, false));
                }
                if (count == 0) menuBox.addView(line("You own every vehicle!"));
                break;
            }
            case "upgrades": {
                title = heading("Upgrades for the " + g.vehicle().name);
                menuBox.addView(title);
                menuBox.addView(line("You have " + g.cash + " cash."));
                int[] lv = g.levels(g.vehicleId);
                for (int i = 0; i < Data.UPGRADES.length; i++) {
                    final int idx = i;
                    String cost = lv[i] < Data.MAX_LEVEL ? " Next level costs " + Data.UPGRADE_COST[lv[i]] + " cash." : " Fully upgraded.";
                    menuBox.addView(button(Data.UPGRADES[i][1] + ", level " + lv[i] + " of " + Data.MAX_LEVEL + ". " + Data.UPGRADES[i][2] + cost,
                        x -> { say(g.buyUpgrade(idx)); showMenu("upgrades"); }));
                }
                break;
            }
            case "mods": {
                Data.Vehicle v = g.vehicle();
                title = heading("Mods for the " + v.name);
                menuBox.addView(title);
                menuBox.addView(line("You have " + g.cash + " cash. Buy a part once, then put it on or take it off for free."));
                java.util.Map<String, String> have = g.mods.get(v.id);
                for (Data.Mod m : Data.MODS) {
                    String st = have == null ? null : have.get(m.id);
                    String text;
                    if (m.engine && v.electric) text = m.name + ": not for electric vehicles.";
                    else if ("on".equals(st)) text = m.name + ", on. Press to take it off. " + m.desc;
                    else if ("off".equals(st)) text = m.name + ", off. Press to put it back on, for free. " + m.desc;
                    else text = m.name + ", " + m.price + " cash. " + m.desc;
                    final int idx = menuBox.getChildCount();
                    menuBox.addView(button(text, x -> { say(g.useMod(m)); showMenu("mods"); focusIndex(idx); }));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "career": {
                title = heading("Career");
                menuBox.addView(title);
                menuBox.addView(line("Win every event in a chapter to open the next one and win a big bonus."));
                for (int c = 0; c < Data.CAREER.length; c++) {
                    final int cc = c;
                    int done = 0;
                    for (int e = 0; e < Data.CAREER[c].length; e++) if (g.career.contains(Game.careerKey(c, e))) done++;
                    if (!g.chapterOpen(c)) {
                        menuBox.addView(button("Chapter " + (c + 1) + ", " + Data.CHAPTERS[c] + ". Locked: finish chapter " + c + " first.",
                            x -> say("Finish every event in chapter " + cc + " first.")));
                        continue;
                    }
                    menuBox.addView(button("Chapter " + (c + 1) + ", " + Data.CHAPTERS[c] + ". " + done + " of " + Data.CAREER[c].length
                        + " events done. Finishing it pays a " + Data.CHAPTER_BONUS[c] + " cash bonus.", x -> { menuArg = cc; openMenu("chapter"); }));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "chapter": {
                int c = menuArg;
                title = heading("Chapter " + (c + 1) + ", " + Data.CHAPTERS[c]);
                menuBox.addView(title);
                for (int e = 0; e < Data.CAREER[c].length; e++) {
                    final int ee = e;
                    Data.Event ev = Data.CAREER[c][e];
                    boolean done = g.career.contains(Game.careerKey(c, e));
                    menuBox.addView(button("Event " + (e + 1) + ", " + ev.name + ". " + g.eventGoal(ev) + " "
                        + (done ? "Done. Playing again pays " + ev.cash / 4 + " cash." : "Pays " + ev.cash + " cash."), x -> startEvent(c, ee)));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "straight": {
                title = heading("Straightaway challenges");
                menuBox.addView(title);
                int done = 0;
                for (int e = 0; e < Data.STRAIGHT_EVENTS.length; e++) if (g.career.contains(Game.careerKey(Data.STRAIGHT_C, e))) done++;
                menuBox.addView(line(done + " of " + Data.STRAIGHT_EVENTS.length + " done. A long, straight road with no curves, cones or bombs."));
                for (int e = 0; e < Data.STRAIGHT_EVENTS.length; e++) {
                    final int ee = e;
                    Data.Event ev = Data.STRAIGHT_EVENTS[e];
                    boolean got = g.career.contains(Game.careerKey(Data.STRAIGHT_C, e));
                    menuBox.addView(button(ev.name + ". " + g.eventGoal(ev) + " " + (got ? "Done. Playing again pays " + ev.cash / 4 + " cash." : "Pays " + ev.cash + " cash."), x -> {
                        menuScroll.setVisibility(View.GONE);
                        view.shownVehicle = null;
                        String why = g.startChallenge(ee);
                        if (why != null) { menuScroll.setVisibility(View.VISIBLE); say(why); }
                    }));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "levels": {
                int n = Math.min(g.levelPick, g.levelOpen());
                Data.Stage st = Data.levelStage(n);
                title = heading("Levels");
                menuBox.addView(title);
                menuBox.addView(button("Play level " + n + ", " + st.name.substring(st.name.indexOf(": ") + 2) + "." + (n <= g.levelsPassed ? " Passed." : "")
                    + " " + st.goal, x -> {
                        menuScroll.setVisibility(View.GONE);
                        view.shownVehicle = null;
                        view.booms.clear();
                        g.setupLevel(Math.min(g.levelPick, g.levelOpen()));
                    }));
                int[] steps = {1, -1, 10, -10, 100, -100};
                String[] names = {"Up 1 level", "Down 1 level", "Up 10 levels", "Down 10 levels", "Up 100 levels", "Down 100 levels"};
                for (int k = 0; k < steps.length; k++) {
                    final int step = steps[k];
                    menuBox.addView(button(names[k], x -> pickLevel(g.levelPick + step)));
                }
                menuBox.addView(button("Go to level " + g.levelOpen() + ", the highest open level.", x -> pickLevel(g.levelOpen())));
                menuBox.addView(button("Go to level 1.", x -> pickLevel(1)));
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "missions":
                title = heading("Missions");
                menuBox.addView(title);
                menuBox.addView(line(g.missions.size() + " of " + Data.MISSIONS.length + " done. Each one pays cash once."));
                for (String[] m : Data.MISSIONS)
                    menuBox.addView(line((g.missions.contains(m[0]) ? "Done: " : "To do: ") + m[1] + ". " + m[2] + " Pays " + m[3] + " cash."));
                menuBox.addView(button("Back", x -> back()));
                break;
            case "profiles": {
                title = heading("Profiles");
                menuBox.addView(title);
                menuBox.addView(line("Up to " + Data.MAX_PROFILES + " people can each have their own cash, vehicles and progress."));
                for (int n = 1; n <= Data.MAX_PROFILES; n++) {
                    final int nn = n;
                    String pname = g.profileNames[n];
                    if (pname == null) {
                        menuBox.addView(button("Slot " + n + ": empty. Press to make a new profile.", x -> {
                            g.newProfile(nn);
                            renameDialog(nn, true);
                        }));
                    } else {
                        menuBox.addView(button("Slot " + n + ": " + pname + ". " + g.profileSummary(n) + (n == g.profileActive ? " Playing now." : ""),
                            x -> { menuArg = nn; deleteArmed = 0; openMenu("slot"); }));
                    }
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "slot": {
                int n = menuArg;
                String pname = g.profileNames[n];
                title = heading("Slot " + n + ": " + pname);
                menuBox.addView(title);
                if (n != g.profileActive) menuBox.addView(button("Play as " + pname + ".", x -> {
                    g.switchProfile(n); g.a.cash(); menuStack.clear(); showMenu("main");
                    say("You are playing as " + g.profileName() + ", with " + g.cash + " cash. Main menu.");
                }));
                menuBox.addView(button("Rename " + pname + ".", x -> renameDialog(n, false)));
                if (n == g.profileActive) menuBox.addView(line("You are playing as this profile, so it cannot be deleted. Switch to another one first."));
                else menuBox.addView(button("Delete " + pname + ". Press twice to delete.", x -> {
                    if (deleteArmed != n) { deleteArmed = n; say("Press again to delete " + pname + " and all their progress."); return; }
                    g.deleteProfile(n); g.a.denied(); back(); say(pname + " is deleted.");
                }));
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "trials": {
                title = heading("Time trials");
                menuBox.addView(title);
                String dl = label(diffChoices(), g.difficulty).split(",")[0];
                menuBox.addView(line("Time trials on " + dl + ". Beat the clock for a medal: gold pays 150 cash, silver 90 and bronze 50, "
                    + "more on harder difficulty. Beating your best time pays " + Data.NEW_BEST_CASH + " more. Nitrous and turbo help a lot."));
                for (int i = 0; i < Data.STAGES.length; i++) {
                    final int idx = i;
                    Data.Stage st = Data.STAGES[i];
                    if (!g.passed.contains(i)) {
                        menuBox.addView(button("Stage " + (i + 1) + ", " + st.name + ". Locked: pass this stage first.",
                            x -> say("Pass this stage first, then you can race it against the clock.")));
                        continue;
                    }
                    double[] mt = g.medalTimes(i);
                    Object[] rec = g.trials.get(g.trialKey(i));
                    String best = rec == null ? " Not raced yet." : " Your best is " + String.format(Locale.US, "%.1f", (Double) rec[0])
                        + " seconds, " + (rec[1].equals("none") ? "no medal" : rec[1]) + ".";
                    menuBox.addView(button("Stage " + (i + 1) + ", " + st.name + "." + best + " Gold " + Math.round(mt[0])
                        + ", silver " + Math.round(mt[1]) + ", bronze " + Math.round(mt[2]) + " seconds.", x -> startStage(idx, true)));
                }
                menuBox.addView(button("Back", x -> back()));
                break;
            }
            case "achievements":
                title = heading("Achievements");
                menuBox.addView(title);
                menuBox.addView(line(g.achievements.size() + " of " + Data.ACHIEVEMENTS.length + " unlocked. Each one gives 50 cash."));
                for (String[] ach : Data.ACHIEVEMENTS)
                    menuBox.addView(line((g.achievements.contains(ach[0]) ? "Unlocked: " : "Locked: ") + ach[1] + ". " + ach[2]));
                break;
            case "settings":
                title = heading("Settings");
                menuBox.addView(title);
                settingButton("Self voicing", Data.SPEECH, () -> g.speech, v -> g.speech = v);
                settingButton("Edge of the road sound", Data.EDGE, () -> g.edge, v -> g.edge = v);
                menuBox.addView(button("Try the edge sound", x -> { say("Left side, then right side."); synth.previewEdge(g.edge, 1.2); }));
                settingButton("Guide ping from the middle of the road", Data.GUIDE, () -> g.guide, v -> g.guide = v);
                settingButton("Speed control", Data.SPEED, () -> g.speed, v -> g.speed = v);
                settingButton("Engine sound", Data.ENGINE_VOL, () -> num(g.engineVol), v -> g.engineVol = Double.parseDouble(v));
                settingButton("Game volume", Data.VOLUME, () -> num(g.volume), v -> { g.volume = Double.parseDouble(v); synth.master = (float) g.volume; synth.tone(660, 0.2, 0.35); });
                settingButton("Phone voice speed", Data.RATE, () -> num(g.rate), v -> g.rate = Double.parseDouble(v));
                settingButton("Screen direction", Data.ORIENTATION, () -> g.orientation, v -> { g.orientation = v; applyOrientation(); });
                settingButton("Playing on", Data.DEVICE, () -> g.device, v -> g.device = v);
                settingButton("Ask phone or computer at launch", Data.YESNO, () -> g.askDevice, v -> g.askDevice = v);
                settingButton("Steering on the phone", Data.STEER, () -> g.steer, v -> g.steer = v);
                settingButton("Quick start on the computer", Data.QUICK, () -> g.quickStart, v -> g.quickStart = v);
                settingButton("Room echo", Data.ECHO, () -> g.echo, v -> { g.echo = v; synth.echo = v.equals("on"); synth.doorClose(0); });
                settingButton("Rival racers", Data.RIVALS, () -> g.rivalsOpt, v -> g.rivalsOpt = v);
                settingButton("Rival taunts", Data.TAUNT_OPTS, () -> g.tauntsOpt, v -> g.tauntsOpt = v);
                settingButton("Cones on the road", Data.ONOFF, () -> g.conesOpt, v -> g.conesOpt = v);
                settingButton("Bombs on the road", Data.ONOFF, () -> g.bombsOpt, v -> g.bombsOpt = v);
                settingButton("Puppies crossing the street", Data.ONOFF, () -> g.puppiesOpt, v -> g.puppiesOpt = v);
                settingButton("Targets on the road", Data.ONOFF, () -> g.targetsOpt, v -> g.targetsOpt = v);
                settingButton("Nitrous bottles on the road", Data.ONOFF, () -> g.nitrousRoad, v -> g.nitrousRoad = v);
                settingButton("Aim help", Data.AIM_HELP, () -> g.aimHelp, v -> g.aimHelp = v);
                settingButton("Tilt steering direction", Data.TILT, () -> g.tilt, v -> g.tilt = v);
                menuBox.addView(button("Test tilt steering", x -> {
                    tiltTestUntil = g.now + 8; lastTiltWord = "";
                    say("Tilt the phone left and right. I will say left, right or straight for 8 seconds.");
                }));
                menuBox.addView(button("Delete all progress on every profile, back to stage 1. Press twice.", x -> {
                    if (!resetArmed || System.currentTimeMillis() > resetUntil) {
                        resetArmed = true;
                        resetUntil = System.currentTimeMillis() + 8000;
                        synth.denied();
                        say("This deletes all progress on every profile: cash, vehicles, upgrades, mods, achievements, missions, "
                            + "career, levels and best times. Everyone goes back to stage 1. Press it again to delete it all.");
                        return;
                    }
                    resetArmed = false;
                    int count = g.deleteAllProgress();
                    synth.explosion(0.5, 0, 0);
                    menuStack.clear();
                    showMenu("main");
                    say("All progress is deleted on " + count + (count == 1 ? " profile" : " profiles")
                        + ". Everyone starts again at stage 1 with the Little Hatchback. Main menu.");
                }));
                menuBox.addView(button("Back", x -> back()));
                break;
            case "launch":
                title = heading("Where are you playing?");
                menuBox.addView(title);
                menuBox.addView(button("Phone. Touch controls: the joystick steers, tap to start the race and to shoot. "
                    + "You start in your vehicle with the engine running.", x -> chooseDevice("phone")));
                menuBox.addView(button("Computer. Keyboard controls: arrow keys steer, E gets in, I starts the engine, "
                    + "Enter starts the race, F shoots.", x -> chooseDevice("computer")));
                break;
            case "help":
                title = heading("How to play");
                menuBox.addView(title);
                for (String h : Data.HELP) menuBox.addView(line(h));
                menuBox.addView(button("Back", x -> back()));
                break;
            default: {
                title = heading("See by Ear");
                menuBox.addView(title);
                menuBox.addView(line("Cash: " + g.cash));
                Data.Stage st = Data.STAGES[g.stageSetting];
                menuBox.addView(button("Play stage " + (g.stageSetting + 1) + ", " + st.name + (g.passed.contains(g.stageSetting) ? ". Passed." : "."),
                    x -> startStage(g.stageSetting)));
                menuBox.addView(button("Choose stage: " + (g.stageSetting + 1) + ", " + st.name, x -> {
                    g.stageSetting = (g.stageSetting + 1) % Data.STAGES.length; g.save(); showMenu("main");
                    say("Stage " + (g.stageSetting + 1) + ", " + Data.STAGES[g.stageSetting].name);
                    focusIndex(3);
                }));
                menuBox.addView(button("Time trials. Race a stage you have passed against the clock, for medals and cash.", x -> openMenu("trials")));
                menuBox.addView(button("Shooting range. Your best score is " + g.rangeBest + ".", x -> startRange()));
                menuBox.addView(button("Difficulty: " + label(diffChoices(), g.difficulty), x -> {
                    g.difficulty = cycle(diffChoices(), g.difficulty); g.save(); showMenu("main");
                    say("Difficulty: " + label(diffChoices(), g.difficulty)); focusIndex(6);
                }));
                menuBox.addView(button("Garage. You are driving the " + g.vehicle().name + ".", x -> openMenu("garage")));
                menuBox.addView(button("Shop. You have " + g.cash + " cash.", x -> openMenu("shop")));
                menuBox.addView(button("Upgrades for the " + g.vehicle().name, x -> openMenu("upgrades")));
                menuBox.addView(button("Mods for the " + g.vehicle().name + ": bigger engine, turbo, exhaust and more. "
                    + g.modsOn(g.vehicleId).size() + " on.", x -> openMenu("mods")));
                int total = 0;
                for (Data.Event[] ch : Data.CAREER) total += ch.length;
                menuBox.addView(button("Career, " + g.careerCount() + " of " + total + " events done.", x -> openMenu("career")));
                menuBox.addView(button("Straightaway challenges: reach a speed, or collect coins, on a long straight road.", x -> openMenu("straight")));
                menuBox.addView(button("Levels: " + Data.LEVELS + " levels. You have passed " + g.levelsPassed + ". Next up is level " + g.levelOpen() + ".", x -> openMenu("levels")));
                menuBox.addView(button("Missions, " + g.missions.size() + " of " + Data.MISSIONS.length + " done.", x -> openMenu("missions")));
                menuBox.addView(button("Achievements, " + g.achievements.size() + " of " + Data.ACHIEVEMENTS.length, x -> openMenu("achievements")));
                menuBox.addView(button("Profiles. You are playing as " + g.profileName() + ".", x -> openMenu("profiles")));
                menuBox.addView(button("Settings", x -> openMenu("settings")));
                menuBox.addView(button("How to play", x -> openMenu("help")));
                menuBox.addView(button("Quit", x -> finish()));
            }
        }
        menuScroll.setVisibility(View.VISIBLE);
        menuScroll.scrollTo(0, 0);
        refreshControls();
        if (!name.equals("main") || !menuStack.isEmpty()) {
            title.post(() -> title.performAccessibilityAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
            if (!talkBack()) {
                say(title.getText().toString() + "." + (hinted ? "" : " Tap an item once to hear it, and again to choose it."));
                hinted = true;
            }
        }
    }

    void chooseDevice(String d) {
        game.device = d;
        game.save();
        menuStack.clear();
        showMenu("main");
        say((d.equals("phone") ? "Phone." : "Computer.") + " You can change this in Settings. Main menu.");
        focusIndex(2);
    }

    void focusIndex(int i) {
        if (i < menuBox.getChildCount()) {
            View v = menuBox.getChildAt(i);
            armedView = v;                  // after a change, the next tap on it acts straight away
            armedAt = System.currentTimeMillis();
            v.post(() -> { v.requestFocus(); v.performAccessibilityAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null); });
        }
    }

    String[][] diffChoices() {
        String[][] d = new String[Data.DIFFICULTY.length][2];
        for (int i = 0; i < d.length; i++) { d[i][0] = Data.DIFFICULTY[i].id; d[i][1] = Data.DIFFICULTY[i].label; }
        return d;
    }

    interface Getter { String get(); }
    interface Setter { void set(String v); }

    void settingButton(String name, String[][] choices, Getter get, Setter set) {
        final int index = menuBox.getChildCount();
        menuBox.addView(button(name + ": " + label(choices, get.get()), x -> {
            set.set(cycle(choices, get.get()));
            game.save();
            showMenu("settings");
            say(name + ": " + label(choices, get.get()));
            focusIndex(index);
        }));
    }

    // ------------------------------------------------------------ playing
    void startStage(int i) { startStage(i, false); }

    void startStage(int i, boolean trial) {
        menuScroll.setVisibility(View.GONE);
        view.shownVehicle = null;
        view.booms.clear();
        game.setupStage(i, trial);
    }

    void startEvent(int c, int e) {
        menuScroll.setVisibility(View.GONE);
        view.shownVehicle = null;
        view.booms.clear();
        game.startEvent(c, e);
    }

    void replay(boolean next) {
        menuScroll.setVisibility(View.GONE);
        view.booms.clear();
        game.replay(next);
        if (game.state.equals("menu")) { String why = game.lastSaid; menuStack.clear(); showMenu("main"); say(why); }
    }

    /** Type a name for a profile, with the phone's keyboard. */
    void renameDialog(int n, boolean fresh) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setText(game.profileNames[n]);
        field.selectAll();
        field.setContentDescription("Profile name");
        if (!talkBack()) say((fresh ? "Name the new profile." : "Rename the profile.") + " Type a name, then press Save.");
        new AlertDialog.Builder(this)
            .setTitle(fresh ? "Name the new profile" : "Rename the profile")
            .setView(field)
            .setPositiveButton("Save", (d, w) -> {
                String t = field.getText().toString().trim();
                if (!t.isEmpty()) game.profileNames[n] = t.length() > 30 ? t.substring(0, 30) : t;
                game.save();
                menuStack.clear();
                showMenu("main");
                say((fresh ? "You are playing as " : "The profile is called ") + game.profileNames[n] + ". Main menu.");
            })
            .setNegativeButton("Cancel", (d, w) -> {
                menuStack.clear();
                showMenu("main");
                say((fresh ? "You are playing as " : "Kept the name ") + game.profileNames[n] + ". Main menu.");
            })
            .show();
        field.requestFocus();
    }

    void pickLevel(int n) {
        Game g = game;
        int top = g.levelOpen();
        String note = "";
        if (n > top) { g.a.denied(); n = top; note = "Levels above " + top + " are locked until you pass level " + top + ". "; }
        g.levelPick = Math.max(1, n);
        g.save();
        Data.Stage st = Data.levelStage(g.levelPick);
        showMenu("levels");
        say(note + "Level " + g.levelPick + ", " + st.name.substring(st.name.indexOf(": ") + 2) + ". " + st.goal);
        focusIndex(1);
    }

    void startRange() {
        menuScroll.setVisibility(View.GONE);
        view.shownVehicle = null;
        game.setupRange();
    }

    void toMenu() {
        game.toMenu();
        menuStack.clear();
        showMenu("main");
        say("Main menu.");
    }

    void refreshControls() {
        controls.removeAllViews();
        Game g = game;
        String st = g.state;
        boolean padOn = g.isPhone() && g.steer.equals("touch") && !st.equals("menu") && !st.equals("result") && !(st.equals("range") && g.rng.done);
        boolean joyOn = g.isPhone() && g.steer.equals("joystick") && !st.equals("menu") && !st.equals("result") && !(st.equals("range") && g.rng.done);
        pad.setVisibility(padOn ? View.VISIBLE : View.GONE);
        joystick.setVisibility(joyOn ? View.VISIBLE : View.GONE);
        if (!padOn && !joyOn) { touchSteer = 0; updateSteer(); }
        if (st.equals("menu")) { controls.setVisibility(View.GONE); return; }
        controls.setVisibility(View.VISIBLE);
        if (st.equals("range")) {
            if (g.rng.done) controls.addView(control("Play again", x -> startRange()));
            else controls.addView(control(g.rng.started ? "Fire" : "Begin", x -> { g.rangeFire(); refreshControls(); }));
            controls.addView(control("Status", x -> say(g.rangeStatus())));
            controls.addView(control("Menu", x -> toMenu()));
            return;
        }
        if (st.equals("result")) {
            if (g.evC >= 0 && g.resultOk && g.evE + 1 < Data.events(g.evC).length) controls.addView(control("Next event", x -> replay(true)));
            else if (g.level > 0 && g.resultOk && g.level < Data.LEVELS) controls.addView(control("Next level", x -> replay(true)));
            else if (g.evC < 0 && g.level == 0 && !g.trial && g.resultOk && g.stageI < Data.STAGES.length - 1) controls.addView(control("Next stage", x -> replay(true)));
            controls.addView(control("Play again", x -> replay(false)));
            controls.addView(control("Menu", x -> toMenu()));
            return;
        }
        boolean bike = g.isBike();
        controls.addView(control(g.g.inCar ? (bike ? "Get off" : "Get out") : (bike ? "Get on" : "Get in"), x -> g.toggleInOut()));
        controls.addView(control(g.g.engineOn ? "Engine off" : "Engine on", x -> g.toggleEngine()));
        if (st.equals("ready")) {
            controls.addView(control("Start race", x -> g.startRace()));
            controls.addView(control("Vehicle", x -> { g.switchVehicle(); refreshControls(); }));
        }
        if (st.equals("driving") || st.equals("countdown")) {
            if (g.speed.equals("manual")) controls.addView(holdControl("Go", true));
            controls.addView(holdControl("Brake", false));
            controls.addView(control("Fire", x -> g.fire()));
            controls.addView(control("Nitrous", x -> g.fireNitrous()));
        }
        controls.addView(control("Status", x -> say(st.equals("ready") ? g.stage.goal : g.status())));
        if (st.equals("driving") || st.equals("paused")) controls.addView(control(st.equals("paused") ? "Keep driving" : "Pause", x -> g.pause(st.equals("driving"))));
        controls.addView(control("Menu", x -> toMenu()));
    }

    Button control(String label, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        b.setMinWidth(dp(110));
        b.setOnClickListener(click);
        return b;
    }

    /** Held down to brake or go. With TalkBack, each double tap turns it on or off. */
    Button holdControl(String label, boolean go) {
        Button b = control(label, x -> {
            if (!talkBack()) return;
            boolean on = go ? !game.goHeld : !game.brakeHeld;
            if (go) game.goHeld = on; else game.brakeHeld = on;
            say(on ? (go ? "Going." : "Braking.") : (go ? "Go released." : "Brake released."));
        });
        b.setOnTouchListener((v, e) -> {
            if (talkBack()) return false;
            int act = e.getActionMasked();
            boolean down = act == MotionEvent.ACTION_DOWN, up = act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL;
            if (down || up) { if (go) game.goHeld = down; else game.brakeHeld = down; }
            return false;
        });
        return b;
    }

    // ------------------------------------------------------------ keyboard
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN;
        if (k == KeyEvent.KEYCODE_CTRL_LEFT || k == KeyEvent.KEYCODE_CTRL_RIGHT) { if (down) stopSpeech(); return true; }
        if (k == KeyEvent.KEYCODE_TAB && down && e.getRepeatCount() == 0) { say(game.lastSaid); return true; }
        String st = game.state;
        if (gamepadKey(e)) return true;
        if (st.equals("range") && down && e.getRepeatCount() == 0) {
            switch (k) {
                case KeyEvent.KEYCODE_F: case KeyEvent.KEYCODE_SPACE: case KeyEvent.KEYCODE_ENTER: case KeyEvent.KEYCODE_NUMPAD_ENTER:
                    game.rangeFire(); refreshControls(); return true;
                case KeyEvent.KEYCODE_R: if (game.rng.done) startRange(); return true;
                case KeyEvent.KEYCODE_S: say(game.rangeStatus()); return true;
                case KeyEvent.KEYCODE_H: say("Arrows or tilting turn your aim. F, Space or Enter shoots. S tells your score. Escape goes back to the menu."); return true;
                case KeyEvent.KEYCODE_ESCAPE: toMenu(); return true;
                default: break;
            }
        }
        if (!st.equals("menu")) {
            switch (k) {
                case KeyEvent.KEYCODE_DPAD_LEFT: case KeyEvent.KEYCODE_A: keyLeft = down; keySteer = (keyRight ? 1 : 0) - (keyLeft ? 1 : 0); updateSteer(); return true;
                case KeyEvent.KEYCODE_DPAD_RIGHT: case KeyEvent.KEYCODE_D: keyRight = down; keySteer = (keyRight ? 1 : 0) - (keyLeft ? 1 : 0); updateSteer(); return true;
                case KeyEvent.KEYCODE_DPAD_UP: case KeyEvent.KEYCODE_W: game.goHeld = down; return true;
                case KeyEvent.KEYCODE_DPAD_DOWN: game.brakeHeld = down; return true;
                default: break;
            }
            if (!down || e.getRepeatCount() > 0) return super.dispatchKeyEvent(e);
            switch (k) {
                case KeyEvent.KEYCODE_F: game.fire(); return true;
                case KeyEvent.KEYCODE_V: if (st.equals("ready")) { game.switchVehicle(); refreshControls(); } return true;
                case KeyEvent.KEYCODE_E: game.toggleInOut(); return true;
                case KeyEvent.KEYCODE_I: game.toggleEngine(); return true;
                case KeyEvent.KEYCODE_N: game.fireNitrous(); return true;
                case KeyEvent.KEYCODE_S: say(st.equals("ready") ? game.stage.goal : game.status()); return true;
                case KeyEvent.KEYCODE_O: say(game.stage.goal); return true;
                case KeyEvent.KEYCODE_H: say("Arrows steer. Down brakes. F shoots. N fires nitrous. S status. P pauses. Control stops speech. Tab repeats. Escape goes back to the menu."); return true;
                case KeyEvent.KEYCODE_P: case KeyEvent.KEYCODE_SPACE: game.pause(st.equals("driving")); return true;
                case KeyEvent.KEYCODE_R: if (st.equals("result")) replay(false); return true;
                case KeyEvent.KEYCODE_ENTER: case KeyEvent.KEYCODE_NUMPAD_ENTER:
                    if (st.equals("ready")) game.startRace();
                    else if (st.equals("result")) replay(true);
                    return true;
                case KeyEvent.KEYCODE_ESCAPE: toMenu(); return true;
                default: break;
            }
        } else if (k == KeyEvent.KEYCODE_ESCAPE && down) {
            onBackPressed();
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    // ------------------------------------------------------------ game controllers
    static boolean fromPad(int source) {
        return (source & android.view.InputDevice.SOURCE_GAMEPAD) == android.view.InputDevice.SOURCE_GAMEPAD
            || (source & android.view.InputDevice.SOURCE_JOYSTICK) == android.view.InputDevice.SOURCE_JOYSTICK;
    }

    /** Controller buttons. Returns true when the button was used. */
    boolean gamepadKey(KeyEvent e) {
        int k = e.getKeyCode();
        if (!KeyEvent.isGamepadButton(k)) return false;
        if (e.getAction() != KeyEvent.ACTION_DOWN || e.getRepeatCount() > 0) return true;
        String st = game.state;
        switch (k) {
            case KeyEvent.KEYCODE_BUTTON_A:
                if (st.equals("menu")) { View f = getCurrentFocus(); if (f != null) f.performClick(); }
                else action();
                return true;
            case KeyEvent.KEYCODE_BUTTON_B:
                if (st.equals("menu")) onBackPressed();
                else if (st.equals("driving")) game.fireNitrous();
                else if (!st.equals("paused")) toMenu();
                return true;
            case KeyEvent.KEYCODE_BUTTON_R1: if (st.equals("driving")) game.fire(); else if (st.equals("range")) action(); return true;
            case KeyEvent.KEYCODE_BUTTON_L1: if (st.equals("driving")) game.fireNitrous(); return true;
            case KeyEvent.KEYCODE_BUTTON_X:
                if (st.equals("range")) say(game.rangeStatus());
                else if (!st.equals("menu")) say(st.equals("ready") ? game.stage.goal : game.status());
                return true;
            case KeyEvent.KEYCODE_BUTTON_Y: say(game.lastSaid); return true;
            case KeyEvent.KEYCODE_BUTTON_START: if (st.equals("driving") || st.equals("paused")) game.pause(st.equals("driving")); return true;
            case KeyEvent.KEYCODE_BUTTON_SELECT: if (!st.equals("menu")) toMenu(); return true;
            default: return false;
        }
    }

    /** Controller sticks and triggers: steer, speed up and brake. */
    @Override public boolean dispatchGenericMotionEvent(MotionEvent e) {
        if (!fromPad(e.getSource()) || e.getActionMasked() != MotionEvent.ACTION_MOVE || game.state.equals("menu"))
            return super.dispatchGenericMotionEvent(e);
        float x = e.getAxisValue(MotionEvent.AXIS_X), hat = e.getAxisValue(MotionEvent.AXIS_HAT_X);
        padSteer = Math.abs(hat) > 0.5 ? Math.signum(hat) : Joystick.dead(x);
        float gas = Math.max(e.getAxisValue(MotionEvent.AXIS_RTRIGGER), e.getAxisValue(MotionEvent.AXIS_GAS));
        float brake = Math.max(e.getAxisValue(MotionEvent.AXIS_LTRIGGER), e.getAxisValue(MotionEvent.AXIS_BRAKE));
        boolean g2 = gas > 0.3, b2 = brake > 0.3 || e.getAxisValue(MotionEvent.AXIS_HAT_Y) > 0.5;
        if (g2 != padGas) { padGas = g2; game.goHeld = g2; }
        if (b2 != padBrake) { padBrake = b2; game.brakeHeld = b2; }
        updateSteer();
        return true;
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (!game.state.equals("menu")) { toMenu(); return; }
        if (!menuStack.isEmpty()) { back(); return; }
        if (menuName.equals("launch")) { showMenu("main"); say("Main menu."); return; }
        long t = System.currentTimeMillis();
        if (t - backAt < 3000) { finish(); return; }
        backAt = t;
        say("Press back again to quit.");
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideBars();
        else game.pause(true);
    }
}
