package dev.inkmosphere;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.WindowInsets;
import android.view.WindowInsetsController;

import java.io.File;

public final class PaperActivity extends Activity {
    private PaperView paper;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        try {
            Paper.open(new File(getNoBackupFilesDir(), "drawing.paper").getAbsolutePath());
        } catch (RuntimeException e) {
            Log.e("Inkmosphere", "Cannot open drawing. Preserve the file for recovery.", e);
            finish();
            return;
        }
        paper = new PaperView(this);
        setContentView(paper);
        WindowInsetsController bars = getWindow().getInsetsController();
        if (bars != null) {
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            bars.hide(WindowInsets.Type.systemBars());
        }
    }

    void offer(byte[] png) {
        if (png == null) return;
        Uri uri = SnapshotProvider.freeze(png);
        Intent send = new Intent(Intent.ACTION_SEND)
                .setType("image/png")
                .putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        send.setClipData(ClipData.newRawUri("Drawing", uri));
        try {
            startActivity(Intent.createChooser(send, null));
        } catch (ActivityNotFoundException e) {
            SnapshotProvider.clear();
            Log.w("Inkmosphere", "No share chooser available. The drawing is saved.");
        }
    }

    @Override public boolean dispatchTouchEvent(MotionEvent event) {
        // Android can strip FLAG_CANCELED when dispatching to a child.
        if (paper != null && (event.getFlags() & MotionEvent.FLAG_CANCELED) != 0 && !liftedPalm(event)) {
            paper.cancel();
        }
        return super.dispatchTouchEvent(event);
    }

    private static boolean liftedPalm(MotionEvent event) {
        if (event.getActionMasked() != MotionEvent.ACTION_POINTER_UP ||
                event.getToolType(event.getActionIndex()) != MotionEvent.TOOL_TYPE_FINGER) return false;
        for (int i = 0; i < event.getPointerCount(); i++) {
            int tool = event.getToolType(i);
            if (tool == MotionEvent.TOOL_TYPE_STYLUS || tool == MotionEvent.TOOL_TYPE_ERASER) return true;
        }
        return false;
    }

    @Override public boolean onKeyDown(int code, KeyEvent event) {
        if (paper != null && code == KeyEvent.KEYCODE_ENTER && event.hasModifiers(KeyEvent.META_CTRL_ON)) {
            if (event.getRepeatCount() == 0) offer(Paper.share());
            return true;
        }
        return super.onKeyDown(code, event);
    }

    @Override protected void onPause() {
        if (paper != null) paper.cancel();
        super.onPause();
    }

    @Override protected void onDestroy() {
        if (paper != null) {
            paper.close();
            paper = null;
        }
        super.onDestroy();
    }
}
