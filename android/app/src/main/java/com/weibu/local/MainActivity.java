package com.weibu.local;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.widget.Toast;
import java.nio.charset.StandardCharsets;
import android.os.Bundle;
import android.webkit.*;
import android.net.Uri;
import android.widget.TextView;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.os.Build;
import android.graphics.Insets;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.view.Gravity;
import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.provider.Settings;
import android.graphics.Color;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;

public class MainActivity extends Activity {
 private WebView web;
 private FrameLayout root;
 private ObjectAnimator startupMotion;
 private void installRoot(){
  root=new FrameLayout(this);root.setBackgroundColor(Color.rgb(248,248,238));
  if(Build.VERSION.SDK_INT>=30){
   getWindow().setDecorFitsSystemWindows(false);
   getWindow().setStatusBarColor(Color.TRANSPARENT);getWindow().setNavigationBarColor(Color.TRANSPARENT);
   getWindow().setNavigationBarContrastEnforced(false);
   root.setOnApplyWindowInsetsListener((v,insets)->{
    int types=WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime();
    Insets safe=insets.getInsets(types);v.setPadding(safe.left,safe.top,safe.right,safe.bottom);
    return new WindowInsets.Builder(insets).setInsets(types,Insets.NONE).setInsetsIgnoringVisibility(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout(),Insets.NONE).build();
   });
  }
  setContentView(root);
  // PhoneWindow needs the decor view before it can provide the insets controller.
  if(Build.VERSION.SDK_INT>=30){
   WindowInsetsController bars=getWindow().getInsetsController();if(bars!=null)bars.setSystemBarsAppearance(WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS|WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS|WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
  }
  root.requestApplyInsets();
 }
 private int dp(float value){return Math.round(value*getResources().getDisplayMetrics().density);}
 private void showLoading(){
  ImageView leaf=new ImageView(this);leaf.setImageResource(com.weibu.local.R.drawable.ic_leaf);leaf.setContentDescription("微步正在读取本地数据");
  root.addView(leaf,new FrameLayout.LayoutParams(dp(52),dp(52),Gravity.CENTER));
  if(Settings.Global.getFloat(getContentResolver(),Settings.Global.ANIMATOR_DURATION_SCALE,1f)>0f){startupMotion=ObjectAnimator.ofFloat(leaf,"alpha",1f,.45f);startupMotion.setDuration(850);startupMotion.setRepeatMode(ValueAnimator.REVERSE);startupMotion.setRepeatCount(ValueAnimator.INFINITE);startupMotion.start();}
 }
 private void clearLoading(){if(startupMotion!=null){startupMotion.cancel();startupMotion=null;}root.removeAllViews();}
 private void showStartupError(){clearLoading();TextView error=new TextView(this);error.setText("本地服务启动失败，请检查安装版本或重新打开。");error.setGravity(Gravity.CENTER);error.setPadding(dp(24),dp(12),dp(24),dp(12));error.setTextColor(Color.rgb(48,72,58));root.addView(error,new FrameLayout.LayoutParams(-1,-1));}

 private static final int EXPORT_FEEDBACK=701;
 private byte[] pendingExport;
 private void copy(String name, File dst, boolean replace) throws IOException {
  if(dst.exists()&&!replace)return;
  File temp=new File(dst.getParentFile(),dst.getName()+".tmp");
  try(InputStream in=getAssets().open(name);OutputStream out=new FileOutputStream(temp)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);}
  if(!temp.renameTo(dst))throw new IOException("无法初始化文件");
 }
 @Override public void onCreate(Bundle state){super.onCreate(state);
  installRoot();showLoading();
  new Thread(()->{try{
    File home=getFilesDir(), db=new File(home,"weibu.sqlite"), html=new File(home,"index.html"), config=new File(home,"model-config.json");
    copy("weibu-seed.sqlite",db,false);copy("index.html",html,true);File channel=new File(home,"release-channel.json");copy("release-channel.json",channel,true);
    PackageInfo installed=getPackageManager().getPackageInfo(getPackageName(),0);
    synchronized(Python.class){if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));}
    String url=Python.getInstance().getModule("server").callAttr("start_local",db.getAbsolutePath(),config.getAbsolutePath(),html.getAbsolutePath(),installed.versionName,installed.versionCode,channel.getAbsolutePath()).toString();
    runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())showWeb(url);});
  }catch(Exception e){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())showStartupError();});}}).start();
 }
 private void showWeb(String url){Uri origin=Uri.parse(url);web=new WebView(this);WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setSupportMultipleWindows(false);s.setJavaScriptCanOpenWindowsAutomatically(false);WebView.setWebContentsDebuggingEnabled(false);
  web.addJavascriptInterface(new FeedbackFiles(),"WeibuFiles");
  web.addJavascriptInterface(new PendingChat(),"WeibuPendingChat");
  web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request){Uri u=request.getUrl();
   if("http".equals(u.getScheme())&&"127.0.0.1".equals(u.getHost())&&u.getPort()==origin.getPort())return false;
   if(request.isForMainFrame()&&request.hasGesture()&&"https".equals(u.getScheme())&&u.getHost()!=null){try{startActivity(new Intent(Intent.ACTION_VIEW,u).addCategory(Intent.CATEGORY_BROWSABLE));}catch(Exception e){toast("无法打开外部浏览器");}}
   return true;}});
  clearLoading();web.setBackgroundColor(Color.rgb(248,248,238));root.addView(web,new FrameLayout.LayoutParams(-1,-1));root.requestApplyInsets();web.loadUrl(url);
 }
 private void toast(String message){Toast.makeText(this,message,Toast.LENGTH_SHORT).show();}
 public final class PendingChat {
  private android.content.SharedPreferences prefs(){return getSharedPreferences("pending_chat_v1",MODE_PRIVATE);}
  private boolean valid(String id){return id!=null&&id.matches("[A-Za-z0-9_-]{1,200}");}
  @JavascriptInterface public synchronized boolean put(String id,String value){
   if(!valid(id)||value==null||value.length()>200000)return false;
   android.content.SharedPreferences p=prefs();if(!p.contains(id)&&p.getAll().size()>=100)return false;
   return p.edit().putString(id,value).commit();
  }
  @JavascriptInterface public synchronized boolean remove(String id){return valid(id)&&prefs().edit().remove(id).commit();}
  @JavascriptInterface public synchronized String list(){org.json.JSONArray a=new org.json.JSONArray();for(Object v:prefs().getAll().values())if(v instanceof String)a.put(v);return a.toString();}
 }
 public final class FeedbackFiles {
  @JavascriptInterface public void saveFeedback(String name,String text){runOnUiThread(()->{
   if(pendingExport!=null){toast("已有导出正在处理");return;}
   if(name==null||!name.matches("weibu-feedback-[0-9]{8}\\.md")||text==null||text.length()>8000000){toast("导出内容超出限制");return;}
   byte[] data=text.getBytes(StandardCharsets.UTF_8);if(data.length>8000000){toast("导出内容超出限制");return;}
   pendingExport=data;Intent pick=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/markdown").putExtra(Intent.EXTRA_TITLE,name);
   try{startActivityForResult(pick,EXPORT_FEEDBACK);}catch(Exception e){pendingExport=null;toast("无法打开文件选择器");}
  });}
 }
 @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){super.onActivityResult(requestCode,resultCode,data);if(requestCode!=EXPORT_FEEDBACK)return;byte[] content=pendingExport;pendingExport=null;
  if(resultCode!=RESULT_OK||data==null||data.getData()==null){toast("已取消导出");return;}
  if(content==null){toast("导出内容已失效，请重新导出");return;}
  Uri destination=data.getData();new Thread(()->{try(OutputStream out=getContentResolver().openOutputStream(destination,"wt")){if(out==null)throw new IOException("no stream");out.write(content);out.flush();}catch(Exception e){runOnUiThread(()->toast("文件写入失败，请重新导出"));return;}runOnUiThread(()->toast("建议文件已保存"));}).start();
 }
 @Override protected void onDestroy(){if(startupMotion!=null){startupMotion.cancel();startupMotion=null;}if(web!=null){root.removeView(web);web.destroy();web=null;}super.onDestroy();}
}
