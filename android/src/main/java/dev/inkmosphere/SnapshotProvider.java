package dev.inkmosphere;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.provider.OpenableColumns;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.UUID;

// One immutable image in memory. Neither the journal nor a file path is addressable.
public final class SnapshotProvider extends ContentProvider {
    private static final class Picture {
        final Uri uri;
        final long expires = SystemClock.elapsedRealtime() + 300_000;
        final byte[] png;
        Picture(String authority, byte[] png) {
            this.uri = new Uri.Builder().scheme("content").authority(authority)
                .appendPath(UUID.randomUUID().toString()).build();
            this.png = png;
        }
    }
    private static volatile Picture current;

    static Uri freeze(byte[] png) { return freeze("dev.inkmosphere.snapshot", png); }

    static Uri freeze(String authority, byte[] png) {
        Picture picture = new Picture(authority, png);
        current = picture;
        return picture.uri;
    }

    static void clear() { current = null; }

    private static Picture read(Uri uri) {
        Picture image = current;
        if (image == null || !image.uri.equals(uri) || SystemClock.elapsedRealtime() >= image.expires) {
            return null;
        }
        return image;
    }

    @Override public boolean onCreate() { return true; }

    @Override public String getType(Uri uri) { return read(uri) == null ? null : "image/png"; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        Picture image = read(uri);
        if (!"r".equals(mode) || image == null) throw new FileNotFoundException();
        return openPipeHelper(uri, "image/png", null, image.png, (pipe, u, type, opts, png) -> {
            try (var stream = new ParcelFileDescriptor.AutoCloseOutputStream(pipe)) {
                stream.write(png);
            } catch (IOException ignored) {
                // The chooser can dismiss its thumbnail while it is being drawn.
            }
        });
    }

    @Override public Cursor query(Uri uri, String[] projection, String where, String[] args, String sort) {
        Picture image = read(uri);
        if (image == null) return null;
        String[] columns = projection != null ? projection :
                new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        MatrixCursor cursor = new MatrixCursor(columns, 1);
        MatrixCursor.RowBuilder row = cursor.newRow();
        for (String column : columns) {
            if (OpenableColumns.DISPLAY_NAME.equals(column)) row.add("Inkmosphere.png");
            else if (OpenableColumns.SIZE.equals(column)) row.add(image.png.length);
            else row.add(null);
        }
        return cursor;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String where, String[] args) {
        throw new UnsupportedOperationException();
    }
}
