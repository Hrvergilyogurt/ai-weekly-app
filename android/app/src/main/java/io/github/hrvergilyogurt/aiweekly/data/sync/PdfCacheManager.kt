package io.github.hrvergilyogurt.aiweekly.data.sync

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import io.github.hrvergilyogurt.aiweekly.data.model.IssuePdf
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

class PdfCacheManager(
    val pdfDir: File,
    private val baseUrl: String,
    private val client: OkHttpClient = defaultHttpClient(),
) {
    init {
        pdfDir.mkdirs()
    }

    fun localFile(pdf: IssuePdf): File {
        val safeName = pdf.name.ifBlank { "${pdf.resolvedId}.pdf" }
            .replace('/', '_')
            .replace('\\', '_')
        return File(pdfDir, safeName)
    }

    fun isCached(pdf: IssuePdf): Boolean {
        val f = localFile(pdf)
        return f.exists() && f.length() > 1024L
    }

    fun cachedSizeBytes(): Long {
        return pdfDir.listFiles()
            ?.filter { it.isFile && it.name.endsWith(".pdf") }
            ?.sumOf { it.length() }
            ?: 0L
    }

    fun delete(pdf: IssuePdf): Boolean {
        val f = localFile(pdf)
        return !f.exists() || f.delete()
    }

    fun clearAll() {
        pdfDir.listFiles()?.forEach { if (it.isFile) it.delete() }
    }

    suspend fun ensureDownloaded(
        pdf: IssuePdf,
        onProgress: (Float) -> Unit = {},
    ): Result<File> = withContext(Dispatchers.IO) {
        runCatching {
            val target = localFile(pdf)
            if (target.exists() && target.length() > 1024L) {
                onProgress(1f)
                return@runCatching target
            }

            val encodedName = URLEncoder.encode(target.name, "UTF-8").replace("+", "%20")
            val primaryUrl = "${baseUrl.trimEnd('/')}/pdf/$encodedName"
            val req = Request.Builder().url(primaryUrl).build()

            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    error("PDF 下载失败（HTTP ${resp.code}）")
                }
                val body = resp.body ?: error("PDF 响应为空")
                val expected = body.contentLength().takeIf { it > 0 } ?: pdf.sizeBytes
                val part = File(pdfDir, "${target.name}.part")
                body.byteStream().use { input ->
                    part.outputStream().use { out ->
                        val buf = ByteArray(16 * 1024)
                        var copied = 0L
                        while (true) {
                            val read = input.read(buf)
                            if (read <= 0) break
                            out.write(buf, 0, read)
                            copied += read
                            if (expected > 0) {
                                onProgress((copied.toFloat() / expected.toFloat()).coerceIn(0f, 0.99f))
                            }
                        }
                    }
                }
                // 校验 PDF 文件头魔数 %PDF-
                val header = part.inputStream().use { ins ->
                    ByteArray(5).also { ins.read(it) }
                }
                if (header.toString(Charsets.US_ASCII) != "%PDF-") {
                    part.delete()
                    error("下载的文件不是有效的 PDF 文档")
                }
                if (target.exists()) target.delete()
                if (!part.renameTo(target)) {
                    part.copyTo(target, overwrite = true)
                    part.delete()
                }
                onProgress(1f)
                target
            }
        }
    }

    companion object {
        fun defaultHttpClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .followRedirects(true)
            .build()

        fun createShareIntent(context: Context, pdfFile: File, title: String): Intent {
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                pdfFile,
            )
            return Intent(Intent.ACTION_SEND).apply {
                type = "application/pdf"
                putExtra(Intent.EXTRA_STREAM, uri)
                putExtra(Intent.EXTRA_SUBJECT, title)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
        }
    }
}
