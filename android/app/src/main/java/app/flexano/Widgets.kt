package app.flexano

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.RemoteViews
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread

/** Merkt sich, welches Widget welchen Inhalt zeigt, und den letzten Stand (für ohne Verbindung). */
object WidgetStore {
    private fun sp(c: Context) = c.getSharedPreferences("widgets", Context.MODE_PRIVATE)
    fun key(c: Context, id: Int): String = sp(c).getString("k$id", "tag") ?: "tag"
    fun setKey(c: Context, id: Int, key: String) = sp(c).edit().putString("k$id", key).apply()
    fun data(c: Context, key: String): JSONObject? = sp(c).getString("d$key", null)?.let { try { JSONObject(it) } catch (_: Exception) { null } }
    fun setData(c: Context, key: String, j: JSONObject) = sp(c).edit().putString("d$key", j.toString()).apply()
    fun remove(c: Context, id: Int) = sp(c).edit().remove("k$id").apply()
    @Volatile var lastAll = 0L
}

private fun openApp(c: Context, path: String, req: Int): PendingIntent =
    PendingIntent.getActivity(c, req, Intent(c, MainActivity::class.java).putExtra("path", path)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

/** „Flexano-Info“: zeigt Mein Tag / Termine / Aufgaben / Nachrichten oder ein eigenes Widget vom PC. */
class InfoWidget : AppWidgetProvider() {
    companion object {
        const val REFRESH = "app.flexano.WIDGET_REFRESH"
        private val fmt get() = SimpleDateFormat("HH:mm", Locale.getDefault())

        fun ids(c: Context): IntArray = AppWidgetManager.getInstance(c).getAppWidgetIds(ComponentName(c, InfoWidget::class.java))

        /** Alle Info-Widgets neu laden (z. B. wenn sich am PC etwas geändert hat). Höchstens einmal pro Minute. */
        fun refreshAll(c: Context, force: Boolean = false) {
            val ids = ids(c)
            if (ids.isEmpty()) return
            if (!force && System.currentTimeMillis() - WidgetStore.lastAll < 60_000) return
            WidgetStore.lastAll = System.currentTimeMillis()
            thread { ids.forEach { fetch(c, it, false) } }
        }

        fun render(c: Context, id: Int, note: String? = null) {
            val key = WidgetStore.key(c, id)
            val d = WidgetStore.data(c, key)
            val v = RemoteViews(c.packageName, R.layout.widget_info)
            if (d == null) {
                v.setTextViewText(R.id.w_title, "Flexano")
                v.setTextViewText(R.id.w_body, if (Store.paired) "Lade …" else "Öffne die Flexano-App und koppele sie mit deinem PC.")
                v.setTextViewText(R.id.w_foot, note ?: "")
            } else {
                v.setTextViewText(R.id.w_title, "${d.optString("icon")} ${d.optString("title")}".trim())
                val lines = d.optJSONArray("lines")
                v.setTextViewText(R.id.w_body, (0 until (lines?.length() ?: 0)).joinToString("\n") { lines!!.optString(it) })
                val at = fmt.format(Date((d.optDouble("updated", 0.0) * 1000).toLong()))
                v.setTextViewText(R.id.w_foot, note ?: "Stand $at")
            }
            v.setOnClickPendingIntent(R.id.w_root, openApp(c, d?.optString("action")?.ifEmpty { null } ?: "/", 2000 + id))
            v.setOnClickPendingIntent(R.id.w_refresh, PendingIntent.getBroadcast(c, 3000 + id,
                Intent(c, InfoWidget::class.java).setAction(REFRESH).putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            AppWidgetManager.getInstance(c).updateAppWidget(id, v)
        }

        /** Inhalt vom PC holen (läuft im Hintergrund-Thread). */
        fun fetch(c: Context, id: Int, force: Boolean) {
            Store.init(c)
            val key = WidgetStore.key(c, id)
            try {
                val base = Net.resolve() ?: throw Exception("offline")
                Net.get(base, "/api/handy/widget/$key" + if (force) "?force=1" else "", 10).use { r ->
                    if (!r.isSuccessful) throw Exception("Fehler ${r.code}")
                    WidgetStore.setData(c, key, JSONObject(r.body?.string() ?: "{}"))
                }
                render(c, id)
            } catch (_: Exception) {
                val old = WidgetStore.data(c, key)
                render(c, id, if (old != null) "PC nicht erreichbar · Stand ${fmt.format(Date((old.optDouble("updated", 0.0) * 1000).toLong()))}" else "PC nicht erreichbar")
            }
        }
    }

    override fun onUpdate(c: Context, mgr: AppWidgetManager, ids: IntArray) {
        ids.forEach { render(c, it) }
        val p = goAsync()
        thread { try { ids.forEach { fetch(c, it, false) } } finally { p.finish() } }
    }

    override fun onReceive(c: Context, i: Intent) {
        super.onReceive(c, i)
        if (i.action == REFRESH) {
            val id = i.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, -1)
            if (id < 0) return
            render(c, id, "Aktualisiere …")
            val p = goAsync()
            thread { try { fetch(c, id, true) } finally { p.finish() } }
        }
    }

    override fun onDeleted(c: Context, ids: IntArray) = ids.forEach { WidgetStore.remove(c, it) }
}

/** „Flexano-Schnellstart“: Sprechen, Chat, Assistent, Übersicht. */
class QuickWidget : AppWidgetProvider() {
    override fun onUpdate(c: Context, mgr: AppWidgetManager, ids: IntArray) {
        for (id in ids) {
            val v = RemoteViews(c.packageName, R.layout.widget_quick)
            v.setOnClickPendingIntent(R.id.q_voice, openApp(c, "/?sprechen=1#voice", 4000 + id * 10))
            v.setOnClickPendingIntent(R.id.q_chat, openApp(c, "/#chat", 4001 + id * 10))
            v.setOnClickPendingIntent(R.id.q_assist, openApp(c, "/#assistent", 4002 + id * 10))
            v.setOnClickPendingIntent(R.id.q_home, openApp(c, "/#home", 4003 + id * 10))
            mgr.updateAppWidget(id, v)
        }
    }
}

/** Auswahl beim Hinzufügen eines „Flexano-Info“-Widgets (und später über „Widget anpassen“). */
class WidgetConfigActivity : Activity() {
    private var id = AppWidgetManager.INVALID_APPWIDGET_ID
    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Store.init(this)
        id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
        setResult(RESULT_CANCELED, Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id))
        if (id == AppWidgetManager.INVALID_APPWIDGET_ID) { finish(); return }
        val assets = WebViewAssetLoader.Builder().addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this)).build()
        web = WebView(this)
        web.setBackgroundColor(getColor(R.color.bg))
        web.settings.javaScriptEnabled = true
        web.settings.allowFileAccess = false
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? = assets.shouldInterceptRequest(req.url)
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest) = req.url.host != "appassets.androidplatform.net"
        }
        web.addJavascriptInterface(Bridge(), "App")
        setContentView(web)
        web.loadUrl(MainActivity.ASSETS + "widget.html")
    }

    private fun emit(ev: String, data: String) = runOnUiThread {
        web.evaluateJavascript("window.onApp && window.onApp(${JSONObject.quote(ev)}, $data)", null)
    }

    inner class Bridge {
        @JavascriptInterface fun load() {
            thread {
                try {
                    if (!Store.paired) throw Exception("Bitte zuerst die App öffnen und mit deinem PC koppeln.")
                    val base = Net.resolve() ?: throw Exception("PC gerade nicht erreichbar – die fertigen Widgets gehen trotzdem.")
                    Net.get(base, "/api/handy/widgets", 10).use { r -> emit("list", r.body?.string() ?: "{}") }
                } catch (e: Exception) {
                    emit("list", JSONObject().put("error", e.message).toString())
                }
            }
        }

        @JavascriptInterface fun current(): String = WidgetStore.key(this@WidgetConfigActivity, id)

        @JavascriptInterface fun pick(key: String) = runOnUiThread {
            if (!key.matches(Regex("[a-zA-Z0-9_]{1,40}"))) return@runOnUiThread
            WidgetStore.setKey(this@WidgetConfigActivity, id, key)
            InfoWidget.render(this@WidgetConfigActivity, id)
            thread { InfoWidget.fetch(this@WidgetConfigActivity, id, false) }
            setResult(RESULT_OK, Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id))
            finish()
        }

        @JavascriptInterface fun cancel() = runOnUiThread { finish() }
    }
}
