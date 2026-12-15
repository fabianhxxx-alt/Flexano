package app.flexano

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Gespeicherte Kopplung. Das Geräte-Token liegt verschlüsselt (Schlüssel im Android-Keystore, verlässt das Handy nie). */
object Store {
    private lateinit var sp: SharedPreferences

    fun init(c: Context) {
        if (!::sp.isInitialized) sp = c.applicationContext.getSharedPreferences("flexano", Context.MODE_PRIVATE)
    }

    private fun s(k: String) = sp.getString(k, "") ?: ""
    private fun put(k: String, v: String) = sp.edit().putString(k, v).apply()

    var lan: String get() = s("lan"); set(v) = put("lan", v.trimEnd('/'))
    var fp: String get() = s("fp"); set(v) = put("fp", v.lowercase().replace(":", ""))
    var tunnel: String get() = s("tunnel"); set(v) = put("tunnel", v.trimEnd('/'))
    var vpn: String get() = s("vpn"); set(v) = put("vpn", v.trimEnd('/'))  // privates Netz (z. B. Tailscale)
    var name: String get() = s("name").ifEmpty { "Flexano" }; set(v) = put("name", v)
    var device: String get() = s("device"); set(v) = put("device", v)
    var lastBase: String get() = s("lastBase"); set(v) = put("lastBase", v)
    var push: Boolean get() = sp.getBoolean("push", true); set(v) = sp.edit().putBoolean("push", v).apply()
    var lastUpdateCheck: Long get() = sp.getLong("updCheck", 0); set(v) = sp.edit().putLong("updCheck", v).apply()
    var pcVersion: String get() = s("pcVersion"); set(v) = put("pcVersion", v)

    var token: String
        get() = try { Crypto.decrypt(s("tok")) } catch (e: Exception) { "" }
        set(v) = put("tok", if (v.isEmpty()) "" else Crypto.encrypt(v))

    val paired get() = token.isNotEmpty() && (lan.isNotEmpty() || tunnel.isNotEmpty() || vpn.isNotEmpty())

    fun clear() {
        val keepPush = push
        sp.edit().clear().apply()
        push = keepPush
    }
}

object Crypto {
    private const val ALIAS = "flexano_token"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return g.generateKey()
    }

    fun encrypt(plain: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, key())
        return Base64.encodeToString(c.iv + c.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    }

    fun decrypt(data: String): String {
        if (data.isEmpty()) return ""
        val b = Base64.decode(data, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, b, 0, 12))
        return String(c.doFinal(b, 12, b.size - 12))
    }
}
