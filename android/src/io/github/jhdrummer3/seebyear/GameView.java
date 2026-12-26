package io.github.jhdrummer3.seebyear;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.Choreographer;
import android.view.View;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

/** What a sighted helper sees. Everything here is also said aloud. */
final class GameView extends View implements Choreographer.FrameCallback {
    static final float ROAD_HALF = 4f, CAM_H = 1.5f;
    float vh = 540f, focal = 300f;
    final Game game;
    float vw = 960f, horizon = 540f * 0.42f;
    long lastNanos;
    boolean running;
    double menuZ;
    Data.Vehicle shownVehicle;

    final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Path path = new Path();
    final RectF rf = new RectF();
    final Random rng = new Random(3);
    final float[][] stars = new float[90][3];
    final float[][] clouds = new float[6][3];
    final List<float[]> puffs = new ArrayList<>();
    final List<Object[]> pops = new ArrayList<>();
    float flash, shake, puffT;

    GameView(Context c, Game game) {
        super(c);
        this.game = game;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        text.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
        for (float[] s : stars) { s[0] = rng.nextFloat(); s[1] = rng.nextFloat(); s[2] = rng.nextInt(3) == 0 ? 2 : 1; }
        for (float[] cl : clouds) { cl[0] = rng.nextFloat() * 1400; cl[1] = 70 + rng.nextFloat() * 90; cl[2] = 0.6f + rng.nextFloat() * 0.7f; }
    }

    void startLoop() { if (!running) { running = true; lastNanos = 0; Choreographer.getInstance().postFrameCallback(this); } }
    void stopLoop() { running = false; Choreographer.getInstance().removeFrameCallback(this); }

    @Override public void doFrame(long nanos) {
        if (!running) return;
        double dt = lastNanos == 0 ? 1 / 60.0 : Math.min(0.05, (nanos - lastNanos) / 1e9);
        lastNanos = nanos;
        game.step(dt);
        frameDt = (float) dt;
        invalidate();
        Choreographer.getInstance().postFrameCallback(this);
    }

    float frameDt = 1 / 60f;

    void pop(String s, int color) { pops.add(new Object[]{s, color, 1.2f}); if (pops.size() > 3) pops.remove(0); }
    void crashFlash() { flash = 0.5f; shake = 0.5f; }

    // ------------------------------------------------------------ helpers
    void col(int c) { p.setColor(c); p.setStyle(Paint.Style.FILL); }
    static int rgb(int r, int g, int b) { return 0xFF000000 | (r << 16) | (g << 8) | b; }
    static int darker(int c, float f) {
        return rgb((int) (((c >> 16) & 255) * f), (int) (((c >> 8) & 255) * f), (int) ((c & 255) * f));
    }
    static int lighter(int c) {
        return rgb(Math.min(255, (int) (((c >> 16) & 255) * 1.25 + 30)), Math.min(255, (int) (((c >> 8) & 255) * 1.25 + 30)),
            Math.min(255, (int) ((c & 255) * 1.25 + 30)));
    }
    void poly(Canvas c, int color, float... xy) {
        path.reset();
        path.moveTo(xy[0], xy[1]);
        for (int i = 2; i < xy.length; i += 2) path.lineTo(xy[i], xy[i + 1]);
        path.close();
        col(color);
        c.drawPath(path, p);
    }
    void rect(Canvas c, int color, float x, float y, float w, float h) { col(color); c.drawRect(x, y, x + w, y + h, p); }
    void rrect(Canvas c, int color, float x, float y, float w, float h, float r) {
        col(color); rf.set(x, y, x + w, y + h); c.drawRoundRect(rf, r, r, p);
    }
    void circle(Canvas c, int color, float x, float y, float r) { col(color); c.drawCircle(x, y, Math.max(1, r), p); }
    void oval(Canvas c, int color, float x, float y, float w, float h) { col(color); rf.set(x, y, x + w, y + h); c.drawOval(rf, p); }
    void line(Canvas c, int color, float x1, float y1, float x2, float y2, float w) {
        p.setColor(color); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(Math.max(1, w)); p.setStrokeCap(Paint.Cap.ROUND);
        c.drawLine(x1, y1, x2, y2, p);
    }
    void label(Canvas c, String s, float size, int color, float x, float y, Paint.Align align) {
        text.setTextSize(size);
        text.setTextAlign(align);
        text.setColor(0xFF000000);
        c.drawText(s, x + 2, y + 2, text);
        text.setColor(color);
        c.drawText(s, x, y, text);
    }
    void panel(Canvas c, float x, float y, float w, float h, int alpha) {
        col((alpha << 24));
        rf.set(x, y, x + w, y + h);
        c.drawRoundRect(rf, 10, 10, p);
        p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(2); p.setColor(0xFFFFFFFF);
        c.drawRoundRect(rf, 10, 10, p);
    }
    List<String> wrap(String msg, float size, float width) {
        text.setTextSize(size);
        List<String> out = new ArrayList<>();
        StringBuilder line = new StringBuilder();
        for (String w : msg.split(" ")) {
            String test = line.length() == 0 ? w : line + " " + w;
            if (text.measureText(test) > width && line.length() > 0) { out.add(line.toString()); line = new StringBuilder(w); }
            else line = new StringBuilder(test);
        }
        if (line.length() > 0) out.add(line.toString());
        return out;
    }

    // ------------------------------------------------------------ drawing
    @Override protected void onDraw(Canvas c) {
        if (getWidth() <= 0 || getHeight() <= 0) return;
        // Wide screen: the picture fills the height. Tall screen: it fills the width,
        // and sits at the top with the menus and buttons below it.
        boolean tall = getHeight() > getWidth();
        float scale = tall ? getWidth() / 960f : getHeight() / 540f;
        vw = getWidth() / scale;
        vh = Math.min(getHeight() / scale, tall ? 1000f : 540f);
        horizon = vh * 0.42f;
        focal = (vh - horizon + 60) * 1.1f / CAM_H;
        if (tall) { c.drawColor(0xFF000000); c.clipRect(0, 0, getWidth(), vh * scale); }
        c.save();
        if (shake > 0) { shake -= frameDt; c.translate(rng.nextInt(17) - 8, rng.nextInt(17) - 8); }
        c.scale(scale, scale);
        Game g = game;
        String st = g.state;
        boolean inStage = !st.equals("menu");
        if (inStage) {
            boolean night = g.stageI == Data.STAGES.length - 1;
            scene(c, g.carZ, g.carX, night, Data.THEME[g.stageI], true);
            Data.Vehicle v = g.vehicle();
            vehicle(c, v, vw / 2, vh - 70, g.steerVis, g.braking, g.g.engineOn && !st.equals("paused"), night, g.g.inCar);
            effects(c, v);
            hud(c);
        } else {
            menuZ += frameDt * 9;
            scene(c, menuZ, 0, false, "forest", false);
            Data.Vehicle v = shownVehicle != null ? shownVehicle : g.vehicle();
            vehicle(c, v, vw / 2, vh - 70, 0, false, false, false, true);
        }
        if (flash > 0) {
            col(((int) (160 * flash / 0.5f) << 24) | 0xFF1E1E);
            c.drawRect(0, 0, vw, vh, p);
            flash -= frameDt;
        }
        for (int i = pops.size() - 1, n = 0; i >= 0; i--, n++) {
            Object[] o = pops.get(i);
            float t = (Float) o[2] - frameDt;
            o[2] = t;
            if (t <= 0) { pops.remove(i); continue; }
            if (st.equals("driving")) label(c, (String) o[0], 52, (Integer) o[1], vw / 2, vh / 2 - 50 - n * 56 - (1.2f - t) * 40, Paint.Align.CENTER);
        }
        if (st.equals("countdown")) {
            int n = 3 - g.cdBeeps;
            label(c, n > 0 ? Integer.toString(n) : "GO!", 130, Game.YELLOW, vw / 2, vh / 2 + 10, Paint.Align.CENTER);
        } else if (st.equals("driving") && g.g.time < 0.8) {
            label(c, "GO!", 130, Game.YELLOW, vw / 2, vh / 2 + 10, Paint.Align.CENTER);
        } else if (st.equals("paused")) {
            label(c, "Paused", 110, 0xFFFFFFFF, vw / 2, vh / 2, Paint.Align.CENTER);
        }
        if (inStage) speechBar(c);
        c.restore();
    }

    void scene(Canvas c, double z, double carX, boolean night, String theme, boolean withObjects) {
        Game g = game;
        int skyTop = night ? rgb(4, 6, 22) : rgb(70, 130, 220), skyBot = night ? rgb(24, 30, 72) : rgb(185, 220, 250);
        for (int i = 0; i < 14; i++) {
            float t = i / 13f;
            int cc = rgb((int) (((skyTop >> 16) & 255) + (((skyBot >> 16) & 255) - ((skyTop >> 16) & 255)) * t),
                (int) (((skyTop >> 8) & 255) + (((skyBot >> 8) & 255) - ((skyTop >> 8) & 255)) * t),
                (int) ((skyTop & 255) + ((skyBot & 255) - (skyTop & 255)) * t));
            rect(c, cc, 0, i * horizon / 14, vw, horizon / 14 + 2);
        }
        if (night) {
            for (float[] s : stars) circle(c, rgb(230, 230, 255), s[0] * vw, s[1] * (horizon - 10), s[2]);
            circle(c, rgb(240, 240, 220), vw * 0.68f, 90, 26);
        } else {
            circle(c, rgb(255, 240, 170), vw * 0.68f, 90, 32);
            for (float[] cl : clouds) {
                cl[0] += frameDt * 7 * cl[2];
                if (cl[0] > vw + 120) cl[0] = -120;
                float k = cl[2];
                oval(c, rgb(248, 248, 252), cl[0] - 40 * k - 45 * k, cl[1], 90 * k, 34 * k);
                oval(c, rgb(248, 248, 252), cl[0] - 45 * k, cl[1] - 14 * k, 90 * k, 44 * k);
                oval(c, rgb(248, 248, 252), cl[0] + 36 * k - 40 * k, cl[1] + 2 * k, 80 * k, 30 * k);
            }
        }
        double bend = (withObjects ? g.curveAt(z + 60) : 0.6 * Math.sin((z + 60) / 90)) * 120;
        path.reset();
        path.moveTo(-200, horizon);
        for (float x = -200; x <= vw + 260; x += 40) path.lineTo((float) (x - bend * 0.3), (float) (horizon - 40 - 30 * Math.sin(x / 140)));
        path.lineTo(vw + 260, horizon);
        path.close();
        col(night ? rgb(26, 36, 64) : rgb(110, 155, 180));
        c.drawPath(path, p);
        if (theme.equals("city")) {
            Random r = new Random(11);
            float x = (float) (-((bend * 0.4) % 200)) - 200;
            while (x < vw + 100) {
                float w = 30 + r.nextInt(40), h = 40 + r.nextInt(85);
                rect(c, rgb(18, 20, 38), x, horizon - h, w, h);
                for (float wy = horizon - h + 6; wy < horizon - 6; wy += 10)
                    for (float wx = x + 5; wx < x + w - 6; wx += 9)
                        if (r.nextFloat() < 0.35f) rect(c, rgb(240, 210, 120), wx, wy, 4, 5);
                x += w + r.nextInt(8);
            }
        } else {
            path.reset();
            path.moveTo(-200, horizon);
            for (float x = -200; x <= vw + 260; x += 30) path.lineTo((float) (x - bend * 0.6), (float) (horizon - 14 - 18 * Math.sin(x / 90 + 1)));
            path.lineTo(vw + 260, horizon);
            path.close();
            col(night ? rgb(14, 28, 30) : rgb(58, 118, 78));
            c.drawPath(path, p);
        }
        int grassA = night ? rgb(16, 52, 26) : rgb(44, 155, 64), grassB = night ? rgb(12, 44, 21) : rgb(36, 136, 54);
        int roadA = night ? rgb(58, 58, 66) : rgb(108, 108, 114), roadB = night ? rgb(52, 52, 60) : rgb(100, 100, 106);
        int rumA = night ? rgb(150, 30, 30) : rgb(215, 40, 40), rumB = night ? rgb(175, 175, 175) : rgb(242, 242, 242);
        int lineC = night ? rgb(230, 230, 160) : rgb(245, 245, 245);
        rect(c, grassA, 0, horizon, vw, vh - horizon);

        final int N = 64;
        final float D = 140f, near = 1.1f;
        float[] py = new float[N + 1], px = new float[N + 1], ph = new float[N + 1], psc = new float[N + 1], pd = new float[N + 1];
        double dx = 0, ddx = 0, prev = near;
        for (int i = 0; i <= N; i++) {
            double d = near + (D - near) * Math.pow((double) i / N, 1.6), step = d - prev;
            prev = d;
            double cv = withObjects ? g.curveAt(z + d) : 0.6 * Math.sin((z + d) / 90);
            ddx += cv * 0.012 * step;
            dx += ddx * step;
            float sc = (float) (focal / d);
            py[i] = horizon + CAM_H * sc;
            px[i] = (float) (vw / 2 + (dx - carX * ROAD_HALF) * sc);
            ph[i] = ROAD_HALF * sc;
            psc[i] = sc;
            pd[i] = (float) d;
        }
        for (int i = N - 1; i >= 0; i--) {
            float ay = py[i], ax = px[i], ah = ph[i], as = psc[i];
            float by = py[i + 1], bx = px[i + 1], bh = ph[i + 1], bs = psc[i + 1];
            int stripe = (int) ((z + pd[i]) / 6) % 2;
            if (stripe == 1) rect(c, grassB, 0, by, vw, ay - by + 1);
            float ra = 0.5f * as, rb = 0.5f * bs;
            poly(c, stripe == 0 ? rumA : rumB, ax - ah, ay, ax - ah - ra, ay, bx - bh - rb, by, bx - bh, by);
            poly(c, stripe == 0 ? rumA : rumB, ax + ah, ay, ax + ah + ra, ay, bx + bh + rb, by, bx + bh, by);
            poly(c, stripe == 0 ? roadA : roadB, ax - ah, ay, ax + ah, ay, bx + bh, by, bx - bh, by);
            float la = 0.12f * as, lb = 0.12f * bs, ea = ah * 0.95f, eb = bh * 0.95f;
            poly(c, lineC, ax - ea, ay, ax - ea + la, ay, bx - eb + lb, by, bx - eb, by);
            poly(c, lineC, ax + ea, ay, ax + ea - la, ay, bx + eb - lb, by, bx + eb, by);
            if (stripe == 0) poly(c, lineC, ax - la / 2, ay, ax + la / 2, ay, bx + lb / 2, by, bx - lb / 2, by);
        }
        final float[] P = new float[3];
        Projector proj = (dist, x) -> {
            for (int i = 0; i < N; i++) {
                if (pd[i] <= dist && dist < pd[i + 1]) {
                    float t = (dist - pd[i]) / (pd[i + 1] - pd[i]);
                    float sc = psc[i] + (psc[i + 1] - psc[i]) * t;
                    P[0] = px[i] + (px[i + 1] - px[i]) * t + x * ROAD_HALF * sc;
                    P[1] = py[i] + (py[i + 1] - py[i]) * t;
                    P[2] = sc;
                    return true;
                }
            }
            return false;
        };

        // scenery along the road
        String[] kinds;
        float density;
        switch (theme) {
            case "meadow": density = 0.55f; kinds = new String[]{"bush", "bush", "flowers", "flowers", "tree"}; break;
            case "farm": density = 0.65f; kinds = new String[]{"fence", "fence", "hay", "tree", "barn"}; break;
            case "works": density = 0.7f; kinds = new String[]{"barrier", "barrier", "worksign", "bush"}; break;
            case "city": density = 0.8f; kinds = new String[]{"lamp", "lamp", "building", "building"}; break;
            default: density = 0.85f; kinds = new String[]{"tree", "pine", "pine", "bush"};
        }
        List<Object[]> things = new ArrayList<>();
        int spacing = 16;
        for (long k = (long) (z / spacing) + 1; k <= (long) ((z + D) / spacing); k++) {
            for (int side = -1; side <= 1; side += 2) {
                Random r = new Random(k * 7919 + side * 104729L + theme.length() * 31L);
                if (r.nextFloat() > density) continue;
                String kind = kinds[r.nextInt(kinds.length)];
                float lo = 1.8f, hi = 3.6f;
                if (kind.equals("lamp") || kind.equals("fence") || kind.equals("barrier")) { lo = 1.4f; hi = 1.6f; }
                else if (kind.equals("worksign")) { lo = 1.5f; hi = 1.7f; }
                else if (kind.equals("building") || kind.equals("barn")) { lo = 3.2f; hi = 5f; }
                float d = (float) (k * spacing + r.nextFloat() * spacing * 0.5 - z);
                things.add(new Object[]{d, side * (lo + r.nextFloat() * (hi - lo)), kind, r.nextFloat(), side});
            }
        }
        if (withObjects) for (Game.Seg s : g.road) {
            float d = (float) (s.start - 70 - z);
            if (d > near && d < D) {
                int side = s.curve > 0 ? 1 : -1;
                things.add(new Object[]{d, side * 1.5f, s.curve > 0 ? "curve_right" : "curve_left", 0f, side});
            }
        }
        Collections.sort(things, (o1, o2) -> Float.compare((Float) o2[0], (Float) o1[0]));
        for (Object[] t : things) {
            float d = (Float) t[0];
            if (d > near && d < D && proj.at(d, (Float) t[1])) scenery(c, (String) t[2], P[0], P[1], P[2], (Float) t[3], night, (Integer) t[4]);
        }
        if (night) {
            for (int i = 0; i < 12; i++) {
                float t0 = i / 12f, t1 = (i + 1) / 12f;
                float y0 = vh - 110 + (horizon + 40 - (vh - 110)) * t0, y1 = vh - 110 + (horizon + 40 - (vh - 110)) * t1;
                float w0 = 80 + 220 * t0, w1 = 80 + 220 * t1;
                poly(c, ((int) (60 * Math.pow(1 - t0, 1.5)) << 24) | 0xFFF0BE, vw / 2 - w0, y0, vw / 2 + w0, y0, vw / 2 + w1, y1, vw / 2 - w1, y1);
            }
        }
        if (!withObjects) return;

        double finish = g.stage.len - z;
        if (finish * 0.6 > near && finish * 0.6 < D && proj.at((float) (finish * 0.6), 0)) {
            float cx = P[0], y = P[1], sc = P[2], half = ROAD_HALF * sc, h = Math.max(2, 0.5f * sc);
            for (int k = 0; k < 10; k++)
                for (int row = 0; row < 2; row++)
                    rect(c, (k + row) % 2 == 1 ? rgb(245, 245, 245) : rgb(20, 20, 20), cx - half + 2 * half * k / 10, y - h * (row + 1), 2 * half / 10 + 1, h + 1);
        }
        float pulse = (float) (0.5 + 0.5 * Math.sin(g.now * 6));
        List<Game.Obj> obs = new ArrayList<>(g.objects);
        Collections.sort(obs, (o1, o2) -> Double.compare(o2.z, o1.z));
        for (Game.Obj ob : obs) {
            float dist = (float) ((ob.z - z) * 0.6);
            if (ob.done || dist <= near || dist >= D || !proj.at(dist, (float) ob.x)) continue;
            float x = P[0], y = P[1], sc = Math.min(P[2] * 1.8f, 90);
            switch (ob.type) {
                case "coin": {
                    float r = Math.max(2, 0.35f * sc), cy = y - 0.7f * sc;
                    circle(c, rgb(200, 150, 10), x, cy, r);
                    circle(c, Game.YELLOW, x, cy, r * 0.75f);
                    if (r > 6) circle(c, rgb(255, 250, 200), x - r * 0.3f, cy - r * 0.3f, r / 4);
                    break;
                }
                case "cone": {
                    float h = 0.75f * sc, w = 0.28f * sc;
                    poly(c, Game.ORANGE, x - w, y, x + w, y, x, y - h);
                    poly(c, rgb(250, 250, 250), x - w * 0.55f, y - h * 0.45f, x + w * 0.55f, y - h * 0.45f, x + w * 0.35f, y - h * 0.62f, x - w * 0.35f, y - h * 0.62f);
                    rect(c, rgb(200, 90, 10), x - w * 1.25f, y - 0.06f * sc, w * 2.5f, 0.08f * sc + 1);
                    break;
                }
                case "puppy":
                    if (!ob.state.equals("waiting")) puppy(c, x, y, Math.min(P[2] * 2.4f, 200), ob.dir, g.now, !ob.state.equals("sit"), ob.colour);
                    break;
                default: {
                    float r = 0.32f * sc * (0.9f + 0.2f * pulse), cy = y - 0.8f * sc;
                    poly(c, Game.CYAN, x, cy - r, x + r, cy, x, cy + r, x - r, cy);
                    p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(Math.max(1, r / 6)); p.setColor(0xFFFFFFFF);
                    c.drawPath(path, p);
                }
            }
        }
    }

    interface Projector { boolean at(float dist, float x); }

    void scenery(Canvas c, String kind, float x, float y, float sc, float r, boolean night, int side) {
        float m = sc;
        if (m < 0.6f) return;
        float sh = night ? 0.55f : 1f;
        switch (kind) {
            case "tree": {
                rect(c, darker(rgb(110, 75, 40), sh), x - 0.2f * m, y - 2.2f * m, 0.4f * m + 1, 2.2f * m);
                int gcol = darker(rgb(40 + (int) (40 * r), 130 + (int) (40 * r), 50), sh);
                circle(c, gcol, x - 0.8f * m, y - 3f * m, 1.3f * m);
                circle(c, gcol, x + 0.8f * m, y - 3f * m, 1.3f * m);
                circle(c, gcol, x, y - 4f * m, 1.5f * m);
                circle(c, lighter(gcol), x - 0.4f * m, y - 4.4f * m, 0.6f * m);
                break;
            }
            case "pine": {
                rect(c, darker(rgb(100, 70, 40), sh), x - 0.15f * m, y - 1.2f * m, 0.3f * m + 1, 1.2f * m);
                int gcol = darker(rgb(25, 100 + (int) (30 * r), 50), sh);
                poly(c, gcol, x - 1.6f * m, y - 1f * m, x + 1.6f * m, y - 1f * m, x, y - 3.6f * m);
                poly(c, gcol, x - 1.2f * m, y - 2.4f * m, x + 1.2f * m, y - 2.4f * m, x, y - 4.8f * m);
                poly(c, gcol, x - 0.8f * m, y - 3.8f * m, x + 0.8f * m, y - 3.8f * m, x, y - 6f * m);
                break;
            }
            case "bush": case "flowers": {
                int gcol = darker(rgb(50, 140 + (int) (30 * r), 55), sh);
                circle(c, gcol, x - 0.4f * m, y - 0.5f * m, 0.6f * m);
                circle(c, gcol, x + 0.4f * m, y - 0.55f * m, 0.7f * m);
                if (kind.equals("flowers") && m > 4) {
                    int[] fc = {rgb(240, 80, 120), rgb(250, 230, 70), rgb(250, 250, 250)};
                    for (int i = 0; i < 3; i++) circle(c, darker(fc[i], sh), x + (-0.5f + 0.5f * i) * m, y - (0.9f + 0.2f * (i % 2)) * m, 0.15f * m);
                }
                break;
            }
            case "fence": {
                int wood = darker(rgb(150, 110, 65), sh);
                rect(c, wood, x - 0.08f * m, y - 1.2f * m, 0.16f * m + 1, 1.2f * m);
                rect(c, wood, x - m, y - 0.95f * m, 2 * m, 0.12f * m + 1);
                rect(c, wood, x - m, y - 0.55f * m, 2 * m, 0.12f * m + 1);
                break;
            }
            case "hay":
                circle(c, darker(rgb(215, 175, 80), sh), x, y - 0.8f * m, 0.8f * m);
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(Math.max(1, 0.08f * m)); p.setColor(darker(rgb(170, 130, 50), sh));
                c.drawCircle(x, y - 0.8f * m, Math.max(1, 0.45f * m), p);
                break;
            case "barn":
                rect(c, darker(rgb(170, 40, 35), sh), x - 3 * m, y - 4 * m, 6 * m, 4 * m);
                poly(c, darker(rgb(90, 30, 30), sh), x - 3.3f * m, y - 4 * m, x + 3.3f * m, y - 4 * m, x, y - 6 * m);
                line(c, rgb(235, 235, 235), x - m, y - 2.6f * m, x + m, y, 0.12f * m);
                line(c, rgb(235, 235, 235), x + m, y - 2.6f * m, x - m, y, 0.12f * m);
                break;
            case "barrier": {
                int legs = darker(rgb(90, 90, 90), sh);
                rect(c, legs, x - 0.9f * m, y - m, 0.1f * m + 1, m);
                rect(c, legs, x + 0.8f * m, y - m, 0.1f * m + 1, m);
                float bx = x - m, by = y - 1.1f * m, bw = 2 * m, bh = 0.4f * m;
                rect(c, darker(rgb(255, 120, 20), sh), bx, by, bw, bh);
                if (bw > 12) for (int i = 0; i < 4; i++) {
                    float sx = bx + bw * i / 4;
                    poly(c, darker(rgb(250, 250, 250), sh), sx, by + bh, sx + bw / 8, by + bh, sx + bw / 4, by, sx + bw / 8, by);
                }
                break;
            }
            case "worksign": case "curve_left": case "curve_right": {
                rect(c, darker(rgb(120, 120, 120), sh), x - 0.05f * m, y - 2f * m, 0.1f * m + 1, 2f * m);
                float cy = y - 2.3f * m, s = kind.equals("worksign") ? 0.6f : 0.7f;
                int fill = kind.equals("worksign") ? rgb(255, 140, 20) : rgb(250, 210, 30);
                poly(c, darker(fill, sh), x, cy - s * m, x + s * m, cy, x, cy + s * m, x - s * m, cy);
                if (m > 5) {
                    if (kind.equals("worksign")) {
                        rect(c, rgb(20, 20, 20), x - 0.06f * m, cy - 0.35f * m, 0.12f * m + 1, 0.4f * m);
                        circle(c, rgb(20, 20, 20), x, cy + 0.2f * m, 0.07f * m);
                    } else {
                        float d = kind.equals("curve_left") ? -1 : 1;
                        poly(c, rgb(20, 20, 20), x - d * 0.3f * m, cy - 0.3f * m, x + d * 0.25f * m, cy, x - d * 0.3f * m, cy + 0.3f * m, x - d * 0.1f * m, cy);
                    }
                }
                break;
            }
            case "lamp": {
                int pole = rgb(120, 120, 130);
                rect(c, pole, x - 0.08f * m, y - 7 * m, 0.16f * m + 1, 7 * m);
                float lx = x - side * 1.5f * m, ly = y - 7f * m;
                line(c, pole, x, y - 7 * m, lx, ly - 0.2f * m, 0.12f * m);
                if (night) circle(c, 0x55FFE696, lx, ly, 0.9f * m);
                circle(c, night ? rgb(255, 245, 190) : rgb(200, 200, 190), lx, ly, 0.3f * m);
                break;
            }
            case "building": {
                float h = 12 + 16 * r, bx = x - 4 * m, by = y - h * m, bw = 8 * m, bh = h * m;
                rect(c, night ? rgb(32, 34, 50) : rgb(150, 150, 160), bx, by, bw, bh);
                if (bw > 24) {
                    Random rr = new Random((long) (r * 10000));
                    int rows = (int) (h / 3);
                    for (int cx = 0; cx < 4; cx++)
                        for (int ry = 0; ry < rows; ry++)
                            if (rr.nextFloat() < (night ? 0.55f : 0.9f))
                                rect(c, night ? rgb(255, 220, 120) : rgb(90, 120, 160), bx + bw * (cx + 0.25f) / 4, by + bh * (ry + 0.25f) / rows, bw / 8, bh / rows * 0.45f);
                }
                break;
            }
            default: break;
        }
    }

    void puppy(Canvas c, float x, float y, float m, int facing, double now, boolean runningPup, int colour) {
        if (m < 3) return;
        int dark = darker(colour, 0.6f);
        double legs = runningPup ? Math.sin(now * 22) : 0;
        float[] lxs = {-0.22f, -0.12f, 0.12f, 0.22f};
        for (int i = 0; i < 4; i++) {
            float swing = (float) (legs * (i % 2 == 1 ? 1 : -1) * 0.08);
            line(c, dark, x + facing * lxs[i] * m, y - 0.25f * m, x + facing * (lxs[i] + swing) * m, y, 0.06f * m);
        }
        oval(c, colour, x - 0.3f * m, y - 0.46f * m, 0.6f * m, 0.28f * m);
        double wag = Math.sin(now * (runningPup ? 10 : 18)) * 0.5;
        float tx = x - facing * 0.3f * m, ty = y - 0.38f * m;
        line(c, colour, tx, ty, tx - facing * 0.18f * m, (float) (ty - 0.18f * m + wag * 0.1f * m), 0.05f * m);
        float hx = x + facing * 0.33f * m, hy = y - 0.52f * m;
        circle(c, colour, hx, hy, 0.15f * m);
        circle(c, colour, hx + facing * 0.13f * m, hy + 0.04f * m, 0.08f * m);
        circle(c, rgb(20, 20, 20), hx + facing * 0.21f * m, hy + 0.02f * m, 0.035f * m);
        oval(c, dark, hx - facing * 0.05f * m - 0.06f * m, hy - 0.08f * m, 0.12f * m, 0.22f * m);
        circle(c, rgb(15, 15, 15), hx + facing * 0.07f * m, hy - 0.04f * m, 0.03f * m);
    }

    /** A vehicle from behind, drawn on a 280 by 170 grid with its bottom middle at (x, bottom). */
    void vehicle(Canvas c, Data.Vehicle v, float x, float bottom, int steer, boolean braking, boolean engineOn, boolean night, boolean inside) {
        float k = 0.85f;
        c.save();
        c.translate(x + steer * 8, bottom);
        c.rotate(steer * 3);
        oval(c, 0x5F000000, -130 * k, -14 * k, 260 * k, 28 * k);
        c.scale(k, k);
        c.translate(-140, -168);
        int col = carColour(v.id), dark = darker(col, 0.7f), glass = rgb(40, 60, 92), tyre = rgb(18, 18, 20);
        int lamp = braking ? rgb(255, 45, 45) : (night ? rgb(200, 30, 30) : rgb(140, 22, 22));
        switch (v.id) {
            case "pickup":
                rrect(c, tyre, 24, 136, 50, 28, 6); rrect(c, tyre, 206, 136, 50, 28, 6);
                poly(c, dark, 72, 86, 208, 86, 194, 38, 86, 38);
                poly(c, glass, 84, 82, 196, 82, 184, 45, 96, 45);
                rrect(c, col, 18, 84, 244, 66, 8);
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(3); p.setColor(dark); rf.set(42, 96, 238, 136); c.drawRoundRect(rf, 4, 4, p);
                rrect(c, lamp, 22, 90, 16, 42, 3); rrect(c, lamp, 242, 90, 16, 42, 3);
                rect(c, rgb(245, 245, 245), 114, 138, 52, 14);
                rrect(c, rgb(150, 150, 155), 16, 148, 248, 10, 3);
                rrect(c, lighter(col), 24, 87, 232, 4, 2);
                break;
            case "electric":
                rrect(c, tyre, 40, 138, 42, 24, 5); rrect(c, tyre, 198, 138, 42, 24, 5);
                poly(c, rgb(205, 210, 220), 56, 98, 224, 98, 196, 48, 84, 48);
                poly(c, glass, 68, 93, 212, 93, 190, 55, 90, 55);
                rrect(c, col, 28, 94, 224, 56, 24);
                rrect(c, lamp, 40, 106, 200, 9, 4);
                rrect(c, rgb(60, 140, 255), 128, 124, 24, 10, 3);
                rrect(c, rgb(90, 90, 100), 34, 142, 212, 8, 4);
                rrect(c, rgb(255, 255, 255), 52, 97, 176, 3, 2);
                break;
            case "sports":
                rrect(c, tyre, 34, 140, 52, 22, 5); rrect(c, tyre, 194, 140, 52, 22, 5);
                poly(c, dark, 82, 112, 198, 112, 178, 76, 102, 76);
                poly(c, glass, 92, 108, 188, 108, 172, 82, 108, 82);
                rrect(c, col, 20, 108, 240, 44, 18);
                rrect(c, rgb(25, 25, 25), 28, 90, 224, 8, 3);
                rect(c, rgb(25, 25, 25), 60, 96, 8, 14); rect(c, rgb(25, 25, 25), 212, 96, 8, 14);
                rrect(c, lamp, 30, 118, 62, 10, 4); rrect(c, lamp, 188, 118, 62, 10, 4);
                circle(c, rgb(150, 150, 155), 122, 150, 7); circle(c, rgb(30, 30, 30), 122, 150, 4);
                circle(c, rgb(150, 150, 155), 158, 150, 7); circle(c, rgb(30, 30, 30), 158, 150, 4);
                rrect(c, lighter(col), 40, 111, 200, 3, 2);
                break;
            case "motorcycle":
                oval(c, tyre, 118, 112, 44, 54);
                rrect(c, rgb(60, 60, 66), 112, 104, 56, 14, 6);
                line(c, rgb(170, 170, 175), 78, 76, 202, 76, 5);
                rrect(c, rgb(60, 60, 170), 108, 52, 64, 58, 14);
                line(c, rgb(60, 60, 170), 112, 70, 86, 78, 10);
                line(c, rgb(60, 60, 170), 168, 70, 194, 78, 10);
                circle(c, rgb(215, 35, 35), 140, 38, 22);
                rrect(c, rgb(30, 30, 40), 124, 32, 32, 10, 4);
                rrect(c, lamp, 126, 98, 28, 8, 3);
                rrect(c, rgb(150, 150, 155), 172, 128, 22, 8, 3);
                break;
            case "racecar":
                rrect(c, tyre, 16, 104, 64, 58, 8); rrect(c, tyre, 200, 104, 64, 58, 8);
                rrect(c, col, 94, 98, 92, 58, 10);
                poly(c, dark, 104, 100, 176, 100, 140, 62);
                rrect(c, rgb(25, 25, 25), 30, 66, 220, 14, 3);
                rect(c, col, 26, 54, 10, 38); rect(c, col, 244, 54, 10, 38);
                rrect(c, rgb(255, 255, 255), 118, 112, 44, 20, 4);
                rrect(c, lamp, 130, 140, 20, 8, 2);
                break;
            default:
                rrect(c, tyre, 40, 138, 42, 24, 5); rrect(c, tyre, 198, 138, 42, 24, 5);
                poly(c, dark, 62, 96, 218, 96, 198, 46, 82, 46);
                poly(c, glass, 74, 91, 206, 91, 190, 53, 90, 53);
                rrect(c, col, 30, 94, 220, 56, 14);
                rrect(c, lamp, 38, 104, 42, 16, 4); rrect(c, lamp, 200, 104, 42, 16, 4);
                rect(c, rgb(245, 245, 245), 114, 120, 52, 16);
                rrect(c, rgb(55, 55, 60), 32, 140, 216, 10, 4);
                rrect(c, lighter(col), 44, 97, 192, 4, 2);
        }
        float[][] ex = exhaust(v.id);
        c.restore();
        // exhaust puffs, in screen space
        float left = x + steer * 8 - 140 * k, top = bottom - 168 * k;
        carLeft = left; carTop = top; carW = 280 * k; carH = 168 * k;
        if (engineOn && !v.electric) {
            puffT -= frameDt;
            if (puffT <= 0) {
                puffT = 0.12f;
                for (float[] e : ex) puffs.add(new float[]{left + e[0] * k, top + e[1] * k, 4, 1});
            }
        }
        for (int i = puffs.size() - 1; i >= 0; i--) {
            float[] pf = puffs.get(i);
            pf[0] += (rng.nextFloat() * 20 - 10) * frameDt;
            pf[1] += 18 * frameDt;
            pf[2] += 14 * frameDt;
            pf[3] -= frameDt * 1.3f;
            if (pf[3] <= 0) { puffs.remove(i); continue; }
            int gcol = (int) (120 + 100 * (1 - pf[3]));
            circle(c, rgb(gcol, gcol, gcol), pf[0], pf[1], pf[2]);
        }
        if (!inside) {
            float px = left - 40, py = bottom;
            line(c, rgb(40, 40, 60), px - 8, py, px - 4, py - 40, 7);
            line(c, rgb(40, 40, 60), px + 8, py, px + 4, py - 40, 7);
            rrect(c, rgb(50, 120, 205), px - 14, py - 88, 28, 52, 8);
            circle(c, rgb(232, 192, 152), px, py - 102, 15);
        }
    }

    float carLeft, carTop, carW, carH;

    static int carColour(String id) {
        switch (id) {
            case "pickup": return rgb(40, 90, 195);
            case "electric": return rgb(236, 236, 242);
            case "sports": return rgb(246, 200, 30);
            case "motorcycle": return rgb(32, 32, 38);
            case "racecar": return rgb(30, 170, 82);
            default: return rgb(205, 45, 45);
        }
    }

    static float[][] exhaust(String id) {
        switch (id) {
            case "pickup": return new float[][]{{62, 156}};
            case "sports": return new float[][]{{122, 152}, {158, 152}};
            case "motorcycle": return new float[][]{{178, 138}};
            case "racecar": return new float[][]{{140, 152}};
            case "electric": return new float[0][];
            default: return new float[][]{{80, 152}};
        }
    }

    void effects(Canvas c, Data.Vehicle v) {
        Game.Run g = game.g;
        float k = carW / 280f;
        if (g.turbo > 0) {
            for (float[] e : exhaust(v.id)) {
                float fx = carLeft + e[0] * k, fy = carTop + e[1] * k, ln = 18 + rng.nextFloat() * 16;
                poly(c, rgb(255, 150, 30), fx - 8, fy, fx + 8, fy, fx, fy + ln);
                poly(c, rgb(255, 240, 120), fx - 4, fy, fx + 4, fy, fx, fy + ln * 0.6f);
            }
            Random r = new Random((long) (game.now * 20));
            for (int i = 0; i < 14; i++) {
                int side = r.nextBoolean() ? 1 : -1;
                double ang = -0.5 + r.nextDouble() * 1.4;
                float r1 = 300 + r.nextFloat() * 80, r2 = 440 + r.nextFloat() * 120, cx = vw / 2, cy = horizon + 30;
                line(c, 0xFFFFFFFF, (float) (cx + side * Math.cos(ang) * r1), (float) (cy + Math.sin(ang) * r1 * 0.5),
                    (float) (cx + side * Math.cos(ang) * r2), (float) (cy + Math.sin(ang) * r2 * 0.5), 2);
            }
        }
        if (g.magnet > 0) {
            float kk = (float) (0.5 + 0.5 * Math.sin(game.now * 8));
            p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(3); p.setColor(Game.YELLOW);
            rf.set(carLeft - 30 - 15 * kk, carTop - 20 - 10 * kk, carLeft + carW + 30 + 15 * kk, carTop + carH + 20 + 10 * kk);
            c.drawOval(rf, p);
        }
        if (g.shield) {
            rf.set(carLeft - 25, carTop - 18, carLeft + carW + 25, carTop + carH + 18);
            col(0x375AE6FF);
            c.drawOval(rf, p);
            p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(4); p.setColor(0xC896F5FF);
            c.drawOval(rf, p);
        }
    }

    void hud(Canvas c) {
        Game g = game;
        Game.Run r = g.g;
        panel(c, -4, -4, vw + 8, 62, 150);
        label(c, Long.toString(Math.round(g.carSpeed * 3.6)), 52, 0xFFFFFFFF, 14, 46, Paint.Align.LEFT);
        label(c, "km/h", 22, rgb(200, 200, 200), 96, 30, Paint.Align.LEFT);
        label(c, "Gear " + (g.vehicle().electric ? "E" : Integer.toString(r.gear + 1)), 22, rgb(200, 200, 200), 96, 52, Paint.Align.LEFT);
        label(c, "Stage " + (g.stageI + 1) + ": " + g.stage.name, 30, Game.YELLOW, vw / 2, 26, Paint.Align.CENTER);
        float frac = (float) Game.clamp(g.carZ / g.stage.len, 0, 1);
        rrect(c, rgb(70, 70, 70), vw / 2 - 160, 36, 320, 12, 6);
        rrect(c, rgb(90, 220, 110), vw / 2 - 160, 36, Math.max(12, 320 * frac), 12, 6);
        label(c, "Cash " + g.cash, 30, rgb(120, 255, 140), vw - 250, 26, Paint.Align.LEFT);
        String info = "Coins " + r.coins + "  Pups " + r.puppies + (g.stage.cones > 0 ? "  Cones " + r.cones : "")
            + (g.timeLimit > 0 ? "  " + Math.max(0, Math.round(g.timeLimit - r.time)) + "s" : "");
        label(c, info, 20, 0xFFFFFFFF, vw - 250, 50, Paint.Align.LEFT);
        float y = 84;
        if (r.magnet > 0) { label(c, "Magnet " + (int) Math.ceil(r.magnet) + "s", 22, Game.CYAN, vw - 250, y, Paint.Align.LEFT); y += 26; }
        if (r.turbo > 0) { label(c, "Turbo " + (int) Math.ceil(r.turbo) + "s", 22, Game.CYAN, vw - 250, y, Paint.Align.LEFT); y += 26; }
        if (r.autopilot > 0) { label(c, "Autopilot " + (int) Math.ceil(r.autopilot) + "s", 22, Game.CYAN, vw - 250, y, Paint.Align.LEFT); y += 26; }
        if (r.shield) label(c, "Shield", 22, Game.CYAN, vw - 250, y, Paint.Align.LEFT);
        String status = null;
        if (!r.inCar) status = "Outside: press Get in";
        else if (!r.engineOn) status = "Engine off: press Engine";
        else if (g.state.equals("ready")) status = "Press Start race";
        if (status != null) label(c, status, 32, Game.YELLOW, 16, 96, Paint.Align.LEFT);
        if (g.state.equals("result")) {
            float bx = 80, by = 76, bw = vw - 160, bh = 300;
            panel(c, bx, by, bw, bh, 205);
            label(c, g.resultOk ? "Stage complete!" : "Stage not passed", 48, g.resultOk ? rgb(120, 255, 140) : rgb(255, 140, 120), vw / 2, by + 52, Paint.Align.CENTER);
            float ly = by + 92;
            List<String> lines = wrap(g.lastSaid, 22, bw - 40);
            for (int i = 0; i < Math.min(8, lines.size()); i++) { label(c, lines.get(i), 22, 0xFFFFFFFF, bx + 20, ly, Paint.Align.LEFT); ly += 26; }
        }
    }

    void speechBar(Canvas c) {
        String msg = game.lastSaid;
        if (msg == null || msg.isEmpty() || game.state.equals("result")) return;
        List<String> lines = wrap(msg, 20, vw - 40);
        int n = Math.min(2, lines.size());
        float h = 12 + 24 * n, y = horizon + 6;
        panel(c, 6, y, vw - 12, h, 170);
        for (int i = 0; i < n; i++) label(c, lines.get(lines.size() - n + i), 20, 0xFFFFFFFF, 20, y + 26 + 24 * i, Paint.Align.LEFT);
    }
}
