package com.nour.ai;

import android.app.*;
import android.content.*;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.graphics.Color;
import android.view.*;
import android.widget.*;
import java.util.ArrayList;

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

  private int dp(int n){return (int)(n*getResources().getDisplayMetrics().density+.5f);}
  @Override public void onCreate(Bundle b){
    super.onCreate(b);
    SharedPreferences p=getPreferences(0);
    localServer=p.getString("server",LOCAL); cloudServer=p.getString("cloudServer","");
    language=p.getString("language","ar-MA"); computerModel=p.getBoolean("computerModel",false);
    mode=p.getInt("uiMode",0); pairedLink=link(); build(); setMode(mode); handleIntent(getIntent());
  }
  private void build(){
    LinearLayout root=new LinearLayout(this); root.setOrientation(1); root.setPadding(dp(16),dp(12),dp(16),dp(10)); root.setBackgroundColor(Color.rgb(12,15,23));
    LinearLayout head=new LinearLayout(this); head.setGravity(Gravity.CENTER_VERTICAL);
    TextView mark=new TextView(this); mark.setText("✦"); mark.setTextSize(24); mark.setTextColor(-1); mark.setPadding(dp(12),dp(5),dp(12),dp(5)); mark.setBackgroundColor(Color.rgb(91,78,190)); head.addView(mark);
    TextView brand=new TextView(this); brand.setText("  NOUR AI\n  مساعدك الذكي"); brand.setTextSize(17); brand.setTextColor(-1); head.addView(brand,new LinearLayout.LayoutParams(0,-2,1));
    status=new TextView(this); status.setTextColor(Color.rgb(135,220,180)); status.setTextSize(11); head.addView(status); root.addView(head);
    TextView welcome=new TextView(this); welcome.setText("أهلاً بك، كيف نقدر نعاونك؟\nاسأل، ناقش، خطّط، أو اطلب مني ننجز مهمة."); welcome.setTextColor(-1); welcome.setTextSize(18); welcome.setGravity(Gravity.CENTER); welcome.setPadding(dp(4),dp(24),dp(4),dp(16)); root.addView(welcome);
    LinearLayout tabs=new LinearLayout(this); tabs.setGravity(Gravity.CENTER);
    String[] names={"بسيط","Cloud","Cloud + بسيط"};
    for(int i=0;i<3;i++){final int n=i; Button x=new Button(this); x.setText(names[i]); x.setTextSize(11); x.setAllCaps(false); x.setPadding(dp(1),0,dp(1),0); x.setOnClickListener(v->setMode(n)); modes[i]=x; tabs.addView(x,new LinearLayout.LayoutParams(0,dp(45),1));}
    root.addView(tabs);
    scroll=new ScrollView(this); messages=new LinearLayout(this); messages.setOrientation(1); messages.setPadding(0,dp(10),0,dp(10)); scroll.addView(messages); root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
    addMessage("السلام عليكم! أنا NOUR AI. اكتب رسالتك لنبدأ.",false);
    LinearLayout compose=new LinearLayout(this); compose.setGravity(Gravity.CENTER_VERTICAL); compose.setPadding(dp(6),dp(4),dp(6),dp(4)); compose.setBackgroundColor(Color.rgb(29,36,50));
    input=new EditText(this); input.setTextColor(-1); input.setHintTextColor(Color.rgb(150,160,178)); input.setHint("اكتب رسالتك إلى NOUR..."); input.setTextSize(15); input.setMinLines(1); input.setMaxLines(4); compose.addView(input,new LinearLayout.LayoutParams(0,-2,1));
    Button send=new Button(this); send.setText("إرسال"); send.setAllCaps(false); send.setOnClickListener(v->sendTask()); compose.addView(send); root.addView(compose);
    LinearLayout actions=new LinearLayout(this); actions.setGravity(Gravity.CENTER);
    Button mic=new Button(this); mic.setText("🎙 تكلم"); mic.setAllCaps(false); mic.setOnClickListener(v->listen());
    Button settings=new Button(this); settings.setText("⚙ الإعدادات"); settings.setAllCaps(false); settings.setOnClickListener(v->settings());
    actions.addView(mic,new LinearLayout.LayoutParams(0,dp(46),1)); actions.addView(settings,new LinearLayout.LayoutParams(0,dp(46),1)); root.addView(actions);
    TextView safety=new TextView(this); safety.setText("كل ضغطة أو كتابة أو إجراء تحكّم يحتاج موافقتك."); safety.setTextColor(Color.rgb(130,142,160)); safety.setTextSize(10); safety.setGravity(Gravity.CENTER); root.addView(safety);
    setContentView(root);
  }
  private void setMode(int m){
    mode=Math.max(0,Math.min(2,m)); getPreferences(0).edit().putInt("uiMode",mode).apply();
    for(int i=0;i<3;i++){modes[i].setTextColor(-1);modes[i].setBackgroundColor(i==mode?Color.rgb(91,78,190):Color.rgb(35,43,58));}
    status.setText(mode==0?"بسيط · محلي":(cloudServer.isEmpty()?"Cloud · الإعداد مطلوب":(mode==1?"Cloud":"Cloud + بسيط")));
  }
  private void addMessage(String text,boolean user){
    TextView b=new TextView(this); b.setText(text); b.setTextColor(-1); b.setTextSize(15); b.setPadding(dp(13),dp(10),dp(13),dp(10)); b.setBackgroundColor(user?Color.rgb(76,65,157):Color.rgb(29,38,54));
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2); lp.setMargins(0,dp(5),0,dp(5)); messages.addView(b,lp); scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));
  }
  private void sendTask(){
    String task=input.getText().toString().trim(); if(task.isEmpty())return;
    String endpoint=mode==0?localServer:cloudServer;
    if(mode!=0&&(endpoint.trim().isEmpty()||!endpoint.startsWith("https://"))){addMessage("Cloud مازال ما متهيّأش. دخل عنوان سيرفر Cloud آمن (HTTPS) من الإعدادات أولاً.",false);settings();return;}
    addMessage(task,true); input.setText("");
    if(NourService.instance==null){addMessage("فعّل خدمة NOUR AI من إعدادات الوصول الموجودة داخل الإعدادات.",false);return;}
    addMessage("بدأت المهمة. غادي نطلب موافقتك قبل كل ضغطة أو كتابة أو إجراء تحكّم.",false); status.setText("المهمة خدامة…");
    NourService.instance.start(task,endpoint,language,pairedLink,computerModel&&pairedLink!=null);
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
      if(result!=null&&!result.isEmpty()){addMessage(result,false);status.setText("جاهز");}
      i.setAction(null);i.removeExtra("result");
    }
    openedByLink(i);
  }
  @Override protected void onNewIntent(Intent i){super.onNewIntent(i);setIntent(i);handleIntent(i);}
  private void listen(){Intent i=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);i.putExtra(RecognizerIntent.EXTRA_LANGUAGE,language);try{startActivityForResult(i,1);}catch(Exception e){Toast.makeText(this,"ما كاينش تطبيق للتعرف على الصوت",1).show();}}
  @Override protected void onActivityResult(int r,int c,Intent i){super.onActivityResult(r,c,i);if(r==1&&c==RESULT_OK&&i!=null){ArrayList<String>w=i.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);if(w!=null&&!w.isEmpty())input.setText(w.get(0));}}
}