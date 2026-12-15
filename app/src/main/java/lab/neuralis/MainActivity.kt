package lab.neuralis

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.*
import androidx.webkit.WebViewAssetLoader
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayInputStream
import java.io.File
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val bg = Color.rgb(16,23,25)
    private val panel = Color.rgb(27,39,42)
    private val ink = Color.rgb(233,241,239)
    private val muted = Color.rgb(158,180,180)
    private val mint = Color.rgb(168,227,208)
    private val executor = Executors.newSingleThreadExecutor()
    private val handler = Handler(Looper.getMainLooper())
    private val keyFields = mutableListOf<EditText>()
    private val modelFields = mutableListOf<EditText>()
    private var root: LinearLayout? = null
    private var web: WebView? = null
    private var summary: TextView? = null
    private var details: TextView? = null
    private var status: TextView? = null
    private var runButton: Button? = null
    private var stepButton: Button? = null
    private var intervention: Button? = null
    private var backButton: Button? = null
    private var latest = JSONObject()
    private var journal: String? = null
    private var ready = false
    private var running = false
    private var busy = false
    private var liveScreen = false
    private var destroyed = false
    private var vision = false
    private var local = true
    private var engineId = "genesis"
    private var accelerated = false
    private lateinit var engineChoice: Spinner
    private lateinit var learningChoice: Spinner
    private lateinit var speedChoice: Spinner
    private var saveButton: Button? = null
    private var manual = false
    private var interval = 30000L
    private var setupPreferences: JSONObject? = null
    private val next = Runnable { if (running && !busy) turn() }
    private lateinit var mode: Spinner
    private lateinit var control: Spinner
    private lateinit var perception: Spinner
    private lateinit var death: Spinner
    private lateinit var memory: Spinner
    private lateinit var liveWeather: CheckBox
    private lateinit var randomEvents: CheckBox
    private lateinit var interventionAllowed: CheckBox
    private lateinit var rounds: EditText
    private lateinit var budget: EditText
    private lateinit var delay: EditText
    private lateinit var seed: EditText
    private lateinit var lat: EditText
    private lateinit var lon: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        showSetup()
    }
    private fun dp(n: Int) = (n * resources.displayMetrics.density + 0.5f).toInt()
    private fun shape(color: Int, radius: Int = 16) = GradientDrawable().apply {
        setColor(color); cornerRadius = dp(radius).toFloat()
    }
    private fun column(padding: Int = 0) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(padding),dp(padding),dp(padding),dp(padding))
    }
    private fun row() = LinearLayout(this).apply { orientation=LinearLayout.HORIZONTAL; gravity=Gravity.CENTER_VERTICAL }
    private fun text(s: String, size: Float=14f, color: Int=ink, bold: Boolean=false) = TextView(this).apply {
        text=s; textSize=size; setTextColor(color); if(bold) setTypeface(typeface,Typeface.BOLD)
        setPadding(0,dp(3),0,dp(3))
    }
    private fun button(s: String, primary: Boolean=false, action: ()->Unit) = Button(this).apply {
        text=s; isAllCaps=false; textSize=13f; minHeight=dp(46); minimumHeight=dp(46)
        setTextColor(if(primary) bg else ink)
        background=shape(if(primary) mint else panel,12)
        setOnClickListener { action() }
    }
    private fun gap(parent: LinearLayout, n: Int=10) { parent.addView(View(this),LinearLayout.LayoutParams(1,dp(n))) }
    private fun addButton(parent: LinearLayout,b: Button) {
        parent.addView(b,LinearLayout.LayoutParams(0,dp(46),1f).apply { setMargins(dp(3),0,dp(3),0) })
    }
    private fun field(hint: String, value: String="", secret: Boolean=false, numeric: Boolean=false) = EditText(this).apply {
        this.hint=hint; setText(value); setTextColor(ink); setHintTextColor(muted); textSize=14f
        setSingleLine(true); setPadding(dp(12),dp(8),dp(12),dp(8)); background=shape(bg,10)
        inputType=when { secret -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            numeric -> InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED or InputType.TYPE_NUMBER_FLAG_DECIMAL
            else -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS }
        importantForAutofill=View.IMPORTANT_FOR_AUTOFILL_NO
        isSaveEnabled=false
    }
    private fun labeled(parent:LinearLayout,label:String,v:View) {
        parent.addView(text(label,12f,muted)); parent.addView(v,LinearLayout.LayoutParams(-1,dp(48))); gap(parent,7)
    }
    private fun spinner(vararg options:String)=Spinner(this).apply {
        adapter=ArrayAdapter(this@MainActivity,android.R.layout.simple_spinner_dropdown_item,options.toList())
        background=shape(bg,10)
    }
    private fun check(label:String,checked:Boolean)=CheckBox(this).apply { text=label; isChecked=checked; setTextColor(ink) }
    private fun section(parent:LinearLayout,title:String,subtitle:String=""):LinearLayout {
        val box=column(14); box.background=shape(panel)
        box.addView(text(title,17f,ink,true))
        if(subtitle.isNotEmpty()) box.addView(text(subtitle,12f,muted))
        gap(box,8); parent.addView(box,LinearLayout.LayoutParams(-1,-2)); gap(parent,12); return box
    }
    private fun py() = synchronized(Python::class.java) {
        if(!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
        Python.getInstance().getModule("neuralis")
    }
    private fun message(s:String) { if(!destroyed) Toast.makeText(this,s,Toast.LENGTH_LONG).show() }

    private fun showSetup() {
        liveScreen=false
        ready=false
        val previousKeys=keyFields.map { it.text.toString() }
        val previousModels=modelFields.map { it.text.toString() }
        keyFields.clear();modelFields.clear()
        val base=column(18); base.setBackgroundColor(bg)
        root=base
        base.addView(text("NEURALIS",30f,mint,true))
        base.addView(text("01 / EXPERIMENT SETUP",12f,muted,true))
        base.addView(text("Five independent minds. One shared world.",19f,ink))
        gap(base,14)
        val brainType=section(base,"01   Intelligence engine","GENESIS uses generic experience prediction and random pulses without a predefined dictionary. No AI keys needed.")
        engineChoice=spinner("GENESIS · Emergent experiment","ORIGIN · Symbolic planning","CHAOS · Random experiment","Local neural PPO","Random baseline","Gemini comparison")
        learningChoice=spinner("Fresh intelligence","Resume saved brains","Frozen evaluation")
        speedChoice=spinner("Fast training (32 rounds per batch)","Live 3D (one round at a time)")
        labeled(brainType,"Brain type",engineChoice);labeled(brainType,"Learning mode",learningChoice);labeled(brainType,"Training speed",speedChoice)
        brainType.addView(text("Fresh starts empty. Resume loads the selected engine checkpoint. Frozen evaluation prevents persistent vocabulary or weight changes.",12f,muted))
        val brains=section(base,"Gemini connections","Optional comparison only. Keys stay in memory.")
        for(i in 0..4) {
            brains.addView(text("CITIZEN 0"+(i+1),12f,mint,true))
            val k=field("Gemini API key",previousKeys.getOrElse(i){""},true)
            val m=field("Model ID",previousModels.getOrElse(i){"gemini-2.5-flash-lite"})
            keyFields.add(k);modelFields.add(m);labeled(brains,"Private API key",k)
            val line=row()
            line.addView(m,LinearLayout.LayoutParams(0,dp(46),2f))
            addButton(line,button("Discover"){ discover(i) })
            brains.addView(line);gap(brains,14)
        }
        brains.visibility=View.GONE
        engineChoice.onItemSelectedListener=object:AdapterView.OnItemSelectedListener{
            override fun onNothingSelected(p:AdapterView<*>?){}
            override fun onItemSelected(p:AdapterView<*>?,v:View?,position:Int,id:Long){
                brains.visibility=if(position==3)View.VISIBLE else View.GONE
                learningChoice.isEnabled=position<2; speedChoice.isEnabled=position!=3
                perception.isEnabled=position==3; if(position!=3)perception.setSelection(1)
                budget.isEnabled=position==3;delay.isEnabled=position==3;memory.isEnabled=position==3
            }
        }
        val rules=section(base,"02   Research rules","Only model-issued actions can change a citizen. Numeric signals have no assigned meaning.")
        mode=spinner("Symbols only","Symbols + gestures")
        control=spinner("Normal channel","Silenced symbols","Shuffled symbols")
        perception=spinner("Structured senses + vision","Structured senses only")
        death=spinner("Permanent death","Replace citizen")
        memory=spinner("Reset memory","Persistent private memory")
        labeled(rules,"Communication",mode); labeled(rules,"Control condition",control)
        labeled(rules,"Perception",perception); labeled(rules,"Death",death); labeled(rules,"Memory",memory)
        val world=section(base,"03   World and budget","Virtual survival, real model calls. A free-tier quota is not guaranteed by the app.")
        randomEvents=check("Random environmental challenges",true)
        liveWeather=check("Use live weather for approximate coordinates",false)
        interventionAllowed=check("Allow manual interventions",true)
        world.addView(randomEvents);world.addView(liveWeather);world.addView(interventionAllowed)
        lat=field("Latitude","20",numeric=true);lon=field("Longitude","77",numeric=true)
        labeled(world,"Weather latitude",lat);labeled(world,"Weather longitude",lon)
        seed=field("Random seed (blank = new)",numeric=true)
        rounds=field("0 = continuous","0",numeric=true)
        budget=field("Calls per citizen","60",numeric=true)
        delay=field("Seconds between rounds","30",numeric=true)
        labeled(world,"Seed for reproducible runs",seed);labeled(world,"Round limit (0 = continuous)",rounds)
        labeled(world,"Maximum calls per citizen",budget);labeled(world,"Round spacing (minimum 20 sec)",delay)
        perception.setSelection(1)
        setupPreferences?.let { p ->
            engineChoice.setSelection(if(p.optInt("engineSchema")==4)p.optInt("engine") else 0);learningChoice.setSelection(p.optInt("learning"));speedChoice.setSelection(p.optInt("speed"));
            mode.setSelection(p.optInt("mode")); control.setSelection(p.optInt("control")); perception.setSelection(p.optInt("perception"))
            death.setSelection(p.optInt("death")); memory.setSelection(p.optInt("memory"))
            randomEvents.isChecked=p.optBoolean("random",true); liveWeather.isChecked=p.optBoolean("live",true); interventionAllowed.isChecked=p.optBoolean("manual",true)
            lat.setText(p.optString("lat","20"));lon.setText(p.optString("lon","77"));seed.setText(p.optString("seed",""))
            rounds.setText(p.optString("rounds","0"));budget.setText(p.optString("budget","60"));delay.setText(p.optString("delay","30"))
        }
        base.addView(button("Create experiment",true){ begin() },LinearLayout.LayoutParams(-1,dp(54)))
        gap(base,8);base.addView(text("The world will open paused. Review the citizens and press Run when ready. Backgrounding pauses requests.",12f,muted))
        val scroll=ScrollView(this).apply { isFillViewport=true; setBackgroundColor(bg);addView(base) }
        setContentView(scroll)
    }

    private fun discover(i:Int) {
        val key=keyFields[i].text.toString().trim()
        if(key.isEmpty()){message("Enter this citizen's API key first");return}
        if(busy){message("Please finish the current request");return}
        busy=true
        val progress=android.app.ProgressDialog.show(this,"Discover models","Checking Gemini catalog…",true,false)
        executor.execute {
            try {
                val array=JSONArray(py().callAttr("list_models",key).toString())
                val models=Array(array.length()){array.getString(it)}
                runOnUiThread {
                    busy=false; if(destroyed)return@runOnUiThread
                    progress.dismiss()
                    if(models.isEmpty())message("No generateContent models found")
                    else AlertDialog.Builder(this).setTitle("Choose model · Citizen "+(i+1))
                        .setItems(models){_,which->modelFields[i].setText(models[which])}.show()
                }
            } catch(e:Exception){runOnUiThread{busy=false;if(!destroyed){progress.dismiss();message("Model discovery failed. Check key and network.")}}}
        }
    }
    private fun begin() {
        if(busy)return
        val keys=keyFields.map{it.text.toString().trim()}
        engineId=listOf("genesis","origin","chaos","local","random","gemini")[engineChoice.selectedItemPosition]
        local=engineId!="gemini"
        accelerated=local&&speedChoice.selectedItemPosition==0
        if(!local&&(keys.any{it.isBlank()} || keys.toSet().size!=5)){message("Enter five distinct API keys");return}
        val models=modelFields.map{it.text.toString().trim()}
        if(!local&&models.any{it.isBlank()}){message("Enter five model IDs");return}
        val n=rounds.text.toString().toIntOrNull()
        val b=budget.text.toString().toIntOrNull()
        val d=delay.text.toString().toLongOrNull()
        val latitude=lat.text.toString().toDoubleOrNull()
        val longitude=lon.text.toString().toDoubleOrNull()
        val seedText=seed.text.toString().trim()
        val seedValue=seedText.toLongOrNull()
        if(n==null||n !in 0..100000||b==null||b !in 1..10000||d==null||d !in 20..3600||
            latitude==null||latitude !in -90.0..90.0||longitude==null||longitude !in -180.0..180.0||
            (seedText.isNotEmpty()&&seedValue==null)){message("Check duration, budget, coordinates and seed");return}
        setupPreferences=JSONObject().put("engineSchema",4).put("engine",engineChoice.selectedItemPosition).put("learning",learningChoice.selectedItemPosition).put("speed",speedChoice.selectedItemPosition).put("mode",mode.selectedItemPosition).put("control",control.selectedItemPosition)
            .put("perception",perception.selectedItemPosition).put("death",death.selectedItemPosition).put("memory",memory.selectedItemPosition)
            .put("random",randomEvents.isChecked).put("live",liveWeather.isChecked).put("manual",interventionAllowed.isChecked)
            .put("lat",lat.text.toString()).put("lon",lon.text.toString()).put("seed",seedText)
            .put("rounds",n.toString()).put("budget",b.toString()).put("delay",d.toString())
        vision=!local&&perception.selectedItemPosition==0
        manual=interventionAllowed.isChecked
        interval=if(local) (if(accelerated) 60L else 1200L) else d*1000L
        val config=JSONObject().put("engine",engineId)
            .put("local_mode",listOf("fresh","resume","evaluate")[learningChoice.selectedItemPosition])
        if(!local)config.put("keys",JSONArray(keys)).put("models",JSONArray(models))
        config
            .put("mode",if(mode.selectedItemPosition==0)"symbols" else "gestures")
            .put("control",listOf("normal","silenced","shuffled")[control.selectedItemPosition])
            .put("vision",vision).put("manual",manual).put("live",liveWeather.isChecked)
            .put("random",randomEvents.isChecked).put("death",if(death.selectedItemPosition==0)"terminal" else "replace")
            .put("memory",if(memory.selectedItemPosition==0)"reset" else "persistent")
            .put("rounds",n).put("budget",b).put("lat",latitude).put("lon",longitude)
        if(seedValue!=null)config.put("seed",seedValue)
        busy=true
        executor.execute{
            try{
                val module=py()
                val snapshot=JSONObject(module.callAttr("start",config.toString(),File(filesDir,"research").absolutePath).toString())
                val path=module.callAttr("journal_path").toString()
                runOnUiThread{busy=false;if(!destroyed){journal=path;latest=snapshot;showLive()}}
            }catch(e:Exception){runOnUiThread{busy=false;message(if(local)"Could not create local experiment. For Resume/Evaluate, create and save a matching checkpoint first." else "Could not create experiment. Check model IDs and settings.")}}
        }
    }

    private fun showLive() {
        liveScreen=true;running=false;ready=false
        val base=column(10);base.setBackgroundColor(bg);root=base
        val head=row()
        val brand=column()
        brand.addView(text("NEURALIS",24f,mint,true));brand.addView(text("02 / LIVE OBSERVATORY",10f,muted,true))
        head.addView(brand,LinearLayout.LayoutParams(0,-2,1f))
        backButton=button("Setup"){ returnSetup() };head.addView(backButton,LinearLayout.LayoutParams(dp(84),dp(46)))
        base.addView(head)
        status=text("Preparing 3D renderer…",12f,muted);base.addView(status)
        val w=WebView(this);web=w
        w.setBackgroundColor(bg)
        val loader=WebViewAssetLoader.Builder().addPathHandler("/assets/",WebViewAssetLoader.AssetsPathHandler(this)).build()
        w.settings.apply { javaScriptEnabled=true; allowFileAccess=false; allowContentAccess=false; domStorageEnabled=false; mixedContentMode=android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW; blockNetworkLoads=false }
        w.webViewClient=object:WebViewClient(){
            override fun shouldInterceptRequest(view:WebView,request:WebResourceRequest):WebResourceResponse? {
                return loader.shouldInterceptRequest(request.url) ?: WebResourceResponse("text/plain","UTF-8",403,"Blocked",emptyMap(),ByteArrayInputStream(byteArrayOf()))
            }
            override fun shouldOverrideUrlLoading(view:WebView,request:WebResourceRequest)=true
            override fun onPageFinished(view:WebView,url:String){
                if(!liveScreen||web!==view)return
                view.evaluateJavascript("Boolean(window.neuralis && window.neuralis.ready)") { value ->
                    ready=value=="true"
                    if(ready){ render();setRendering(!(local&&accelerated&&running));status?.text=if(running&&local&&accelerated)"Fast training · graphics paused" else if(local)"Paused · "+engineId.uppercase()+" ready" else "Paused · Gemini ready" }
                    else status?.text="3D renderer not ready. Check WebGL2 / Android System WebView."
                    syncControls()
                }
            }
        }
        base.addView(w,LinearLayout.LayoutParams(-1,0,1f))
        w.loadUrl("https://appassets.androidplatform.net/assets/index.html")
        val camera=row()
        addButton(camera,button("Overview"){w.evaluateJavascript("window.neuralis?.focus(-1)",null)})
        val choice=spinner("Overview","Citizen 01","Citizen 02","Citizen 03","Citizen 04","Citizen 05")
        choice.onItemSelectedListener=object:AdapterView.OnItemSelectedListener{
            override fun onNothingSelected(p:AdapterView<*>?){}
            override fun onItemSelected(p:AdapterView<*>?,v:View?,position:Int,id:Long){w.evaluateJavascript("window.neuralis?.focus("+(position-1)+")",null)}
        }
        camera.addView(choice,LinearLayout.LayoutParams(0,dp(44),1f));base.addView(camera)
        summary=text("",13f,ink,true);base.addView(summary)
        details=text("",12f,muted);details?.maxLines=15
        val scroll=ScrollView(this);scroll.addView(details);base.addView(scroll,LinearLayout.LayoutParams(-1,dp(116)))
        val controls=row()
        runButton=button("Run",true){if(running)pause() else resumeRun()}
        stepButton=button("One round"){turn()}
        addButton(controls,runButton!!);addButton(controls,stepButton!!);base.addView(controls);gap(base,6)
        val actions=row()
        intervention=button("Challenge"){challengeDialog()}
        addButton(actions,intervention!!);addButton(actions,button("Export journal"){export()})
        base.addView(actions)
        if(local){
            val learnRow=row()
            saveButton=button("Save brains"){saveBrains()};addButton(learnRow,saveButton!!)
            addButton(learnRow,button("Brain details"){learningStats()});base.addView(learnRow)
        }else saveButton=null
        var expanded=false
        val expand=button("Expand"){ }
        expand.setOnClickListener {
            expanded=!expanded
            expand.text=if(expanded)"Details" else "Expand"
            summary?.visibility=if(expanded)View.GONE else View.VISIBLE
            scroll.visibility=if(expanded)View.GONE else View.VISIBLE
            actions.visibility=if(expanded)View.GONE else View.VISIBLE
        }
        addButton(camera,expand)
        setContentView(base)
        render()
        syncControls()
    }
    private fun render() {
        val agents=latest.optJSONArray("agents") ?: JSONArray()
        val m=latest.optJSONObject("metrics") ?: JSONObject()
        val alive=(0 until agents.length()).count{agents.getJSONObject(it).optBoolean("alive")}
        val gate=if(latest.optBoolean("shelter_open"))"OPEN" else "LOCKED"
        summary?.text="Round "+latest.optInt("tick")+"   ·   "+alive+"/5 alive   ·   Shelter "+gate+
            "\n"+latest.optString("hazard").uppercase()+"  /  "+latest.optJSONObject("weather")?.optString("source")+"   ·   "+m.optInt("signals")+" signals   ·   "+m.optInt("calls")+" calls"
        val lines=mutableListOf<String>()
        val origin=latest.optJSONObject("origin")
        if(origin!=null){
            summary?.text=engineId.uppercase()+" · Step "+latest.optInt("tick")+" · Episode "+origin.optInt("episode")+" · "+alive+"/5 alive\n"+origin.optInt("grounded")+" grounded associations · "+origin.optInt("plans")+" plans · Shelter "+gate
            lines.add("Symbols invented "+origin.optInt("inventions")+" · interpretations "+origin.optInt("interpreted"))
            val bs=origin.optJSONArray("brains")?:JSONArray()
            for(i in 0 until bs.length()){val b=bs.getJSONObject(i);lines.add("0"+(i+1)+" · "+b.optString("goal")+" · "+b.optInt("symbols")+" symbols")}
        }
        val learn=latest.optJSONObject("learning")
        if(learn!=null){
            summary?.text="Step "+latest.optInt("tick")+" · Episode "+learn.optInt("episode")+" · "+alive+"/5 alive\nMean reward "+learn.optDouble("mean_reward")+" · "+learn.optInt("updates")+" updates · Shelter "+gate
            lines.add("LOCAL PPO · "+learn.optInt("parameters")+" weights / brain · "+learn.optString("mode"))
        }
        for(i in 0 until agents.length()){
            val a=agents.getJSONObject(i)
            lines.add("0"+(i+1)+"  HP "+a.optInt("health")+"  E "+a.optInt("energy")+"  W "+a.optInt("water")+"  ·  "+a.optString("last")+" / "+a.optString("status"))
        }
        val msgs=latest.optJSONArray("messages") ?: JSONArray()
        if(msgs.length()>0) lines.add("Channel: "+(0 until msgs.length()).joinToString("  "){ val msg=msgs.getJSONObject(it); msg.optString("from")+":"+msg.optJSONArray("signal") })
        lines.add("Unique signals "+m.optInt("distinct_signals")+" · tokens "+m.optInt("tokens")+" · rejected "+m.optInt("rejected")+" · seed "+latest.optLong("seed"))
        details?.text=lines.joinToString("\n")
        if(ready)web?.evaluateJavascript("window.neuralis.update("+latest.toString()+")",null)
        if(latest.optBoolean("finished")){pause();status?.text="Finished · "+latest.optString("reason")}
        syncControls()
    }
    private fun syncControls(){
        val done=latest.optBoolean("finished")
        runButton?.text=if(running)"Pause" else "Run"
        runButton?.isEnabled=running||(!busy&&!done&&(ready||local))
        stepButton?.isEnabled=!running&&!busy&&!done&&(ready||local)
        saveButton?.isEnabled=!busy&&!running&&(latest.optJSONObject("learning")?.optBoolean("training")==true||latest.optJSONObject("origin")?.optBoolean("training")==true)
        intervention?.isEnabled=manual&&!busy&&!running&&!done
        backButton?.isEnabled=!busy
    }
    private fun setRendering(enabled:Boolean){if(ready)web?.evaluateJavascript("window.neuralis.setRendering("+enabled+")",null)}
    private fun resumeRun(){if((!ready&&!local)||busy||latest.optBoolean("finished"))return;running=true;if(local&&accelerated)setRendering(false);turn()}
    private fun pause(){running=false;handler.removeCallbacks(next);setRendering(true);if(!busy)status?.text="Paused";syncControls()}
    private fun turn() {
        if(busy||(!ready&&!local)||!liveScreen||latest.optBoolean("finished"))return
        handler.removeCallbacks(next);busy=true;syncControls()
        status?.text=if(local)"Executing "+engineId.uppercase()+" agents…" else "Waiting for five independent model decisions…"
        if(vision){
            web?.evaluateJavascript("window.neuralis.capture()") { raw ->
                if(destroyed||!liveScreen)return@evaluateJavascript
                val images=try{ val obj=JSONTokener(raw ?: "{}").nextValue(); if(obj is JSONObject)obj.toString() else if(obj is String)JSONObject(obj).toString() else "{}" }catch(e:Exception){"{}"}
                executeTurn(images)
            }
        }else executeTurn("{}")
    }
    private fun executeTurn(images:String){
        val batch=local&&accelerated&&running
        executor.execute{
            try{
                val result=JSONObject((if(batch)py().callAttr("train_batch",32) else py().callAttr("step",images)).toString())
                runOnUiThread{
                    busy=false;if(destroyed||!liveScreen)return@runOnUiThread
                    latest=result;render()
                    if(!latest.optBoolean("finished")){
                        status?.text=if(running){if(local&&accelerated)"Fast training · graphics paused" else if(local)"Local learning running · tap Pause to stop" else "Next round in "+interval/1000+"s · tap Pause to stop"} else "Paused · round complete"
                        if(running)handler.postDelayed(next,interval)
                    }
                }
            }catch(e:Exception){runOnUiThread{busy=false;pause();status?.text="Engine error · paused";message("Round failed. No scripted fallback was used.")}}
        }
    }
    private fun saveBrains(){
        if(!local||busy||running)return
        busy=true;syncControls()
        executor.execute{
            try{val s=JSONObject(py().callAttr("checkpoint").toString());runOnUiThread{busy=false;latest=s;render();message("Brain checkpoint saved")}}
            catch(e:Exception){runOnUiThread{busy=false;syncControls();message("Checkpoint failed")}}
        }
    }
    private fun learningStats(){
        val o=latest.optJSONObject("origin")
        if(o!=null){
            val lines=mutableListOf("Engine: "+o.optString("engine"),"Episodes: "+o.optInt("completed_episodes"),"Plans: "+o.optInt("plans"),"Grounded associations: "+o.optInt("grounded"),"Interpretations: "+o.optInt("interpreted"),"Agreement: "+(if(o.isNull("agreement"))"insufficient evidence" else o.optString("agreement"))+" ("+o.optInt("agreement_pairs")+" pairs)", "Shelter openings: "+o.optInt("team_gates"))
            val brains=o.optJSONArray("brains")?:JSONArray()
            for(i in 0 until brains.length()){val b=brains.getJSONObject(i);lines.add("\nCITIZEN "+(i+1)+" · "+b.optString("goal")+"\nPlan: "+b.optJSONArray("plan")+"\nPrivate lexicon: "+b.optJSONObject("lexicon")+"\nGeneral patterns: "+b.optInt("patterns")+" · hypotheses: "+b.optInt("hypotheses")+"\nRemembered objects: "+b.optInt("memory"))}
            val sc=ScrollView(this);val t=text(lines.joinToString("\n"),13f,ink);t.setPadding(dp(18),dp(12),dp(18),dp(12));sc.addView(t)
            AlertDialog.Builder(this).setTitle("Research observer").setView(sc).setPositiveButton("Close",null).show();return
        }
        val l=latest.optJSONObject("learning")?:return
        val hist=l.optJSONArray("reward_history")?:JSONArray()
        val lines=mutableListOf("Parameters / brain: "+l.optInt("parameters"),"Completed episodes: "+l.optInt("completed_episodes"),"Policy updates: "+l.optInt("updates"),"Shelter openings: "+l.optInt("team_gates"),"Deaths: "+l.optInt("team_deaths"),"Checkpoint: "+l.optBoolean("checkpoint"),"Recent episode results:")
        for(i in 0 until hist.length()){val e=hist.getJSONObject(i);lines.add("Episode "+e.optInt("episode")+" · reward "+e.optDouble("mean_reward")+" · "+e.optInt("survivors")+" alive · gate "+e.optBoolean("gate"))}
        AlertDialog.Builder(this).setTitle("Learning statistics").setMessage(lines.joinToString("\n")).setPositiveButton("Close",null).show()
    }
    private fun challengeDialog(){
        if(!manual||busy||running)return
        val options=arrayOf("clear","storm","heat","cold","drought")
        AlertDialog.Builder(this).setTitle("Introduce virtual challenge").setItems(options){_,i->
            busy=true;syncControls()
            executor.execute{
                try{
                    val state=JSONObject(py().callAttr("challenge",options[i]).toString())
                    runOnUiThread{busy=false;latest=state;render()}
                }catch(e:Exception){runOnUiThread{busy=false;syncControls();message("Challenge was not applied")}}
            }
        }.show()
    }
    private fun export(){
        if(journal==null)return
        val intent=Intent(Intent.ACTION_CREATE_DOCUMENT).apply{addCategory(Intent.CATEGORY_OPENABLE);type="application/x-ndjson";putExtra(Intent.EXTRA_TITLE,"neuralis-"+latest.optLong("seed")+".jsonl")}
        startActivityForResult(intent,91)
    }
    @Deprecated("Legacy Activity result")
    override fun onActivityResult(requestCode:Int,resultCode:Int,data:Intent?){
        super.onActivityResult(requestCode,resultCode,data)
        if(requestCode!=91||resultCode!=RESULT_OK)return
        val uri=data?.data ?: return
        val path=journal ?: return
        executor.execute{
            try{
                contentResolver.openOutputStream(uri)?.use { out->File(path).inputStream().use{it.copyTo(out)} } ?: error("No stream")
                runOnUiThread{message("Journal exported")}
            }catch(e:Exception){runOnUiThread{message("Export failed")}}
        }
    }
    private fun returnSetup(){
        if(busy){message("Finish the active round first");return}
        pause()
        AlertDialog.Builder(this).setTitle("End this run?").setMessage("Journal is retained in private storage. Export it first if needed.")
            .setNegativeButton("Stay",null).setPositiveButton("End run"){_,_->
                liveScreen=false;ready=false
                web?.stopLoading();web?.destroy();web=null
                executor.execute{try{py().callAttr("close")}catch(_:Exception){}}
                journal=null;latest=JSONObject();showSetup()
            }.show()
    }
    @Deprecated("Legacy back handling")
    override fun onBackPressed(){if(liveScreen)returnSetup() else super.onBackPressed()}
    override fun onStop(){pause();super.onStop()}
    override fun onDestroy(){
        destroyed=true;running=false;handler.removeCallbacksAndMessages(null)
        web?.destroy();web=null
        keyFields.forEach{it.text.clear()}
        executor.execute{try{if(Python.isStarted())py().callAttr("close")}catch(_:Exception){}}
        executor.shutdown();super.onDestroy()
    }
}
