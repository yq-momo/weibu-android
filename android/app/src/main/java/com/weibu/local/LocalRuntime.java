package com.weibu.local;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** Owns process startup. The activity only receives a loopback URL. */
final class LocalRuntime {
  private LocalRuntime() {}

  // Activity recreation may overlap a cold start. Stage assets, start Python
  // and bind the local server under a single process lock, off the UI thread.
  static synchronized String start(Context app)
      throws IOException, PackageManager.NameNotFoundException {
    File home = app.getFilesDir();
    File db = new File(home, "weibu.sqlite");
    File html = new File(home, "index.html");
    File channel = new File(home, "release-channel.json");
    File config = new File(home, "model-config.json");
    // Neither an upgrade nor a retry may replace an existing user database.
    boolean fresh = !db.exists();
    if (fresh) {
      // A recovered install must not look like a first launch just because the live file is missing.
      if (new File(home, "upgrade").exists() || config.exists()
          || new File(home, "weibu.sqlite.server.lock").exists()
          || new File(home, "weibu.sqlite-wal").exists()
          || new File(home, "weibu.sqlite-journal").exists())
        throw new IOException("缺少原数据库，已停止初始化");
      install(app, "weibu-seed.sqlite", db);
    }
    install(app, "index.html", html);
    install(app, "release-channel.json", channel);

    PackageInfo installed = app.getPackageManager().getPackageInfo(app.getPackageName(), 0);
    if (!Python.isStarted()) Python.start(new AndroidPlatform(app));
    return Python.getInstance()
        .getModule(app.getString(R.string.server_module))
        .callAttr(
            "start_local",
            db.getAbsolutePath(),
            config.getAbsolutePath(),
            html.getAbsolutePath(),
            installed.versionName,
            installed.versionCode,
            channel.getAbsolutePath(),
            fresh,
            UpdateInstaller.installedCertificate(app),
            android.os.Build.VERSION.SDK_INT,
            app.getCacheDir().getAbsolutePath())
        .toString();
  }

  private static void install(Context app, String asset, File destination) throws IOException {
    File staged = new File(destination.getParentFile(), destination.getName() + ".tmp");
    try (InputStream in = app.getAssets().open(asset);
        FileOutputStream out = new FileOutputStream(staged)) {
      byte[] buffer = new byte[8192];
      int n;
      while ((n = in.read(buffer)) != -1) out.write(buffer, 0, n);
      out.getFD().sync();
    }
    if (!staged.renameTo(destination)) throw new IOException("无法初始化文件");
  }
}
