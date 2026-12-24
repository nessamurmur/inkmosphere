package test.local.gestures;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import static android.view.MotionEvent.*;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicReference;

/** Dispatch the gestures through an actual installed Activity. For a local debug test identity only. */
public final class Gestures extends Instrumentation {
    private static final int F=TOOL_TYPE_FINGER, P=TOOL_TYPE_STYLUS, E=TOOL_TYPE_ERASER;
    private static final int SECOND=1<<ACTION_POINTER_INDEX_SHIFT;
    private static final String PKG="dev.inkmosphere";
    private Activity activity;
    private View paper;
    private long stamp, startTime;
    private File journal;
    private String expected;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        expected=args.getString("fixture");
        start();
    }

    private static void require(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static String hex(byte[] b) {
        StringBuilder s=new StringBuilder();
        for (byte v:b) s.append(String.format(java.util.Locale.ROOT,"%02x",v&255));
        return s.toString();
    }

    private void onUi(Runnable action) {
        AtomicReference<Throwable> error=new AtomicReference<>();
        runOnMainSync(() -> {
            try { action.run(); } catch (Throwable t) { error.set(t); }
        });
        if (error.get()!=null) throw new AssertionError(error.get());
    }

    private void emit(int phase, int... pts) { input(phase,0,pts); }

    private void input(int phase, int flags, int... pts) {
        int n=pts.length/4;
        MotionEvent.PointerProperties[] ids=new MotionEvent.PointerProperties[n];
        MotionEvent.PointerCoords[] coords=new MotionEvent.PointerCoords[n];
        for (int i=0;i<n;i++) {
            ids[i]=new MotionEvent.PointerProperties();
            ids[i].id=pts[4*i];
            ids[i].toolType=pts[4*i+1];
            coords[i]=new MotionEvent.PointerCoords();
            coords[i].x=pts[4*i+2];
            coords[i].y=pts[4*i+3];
            coords[i].pressure=.6f;
        }
        stamp+=16;
        if (phase==ACTION_DOWN) startTime=stamp;
        MotionEvent event=MotionEvent.obtain(startTime,stamp,phase,n,ids,coords,0,0,1,1,
                                             0,0,InputDevice.SOURCE_TOUCHSCREEN,flags);
        try {
            onUi(() -> require(activity.dispatchTouchEvent(event),"Unconsumed input "+phase));
        } finally { event.recycle(); }
    }

    private Bitmap screen(String name) throws Exception {
        Bitmap bitmap=Bitmap.createBitmap(540,960,Bitmap.Config.ARGB_8888);
        onUi(() -> paper.draw(new Canvas(bitmap)));
        File folder=new File(activity.getCacheDir(),"gesture-results");
        require(folder.exists()||folder.mkdirs(),"No result directory");
        try (FileOutputStream out=new FileOutputStream(new File(folder,name+".png"))) {
            require(bitmap.compress(Bitmap.CompressFormat.PNG,100,out),"Write failed");
        }
        return bitmap;
    }

    private void horizontal(int x,int y) {
        emit(ACTION_DOWN,3,F,170,450);
        emit(ACTION_POINTER_DOWN|SECOND,3,F,170,450,2,F,260,450);
        emit(ACTION_POINTER_DOWN|2*SECOND,3,F,170,450,2,F,260,450,7,F,350,450);
        int b=450+y;
        emit(ACTION_MOVE,7,F,350+x,b,3,F,170+x,b,2,F,260+x,b);
        emit(ACTION_POINTER_UP|SECOND,7,F,350+x,b,3,F,170+x,b,2,F,260+x,b);
        emit(ACTION_POINTER_UP,7,F,350+x,b,2,F,260+x,b);
        emit(ACTION_UP,2,F,260+x,b);
    }

    private void example() throws Exception {
        require(PKG.equals(getTargetContext().getPackageName()),"Expected Inkmosphere");
        journal=new File(getTargetContext().getNoBackupFilesDir(),"drawing.paper");
        byte[] saved=Files.readAllBytes(journal.toPath());
        require(hex(MessageDigest.getInstance("SHA-256").digest(saved)).equals(expected),"Unexpected sheet");
        require(Files.readAllLines(journal.toPath()).size()==1,"Use the one-stroke test profile");
        Intent launch=new Intent().setClassName(PKG,PKG+".PaperActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        activity=startActivitySync(launch);
        waitForIdleSync();
        onUi(() -> {
            ViewGroup content = activity.findViewById(android.R.id.content);
            paper=content.getChildAt(0);
            require(!activity.isFinishing()&&paper.getWidth()==540&&paper.getHeight()==960,"View size");
            require(paper.getResources().getDisplayMetrics().densityDpi==200,"Expected density 200");
        });
        stamp=SystemClock.uptimeMillis()-3000;
        Bitmap first=screen("first");
        emit(ACTION_DOWN,9,P,140,170);
        emit(ACTION_MOVE,9,P,220,210);
        emit(ACTION_CANCEL,9,P,220,210);
        require(first.sameAs(screen("cancel")),"Canceled stroke painted ink");
        require(Arrays.equals(saved,Files.readAllBytes(journal.toPath())),"Canceled stroke saved");
        emit(ACTION_DOWN,1,F,90,250);
        emit(ACTION_UP,1,F,230,250);
        emit(ACTION_DOWN,8,P,90,130);
        emit(ACTION_MOVE,8,P,130,130);
        emit(ACTION_POINTER_DOWN|SECOND,8,P,130,130,2,F,410,630);
        input(ACTION_POINTER_UP|SECOND,FLAG_CANCELED,8,P,130,130,2,F,410,630);
        emit(ACTION_MOVE,8,P,180,130);
        emit(ACTION_UP,8,P,230,130);
        Bitmap pen=screen("pen");
        require(pen.getPixel(182,130)==0xff202d3b,"The pen must keep moving after palm rejection");
        require(pen.getPixel(410,630)==first.getPixel(410,630),"The palm must leave no mark");
        require(Files.readAllLines(journal.toPath()).size()==3,"Two new strokes");
        byte[] three=Files.readAllBytes(journal.toPath());

        emit(ACTION_DOWN,3,F,100,160);
        emit(ACTION_POINTER_DOWN|SECOND,3,F,100,160,7,F,200,160);
        emit(ACTION_MOVE,7,F,270,180,3,F,70,180);
        emit(ACTION_POINTER_UP,7,F,270,180,3,F,70,180);
        emit(ACTION_UP,3,F,70,180);
        Bitmap before=screen("zoom");
        require(before.getPixel(190,120)==0xff202d3b&&before.getPixel(190,360)==0xff202d3b,"2x zoom");
        emit(ACTION_DOWN,8,E,190,120);
        input(ACTION_UP,FLAG_CANCELED,8,E,190,120);
        horizontal(-120,-105);
        require(Arrays.equals(three,Files.readAllBytes(journal.toPath())),"Zoom, diagonal and canceled eraser");
        require(before.sameAs(screen("ignored")),"Unexpected diagonal or eraser edit");
        emit(ACTION_DOWN,8,E,190,120);
        emit(ACTION_POINTER_DOWN|SECOND,8,E,190,120,1,F,280,460);
        input(ACTION_POINTER_UP|SECOND,FLAG_CANCELED,8,E,190,120,1,F,280,460);
        emit(ACTION_MOVE,8,E,190,360);
        require(before.sameAs(screen("held")),"Erase must wait for lift");
        emit(ACTION_UP,8,E,190,360);
        Bitmap erased=screen("erased");
        require(erased.getPixel(190,120)==0xfffdfcf8&&erased.getPixel(190,360)==0xff202d3b,
                "Only the initially touched stroke may disappear");
        horizontal(-120,0);
        require(before.sameAs(screen("undo")),"Undo failed");
        horizontal(120,0);
        require(erased.sameAs(screen("redo")),"Redo failed");
        require(Files.readAllLines(journal.toPath()).size()==6,"Expected six records");
        onUi(() -> activity.finish());
    }

    @Override public void onStart() {
        Bundle result=new Bundle();
        try {
            example();
            result.putString("result","PASS cancel, pen, palm, zoom, diagonal, eraser, three-finger Undo and Redo");
            finish(Activity.RESULT_OK,result);
        } catch (Throwable t) {
            result.putString("failure",Log.getStackTraceString(t));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
