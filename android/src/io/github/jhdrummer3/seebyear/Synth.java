package io.github.jhdrummer3.seebyear;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;

import java.util.ArrayList;
import java.util.Random;

/**
 * Every sound is made live, modelled on the real thing: engine firing pulses and gears,
 * tire roar and wind, rumble strip grooves 30 cm apart, gravel as thousands of tiny clicks.
 * 48,000 samples a second, 32-bit float stereo.
 */
final class Synth implements Runnable {
    static final int SR = 48000, BLOCK = 1024;
    static final double TWO_PI = Math.PI * 2;

    final Random rnd = new Random();
    volatile float master = 0.7f;
    volatile long clock;
    private AudioTrack track;
    private Thread thread;
    private volatile boolean running;

    final float[] low, breath, high, tire, windN, mid;
    final float[][] gravelG, rockG, thumpG, offG;
    final Engine engine;
    final NoiseLoop tires, wind, turbo, nitro;
    final ToneLoop whistle = new ToneLoop(), whine = new ToneLoop();   // turbocharger and supercharger
    final ToneLoop squealTone = new ToneLoop();
    NoiseLoop squeal;   // tires sliding
    final RivalVoice[] rivals = {new RivalVoice(), new RivalVoice(), new RivalVoice()};
    final Reverb reverb = new Reverb();
    /** Sounds made while this is set get no echo: steering cues, clicks and the power up sounds. */
    boolean dry;
    /** The room echo setting. */
    volatile boolean echo = true;
    static final float WET = 0.32f;
    final GrainVoice rumble, gravel, offroad;
    final ToneLoop edgeTone;
    private final ArrayList<Shot> shots = new ArrayList<>();
    private final ArrayList<Shot> pending = new ArrayList<>();

    Synth() {
        low = noise(20, 350, 1);
        breath = noise(40, 900, 3);
        high = noise(300, 7000, 4);
        tire = noise(80, 1500, 5);
        windN = noise(300, 5000, 6);
        mid = noise(900, 3000, 7);
        gravelG = gravelGrains(8);
        rockG = rockGrains(9);
        thumpG = grooveThumps(10);
        offG = new float[gravelG.length + rockG.length][];
        System.arraycopy(gravelG, 0, offG, 0, gravelG.length);
        System.arraycopy(rockG, 0, offG, gravelG.length, rockG.length);
        engine = new Engine();
        tires = new NoiseLoop(tire, 0, 0, 0);
        wind = new NoiseLoop(windN, 2, 0.35, 0.23);
        turbo = new NoiseLoop(high, 2, 0.3, 3.0);
        nitro = new NoiseLoop(high, 2, 0.25, 11.0);
        squeal = new NoiseLoop(noise(1100, 3200, 12), 2, 0.5, 13.0);
        rumble = new GrainVoice(thumpG, true);
        gravel = new GrainVoice(gravelG, false);
        offroad = new GrainVoice(offG, false);
        edgeTone = new ToneLoop();
    }

    // ------------------------------------------------------------ building blocks
    static final class Ramp {
        volatile double target;
        double cur;
        Ramp(double v) { cur = target = v; }
        boolean silent() { return cur == 0 && target == 0; }
    }

    static final class Biquad {
        double b0, b1, b2, a1, a2, x1, x2, y1, y2;
        Biquad(String type, double f, double q) {
            double w = TWO_PI * f / SR, cs = Math.cos(w), alpha = Math.sin(w) / (2 * q), a0;
            switch (type) {
                case "low": b0 = (1 - cs) / 2; b1 = 1 - cs; b2 = (1 - cs) / 2; break;
                case "high": b0 = (1 + cs) / 2; b1 = -(1 + cs); b2 = (1 + cs) / 2; break;
                default: b0 = alpha; b1 = 0; b2 = -alpha; break;
            }
            a0 = 1 + alpha; a1 = -2 * cs; a2 = 1 - alpha;
            b0 /= a0; b1 /= a0; b2 /= a0; a1 /= a0; a2 /= a0;
        }
        double step(double x) {
            double y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
            x2 = x1; x1 = x; y2 = y1; y1 = y;
            return y;
        }
    }

    /** Loopable band-limited noise. */
    static float[] noise(double lo, double hi, long seed) {
        int n = 1 << 17, fade = 4096;
        Random r = new Random(seed);
        double[] x = new double[n + fade];
        Biquad h1 = new Biquad("high", lo, 0.7), h2 = new Biquad("high", lo, 0.7);
        Biquad l1 = new Biquad("low", hi, 0.7), l2 = new Biquad("low", hi, 0.7);
        for (int i = 0; i < 2000; i++) l2.step(l1.step(h2.step(h1.step(r.nextGaussian()))));
        for (int i = 0; i < x.length; i++) x[i] = l2.step(l1.step(h2.step(h1.step(r.nextGaussian()))));
        float[] y = new float[n];
        double sum = 0;
        for (int i = 0; i < n; i++) {
            double v = x[i];
            if (i < fade) { double t = (double) i / fade; v = x[n + i] * (1 - t) + v * t; }
            y[i] = (float) v;
            sum += v * v;
        }
        double k = 0.3 / (Math.sqrt(sum / n) + 1e-9);
        for (int i = 0; i < n; i++) y[i] *= k;
        return y;
    }

    static float[] bandClick(int n, double centre, Random r) {
        Biquad b = new Biquad("band", centre, 1.2);
        float[] y = new float[n];
        double peak = 1e-9;
        for (int i = 0; i < n; i++) {
            double v = b.step(r.nextGaussian()) * Math.exp(-i / (n * 0.25));
            y[i] = (float) v;
            peak = Math.max(peak, Math.abs(v));
        }
        for (int i = 0; i < n; i++) y[i] /= peak;
        return y;
    }

    static float[][] gravelGrains(long seed) {
        Random r = new Random(seed);
        float[][] g = new float[40][];
        for (int k = 0; k < g.length; k++) {
            int n = (int) (SR * (0.002 + r.nextDouble() * 0.01));
            float[] c = bandClick(n, 1200 + r.nextDouble() * 4800, r);
            float a = (float) (0.25 + r.nextDouble() * 0.75);
            for (int i = 0; i < n; i++) c[i] *= a;
            g[k] = c;
        }
        return g;
    }

    static float[][] rockGrains(long seed) {
        Random r = new Random(seed);
        float[][] g = new float[12][];
        for (int k = 0; k < g.length; k++) {
            int n = (int) (SR * (0.03 + r.nextDouble() * 0.04));
            double f = 45 + r.nextDouble() * 65, a = 0.5 + r.nextDouble() * 0.5;
            float[] grit = bandClick(n, 400 + r.nextDouble() * 800, r);
            float[] y = new float[n];
            for (int i = 0; i < n; i++) {
                double t = (double) i / SR;
                y[i] = (float) ((Math.sin(TWO_PI * f * t) * Math.exp(-t / 0.015) + grit[i] * 0.4) * a);
            }
            g[k] = y;
        }
        return g;
    }

    static float[][] grooveThumps(long seed) {
        Random r = new Random(seed);
        float[][] g = new float[6][];
        for (int k = 0; k < g.length; k++) {
            int n = (int) (SR * 0.03);
            double f0 = 80 + r.nextDouble() * 20, ph = 0;
            float[] click = bandClick(n, 600, r);
            float[] y = new float[n];
            for (int i = 0; i < n; i++) {
                double t = (double) i / SR;
                ph += TWO_PI * (f0 - 900 * t) / SR;
                y[i] = (float) (Math.sin(ph) * Math.exp(-t / 0.008) + click[i] * Math.exp(-t / 0.002) * 0.5);
            }
            g[k] = y;
        }
        return g;
    }

    // ------------------------------------------------------------ voices
    final class Engine {
        static final int K = 120;
        volatile Data.Vehicle spec = Data.VEHICLES[0];
        final Ramp rpm = new Ramp(850), throttle = new Ramp(0), gain = new Ramp(0);
        double theta, ph2, ph3, ph4;
        int bpos;
        final double[] w = new double[K], wPrev = new double[K];

        void configure(Data.Vehicle v) {
            spec = v;
            rpm.target = v.electric ? 0 : v.idle;
        }

        void render(float[] mono, int n) {
            double g0 = gain.cur, g1 = gain.target;
            double r0 = rpm.cur, r1 = rpm.target;
            double t0 = throttle.cur, t1 = throttle.target;
            gain.cur = g1; rpm.cur = r1; throttle.cur = t1;
            if (g0 == 0 && g1 == 0) return;
            Data.Vehicle v = spec;
            if (v.electric) { electric(mono, n, r0, r1, t0, t1, g0, g1); return; }
            int cyl = v.cyl;
            double fCycle = r1 / 120, bright = 250 + t1 * 1600 + r1 * 0.12, norm = 0;
            int kmax = 0;
            for (int k = 1; k <= K; k++) {
                double fk = k * fCycle, wk;
                if (fk > 3200) { wk = 0; }
                else {
                    double base = (k % cyl == 0) ? 1.0 : v.uneven * Math.max(0, 1 + 0.35 * rnd.nextGaussian());
                    wk = base / Math.pow(Math.max((double) k / cyl, 0.5), 0.8) / (1 + Math.pow(fk / bright, 2));
                    if (v.res > 0) {   // the exhaust pipe rings at its own pitch, like a real muffler
                        double q = (fk - v.res) / (v.res * 0.45);
                        wk *= 1 + 1.6 * Math.exp(-q * q);
                    }
                    if (fk < 25) wk *= 0.3;
                }
                w[k - 1] = wk;
                norm += wk * wk;
            }
            norm = Math.sqrt(norm) * 2.5 + 1e-9;
            for (int k = 0; k < K; k++) {
                w[k] /= norm;
                if (w[k] != 0 || wPrev[k] != 0) kmax = k + 1;
            }
            for (int i = 0; i < n; i++) {
                double r = (double) i / n;
                double rpmI = r0 + (r1 - r0) * r;
                theta += TWO_PI * rpmI / 120 / SR;
                if (theta > TWO_PI) theta -= TWO_PI;
                double s = Math.sin(theta), c2 = 2 * Math.cos(theta), sPrev = 0, sCur = s, sum = 0;
                for (int k = 0; k < kmax; k++) {
                    sum += (wPrev[k] + (w[k] - wPrev[k]) * r) * sCur;
                    double sNext = c2 * sCur - sPrev;
                    sPrev = sCur;
                    sCur = sNext;
                }
                double pulse = (1 + Math.cos(cyl * theta)) * 0.5;
                pulse = pulse * pulse * pulse;
                double b = breath[bpos] * pulse * (0.15 + 0.5 * (t0 + (t1 - t0) * r));
                bpos = (bpos + 1) % breath.length;
                mono[i] += (float) ((sum + b * 0.6) * (g0 + (g1 - g0) * r));
            }
            System.arraycopy(w, 0, wPrev, 0, K);
        }

        private void electric(float[] mono, int n, double f0, double f1, double t0, double t1, double g0, double g1) {
            for (int i = 0; i < n; i++) {
                double r = (double) i / n, fr = f0 + (f1 - f0) * r;
                theta += TWO_PI * (60 + fr * 1700) / SR;
                ph2 += TWO_PI * (2400 + 300 * fr) / SR;
                ph3 += TWO_PI * 420 / SR;
                ph4 += TWO_PI * 420 * 1.017 / SR;
                if (theta > TWO_PI * 64) theta -= TWO_PI * 64;
                if (ph2 > TWO_PI) ph2 -= TWO_PI;
                if (ph3 > TWO_PI) ph3 -= TWO_PI;
                if (ph4 > TWO_PI) ph4 -= TWO_PI;
                double load = 0.4 + 0.6 * (t0 + (t1 - t0) * r);
                double whine = (0.6 * Math.sin(theta) + 0.25 * Math.sin(2 * theta) + 0.12 * Math.sin(3 * theta))
                    * load * Math.min(1, fr * 4) + 0.04 * Math.sin(ph2) * load;
                // Real electric cars hum softly at low speed so people can hear them.
                double hum = (Math.sin(ph3) + Math.sin(ph4)) * 0.15 * Math.max(0, Math.min(1, 1 - fr / 0.35));
                mono[i] += (float) ((whine + hum) * 0.45 * (g0 + (g1 - g0) * r));
            }
        }
    }

    static void panGains(double p, double[] out) {
        double a = (Math.max(-1, Math.min(1, p)) + 1) * Math.PI / 4;
        out[0] = Math.cos(a);
        out[1] = Math.sin(a);
    }

    final class NoiseLoop {
        final float[] buf;
        final int lfo;
        final double depth;
        volatile double lfoFreq;
        double lfoPhase;
        int pos;
        final Ramp gain = new Ramp(0), pan = new Ramp(0);
        final double[] pa = new double[2], pb = new double[2];

        NoiseLoop(float[] buf, int lfo, double depth, double lfoFreq) {
            this.buf = buf; this.lfo = lfo; this.depth = depth; this.lfoFreq = lfoFreq;
            pos = rnd.nextInt(buf.length);
        }

        void render(float[] L, float[] R, int n) {
            double g0 = gain.cur, g1 = gain.target, p0 = pan.cur, p1 = pan.target;
            gain.cur = g1; pan.cur = p1;
            if (g0 == 0 && g1 == 0) return;
            panGains(p0, pa); panGains(p1, pb);
            for (int i = 0; i < n; i++) {
                double r = (double) i / n, x = buf[pos];
                pos = (pos + 1) % buf.length;
                if (lfo != 0) {
                    lfoPhase += lfoFreq / SR;
                    if (lfoPhase >= 1) lfoPhase -= 1;
                    double m = lfo == 1 ? 1 - lfoPhase : 0.5 + 0.5 * Math.sin(TWO_PI * lfoPhase);
                    x *= 1 - depth + depth * m;
                }
                x *= g0 + (g1 - g0) * r;
                L[i] += (float) (x * (pa[0] + (pb[0] - pa[0]) * r));
                R[i] += (float) (x * (pa[1] + (pb[1] - pa[1]) * r));
            }
        }
    }

    final class GrainVoice {
        final float[][] grains;
        final boolean periodic;
        final int maxLen;
        volatile double rate;
        double phase;
        final Ramp gain = new Ramp(0), pan = new Ramp(0);
        private final float[] work;
        private final float[] tail;
        private boolean tailEmpty = true;
        final double[] pa = new double[2], pb = new double[2];

        GrainVoice(float[][] grains, boolean periodic) {
            this.grains = grains; this.periodic = periodic;
            int m = 0;
            for (float[] g : grains) m = Math.max(m, g.length);
            maxLen = m;
            work = new float[BLOCK + m];
            tail = new float[m];
        }

        void render(float[] L, float[] R, int n) {
            double g0 = gain.cur, g1 = gain.target, p0 = pan.cur, p1 = pan.target;
            gain.cur = g1; pan.cur = p1;
            double rt = rate;
            boolean active = !(g0 == 0 && g1 == 0) && rt > 0.5;
            if (!active && tailEmpty) return;
            java.util.Arrays.fill(work, 0, n + maxLen, 0f);
            if (!tailEmpty) System.arraycopy(tail, 0, work, 0, maxLen);
            if (active) {
                if (periodic) {
                    double period = SR / rt, pos = (1 - phase) * period;
                    while (pos < n) {
                        float[] g = grains[rnd.nextInt(grains.length)];
                        int s = (int) pos;
                        for (int i = 0; i < g.length; i++) work[s + i] += g[i];
                        pos += period * (0.97 + 0.06 * rnd.nextDouble());
                    }
                    phase = Math.max(0, Math.min(0.999, 1 - (pos - n) / period));
                } else {
                    double expect = rt * n / SR;
                    int count = (int) expect + (rnd.nextDouble() < expect - (int) expect ? 1 : 0);
                    for (int c = 0; c < count; c++) {
                        float[] g = grains[rnd.nextInt(grains.length)];
                        int s = rnd.nextInt(n);
                        for (int i = 0; i < g.length; i++) work[s + i] += g[i];
                    }
                }
            }
            panGains(p0, pa); panGains(p1, pb);
            for (int i = 0; i < n; i++) {
                double r = (double) i / n, x = work[i] * (g0 + (g1 - g0) * r);
                L[i] += (float) (x * (pa[0] + (pb[0] - pa[0]) * r));
                R[i] += (float) (x * (pa[1] + (pb[1] - pa[1]) * r));
            }
            tailEmpty = true;
            for (int i = 0; i < maxLen; i++) {
                tail[i] = work[n + i];
                if (tail[i] != 0) tailEmpty = false;
            }
        }
    }

    final class ToneLoop {
        final Ramp freq = new Ramp(300), gain = new Ramp(0), pan = new Ramp(0);
        double phase;
        final double[] pa = new double[2], pb = new double[2];

        void render(float[] L, float[] R, int n) {
            double g0 = gain.cur, g1 = gain.target, f0 = freq.cur, f1 = freq.target, p0 = pan.cur, p1 = pan.target;
            gain.cur = g1; freq.cur = f1; pan.cur = p1;
            if (g0 == 0 && g1 == 0) return;
            panGains(p0, pa); panGains(p1, pb);
            for (int i = 0; i < n; i++) {
                double r = (double) i / n;
                phase += TWO_PI * (f0 + (f1 - f0) * r) / SR;
                if (phase > TWO_PI) phase -= TWO_PI;
                double x = Math.sin(phase) * (g0 + (g1 - g0) * r);
                L[i] += (float) (x * (pa[0] + (pb[0] - pa[0]) * r));
                R[i] += (float) (x * (pa[1] + (pb[1] - pa[1]) * r));
            }
        }
    }

    /**
     * A rival's engine: a buzzy tone that rises with their speed. From behind it sounds muffled,
     * because you hear it through your own car, and it pans to their side of the road.
     */
    final class RivalVoice {
        final Ramp freq = new Ramp(60), gain = new Ramp(0), pan = new Ramp(0);
        volatile double muffle;   // 0 clear, 1 muffled: behind you, or far away, as distance softens real sounds
        double phase;
        final double[] pa = new double[2], pb = new double[2];

        void render(float[] L, float[] R, int n) {
            double g0 = gain.cur, g1 = gain.target, f0 = freq.cur, f1 = freq.target, p0 = pan.cur, p1 = pan.target;
            gain.cur = g1; freq.cur = f1; pan.cur = p1;
            if (g0 == 0 && g1 == 0) return;
            panGains(p0, pa); panGains(p1, pb);
            double mu = muffle, norm = 0;
            for (int k = 1; k <= 8; k++) norm += (k > 3 ? 1 - 0.8 * mu : 1.0) / k;
            for (int i = 0; i < n; i++) {
                double r = (double) i / n;
                phase += TWO_PI * (f0 + (f1 - f0) * r) / SR;
                if (phase > TWO_PI * 1000) phase -= TWO_PI * 1000;
                double sig = 0;
                for (int k = 1; k <= 8; k++) sig += (k > 3 ? 1 - 0.8 * mu : 1.0) / k * Math.sin(k * phase);
                sig = sig / norm * (0.75 + 0.25 * Math.sin(phase * 2)) * (g0 + (g1 - g0) * r);
                L[i] += (float) (sig * (pa[0] + (pb[0] - pa[0]) * r));
                R[i] += (float) (sig * (pa[1] + (pb[1] - pa[1]) * r));
            }
        }
    }

    static final class Shot {
        final long start;
        final float[] l, r;
        final float send;
        Shot(long start, float[] l, float[] r, float send) { this.start = start; this.l = l; this.r = r; this.send = send; }
    }

    /**
     * The space around one-shot sounds, so a crash or a door sounds like it happens outdoors
     * among buildings and trees instead of inside your head. Combs that echo and lose their
     * high pitches as they go, as sound does in real places, then allpass filters that smear
     * the echoes. The left and right sides use different lengths, which makes it wide.
     */
    static final class Reverb {
        static final int[] COMBS = {1695, 1760, 1623, 1548, 1863, 1937, 1430, 1350};
        static final int[] ALLPASS = {605, 480, 371, 245};
        static final int SPREAD = 25;
        final float[][] cbuf = new float[16][];
        final int[] cpos = new int[16];
        final float[] cstore = new float[16];
        final float[][] abuf = new float[8][];
        final int[] apos = new int[8];
        int quiet = Integer.MAX_VALUE;
        static final float FEEDBACK = 0.80f, DAMP = 0.35f;

        Reverb() {
            for (int i = 0; i < 16; i++) cbuf[i] = new float[COMBS[i % 8] + (i >= 8 ? SPREAD : 0)];
            for (int i = 0; i < 8; i++) abuf[i] = new float[ALLPASS[i % 4] + (i >= 4 ? SPREAD : 0)];
        }

        /** Adds the echo of the mono send x into L and R. */
        void process(float[] x, float[] L, float[] R, int n) {
            boolean any = false;
            for (int i = 0; i < n && !any; i++) if (x[i] != 0) any = true;
            if (any) quiet = 0; else if (quiet > SR * 2) return;
            quiet += n;
            for (int i = 0; i < n; i++) {
                float in = x[i] * 0.105f;
                for (int side = 0; side < 2; side++) {
                    float out = 0;
                    for (int c = side * 8; c < side * 8 + 8; c++) {
                        float[] b = cbuf[c];
                        int p = cpos[c];
                        float y = b[p];
                        cstore[c] = y * (1 - DAMP) + cstore[c] * DAMP;
                        b[p] = in + cstore[c] * FEEDBACK;
                        cpos[c] = p + 1 == b.length ? 0 : p + 1;
                        out += y;
                    }
                    for (int k = side * 4; k < side * 4 + 4; k++) {
                        float[] b = abuf[k];
                        int p = apos[k];
                        float bo = b[p];
                        b[p] = out + bo * 0.5f;
                        apos[k] = p + 1 == b.length ? 0 : p + 1;
                        out = bo - out;
                    }
                    if (side == 0) L[i] += out; else R[i] += out;
                }
            }
        }
    }

    // ------------------------------------------------------------ the audio thread
    void start() {
        if (running) return;
        int min = AudioTrack.getMinBufferSize(SR, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_FLOAT);
        track = new AudioTrack.Builder()
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setAudioFormat(new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                .setSampleRate(SR).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
            .setBufferSizeInBytes(Math.max(min, BLOCK * 2 * 4 * 3))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
            .build();
        track.play();
        running = true;
        thread = new Thread(this, "see-by-ear-audio");
        thread.setPriority(Thread.MAX_PRIORITY);
        thread.start();
    }

    void stop() {
        running = false;
        if (thread != null) {
            try { thread.join(500); } catch (InterruptedException ignored) { }
            thread = null;
        }
        if (track != null) {
            try { track.stop(); } catch (Exception ignored) { }
            track.release();
            track = null;
        }
    }

    @Override public void run() {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        float[] L = new float[BLOCK], R = new float[BLOCK], mono = new float[BLOCK], out = new float[BLOCK * 2];
        float[] wet = new float[BLOCK];
        while (running) {
            render(L, R, mono, out, BLOCK, wet);
            AudioTrack t = track;
            if (t == null) break;
            t.write(out, 0, BLOCK * 2, AudioTrack.WRITE_BLOCKING);
        }
    }

    void render(float[] L, float[] R, float[] mono, float[] out, int n, float[] wet) {
        java.util.Arrays.fill(wet, 0f);
        java.util.Arrays.fill(L, 0f);
        java.util.Arrays.fill(R, 0f);
        java.util.Arrays.fill(mono, 0f);
        engine.render(mono, n);
        for (int i = 0; i < n; i++) { L[i] += mono[i] * 0.707f; R[i] += mono[i] * 0.707f; }
        tires.render(L, R, n);
        wind.render(L, R, n);
        turbo.render(L, R, n);
        nitro.render(L, R, n);
        whistle.render(L, R, n);
        whine.render(L, R, n);
        squeal.render(L, R, n);
        squealTone.render(L, R, n);
        for (RivalVoice v : rivals) v.render(L, R, n);
        rumble.render(L, R, n);
        gravel.render(L, R, n);
        offroad.render(L, R, n);
        edgeTone.render(L, R, n);
        synchronized (pending) {
            shots.addAll(pending);
            pending.clear();
        }
        long now = clock;
        for (int k = shots.size() - 1; k >= 0; k--) {
            Shot s = shots.get(k);
            long rel = s.start - now;
            if (rel < n) {
                int a = (int) Math.max(0, -rel), lo = (int) Math.max(0, rel);
                int b = (int) Math.min(s.l.length, n - rel);
                float send = s.send * 0.5f * WET;
                for (int i = a; i < b; i++) {
                    L[lo + i - a] += s.l[i];
                    R[lo + i - a] += s.r[i];
                    if (send != 0) wet[lo + i - a] += (s.l[i] + s.r[i]) * send;
                }
            }
            if (s.start + s.l.length <= now + n) shots.remove(k);
        }
        clock = now + n;
        if (!echo) java.util.Arrays.fill(wet, 0f);
        reverb.process(wet, L, R, n);
        float m = master;
        for (int i = 0; i < n; i++) {
            out[2 * i] = limit(L[i] * m);
            out[2 * i + 1] = limit(R[i] * m);
        }
    }

    /** Soft limiter: quiet sounds pass untouched, loud peaks are rounded off. */
    static float limit(float x) {
        float a = Math.abs(x);
        if (a <= 0.8f) return x;
        return Math.signum(x) * (0.8f + 0.2f * (float) Math.tanh((a - 0.8) / 0.2));
    }

    void silence() {
        engine.gain.target = 0;
        tires.gain.target = 0;
        wind.gain.target = 0;
        turbo.gain.target = 0;
        nitro.gain.target = 0;
        whistle.gain.target = 0;
        whine.gain.target = 0;
        squeal.gain.target = 0;
        squealTone.gain.target = 0;
        rumble.gain.target = 0;
        gravel.gain.target = 0;
        offroad.gain.target = 0;
        edgeTone.gain.target = 0;
    }

    // ------------------------------------------------------------ one-shot sounds
    void add(float[] mono, double pan, double delay) {
        double[] p = new double[2];
        panGains(pan, p);
        float[] l = new float[mono.length], r = new float[mono.length];
        for (int i = 0; i < mono.length; i++) { l[i] = (float) (mono[i] * p[0]); r[i] = (float) (mono[i] * p[1]); }
        Shot s = new Shot(clock + BLOCK + (long) (delay * SR), l, r, dry ? 0f : 1f);
        synchronized (pending) { pending.add(s); }
    }

    void tone(double freq, double dur, double vol, double pan, String wave, double delay) {
        int n = (int) ((dur + 0.03) * SR);
        float[] y = new float[n];
        double decay = Math.log(1e-4) / Math.max(dur - 0.01, 0.01);
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR, s = Math.sin(TWO_PI * freq * t);
            if (wave.equals("square")) s = Math.signum(s) * 0.6;
            else if (wave.equals("triangle")) s = Math.asin(s) * 2 / Math.PI;
            double env = t < 0.01 ? t / 0.01 : Math.exp(decay * (t - 0.01));
            y[i] = (float) (s * env * vol);
        }
        add(y, pan, delay);
    }

    void tone(double freq, double dur, double vol) { tone(freq, dur, vol, 0, "sine", 0); }

    /** Struck objects: each partial has its own pitch ratio, loudness and ring time. */
    void partials(double freq, double dur, double vol, double[][] parts, double pan, double delay) {
        int n = (int) (dur * SR);
        float[] y = new float[n];
        double total = 0;
        for (double[] p : parts) total += p[1];
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR, s = 0;
            for (double[] p : parts) s += p[1] * Math.sin(TWO_PI * freq * p[0] * t) * Math.exp(-t / (dur * p[2] * 0.3));
            y[i] = (float) (s * Math.min(1, t / 0.002) * vol / total);
        }
        add(y, pan, delay);
    }

    static final double[][] BELL = {{1, 1, 1}, {2.0, 0.5, 0.6}, {2.76, 0.35, 0.45}, {5.4, 0.15, 0.25}, {8.93, 0.06, 0.15}};

    void bell(double freq, double dur, double vol, double pan, double delay) { partials(freq, dur, vol, BELL, pan, delay); }

    void noiseBurst(double dur, double vol, float[] buf, double pan, double delay, float[] then) {
        int n = (int) (dur * SR), start = rnd.nextInt(buf.length);
        float[] y = new float[n];
        for (int i = 0; i < n; i++) {
            int j = (start + i) % buf.length;
            double x = buf[j];
            if (then != null) { double m = (double) i / n; x = x * (1 - m) + then[j] * m; }
            y[i] = (float) (x * Math.exp(Math.log(1e-4) * i / n) * vol * 1.2);
        }
        add(y, pan, delay);
    }

    void whoosh(double dur, double vol, double delay, boolean rising) {
        int n = (int) (dur * SR), start = rnd.nextInt(low.length);
        float[] y = new float[n];
        for (int i = 0; i < n; i++) {
            int j = (start + i) % low.length;
            double m = (double) i / n;
            if (!rising) m = 1 - m;
            double e = Math.sin(Math.PI * i / n);
            y[i] = (float) ((low[j] * (1 - m) + high[j] * m) * e * e * vol);
        }
        add(y, 0, delay);
    }

    void sweep(double f0, double f1, double dur, double vol, double pan, double delay) {
        int n = (int) (dur * SR);
        float[] y = new float[n];
        double ph = 0;
        for (int i = 0; i < n; i++) {
            ph += TWO_PI * (f0 + (f1 - f0) * i / n) / SR;
            double env = Math.min(1, Math.min(i, n - i) / (0.01 * SR));
            y[i] = (float) (Math.sin(ph) * env * vol);
        }
        add(y, pan, delay);
    }

    /** Many tiny clicks at random over a stretch of time: claps, crackle, tinkling glass. */
    void clicks(int count, double dur, double centre, double vol, double pan, double delay, double spread) {
        int n = (int) ((dur + 0.02) * SR);
        float[] y = new float[n];
        for (int k = 0; k < count; k++) {
            int m = (int) (SR * (0.003 + rnd.nextDouble() * 0.009));
            float[] c = bandClick(m, centre * (1 - spread + 2 * spread * rnd.nextDouble()), rnd);
            float a = (float) ((0.3 + rnd.nextDouble() * 0.7) * vol);
            int st = rnd.nextInt(n - m);
            for (int i = 0; i < m; i++) y[st + i] += c[i] * a;
        }
        add(y, pan, delay);
    }

    /** Metal or plastic dragged along the road: rough noise that judders. */
    void scrape(double dur, double vol, double pan, double delay, double rate) {
        int n = (int) (dur * SR), start = rnd.nextInt(mid.length);
        float[] y = new float[n];
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR;
            y[i] = (float) (mid[(start + i) % mid.length] * (0.6 + 0.4 * Math.sin(TWO_PI * rate * t)) * Math.exp(-t / (dur * 0.35))
                * Math.min(1, t / 0.01) * vol);
        }
        add(y, pan, delay);
    }

    static double clampD(double v) { return Math.max(-1, Math.min(1, v)); }

    // ------------------------------------------------------------ game sounds
    // A coin is a little metal disc: its ring has the uneven overtones of a plate.
    static final double[][] COIN = {{1, 1, 1}, {1.59, 0.6, 0.8}, {2.14, 0.45, 0.6}, {2.65, 0.3, 0.5}, {3.16, 0.2, 0.35}};
    void coinAhead(double vol, double pan) { dry = true; partials(2600, 0.3, vol, COIN, pan, 0); partials(3300, 0.22, vol * 0.5, COIN, pan, 0.05); dry = false; }
    void coinGet() {
        partials(2900, 0.35, 0.22, COIN, 0, 0); partials(3700, 0.3, 0.18, COIN, 0.2, 0.04);
        bell(1568, 0.5, 0.22, 0, 0.07); bell(2093, 0.7, 0.24, 0, 0.15);
    }
    void coneAhead(double vol, double pan) { dry = true; partials(190, 0.14, vol, new double[][]{{1, 1, 0.6}, {2.3, 0.5, 0.35}, {3.9, 0.2, 0.2}}, pan, 0); dry = false; }
    /** A hollow plastic bonk, the cone scraping away, then one bounce. */
    void coneHit(double pan) {
        partials(160, 0.35, 0.5, new double[][]{{1, 1, 0.5}, {2.2, 0.6, 0.3}, {3.6, 0.3, 0.2}}, pan, 0);
        noiseBurst(0.25, 0.4, mid, pan, 0, low);
        scrape(0.45, 0.18, clampD(pan * 1.3), 0.06, 31);
        partials(210, 0.2, 0.25, new double[][]{{1, 1, 0.5}, {2.3, 0.5, 0.3}}, clampD(pan * 1.5), 0.3);
    }
    void crash() {
        sweep(60, 32, 0.6, 0.6, 0, 0);
        noiseBurst(1.1, 0.7, high, 0, 0, low);
        for (int i = 0; i < 22; i++)
            partials(250 + rnd.nextDouble() * 3250, 0.08 + rnd.nextDouble() * 0.22, 0.05 + rnd.nextDouble() * 0.1,
                new double[][]{{1, 1, 1}, {1.41, 0.5, 0.7}, {2.13, 0.3, 0.5}}, rnd.nextDouble() * 1.2 - 0.6, rnd.nextDouble() * 0.35);
        for (int i = 0; i < 14; i++)
            partials(3000 + rnd.nextDouble() * 4500, 0.1, 0.04 + rnd.nextDouble() * 0.06,
                new double[][]{{1, 1, 1}, {2.7, 0.4, 0.5}}, rnd.nextDouble() * 1.8 - 0.9, 0.15 + rnd.nextDouble() * 0.75);
        noiseBurst(0.9, 0.3, low, 0, 0.03, null);   // the deep boom of the body
        scrape(0.8, 0.22, 0, 0.08, 23);              // metal dragging on the road
    }
    /** A bomb: a deep boom, the blast, crackling, then bits landing all around. */
    void explosion(double vol, double pan, double delay) {
        vol *= 0.55;
        sweep(75, 22, 1.2, 0.8 * vol, pan, delay);
        noiseBurst(1.6, 0.9 * vol, low, pan, delay, null);
        noiseBurst(0.5, 0.6 * vol, high, pan, delay, low);
        clicks(160, 1.2, 2500, 0.5 * vol, pan, delay + 0.02, 0.6);
        for (int i = 0; i < 10; i++)
            partials(300 + rnd.nextDouble() * 1200, 0.15, 0.08 * vol, new double[][]{{1, 1, 1}, {1.7, 0.5, 0.6}, {2.9, 0.3, 0.4}},
                clampD(pan + rnd.nextDouble() - 0.5), delay + 0.3 + rnd.nextDouble());
    }
    /** A blaster shot: a sharp crack, a falling pew, and a thump you feel. */
    void shoot() {
        noiseBurst(0.05, 0.45, high, 0, 0, null);
        sweep(1800, 250, 0.16, 0.3, 0, 0);
        partials(90, 0.12, 0.35, new double[][]{{1, 1, 1}, {2.1, 0.4, 0.5}}, 0, 0);
    }
    void miss(double pan) { sweep(3200, 1700, 0.28, 0.1, pan, 0.08); }
    /** A target hums. When you are lined up with it, the hum jumps higher. */
    void targetAhead(double vol, double pan, boolean locked) {
        double f = locked ? 660 : 440;
        int n = (int) (0.14 * SR);
        float[] y = new float[n];
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR, e = Math.sin(Math.PI * t / 0.14);
            y[i] = (float) ((Math.sin(TWO_PI * f * t) + Math.sin(TWO_PI * f * 1.012 * t) + 0.3 * Math.sin(TWO_PI * 2 * f * t)) * e * e * vol * 0.4);
        }
        dry = true; add(y, pan, 0); dry = false;
    }
    void targetHit(double pan) { bell(1760, 0.6, 0.3, pan, 0); bell(2637, 0.5, 0.2, pan, 0.08); clicks(60, 0.35, 5000, 0.25, pan, 0.02, 0.4); }
    void bombTick(double vol, double pan, boolean tock) {
        dry = true; partials(tock ? 2600 : 3100, 0.03, vol, new double[][]{{1, 1, 1}, {2.4, 0.5, 0.5}}, pan, 0); dry = false;
    }
    void bombBeep(double vol, double pan) { dry = true; tone(1900, 0.05, vol, pan, "square", 0); dry = false; }
    /** A turbo's blow-off valve when you shift: pssh. */
    void blowoff() { noiseBurst(0.25, 0.2, high, 0, 0, null); }
    /** A sport exhaust popping and crackling when you shift. */
    void backfire() {
        int n = 2 + rnd.nextInt(3);
        for (int i = 0; i < n; i++) {
            double d = i * (0.05 + rnd.nextDouble() * 0.04), pan = rnd.nextDouble() * 0.4 - 0.2;
            partials(90 + rnd.nextDouble() * 50, 0.06, 0.3, new double[][]{{1, 1, 1}, {2.2, 0.5, 0.4}}, pan, d);
            noiseBurst(0.04, 0.18, low, 0, d, null);
        }
    }
    /** Two cars touching: a thud and a scrape of paint. */
    void bump(double pan) {
        partials(140, 0.25, 0.45, new double[][]{{1, 1, 0.6}, {2.1, 0.5, 0.4}, {3.3, 0.2, 0.3}}, pan, 0);
        scrape(0.3, 0.15, pan, 0, 23);
    }
    /** A rival's weapon charging up: a rising whine from their direction. Steer out of line to dodge. */
    void charge(double pan) { dry = true; sweep(300, 900, 0.8, 0.16, pan, 0); sweep(310, 920, 0.8, 0.1, pan, 0); dry = false; }
    void enemyShot(double pan) { noiseBurst(0.05, 0.35, high, pan, 0, null); sweep(1200, 200, 0.18, 0.25, pan, 0); }
    /** Your vehicle takes a hit: a hard metal clang and a scrape. */
    void playerHit() {
        partials(330, 0.4, 0.4, new double[][]{{1, 1, 0.7}, {2.4, 0.6, 0.5}, {3.9, 0.4, 0.4}, {5.6, 0.2, 0.3}}, 0, 0);
        scrape(0.35, 0.18, 0, 0, 23);
    }
    void rivalHit(double pan) { targetHit(pan); sweep(900, 300, 0.4, 0.12, pan, 0.05); }
    void nitroFire() { noiseBurst(0.35, 0.3, high, 0, 0, null); whoosh(1.4, 0.5, 0.05, true); sweep(90, 45, 0.5, 0.35, 0, 0); }
    /** A crowd at the finish line: voices as a swelling roar, and lots of clapping. */
    void cheer(double delay) {
        double dur = 2.6;
        int n = (int) (dur * SR), start = rnd.nextInt(mid.length);
        float[] y = new float[n], y2 = new float[n];
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR;
            double env = Math.min(1, t / 0.35) * Math.min(1, (dur - t) / 1.2);
            double wob = 0.75 + 0.25 * Math.sin(TWO_PI * 1.3 * t) * Math.sin(TWO_PI * 0.7 * t + 1);
            int j = (start + i) % mid.length;
            y[i] = (float) ((mid[j] * 0.7 + breath[j] * 0.5) * env * wob * 0.22);
        }
        for (int i = 0; i < n; i++) y2[i] = y[(i + 4800) % n];
        add(y, -0.3, delay);
        add(y2, 0.3, delay);
        clicks(130, dur - 0.4, 1400, 0.3, -0.6, delay + 0.1, 0.5);
        clicks(130, dur - 0.4, 1600, 0.3, 0.6, delay + 0.15, 0.5);
    }
    void shift() { partials(95, 0.08, 0.12, new double[][]{{1, 1, 1}, {2.6, 0.4, 0.5}}, 0, 0); }
    void curveTick(double pan) { dry = true; tone(1000, 0.04, 0.25, pan, "sine", 0); tone(1000, 0.04, 0.25, pan, "sine", 0.12); dry = false; }
    void powerAhead(double vol, double pan) { dry = true; sweep(700, 1400, 0.07, vol, pan, 0); sweep(900, 1800, 0.07, vol, pan, 0.1); dry = false; }
    void powerGet(String kind) {
        dry = true;
        sweep(400, 2000, 0.35, 0.3, 0, 0);
        switch (kind) {
            case "magnet": {
                int n = (int) (0.7 * SR);
                float[] y = new float[n];
                for (int i = 0; i < n; i++) {
                    double t = (double) i / SR;
                    y[i] = (float) (Math.sin(TWO_PI * 220 * t) * (0.5 + 0.5 * Math.sin(TWO_PI * 9 * t)) * Math.exp(-t / 0.4) * 0.3);
                }
                add(y, 0, 0.35);
                break;
            }
            case "shield":
                for (int i = 0; i < 6; i++) bell(2000 + rnd.nextDouble() * 1200, 0.6, 0.08, rnd.nextDouble() - 0.5, 0.35 + i * 0.05);
                break;
            case "turbo": whoosh(0.9, 0.6, 0.3, true); break;
            case "nitrous": noiseBurst(0.5, 0.25, high, 0, 0.35, null); break;
            default: tone(880, 0.1, 0.25, 0, "sine", 0.4); tone(1320, 0.15, 0.25, 0, "sine", 0.55);
        }
        dry = false;
    }
    void powerEnd() { dry = true; tone(1320, 0.1, 0.2, 0, "sine", 0); tone(880, 0.15, 0.2, 0, "sine", 0.13); dry = false; }
    void shieldUsed(double pan) { dry = true; sweep(320, 120, 0.25, 0.4, pan, 0); bell(2637, 0.5, 0.2, pan, 0.05); dry = false; }
    void finish() {
        int[] f = {523, 659, 784, 1047};
        for (int i = 0; i < 4; i++) { tone(f[i], i == 3 ? 0.6 : 0.18, 0.3, 0, "triangle", i * 0.15); bell(f[i] * 2, 0.5, 0.12, 0, i * 0.15); }
        for (int i = 0; i < 3; i++) tone(f[i], 0.9, 0.12, 0, "triangle", 0.45);   // the last note becomes a full chord
        cheer(0.3);
    }
    void fail() {
        int[] f = {392, 330, 262};
        for (int i = 0; i < 3; i++) tone(f[i], 0.35, 0.35, 0, "triangle", i * 0.3);
        sweep(180, 90, 0.6, 0.15, 0, 0.9);
    }
    void achievement(double delay) {
        int[] f = {784, 988, 1175, 1568};
        for (int i = 0; i < 4; i++) bell(f[i], 0.9, 0.25, 0, delay + i * 0.1);
        clicks(30, 0.8, 6500, 0.08, 0, delay + 0.15, 0.3);
    }
    void cash() { noiseBurst(0.12, 0.25, mid, 0, 0, null); bell(2093, 0.6, 0.3, 0, 0.06); bell(2637, 0.8, 0.3, 0, 0.16); }
    void denied() { dry = true; tone(220, 0.25, 0.25, 0, "triangle", 0); tone(207, 0.25, 0.15, 0, "triangle", 0); dry = false; }
    /** Start lights: a clean beep with a little ring, higher and longer for go. */
    void count(boolean go) {
        double f = go ? 880 : 440, d = go ? 0.5 : 0.2;
        tone(f, d, 0.28, 0, "triangle", 0); tone(f * 2, d, 0.08, 0, "sine", 0); bell(f * 2, d + 0.2, 0.06, 0, 0);
    }
    void guide(double vol, double pan) { dry = true; tone(660, 0.07, vol, pan, "sine", 0); dry = false; }
    void edgeBeep(double close, double pan) { dry = true; tone(700 + close * 500, 0.05, 0.22, pan, "square", 0); dry = false; }
    /** A soft tick, like a good switch. */
    void click() { dry = true; partials(1700, 0.03, 0.12, new double[][]{{1, 1, 1}, {2.6, 0.35, 0.4}}, 0, 0); dry = false; }

    void latch(double delay, double pan) { partials(2400, 0.05, 0.25, new double[][]{{1, 1, 1}, {1.7, 0.6, 0.7}, {3.1, 0.3, 0.4}}, pan, delay); }
    void doorOpen(double delay) { latch(delay, -0.4); noiseBurst(0.35, 0.06, mid, -0.4, delay + 0.03, null); }
    void doorClose(double delay) {
        partials(75, 0.3, 0.6, new double[][]{{1, 1, 1}, {1.9, 0.5, 0.6}, {3.3, 0.25, 0.3}}, -0.4, delay);
        noiseBurst(0.15, 0.3, breath, -0.4, delay, null);
        latch(delay + 0.01, -0.4);
    }
    void seat(double delay) { whoosh(0.35, 0.12, delay, false); }
    void seatbelt(double delay, boolean buckle) {
        noiseBurst(buckle ? 0.4 : 0.25, 0.05, high, 0.3, delay, null);
        partials(3200, 0.06, 0.3, new double[][]{{1, 1, 1}, {1.5, 0.7, 0.6}}, 0.3, delay + (buckle ? 0.4 : 0));
    }
    /** Walking across a garage floor: soft heel thumps with a little scuff, left and right. */
    void footsteps(int n, double delay) {
        for (int i = 0; i < n; i++) {
            double pan = i % 2 == 1 ? -0.2 : 0.2;
            partials(110 + rnd.nextDouble() * 30, 0.09, 0.22, new double[][]{{1, 1, 1}, {2.3, 0.4, 0.5}, {3.7, 0.2, 0.3}}, pan, delay + i * 0.45);
            noiseBurst(0.07, 0.05, mid, pan, delay + i * 0.45 + 0.01, null);
        }
    }
    void kickstand(double delay) { partials(420, 0.25, 0.4, new double[][]{{1, 1, 1}, {2.4, 0.6, 0.5}, {4.1, 0.3, 0.3}}, 0.2, delay); }
    void keyTurn() { partials(3000, 0.04, 0.2, new double[][]{{1, 1, 1}, {2.2, 0.5, 0.5}}, 0.1, 0); }
    /** A starter motor whirs while the pistons push back on each compression. */
    void starter() {
        double dur = 0.9;
        int n = (int) (dur * SR);
        float[] y = new float[n];
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR;
            double whir = Math.sin(TWO_PI * 150 * t) + 0.5 * Math.sin(TWO_PI * 300 * t) + 0.3 * Math.signum(Math.sin(TWO_PI * 75 * t));
            double sn = Math.sin(TWO_PI * 5.5 * t);
            double comp = 0.55 + 0.45 * sn * sn;
            double env = Math.min(1, t / 0.03) * Math.min(1, (dur - t) / 0.05);
            y[i] = (float) ((whir * 0.25 + mid[i] * 0.5) * comp * env * 0.35);
        }
        add(y, 0, 0);
    }
    void evOn() { int[] f = {523, 784, 1047}; for (int i = 0; i < 3; i++) bell(f[i], 0.5, 0.18, 0, i * 0.12); }
    void evOff() { int[] f = {1047, 784, 523}; for (int i = 0; i < 3; i++) bell(f[i], 0.5, 0.15, 0, i * 0.12); }

    /** A small dog's bark: a voiced 'arf' whose pitch jumps up and falls, with some breath. */
    void bark(double vol, double pan, double pitch, double delay, double dur) {
        int n = (int) (dur * SR), start = rnd.nextInt(mid.length - n);
        float[] y = new float[n];
        double ph = 0;
        for (int i = 0; i < n; i++) {
            double t = (double) i / SR;
            double f = (420 + 520 * Math.pow(Math.sin(Math.PI * t / dur), 0.6)) * pitch;
            ph += TWO_PI * f / SR;
            double voice = Math.sin(ph) + 0.6 * Math.sin(2 * ph) + 0.35 * Math.sin(3 * ph) + 0.2 * Math.sin(4 * ph);
            double env = Math.min(1, t / 0.008) * Math.exp(-t / (dur * 0.45));
            y[i] = (float) ((voice * 0.35 + mid[start + i] * 1.2) * env * vol);
        }
        add(y, pan, delay);
    }
    void puppyBark(double vol, double pan) {
        bark(vol, pan, 1.5 + rnd.nextDouble() * 0.3, 0, 0.15);
        if (rnd.nextBoolean()) bark(vol * 0.9, pan, 1.5 + rnd.nextDouble() * 0.3, 0.2, 0.15);
    }
    void paws(double vol, double pan) { partials(1500 + rnd.nextDouble() * 600, 0.03, vol, new double[][]{{1, 1, 1}, {2.3, 0.4, 0.5}}, pan, 0); }
    void yelp(double pan) { bark(0.35, pan, 2.3, 0, 0.35); }
    void happyPuppy(double pan) { bark(0.25, pan, 1.9, 0, 0.15); bark(0.25, pan, 2.1, 0.17, 0.15); bark(0.22, pan, 2.0, 0.34, 0.15); }

    /** The chosen edge sound on the left, then on the right. */
    void previewEdge(String kind, double delay) {
        for (int side = 0; side < 2; side++) {
            double pan = side == 0 ? -0.85 : 0.85, start = delay + side * 1.6;
            switch (kind) {
                case "rumble": for (int i = 0; i < 14; i++) noiseBurst(0.05, 0.5, low, pan, start + i * 0.09, null); break;
                case "gravel":
                    for (int i = 0; i < 260; i++) {
                        float[] g = gravelG[rnd.nextInt(gravelG.length)];
                        float[] y = new float[g.length];
                        for (int k = 0; k < g.length; k++) y[k] = g[k] * 0.7f;
                        add(y, pan, start + rnd.nextDouble() * 1.3);
                    }
                    break;
                case "beeps": {
                    double t = 0;
                    for (int i = 0; i < 10; i++) { tone(700 + i * 50, 0.05, 0.22, pan, "square", start + t); t += 0.3 - i * 0.025; }
                    break;
                }
                default: sweep(300, 900, 1.3, 0.15, pan, start);
            }
        }
    }
}
