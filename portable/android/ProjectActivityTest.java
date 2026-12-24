package dev.inkmosphere;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;
import android.util.Base64;
import android.webkit.PermissionRequest;
import android.webkit.WebViewClient;
import java.io.FileNotFoundException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;
import org.robolectric.shadows.ShadowTextToSpeech;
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

    @Test public void replayEveryBloodWebViewTransition() throws Exception {
        var file = Path.of(System.getProperty("inkmosphere.lifecycle"));
        var edges = new JSONArray(Files.readString(file));
        assertEquals(90, edges.length());
        for (int i = 0; i < edges.length(); ++i) {
            var edge = edges.getJSONObject(i);
            var before = edge.getJSONObject("before");
            var after = edge.getJSONObject("after");
            String trace = edge.toString();
            boolean linked = before.getBoolean("linked");
            try (var ctl = linked ? Robolectric.buildActivity(LinkedActivity.class)
                                  : Robolectric.buildActivity(ProjectActivity.class)) {
                ProjectActivity page = ctl.setup().get();
                shadowOf(page.getApplication()).denyPermissions(Manifest.permission.RECORD_AUDIO);
                var web = page.paper;
                WebViewClient client = web.getWebViewClient();
                var chrome = web.getWebChromeClient();
                var prompt = new Request(HOME, AUDIO);
                if (before.getBoolean("pending")) {
                    page.ask(prompt);
                    assertSame(trace, prompt, page.pending);
                    permissionDialog(page, trace);
                }
                switch (before.getString("phase")) {
                    case "Hidden" -> page.onPause();
                    case "Stopped" -> assertTrue(trace, client.onRenderProcessGone(web, null));
                }
                String observed = "Silent";
                switch (edge.getString("input")) {
                    case "Pause" -> page.onPause();
                    case "Resume" -> page.onResume();
                    case "Ask" -> {
                        var next = new Request(HOME, AUDIO);
                        chrome.onPermissionRequest(next);
                        if (next.denied) observed = "Denied";
                        if (page.pending == next) {
                            permissionDialog(page, trace);
                            observed = "Waiting";
                        }
                        assertNull(trace, next.granted);
                    }
                    case "Allow", "Refuse" -> {
                        boolean grant = edge.getString("input").equals("Allow");
                        if (grant) shadowOf(page.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
                        page.onRequestPermissionsResult(21, new String[]{Manifest.permission.RECORD_AUDIO},
                            new int[]{grant ? PackageManager.PERMISSION_GRANTED : PackageManager.PERMISSION_DENIED});
                        if (prompt.granted != null) observed = "Granted";
                        if (prompt.denied) observed = "Denied";
                    }
                    case "Cancel" -> chrome.onPermissionRequestCanceled(prompt);
                    case "Command" -> {
                        if (page.surface.performAccessibilityAction(ProjectActivity.FIRST_ACTION, null)) observed = "Dispatch";
                    }
                    case "Offer" -> {
                        page.new Device().offer(PNG);
                        var chooser = shadowOf(page).getNextStartedActivity();
                        if (chooser != null) {
                            assertEquals(trace, Intent.ACTION_CHOOSER, chooser.getAction());
                            observed = "Chooser";
                        }
                    }
                    case "Gone" -> {
                        boolean closed = page.isFinishing();
                        assertTrue(trace, client.onRenderProcessGone(web, null));
                        if (!closed && page.isFinishing()) observed = "Finish";
                    }
                    default -> fail(trace);
                }
                assertEquals(trace, edge.getString("result"), observed);
                assertNull(trace, shadowOf(page).peekNextStartedActivity());
                assertEquals(trace, after.getBoolean("pending"), page.pending != null);
                boolean stopped = after.getString("phase").equals("Stopped");
                assertEquals(trace, stopped, page.isFinishing());
                assertEquals(trace, stopped, web.getParent() == null);
                assertEquals(trace, after.getString("phase").equals("Visible"),
                    page.surface.performAccessibilityAction(ProjectActivity.FIRST_ACTION, null));
            }
        }
    }

    private static void permissionDialog(ProjectActivity page, String trace) {
        var intent = shadowOf(page).getNextStartedActivity();
        assertNotNull(trace, intent);
        assertEquals(trace, "android.content.pm.action.REQUEST_PERMISSIONS", intent.getAction());
    }

    private Voice installVoice(String name, int quality) {
        var voice = new Voice(name, Locale.US, quality, Voice.LATENCY_NORMAL, false, Set.of());
        ShadowTextToSpeech.addVoice(voice);
        return voice;
    }

    private void ready(TextToSpeech engine) {
        shadowOf(engine).getOnInitListener().onInit(TextToSpeech.SUCCESS);
        shadowOf(android.os.Looper.getMainLooper()).idle();
    }

    @Test public void readbackChoosesHighestQualityInstalledEnglishAndHonorsTies() {
        var basic = installVoice("basic", Voice.QUALITY_NORMAL);
        var clear = installVoice("clear", Voice.QUALITY_HIGH);
        var device = app.new Device();
        device.readBack("first note", 1);
        var engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        engine.setVoice(basic);
        ready(engine);
        assertEquals(clear, engine.getVoice());
        assertEquals("first note", shadowOf(engine).getLastSpokenText());

        var preferred = installVoice("preferred", Voice.QUALITY_HIGH);
        device.readBack("second note", 2);
        engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        engine.setVoice(preferred);
        ready(engine);
        assertEquals(preferred, engine.getVoice());
        assertEquals("second note", shadowOf(engine).getLastSpokenText());
    }

    @Test public void readbackNeverUsesOnlineMissingOrNonEnglishVoices() {
        ShadowTextToSpeech.addVoice(new Voice("online", Locale.US, Voice.QUALITY_VERY_HIGH,
                Voice.LATENCY_NORMAL, true, Set.of()));
        ShadowTextToSpeech.addVoice(new Voice("missing", Locale.US, Voice.QUALITY_HIGH,
                Voice.LATENCY_NORMAL, false, Set.of(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)));
        ShadowTextToSpeech.addVoice(new Voice("error", Locale.US, Voice.QUALITY_HIGH,
                Voice.LATENCY_NORMAL, false, null));
        ShadowTextToSpeech.addVoice(new Voice("french", Locale.FRANCE, Voice.QUALITY_HIGH,
                Voice.LATENCY_NORMAL, false, Set.of()));
        app.new Device().readBack("private draft", 1);
        var engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(engine);
        assertNull(shadowOf(engine).getLastSpokenText());
        assertTrue(shadowOf(engine).isShutdown());
        assertTrue(shadowOf(app.paper).getLastEvaluatedJavascript().contains("job:1,warning:true"));
    }

    @Test public void readbackReportsCompletionWithoutTheTextAndReleasesTheVoice() {
        installVoice("local", Voice.QUALITY_HIGH);
        var device = app.new Device();
        assertFalse(device.readBack("", 1));
        assertFalse(device.readBack("private", 0));
        assertTrue(device.readBack("private", 12));
        var first = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(first);
        var done = shadowOf(app.paper).getLastEvaluatedJavascript();
        assertEquals("window.dispatchEvent(new CustomEvent('inkreadend',{detail:{job:12,warning:false}}))", done);
        assertTrue(shadowOf(first).isShutdown());
        assertTrue(device.readBack("second", 13));
        var second = ShadowTextToSpeech.getLastTextToSpeechInstance();
        shadowOf(second).getOnInitListener().onInit(TextToSpeech.ERROR);
        shadowOf(android.os.Looper.getMainLooper()).idle();
        var failed = shadowOf(app.paper).getLastEvaluatedJavascript();
        assertEquals("window.dispatchEvent(new CustomEvent('inkreadend',{detail:{job:13,warning:true}}))", failed);
        assertTrue(shadowOf(second).isShutdown());
        shadowOf(first).getUtteranceProgressListener().onError("12");
        shadowOf(android.os.Looper.getMainLooper()).idle();
        assertEquals(failed, shadowOf(app.paper).getLastEvaluatedJavascript());
    }

    @Implements(TextToSpeech.class)
    public static class DelayedSpeech extends ShadowTextToSpeech {
        @Implementation @Override protected int speak(CharSequence text, int mode, android.os.Bundle params, String id) {
            return TextToSpeech.SUCCESS;
        }
    }

    @Test @Config(shadows = DelayedSpeech.class)
    public void delayedSpeechCannotEndAnotherJobEvenIfTheWebViewReusesItsNumber() {
        installVoice("local", Voice.QUALITY_HIGH);
        var device = app.new Device();
        device.readBack("previous page", 1);
        var old = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(old);
        var late = shadowOf(old).getUtteranceProgressListener();
        device.readBack("new page", 1);
        var current = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(current);
        var active = shadowOf(current).getUtteranceProgressListener();
        var initial = shadowOf(app.paper).getLastEvaluatedJavascript();
        late.onDone("1");
        active.onDone("2");
        shadowOf(android.os.Looper.getMainLooper()).idle();
        assertEquals(initial, shadowOf(app.paper).getLastEvaluatedJavascript());
        assertFalse(shadowOf(current).isShutdown());
        active.onError("1");
        active.onDone("1");
        shadowOf(android.os.Looper.getMainLooper()).idle();
        assertTrue(shadowOf(app.paper).getLastEvaluatedJavascript().contains("job:1,warning:true"));
        assertTrue(shadowOf(current).isShutdown());
    }

    @Implements(TextToSpeech.class)
    public static class DecliningEngine extends ShadowTextToSpeech {
        @Implementation @Override protected int setVoice(Voice voice) {
            return voice.getName().equals("unavailable") ? TextToSpeech.ERROR : super.setVoice(voice);
        }
    }

    @Test @Config(shadows = DecliningEngine.class)
    public void readbackFallsBackWhenTheEngineRejectsItsBestVoice() {
        installVoice("unavailable", Voice.QUALITY_VERY_HIGH);
        var local = installVoice("local", Voice.QUALITY_NORMAL);
        app.new Device().readBack("try again", 1);
        var engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(engine);
        assertEquals(local, engine.getVoice());
        assertEquals("try again", shadowOf(engine).getLastSpokenText());
    }

    @Test public void lateVoiceStartupCannotPlayAReplacedOrBackgroundedNote() {
        installVoice("local", Voice.QUALITY_HIGH);
        var device = app.new Device();
        device.readBack("old", 1);
        var old = ShadowTextToSpeech.getLastTextToSpeechInstance();
        device.readBack("new", 2);
        var current = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(old);
        assertNull(shadowOf(current).getLastSpokenText());
        app.onPause();
        app.onResume();
        ready(current);
        assertNull(shadowOf(current).getLastSpokenText());
    }

    @Test public void rendererLossClosesTheViewAndIgnoresPendingCallbacks() {
        installVoice("local", Voice.QUALITY_HIGH);
        var device = app.new Device();
        device.readBack("private draft", 1);
        var engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        shadowOf(app.getApplication()).denyPermissions(Manifest.permission.RECORD_AUDIO);
        var mic = new Request(HOME, AUDIO);
        app.ask(mic);
        permissionDialog(app, "audio requested");
        var web = app.paper;
        assertTrue(web.getWebViewClient().onRenderProcessGone(web, null));
        assertTrue(app.isFinishing());
        assertNull(app.paper);
        assertNull(web.getParent());
        assertTrue(mic.denied);
        assertTrue(shadowOf(engine).isShutdown());
        app.onPause();
        app.onResume();
        shadowOf(app.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
        app.onRequestPermissionsResult(21, new String[]{Manifest.permission.RECORD_AUDIO},
                                       new int[]{PackageManager.PERMISSION_GRANTED});
        assertNull(mic.granted);
        ready(engine);
        assertNull(shadowOf(engine).getLastSpokenText());
        device.offer(PNG);
        assertNull(shadowOf(app).peekNextStartedActivity());
    }

    @Test public void stopReadBackCancelsStartupAndStopsPlayingSpeech() {
        installVoice("local", Voice.QUALITY_HIGH);
        var device = app.new Device();
        device.readBack("cancel", 1);
        var pending = ShadowTextToSpeech.getLastTextToSpeechInstance();
        device.stopReadBack();
        ready(pending);
        assertNull(shadowOf(pending).getLastSpokenText());
        device.readBack("play", 2);
        var playing = ShadowTextToSpeech.getLastTextToSpeechInstance();
        ready(playing);
        assertEquals("play", shadowOf(playing).getLastSpokenText());
        device.stopReadBack();
        assertTrue(shadowOf(playing).isStopped());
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
