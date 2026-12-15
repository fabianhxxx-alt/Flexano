package app.flexano

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.Uri
import android.net.http.SslCertificate
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.webkit.JavascriptInterface
import java.util.Locale
import android.webkit.CookieManager
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader
import java.io.ByteArrayInputStream
import java.io.File
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import kotlin.concurrent.thread

/** Das Flexano-Dashboard vom PC – komplett, im Flexano-Look, mit Mikrofon, Kamera, Dateien und Downloads. */
class MainActivity : ComponentActivity() {
    companion object {
        const val ASSETS = "https://appassets.androidplatform.net/assets/ui/"
        fun open(c: Context, path: String? = null) =
            c.startActivity(Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP).putExtra("path", path))
    }

    private lateinit var web: WebView
    private var base: String? = null
    @Volatile private var clearOnLoad = false
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private var pendingPerm: PermissionRequest? = null
    private var tts: TextToSpeech? = null
    @Volatile private var ttsReady = false

    /** Antworten aus dem Handy-Lautsprecher: Android-Sprachausgabe. Nur Sprechen und Stoppen – sonst nichts. */
    inner class TtsBridge {
        @JavascriptInterface
        fun speak(text: String, lang: String): Boolean {
            val t = tts ?: return false
            if (!ttsReady || text.isBlank()) return false
            try {
                val loc = Locale.forLanguageTag(lang.ifBlank { "de" })
                if (t.isLanguageAvailable(loc) >= TextToSpeech.LANG_AVAILABLE) t.language = loc
            } catch (_: Exception) {}
            loudSpeaker(true)
            val p = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 1f) }
            return t.speak(text.take(3900), TextToSpeech.QUEUE_FLUSH, p, "fp" + System.nanoTime()) == TextToSpeech.SUCCESS
        }

        @JavascriptInterface
        fun stop() { tts?.stop() }
    }

    /** Sobald das Mikrofon läuft, schaltet Android auf „Telefonat“ – dann käme die Stimme leise aus dem Hörer.
     *  Deshalb: Lautsprecher, außer es ist ein Kopfhörer oder Bluetooth-Gerät verbunden. */
    private fun loudSpeaker(on: Boolean) {
        val am = getSystemService(AudioManager::class.java) ?: return
        try {
            if (Build.VERSION.SDK_INT >= 31) {
                if (!on) { am.clearCommunicationDevice(); return }
                val devs = am.availableCommunicationDevices
                val headset = devs.firstOrNull { it.type in setOf(AudioDeviceInfo.TYPE_BLUETOOTH_SCO, AudioDeviceInfo.TYPE_BLE_HEADSET,
                    AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES, AudioDeviceInfo.TYPE_USB_HEADSET) }
                (headset ?: devs.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER })?.let { am.setCommunicationDevice(it) }
            } else {
                @Suppress("DEPRECATION")
                am.isSpeakerphoneOn = on && !am.isWiredHeadsetOn && !am.isBluetoothScoOn
            }
        } catch (_: Exception) {}
    }

    override fun onStop() {
        loudSpeaker(false)
        super.onStop()
    }

    private fun ttsDone() = runOnUiThread { if (::web.isInitialized) web.evaluateJavascript("window.__fpTtsDone && window.__fpTtsDone()", null) }

    private fun initTts() {
        tts = TextToSpeech(this) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            tts?.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String?) {}
                override fun onDone(id: String?) = ttsDone()
                @Deprecated("alt") override fun onError(id: String?) = ttsDone()
                override fun onError(id: String?, errorCode: Int) = ttsDone()
                override fun onStop(id: String?, interrupted: Boolean) = ttsDone()
            })
        }
    }

    override fun onDestroy() {
        tts?.shutdown()
        super.onDestroy()
    }
    private val assets by lazy { WebViewAssetLoader.Builder().addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this)).build() }

    private val pickFiles = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
        fileCb?.onReceiveValue(uris.toTypedArray()); fileCb = null
    }
    private val askPerms = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        val r = pendingPerm ?: return@registerForActivityResult
        pendingPerm = null
        val ok = r.resources.filter {
            (it == PermissionRequest.RESOURCE_AUDIO_CAPTURE && res[Manifest.permission.RECORD_AUDIO] != false && granted(Manifest.permission.RECORD_AUDIO)) ||
                (it == PermissionRequest.RESOURCE_VIDEO_CAPTURE && granted(Manifest.permission.CAMERA))
        }
        if (ok.isEmpty()) r.deny() else { r.grant(ok.toTypedArray()); if (PermissionRequest.RESOURCE_AUDIO_CAPTURE in ok) loudSpeaker(true) }
    }
    private val askNotif = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    private fun granted(p: String) = ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Store.init(this)
        if (!Store.paired) {
            startActivity(LocalActivity.intent(this, "koppeln"))
            finish()
            return
        }
        setupWindow()
        if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) askNotif.launch(Manifest.permission.POST_NOTIFICATIONS)
        EventService.start(this)
        web.loadUrl(ASSETS + "laden.html")
        connect(intent.getStringExtra("path"))
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val list = web.copyBackForwardList()
                val prev = if (list.currentIndex > 0) list.getItemAtIndex(list.currentIndex - 1)?.url else null
                if (web.canGoBack() && prev != null && !prev.startsWith(ASSETS)) web.goBack() else moveTaskToBack(true)
            }
        })
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWindow() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val root = FrameLayout(this)
        web = WebView(this)
        root.addView(web, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            WindowInsetsCompat.CONSUMED
        }
        val dark = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, root).apply { isAppearanceLightStatusBars = !dark; isAppearanceLightNavigationBars = !dark }
        web.setBackgroundColor(getColor(R.color.bg))
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            userAgentString = "$userAgentString ${Net.UA}"
        }
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? = assets.shouldInterceptRequest(req.url)

            override fun onReceivedError(view: WebView, req: WebResourceRequest, err: android.webkit.WebResourceError) {
                // Dashboard nicht erreichbar (PC aus, Tunnel neu …) → klare Seite mit „Nochmal versuchen“ statt Browser-Fehler
                if (req.isForMainFrame && req.url.host != "appassets.androidplatform.net") view.loadUrl(ASSETS + "offline.html")
            }

            override fun onPageFinished(view: WebView, url: String) {
                // Sobald das Dashboard da ist: die Ladeseite aus dem Verlauf werfen (sonst landet „Zurück“ dort und hängt)
                if (clearOnLoad && base != null && url.startsWith(base!!)) { clearOnLoad = false; view.clearHistory() }
            }

            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url
                if (u.scheme == "flexano-app") { appLink(u); return true }
                val b = base?.let { Uri.parse(it) }
                if (u.host == "appassets.androidplatform.net" || (b != null && u.host == b.host && u.port == b.port)) return false
                try { startActivity(Intent(Intent.ACTION_VIEW, u)) } catch (_: Exception) {}
                return true
            }

            @SuppressLint("WebViewClientOnReceivedSslError")
            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                // Nur das eigene WLAN-Zertifikat von Flexano (Fingerabdruck aus dem QR-Code) – alles andere wird abgelehnt
                val x = x509(error.certificate)
                val own = (Store.lan.isNotEmpty() && error.url.startsWith(Store.lan)) || (Store.vpn.isNotEmpty() && error.url.startsWith(Store.vpn))
                if (x != null && Store.fp.isNotEmpty() && own && Net.sha256(x.encoded) == Store.fp) handler.proceed()
                else handler.cancel()
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    val need = mutableListOf<String>()
                    if (PermissionRequest.RESOURCE_AUDIO_CAPTURE in request.resources) need += Manifest.permission.RECORD_AUDIO
                    if (PermissionRequest.RESOURCE_VIDEO_CAPTURE in request.resources) need += Manifest.permission.CAMERA
                    if (need.isEmpty()) { request.deny(); return@runOnUiThread }
                    pendingPerm = request
                    askPerms.launch(need.toTypedArray())
                }
            }

            override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                fileCb?.onReceiveValue(null)
                fileCb = cb
                val type = params.acceptTypes.firstOrNull { it.contains("/") } ?: "*/*"
                return try { pickFiles.launch(type); true } catch (_: Exception) { fileCb = null; false }
            }
        }
        web.setDownloadListener { url, _, disposition, mime, _ -> download(url, disposition, mime) }
        web.addJavascriptInterface(TtsBridge(), "FlexanoTTS")
        initTts()
    }

    private fun x509(c: SslCertificate): X509Certificate? = try {
        if (Build.VERSION.SDK_INT >= 29) c.x509Certificate
        else SslCertificate.saveState(c).getByteArray("x509-certificate")?.let {
            CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(it)) as X509Certificate
        }
    } catch (_: Exception) { null }

    private fun appLink(u: Uri) {
        when (u.host) {
            "einstellungen" -> startActivity(LocalActivity.intent(this, "einstellungen"))
            "update" -> startActivity(LocalActivity.intent(this, "einstellungen").putExtra("auto", "1"))
            "koppeln" -> startActivity(LocalActivity.intent(this, "koppeln"))
            "neu-verbinden" -> { web.loadUrl(ASSETS + "laden.html"); connect(null) }
        }
    }

    private fun connect(path: String?) {
        thread {
            val r = try { Net.resolve() } catch (_: Net.LoggedOut) { "LOGOUT" }
            runOnUiThread {
                when (r) {
                    null -> web.loadUrl(ASSETS + "offline.html")
                    "LOGOUT" -> { Store.token = ""; startActivity(LocalActivity.intent(this, "koppeln").putExtra("grund", "abgemeldet")); finish() }
                    else -> {
                        base = r
                        val cm = CookieManager.getInstance()
                        cm.setAcceptCookie(true)
                        cm.setCookie(r, "flexano_auth=${Store.token}; Path=/; Secure; HttpOnly")
                        cm.flush()
                        clearOnLoad = true
                        web.loadUrl(r + (path ?: "/"))
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val p = intent.getStringExtra("path")
        if (p != null) base?.let { web.loadUrl(it + p) } ?: connect(p)
    }

    override fun onResume() {
        super.onResume()
        if (::web.isInitialized && base != null) web.evaluateJavascript("window.dispatchEvent(new Event('focus'))", null)
    }

    /** Downloads aus Flexano (Bilder, Musik, Projekte …) über die geprüfte Verbindung holen und öffnen/teilen. */
    private fun download(url: String, disposition: String?, mime: String?) {
        val b = base ?: return
        if (!url.startsWith(b)) { try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } catch (_: Exception) {}; return }
        val name = URLUtil.guessFileName(url, disposition, mime)
        Toast.makeText(this, "⬇ $name", Toast.LENGTH_SHORT).show()
        thread {
            try {
                val dir = File(cacheDir, "downloads").apply { mkdirs() }
                val f = File(dir, name)
                Net.client(b, read = 300).newCall(Net.req(b, url.removePrefix(b)).build()).execute().use { r ->
                    if (!r.isSuccessful) throw Exception("Fehler ${r.code}")
                    f.outputStream().use { out -> r.body!!.byteStream().copyTo(out) }
                }
                val uri = FileProvider.getUriForFile(this, "$packageName.files", f)
                val send = Intent(Intent.ACTION_SEND).setType(mime ?: "*/*").putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                runOnUiThread { startActivity(Intent.createChooser(send, name)) }
            } catch (e: Exception) {
                runOnUiThread { Toast.makeText(this, getString(R.string.failed, e.message), Toast.LENGTH_LONG).show() }
            }
        }
    }
}
