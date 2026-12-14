package com.weibu.local;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.webkit.JavascriptInterface;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.function.Consumer;

/** Exports feedback Markdown or study JSON to a user-chosen document. */
public final class FeedbackFiles {
  static final int REQUEST = 701;
  private static final int MAX_BYTES = 8_000_000;
  private final Activity activity;
  private final Consumer<String> result;
  private byte[] pending;

  FeedbackFiles(Activity activity, Consumer<String> result) {
    this.activity = activity;
    this.result = result;
  }

  @JavascriptInterface
  public void saveFeedback(String name, String text) {
    // Validate and encode on the bridge thread, before returning to the UI.
    boolean study = name != null && name.matches("weibu-preferences-[0-9]{8}\\.json");
    if (name == null
        || (!study && !name.matches("weibu-feedback-[0-9]{8}\\.md"))
        || text == null
        || text.length() > MAX_BYTES) {
      finish("导出内容超出限制");
      return;
    }
    byte[] content = text.getBytes(StandardCharsets.UTF_8);
    if (content.length > MAX_BYTES) {
      finish("导出内容超出限制");
      return;
    }
    activity.runOnUiThread(() -> choose(name, content));
  }

  private void choose(String name, byte[] content) {
    if (activity.isFinishing() || activity.isDestroyed()) return;
    if (pending != null) {
      finish("已有导出正在处理");
      return;
    }
    pending = content;
    Intent pick =
        new Intent(Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType(name.endsWith(".json") ? "application/json" : "text/markdown")
            .putExtra(Intent.EXTRA_TITLE, name);
    try {
      activity.startActivityForResult(pick, REQUEST);
    } catch (RuntimeException e) {
      pending = null;
      finish("无法打开文件选择器");
    }
  }

  void onResult(int resultCode, Intent data) {
    byte[] content = pending;
    pending = null;
    if (resultCode != Activity.RESULT_OK || data == null || data.getData() == null) {
      finish("已取消导出");
    } else if (content == null) {
      finish("导出内容已失效，请重新导出");
    } else {
      Uri destination = data.getData();
      new Thread(() -> write(destination, content), "weibu-export").start();
    }
  }

  private void write(Uri destination, byte[] content) {
    try (OutputStream out = activity.getContentResolver().openOutputStream(destination, "wt")) {
      if (out == null) throw new IOException("no stream");
      out.write(content);
      out.flush();
    } catch (IOException | RuntimeException e) {
      finish("文件写入失败，请重新导出");
      return;
    }
    finish("建议文件已保存");
  }

  private void finish(String message) {
    activity.runOnUiThread(() -> result.accept(message));
  }
}
