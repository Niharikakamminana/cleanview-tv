package com.example.nexatv

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.drawable.Drawable

/**
 * Reads apps that expose a launcher entry point suitable for Android TV.
 *
 * This is an app catalog only: it does not disable, uninstall, or modify apps.
 * Android 11+ package visibility may require a matching <queries> declaration
 * in AndroidManifest.xml (see android-tv/APP_CATALOG_SETUP.md).
 */
data class TvLaunchableApp(
    val packageName: String,
    val title: String,
    val icon: Drawable,
    val launchIntent: Intent
)

class AppCatalog(private val context: Context) {

    fun loadLaunchableApps(): List<TvLaunchableApp> {
        val pm = context.packageManager
        val leanbackIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER)
        val regularIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)

        // Prefer TV-optimized launch activities; use ordinary launcher apps as
        // a fallback so emulator/phone apps can still appear during development.
        val tvApps = query(pm, leanbackIntent)
        val apps = if (tvApps.isNotEmpty()) tvApps else query(pm, regularIntent)

        return apps
            .filter { it.activityInfo.packageName != context.packageName }
            .distinctBy { it.activityInfo.packageName }
            .mapNotNull { resolveInfo ->
                val activity = resolveInfo.activityInfo
                val launch = pm.getLaunchIntentForPackage(activity.packageName)
                    ?: Intent(Intent.ACTION_MAIN).apply {
                        component = android.content.ComponentName(
                            activity.packageName,
                            activity.name
                        )
                        addCategory(Intent.CATEGORY_LAUNCHER)
                    }

                runCatching {
                    TvLaunchableApp(
                        packageName = activity.packageName,
                        title = resolveInfo.loadLabel(pm).toString(),
                        icon = resolveInfo.loadIcon(pm),
                        launchIntent = launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                }.getOrNull()
            }
            .sortedBy { it.title.lowercase() }
    }

    fun launch(app: TvLaunchableApp) {
        context.startActivity(app.launchIntent)
    }

    private fun query(
        pm: PackageManager,
        intent: Intent
    ): List<android.content.pm.ResolveInfo> {
        return pm.queryIntentActivities(intent, PackageManager.MATCH_DEFAULT_ONLY)
    }
}
