package app.flexano

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.widget.Toast
import org.json.JSONObject
import kotlin.concurrent.thread

/** Knöpfe in der Benachrichtigung: „Erlauben/Ablehnen“ oder eine Antwort-Option direkt an den PC schicken. */
class ActionReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        Store.init(c)
        val id = i.getStringExtra("id") ?: return
        val kind = i.getStringExtra("kind")
        val pending = goAsync()
        thread {
            val msg = try {
                val base = Net.resolve() ?: throw Exception("PC nicht erreichbar")
                val (path, body) = if (kind == "approval") "/api/approvals/$id" to JSONObject().put("ok", i.getBooleanExtra("ok", false))
                else "/api/questions/$id" to JSONObject().put("answer", i.getStringExtra("answer") ?: "")
                Net.postJson(base, path, body).use { r -> if (!r.isSuccessful) throw Exception("Fehler ${r.code}") }
                c.getSystemService(NotificationManager::class.java).cancel(EventService.notifId(id))
                c.getString(R.string.done)
            } catch (e: Exception) {
                c.getString(R.string.failed, e.message)
            }
            android.os.Handler(c.mainLooper).post { Toast.makeText(c, msg, Toast.LENGTH_SHORT).show() }
            pending.finish()
        }
    }
}

/** Nach dem Neustart des Handys (oder einem App-Update) die Verbindung für Benachrichtigungen wieder aufbauen. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        if (i.action != Intent.ACTION_BOOT_COMPLETED && i.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        Store.init(c)
        try { EventService.start(c) } catch (_: Exception) {}
    }
}
