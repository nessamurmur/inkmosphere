package dev.inkmosphere;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Picture;
import android.util.Log;
import android.view.MotionEvent;
import android.view.View;

final class PaperView extends View {
    private final PaperActivity activity;
    private final float density;
    private final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path line = new Path();
    private final Picture saved = new Picture();
    private boolean refresh = true;
    private boolean closed;

    PaperView(PaperActivity activity) {
        super(activity);
        this.activity = activity;
        density = getResources().getDisplayMetrics().density;
        ink.setStyle(Paint.Style.STROKE);
        ink.setColor(0xff202d3b);
        ink.setStrokeCap(Paint.Cap.ROUND);
        ink.setStrokeJoin(Paint.Join.ROUND);
    }

    @Override protected void onSizeChanged(int width, int height, int oldW, int oldH) {
        if (!closed && width > 0 && height > 0) {
            Paper.fit(width / density, height / density);
            refresh = true;
        }
    }

    @Override protected void onDraw(Canvas canvas) {
        canvas.drawColor(0xfffdfcf8);
        if (closed) return;
        // Replay the saved paths while writing. Only the moving stroke needs
        // to cross the native boundary on each single-pointer move.
        if (refresh) {
            drawPaths(saved.beginRecording(getWidth(), getHeight()), Paper.frame(true));
            saved.endRecording();
            refresh = false;
        }
        canvas.drawPicture(saved);
        drawPaths(canvas, Paper.frame(false));
    }

    private void drawPaths(Canvas canvas, float[] frame) {
        if (frame.length == 1) return;
        float weight = Math.max(1 / density, 3.5f * frame[0]);
        ink.setStrokeWidth(weight);
        int save = canvas.save();
        canvas.scale(density, density);
        for (int i = 1; i < frame.length;) {
            int count = (int)frame[i++];
            if (count == 1) {
                canvas.drawPoint(frame[i++], frame[i++], ink);
                continue;
            }
            line.rewind();
            line.moveTo(frame[i++], frame[i++]);
            for (int j = 1; j < count; j++) line.lineTo(frame[i++], frame[i++]);
            canvas.drawPath(line, ink);
        }
        canvas.restoreToCount(save);
    }

    void cancel() {
        if (closed) return;
        Paper.touch(MotionEvent.ACTION_CANCEL, 0, 0, new float[0]);
        invalidate();
    }

    void close() {
        closed = true;
        Paper.close();
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        if (closed) return false;
        int phase = event.getActionMasked();
        if (phase == MotionEvent.ACTION_CANCEL) {
            cancel();
            return true;
        }
        if (phase == MotionEvent.ACTION_DOWN) cancel();
        if (phase == MotionEvent.ACTION_POINTER_DOWN) phase = MotionEvent.ACTION_DOWN;
        if (phase == MotionEvent.ACTION_POINTER_UP) phase = MotionEvent.ACTION_UP;
        if (phase != MotionEvent.ACTION_DOWN && phase != MotionEvent.ACTION_MOVE &&
                phase != MotionEvent.ACTION_UP) return false;

        int changed = event.getPointerId(event.getActionIndex());
        float[] samples = new float[4 * event.getPointerCount()];
        boolean navigating = event.getPointerCount() == 2;
        for (int i = 0; i < event.getPointerCount(); i++) {
            int tool = event.getToolType(i);
            navigating &= tool == MotionEvent.TOOL_TYPE_FINGER;
            if (tool != MotionEvent.TOOL_TYPE_FINGER && tool != MotionEvent.TOOL_TYPE_STYLUS &&
                    tool != MotionEvent.TOOL_TYPE_ERASER) {
                cancel();
                return true;
            }
            samples[4 * i] = event.getPointerId(i);
            samples[4 * i + 1] = tool;
        }
        // The saved projection changes on a completed stroke or a pinch/pan.
        if (phase == MotionEvent.ACTION_UP || navigating) refresh = true;
        try {
            for (int h = 0; h <= event.getHistorySize(); h++) {
                boolean current = h == event.getHistorySize();
                for (int i = 0; i < event.getPointerCount(); i++) {
                    samples[4 * i + 2] = (current ? event.getX(i) : event.getHistoricalX(i, h)) / density;
                    samples[4 * i + 3] = (current ? event.getY(i) : event.getHistoricalY(i, h)) / density;
                }
                long millis = current ? event.getEventTime() : event.getHistoricalEventTime(h);
                byte[] png = Paper.touch(current ? phase : MotionEvent.ACTION_MOVE, changed, millis, samples);
                if (png != null) activity.offer(png);
            }
        } catch (RuntimeException e) {
            Log.e("Inkmosphere", "Cannot update the sheet. Reopen the app to recover saved ink.", e);
            activity.finish();
        }
        invalidate();
        return true;
    }
}
