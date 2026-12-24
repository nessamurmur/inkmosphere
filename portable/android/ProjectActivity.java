package dev.inkmosphere;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.net.Uri;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.util.Base64;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.accessibility.AccessibilityManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.FrameLayout;
import android.widget.Toast;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** This WebView has no INTERNET permission and only loads bundled content. */
public class ProjectActivity extends Activity {
    static final String ORIGIN = "https://appassets.androidplatform.net";
    static final String SAMPLE = "dev.inkmosphere.project.SAMPLE";
    private static final int ASK_AUDIO = 21;
    private static final String POLICY = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; " +
        "worker-src blob:; connect-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";
    private static final Map<String, String> TYPES = Map.of(
        "html", "text/html", "js", "text/javascript", "wasm", "application/wasm",
        "json", "application/json", "css", "text/css", "gz", "application/gzip",
        "bin", "application/octet-stream");
    WebView paper;
    PermissionRequest pending;
    private TextToSpeech speaker;
    private int speechRequest;
    private boolean sample, foreground;
    private AccessibilityManager accessibility;
    private final AccessibilityManager.TouchExplorationStateChangeListener exploration = enabled -> {
        if (paper != null) paper.evaluateJavascript(
            "window.dispatchEvent(new CustomEvent('inkexplore',{detail:" + enabled + "}))", null);
    };
    static final int FIRST_ACTION = 0x7f0b0100;
    private static final String[][] ACTIONS = {
        {"Start recording", "start"}, {"Stop recording", "stop"}, {"Cancel recording", "cancel"},
        {"Read voice note", "read"}, {"Share with agent", "share"}, {"Play or stop diagram", "play"},
        {"Keep proposal", "keep"}, {"Dismiss proposal", "dismiss"}
    };
    FrameLayout surface;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        paper = new WebView(this);
        paper.setBackgroundColor(0xfffdfcf8);
        WebSettings settings = paper.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setGeolocationEnabled(false);
        paper.setWebViewClient(new WebViewClient() {
            @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                // A dead renderer cannot be reused. In particular, a new page
                // must never inherit its pending grant or linked session.
                if (paper == view) {
                    boolean notify = foreground;
                    closePaper();
                    if (notify) {
                        String text = ProjectActivity.this instanceof LinkedActivity
                            ? "Paper stopped. Reconnect from the original chat."
                            : "Paper stopped. Reopen it and check your last stroke.";
                        Toast.makeText(ProjectActivity.this, text, Toast.LENGTH_LONG).show();
                    }
                    finish();
                }
                return true;
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (view == paper && ProjectActivity.this instanceof LinkedActivity linked && url.equals(ORIGIN+"/index.html")) {
                    linked.connect();
                }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest r) {
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest r) {
                return local(r.getUrl(), r.getMethod());
            }
        });
        paper.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) { ask(r); }
            @Override public void onPermissionRequestCanceled(PermissionRequest r) {
                if (pending == r) pending = null;
            }
        });
        paper.addJavascriptInterface(new Device(), "InkAndroid");
        accessibility = getSystemService(AccessibilityManager.class);
        accessibility.addTouchExplorationStateChangeListener(exploration);
        surface = new FrameLayout(this);
        surface.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        surface.setContentDescription("Inkmosphere paper");
        int actionCount = this instanceof LinkedActivity ? ACTIONS.length : ACTIONS.length - 2;
        surface.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                for (int i = 0; i < actionCount; ++i) {
                    info.addAction(new AccessibilityNodeInfo.AccessibilityAction(FIRST_ACTION+i, ACTIONS[i][0]));
                }
            }
            @Override public boolean performAccessibilityAction(View host, int action, Bundle args) {
                int index = action - FIRST_ACTION;
                if (index >= 0 && index < actionCount) {
                    if (!foreground) return false;
                    paper.evaluateJavascript("window.dispatchEvent(new CustomEvent('inkcommand',{detail:'"
                            + ACTIONS[index][1] + "'}))", null);
                    return true;
                }
                return super.performAccessibilityAction(host, action, args);
            }
        });
        surface.addView(paper);
        setContentView(surface);
        showPage(state != null ? state.getBoolean("sample") : isSample(getIntent()));

        ShortcutManager manager = getSystemService(ShortcutManager.class);
        if (manager != null) {
            ShortcutInfo example = new ShortcutInfo.Builder(this, "workflow")
                .setShortLabel("Example diagram")
                .setIntent(new Intent(this, ProjectActivity.class).setAction(SAMPLE)).build();
            try { manager.addDynamicShortcuts(List.of(example)); }
            catch (IllegalStateException ignored) { /* Device locked. */ }
        }
    }

    private boolean isSample(Intent intent) { return SAMPLE.equals(intent.getAction()); }
    private void showPage(boolean example) {
        sample = example;
        paper.loadUrl(ORIGIN + "/index.html" + (sample ? "?sample" : ""));
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        state.putBoolean("sample", sample);
        super.onSaveInstanceState(state);
    }
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (paper != null && sample != isSample(intent)) {
            stopSpeaking();
            showPage(!sample);
        }
    }

    WebResourceResponse local(Uri uri, String method) {
        String path = uri.getEncodedPath();
        if ("GET".equals(method) && "https".equals(uri.getScheme())
                && "appassets.androidplatform.net".equals(uri.getEncodedAuthority())
                && path != null && path.matches("/[a-z]+(?:[.][a-z]+){1,2}")) {
            String type = TYPES.get(path.substring(path.lastIndexOf('.')+1));
            if (type != null) {
                try {
                    InputStream stream = getAssets().open(path.substring(1));
                    return new WebResourceResponse(type, null, 200, "OK",
                        Map.of("Content-Security-Policy", POLICY, "Cache-Control", "no-store",
                               "X-Content-Type-Options", "nosniff"), stream);
                } catch (IOException ignored) { /* Never fall through to network. */ }
            }
        }
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Missing",
            Map.of(), new ByteArrayInputStream(new byte[0]));
    }

    void ask(PermissionRequest req) {
        String origin = req.getOrigin().toString();
        if (!foreground || pending != null || !(origin.equals(ORIGIN) || origin.equals(ORIGIN+"/"))
                || !Arrays.equals(req.getResources(), new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE})) {
            req.deny();
        } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            req.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else {
            pending = req;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, ASK_AUDIO);
        }
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        super.onRequestPermissionsResult(code, names, results);
        if (code != ASK_AUDIO || pending == null) return;
        PermissionRequest target = pending;
        pending = null;
        if (results.length == 1 && results[0] == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                && foreground) {
            target.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else target.deny();
    }

    private void stopSpeaking() {
        ++speechRequest;
        if (speaker == null) return;
        speaker.stop();
        speaker.shutdown();
        speaker = null;
    }

    private void readEnded(int request, long job, boolean warning) {
        if (request != speechRequest) return;
        stopSpeaking();
        if (paper != null && foreground) {
            paper.evaluateJavascript("window.dispatchEvent(new CustomEvent('inkreadend',{detail:{job:"
                + job + ",warning:" + warning + "}}))", null);
        }
    }

    private boolean speak(String text, int request, long job) {
        var available = speaker.getVoices();
        if (available == null) return false;
        var voices = new ArrayList<>(available);
        voices.removeIf(v -> v.isNetworkConnectionRequired() || !"en".equals(v.getLocale().getLanguage())
                || v.getFeatures() == null || v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED));
        Voice preferred = speaker.getVoice();
        voices.sort(Comparator.comparingInt(Voice::getQuality).reversed()
                .thenComparing(v -> !v.equals(preferred))
                .thenComparing(v -> !v.getLocale().equals(Locale.getDefault()))
                .thenComparing(Voice::getName));
        // The engine may report an old job after stop() or deliver more
        // than one terminal callback. Match both its instance and the ID.
        String token = Long.toString(job);
        var listener = new UtteranceProgressListener() {
            private void ended(String id, boolean warning) {
                if (token.equals(id)) surface.post(() -> readEnded(request, job, warning));
            }
            @Override public void onStart(String id) { }
            @Override public void onDone(String id) { ended(id, false); }
            @Override public void onError(String id) { ended(id, true); }
            @Override public void onStop(String id, boolean interrupted) { ended(id, true); }
        };
        if (speaker.setOnUtteranceProgressListener(listener) != TextToSpeech.SUCCESS) return false;
        for (Voice voice : voices) {
            if (speaker.setVoice(voice) != TextToSpeech.SUCCESS) continue;
            return speaker.speak(text, TextToSpeech.QUEUE_FLUSH, null, token) == TextToSpeech.SUCCESS;
        }
        return false;
    }

    final class Device {
        @JavascriptInterface public boolean linked() {
            return ProjectActivity.this instanceof LinkedActivity;
        }
        @JavascriptInterface public boolean screenReader() {
            return accessibility.isTouchExplorationEnabled();
        }
        @JavascriptInterface public void announce(String status) {
            if (status == null || status.length() > 200 || !screenReader()) return;
            runOnUiThread(() -> { if (foreground) surface.announceForAccessibility(status); });
        }
        @JavascriptInterface public boolean offer(String encoded) {
            if (linked() || encoded == null || encoded.length() > 24 * 1024 * 1024) return false;
            final byte[] png;
            try { png = Base64.decode(encoded, Base64.NO_WRAP); }
            catch (IllegalArgumentException e) { return false; }
            byte[] magic = {(byte)137, 80, 78, 71, 13, 10, 26, 10};
            if (png.length < 32 || !Arrays.equals(Arrays.copyOf(png, 8), magic)) return false;
            runOnUiThread(() -> attach(png));
            return true;
        }

        @JavascriptInterface public boolean readBack(String text, long job) {
            if (job <= 0 || text == null || text.isEmpty() || text.length() > 4000) return false;
            runOnUiThread(() -> {
                if (!foreground) return;
                stopSpeaking();
                int request = speechRequest;
                speaker = new TextToSpeech(ProjectActivity.this, result -> surface.post(() -> {
                    if (!foreground || request != speechRequest) return;
                    if (result != TextToSpeech.SUCCESS || !speak(text, request, job))
                        readEnded(request, job, true);
                }));
            });
            return true;
        }

        @JavascriptInterface public void stopReadBack() {
            runOnUiThread(ProjectActivity.this::stopSpeaking);
        }
    }

    void attach(byte[] png) {
        if (!foreground) return;
        Uri uri = SnapshotProvider.freeze("dev.inkmosphere.project.snapshot", png);
        Intent send = new Intent(Intent.ACTION_SEND).setType("image/png")
            .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        send.setClipData(ClipData.newRawUri("Drawing", uri));
        try { startActivity(Intent.createChooser(send, null)); }
        catch (ActivityNotFoundException e) { SnapshotProvider.clear(); }
    }
    @Override protected void onResume() {
        super.onResume();
        if (paper == null) return;
        foreground = true;
        paper.onResume();
        WindowInsetsController controller = getWindow().getInsetsController();
        if (controller != null) {
            controller.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            controller.hide(WindowInsets.Type.systemBars());
        }
    }
    @Override protected void onPause() {
        foreground = false;
        stopSpeaking();
        if (paper != null) {
            paper.evaluateJavascript("window.dispatchEvent(new Event('blur'))", null);
            paper.onPause();
        }
        super.onPause();
    }
    void closePaper() {
        if (paper == null) return;
        foreground = false;
        WebView retired = paper;
        paper = null;
        if (pending != null) pending.deny();
        pending = null;
        stopSpeaking();
        surface.removeView(retired);
        retired.destroy();
    }
    @Override protected void onDestroy() {
        accessibility.removeTouchExplorationStateChangeListener(exploration);
        closePaper();
        super.onDestroy();
    }
}
