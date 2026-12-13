package com.weibu.local;

import android.annotation.TargetApi;
import android.app.Activity;
import android.os.Build;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

/** Register only for an open sheet or selection. All other Back gestures belong to Android. */
final class WebBackNavigation {
  private final Activity activity;
  private WebView web;
  private boolean active;
  private final Api33 predictive;

  WebBackNavigation(Activity activity, WebView web) {
    this.activity = activity;
    this.web = web;
    predictive = Build.VERSION.SDK_INT >= 33 ? new Api33(activity, this::handleBack) : null;
  }

  @JavascriptInterface
  public void setActive(boolean value) {
    activity.runOnUiThread(
        () -> {
          if (web == null || value == active) return;
          active = value;
          if (predictive != null) predictive.register(value);
        });
  }

  boolean handleBack() {
    if (!active || web == null) return false;
    web.evaluateJavascript("window.weibuBack && window.weibuBack()", null);
    return true;
  }

  void detach() {
    setActive(false);
    web = null;
  }

  // Keep platform callback references out of the class loaded on Android 7–12.
  @TargetApi(33)
  private static final class Api33 {
    private final OnBackInvokedDispatcher dispatcher;
    private final OnBackInvokedCallback callback;

    Api33(Activity activity, Runnable back) {
      dispatcher = activity.getOnBackInvokedDispatcher();
      callback = back::run;
    }

    void register(boolean active) {
      if (active)
        dispatcher.registerOnBackInvokedCallback(
            OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
      else dispatcher.unregisterOnBackInvokedCallback(callback);
    }
  }
}
