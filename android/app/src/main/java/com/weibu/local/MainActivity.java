package com.weibu.local;

import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.*;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import org.json.JSONObject;

public class MainActivity extends Activity {
  private WebView web;
  private FrameLayout root;
  private WebBackNavigation navigation;
  private ChatDocuments chatDocuments;
  private ObjectAnimator startupMotion;
  private ImageView startupLeaf;

  private void installRoot() {
    root = new FrameLayout(this);
    root.setBackgroundColor(getColor(R.color.paper));
    if (Build.VERSION.SDK_INT >= 30) {
      getWindow().setDecorFitsSystemWindows(false);
      getWindow().setStatusBarColor(Color.TRANSPARENT);
      getWindow().setNavigationBarColor(Color.TRANSPARENT);
      getWindow().setNavigationBarContrastEnforced(false);
      root.setOnApplyWindowInsetsListener(
          (v, insets) -> {
            int types =
                WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.ime();
            Insets safe = insets.getInsets(types);
            v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return new WindowInsets.Builder(insets)
                .setInsets(types, Insets.NONE)
                .setInsetsIgnoringVisibility(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout(), Insets.NONE)
                .build();
          });
    }
    setContentView(root);
    // PhoneWindow needs the decor view before it can provide the insets controller.
    if (Build.VERSION.SDK_INT >= 30) {
      WindowInsetsController bars = getWindow().getInsetsController();
      if (bars != null)
        bars.setSystemBarsAppearance(
            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
    }
    root.requestApplyInsets();
  }

  private int dp(float value) {
    return Math.round(value * getResources().getDisplayMetrics().density);
  }

  private void showLoading() {
    ImageView leaf = new ImageView(this);
    startupLeaf = leaf;
    leaf.setImageResource(R.drawable.ic_leaf_ink);
    leaf.setContentDescription("微步正在读取本地数据");
    root.addView(leaf, new FrameLayout.LayoutParams(dp(88), dp(88), Gravity.CENTER));
    if (Settings.Global.getFloat(getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f)
        > 0f) {
      startupMotion = ObjectAnimator.ofFloat(leaf, "alpha", 1f, .45f);
      startupMotion.setDuration(850);
      startupMotion.setRepeatMode(ValueAnimator.REVERSE);
      startupMotion.setRepeatCount(ValueAnimator.INFINITE);
      startupMotion.start();
    }
  }

  private void clearLoading() {
    if (startupMotion != null) {
      startupMotion.cancel();
      startupMotion = null;
    }
    if (startupLeaf != null) {
      root.removeView(startupLeaf);
      startupLeaf = null;
    }
  }

  private void showStartupError(String message) {
    clearLoading();
    destroyWeb();
    LinearLayout panel = new LinearLayout(this);
    panel.setOrientation(LinearLayout.VERTICAL);
    panel.setGravity(Gravity.CENTER);
    panel.setPadding(dp(24), dp(12), dp(24), dp(12));
    TextView error = new TextView(this);
    error.setText(message);
    error.setTextSize(16);
    error.setGravity(Gravity.CENTER);
    error.setTextColor(getColor(R.color.ink));
    error.setPadding(0, 0, 0, dp(14));
    panel.addView(error);
    Button retry = new Button(this);
    retry.setText("重新打开");
    retry.setTextColor(getColor(R.color.pine));
    retry.setOnClickListener(
        v -> {
          retry.setEnabled(false);
          recreate();
        });
    panel.addView(retry);
    root.addView(panel, new FrameLayout.LayoutParams(-1, -1));
  }

  private final FeedbackFiles feedbackFiles = new FeedbackFiles(this, this::showExportResult);

  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    installRoot();
    showLoading();
    new Thread(
            () -> {
              try {
                String url = LocalRuntime.start(getApplicationContext());
                runOnUiThread(
                    () -> {
                      if (!isFinishing() && !isDestroyed()) showWeb(url);
                    });
              } catch (Exception e) {
                runOnUiThread(
                    () -> {
                      if (!isFinishing() && !isDestroyed()) showStartupError(
                          "未能打开本机记录。请保留原应用和数据，检查可用存储空间后重试，勿卸载或清除数据。");
                    });
              }
            })
        .start();
  }

  private void showWeb(String url) {
    Uri origin = Uri.parse(url);
    web = new WebView(this);
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(true);
    s.setAllowFileAccess(false);
    s.setAllowContentAccess(false);
    s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
    s.setSupportMultipleWindows(false);
    s.setJavaScriptCanOpenWindowsAutomatically(false);
    WebView.setWebContentsDebuggingEnabled(false);
    navigation = new WebBackNavigation(this, web);
    web.addJavascriptInterface(navigation, "WeibuNavigation");
    web.addJavascriptInterface(feedbackFiles, "WeibuFiles");
    web.addJavascriptInterface(new PendingChat(getApplicationContext()), "WeibuPendingChat");
    if (UpdateInstaller.enabled(this))
      web.addJavascriptInterface(new UpdateInstaller(this), "WeibuUpdates");
    chatDocuments = new ChatDocuments(this, web, origin);
    web.setWebChromeClient(chatDocuments);
    web.setWebViewClient(
        new WebViewClient() {
          @Override
          public void onPageCommitVisible(WebView view, String url) {
            if (view == web) clearLoading();
          }

          private void showLoadError(WebView view) {
            // Destroy the view outside the current WebView callback.
            root.post(
                () -> {
                  if (view == web && !isFinishing() && !isDestroyed())
                    showStartupError("暂时无法打开微步，请重试。");
                });
          }

          @Override
          public void onReceivedError(
              WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) showLoadError(view);
          }

          @Override
          public void onReceivedHttpError(
              WebView view, WebResourceRequest request, WebResourceResponse response) {
            if (request.isForMainFrame()) showLoadError(view);
          }

          @Override
          public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (view == web) showStartupError("页面已关闭，未保存的输入可能丢失。");
            return true;
          }

          @Override
          public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
            Uri u = request.getUrl();
            if ("http".equals(u.getScheme())
                && "127.0.0.1".equals(u.getHost())
                && u.getPort() == origin.getPort()) return false;
            if (request.isForMainFrame()
                && request.hasGesture()
                && "https".equals(u.getScheme())
                && u.getHost() != null) {
              try {
                startActivity(
                    new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
              } catch (Exception e) {
                toast("无法打开外部浏览器");
              }
            }
            return true;
          }
        });
    web.setBackgroundColor(getColor(R.color.paper));
    root.addView(web, 0, new FrameLayout.LayoutParams(-1, -1));
    root.requestApplyInsets();
    web.loadUrl(url);
  }

  private void toast(String message) {
    Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
  }

  // A native toast is a fallback when the user has already left the feedback page.
  private void showExportResult(String message) {
    if (isFinishing() || isDestroyed()) return;
    if (web == null) {
      toast(message);
      return;
    }
    String script =
        "window.weibuFeedbackExportResult && window.weibuFeedbackExportResult("
            + JSONObject.quote(message)
            + ")";
    web.evaluateJavascript(
        script,
        shown -> {
          if (!"true".equals(shown) && !isFinishing() && !isDestroyed()) toast(message);
        });
  }

  @Override
  protected void onActivityResult(int requestCode, int resultCode, Intent data) {
    super.onActivityResult(requestCode, resultCode, data);
    if (requestCode == ChatDocuments.REQUEST && chatDocuments != null)
      chatDocuments.onResult(resultCode, data);
    if (requestCode == FeedbackFiles.REQUEST) feedbackFiles.onResult(resultCode, data);
  }

  @Override
  public void onBackPressed() {
    if (navigation == null || !navigation.handleBack()) super.onBackPressed();
  }

  private void destroyWeb() {
    if (chatDocuments != null) {
      chatDocuments.close();
      chatDocuments = null;
    }
    if (navigation != null) {
      navigation.detach();
      navigation = null;
    }
    if (web != null) {
      root.removeView(web);
      web.destroy();
      web = null;
    }
  }

  @Override
  protected void onDestroy() {
    clearLoading();
    destroyWeb();
    super.onDestroy();
  }
}
