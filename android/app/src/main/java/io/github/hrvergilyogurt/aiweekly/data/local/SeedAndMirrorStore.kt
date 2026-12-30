package io.github.hrvergilyogurt.aiweekly.data.local

import android.content.res.AssetManager
import io.github.hrvergilyogurt.aiweekly.data.model.AppJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.io.IOException
import java.io.InputStream

/**
 * 双层本地资产仓库：优先读取 filesDir/mirror/（增量热更新落盘），
 * 未命中时无缝回退至安装包内置的 assets/seed/（出厂离线种子）。
 */
class SeedAndMirrorStore(
    val mirrorDir: File,
    private val seedDir: File? = null,
    private val assets: AssetManager? = null,
    private val seedRoot: String = "seed",
) {
    init {
        mirrorDir.mkdirs()
    }

    fun mirrorFile(relPath: String): File {
        val clean = sanitize(relPath)
        return File(mirrorDir, clean)
    }

    fun exists(relPath: String): Boolean {
        val clean = sanitize(relPath)
        if (File(mirrorDir, clean).exists()) return true
        if (seedDir != null && File(seedDir, clean).exists()) return true
        if (assets != null) {
            return try {
                assets.open("$seedRoot/$clean").use { true }
            } catch (_: IOException) {
                false
            }
        }
        return false
    }

    fun openInputStream(relPath: String): InputStream? {
        val clean = sanitize(relPath)
        val mf = File(mirrorDir, clean)
        if (mf.exists() && mf.isFile) return mf.inputStream()
        if (seedDir != null) {
            val sf = File(seedDir, clean)
            if (sf.exists() && sf.isFile) return sf.inputStream()
        }
        if (assets != null) {
            return try {
                assets.open("$seedRoot/$clean")
            } catch (_: IOException) {
                null
            }
        }
        return null
    }

    fun readBytes(relPath: String): ByteArray? = openInputStream(relPath)?.use { it.readBytes() }

    fun readText(relPath: String): String? = readBytes(relPath)?.toString(Charsets.UTF_8)

    fun writeMirrorBytes(relPath: String, bytes: ByteArray) {
        val target = mirrorFile(relPath)
        target.parentFile?.mkdirs()
        val tmp = File(target.parentFile, "${target.name}.tmp")
        tmp.writeBytes(bytes)
        if (target.exists()) target.delete()
        if (!tmp.renameTo(target)) {
            target.writeBytes(bytes)
            tmp.delete()
        }
    }

    fun writeMirrorText(relPath: String, text: String) {
        writeMirrorBytes(relPath, text.toByteArray(Charsets.UTF_8))
    }

    fun readBlobMap(): Map<String, String> {
        val merged = mutableMapOf<String, String>()
        // 先读取 seed/blobs.json，再由 mirror/blobs.json 覆盖
        loadBlobJson(readSeedText("blobs.json"))?.let { merged.putAll(it) }
        val mf = mirrorFile("blobs.json")
        if (mf.exists()) {
            loadBlobJson(mf.readText(Charsets.UTF_8))?.let { merged.putAll(it) }
        }
        return merged
    }

    private fun readSeedText(relPath: String): String? {
        val clean = sanitize(relPath)
        if (seedDir != null) {
            val sf = File(seedDir, clean)
            if (sf.exists() && sf.isFile) return sf.readText(Charsets.UTF_8)
        }
        if (assets != null) {
            return try {
                assets.open("$seedRoot/$clean").use { it.bufferedReader(Charsets.UTF_8).readText() }
            } catch (_: IOException) {
                null
            }
        }
        return null
    }

    private fun loadBlobJson(raw: String?): Map<String, String>? {
        if (raw.isNullOrBlank()) return null
        return runCatching {
            val obj = AppJson.decodeFromString(JsonObject.serializer(), raw)
            obj.mapNotNull { (k, v) ->
                val target = v.jsonPrimitive.contentOrNull
                if (target.isNullOrBlank()) null else k to target
            }.toMap()
        }.getOrNull()
    }

    companion object {
        fun sanitize(relPath: String): String {
            return relPath.trimStart('/')
                .replace('\\', '/')
                .split('/')
                .filter { it.isNotEmpty() && it != "." && it != ".." }
                .joinToString("/")
        }
    }
}

class BlobResolver(
    private val store: SeedAndMirrorStore,
    private val baseUrl: String,
) {
    @Volatile
    private var cachedMap: Map<String, String> = store.readBlobMap()

    fun refreshMap() {
        cachedMap = store.readBlobMap()
    }

    fun extractId(urlOrId: String): String {
        val trimmed = urlOrId.trim()
        val marker = "/_blob/"
        val idx = trimmed.indexOf(marker)
        val raw = if (idx >= 0) trimmed.substring(idx + marker.length) else trimmed
        return raw.substringBefore('?').substringBefore('#')
    }

    fun resolveLocalRelPath(urlOrId: String): String? {
        val id = extractId(urlOrId)
        if (id.isBlank()) return null
        val mapped = cachedMap[id]
        if (mapped != null) {
            return if (mapped.startsWith("pdf/")) mapped else "_blob/$mapped"
        }
        // Fallback heuristics when newly published SVG is referenced before blobs.json updates
        if (id.endsWith(".svg") || id.endsWith(".png") || id.endsWith(".jpg") || id.endsWith(".json")) {
            return "_blob/$id"
        }
        if (store.exists("_blob/$id.svg")) return "_blob/$id.svg"
        if (store.exists("_blob/$id.json")) return "_blob/$id.json"
        return null
    }

    fun resolveRemoteUrl(urlOrId: String): String {
        val id = extractId(urlOrId)
        val mapped = cachedMap[id]
        val cleanBase = baseUrl.trimEnd('/')
        return when {
            mapped != null && mapped.startsWith("pdf/") -> "$cleanBase/$mapped"
            mapped != null -> "$cleanBase/_blob/$mapped"
            urlOrId.startsWith("http://") || urlOrId.startsWith("https://") -> urlOrId
            id.contains('.') -> "$cleanBase/_blob/$id"
            else -> "$cleanBase/_blob/$id.svg"
        }
    }

    fun allKnownMappings(): Map<String, String> = cachedMap
}
