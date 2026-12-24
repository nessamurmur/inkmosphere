package dev.inkmosphere;

import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.net.Uri;
import android.webkit.WebMessage;
import android.webkit.WebMessagePort;
import android.widget.Toast;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class LinkedActivity extends ProjectActivity {
    private final LocalSocket socket = new LocalSocket();
    private final ExecutorService writer = Executors.newSingleThreadExecutor();
    private WebMessagePort port;

    void connect() {
        String name = getIntent().getStringExtra("socket");
        String ticket = getIntent().getStringExtra("ticket");
        if (port != null || name == null || !name.matches("inkmosphere-[0-9a-f]{32}") ||
                ticket == null || !ticket.matches("[0-9a-f]{64}")) {
            finish();
            return;
        }
        getIntent().removeExtra("ticket");
        WebMessagePort[] channel = paper.createWebMessageChannel();
        port = channel[0];
        port.setWebMessageCallback(new WebMessagePort.WebMessageCallback() {
            @Override public void onMessage(WebMessagePort from, WebMessage message) {
                if (paper == null || isFinishing()) return;
                writer.execute(() -> {
                    try { write(message.getData()); }
                    catch (IOException e) { disconnected(); }
                });
            }
        });
        new Thread(() -> {
            try {
                socket.connect(new LocalSocketAddress(name));
                int uid = socket.getPeerCredentials().getUid();
                if (uid != 2000 && uid != 0) throw new IOException("Expected adb");
                write(ticket);
                runOnUiThread(() -> {
                    if (paper != null && !isFinishing()) paper.postWebMessage(
                        new WebMessage("paper", new WebMessagePort[]{channel[1]}), Uri.parse(ORIGIN));
                });
                var reader = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
                for (String line; (line = reader.readLine()) != null;) {
                    WebMessage response = new WebMessage(line);
                    runOnUiThread(() -> { if (paper != null && !isFinishing()) port.postMessage(response); });
                }
            } catch (IOException ignored) {
            } finally {
                disconnected();
            }
        }).start();
    }

    private void write(String line) throws IOException {
        socket.getOutputStream().write((line + "\n").getBytes(StandardCharsets.UTF_8));
    }

    private void disconnected() {
        runOnUiThread(() -> {
            if (paper == null || isFinishing()) return;
            Toast.makeText(this, "Paper disconnected. Check the original chat before retrying.", Toast.LENGTH_LONG).show();
            finish();
        });
    }

    @Override void closePaper() {
        if (paper == null) return;
        if (port != null) port.close();
        writer.shutdownNow();
        // A blocked LocalSocket read can outlive close() on Android.
        try { socket.shutdownInput(); } catch (IOException ignored) {}
        try { socket.shutdownOutput(); } catch (IOException ignored) {}
        try { socket.close(); } catch (IOException ignored) {}
        super.closePaper();
    }
}
