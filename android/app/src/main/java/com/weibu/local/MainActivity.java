package com.weibu.local;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import android.net.Uri;
import android.widget.TextView;
import android.view.View;
import android.graphics.Color;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;

public class MainActivity extends Activity {
 private WebView web;
 private void copy(String name, File dst, boolean replace) throws IOException {
  if(dst.exists()&&!replace)return;
  File temp=new File(dst.getParentFile(),dst.getName()+".tmp");
  try(InputStream in=getAssets().open(name);OutputStream out=new FileOutputStream(temp)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);}
  if(!temp.renameTo(dst))throw new IOException("无法初始化文件");
 }
 @Override public void onCreate(Bundle state){super.onCreate(state);
  TextView loading=new TextView(this);loading.setText("微步正在打开本地数据…");loading.setGravity(17);loading.setTextColor(Color.rgb(48,72,58));setContentView(loading);
  new Thread(()->{try{
    File home=getFilesDir(), db=new File(home,"weibu.sqlite"), html=new File(home,"index.html"), config=new File(home,"model-config.json");
    copy("weibu-seed.sqlite",db,false);copy("index.html",html,true);
    synchronized(Python.class){if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));}
    String url=Python.getInstance().getModule("server").callAttr("start_local",db.getAbsolutePath(),config.getAbsolutePath(),html.getAbsolutePath()).toString();
    runOnUiThread(()->{if(!isFinishing())showWeb(url);});
  }catch(Exception e){runOnUiThread(()->loading.setText("本地服务启动失败，请检查安装版本或重新打开。"));}}).start();
 }
 private void showWeb(String url){Uri origin=Uri.parse(url);web=new WebView(this);WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setSupportMultipleWindows(false);s.setJavaScriptCanOpenWindowsAutomatically(false);WebView.setWebContentsDebuggingEnabled(false);
  web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request){Uri u=request.getUrl();return !"http".equals(u.getScheme())||!"127.0.0.1".equals(u.getHost())||u.getPort()!=origin.getPort();}});
  setContentView(web);web.loadUrl(url);
 }
 @Override protected void onDestroy(){if(web!=null){web.destroy();web=null;}super.onDestroy();}
}
