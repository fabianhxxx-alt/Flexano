package app.flexano

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import java.io.File

/** Ziel im Teilen-Menü: nimmt Text/Dateien entgegen (Dateien werden sofort in die App kopiert – die Leseerlaubnis der
 *  anderen App gilt nur kurz) und öffnet die „An Flexano“-Auswahl. */
class ShareActivity : Activity() {
    data class Payload(val text: String, val subject: String, val files: List<File>, val mimes: List<String>)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Store.init(this)
        val i = intent
        val text = i.getStringExtra(Intent.EXTRA_TEXT) ?: ""
        val subject = i.getStringExtra(Intent.EXTRA_SUBJECT) ?: ""
        val uris = mutableListOf<Uri>()
        if (i.action == Intent.ACTION_SEND) uri(i)?.let { uris += it }
        if (i.action == Intent.ACTION_SEND_MULTIPLE) uris += uris(i)
        val dir = File(cacheDir, "share").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
        val files = mutableListOf<File>(); val mimes = mutableListOf<String>()
        for (u in uris.take(10)) {
            try {
                val f = File(dir, name(u).replace(Regex("[\\\\/:*?\"<>|]"), "_").take(120))
                contentResolver.openInputStream(u)?.use { inp -> f.outputStream().use { out -> inp.copyTo(out) } }
                if (f.length() in 1..60_000_000) { files += f; mimes += (contentResolver.getType(u) ?: "application/octet-stream") } else f.delete()
            } catch (_: Exception) {}
        }
        LocalActivity.share = Payload(text, subject, files, mimes)
        startActivity(LocalActivity.intent(this, if (Store.paired) "teilen" else "koppeln"))
        finish()
    }

    @Suppress("DEPRECATION")
    private fun uri(i: Intent): Uri? = if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java) else i.getParcelableExtra(Intent.EXTRA_STREAM)

    @Suppress("DEPRECATION")
    private fun uris(i: Intent): List<Uri> = (if (Build.VERSION.SDK_INT >= 33) i.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java)
    else i.getParcelableArrayListExtra(Intent.EXTRA_STREAM)) ?: emptyList()

    private fun name(u: Uri): String = try {
        contentResolver.query(u, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
    } catch (_: Exception) { null } ?: (u.lastPathSegment ?: "datei")
}
