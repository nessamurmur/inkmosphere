package dev.inkmosphere;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.FutureTask;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import static org.junit.Assert.*;

// Also runs under the host JVM's checked JNI table, independently of Robolectric.
public final class NativeTest {
    @Rule public final TemporaryFolder folder = new TemporaryFolder();

    @Test public void handlesAndArrays() throws Exception {
        String path = folder.getRoot().toPath().resolve("Croquis 📝.paper").toString();
        assertThrows(RuntimeException.class, Paper::share);
        Paper.open(path);
        try {
            assertArrayEquals(new float[]{1}, Paper.frame(true), 0);
            assertNull(Paper.share());
            assertThrows(RuntimeException.class, () -> Paper.open(path));
            assertThrows(RuntimeException.class, () -> Paper.touch(0, 0, 0, null));
            assertThrows(RuntimeException.class, () -> Paper.touch(0, 0, 0, new float[3]));
            assertThrows(RuntimeException.class, () -> Paper.touch(0, 0, 0, new float[132]));
            assertThrows(RuntimeException.class, () -> Paper.touch(0, 0, 0, new float[]{0, 3, 0, 0}));
            assertNull(Paper.touch(0, 7, 1, new float[]{7, 2, 3, 5}));
            assertNull(Paper.share());
            assertArrayEquals(new float[]{1, 1, 3, 5}, Paper.frame(false), 0);
            assertNull(Paper.touch(1, 7, 2, new float[]{7, 2, 8, 13}));
            assertArrayEquals(new float[]{1, 2, 3, 5, 8, 13}, Paper.frame(true), 0);
            assertArrayEquals(new float[]{1}, Paper.frame(false), 0);
            assertArrayEquals(new byte[]{-119,80,78,71,13,10,26,10}, Arrays.copyOf(Paper.share(), 8));
            FutureTask<Void> other = new FutureTask<>(() -> {
                assertThrows(RuntimeException.class, Paper::share);
                assertThrows(RuntimeException.class, () -> Paper.open(path));
                return null;
            });
            new Thread(other).start();
            other.get();
        } finally {
            Paper.close();
        }
        Paper.close();
        // More cycles than the number of slots in the host handle table.
        for (int i = 0; i < 1050; i++) {
            Paper.open(path);
            try { assertArrayEquals(new float[]{1, 2, 3, 5, 8, 13}, Paper.frame(true), 0); }
            finally { Paper.close(); }
        }
    }

    @Test public void completeDamageIsPreservedAndAnIncompleteTailIsRecoverable() throws Exception {
        Path path = folder.getRoot().toPath().resolve("open.paper");
        byte[] damaged = "Digital Paper 1\t4\t{}\n".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        Files.write(path, damaged);
        assertThrows(RuntimeException.class, () -> Paper.open(path.toString()));
        assertArrayEquals(damaged, Files.readAllBytes(path));
        Files.write(path, Arrays.copyOf(damaged, damaged.length - 1));
        Paper.open(path.toString());
        try { assertNull(Paper.share()); }
        finally { Paper.close(); }
        assertEquals("Digital Paper 1\t", Files.readString(path));
    }
}
