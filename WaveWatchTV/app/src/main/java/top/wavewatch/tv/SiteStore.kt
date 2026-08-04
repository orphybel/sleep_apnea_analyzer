package top.wavewatch.tv

import android.content.Context
import java.io.File

/** A named web address shown in the site list. */
data class Site(val name: String, val url: String)

/**
 * Reads and writes the user-editable list of sites from a plain text file so it
 * can be configured from a PC (e.g. `adb push sites.txt ...`) as well as from
 * inside the app.
 *
 * File format (one entry per line):
 *
 *     # comment lines start with '#'
 *     * WaveWatch | https://wavewatch.top/
 *     YouTube | https://www.youtube.com/tv
 *
 * A leading `*` marks the site opened when the app starts. The part before `|`
 * is the display name; the part after is the URL. If there is no `|`, the whole
 * line is treated as the URL and the host name is used as the display name.
 */
class SiteStore(context: Context) {

    private val defaultHome = context.getString(R.string.home_url)

    // App-specific external dir: no runtime permission needed and reachable from
    // a PC at /sdcard/Android/data/<package>/files/sites.txt (e.g. via adb push).
    private val dir: File = context.getExternalFilesDir(null) ?: context.filesDir
    private val file = File(dir, "sites.txt")

    var sites: List<Site> = emptyList()
        private set
    var defaultIndex: Int = 0
        private set

    val configPath: String get() = file.absolutePath

    /** Loads the file, creating a starter template the first time. */
    fun load() {
        if (!file.exists()) {
            sites = listOf(Site("WaveWatch", defaultHome))
            defaultIndex = 0
            writeTemplate()
            return
        }
        parse(file.readText())
        if (sites.isEmpty()) {
            sites = listOf(Site("WaveWatch", defaultHome))
            defaultIndex = 0
        }
    }

    fun defaultUrl(): String =
        sites.getOrNull(defaultIndex)?.url ?: sites.firstOrNull()?.url ?: defaultHome

    /** Adds (or updates) a site and optionally makes it the default, then saves. */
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

    /** Marks the site with the given URL as default (adding it if absent). */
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
            sites = listOf(Site("WaveWatch", defaultHome))
            defaultIndex = 0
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
        sb.appendLine("# WaveWatch TV - liste des sites")
        sb.appendLine("# Une ligne par site :  Nom | https://adresse")
        sb.appendLine("# Le site marque d'une * est ouvert au demarrage.")
        sb.appendLine("# Modifiez ce fichier depuis un PC puis relancez l'application.")
        sb.appendLine()
        sites.forEachIndexed { i, s ->
            val prefix = if (i == defaultIndex) "* " else ""
            sb.appendLine("$prefix${s.name} | ${s.url}")
        }
        runCatching {
            dir.mkdirs()
            file.writeText(sb.toString())
        }
    }

    private fun writeTemplate() {
        val sb = StringBuilder()
        sb.appendLine("# WaveWatch TV - liste des sites")
        sb.appendLine("# Une ligne par site :  Nom | https://adresse")
        sb.appendLine("# Le site marque d'une * est ouvert au demarrage.")
        sb.appendLine("# Modifiez ce fichier depuis un PC puis relancez l'application.")
        sb.appendLine("#")
        sb.appendLine("# Exemples (retirez le # pour activer) :")
        sb.appendLine("# YouTube | https://www.youtube.com/tv")
        sb.appendLine("# Google | https://www.google.com/")
        sb.appendLine()
        sb.appendLine("* WaveWatch | $defaultHome")
        runCatching {
            dir.mkdirs()
            file.writeText(sb.toString())
        }
    }

    companion object {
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
