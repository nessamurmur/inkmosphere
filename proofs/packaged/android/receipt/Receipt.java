package test.local.receipt;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;

/** Offline test receiver for synthetic pictures on a disposable Android emulator. */
public final class Receipt extends Activity {
    private void verify(boolean condition) {
        if (!condition) throw new IllegalArgumentException("unexpected picture");
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            Intent i = getIntent();
            verify(Intent.ACTION_SEND.equals(i.getAction()) && "image/png".equals(i.getType()));
            verify((i.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0);
            verify((i.getFlags() & Intent.FLAG_GRANT_WRITE_URI_PERMISSION) == 0);
            verify(i.getStringExtra(Intent.EXTRA_TEXT) == null);
            Uri picture = i.getParcelableExtra(Intent.EXTRA_STREAM);
            verify(picture != null && "content".equals(picture.getScheme()));
            verify("dev.inkmosphere.snapshot".equals(picture.getAuthority()));
            verify(i.getClipData().getItemCount() == 1 && picture.equals(i.getClipData().getItemAt(0).getUri()));
            verify("image/png".equals(getContentResolver().getType(picture)));
            byte[] bytes;
            try (InputStream from = getContentResolver().openInputStream(picture);
                 var out = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[8192];
                int n;
                while ((n = from.read(buffer)) >= 0) {
                    verify(out.size() + n <= 16 * 1024 * 1024);
                    out.write(buffer, 0, n);
                }
                bytes = out.toByteArray();
            }
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(bytes, 0, bytes.length, options);
            verify("image/png".equals(options.outMimeType));
            verify(options.outWidth > 0 && options.outWidth <= 1601 && options.outHeight > 0 && options.outHeight <= 1601);
            Bitmap image = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
            verify(image != null);
            try (var out = openFileOutput("received.png", MODE_PRIVATE)) {
                out.write(bytes);
            }
            LinearLayout sheet = new LinearLayout(this);
            sheet.setOrientation(LinearLayout.VERTICAL);
            sheet.setPadding(32, 128, 32, 96);
            TextView header = new TextView(this);
            header.setText("Ink Receipt\n" + image.getWidth() + " × " + image.getHeight() +
                           "    ·    " + bytes.length + " bytes");
            header.setGravity(Gravity.CENTER);
            header.setTextSize(19);
            sheet.addView(header);
            ImageView view = new ImageView(this);
            view.setImageBitmap(image);
            view.setContentDescription("Picture received from Inkmosphere");
            sheet.addView(view, new LinearLayout.LayoutParams(-1, 0, 1));
            setContentView(sheet);
            Log.i("InkReceipt", "PASS PNG, one read-only URI and no text");
        } catch (Exception e) {
            Log.e("InkReceipt", "Unable to read the offered picture", e);
            finish();
        }
    }
}
