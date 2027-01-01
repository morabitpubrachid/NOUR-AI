package com.nour.ai;

import android.app.*;
import android.content.*;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import java.util.Locale;
import android.graphics.Color;
import android.view.*;
import android.widget.*;
import java.util.ArrayList;
import java.net.HttpURLConnection;
import java.net.URL;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Scanner;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

public class MainActivity extends Activity {
  private static final String LOCAL="http://127.0.0.1:8080";
  private static final String[] LANG={"ar-MA","ar-SA","fr-FR","en-US"};
  private EditText input;
  private TextView status;
  private LinearLayout messages;
  private ScrollView scroll;
  private Button[] modes=new Button[3];
  private int mode=0;
  private String localServer=LOCAL,cloudServer="",language="ar-MA";
  private boolean computerModel=false;
  private Link pairedLink;
  private TextToSpeech tts;
  private boolean speakReplies=false;
  private String attachmentText="",attachmentName="";\n  private final ExecutorService localExecutor=Executors.newSingleThreadExecutor();\n  private volatile boolean nativeReady=false, nativeLoading=false;\n  private volatile boolean activityDestroyed=false;

  private int dp(int n){return (int)(n*getResources().getDisplayMetrics().density+.5f);}
  @Override public void onCreate(Bundle b){
    super.onCreate(b);
    SharedPreferences p=getPreferences(0);
    localServer=p.getString("server",LOCAL); cloudServer=p.getString("cloudServer","");
    language=p.getString("language","ar-MA"); computerModel=p.getBoolean("computerModel",false); speakReplies=p.getBoolean("speakReplies",false);
    mode=p.getInt("uiMode",0); pairedLink=link(); build(); tts=new TextToSpeech(this,result->{if(result==TextToSpeech.SUCCESS)tts.setLanguage(Locale.forLanguageTag(language));}); setMode(mode); initializeNativeEngine(); handleIntent(getIntent());
  }
  private int messageCount=0, tokenEstimate=0;
  private TextView counters, engineLabel, welcome, hint;
  private LinearLayout suggestions;
  private CheckBox taskMode;
  private Spinner languagePicker;
  private void build(){
    final int ink=Color.rgb(48,47,43), muted=Color.rgb(130,127,118), paper=Color.rgb(250,249,246);
    LinearLayout root=new LinearLayout(this); root.setOrientation(1); root.setPadding(dp(15),dp(10),dp(15),dp(9)); root.setBackgroundColor(paper);
    LinearLayout head=new LinearLayout(this); head.setGravity(Gravity.CENTER_VERTICAL); head.setPadding(0,dp(5),0,dp(12));
    Button menu=new Button(this); menu.setText("☰"); menu.setTextSize(19); menu.setTextColor(ink); menu.setAllCaps(false); menu.setBackgroundColor(Color.TRANSPARENT); head.addView(menu,new LinearLayout.LayoutParams(dp(44),dp(44))); menu.setOnClickListener(v->showSidebar());
    TextView mark=new TextView(this); mark.setText("N"); mark.setTextSize(20); mark.setTypeface(null,1); mark.setTextColor(Color.WHITE); mark.setGravity(Gravity.CENTER); mark.setBackgroundColor(Color.rgb(197,108,76)); head.addView(mark,new LinearLayout.LayoutParams(dp(38),dp(38)));
    TextView brand=new TextView(this); brand.setText("  NOUR AI\n  مساعدك الذكي"); brand.setTextSize(15); brand.setTextColor(ink); brand.setTypeface(null,1); head.addView(brand,new LinearLayout.LayoutParams(0,-2,1));
    status=new TextView(this); status.setText("جارٍ فحص المحرك"); status.setTextColor(muted); status.setTextSize(10); status.setPadding(dp(8),dp(7),dp(8),dp(7)); status.setBackgroundColor(Color.rgb(240,237,229)); head.addView(status); root.addView(head);
    View line=new View(this); line.setBackgroundColor(Color.rgb(231,228,220)); root.addView(line,new LinearLayout.LayoutParams(-1,dp(1)));
    welcome=new TextView(this); welcome.setText("✳\n\nأهلاً بك، كيف نقدر نعاونك؟\nفكّر، اسأل، خطّط، وخدم مع NOUR AI."); welcome.setTextColor(ink); welcome.setTextSize(19); welcome.setGravity(Gravity.CENTER); welcome.setLineSpacing(dp(4),1f); welcome.setPadding(dp(6),dp(22),dp(6),dp(18)); root.addView(welcome);
    hint=new TextView(this); hint.setText("شنو بغيتي نديرو اليوم؟"); hint.setTextColor(muted); hint.setTextSize(12); hint.setGravity(Gravity.CENTER); hint.setPadding(0,0,0,dp(8)); root.addView(hint);
    HorizontalScrollView suggestionScroll=new HorizontalScrollView(this);suggestionScroll.setHorizontalScrollBarEnabled(false);
    suggestions=new LinearLayout(this);suggestions.setGravity(Gravity.CENTER_VERTICAL);
    addSuggestion("✧  شرح وتعلّم","شرح ليا فكرة معقدة بطريقة بسيطة",ink,muted);
    addSuggestion("⌘  تنظيم المهام","عاونّي نخطط لمهمة ونقسمها لخطوات",ink,muted);
    addSuggestion("✎  الكتابة","كتب ليا مسودة رسالة احترافية",ink,muted);
    suggestionScroll.addView(suggestions);root.addView(suggestionScroll,new LinearLayout.LayoutParams(-1,dp(72)));
    LinearLayout tabs=new LinearLayout(this); tabs.setGravity(Gravity.CENTER); tabs.setPadding(0,dp(2),0,dp(12));
    String[] names={"بسيط","Cloud","Cloud + بسيط"};
    for(int i=0;i<3;i++){final int n=i; Button x=new Button(this); x.setText(names[i]); x.setTextSize(11); x.setAllCaps(false); x.setTextColor(ink); x.setPadding(dp(1),0,dp(1),0); x.setBackgroundColor(Color.rgb(241,239,233)); x.setOnClickListener(v->setMode(n)); modes[i]=x; LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,dp(42),1); p.setMargins(dp(3),0,dp(3),0); tabs.addView(x,p);}
    root.addView(tabs);
    scroll=new ScrollView(this); scroll.setFillViewport(true); messages=new LinearLayout(this); messages.setOrientation(1); messages.setPadding(dp(2),dp(8),dp(2),dp(12)); scroll.addView(messages); root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
    addMessage("السلام عليكم! أنا NOUR AI. اكتب رسالتك لنبدأ.",false);
    restoreHistory();
    LinearLayout meta=new LinearLayout(this); meta.setGravity(Gravity.CENTER_VERTICAL); meta.setPadding(dp(4),dp(4),dp(4),dp(5));
    engineLabel=new TextView(this); engineLabel.setText("● المحرك المحلي"); engineLabel.setTextColor(Color.rgb(150,143,129)); engineLabel.setTextSize(10); meta.addView(engineLabel,new LinearLayout.LayoutParams(0,-2,1));
    counters=new TextView(this); counters.setText("0 رسالة · 0 رمز تقريباً"); counters.setTextColor(muted); counters.setTextSize(10); meta.addView(counters); root.addView(meta);
    LinearLayout compose=new LinearLayout(this); compose.setOrientation(1); compose.setPadding(dp(11),dp(7),dp(8),dp(6)); compose.setBackgroundColor(Color.WHITE);
    android.graphics.drawable.GradientDrawable edge=new android.graphics.drawable.GradientDrawable(); edge.setColor(Color.WHITE); edge.setCornerRadius(dp(18)); edge.setStroke(dp(1),Color.rgb(222,218,209)); compose.setBackground(edge);
    input=new EditText(this); input.setTextColor(ink); input.setHintTextColor(Color.rgb(160,155,145)); input.setHint("اكتب رسالتك إلى NOUR..."); input.setTextSize(15); input.setMinLines(2); input.setMaxLines(5); input.setPadding(dp(7),dp(6),dp(7),dp(6)); input.setBackgroundColor(Color.TRANSPARENT); compose.addView(input,new LinearLayout.LayoutParams(-1,-2));
    LinearLayout tools=new LinearLayout(this); tools.setGravity(Gravity.CENTER_VERTICAL);
    Button attach=new Button(this); attach.setText("＋"); attach.setContentDescription("إرفاق ملف نصي"); attach.setTextSize(20); attach.setAllCaps(false); attach.setTextColor(ink); attach.setBackgroundColor(Color.TRANSPARENT); attach.setOnClickListener(v->pickAttachment()); tools.addView(attach,new LinearLayout.LayoutParams(dp(38),dp(42)));
    Button mic=new Button(this); mic.setText("🎙"); mic.setTextSize(17); mic.setAllCaps(false); mic.setTextColor(ink); mic.setBackgroundColor(Color.TRANSPARENT); mic.setOnClickListener(v->listen()); tools.addView(mic,new LinearLayout.LayoutParams(dp(40),dp(42)));
    languagePicker=new Spinner(this); languagePicker.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"الدارجة","العربية","Français","English"})); String[] codes={"ar-MA","ar-SA","fr-FR","en-US"}; for(int i=0;i<codes.length;i++)if(codes[i].equals(language))languagePicker.setSelection(i); languagePicker.setBackgroundColor(Color.TRANSPARENT); tools.addView(languagePicker,new LinearLayout.LayoutParams(dp(88),dp(42)));
    CheckBox speak=new CheckBox(this); speak.setText("قراءة"); speak.setTextSize(10); speak.setTextColor(muted); speak.setChecked(speakReplies); speak.setOnCheckedChangeListener((v,checked)->{speakReplies=checked;getPreferences(0).edit().putBoolean("speakReplies",checked).apply();}); tools.addView(speak,new LinearLayout.LayoutParams(dp(66),dp(42)));
    taskMode=new CheckBox(this); taskMode.setText("وضع المهام"); taskMode.setTextSize(10); taskMode.setTextColor(muted); taskMode.setButtonTintList(android.content.res.ColorStateList.valueOf(Color.rgb(190,105,75))); tools.addView(taskMode,new LinearLayout.LayoutParams(0,dp(42),1));
    Button send=new Button(this); send.setText("↑"); send.setContentDescription("إرسال"); send.setTextSize(23); send.setTextColor(Color.WHITE); send.setAllCaps(false); send.setBackgroundColor(Color.rgb(194,105,75)); send.setOnClickListener(v->sendTask()); tools.addView(send,new LinearLayout.LayoutParams(dp(48),dp(43)));
    compose.addView(tools); root.addView(compose);
    LinearLayout bottom=new LinearLayout(this); bottom.setGravity(Gravity.CENTER_VERTICAL); bottom.setPadding(dp(2),dp(5),dp(2),0);
    TextView safety=new TextView(this); safety.setText("NOUR قد يخطئ؛ راجع المعلومات المهمة."); safety.setTextColor(muted); safety.setTextSize(9); bottom.addView(safety,new LinearLayout.LayoutParams(0,-2,1));
    Button stop=new Button(this); stop.setText("■ إيقاف"); stop.setTextSize(10); stop.setAllCaps(false); stop.setTextColor(muted); stop.setBackgroundColor(Color.TRANSPARENT); stop.setOnClickListener(v->{if(NourService.instance!=null){NourService.instance.cancelFromUi();addMessage("طلبت إيقاف المهمة.",false);}}); bottom.addView(stop); root.addView(bottom);
    setContentView(root);
  }
  private void addSuggestion(String label,String prompt,int ink,int muted){
    Button card=new Button(this);card.setText(label);card.setAllCaps(false);card.setTextSize(11);card.setTextColor(ink);card.setPadding(dp(9),0,dp(9),0);
    android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable();bg.setColor(Color.WHITE);bg.setCornerRadius(dp(12));bg.setStroke(dp(1),Color.rgb(233,230,223));card.setBackground(bg);
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(132),dp(54));lp.setMargins(dp(3),dp(3),dp(5),dp(3));suggestions.addView(card,lp);
    card.setOnClickListener(v->{input.setText(prompt);input.setSelection(input.getText().length());input.requestFocus();((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).showSoftInput(input,android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);});
  }
  private void showSidebar(){
    final Dialog drawer=new Dialog(this);
    LinearLayout panel=new LinearLayout(this);panel.setOrientation(1);panel.setPadding(dp(20),dp(28),dp(16),dp(18));panel.setBackgroundColor(Color.rgb(250,249,246));
    TextView heading=new TextView(this);heading.setText("NOUR AI");heading.setTextSize(22);heading.setTypeface(null,1);heading.setTextColor(Color.rgb(48,47,43));heading.setPadding(dp(4),dp(8),0,dp(4));panel.addView(heading);
    TextView sub=new TextView(this);sub.setText("مساعدك الذكي");sub.setTextSize(12);sub.setTextColor(Color.rgb(130,127,118));sub.setPadding(dp(4),0,0,dp(24));panel.addView(sub);
    addDrawerItem(panel,"＋","محادثة جديدة",()->{getPreferences(0).edit().remove("chatHistory").apply();messages.removeAllViews();messageCount=0;tokenEstimate=0;welcome.setVisibility(View.VISIBLE);hint.setVisibility(View.VISIBLE);suggestions.setVisibility(View.VISIBLE);addMessage("بدأنا محادثة جديدة. كيف نقدر نعاونك؟",false);updateCounters();drawer.dismiss();});
    addDrawerItem(panel,"⚙","الإعدادات",()->{drawer.dismiss();settings();});
    addDrawerItem(panel,"◉","حالة الاتصال",()->{drawer.dismiss();String local="المحرك المحلي: "+localServer;String cloud=cloudServer.isEmpty()?"Cloud: غير مهيأ":"Cloud: "+cloudServer;new AlertDialog.Builder(this).setTitle("حالة NOUR AI").setMessage(local+"\n"+cloud+"\n\nظهور العنوان لا يعني أن النموذج شغال؛ حالة الاتصال كتتأكد عند إرسال الرسالة.").setPositiveButton("حسناً",null).show();});
    View divider=new View(this);divider.setBackgroundColor(Color.rgb(231,228,220));LinearLayout.LayoutParams dpLine=new LinearLayout.LayoutParams(-1,dp(1));dpLine.topMargin=dp(16);dpLine.bottomMargin=dp(14);panel.addView(divider,dpLine);
    TextView modesTitle=new TextView(this);modesTitle.setText("أوضاع التشغيل");modesTitle.setTextColor(Color.rgb(130,127,118));modesTitle.setTextSize(12);modesTitle.setPadding(dp(4),0,0,dp(8));panel.addView(modesTitle);
    addDrawerItem(panel,"◌","بسيط · محلي",()->{setMode(0);drawer.dismiss();});
    addDrawerItem(panel,"☁","Cloud",()->{setMode(1);drawer.dismiss();});
    addDrawerItem(panel,"⇄","Cloud + بسيط",()->{setMode(2);drawer.dismiss();});
    drawer.setContentView(panel);
    Window w=drawer.getWindow();if(w!=null){w.setBackgroundDrawableResource(android.R.color.transparent);w.setLayout(dp(300),-1);w.setGravity(Gravity.START);w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);WindowManager.LayoutParams a=w.getAttributes();a.dimAmount=.28f;w.setAttributes(a);}
    drawer.show();if(w!=null)w.setLayout(dp(300),-1);
  }
  private void addDrawerItem(LinearLayout panel,String icon,String label,Runnable action){
    LinearLayout item=new LinearLayout(this);item.setGravity(Gravity.CENTER_VERTICAL);item.setPadding(dp(12),0,dp(8),0);item.setBackgroundColor(Color.TRANSPARENT);
    TextView symbol=new TextView(this);symbol.setText(icon);symbol.setTextSize(19);symbol.setTextColor(Color.rgb(194,105,75));symbol.setGravity(Gravity.CENTER);item.addView(symbol,new LinearLayout.LayoutParams(dp(34),dp(48)));
    TextView title=new TextView(this);title.setText(label);title.setTextSize(14);title.setTextColor(Color.rgb(48,47,43));title.setPadding(dp(10),0,0,0);item.addView(title,new LinearLayout.LayoutParams(0,dp(48),1));
    item.setOnClickListener(v->action.run());panel.addView(item,new LinearLayout.LayoutParams(-1,dp(48)));
  }
  private void updateCounters(){if(counters!=null)counters.setText(messageCount+" رسالة · "+tokenEstimate+" رمز تقريباً");}
  private void setMode(int m){
    mode=Math.max(0,Math.min(2,m)); getPreferences(0).edit().putInt("uiMode",mode).apply();
    for(int i=0;i<3;i++){modes[i].setTextColor(i==mode?Color.WHITE:Color.rgb(75,72,65));modes[i].setBackgroundColor(i==mode?Color.rgb(194,105,75):Color.rgb(240,238,232));}
    String label=mode==0?"بسيط · محلي":(mode==1?(cloudServer.isEmpty()?"Cloud · غير مهيأ":"Cloud متاح"):(cloudServer.isEmpty()?"Cloud غير مهيأ · المحلي متاح":"Cloud + بسيط"));
    status.setText(label); if(engineLabel!=null)engineLabel.setText(cloudServer.isEmpty()?"● المحرك المحلي":"● المحلي  ·  Cloud"); if(mode==0)checkLocalEngine();
  }
  private void saveHistory(String text,boolean user){
    SharedPreferences p=getPreferences(0);
    String old=p.getString("chatHistory","");
    String line=(user?"U:":"A:")+text.replace('\n',' ').replace('|',' ')+'\n';
    String all=old+line;
    if(all.length()>12000)all=all.substring(all.length()-12000);
    p.edit().putString("chatHistory",all).apply();
  }
  private void restoreHistory(){
    String saved=getPreferences(0).getString("chatHistory","");
    if(saved.isEmpty())return;
    welcome.setVisibility(View.GONE); hint.setVisibility(View.GONE); suggestions.setVisibility(View.GONE);
    messages.removeAllViews();messageCount=0;tokenEstimate=0;
    for(String line:saved.split("\n")){
      if(line.length()<3)continue;
      boolean user=line.startsWith("U:");String value=line.substring(2);
      TextView b=new TextView(this);b.setText(value);b.setTextColor(user?Color.WHITE:Color.rgb(55,53,48));b.setTextSize(15);b.setPadding(dp(14),dp(11),dp(14),dp(11));
      android.graphics.drawable.GradientDrawable bubble=new android.graphics.drawable.GradientDrawable();bubble.setColor(user?Color.rgb(190,105,75):Color.rgb(241,239,233));bubble.setCornerRadius(dp(16));b.setBackground(bubble);
      LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);lp.width=(int)(getResources().getDisplayMetrics().widthPixels*.84);lp.gravity=user?Gravity.RIGHT:Gravity.LEFT;lp.setMargins(dp(2),dp(5),dp(2),dp(5));messages.addView(b,lp);
      messageCount++;tokenEstimate+=Math.max(1,value.length()/4);
    }
    updateCounters();scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));
  }
  private void addMessage(String text,boolean user){
    TextView b=new TextView(this); b.setText(text); b.setTextColor(user?Color.WHITE:Color.rgb(55,53,48)); b.setTextSize(15); b.setLineSpacing(dp(3),1f); b.setPadding(dp(14),dp(11),dp(14),dp(11));
    android.graphics.drawable.GradientDrawable bubble=new android.graphics.drawable.GradientDrawable(); bubble.setColor(user?Color.rgb(190,105,75):Color.rgb(241,239,233)); bubble.setCornerRadius(dp(16)); b.setBackground(bubble);
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2); lp.width=(int)(getResources().getDisplayMetrics().widthPixels*.84); lp.gravity=user?Gravity.RIGHT:Gravity.LEFT; lp.setMargins(dp(2),dp(5),dp(2),dp(5)); messages.addView(b,lp);
    if(!text.startsWith("بدأت المهمة")&&!text.equals("NOUR كيجاوبك…")&&!text.equals("السلام عليكم! أنا NOUR AI. اكتب رسالتك لنبدأ.")){messageCount++;tokenEstimate+=Math.max(1,text.length()/4);updateCounters();saveHistory(text,user);}
    scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));
  }
  private void sendTask(){
    String typed=input.getText().toString().trim(); String task=typed; if(!attachmentText.isEmpty())task=(typed.isEmpty()?"حلل الملف المرفق وأجب عن محتواه.":typed)+"\n\n[الملف المرفق: "+attachmentName+"]\n"+attachmentText; if(task.isEmpty())return;
    boolean useNative = mode==0 || (mode==2 && cloudServer.trim().isEmpty());
    String endpoint=mode==1?cloudServer:(mode==2&&!cloudServer.trim().isEmpty()?cloudServer:localServer);
    if(mode==1&&(endpoint.trim().isEmpty()||!endpoint.startsWith("https://"))){addMessage("وضع Cloud مازال ما متهيّأش. دخل عنوان سيرفر Cloud آمن (HTTPS) من الإعدادات أولاً.",false);settings();return;}
    if(mode==2&&!cloudServer.trim().isEmpty()&&!cloudServer.startsWith("https://")){addMessage("عنوان Cloud خاصو يبدأ بـ HTTPS. راجع الإعدادات أو استعمل وضع بسيط.",false);settings();return;}
    welcome.setVisibility(View.GONE); hint.setVisibility(View.GONE);
    addMessage(typed+(attachmentName.isEmpty()?"":"\n📎 "+attachmentName),true); input.setText(""); attachmentText="";attachmentName="";
    language=new String[]{"ar-MA","ar-SA","fr-FR","en-US"}[languagePicker.getSelectedItemPosition()];
    if(!taskMode.isChecked()){
      addMessage("NOUR كيجاوبك…",false);status.setText("كيحضّر الجواب…");
      if(useNative){generateNative(task);return;}
      startChatDirect(task,endpoint,null);
      return;
    }
    if(NourService.instance==null){addMessage("باش يتحكم NOUR فالهاتف، فعّل خدمة الوصول من الإعدادات.",false);return;}
    addMessage("بدأت المهمة. غادي نطلب موافقتك قبل كل ضغطة أو كتابة أو إجراء تحكّم.",false); status.setText("المهمة خدامة…");
    NourService.instance.start(task,endpoint,language,pairedLink,computerModel&&pairedLink!=null);
  }
  private void initializeNativeEngine(){
    if(!NativeEngine.isAvailable()){
      status.setText("المحرك الأصلي غير متاح في هذه النسخة");
      return;
    }
    if(nativeReady||nativeLoading)return;
    nativeLoading=true;status.setText("كيجهّز NOUR AI…");
    localExecutor.execute(()->{
      try{
        File model=ModelManager.download(this,(done,total)->{
          final int percent=(int)(done*100L/Math.max(1L,total));
          runOnUiThread(()->{if(!activityDestroyed)status.setText("تنزيل النموذج "+percent+"%");});
        });
        android.app.ActivityManager manager=(android.app.ActivityManager)getSystemService(ACTIVITY_SERVICE);
        android.app.ActivityManager.MemoryInfo memory=new android.app.ActivityManager.MemoryInfo();
        manager.getMemoryInfo(memory);
        if(memory.totalMem < 2L*1024L*1024L*1024L || memory.availMem < 700L*1024L*1024L)
          throw new java.io.IOException("الهاتف يحتاج ذاكرة RAM متاحة أكثر لتشغيل هذا النموذج بأمان.");
        int threads=Math.max(2,Math.min(4,Runtime.getRuntime().availableProcessors()));
        boolean loaded=NativeEngine.loadModel(model.getAbsolutePath(),2048,threads);
        if(!loaded)throw new java.io.IOException("تعذر تحميل نموذج Qwen داخل المحرك الأصلي.");
        nativeReady=true;
        runOnUiThread(()->{if(!activityDestroyed){status.setText("NOUR AI جاهز · محلي");if(engineLabel!=null)engineLabel.setText("● Qwen داخل الهاتف");}});
      }catch(Exception e){
        final String detail=e.getMessage()==null?"خطأ غير معروف":e.getMessage();
        runOnUiThread(()->{if(!activityDestroyed)status.setText("تعذر تجهيز النموذج: "+detail);});
      }finally{nativeLoading=false;}
    });
  }
  private void generateNative(final String prompt){
    if(!nativeReady){
      addMessage(nativeLoading?"النموذج ما زال كيتحمّل. عاود بعد ما يكمّل.":"النموذج المحلي مازال ما تجهّزش. تأكد من المساحة والذاكرة ثم أعد فتح التطبيق.",false);
      status.setText(nativeLoading?"تنزيل/تحميل النموذج…":"المحرك المحلي غير جاهز");
      return;
    }
    localExecutor.execute(()->{
      String answer;
      try{
        answer=NativeEngine.generate(prompt,600);
        if(answer==null||answer.trim().isEmpty())throw new java.io.IOException("النموذج لم يرجع جواباً.");
      }catch(Throwable e){answer="وقع خطأ أثناء التوليد المحلي: "+(e.getMessage()==null?e.getClass().getSimpleName():e.getMessage());}
      final String result=answer.trim();
      runOnUiThread(()->{
        if(activityDestroyed)return;
        if(messages.getChildCount()>0){View lastView=messages.getChildAt(messages.getChildCount()-1);if(lastView instanceof TextView&&((TextView)lastView).getText().toString().equals("NOUR كيجاوبك…"))messages.removeView(lastView);}
        addMessage(result,false);
        status.setText(result.startsWith("وقع خطأ")?"خطأ في المحرك المحلي":"جاهز · يعمل دون خادم");
        if(speakReplies&&tts!=null){tts.setLanguage(Locale.forLanguageTag(language));tts.speak(result,TextToSpeech.QUEUE_FLUSH,null,"nour-reply");}
      });
    });
  }
  private void checkLocalEngine(){
    if(mode!=0)return;
    status.setText("كيختبر المحرك المحلي…");
    new Thread(()->{
      boolean ok=false;
      try{HttpURLConnection h=(HttpURLConnection)new URL(localServer+"/health").openConnection();h.setConnectTimeout(2500);h.setReadTimeout(2500);ok=h.getResponseCode()==200;h.disconnect();}catch(Exception ignored){}
      final boolean ready=ok;
      runOnUiThread(()->{if(mode==0)status.setText(ready?"المحرك المحلي متصل":"المحرك المحلي غير شغال");});
    }).start();
  }
  // Basic greetings work without a model server; other questions still require a real AI engine.
  private String offlineReply(String prompt){
    String p=prompt==null?"":prompt.trim().toLowerCase(java.util.Locale.ROOT);
    if(p.isEmpty())return null;
    if(p.contains("السلام عليكم")||p.equals("سلام")||p.startsWith("سلام "))return "وعليكم السلام ورحمة الله! مرحبا بيك. أنا NOUR AI. نقدر نرد على التحية بلا اتصال، ولكن باش نجاوب على الأسئلة والمهام بذكاء خاص تشغيل نموذج محلي أو إعداد Cloud آمن.";
    if(p.equals("مرحبا")||p.equals("مرحباً")||p.equals("اهلا")||p.equals("أهلا")||p.equals("أهلاً")||p.equals("hi")||p.equals("hello"))return "مرحبا بيك! أنا NOUR AI. المحرك الذكي مازال ما متصلش؛ نقدر نحييك دابا، أما الأجوبة على الأسئلة والمهام فتحتاج تشغيل النموذج المحلي أو إعداد Cloud.";
    if(p.contains("شكون نتا")||p.contains("من أنت")||p.contains("who are you"))return "أنا NOUR AI، مساعد على الهاتف. باش نجاوب على الأسئلة وننفذ المهام بذكاء خاص المحرك المحلي أو Cloud يكون متصل.";
    return null;
  }
  private void startChatDirect(final String prompt, final String server, final String fallback){
    new Thread(()->{
      String answer=null; Exception last=null;
      String[] endpoints=(fallback==null||fallback.trim().isEmpty()||fallback.equals(server))?new String[]{server}:new String[]{server,fallback};
      for(String endpoint:endpoints){
        HttpURLConnection http=null;
        try{
          URL base=new URL(endpoint);
          if(!base.getHost().equals("127.0.0.1")&&!base.getHost().equals("localhost")&&!base.getProtocol().equals("https"))throw new java.io.IOException("سيرفر خارجي خاصو HTTPS");
          JSONArray chatMessages=new JSONArray()
            .put(new JSONObject().put("role","system").put("content","أنت NOUR AI، مساعد ودود ومفيد. أجب مباشرة بلغة المستخدم ولهجته وبنص عادي واضح. لا تدّع تنفيذ أي إجراء على الهاتف أو الحاسوب."))
            .put(new JSONObject().put("role","user").put("content",prompt));
          // Use the portable OpenAI-compatible request supported by llama.cpp and common cloud endpoints.
          // Avoid provider-specific JSON-schema extensions that can make otherwise healthy models reject chat requests.
          JSONObject body=new JSONObject().put("model","local-model").put("messages",chatMessages).put("temperature",0).put("max_tokens",600);
          http=(HttpURLConnection)new URL(endpoint+"/v1/chat/completions").openConnection();
          http.setConnectTimeout(10000);http.setReadTimeout(180000);http.setDoOutput(true);http.setRequestProperty("Content-Type","application/json");
          OutputStream out=http.getOutputStream();out.write(body.toString().getBytes("UTF-8"));out.close();
          int code=http.getResponseCode();InputStream in=code==200?http.getInputStream():http.getErrorStream();
          String raw=new Scanner(in,"UTF-8").useDelimiter("\\A").next();in.close();
          if(code!=200)throw new java.io.IOException("HTTP "+code+": "+raw);
          String content=new JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
          content=content==null?"":content.trim();
          // Accept both a plain-text assistant reply and legacy {"answer":"..."} responses.
          if(content.startsWith("{")){
            try{answer=new JSONObject(content).optString("answer",content).trim();}
            catch(org.json.JSONException ignored){answer=content;}
          }else{answer=content;}
          if(answer.isEmpty())throw new java.io.IOException("النموذج رجّع جواباً فارغاً");
          break;
        }catch(Exception e){last=e;}finally{if(http!=null)http.disconnect();}
      }
      boolean offline=false;
      if(answer==null){
        String greeting=offlineReply(prompt);
        if(greeting!=null){answer=greeting;offline=true;}
        else {String detail=last==null?"unknown":(last.getMessage()==null?last.getClass().getSimpleName():last.getMessage());answer="ما قدرتش نوصل للنموذج الذكي. المحرك المحلي ما خدامش أو Cloud ما مهيّأش. شغّل نموذج متوافق على "+server+" أو دخل عنوان Cloud HTTPS من الإعدادات. التفاصيل: "+detail;}
      }
      final String result=answer; final boolean usedOffline=offline;
      runOnUiThread(()->{
        if(messages.getChildCount()>0){View lastView=messages.getChildAt(messages.getChildCount()-1);if(lastView instanceof TextView&&((TextView)lastView).getText().toString().equals("NOUR كيجاوبك…"))messages.removeView(lastView);}
        addMessage(result,false);status.setText(usedOffline?"رد ترحيبي محلي · المحرك غير متصل":(result.startsWith("ما قدرتش")?"المحرك غير متاح":"جاهز"));if(speakReplies&&tts!=null){tts.setLanguage(Locale.forLanguageTag(language));tts.speak(result,TextToSpeech.QUEUE_FLUSH,null,"nour-reply");}
      });
    }).start();
  }
  private void settings(){
    LinearLayout box=new LinearLayout(this); box.setOrientation(1); box.setPadding(dp(16),dp(6),dp(16),0);
    TextView hint=new TextView(this); hint.setText("الإعدادات التقنية مخفية هنا، وما كتظهرش في الشاشة الرئيسية."); box.addView(hint);
    EditText local=new EditText(this); local.setSingleLine(true); local.setHint("عنوان النموذج المحلي"); local.setText(localServer); box.addView(local);
    EditText cloud=new EditText(this); cloud.setSingleLine(true); cloud.setHint("عنوان Cloud الآمن (HTTPS)"); cloud.setText(cloudServer); box.addView(cloud);
    Spinner lang=new Spinner(this); lang.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,LANG)); for(int i=0;i<LANG.length;i++)if(LANG[i].equals(language))lang.setSelection(i); box.addView(lang);
    EditText pair=new EditText(this); pair.setSingleLine(true); pair.setHint("nour://... لربط الحاسوب"); pair.setInputType( android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD); box.addView(pair);
    CheckBox pc=new CheckBox(this); pc.setText("استعمل نموذج الحاسوب المربوط"); pc.setChecked(computerModel); box.addView(pc);
    TextView linked=new TextView(this); linked.setText(pairedLink==null?"ما كاين حتى حاسوب مربوط":"الحاسوب مربوط: "+pairedLink.host+":"+pairedLink.port); box.addView(linked);
    AlertDialog d=new AlertDialog.Builder(this).setTitle("إعدادات NOUR AI").setView(box).setPositiveButton("حفظ",null).setNeutralButton("إعدادات الوصول",null).setNegativeButton("إغلاق",null).create();
    d.setOnShowListener(v->{d.getButton(-1).setOnClickListener(w->{localServer=local.getText().toString().trim();cloudServer=cloud.getText().toString().trim();language=(String)lang.getSelectedItem();computerModel=pc.isChecked();getPreferences(0).edit().putString("server",localServer).putString("cloudServer",cloudServer).putString("language",language).putBoolean("computerModel",computerModel).apply();String s=pair.getText().toString().trim();if(!s.isEmpty())pair(s);setMode(mode);d.dismiss();});d.getButton(-3).setOnClickListener(w->startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));});
    d.show();
  }
  private void pair(String line){try{Link.parse(line);getPreferences(0).edit().putString("link",Vault.seal(line.trim())).apply();pairedLink=link();Toast.makeText(this,"تم ربط الحاسوب",0).show();}catch(Exception e){Toast.makeText(this,"تعذر الربط: "+e.getMessage(),1).show();}}
  private Link link(){String s=getPreferences(0).getString("link","");if(s.isEmpty())return null;try{return Link.parse(Vault.open(s));}catch(Exception e){return null;}}
  private void openedByLink(Intent i){if(i==null||i.getData()==null||!"nour".equals(i.getData().getScheme()))return;final String line=i.getDataString();i.setData(null);final Link l;try{l=Link.parse(line);}catch(Exception e){return;}new AlertDialog.Builder(this).setTitle("ربط NOUR AI بحاسوب؟").setMessage(l.host+":"+l.port+"\nوافق غير إلا كان هادا حاسوبك وبديتي الربط بيدك.").setPositiveButton("ربط",(d,w)->pair(line)).setNegativeButton("لا",null).show();}
  private void handleIntent(Intent i){
    if(i==null)return;
    if("com.nour.ai.TASK_RESULT".equals(i.getAction())){
      String result=i.getStringExtra("result");
      if(result!=null&&!result.isEmpty()){addMessage(result,false);status.setText("جاهز");if(speakReplies&&tts!=null)tts.speak(result,TextToSpeech.QUEUE_FLUSH,null,"nour-task-result");}
      i.setAction(null);i.removeExtra("result");
    }
    openedByLink(i);
  }
  @Override protected void onDestroy(){activityDestroyed=true; if(tts!=null)tts.shutdown(); super.onDestroy();}\n  @Override protected void onNewIntent(Intent i){super.onNewIntent(i);setIntent(i);handleIntent(i);}
  private void pickAttachment(){
    Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT);pick.addCategory(Intent.CATEGORY_OPENABLE);pick.setType("*/*");
    pick.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"text/plain","text/markdown","text/csv","application/json","text/x-python","text/html","application/xml"});
    startActivityForResult(pick,2);
  }
  private void readAttachment(Intent data){
    try{
      android.net.Uri uri=data.getData();String name="ملف مرفق";
      android.database.Cursor cursor=getContentResolver().query(uri,null,null,null,null);
      if(cursor!=null){try{int index=cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);if(cursor.moveToFirst()&&index>=0)name=cursor.getString(index);}finally{cursor.close();}}
      java.io.InputStream stream=getContentResolver().openInputStream(uri);java.io.ByteArrayOutputStream out=new java.io.ByteArrayOutputStream();byte[] buffer=new byte[8192];int n,total=0;
      while((n=stream.read(buffer))!=-1){total+=n;if(total>1024*1024){stream.close();throw new java.io.IOException("الملف أكبر من 1 MB");}out.write(buffer,0,n);}stream.close();
      attachmentText=new String(out.toByteArray(),java.nio.charset.StandardCharsets.UTF_8);attachmentName=name;input.setHint("📎 "+name+" — اكتب سؤالك حول الملف");Toast.makeText(this,"تم إرفاق "+name,Toast.LENGTH_SHORT).show();
    }catch(Exception e){Toast.makeText(this,"تعذر قراءة الملف: "+e.getMessage(),Toast.LENGTH_LONG).show();}
  }
  @Override protected void onDestroy(){if(tts!=null){tts.stop();tts.shutdown();}super.onDestroy();}
  private void listen(){Intent i=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);i.putExtra(RecognizerIntent.EXTRA_LANGUAGE,language);try{startActivityForResult(i,1);}catch(Exception e){Toast.makeText(this,"ما كاينش تطبيق للتعرف على الصوت",1).show();}}
  @Override protected void onActivityResult(int r,int c,Intent i){super.onActivityResult(r,c,i);if(c!=RESULT_OK||i==null)return;if(r==1){ArrayList<String>w=i.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);if(w!=null&&!w.isEmpty())input.setText(w.get(0));}else if(r==2)readAttachment(i);}
}