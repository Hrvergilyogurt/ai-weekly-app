package io.github.hrvergilyogurt.aiweekly.ui.pdf

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.hrvergilyogurt.aiweekly.data.model.IssueSummary
import io.github.hrvergilyogurt.aiweekly.data.sync.PdfCacheManager
import io.github.hrvergilyogurt.aiweekly.ui.components.formatBytes
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.math.roundToInt

private class PdfRenderEngine(file: File) : AutoCloseable {
    private val pfd = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    private val renderer = PdfRenderer(pfd)
    private val mutex = Mutex()
    private val cache = object : LruCache<Int, Bitmap>(18) {}

    val pageCount: Int = renderer.pageCount

    suspend fun renderPage(index: Int, targetWidthPx: Int): Bitmap? = withContext(Dispatchers.IO) {
        if (index < 0 || index >= pageCount) return@withContext null
        cache.get(index)?.let { return@withContext it }
        mutex.withLock {
            cache.get(index)?.let { return@withContext it }
            runCatching {
                val page = renderer.openPage(index)
                try {
                    val ratio = page.height.toFloat() / page.width.toFloat().coerceAtLeast(1f)
                    val width = targetWidthPx.coerceIn(720, 1800)
                    val height = (width * ratio).roundToInt().coerceAtLeast(1)
                    val bmp = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
                    bmp.eraseColor(AndroidColor.WHITE)
                    page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    cache.put(index, bmp)
                    bmp
                } finally {
                    page.close()
                }
            }.getOrNull()
        }
    }

    override fun close() {
        runCatching { cache.evictAll() }
        runCatching { renderer.close() }
        runCatching { pfd.close() }
    }
}

@Composable
fun MagazinePdfScreen(
    issue: IssueSummary,
    pdfCache: PdfCacheManager,
    onBack: () -> Unit,
) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val pdfMeta = issue.pdf

    if (pdfMeta == null) {
        Box(modifier = Modifier.fillMaxSize().background(c.paper), contentAlignment = Alignment.Center) {
            Text("本期暂无 PDF 文件", color = c.muted)
        }
        return
    }

    var localFile by remember(issue.no) {
        mutableStateOf(pdfCache.localFile(pdfMeta).takeIf { pdfCache.isCached(pdfMeta) })
    }
    var progress by remember(issue.no) { mutableFloatStateOf(0f) }
    var errorMsg by remember(issue.no) { mutableStateOf<String?>(null) }

    LaunchedEffect(issue.no) {
        if (localFile == null) {
            errorMsg = null
            pdfCache.ensureDownloaded(pdfMeta) { progress = it }
                .onSuccess { localFile = it }
                .onFailure { errorMsg = it.message ?: "下载失败" }
        }
    }

    val engine = remember(localFile) {
        localFile?.let { runCatching { PdfRenderEngine(it) }.getOrNull() }
    }
    DisposableEffect(engine) {
        onDispose { engine?.close() }
    }

    val listState = rememberLazyListState()
    val currentPage by remember {
        derivedStateOf { (listState.firstVisibleItemIndex + 1).coerceAtLeast(1) }
    }
    var zoomScale by remember { mutableFloatStateOf(1f) }
    var panOffset by remember { mutableStateOf(Offset.Zero) }

    val screenWidthPx = with(LocalDensity.current) {
        (LocalConfiguration.current.screenWidthDp.dp.toPx() * 1.6f).roundToInt()
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF1E2426))
    ) {
        Surface(color = c.band, contentColor = c.bandFg) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回", tint = c.bandFg)
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "第 ${issue.no.toString().padStart(2, '0')} 期 · A4 原版杂志",
                        style = MaterialTheme.typography.titleSmall,
                        color = c.bandFg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = if (engine != null) "第 $currentPage / ${engine.pageCount} 页" else "${pdfMeta.pages} 页 · ${formatBytes(pdfMeta.sizeBytes)}",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.bandMuted,
                    )
                }
                if (zoomScale > 1.05f) {
                    TextButton(onClick = { zoomScale = 1f; panOffset = Offset.Zero }) {
                        Text("还原", color = c.marker)
                    }
                }
                if (localFile != null) {
                    IconButton(
                        onClick = {
                            runCatching {
                                val intent = PdfCacheManager.createShareIntent(
                                    context,
                                    localFile!!,
                                    "AI商业周刊 第${issue.no}期",
                                )
                                context.startActivity(Intent.createChooser(intent, "分享或导出 PDF"))
                            }
                        }
                    ) {
                        Icon(Icons.Default.Share, contentDescription = "分享 PDF", tint = c.bandFg)
                    }
                }
            }
        }

        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            when {
                errorMsg != null -> {
                    Column(
                        modifier = Modifier
                            .align(Alignment.Center)
                            .padding(24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text("PDF 下载失败：$errorMsg", color = Color(0xFFE5EBE7))
                        Spacer(Modifier.height(10.dp))
                        TextButton(
                            onClick = {
                                errorMsg = null
                                progress = 0f
                                scope.launch {
                                    pdfCache.ensureDownloaded(pdfMeta) { progress = it }
                                        .onSuccess { localFile = it }
                                        .onFailure { errorMsg = it.message ?: "下载失败" }
                                }
                            }
                        ) {
                            Text("重新下载", color = c.marker)
                        }
                    }
                }
                engine == null -> {
                    Column(
                        modifier = Modifier
                            .align(Alignment.Center)
                            .padding(32.dp)
                            .fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        CircularProgressIndicator(color = c.marker)
                        Spacer(Modifier.height(14.dp))
                        Text(
                            text = "正在缓存原版 PDF（${formatBytes(pdfMeta.sizeBytes)}）…",
                            color = Color(0xFFE5EBE7),
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Spacer(Modifier.height(10.dp))
                        LinearProgressIndicator(
                            progress = { progress },
                            modifier = Modifier.fillMaxWidth(0.75f),
                            color = c.marker,
                            trackColor = Color(0xFF334045),
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = "${(progress * 100).toInt()}%",
                            color = c.bandMuted,
                            style = MaterialTheme.typography.labelSmall,
                        )
                    }
                }
                else -> {
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .pointerInput(Unit) {
                                detectTapGestures(
                                    onDoubleTap = {
                                        if (zoomScale > 1.2f) {
                                            zoomScale = 1f
                                            panOffset = Offset.Zero
                                        } else {
                                            zoomScale = 2.0f
                                        }
                                    }
                                )
                            }
                            .pointerInput(Unit) {
                                detectTransformGestures { _, pan, zoom, _ ->
                                    val next = (zoomScale * zoom).coerceIn(1f, 3.5f)
                                    zoomScale = next
                                    if (next <= 1.02f) {
                                        panOffset = Offset.Zero
                                    } else {
                                        val maxPan = (next - 1f) * 650f
                                        panOffset = Offset(
                                            x = (panOffset.x + pan.x).coerceIn(-maxPan, maxPan),
                                            y = (panOffset.y + pan.y).coerceIn(-maxPan * 0.6f, maxPan * 0.6f),
                                        )
                                    }
                                }
                            }
                    ) {
                        LazyColumn(
                            state = listState,
                            userScrollEnabled = zoomScale <= 1.05f,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer(
                                    scaleX = zoomScale,
                                    scaleY = zoomScale,
                                    translationX = panOffset.x,
                                    translationY = panOffset.y,
                                ),
                            contentPadding = PaddingValues(vertical = 8.dp, horizontal = 8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(engine.pageCount, key = { it }) { pageIdx ->
                                PdfPageTile(
                                    engine = engine,
                                    pageIndex = pageIdx,
                                    targetWidthPx = screenWidthPx,
                                )
                            }
                        }
                    }
                }
            }
        }

        // 底部快速跳页滑块
        if (engine != null && engine.pageCount > 1) {
            Surface(color = c.band, contentColor = c.bandFg) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(horizontal = 16.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "$currentPage",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.marker,
                        modifier = Modifier.width(28.dp),
                    )
                    Slider(
                        value = currentPage.toFloat(),
                        onValueChange = { v ->
                            val idx = (v.roundToInt() - 1).coerceIn(0, engine.pageCount - 1)
                            scope.launch { listState.scrollToItem(idx) }
                        },
                        valueRange = 1f..engine.pageCount.toFloat(),
                        modifier = Modifier.weight(1f),
                        colors = SliderDefaults.colors(
                            thumbColor = c.marker,
                            activeTrackColor = Color(0xFF4FC4A1),
                            inactiveTrackColor = Color(0xFF334045),
                        ),
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = "${engine.pageCount}",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.bandMuted,
                    )
                }
            }
        }
    }
}

@Composable
private fun PdfPageTile(
    engine: PdfRenderEngine,
    pageIndex: Int,
    targetWidthPx: Int,
) {
    var bitmap by remember(pageIndex) { mutableStateOf<Bitmap?>(null) }

    LaunchedEffect(pageIndex, targetWidthPx) {
        bitmap = engine.renderPage(pageIndex, targetWidthPx)
    }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .then(
                if (bitmap == null) Modifier.aspectRatio(210f / 297f) else Modifier
            ),
        color = Color.White,
        shape = RoundedCornerShape(2.dp),
        shadowElevation = 2.dp,
    ) {
        val bmp = bitmap
        if (bmp != null) {
            Image(
                bitmap = bmp.asImageBitmap(),
                contentDescription = "第 ${pageIndex + 1} 页",
                contentScale = ContentScale.FillWidth,
                modifier = Modifier.fillMaxWidth(),
            )
        } else {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(
                    modifier = Modifier.size(20.dp),
                    strokeWidth = 2.dp,
                    color = Color(0xFF0D6A54),
                )
            }
        }
    }
}
