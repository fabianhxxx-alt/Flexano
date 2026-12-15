package app.flexano

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/** App-Updates: Der PC schaut in den GitHub-Releases nach „Flexano-Android-x.y.z.apk“ und reicht die Datei durch.
 *  Android installiert ein Update nur, wenn es mit demselben Schlüssel signiert ist – fremde Dateien gehen also nicht. */
object Updater {
    data class Info(val version: String, val size: Long, val sha256: String, val notes: String)

    private fun parts(v: String) = Regex("\\d+").findAll(v).map { it.value.toInt() }.toList().let { it + List(4 - minOf(4, it.size)) { 0 } }

    fun newer(a: String, b: String): Boolean {
        val x = parts(a); val y = parts(b)
        for (i in 0 until 4) if (x[i] != y[i]) return x[i] > y[i]
        return false
    }

    /** null = aktuell; wirft eine Ausnahme, wenn der PC nicht erreichbar ist. */
    fun check(): Info? {
        val base = Net.resolve() ?: throw Exception("PC nicht erreichbar")
        Net.get(base, "/api/handy/app-update", 15).use { r ->
            if (!r.isSuccessful) throw Exception("Fehler ${r.code}")
            val j = JSONObject(r.body?.string() ?: "{}")
            Store.lastUpdateCheck = System.currentTimeMillis()
            val v = j.optString("version")
            if (v.isEmpty() || !newer(v, BuildConfig.VERSION_NAME)) return null
            return Info(v, j.optLong("size"), j.optString("sha256"), j.optString("notes"))
        }
    }

    fun download(ctx: Context, progress: (Int) -> Unit): File {
        val base = Net.resolve() ?: throw Exception("PC nicht erreichbar")
        val dir = File(ctx.cacheDir, "updates").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
        val f = File(dir, "Flexano-Update.apk")
        Net.client(base, read = 300).newCall(Net.req(base, "/api/handy/app-update/apk").build()).execute().use { r ->
            if (!r.isSuccessful) throw Exception("Fehler ${r.code}")
            val want = (r.header("X-Apk-Sha256") ?: "").lowercase()
            val total = r.body!!.contentLength()
            val md = MessageDigest.getInstance("SHA-256")
            var done = 0L; var last = -1
            r.body!!.byteStream().use { inp ->
                f.outputStream().use { out ->
                    val buf = ByteArray(65536)
                    while (true) {
                        val n = inp.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n); md.update(buf, 0, n); done += n
                        if (total > 0) { val p = (done * 100 / total).toInt(); if (p != last) { last = p; progress(p) } }
                    }
                }
            }
            val got = md.digest().joinToString("") { "%02x".format(it) }
            if (want.isNotEmpty() && got != want) { f.delete(); throw Exception("Prüfsumme stimmt nicht – Update verworfen") }
        }
        return f
    }

    /** true = Installation gestartet; false = erst „Apps aus dieser Quelle erlauben“ nötig (Einstellungen geöffnet). */
    fun install(ctx: Context, f: File): Boolean {
        if (!ctx.packageManager.canRequestPackageInstalls()) {
            ctx.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${ctx.packageName}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return false
        }
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", f)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
        return true
    }
}
