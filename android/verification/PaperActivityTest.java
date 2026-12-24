package dev.inkmosphere;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.ViewGroup;
import android.view.MotionEvent;
import static android.view.MotionEvent.*;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.content.Intent;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.graphics.BitmapFactory;
import android.os.Looper;
import java.time.Duration;
import java.security.MessageDigest;
import java.util.HexFormat;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import static org.robolectric.Shadows.shadowOf;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35,
        qualifiers = "w400dp-h700dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class PaperActivityTest {
    private PaperActivity activity;
    private PaperView paper;
    private long timestamp;
    private long start;
    private static final int F = TOOL_TYPE_FINGER;
    private static final int SECOND = 1 << ACTION_POINTER_INDEX_SHIFT;
    private final Path evidence = Path.of(System.getProperty("paper.evidence"));

    private void launch(PaperActivity a) {
        activity = a;
        assertFalse(a.isFinishing());
        ViewGroup host = a.findViewById(android.R.id.content);
        assertEquals(1, host.getChildCount());
        paper = (PaperView)host.getChildAt(0);
        assertEquals("dev.inkmosphere", activity.getPackageName());
        int[] loc = new int[2];
        paper.getLocationOnScreen(loc);
        assertArrayEquals(new int[] {0, 0}, loc);
        assertNull(a.getActionBar());
        System.out.printf(java.util.Locale.ROOT, "Activity %dx%d, density %.1f%n", paper.getWidth(), paper.getHeight(),
                paper.getResources().getDisplayMetrics().density);
    }

    private void event(int action, int... samples) {
        dispatch(action, 0, samples);
    }

    private void dispatch(int action, int flags, int... samples) {
        int count = samples.length / 4;
        PointerProperties[] ids = new PointerProperties[count];
        PointerCoords[] coords = new PointerCoords[count];
        for (int i = 0; i < count; i++) {
            ids[i] = new PointerProperties();
            ids[i].id = samples[i*4];
            ids[i].toolType = samples[i*4+1];
            coords[i] = new PointerCoords();
            coords[i].x = samples[i*4+2];
            coords[i].y = samples[i*4+3];
            coords[i].pressure = .6f;
        }
        timestamp += 16;
        if (action == ACTION_DOWN) start = timestamp;
        MotionEvent e = MotionEvent.obtain(start, timestamp, action, count, ids, coords,
                0, 0, 1, 1, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, flags);
        try { assertTrue(activity.dispatchTouchEvent(e)); } finally { e.recycle(); }
    }

    private Bitmap frame(String name) throws IOException {
        Bitmap image = Bitmap.createBitmap(paper.getWidth(), paper.getHeight(), Bitmap.Config.ARGB_8888);
        activity.getWindow().getDecorView().draw(new Canvas(image));
        try (OutputStream out = Files.newOutputStream(evidence.resolve(name + ".png"))) {
            assertTrue(image.compress(Bitmap.CompressFormat.PNG, 100, out));
        }
        return image;
    }

    private int drawnFrames;
    private int panFrames;
    private void capture(String part, int index) throws IOException {
        if (Boolean.getBoolean("paper.record")) {
            frame(String.format(java.util.Locale.ROOT, "%s-%04d", part, index)).recycle();
        }
    }

    private void swipe() {
        swipe(0);
    }

    private void swipe(int flags) {
        event(ACTION_DOWN, 13,F,60,420);
        event(ACTION_POINTER_DOWN | (1 << ACTION_POINTER_INDEX_SHIFT), 13,F,60,420, 7,F,150,420);
        event(ACTION_POINTER_DOWN | (2 << ACTION_POINTER_INDEX_SHIFT), 13,F,60,420, 7,F,150,420, 9,F,240,420);
        event(ACTION_MOVE, 9,F,240,305, 13,F,60,305, 7,F,150,305);
        dispatch(ACTION_POINTER_UP | SECOND, flags, 9,F,240,305, 13,F,60,305, 7,F,150,305);
        event(ACTION_POINTER_UP, 9,F,240,305, 7,F,150,305);
        assertNull(shadowOf(activity).peekNextStartedActivity());
        event(ACTION_UP, 7,F,150,305);
    }

    private Uri takeImage() {
        Intent chooser = shadowOf(activity).getNextStartedActivity();
        assertNotNull("Expected a chooser after the last finger lifted", chooser);
        assertEquals(Intent.ACTION_CHOOSER, chooser.getAction());
        Intent send = chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        assertEquals(Intent.ACTION_SEND, send.getAction());
        assertEquals("image/png", send.getType());
        assertTrue((send.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0);
        assertEquals(0, send.getFlags() & Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        assertNull(send.getPackage());
        assertNull(send.getComponent());
        assertNull(send.getStringExtra(Intent.EXTRA_TEXT));
        Uri uri = send.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class);
        assertEquals("content", uri.getScheme());
        assertEquals("dev.inkmosphere.snapshot", uri.getAuthority());
        assertTrue((chooser.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0);
        assertEquals(0, chooser.getFlags() & Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        assertEquals(uri, chooser.getClipData().getItemAt(0).getUri());
        assertEquals(1, send.getClipData().getItemCount());
        assertEquals(uri, send.getClipData().getItemAt(0).getUri());
        assertNull(shadowOf(activity).getNextStartedActivity());
        return uri;
    }

    private byte[] read(Uri uri) throws Exception {
        var resolver = activity.getContentResolver();
        assertEquals("image/png", resolver.getType(uri));
        try (var in = resolver.openInputStream(uri);
             var cursor = resolver.query(uri, null, null, null, null)) {
            assertTrue(cursor.moveToFirst());
            long size = cursor.getLong(cursor.getColumnIndexOrThrow(OpenableColumns.SIZE));
            // Robolectric backs a pipe with a temporary file. A read at EOF
            // can return early while Android's asynchronous writer is active.
            long deadline = System.nanoTime() + Duration.ofSeconds(4).toNanos();
            while (in.available() < size && System.nanoTime() < deadline) Thread.sleep(2);
            byte[] data = in.readAllBytes();
            assertEquals(size, data.length);
            assertNotNull(BitmapFactory.decodeByteArray(data, 0, data.length));
            assertEquals(2, cursor.getColumnCount());
            assertEquals("Inkmosphere.png", cursor.getString(cursor.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME)));
            return data;
        }
    }

    private Path journal() {
        return activity.getNoBackupFilesDir().toPath().resolve("drawing.paper");
    }

    private void pan(int dx) throws IOException {
        int x = dx > 0 ? 110 : 788;
        event(ACTION_DOWN, 5,F,x,380);
        event(ACTION_POINTER_DOWN | SECOND, 5,F,x,380, 6,F,x+100,380);
        for (int i = 1; i <= 24; i++) {
            int at = x + dx*i/24;
            event(ACTION_MOVE, 6,F,at+100,380, 5,F,at,380);
            capture("pan", ++panFrames);
        }
        event(ACTION_POINTER_UP | SECOND, 6,F,x+dx+100,380, 5,F,x+dx,380);
        event(ACTION_UP, 6,F,x+dx+100,380);
    }

    private void workflow() throws Exception {
        int count = 0;
        for (String path : Files.readAllLines(Path.of("../examples/workflow.txt"))) {
            String[] coords = path.split(" ");
            for (int i = 0; i < coords.length; i += 2) {
                int action = i == 0 ? ACTION_DOWN : i == coords.length-2 ? ACTION_UP : ACTION_MOVE;
                event(action, 8,F,Integer.parseInt(coords[i]),Integer.parseInt(coords[i+1]));
                if (action == ACTION_UP || i % 6 == 0) capture("stroke", ++drawnFrames);
            }
            count++;
            if (count == 9 || count == 26) frame("draw-" + count);
        }
        assertEquals(47, count);
        assertEquals(47, Files.readAllLines(journal()).size());
    }

    @Test @Config(qualifiers = "w1024dp-h720dp-land-mdpi")
    public void shareTheWholeOffscreenDiagramAndReopen() throws Exception {
        byte[] saved;
        byte[] image;
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            Bitmap blank = frame("empty");
            assertTrue(blank.sameAs(frameOfBlank()));
            pan(678);
            pan(678);
            workflow();
            saved = Files.readAllBytes(journal());
            Files.write(evidence.resolve("android.paper"), saved);
            Bitmap drawn = frame("diagram");
            assertFalse(drawn.sameAs(blank));
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(3));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            pan(-678);
            pan(-678);
            assertTrue(frame("offscreen").sameAs(blank));
            assertArrayEquals(saved, Files.readAllBytes(journal()));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            swipe();
            image = read(takeImage());
            Files.write(evidence.resolve("android-share.png"), image);
            String digest = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(image));
            // Blood read_sheet on Linux. tests/blood/android.py also compares
            // these bytes with the live MCP and the pinned 119eba2 picture.
            assertEquals("70b0910e24890063fb4a0d8dcf6349ffd0c03a44569d1c127f3b5a526e0bafbe", digest);
            assertTrue(frame("after-share").sameAs(blank));
            pan(678);
            pan(678);
            assertTrue(frame("recovered").sameAs(drawn));
            pan(-678);
            pan(-678);
            assertArrayEquals(saved, Files.readAllBytes(journal()));
            System.out.println("47 strokes, no shares while drawing or panning. One gesture shared the complete offscreen drawing.");
        }
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            assertArrayEquals(saved, Files.readAllBytes(journal()));
            assertFalse(frame("reopened").sameAs(frameOfBlank()));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            swipe();
            assertArrayEquals(image, read(takeImage()));
            assertArrayEquals(saved, Files.readAllBytes(journal()));
            System.out.println("Reopened the saved drawing. Both attachments matched the Linux MCP image byte for byte.");
        }
    }

    private Bitmap frameOfBlank() {
        Bitmap b = Bitmap.createBitmap(paper.getWidth(), paper.getHeight(), Bitmap.Config.ARGB_8888);
        b.eraseColor(0xfffdfcf8);
        return b;
    }

    @Test public void drawsAndRequestsOneImage() throws Exception {
        try(var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            assertEquals(0xfffdfcf8, frame("blank").getPixel(72,140));
            event(ACTION_DOWN, 3,F,72,140);
            event(ACTION_MOVE, 3,F,145,190);
            event(ACTION_UP, 3,F,252,140);
            assertEquals(0xff202d3b, frame("ink").getPixel(145,190));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            swipe();
            Uri uri = takeImage();
            var provider = activity.getPackageManager().resolveContentProvider(uri.getAuthority(), 0);
            assertNotNull(provider);
            assertFalse(provider.exported);
            assertTrue(provider.grantUriPermissions);
            byte[] png = read(uri);
            Files.write(evidence.resolve("shared.png"),png);
            var resolver = activity.getContentResolver();
            assertThrows(FileNotFoundException.class, () -> resolver.openFileDescriptor(uri, "rw"));
            Uri sibling = uri.buildUpon().appendPath("drawing.paper").build();
            assertThrows(FileNotFoundException.class, () -> resolver.openFileDescriptor(sibling, "r"));
            swipe();
            Uri second = takeImage();
            assertNotEquals(uri, second);
            assertThrows(FileNotFoundException.class, () -> resolver.openFileDescriptor(uri, "r"));
            assertArrayEquals(png, read(second));
            org.robolectric.shadows.ShadowSystemClock.advanceBy(Duration.ofMinutes(5));
            assertThrows(FileNotFoundException.class, () -> resolver.openFileDescriptor(second, "r"));
        }
    }

    @Test public void missingChooserKeepsThePageAndALaterShareStaysFrozen() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            event(ACTION_DOWN, 3,F,20,150);
            event(ACTION_UP, 3,F,225,160);
            byte[] saved = Files.readAllBytes(journal());
            // The test profile has no installed Activity for ACTION_CHOOSER.
            var app = shadowOf(activity.getApplication());
            app.checkActivities(true);
            try {
                swipe();
                assertNull(shadowOf(activity).peekNextStartedActivity());
                assertFalse(activity.isFinishing());
                assertArrayEquals(saved, Files.readAllBytes(journal()));
            } finally {
                app.checkActivities(false);
            }
            swipe();
            Uri first = takeImage();
            byte[] original = read(first);
            event(ACTION_DOWN, 3,F,25,230);
            event(ACTION_UP, 3,F,225,241);
            assertNull(shadowOf(activity).peekNextStartedActivity());
            assertArrayEquals(original, read(first));
            swipe();
            assertFalse(java.util.Arrays.equals(original, read(takeImage())));
            assertEquals(2, Files.readAllLines(journal()).size());
        }
    }

    @Test public void circlesPinchesCancellationsAndPausesStayPrivate() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            swipe();
            assertNull(shadowOf(activity).peekNextStartedActivity());
            event(ACTION_DOWN, 3,F,80,110);
            event(ACTION_MOVE, 3,F,80,240);
            event(ACTION_MOVE, 3,F,240,240);
            event(ACTION_MOVE, 3,F,240,110);
            event(ACTION_UP, 3,F,80,110);
            byte[] bytes = Files.readAllBytes(journal());
            assertEquals(1, Files.readAllLines(journal()).size());
            Bitmap original = frame("closed-ink");
            event(ACTION_DOWN, 5,F,60,380);
            event(ACTION_MOVE, 5,F,270,325);
            event(ACTION_CANCEL, 5,F,270,325);
            assertTrue(frame("canceled").sameAs(original));
            event(ACTION_DOWN, 5,TOOL_TYPE_STYLUS,60,380);
            event(ACTION_POINTER_DOWN | SECOND, 5,TOOL_TYPE_STYLUS,60,380, 1,F,240,330);
            dispatch(ACTION_POINTER_UP, MotionEvent.FLAG_CANCELED, 5,TOOL_TYPE_STYLUS,70,320, 1,F,240,330);
            event(ACTION_UP, 1,F,240,330);
            assertArrayEquals(bytes, Files.readAllBytes(journal()));
            swipe(MotionEvent.FLAG_CANCELED);
            assertNull(shadowOf(activity).peekNextStartedActivity());

            // Incomplete share and an extra finger arriving during a pan.
            event(ACTION_DOWN, 3,F,80,410);
            event(ACTION_POINTER_DOWN | SECOND, 3,F,80,410, 6,F,280,410);
            event(ACTION_POINTER_DOWN | 2*SECOND, 3,F,80,410, 6,F,280,410, 7,F,170,410);
            event(ACTION_MOVE, 3,F,80,250, 6,F,280,250, 7,F,170,250);
            event(ACTION_CANCEL, 3,F,80,250, 6,F,280,250, 7,F,170,250);

            event(ACTION_DOWN, 3,F,80,410);
            event(ACTION_POINTER_DOWN | SECOND, 3,F,80,410, 6,F,280,410);
            event(ACTION_MOVE, 3,F,80,380, 6,F,280,380);
            event(ACTION_POINTER_DOWN | 2*SECOND, 3,F,80,380, 6,F,280,380, 7,F,170,380);
            event(ACTION_MOVE, 3,F,80,220, 6,F,280,220, 7,F,170,220);
            event(ACTION_POINTER_UP | 2*SECOND, 3,F,80,220, 6,F,280,220, 7,F,170,220);
            event(ACTION_POINTER_UP | SECOND, 3,F,80,220, 6,F,280,220);
            event(ACTION_UP, 3,F,80,220);

            event(ACTION_DOWN, 7,F,100,220);
            event(ACTION_POINTER_DOWN | SECOND, 7,F,100,220, 3,F,200,220);
            event(ACTION_MOVE, 3,F,250,220, 7,F,50,220);
            event(ACTION_POINTER_UP, 3,F,250,220, 7,F,50,220);
            event(ACTION_MOVE, 7,F,200,460);
            event(ACTION_UP, 7,F,200,460);
            assertEquals(2.0, Paper.frame(false)[0], 1e-6);
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(45));
            assertArrayEquals(bytes, Files.readAllBytes(journal()));
            assertNull(shadowOf(activity).peekNextStartedActivity());
        }
    }

    @Test @Config(qualifiers = "w400dp-h700dp-xhdpi")
    public void stylusIgnoresThePalmAndUsesLogicalCoordinates() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            int s = TOOL_TYPE_STYLUS;
            event(ACTION_DOWN, 4,F,700,318);
            event(ACTION_POINTER_DOWN | SECOND, 4,F,700,318, 3,s,100,240);
            event(ACTION_MOVE, 3,s,240,270, 4,F,710,380);
            event(ACTION_POINTER_UP, 3,s,420,246, 4,F,710,380);
            event(ACTION_UP, 4,F,710,385);
            assertEquals(1, Files.readAllLines(journal()).size());
            assertTrue(Files.readString(journal()).contains("[[50,120],[120,135],[210,123]]"));
            Bitmap ink = frame("stylus");
            assertEquals(0xff202d3b, ink.getPixel(240,270));
            assertEquals(0xfffdfcf8, ink.getPixel(700,318));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            swipe();
            assertNull("A 57.5dp swipe is too short", shadowOf(activity).peekNextStartedActivity());
            for (int repeat = 0; repeat < 3; repeat++) {
                activity.dispatchKeyEvent(new KeyEvent(0, 0, KeyEvent.ACTION_DOWN,
                        KeyEvent.KEYCODE_ENTER, repeat, KeyEvent.META_CTRL_ON));
            }
            read(takeImage());
        }
    }

    @Test public void palmRejectionDoesNotEraseThePenInProgress() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            int pen = TOOL_TYPE_STYLUS;
            event(ACTION_DOWN, 8,pen,40,120);
            event(ACTION_MOVE, 8,pen,110,130);
            event(ACTION_POINTER_DOWN | SECOND, 8,pen,110,130, 2,F,330,450);
            dispatch(ACTION_POINTER_UP | SECOND, MotionEvent.FLAG_CANCELED, 8,pen,110,130, 2,F,330,450);
            event(ACTION_MOVE, 8,pen,170,100);
            event(ACTION_UP, 8,pen,210,90);
            assertEquals(1, Files.readAllLines(journal()).size());
            assertTrue(Files.readString(journal()).contains("[[40,120],[110,130],[170,100],[210,90]]"));
            assertNull(shadowOf(activity).peekNextStartedActivity());
        }
    }

    private void sideways(int dx, int dy) {
        event(ACTION_DOWN, 3,F,120,450);
        event(ACTION_POINTER_DOWN | SECOND, 3,F,120,450, 2,F,200,450);
        event(ACTION_POINTER_DOWN | 2*SECOND, 3,F,120,450, 2,F,200,450, 7,F,280,450);
        int y = 450+dy;
        event(ACTION_MOVE, 7,F,280+dx,y, 3,F,120+dx,y, 2,F,200+dx,y);
        event(ACTION_POINTER_UP | SECOND, 7,F,280+dx,y, 3,F,120+dx,y, 2,F,200+dx,y);
        event(ACTION_POINTER_UP, 7,F,280+dx,y, 2,F,200+dx,y);
        event(ACTION_UP, 2,F,200+dx,y);
        assertNull(shadowOf(activity).peekNextStartedActivity());
    }

    @Test public void invertedPenLiftsOnlyTheTouchedStrokeAfterPinching() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            event(ACTION_DOWN, 1,F,90,250);
            event(ACTION_UP, 1,F,230,250);
            swipe();
            byte[] lower = read(takeImage());
            event(ACTION_DOWN, 1,F,90,130);
            event(ACTION_UP, 1,F,230,130);
            event(ACTION_DOWN, 3,F,100,160);
            event(ACTION_POINTER_DOWN | SECOND, 3,F,100,160, 7,F,200,160);
            event(ACTION_MOVE, 7,F,270,180, 3,F,70,180);
            event(ACTION_POINTER_UP, 7,F,270,180, 3,F,70,180);
            event(ACTION_UP, 3,F,70,180);
            Bitmap before = frame("correction-original");
            assertEquals(0xff202d3b, before.getPixel(190,120));
            assertEquals(0xff202d3b, before.getPixel(190,360));

            int eraser = TOOL_TYPE_ERASER;
            event(ACTION_DOWN, 8,eraser,190,120);
            dispatch(ACTION_UP, FLAG_CANCELED, 8,eraser,190,120);
            sideways(-96, -100);
            assertEquals(2, Files.readAllLines(journal()).size());
            event(ACTION_DOWN, 8,eraser,190,120);
            event(ACTION_POINTER_DOWN | SECOND, 8,eraser,190,120, 1,F,280,460);
            dispatch(ACTION_POINTER_UP | SECOND, FLAG_CANCELED, 8,eraser,190,120, 1,F,280,460);
            event(ACTION_MOVE, 8,eraser,190,360);
            assertTrue(before.sameAs(frame("correction-before-lift")));
            event(ACTION_UP, 8,eraser,190,360);
            Bitmap erased = frame("correction-erased");
            assertEquals(0xfffdfcf8, erased.getPixel(190,120));
            assertEquals(0xff202d3b, erased.getPixel(190,360));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            sideways(-96, 0);
            assertTrue(before.sameAs(frame("correction-undo")));
            sideways(96, 0);
            assertTrue(erased.sameAs(frame("correction-redo")));
            assertEquals(5, Files.readAllLines(journal()).size());
            swipe();
            assertArrayEquals(lower, read(takeImage()));
            System.out.println("Eraser at 2x, cancellation, palm, diagonal, Undo, Redo and corrected share passed.");
        }
    }

    @Test public void writingOverASavedPageOnlyTransfersTheMovingStroke() throws Exception {
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            launch(ctl.get());
            for (int i = 0; i < 100; ++i) {
                int y = 40 + i * 5;
                event(ACTION_DOWN, 3,F,40,y);
                for (int n = 1; n < 119; ++n) event(ACTION_MOVE, 3,F,40+n*2,y+n%2);
                event(ACTION_UP, 3,F,278,y+1);
            }
            Bitmap saved = frame("dense");
            assertEquals(0xff202d3b, saved.getPixel(40,40));
            assertEquals(0xfffdfcf8, saved.getPixel(100,615));
            event(ACTION_DOWN, 3,F,40,615);
            event(ACTION_MOVE, 3,F,190,615);
            Bitmap live = frame("dense-in-progress");
            assertEquals(saved.getPixel(40,40), live.getPixel(40,40));
            assertEquals(0xff202d3b, live.getPixel(100,615));
            // Zoom, point count and two coordinate pairs, independent of saved ink.
            int liveFloats = Paper.frame(false).length;
            int savedFloats = Paper.frame(true).length;
            assertEquals(6, liveFloats);
            assertEquals(24101, savedFloats);
            System.out.printf("12,000 saved points. Saved layer %d floats. Live stroke %d floats.%n",
                    savedFloats, liveFloats);
            event(ACTION_CANCEL, 3,F,210,615);
            assertTrue(saved.sameAs(frame("dense-canceled")));
            assertEquals(100, Files.readAllLines(journal()).size());
            assertNull(shadowOf(activity).peekNextStartedActivity());
        }
    }
}
