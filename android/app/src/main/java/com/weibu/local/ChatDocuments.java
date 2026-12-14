package com.weibu.local;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Process;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.widget.Toast;
import java.util.ArrayList;

/** One transient document grant from the system picker. Never expose a path,
 *  grant recursive access, or hand a result to a replacement WebView. */
final class ChatDocuments extends WebChromeClient {
  static final int REQUEST = 702;
  private final Activity owner;
  private final Uri origin;
  private final WebView page;
  private ValueCallback<Uri[]> pending;
  private boolean multiple;

  ChatDocuments(Activity owner, WebView page, Uri origin) {
    this.owner = owner;
    this.page = page;
    this.origin = origin;
  }

  private boolean onPage() {
    if (owner.isFinishing() || owner.isDestroyed() || page.getUrl() == null) return false;
    Uri url = Uri.parse(page.getUrl());
    return "http".equals(url.getScheme())
        && "127.0.0.1".equals(url.getHost())
        && url.getPort() == origin.getPort()
        && url.getUserInfo() == null
        && "/".equals(url.getPath());
  }

  @Override
  public boolean onShowFileChooser(
      WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
    int mode = params.getMode();
    if (view != page || pending != null || !onPage() || params.isCaptureEnabled()
        || (mode != FileChooserParams.MODE_OPEN && mode != FileChooserParams.MODE_OPEN_MULTIPLE)) {
      callback.onReceiveValue(null);
      return true;
    }
    multiple = mode == FileChooserParams.MODE_OPEN_MULTIPLE;
    pending = callback;
    ArrayList<String> types = new ArrayList<>(java.util.Arrays.asList(
        "image/jpeg", "image/png", "image/webp", "application/pdf", "text/plain",
        "text/markdown", "text/x-markdown", "application/octet-stream"));
    // Only the single-file, editable excerpt route can parse these locally.
    if (!multiple) {
      types.add("text/csv");
      types.add("application/vnd.openxmlformats-officedocument.wordprocessingml.document");
    }
    Intent request = new Intent(Intent.ACTION_OPEN_DOCUMENT)
        .addCategory(Intent.CATEGORY_OPENABLE)
        .setType("*/*")
        .putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]))
        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, multiple)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
    try {
      owner.startActivityForResult(request, REQUEST);
    } catch (RuntimeException unavailable) {
      close();
      Toast.makeText(owner, "未能打开系统文件选择器", Toast.LENGTH_SHORT).show();
    }
    return true;
  }

  private boolean allowed(Uri uri) {
    return uri != null && "content".equals(uri.getScheme())
        && uri.getAuthority() != null && !uri.getAuthority().isEmpty()
        && !uri.getAuthority().startsWith(owner.getPackageName() + ".")
        && owner.checkUriPermission(uri, Process.myPid(), Process.myUid(),
            Intent.FLAG_GRANT_READ_URI_PERMISSION) == PackageManager.PERMISSION_GRANTED;
  }

  void onResult(int result, Intent data) {
    if (pending == null) return;
    if (data == null || result != Activity.RESULT_OK || !onPage()) {
      close();
      return;
    }
    ArrayList<Uri> resultUris = new ArrayList<>();
    try {
      ClipData batch = data.getClipData();
      int count = batch == null ? 1 : batch.getItemCount();
      if (count > (multiple ? 3 : 1) || count < 1) {
        close();
        Toast.makeText(owner, "一次最多选择 3 份附件", Toast.LENGTH_SHORT).show();
        return;
      }
      for (int i = 0; i < count; i++) {
        Uri uri = batch == null ? data.getData() : batch.getItemAt(i).getUri();
        if (!allowed(uri)) throw new SecurityException();
        resultUris.add(uri);
      }
    } catch (RuntimeException unreadable) {
      close();
      Toast.makeText(owner, "未能读取所选文件，请重新选择", Toast.LENGTH_SHORT).show();
      return;
    }
    finish(resultUris.toArray(new Uri[0]));
  }

  private void finish(Uri[] selected) {
    ValueCallback<Uri[]> reply = pending;
    pending = null;
    if (reply != null) reply.onReceiveValue(selected);
  }

  void close() {
    finish(null);
  }
}
