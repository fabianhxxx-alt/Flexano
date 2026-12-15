package app.flexano

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.asRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/** Eigene Seiten der App (Koppeln, Einstellungen & Updates, Teilen, …) – im Flexano-Look, aus den App-Dateien.
 *  Nur diese lokalen Seiten bekommen die „App“-Schnittstelle; das Dashboard vom PC läuft getrennt in MainActivity. */
class LocalActivity : ComponentActivity() {
    companion object {
        @Volatile var share: ShareActivity.Payload? = null
        fun intent(c: Context, page: String) = Intent(c, LocalActivity::class.java).putExtra("page", page)
    }

    private lateinit var web: WebView
    private var update: File? = null
    private val assets by lazy { WebViewAssetLoader.Builder().addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this)).build() }

    private val scan = registerForActivityResult(ScanContract()) { r -> r.contents?.let { pair(it) } }
    private val askCam = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok -> if (ok) startScan() else emit("pairError", JSONObject().put("msg", "Ohne Kamera-Erlaubnis kann ich den QR-Code nicht lesen. Du kannst den Link auch einfügen.")) }
    private val askNotif = registerForActivityResult(ActivityResultContracts.RequestPermission()) { emit("state", state()) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Store.init(this)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val root = FrameLayout(this)
        web = WebView(this)
        root.addView(web, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom); WindowInsetsCompat.CONSUMED
        }
        val dark = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, root).apply { isAppearanceLightStatusBars = !dark; isAppearanceLightNavigationBars = !dark }
        web.setBackgroundColor(getColor(R.color.bg))
        web.settings.javaScriptEnabled = true
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? = assets.shouldInterceptRequest(req.url)
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                if (req.url.host == "appassets.androidplatform.net") return false
                if (req.url.scheme == "https") try { startActivity(Intent(Intent.ACTION_VIEW, req.url)) } catch (_: Exception) {}
                return true
            }
        }
        web.addJavascriptInterface(Bridge(), "App")
        val page = intent.getStringExtra("page")?.takeIf { it.matches(Regex("[a-z]+")) } ?: "koppeln"
        val q = listOfNotNull(intent.getStringExtra("grund")?.let { "grund=$it" }, intent.getStringExtra("auto")?.let { "auto=1" })
        web.loadUrl(MainActivity.ASSETS + "$page.html" + (if (q.isEmpty()) "" else "?" + q.joinToString("&")))
    }

    override fun onResume() {
        super.onResume()
        if (::web.isInitialized) emit("state", state())
    }

    private fun emit(ev: String, data: Any) = runOnUiThread {
        web.evaluateJavascript("window.onApp && window.onApp(${JSONObject.quote(ev)}, $data)", null)
    }

    private fun granted(p: String) = ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED

    private fun startScan() = scan.launch(ScanOptions().setPrompt(getString(R.string.scan_prompt)).setBeepEnabled(false)
        .setOrientationLocked(false).setDesiredBarcodeFormats(ScanOptions.QR_CODE))

    private fun pair(raw: String) {
        emit("busy", JSONObject().put("msg", "Verbinde mit deinem PC …"))
        thread {
            val err = Net.pair(raw)
            if (err != null) emit("pairError", JSONObject().put("msg", err))
            else {
                EventService.start(this)
                emit("paired", JSONObject().put("name", Store.name))
                runOnUiThread {
                    val s = share
                    if (s != null) web.loadUrl(MainActivity.ASSETS + "teilen.html")
                    else { MainActivity.open(this, null); finish() }
                }
            }
        }
    }

    private fun state(): JSONObject {
        val pm = getSystemService(PowerManager::class.java)
        return JSONObject().put("paired", Store.paired).put("name", Store.name).put("lan", Store.lan).put("tunnel", Store.tunnel).put("vpn", Store.vpn)
            .put("push", Store.push).put("version", BuildConfig.VERSION_NAME).put("pcVersion", Store.pcVersion)
            .put("notif", NotificationManagerCompat.from(this).areNotificationsEnabled())
            .put("battery", pm.isIgnoringBatteryOptimizations(packageName))
            .put("lastCheck", Store.lastUpdateCheck).put("device", "${Build.MANUFACTURER} ${Build.MODEL}")
    }

    /** WhatsApp & Co.: „[20.11.26, 10:51] Lisa: Hallo“ → Absender „Lisa“. */
    private fun senderOf(text: String): String =
        Regex("^\\[?[\\d./, :-]+\\]?\\s*-?\\s*([^:\\n]{1,40}):\\s").find(text.trim())?.groupValues?.get(1)?.trim() ?: ""

    inner class Bridge {
        @JavascriptInterface fun state(): String = this@LocalActivity.state().toString()

        @JavascriptInterface fun scan() = runOnUiThread { if (granted(Manifest.permission.CAMERA)) startScan() else askCam.launch(Manifest.permission.CAMERA) }

        @JavascriptInterface fun pairText(t: String) = pair(t)

        @JavascriptInterface fun openDashboard() = runOnUiThread { MainActivity.open(this@LocalActivity, null); finish() }

        @JavascriptInterface fun close() = runOnUiThread { finish() }

        @JavascriptInterface fun setPush(on: Boolean) = runOnUiThread {
            Store.push = on
            if (on) {
                if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) askNotif.launch(Manifest.permission.POST_NOTIFICATIONS)
                EventService.start(this@LocalActivity)
            } else EventService.stop(this@LocalActivity)
            emit("state", this@LocalActivity.state())
        }

        @JavascriptInterface fun notifSettings() = runOnUiThread {
            startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }

        @SuppressLint("BatteryLife")
        @JavascriptInterface fun battery() = runOnUiThread {
            try { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))) }
            catch (_: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }

        @JavascriptInterface fun checkUpdate() {
            thread {
            try {
                val u = Updater.check()
                emit("update", if (u == null) JSONObject().put("current", true).put("version", BuildConfig.VERSION_NAME)
                else JSONObject().put("version", u.version).put("size", u.size).put("notes", u.notes))
            } catch (e: Exception) { emit("updateError", JSONObject().put("msg", e.message ?: "Fehler")) }
        }
        }

        @JavascriptInterface fun installUpdate() {
            thread {
            try {
                val f = update ?: Updater.download(this@LocalActivity) { p -> emit("updateProgress", JSONObject().put("p", p)) }
                update = f
                val started = Updater.install(this@LocalActivity, f)
                emit("updateReady", JSONObject().put("started", started))
            } catch (e: Exception) { emit("updateError", JSONObject().put("msg", e.message ?: "Fehler")) }
        }
        }

        @JavascriptInterface fun unpair() = runOnUiThread {
            EventService.stop(this@LocalActivity)
            Store.clear()
            android.webkit.CookieManager.getInstance().removeAllCookies(null)
            web.loadUrl(MainActivity.ASSETS + "koppeln.html")
        }

        @JavascriptInterface fun openUrl(u: String) = runOnUiThread {
            if (u.startsWith("https://")) try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u))) } catch (_: Exception) {}
        }

        @JavascriptInterface fun shareInfo(): String {
            val s = share ?: return "{}"
            return JSONObject().put("text", s.text.take(4000)).put("subject", s.subject).put("sender", senderOf(s.text))
                .put("files", JSONArray(s.files.map { it.name })).toString()
        }

        /** mode = "antwort" (Assistent: Antwort vorschlagen) oder "chat" (an den Flexano-Chat, auch Dateien). */
        @JavascriptInterface fun sendShare(mode: String, sender: String, note: String) {
            thread {
            val s = share ?: return@thread
            try {
                val base = Net.resolve() ?: throw Exception("PC nicht erreichbar – ist er an?")
                if (mode == "antwort") {
                    val body = JSONObject().put("text", (if (s.subject.isNotEmpty()) "Betreff: ${s.subject}\n" else "") + s.text).put("sender", sender).put("hint", note)
                    Net.postJson(base, "/api/assistent/nachricht", body).use { r -> if (!r.isSuccessful) throw Exception("Fehler ${r.code}") }
                    share = null
                    runOnUiThread { MainActivity.open(this@LocalActivity, "/#assistent"); finish() }
                } else {
                    val mb = MultipartBody.Builder().setType(MultipartBody.FORM)
                        .addFormDataPart("title", s.subject).addFormDataPart("text", listOf(note, s.text).filter { it.isNotBlank() }.joinToString("\n\n"))
                        .addFormDataPart("url", "")
                    s.files.forEachIndexed { i, f -> mb.addFormDataPart("files", f.name, f.asRequestBody(s.mimes.getOrElse(i) { "application/octet-stream" }.toMediaType())) }
                    val loc = Net.client(base, read = 300, redirects = false).newCall(Net.req(base, "/api/share").post(mb.build()).build()).execute().use { r ->
                        if (r.code !in 200..399) throw Exception("Fehler ${r.code}")
                        r.header("Location") ?: "/#chat"
                    }
                    share = null
                    runOnUiThread { MainActivity.open(this@LocalActivity, loc); finish() }
                }
            } catch (e: Exception) { emit("shareError", JSONObject().put("msg", e.message ?: "Fehler")) }
        }
        }
    }
}
