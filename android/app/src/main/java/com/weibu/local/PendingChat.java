package com.weibu.local;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.JavascriptInterface;
import org.json.JSONArray;

/** Per-application outbox. A new loopback port after restart must not lose a send. */
public final class PendingChat {
  private final SharedPreferences prefs;

  PendingChat(Context app) {
    prefs = app.getSharedPreferences("pending_chat_v1", Context.MODE_PRIVATE);
  }

  private boolean valid(String id) {
    return id != null && id.matches("[A-Za-z0-9_-]{1,200}");
  }

  @JavascriptInterface
  public synchronized boolean put(String id, String value) {
    if (!valid(id) || value == null || value.length() > 200000) return false;

    if (!prefs.contains(id) && prefs.getAll().size() >= 100) return false;
    return prefs.edit().putString(id, value).commit();
  }

  @JavascriptInterface
  public synchronized boolean remove(String id) {
    return valid(id) && prefs.edit().remove(id).commit();
  }

  @JavascriptInterface
  public synchronized String list() {
    JSONArray a = new JSONArray();
    for (Object v : prefs.getAll().values()) if (v instanceof String) a.put(v);
    return a.toString();
  }
}
