package dev.inkmosphere;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.util.Base64;
import android.webkit.PermissionRequest;
import java.io.FileNotFoundException;
import java.time.Duration;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import static org.robolectric.Shadows.shadowOf;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class ProjectActivityTest {
    private static final String HOME = ProjectActivity.ORIGIN;
    private static final String AUDIO = PermissionRequest.RESOURCE_AUDIO_CAPTURE;
    private ProjectActivity app;
    private static class Request extends PermissionRequest {
        private final Uri origin;
        private final String[] resources;
        String[] granted;
        boolean denied;
        Request(String url, String... resources) {
            this.origin = Uri.parse(url);
            this.resources = resources;
        }
        public Uri getOrigin() { return origin; }
        public String[] getResources() { return resources; }
        public void grant(String[] resources) { granted = resources; }
        public void deny() { denied = true; }
    }

    @Before public void open() {
        app = Robolectric.buildActivity(ProjectActivity.class).setup().get();
        SnapshotProvider.clear();
    }

    @Test public void launchesOnlyBundledResources() throws Exception {
        assertEquals(HOME+"/index.html", shadowOf(app.paper).getLastLoadedUrl());
        assertFalse(app.paper.getSettings().getAllowFileAccess());
        assertFalse(app.paper.getSettings().getAllowContentAccess());
        for (String path : new String[]{"/index.html","/paper.js","/model.tar.gz","/paper.wasm","/sample.json"}) {
            var result = app.local(Uri.parse(HOME+path), "GET");
            assertEquals(path, 200, result.getStatusCode());
            try (var stream = result.getData()) { assertTrue(stream.read() >= 0); }
        }
        for (String url : new String[]{"https://invalid.example/paper.js", "file:///index.html",
                HOME+".invalid/index.html", HOME+"/../paper.js", HOME+"/%2e%2e/paper.js", HOME+"/secret.txt"}) {
            assertEquals(404, app.local(Uri.parse(url),"GET").getStatusCode());
        }
        assertEquals(404, app.local(Uri.parse(HOME+"/index.html"),"POST").getStatusCode());
        assertNull(shadowOf(app).peekNextStartedActivity());
        app.onNewIntent(new Intent(ProjectActivity.SAMPLE));
        assertEquals(HOME+"/index.html?sample", shadowOf(app.paper).getLastLoadedUrl());
        app.onNewIntent(new Intent(Intent.ACTION_VIEW, Uri.parse("https://invalid.example/")));
        assertEquals(HOME+"/index.html", shadowOf(app.paper).getLastLoadedUrl());
    }

    @Test public void ordinaryIntentsCannotPairOrEnableReview() throws Exception {
        app.onNewIntent(new Intent("dev.inkmosphere.project.LINK").putExtra("ticket", "foreign"));
        assertFalse(app.new Device().linked());
        assertFalse(app.surface.performAccessibilityAction(ProjectActivity.FIRST_ACTION + 6, null));
        var manager = app.getPackageManager();
        var info = manager.getActivityInfo(new android.content.ComponentName(app, LinkedActivity.class), 0);
        assertEquals(Manifest.permission.DUMP, info.permission);
        var permissions = java.util.List.of(manager.getPackageInfo(app.getPackageName(),
                PackageManager.GET_PERMISSIONS).requestedPermissions);
        assertTrue(permissions.contains(Manifest.permission.MODIFY_AUDIO_SETTINGS));
        assertFalse(permissions.contains(Manifest.permission.INTERNET));
    }

    @Test public void linkedPaperReviewsInPlaceAndNeverLaunchesTheChooser() {
        var linked = Robolectric.buildActivity(LinkedActivity.class).setup().get();
        var device = linked.new Device();
        assertTrue(device.linked());
        assertFalse(device.offer(PNG));
        for (int i = 0; i < 2; ++i) {
            assertTrue(linked.surface.performAccessibilityAction(ProjectActivity.FIRST_ACTION + 6 + i, null));
            String command = i == 0 ? "keep" : "dismiss";
            assertTrue(shadowOf(linked.paper).getLastEvaluatedJavascript().contains("'" + command + "'"));
        }
        assertNull(shadowOf(linked).peekNextStartedActivity());
    }

    @Test public void microphoneGrantsAreOriginAndResourceSpecific() {
        shadowOf(app.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
        for (Request req : new Request[]{new Request(HOME+".invalid", AUDIO),
                new Request(HOME, PermissionRequest.RESOURCE_VIDEO_CAPTURE),
                new Request(HOME, AUDIO, PermissionRequest.RESOURCE_VIDEO_CAPTURE)}) {
            app.ask(req);
            assertTrue(req.denied);
            assertNull(req.granted);
        }
        Request good = new Request(HOME+"/", AUDIO);
        app.ask(good);
        assertArrayEquals(new String[]{AUDIO}, good.granted);
        app.onPause();
        Request background = new Request(HOME, AUDIO);
        app.ask(background);
        assertTrue(background.denied);
    }

    @Test public void accessibilityActionsHaveSeparateNativeNamesAndCommands() {
        var manager = app.getSystemService(android.view.accessibility.AccessibilityManager.class);
        shadowOf(manager).setTouchExplorationEnabled(true);
        assertTrue(app.new Device().screenReader());
        var node = app.surface.createAccessibilityNodeInfo();
        String[] labels = {"Start recording", "Stop recording", "Cancel recording",
                           "Read voice note", "Share with agent", "Play or stop diagram"};
        String[] commands = {"start", "stop", "cancel", "read", "share", "play"};
        for (int i = 0; i < labels.length; ++i) {
            int id = ProjectActivity.FIRST_ACTION + i;
            var action = node.getActionList().stream().filter(a -> a.getId() == id).findFirst();
            assertEquals(labels[i], action.orElseThrow().getLabel());
            assertTrue(app.surface.performAccessibilityAction(id, null));
            assertEquals("window.dispatchEvent(new CustomEvent('inkcommand',{detail:'"
                         + commands[i] + "'}))", shadowOf(app.paper).getLastEvaluatedJavascript());
        }
        app.onPause();
        assertFalse(app.surface.performAccessibilityAction(ProjectActivity.FIRST_ACTION, null));
        assertNull(shadowOf(app).peekNextStartedActivity());
    }

    @Test public void microphoneDenialCannotBeUsedToGrantAudio() {
        shadowOf(app.getApplication()).denyPermissions(Manifest.permission.RECORD_AUDIO);
        Request request = new Request(HOME, AUDIO);
        app.ask(request);
        assertSame(request, app.pending);
        app.onRequestPermissionsResult(21, new String[]{Manifest.permission.RECORD_AUDIO}, new int[]{-1});
        assertTrue(request.denied);
        assertNull(request.granted);
        assertNull(app.pending);
    }

    private Uri offered() {
        Intent chooser = shadowOf(app).getNextStartedActivity();
        assertEquals(Intent.ACTION_CHOOSER, chooser.getAction());
        Intent send = chooser.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
        assertEquals(Intent.ACTION_SEND, send.getAction());
        assertEquals("image/png", send.getType());
        assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION,
                send.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION));
        assertNull(send.getPackage());
        assertNull(send.getComponent());
        assertNull(send.getStringExtra(Intent.EXTRA_TEXT));
        Uri uri = send.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class);
        assertEquals("dev.inkmosphere.project.snapshot", uri.getAuthority());
        assertEquals(uri, send.getClipData().getItemAt(0).getUri());
        return uri;
    }

    private static final String PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";

    @Test public void chooserReadsOnlyCurrentPngUntilExpiry() throws Exception {
        var device = app.new Device();
        assertFalse(device.offer("bad"));
        assertNull(shadowOf(app).peekNextStartedActivity());
        assertTrue(device.offer(PNG));
        Uri first = offered();
        var resolver = app.getContentResolver();
        try (var stream = resolver.openInputStream(first)) {
            assertArrayEquals(Base64.decode(PNG, Base64.NO_WRAP), stream.readAllBytes());
        }
        assertTrue(device.offer(PNG));
        Uri second = offered();
        assertNotEquals(first, second);
        assertThrows(FileNotFoundException.class, ()->resolver.openInputStream(first));
        assertThrows(FileNotFoundException.class, ()->resolver.openOutputStream(second));
        shadowOf(android.os.Looper.getMainLooper()).idleFor(Duration.ofMinutes(6));
        assertThrows(FileNotFoundException.class, ()->resolver.openInputStream(second));
    }
}
