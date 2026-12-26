package io.github.jhdrummer3.seebyear;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;

/**
 * A touch screen joystick. Put a finger down anywhere and that spot becomes the middle of
 * the stick, so you never have to find it. Slide left or right to steer (further means
 * sharper), down to brake, up to speed up when speed control is on buttons. A quick tap
 * starts the race or shoots, and a tap with two fingers shoots too.
 */
final class Joystick extends View {
    interface Listener {
        void stick(double x, double y, boolean held);
        void tap();
    }

    final Listener listener;
    final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    final float radius;
    float cx, cy, kx, ky;
    boolean active, multi;
    long downAt;

    Joystick(Context c, Listener l) {
        super(c);
        listener = l;
        radius = 70 * c.getResources().getDisplayMetrics().density;
        setContentDescription("Joystick. Slide left or right to steer, down to brake. Tap to start the race or shoot. "
            + "With TalkBack, double tap and hold, then slide.");
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
        setFocusable(true);
        setClickable(true);
        setOnClickListener(v -> listener.tap());   // a TalkBack double tap
    }

    static double dead(double v) {
        double a = Math.abs(v);
        if (a < 0.12) return 0;
        return Math.signum(v) * Math.min(1, (a - 0.12) / 0.88);
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                cx = kx = e.getX(); cy = ky = e.getY();
                active = true; multi = false; downAt = e.getEventTime();
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
                if (!multi) { multi = true; listener.tap(); }
                break;
            case MotionEvent.ACTION_MOVE: {
                float dx = e.getX() - cx, dy = e.getY() - cy, d = (float) Math.hypot(dx, dy);
                if (d > radius) { dx = dx * radius / d; dy = dy * radius / d; }
                kx = cx + dx; ky = cy + dy;
                listener.stick(dead(dx / radius), dead(dy / radius), true);
                break;
            }
            case MotionEvent.ACTION_UP: case MotionEvent.ACTION_CANCEL:
                boolean tap = e.getActionMasked() == MotionEvent.ACTION_UP && !multi && e.getEventTime() - downAt < 300
                    && Math.hypot(e.getX() - cx, e.getY() - cy) < radius * 0.25;
                active = false;
                listener.stick(0, 0, false);
                if (tap) listener.tap();
                break;
            default: break;
        }
        invalidate();
        return true;
    }

    @Override protected void onDraw(Canvas c) {
        float x = active ? cx : radius * 1.5f, y = active ? cy : getHeight() - radius * 1.5f;
        p.setStyle(Paint.Style.FILL);
        p.setColor(0x33FFFFFF);
        c.drawCircle(x, y, radius, p);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(4);
        p.setColor(0x99FFFFFF);
        c.drawCircle(x, y, radius, p);
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xCCFFDC3C);
        c.drawCircle(active ? kx : x, active ? ky : y, radius * 0.4f, p);
    }
}
