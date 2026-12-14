package com.weibu.local;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** A single read-only, content-addressed APK grant. No user-controlled filesystem paths. */
public final class UpdateFile extends ContentProvider {
  static final String TYPE = "application/vnd.android.package-archive";

  static File file(Context app) {
    return new File(app.getCacheDir(), "weibu-update.apk");
  }

  static Uri uri(Context app, String hash) {
    return new Uri.Builder().scheme("content").authority(app.getPackageName() + ".update")
        .appendPath(hash).appendPath("weibu.apk").build();
  }

  private File checked(Uri request) {
    Context app = getContext();
    if (app == null || request.getPathSegments().size() != 2) throw new SecurityException();
    String hash = request.getPathSegments().get(0);
    if (!hash.matches("[a-f0-9]{64}") || !request.equals(uri(app, hash)))
      throw new SecurityException();
    return file(app);
  }

  @Override public boolean onCreate() { return true; }

  @Override public String getType(Uri request) {
    checked(request);
    return TYPE;
  }

  @Override public ParcelFileDescriptor openFile(Uri request, String mode) throws FileNotFoundException {
    if (!"r".equals(mode)) throw new FileNotFoundException();
    File apk = checked(request);
    if (!request.getPathSegments().get(0).equals(UpdateInstaller.digest(apk)))
      throw new FileNotFoundException();
    return ParcelFileDescriptor.open(apk, ParcelFileDescriptor.MODE_READ_ONLY);
  }

  @Override public Cursor query(Uri request, String[] projection, String selection,
                                String[] args, String order) {
    File apk = checked(request);
    String[] columns = projection == null
        ? new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : projection;
    MatrixCursor cursor = new MatrixCursor(columns, 1);
    MatrixCursor.RowBuilder row = cursor.newRow();
    for (String col : columns) {
      if (OpenableColumns.DISPLAY_NAME.equals(col)) row.add("weibu.apk");
      else if (OpenableColumns.SIZE.equals(col)) row.add(apk.length());
      else row.add(null);
    }
    return cursor;
  }

  @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
  @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException(); }
  @Override public int update(Uri uri, ContentValues values, String selection, String[] args) {
    throw new UnsupportedOperationException();
  }
}
