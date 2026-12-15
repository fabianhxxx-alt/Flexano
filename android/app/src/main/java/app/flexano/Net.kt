package app.flexano

import android.net.Uri
import android.os.Build
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/** Verbindung zum PC. Im WLAN: https mit dem eigenen Zertifikat von Flexano – die App vertraut GENAU diesem Zertifikat
 *  (Fingerabdruck aus dem QR-Code). Unterwegs: der Tunnel mit normalem, öffentlich geprüftem Zertifikat. */
object Net {
    val JSON = "application/json; charset=utf-8".toMediaType()
    val UA = "FlexanoApp/${BuildConfig.VERSION_NAME} (Android ${Build.VERSION.RELEASE})"

    fun sha256(b: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    /** Absichtlich eigener Prüfer: akzeptiert NUR das eine Zertifikat mit dem Fingerabdruck aus dem QR-Code (Pinning). */
    @android.annotation.SuppressLint("CustomX509TrustManager")
    class PinTrust(private val pin: String) : X509TrustManager {
        override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String?) {
            if (chain.isEmpty() || pin.isEmpty() || sha256(chain[0].encoded) != pin) throw CertificateException("Zertifikat passt nicht zu deinem Flexano")
        }
        override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String?) = throw CertificateException()
        override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
    }

    private val plain = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).readTimeout(40, TimeUnit.SECONDS).build()

    /** Client für eine Adresse: im WLAN mit festem Zertifikat (Pinning), sonst normal. */
    fun client(base: String, pin: String = if (base == Store.lan || base == Store.vpn) Store.fp else "", connect: Long = 8, read: Long = 40, redirects: Boolean = true): OkHttpClient {
        var b = plain.newBuilder().connectTimeout(connect, TimeUnit.SECONDS).readTimeout(read, TimeUnit.SECONDS).followRedirects(redirects)
        if (pin.isNotEmpty()) {
            val tm = PinTrust(pin)
            val ctx = SSLContext.getInstance("TLS").apply { init(null, arrayOf(tm), SecureRandom()) }
            b = b.sslSocketFactory(ctx.socketFactory, tm).hostnameVerifier { _, _ -> true } // das Zertifikat selbst ist geprüft
        }
        return b.build()
    }

    fun isPrivate(url: String): Boolean {
        val h = Uri.parse(url).host ?: return false
        return h.startsWith("192.168.") || h.startsWith("10.") || Regex("^172\\.(1[6-9]|2\\d|3[01])\\.").containsMatchIn(h) || h.endsWith(".local")
    }

    fun req(base: String, path: String): Request.Builder =
        Request.Builder().url(base + path).header("User-Agent", UA).header("x-flexano-token", Store.token)

    fun get(base: String, path: String, timeout: Long = 15): Response = client(base, connect = timeout).newCall(req(base, path).build()).execute()

    fun postJson(base: String, path: String, body: JSONObject, timeout: Long = 15): Response =
        client(base, connect = timeout, read = 240).newCall(req(base, path).post(body.toString().toRequestBody(JSON)).build()).execute()

    class LoggedOut : Exception("abgemeldet")

    /** Welche Adresse geht gerade? Erst WLAN (schnell), dann Tunnel. Übernimmt neue Adressen, die der PC meldet. */
    fun resolve(): String? {
        // Reihenfolge: zuletzt erfolgreich → WLAN → privates Netz (Ende-zu-Ende) → Tunnel
        val tries = listOf(Store.lastBase, Store.lan, Store.vpn, Store.tunnel).filter { it.isNotEmpty() }.distinct()
        for (base in tries) {
            try {
                get(base, "/api/handy/hallo", if (base == Store.lan || base == Store.vpn) 3 else 8).use { r ->
                    if (r.code == 401) throw LoggedOut()
                    if (r.isSuccessful) {
                        learn(JSONObject(r.body?.string() ?: "{}"))
                        Store.lastBase = base
                        return base
                    }
                }
            } catch (e: LoggedOut) {
                throw e
            } catch (_: Exception) {
            }
        }
        return null
    }

    /** Vom PC gemeldete Adressen übernehmen (der Kanal ist geprüft: festes Zertifikat oder öffentlicher Tunnel + Token). */
    fun learn(j: JSONObject) {
        j.optString("tunnel").let { if (it.startsWith("https://")) Store.tunnel = it }
        val lan = j.optString("lan"); val fp = j.optString("fp")
        if (lan.startsWith("https://") && fp.length == 64) { Store.lan = lan; Store.fp = fp }
        j.optString("vpn").let { if (it.isEmpty() || (it.startsWith("https://") && fp.length == 64)) Store.vpn = it }
        j.optString("name").let { if (it.isNotEmpty()) Store.name = it }
        j.optString("version").let { if (it.isNotEmpty()) Store.pcVersion = it }
    }

    /** QR-Code „flexano://koppeln?…“ einlösen. Gibt null zurück, wenn es geklappt hat, sonst eine Fehlermeldung. */
    fun pair(raw: String): String? {
        val u = Uri.parse(raw.trim())
        if (u.scheme != "flexano" || u.host != "koppeln") return "Das ist kein Flexano-Kopplungs-Code."
        val code = u.getQueryParameter("code") ?: return "Im QR-Code fehlt der Kopplungs-Code."
        val lan = (u.getQueryParameter("lan") ?: "").trimEnd('/')
        val fp = (u.getQueryParameter("fp") ?: "").lowercase()
        val tunnel = (u.getQueryParameter("tunnel") ?: "").trimEnd('/')
        val vpn = (u.getQueryParameter("vpn") ?: "").trimEnd('/')
        if (!(lan.startsWith("https://") && fp.length == 64) && !tunnel.startsWith("https://") && !vpn.startsWith("https://"))
            return "Am PC ist weder „Im Heimnetz“ noch der Tunnel eingeschaltet."
        val body = JSONObject().put("code", code).put("device", "${Build.MANUFACTURER} ${Build.MODEL}".trim())
        var last = "PC nicht erreichbar. Ist das Handy im selben WLAN – oder der Tunnel am PC an?"
        for (base in listOfNotNull(lan.takeIf { it.isNotEmpty() && fp.length == 64 }, vpn.takeIf { it.isNotEmpty() && fp.length == 64 },
                tunnel.takeIf { it.isNotEmpty() })) {
            try {
                val pinned = base == lan || base == vpn
                val c = client(base, pin = if (pinned) fp else "", connect = if (pinned) 4 else 10)
                val r = c.newCall(Request.Builder().url("$base/api/handy/verbinden").header("User-Agent", UA)
                    .post(body.toString().toRequestBody(JSON)).build()).execute()
                r.use {
                    val txt = it.body?.string() ?: "{}"
                    if (it.isSuccessful) {
                        val j = JSONObject(txt)
                        Store.clear()
                        if (lan.isNotEmpty() && fp.length == 64) { Store.lan = lan; Store.fp = fp }
                        if (tunnel.isNotEmpty()) Store.tunnel = tunnel
                        if (vpn.startsWith("https://") && fp.length == 64) Store.vpn = vpn
                        Store.token = j.getString("token")
                        Store.device = j.optString("device")
                        learn(j)
                        Store.lastBase = base
                        return null
                    }
                    last = try { JSONObject(txt).optString("detail", "Fehler ${it.code}") } catch (_: Exception) { "Fehler ${it.code}" }
                    if (it.code == 401 || it.code == 429) return last
                }
            } catch (e: Exception) {
                last = when (base) { lan -> "Im WLAN nicht erreichbar (${e.message})"; vpn -> "Privates Netz nicht erreichbar (${e.message})"; else -> "Tunnel nicht erreichbar (${e.message})" }
            }
        }
        return last
    }
}
