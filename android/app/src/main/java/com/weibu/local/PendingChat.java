package com.weibu.local;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.JavascriptInterface;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;

/** Per-application outbox. A new loopback port after restart must not lose a send. */
public final class PendingChat {
  private static final int PARTS = 45;
  private static final int PART_BYTES = 100 * 1024;
  private static final long OUTBOX_BYTES = 24L * 1024 * 1024;
  private final SharedPreferences prefs;
  private final SharedPreferences navigation;
  private final File folder;

  PendingChat(Context app) {
    prefs = app.getSharedPreferences("pending_chat_v1", Context.MODE_PRIVATE);
    navigation = app.getSharedPreferences("chat_view", Context.MODE_PRIVATE);
    folder = new File(app.getNoBackupFilesDir(), "pending_material");
    // A crash before metadata commit may leave pieces without an owner.
    for (File file : pieces()) {
      String name = file.getName();
      int dot = name.indexOf('.');
      if (dot > 0 && !prefs.contains(name.substring(0, dot))) file.delete();
    }
  }

  private boolean valid(String id) {
    return id != null && id.matches("[A-Za-z0-9_-]{1,200}");
  }

  @JavascriptInterface
  public String current() {
    return navigation.getString("conversation", "main");
  }

  @JavascriptInterface
  public void selectConversation(String id) {
    if (valid(id)) navigation.edit().putString("conversation", id).apply();
  }

  private File[] pieces() {
    File[] found = folder.listFiles();
    return found == null ? new File[0] : found;
  }

  private File part(String id, int index) {
    if (!valid(id) || index < 0 || index >= PARTS) return null;
    return new File(folder, id + "." + index);
  }

  // Bridge calls carry small strings. Only the outbox metadata is polled.
  @JavascriptInterface
  public synchronized boolean putPart(String id, int index, String value) {
    File file = part(id, index);
    if (file == null || value == null || value.length() > PART_BYTES || prefs.contains(id)) return false;
    if (!folder.isDirectory() && !folder.mkdirs()) return false;
    byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
    if (bytes.length < 1 || bytes.length > PART_BYTES) return false;
    long used = bytes.length;
    for (File pending : pieces()) used += pending.length();
    if (used > OUTBOX_BYTES) return false;
    try (FileOutputStream stream = new FileOutputStream(file)) {
      stream.write(bytes);
      stream.getFD().sync();
      return true;
    } catch (IOException unavailable) {
      file.delete();
      return false;
    }
  }

  @JavascriptInterface
  public synchronized String getPart(String id, int index) {
    File file = part(id, index);
    if (file == null || !prefs.contains(id)) return null;
    long count = file.length();
    if (count < 1 || count > PART_BYTES) return null;
    try (FileInputStream stream = new FileInputStream(file)) {
      byte[] data = new byte[(int) count];
      int loaded = 0;
      while (loaded < data.length) {
        int n = stream.read(data, loaded, data.length - loaded);
        if (n <= 0) return null;
        loaded += n;
      }
      return new String(data, StandardCharsets.UTF_8);
    } catch (IOException missing) {
      return null;
    }
  }

  @JavascriptInterface
  public synchronized void removeParts(String id) {
    if (!valid(id) || prefs.contains(id)) return;
    for (File file : pieces()) if (file.getName().startsWith(id + ".")) file.delete();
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
