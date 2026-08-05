package top.wavewatch.tv

import android.content.Context
import android.os.Build
import android.os.Environment
import java.io.File

/** A named web address shown in the site list. */
data class Site(val name: String, val url: String)

/**
 * Reads and writes the user-editable list of sites from a plain text file so it
 * can be configured from a PC or a file manager as well as from inside the app.
 *
 * Preferred location (public, easy to reach from a PC / file manager):
 *
 *     /sdcard/Documents/watch/sites.txt
 *
 * Writing there needs the "all files access" permission on Android 11+. When it
 * is not granted, the store transparently falls back to the app-specific
 * directory so the app keeps working; once access is granted the file moves to
 * Documents/watch (existing content is migrated).
 *
 * File format (one entry per line):
 *
 *     # comment lines start with '#'
 *     * WaveWatch | https://wavewatch.top/
 *     YouTube | https://www.youtube.com/tv
 */
class SiteStore(private val context: Context) {

    private val defaultHome = context.getString(R.string.home_url)

    // ═════════════════════════════════════════════════════════════════════
    //  SITES PAR DÉFAUT — MODIFIEZ CETTE LISTE POUR AJOUTER VOS SITES
    //
    //  Ces sites sont intégrés à l'application : ils apparaissent dès la
    //  première installation (avant même d'éditer le fichier sites.txt).
    //  Ajoutez une ligne Site("Nom", "https://adresse") par site.
    //  Le site à l'index DEFAULT_INDEX (0 = le premier) est ouvert au démarrage.
    // ═════════════════════════════════════════════════════════════════════
    private fun defaultSites(): List<Site> = listOf(
        Site("WaveWatch", defaultHome),
        // Site("YouTube", "https://www.youtube.com/tv"),
        // Site("Google", "https://www.google.com/"),
    )
    private val defaultStartIndex = 0
    // ═════════════════════════════════════════════════════════════════════

    private fun seedDefaults() {
        val seeded = defaultSites().ifEmpty { listOf(Site("WaveWatch", defaultHome)) }
        sites = seeded
        defaultIndex = defaultStartIndex.coerceIn(0, seeded.size - 1)
    }

    var sites: List<Site> = emptyList()
        private set
    var defaultIndex: Int = 0
        private set

    /** The file the store is currently using (public Documents when possible). */
    val configFile: File get() = File(currentDir(), FILE_NAME)
    val configPath: String get() = configFile.absolutePath

    /** True when the public Documents/watch location is usable right now. */
    fun usingPublicLocation(): Boolean = canUse(publicDir())

    private fun publicDir(): File =
        File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS), "watch")

    private fun fallbackDir(): File = context.getExternalFilesDir(null) ?: context.filesDir

    private fun currentDir(): File = if (canUse(publicDir())) publicDir() else fallbackDir()

    private fun canUse(dir: File): Boolean = try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R &&
            !Environment.isExternalStorageManager()
        ) {
            false
        } else {
            dir.mkdirs()
            dir.isDirectory && dir.canWrite()
        }
    } catch (_: Exception) {
        false
    }

    /** Loads the file, migrating from the fallback and creating a template if needed. */
    fun load() {
        val target = configFile

        // If the public location just became writable, migrate any existing
        // config from the app-specific fallback so nothing is lost.
        if (target.parentFile == publicDir() && !target.exists()) {
            val old = File(fallbackDir(), FILE_NAME)
            if (old.exists()) runCatching { old.copyTo(target, overwrite = false) }
        }

        if (!target.exists()) {
            seedDefaults()
            writeTemplate(target)
            return
        }
        parse(target.readText())
        if (sites.isEmpty()) seedDefaults()
    }

    fun defaultUrl(): String =
        sites.getOrNull(defaultIndex)?.url ?: sites.firstOrNull()?.url ?: defaultHome

    fun addOrUpdate(name: String, url: String, makeDefault: Boolean) {
        val cleanName = name.trim().ifEmpty { hostOf(url) }
        val list = sites.toMutableList()
        val existing = list.indexOfFirst { it.url.equals(url, ignoreCase = true) }
        val index: Int
        if (existing >= 0) {
            list[existing] = Site(cleanName, url)
            index = existing
        } else {
            list.add(Site(cleanName, url))
            index = list.size - 1
        }
        sites = list
        if (makeDefault) defaultIndex = index
        save()
    }

    fun setDefaultByUrl(url: String) {
        val idx = sites.indexOfFirst { it.url.equals(url, ignoreCase = true) }
        if (idx >= 0) {
            defaultIndex = idx
            save()
        } else {
            addOrUpdate(hostOf(url), url, makeDefault = true)
        }
    }

    fun remove(index: Int) {
        val list = sites.toMutableList()
        if (index !in list.indices) return
        list.removeAt(index)
        sites = list
        if (list.isEmpty()) {
            seedDefaults()
        } else if (defaultIndex >= list.size) {
            defaultIndex = 0
        }
        save()
    }

    private fun parse(text: String) {
        val parsed = mutableListOf<Site>()
        var def = -1
        for (raw in text.lines()) {
            var line = raw.trim()
            if (line.isEmpty() || line.startsWith("#")) continue
            var isDefault = false
            if (line.startsWith("*")) {
                isDefault = true
                line = line.removePrefix("*").trim()
            }
            val sep = line.indexOf('|')
            val name: String
            val url: String
            if (sep >= 0) {
                name = line.substring(0, sep).trim()
                url = normalize(line.substring(sep + 1).trim())
            } else {
                url = normalize(line)
                name = hostOf(url)
            }
            if (url.isEmpty()) continue
            if (isDefault && def < 0) def = parsed.size
            parsed.add(Site(name.ifEmpty { hostOf(url) }, url))
        }
        sites = parsed
        defaultIndex = if (def >= 0) def else 0
    }

    fun save() {
        val sb = StringBuilder()
        appendHeader(sb)
        sb.appendLine()
        sites.forEachIndexed { i, s ->
            val prefix = if (i == defaultIndex) "* " else ""
            sb.appendLine("$prefix${s.name} | ${s.url}")
        }
        val target = configFile
        runCatching {
            target.parentFile?.mkdirs()
            target.writeText(sb.toString())
        }
    }

    private fun writeTemplate(target: File) {
        val sb = StringBuilder()
        appendHeader(sb)
        sb.appendLine("#")
        sb.appendLine("# Exemples (retirez le # pour activer) :")
        sb.appendLine("# YouTube | https://www.youtube.com/tv")
        sb.appendLine("# Google | https://www.google.com/")
        sb.appendLine()
        sites.forEachIndexed { i, s ->
            val prefix = if (i == defaultIndex) "* " else ""
            sb.appendLine("$prefix${s.name} | ${s.url}")
        }
        runCatching {
            target.parentFile?.mkdirs()
            target.writeText(sb.toString())
        }
    }

    private fun appendHeader(sb: StringBuilder) {
        sb.appendLine("# WaveWatch TV - liste des sites")
        sb.appendLine("# Une ligne par site :  Nom | https://adresse")
        sb.appendLine("# Le site marque d'une * est ouvert au demarrage.")
        sb.appendLine("# Modifiez ce fichier depuis un PC puis relancez l'application.")
    }

    companion object {
        private const val FILE_NAME = "sites.txt"

        /** Ensures a scheme so bare domains like "example.com" become valid URLs. */
        fun normalize(input: String): String {
            val s = input.trim()
            if (s.isEmpty()) return ""
            return if (s.contains("://")) s else "https://$s"
        }

        fun hostOf(url: String): String {
            val u = normalize(url)
            return u.substringAfter("://", u)
                .substringBefore('/')
                .removePrefix("www.")
                .ifEmpty { url }
        }
    }
}
