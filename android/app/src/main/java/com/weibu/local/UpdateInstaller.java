package com.weibu.local;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.widget.Toast;
import com.chaquo.python.Python;
import java.io.File;
import java.io.FileInputStream;
import java.security.MessageDigest;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Only accepts the private file selected by the native instance of the update service. */
public final class UpdateInstaller {
  private final Activity activity;
  private final AtomicBoolean verifying = new AtomicBoolean();

  UpdateInstaller(Activity activity) {
    this.activity = activity;
  }

  private static int flags() {
    return Build.VERSION.SDK_INT >= 28
        ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
  }

  private static String hex(byte[] bytes) {
    StringBuilder text = new StringBuilder();
    for (byte b : bytes) text.append(Integer.toHexString((b & 0xff) + 256).substring(1));
    return text.toString();
  }

  static String digest(File file) {
    try (FileInputStream stream = new FileInputStream(file)) {
      MessageDigest sha = MessageDigest.getInstance("SHA-256");
      byte[] buf = new byte[131072];
      int count;
      while ((count = stream.read(buf)) != -1) sha.update(buf, 0, count);
      return hex(sha.digest());
    } catch (Exception invalid) {
      return "";
    }
  }

  private static String certificate(PackageInfo info) throws Exception {
    Signature[] signers = Build.VERSION.SDK_INT >= 28
        ? info.signingInfo.getApkContentsSigners() : info.signatures;
    if (signers == null || signers.length != 1) return "";
    return hex(MessageDigest.getInstance("SHA-256").digest(signers[0].toByteArray()));
  }

  static boolean enabled(Context context) {
    return "com.weibu.local".equals(context.getPackageName())
        && (context.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) == 0;
  }

  static String installedCertificate(Context context) {
    if (!enabled(context)) return "";
    try {
      return certificate(context.getPackageManager().getPackageInfo(context.getPackageName(), flags()));
    } catch (Exception unavailable) {
      return "";
    }
  }

  private boolean foreground() {
    return !activity.isFinishing() && !activity.isDestroyed() && activity.hasWindowFocus();
  }

  private void notice(String message) {
    Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
  }

  private static long code(PackageInfo info) {
    return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
  }

  @JavascriptInterface
  public void installDownloaded() {
    if (!enabled(activity) || !verifying.compareAndSet(false, true)) return;
    new Thread(() -> {
      try {
        String raw = Python.getInstance().getModule("server").callAttr("install_candidate").toString();
        if (raw.isEmpty()) throw new IllegalStateException();
        JSONObject approved = new JSONObject(raw);
        File apk = UpdateFile.file(activity);
        PackageManager pm = activity.getPackageManager();
        PackageInfo installed = pm.getPackageInfo(activity.getPackageName(), flags());
        PackageInfo update = pm.getPackageArchiveInfo(apk.getAbsolutePath(), flags());
        String hash = approved.getString("apkSha256");
        String signer = certificate(installed);
        if (update == null || !installed.packageName.equals(update.packageName)
            || update.applicationInfo == null || update.applicationInfo.minSdkVersion > Build.VERSION.SDK_INT
            || (update.applicationInfo.flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0
            || code(update) <= code(installed) || code(update) != approved.getLong("versionCode")
            || !approved.getString("versionName").equals(update.versionName)
            || signer.isEmpty() || !signer.equals(certificate(update))
            || apk.length() != approved.getLong("apkBytes") || !hash.equals(digest(apk)))
          throw new IllegalArgumentException();
        activity.runOnUiThread(() -> confirm(hash, update.versionName));
      } catch (Exception unavailable) {
        activity.runOnUiThread(() -> {
          verifying.set(false);
          if (foreground()) notice("未能确认版本、签名或文件完整性。请重新检查更新，勿卸载原应用。");
        });
      }
    }, "weibu-verify-update").start();
  }

  private void confirm(String hash, String version) {
    if (!foreground()) {
      verifying.set(false);
      return;
    }
    boolean needsPermission = Build.VERSION.SDK_INT >= 26
        && !activity.getPackageManager().canRequestPackageInstalls();
    AlertDialog dialog = new AlertDialog.Builder(activity)
        .setTitle("更新微步至 " + version)
        .setMessage(needsPermission
            ? "请先保存正在编辑的内容。允许微步安装此来源的应用时，系统可能重启微步。授权后请回到微步，查看更新并再次确认安装。"
            : "版本和签名已核对。请先保存正在编辑的内容。更新后会保留本机记录，安装仍需你在系统中确认。")
        .setNegativeButton("稍后", null)
        .setPositiveButton(needsPermission ? "前往设置" : "继续安装", (d, which) -> {
          try {
            if (needsPermission) {
              activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                  Uri.parse("package:" + activity.getPackageName())));
            } else {
              Uri uri = UpdateFile.uri(activity, hash);
              Intent request = new Intent(Intent.ACTION_INSTALL_PACKAGE, uri)
                  .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
              activity.startActivity(request);
            }
          } catch (Exception blocked) {
            notice("系统未能打开安装程序。请保留原有应用和记录。");
          }
        }).create();
    dialog.setOnDismissListener(d -> verifying.set(false));
    dialog.show();
  }
}
