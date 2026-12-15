package app.flexano

import android.app.Activity
import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Bundle

/** Start der App: Speicher vorbereiten, Benachrichtigungs-Kanäle anlegen, merken ob die App gerade sichtbar ist. */
class App : Application() {
    companion object {
        @Volatile var visible = 0
        val foreground get() = visible > 0
        const val CH_CONN = "verbindung"
        const val CH_ASK = "fragen"
        const val CH_INFO = "meldungen"
        const val CH_UPDATE = "updates"
    }

    override fun onCreate() {
        super.onCreate()
        Store.init(this)
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_CONN, getString(R.string.ch_connection), NotificationManager.IMPORTANCE_MIN).apply { setShowBadge(false) })
        nm.createNotificationChannel(NotificationChannel(CH_ASK, getString(R.string.ch_questions), NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CH_INFO, getString(R.string.ch_messages), NotificationManager.IMPORTANCE_DEFAULT))
        nm.createNotificationChannel(NotificationChannel(CH_UPDATE, getString(R.string.ch_updates), NotificationManager.IMPORTANCE_DEFAULT))
        registerActivityLifecycleCallbacks(object : ActivityLifecycleCallbacks {
            override fun onActivityStarted(a: Activity) { visible++ }
            override fun onActivityStopped(a: Activity) { visible = maxOf(0, visible - 1) }
            override fun onActivityCreated(a: Activity, b: Bundle?) {}
            override fun onActivityResumed(a: Activity) {}
            override fun onActivityPaused(a: Activity) {}
            override fun onActivitySaveInstanceState(a: Activity, b: Bundle) {}
            override fun onActivityDestroyed(a: Activity) {}
        })
    }
}
