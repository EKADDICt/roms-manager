package io.github.ekaddict.neonrommanager;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.os.Environment;
import android.os.ParcelFileDescriptor;

import androidx.test.core.app.ActivityScenario;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONObject;
import org.junit.Test;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.TimeUnit;

/** The whole app on a real Android: page, bridge, Python and shared storage. */
public class PhoneTest {
    private final BlockingQueue<String> replies = new ArrayBlockingQueue<>(10);
    private ActivityScenario<MainActivity> app;

    private static void shell(String command) throws Exception {
        try (ParcelFileDescriptor fd = InstrumentationRegistry.getInstrumentation()
                .getUiAutomation().executeShellCommand(command);
             InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(fd)) {
            while (in.read() >= 0) { }
        }
    }

    private String js(String code) throws Exception {
        app.onActivity(a -> a.web.evaluateJavascript(code, replies::add));
        String r = replies.poll(20, TimeUnit.SECONDS);
        assertTrue("no answer to " + code, r != null);
        return r;
    }

    private boolean until(String condition, int seconds) throws Exception {
        for (int i = 0; i < seconds * 2; i++) {
            if ("true".equals(js(condition))) return true;
            Thread.sleep(500);
        }
        return false;
    }

    private void api(String method, JSONObject args) throws Exception {
        js("window.__t = null; api(" + JSONObject.quote(method) + "," + args
                + ").then(r => __t = {ok: r || {}}, e => __t = {bad: e.message})");
        assertTrue(method + " didn't answer", until("__t !== null", 60));
        assertEquals(method + ": " + js("JSON.stringify(__t)"), "true", js("!!__t.ok"));
    }

    private void set(String name, Object value) throws Exception {
        api("set", new JSONObject().put("name", name).put("value", value));
    }

    private static void write(File f, byte[] data) throws Exception {
        try (FileOutputStream out = new FileOutputStream(f)) {
            out.write(data);
        }
    }

    private void idle() throws Exception {
        js("S = null; refresh(); 0");
        assertTrue("still busy", until("S && !S.busy", 60));
        js("while (window.__back()) { }");
    }

    @Test
    public void sortsAndUndoesOnSharedStorage() throws Exception {
        String pkg = InstrumentationRegistry.getInstrumentation().getTargetContext().getPackageName();
        shell("appops set --uid " + pkg + " MANAGE_EXTERNAL_STORAGE allow");
        assertTrue("no storage access", Environment.isExternalStorageManager());
        File base = new File(Environment.getExternalStorageDirectory(), "NeonTest");
        shell("rm -rf " + base);
        File roms = new File(base, "ROMs"), sorted = new File(base, "Sorted");
        assertTrue(roms.mkdirs() && sorted.mkdirs());
        byte[] gba = new byte[0x200];
        gba[0xB2] = (byte) 0x96;
        write(new File(roms, "Super Quest (USA).gba"), gba);
        write(new File(roms, "Puzzle Land (Europe).nes"),
                new byte[]{'N', 'E', 'S', 0x1a, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3});

        app = ActivityScenario.launch(MainActivity.class);
        assertTrue("the page never got an answer from Python",
                until("typeof S !== 'undefined' && !!S && !!S.version", 90));
        assertTrue("storage volumes", until("(api('volumes').then(v => window.__v = v), !!window.__v && __v.length > 0)", 20));

        set("profile", "Generic folders");
        set("src", roms.getPath());
        set("dst", sorted.getPath());
        File gbaSorted = new File(sorted, "Nintendo/Game Boy Advance/Super Quest (USA).gba");
        for (String mode : new String[]{"copy", "move"}) {
            set("mode", mode);
            api("scan", new JSONObject());
            idle();
            assertEquals("scan: " + js("S.status"), "2", js("S.total"));
            api("organize", new JSONObject().put("yes", true));
            idle();
            assertTrue(mode + ": " + js("S.status"), gbaSorted.isFile());
            assertEquals(mode, mode.equals("copy"), new File(roms, gbaSorted.getName()).isFile());
            api("undo", new JSONObject().put("yes", true));
            idle();
            assertFalse(mode + " undo", gbaSorted.exists());
            assertTrue(mode + " undo", new File(roms, gbaSorted.getName()).isFile());
        }

        // the two compiled packages load on this device
        js("window.__t = null");
        assertEquals("true", String.valueOf(com.chaquo.python.Python.getInstance()
                .getModule("rom_organizer").callAttr("_pil") != null));
        com.chaquo.python.Python.getInstance().getModule("rom_organizer").callAttr("_aes");
        app.close();
        shell("rm -rf " + base);
    }
}
