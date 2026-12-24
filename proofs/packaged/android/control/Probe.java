package test.local.browser;
import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.webkit.*;
public class Probe extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        WebView web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebChromeClient(new WebChromeClient() {
            public boolean onConsoleMessage(ConsoleMessage m){ Log.i("LocalProbe",m.message());return true; }
        });
        web.setWebViewClient(new WebViewClient(){
            public boolean onRenderProcessGone(WebView w, RenderProcessGoneDetail d) {
                Log.i("LocalProbe", "Renderer stopped, crashed="+d.didCrash());
                setContentView(new android.view.View(Probe.this));
                w.destroy();return true;
            }
            public void onPageFinished(WebView w, String url){ Log.i("LocalProbe","finished"); }
        });
        setContentView(web);
        web.loadDataWithBaseURL("https://probe.test/", "<body style='background:lime'>plain page<script>console.log('Loaded a static HTML page');document.body.innerText = typeof WebAssembly; console.log('WebAssembly '+typeof WebAssembly);</script>", "text/html", "UTF-8", null);
    }
}
