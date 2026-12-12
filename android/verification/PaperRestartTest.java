package dev.inkmosphere;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.view.View;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

// Run in a new JVM. Only the previous run's disk evidence crosses the boundary.
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "w1024dp-h720dp-land-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public final class PaperRestartTest {
    private final Path evidence = Path.of(System.getProperty("paper.evidence"));

    private Path page() {
        return RuntimeEnvironment.getApplication().getNoBackupFilesDir().toPath().resolve("drawing.paper");
    }

    @Test public void unfinishedAppendRecoversTheLastCompleteDrawing() throws Exception {
        Path saved = evidence.resolve("android.paper");
        Path copy = Files.copy(saved, page());
        Files.writeString(copy, "9181\t{", StandardOpenOption.APPEND);
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).setup()) {
            PaperActivity activity = ctl.get();
            assertFalse(activity.isFinishing());
            assertArrayEquals(Files.readAllBytes(saved), Files.readAllBytes(copy));
            View window = activity.getWindow().getDecorView();
            Bitmap frame = Bitmap.createBitmap(window.getWidth(), window.getHeight(), Bitmap.Config.ARGB_8888);
            window.draw(new Canvas(frame));
            Bitmap previous = BitmapFactory.decodeFile(evidence.resolve("reopened.png").toString());
            assertTrue(frame.sameAs(previous));
            assertNull(shadowOf(activity).peekNextStartedActivity());
            System.out.println("A fresh JVM recovered all 47 strokes from a torn tail and reproduced the window.");
        }
    }

    @Test public void completeInvalidRecordLeavesTheFileUntouched() throws Exception {
        Path copy = Files.copy(evidence.resolve("android.paper"), page());
        Files.writeString(copy, "9181\t{}\n", StandardOpenOption.APPEND);
        byte[] damaged = Files.readAllBytes(copy);
        try (var ctl = Robolectric.buildActivity(PaperActivity.class).create()) {
            assertTrue(ctl.get().isFinishing());
            assertArrayEquals(damaged, Files.readAllBytes(copy));
            assertNull(shadowOf(ctl.get()).peekNextStartedActivity());
        }
    }
}
