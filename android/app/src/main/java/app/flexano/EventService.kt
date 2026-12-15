package app.flexano

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** Hält eine Verbindung zum PC und zeigt Rückfragen, Freigaben (mit Erlauben/Ablehnen) und Meldungen als Benachrichtigung. */
class EventService : Service() {
    companion object {
        private const val ONGOING = 1
        @Volatile private var running = false
        fun start(c: Context) {
            if (Store.push && Store.paired) ContextCompat.startForegroundService(c, Intent(c, EventService::class.java))
        }
        fun stop(c: Context) = c.stopService(Intent(c, EventService::class.java))
        fun notifId(id: String) = 1000 + (id.hashCode() and 0x7ffffff)
    }

    @Volatile private var stopped = false
    private val shown = HashSet<String>()
    private var call: okhttp3.Call? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        Store.init(this)
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_REMOTE_MESSAGING else 0
        ServiceCompat.startForeground(this, ONGOING, ongoing(getString(R.string.connecting)), type)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!running) { running = true; thread(name = "flexano-events") { loop() } }
        return START_STICKY
    }

    override fun onDestroy() {
        stopped = true; running = false
        call?.cancel()
        super.onDestroy()
    }

    private fun nm() = getSystemService(NotificationManager::class.java)

    private fun openApp(path: String? = null, req: Int = 0): PendingIntent =
        PendingIntent.getActivity(this, req, Intent(this, MainActivity::class.java).putExtra("path", path)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    private fun ongoing(text: String): Notification = NotificationCompat.Builder(this, App.CH_CONN)
        .setSmallIcon(R.drawable.ic_notif).setContentTitle("Flexano").setContentText(text).setOngoing(true).setSilent(true)
        .setContentIntent(openApp()).setPriority(NotificationCompat.PRIORITY_MIN).build()

    private fun status(text: String) = nm().notify(ONGOING, ongoing(text))

    private fun loop() {
        var wait = 5L
        while (!stopped && Store.push) {
            val base = try { Net.resolve() } catch (_: Net.LoggedOut) { status(getString(R.string.logged_out)); stopSelf(); return }
            if (base == null) {
                status(getString(R.string.unreachable))
                sleep(wait); wait = minOf(wait * 2, 300); continue
            }
            wait = 5
            status(getString(R.string.connected, Store.name))
            catchUp(base)
            maybeCheckUpdate()
            try {
                val c = Net.client(base, read = 75).newBuilder().readTimeout(75, TimeUnit.SECONDS).build()
                call = c.newCall(Net.req(base, "/api/events").header("Accept", "text/event-stream").build())
                call!!.execute().use { r ->
                    if (r.code == 401) { status(getString(R.string.logged_out)); stopSelf(); return }
                    val src = r.body!!.source()
                    var lastPoll = System.currentTimeMillis()
                    var lastWidgets = 0L
                    while (!stopped) {
                        val line = src.readUtf8Line() ?: break
                        if (line.startsWith("data: ")) try { handle(base, JSONObject(line.substring(6))) } catch (_: Exception) {}
                        if (System.currentTimeMillis() - lastPoll > 60_000) { lastPoll = System.currentTimeMillis(); catchUp(base) }
                        if (System.currentTimeMillis() - lastWidgets > 300_000) { lastWidgets = System.currentTimeMillis(); InfoWidget.refreshAll(this, true) }
                    }
                }
            } catch (_: Exception) {
            }
            if (!stopped) sleep(3)
        }
        stopSelf()
    }

    private fun sleep(s: Long) = try { Thread.sleep(s * 1000) } catch (_: InterruptedException) {}

    /** Offene Freigaben/Rückfragen abholen (z. B. nach einem Verbindungsabbruch oder aus Chats, die nicht live gemeldet werden). */
    private fun catchUp(base: String) {
        try {
            Net.get(base, "/api/approvals").use { r -> if (r.isSuccessful) JSONArray(r.body!!.string()).let { a -> for (i in 0 until a.length()) approval(a.getJSONObject(i)) } }
            Net.get(base, "/api/questions").use { r -> if (r.isSuccessful) JSONArray(r.body!!.string()).let { a -> for (i in 0 until a.length()) question(a.getJSONObject(i)) } }
        } catch (_: Exception) {}
    }

    private fun handle(base: String, ev: JSONObject) {
        when (ev.optString("type")) {
            "approval" -> approval(ev)
            "question" -> question(ev)
            "question_done", "approval_done" -> nm().cancel(notifId(ev.optString("id")))
            "job_done" -> if (!App.foreground) info(ev.optString("name", "Flexano"), ev.optString("text"))
            "calendar_changed", "assistent_changed", "widgets_changed", "job_done", "todos_changed" -> InfoWidget.refreshAll(this)
            "app_update" -> ev.optString("version").let { if (Updater.newer(it, BuildConfig.VERSION_NAME)) updateNotice(it) }
        }
    }

    private fun approval(a: JSONObject) {
        val id = a.optString("id"); if (id.isEmpty() || !shown.add("a$id") || App.foreground) return
        val text = a.optString("reason").ifEmpty { a.optString("tool") }
        fun act(ok: Boolean) = PendingIntent.getBroadcast(this, notifId(id) + if (ok) 1 else 2,
            Intent(this, ActionReceiver::class.java).putExtra("kind", "approval").putExtra("id", id).putExtra("ok", ok),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        nm().notify(notifId(id), NotificationCompat.Builder(this, App.CH_ASK).setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(getString(R.string.approval_title)).setContentText("${a.optString("tool")}: ${text.take(120)}")
            .setStyle(NotificationCompat.BigTextStyle().bigText(text.take(1500))).setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE).setAutoCancel(true).setContentIntent(openApp("/#chat", notifId(id)))
            .addAction(0, getString(R.string.allow), act(true)).addAction(0, getString(R.string.deny), act(false)).build())
    }

    private fun question(q: JSONObject) {
        val id = q.optString("id"); if (id.isEmpty() || !shown.add("q$id") || App.foreground) return
        val b = NotificationCompat.Builder(this, App.CH_ASK).setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(getString(R.string.question_title)).setContentText(q.optString("question").take(140))
            .setStyle(NotificationCompat.BigTextStyle().bigText(q.optString("question").take(1500))).setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true).setContentIntent(openApp("/#chat", notifId(id)))
        val opts = q.optJSONArray("options")
        val secret = q.opt("secret").let { it != null && it != JSONObject.NULL && it.toString() != "null" }
        if (!secret && opts != null && opts.length() in 1..3 && !q.optBoolean("multi")) {
            for (i in 0 until opts.length()) {
                val o = opts.getString(i)
                b.addAction(0, o, PendingIntent.getBroadcast(this, notifId(id) + 10 + i,
                    Intent(this, ActionReceiver::class.java).putExtra("kind", "question").putExtra("id", id).putExtra("answer", o),
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
            }
        }
        nm().notify(notifId(id), b.build())
    }

    private fun info(title: String, text: String) {
        nm().notify(notifId("i$title${System.currentTimeMillis()}"), NotificationCompat.Builder(this, App.CH_INFO).setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(title.take(80)).setContentText(text.take(140)).setStyle(NotificationCompat.BigTextStyle().bigText(text.take(2000)))
            .setAutoCancel(true).setContentIntent(openApp()).build())
    }

    private fun maybeCheckUpdate() {
        if (System.currentTimeMillis() - Store.lastUpdateCheck < 24 * 3600_000L) return
        try { Updater.check()?.let { updateNotice(it.version) } } catch (_: Exception) {}
    }

    /** „Update bereit“ – ein Tipp öffnet das Update-Menü und installiert sofort. */
    private fun updateNotice(version: String) {
        val pi = PendingIntent.getActivity(this, 7, LocalActivity.intent(this, "einstellungen").putExtra("auto", "1")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        nm().notify(7, NotificationCompat.Builder(this, App.CH_UPDATE).setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(getString(R.string.update_title, version)).setContentText(getString(R.string.update_text))
            .setAutoCancel(true).setContentIntent(pi).build())
    }
}
