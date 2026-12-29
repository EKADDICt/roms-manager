package io.github.ekaddict.neonrommanager;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Shows assets/ui/index.html and passes its requests to bridge.py. */
public class MainActivity extends Activity {
    WebView web;
    private final ExecutorService workers = Executors.newFixedThreadPool(4);

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.background));
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return true;  // the bridge must never be reachable from another page
            }
        });
        web.addJavascriptInterface(new Bridge(), "Native");
        setContentView(web);
        web.loadUrl("file:///android_asset/ui/index.html");
    }

    private synchronized PyObject python() {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(getApplicationContext()));
        }
        PyObject bridge = Python.getInstance().getModule("bridge");
        bridge.callAttr("start", BusyService.listener(getApplicationContext()));
        return bridge;
    }

    class Bridge {
        @JavascriptInterface
        public void call(String id, String method, String args) {
            workers.execute(() -> {
                String reply;
                try {
                    reply = handle(method, args);
                } catch (Throwable e) {
                    reply = error(e);
                }
                String js = "__reply(" + JSONObject.quote(id) + "," + JSONObject.quote(reply) + ")";
                runOnUiThread(() -> web.evaluateJavascript(js, null));
            });
        }
    }

    private String handle(String method, String args) throws JSONException {
        switch (method) {
            case "has_storage":
                return ok(Environment.isExternalStorageManager());
            case "ask_storage":
                runOnUiThread(this::askStorage);
                return ok(true);
            case "volumes":
                return ok(volumes());
            default:
                return python().callAttr("call", method, args).toString();
        }
    }

    private static String ok(Object result) throws JSONException {
        return new JSONObject().put("ok", true).put("result", result).toString();
    }

    private static String error(Throwable e) {
        try {
            return new JSONObject().put("ok", false).put("error", String.valueOf(e)).toString();
        } catch (JSONException impossible) {
            return "{\"ok\":false,\"error\":\"\"}";
        }
    }

    private void askStorage() {
        try {
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                    Uri.parse("package:" + getPackageName())));
        } catch (ActivityNotFoundException e) {  // some makers only have the list of all apps
            startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
        }
    }

    /** Internal storage, SD cards and USB drives that Android has mounted. */
    private JSONArray volumes() throws JSONException {
        JSONArray out = new JSONArray();
        for (StorageVolume v : getSystemService(StorageManager.class).getStorageVolumes()) {
            File dir = v.getDirectory();
            if (dir != null) {
                out.put(new JSONObject().put("name", v.getDescription(this))
                        .put("path", dir.getPath()));
            }
        }
        return out;
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("__back()", handled -> {
            if (!"true".equals(handled)) {
                moveTaskToBack(true);  // keep the scanned list
            }
        });
    }

    @Override
    protected void onDestroy() {
        workers.shutdown();
        super.onDestroy();
    }
}
