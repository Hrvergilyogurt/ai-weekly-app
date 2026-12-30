package io.github.hrvergilyogurt.aiweekly.ui.components

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.ClickableText
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.ZoomIn
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.compose.SubcomposeAsyncImage
import io.github.hrvergilyogurt.aiweekly.BlobImageRequest
import io.github.hrvergilyogurt.aiweekly.data.model.SourceRef
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import io.github.hrvergilyogurt.aiweekly.ui.theme.MastheadFontFamily

fun openExternalUrl(context: Context, rawUrl: String) {
    val clean = rawUrl.trim()
    if (!clean.startsWith("http://") && !clean.startsWith("https://")) return
    val uri = Uri.parse(clean)
    runCatching {
        CustomTabsIntent.Builder()
            .setShowTitle(true)
            .build()
            .launchUrl(context, uri)
    }.onFailure {
        runCatching {
            context.startActivity(Intent(Intent.ACTION_VIEW, uri))
        }
    }
}

fun formatBytes(bytes: Long): String {
    if (bytes <= 0L) return "0 KB"
    val kb = bytes / 1024.0
    if (kb < 1024.0) return String.format("%.0f KB", kb)
    return String.format("%.1f MB", kb / 1024.0)
}

@Composable
fun EditorialMastheadBar(
    subtitle: String,
    isSyncing: Boolean,
    onSearchClick: () -> Unit,
    onSyncClick: () -> Unit,
) {
    val c = EditorialThemeColors
    Surface(color = c.band, contentColor = c.bandFg) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.Bottom) {
                        Text(
                            text = "AI",
                            fontFamily = MastheadFontFamily,
                            fontSize = 24.sp,
                            color = Color(0xFF4FC4A1),
                            letterSpacing = 0.5.sp,
                        )
                        Spacer(Modifier.width(3.dp))
                        Text(
                            text = "商业周刊",
                            fontFamily = MastheadFontFamily,
                            fontSize = 22.sp,
                            color = c.bandFg,
                        )
                    }
                    if (subtitle.isNotBlank()) {
                        Text(
                            text = subtitle,
                            style = MaterialTheme.typography.labelSmall.copy(
                                fontFamily = FontFamily.SansSerif,
                                fontSize = 11.sp,
                            ),
                            color = c.bandMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                IconButton(onClick = onSearchClick) {
                    Icon(
                        imageVector = Icons.Default.Search,
                        contentDescription = "搜索",
                        tint = c.bandFg,
                    )
                }
                IconButton(onClick = onSyncClick, enabled = !isSyncing) {
                    if (isSyncing) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = c.marker,
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "同步更新",
                            tint = c.bandFg,
                        )
                    }
                }
            }
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(2.5.dp)
                    .background(c.marker)
            )
        }
    }
}

@Composable
fun EvidenceLevelBadge(level: String, modifier: Modifier = Modifier) {
    if (level.isBlank()) return
    val c = EditorialThemeColors
    val (bg, fg) = when {
        level.contains("企业披露") || level.contains("官方") || level.contains("一手") || level.contains("监管") ->
            c.okSoft to c.ok
        level.contains("第三方可核实") || level.contains("权威") ->
            c.accentSoft to c.accent
        level.contains("待核") || level.contains("传闻") || level.contains("风险") ->
            c.alertSoft to c.alert
        else ->
            c.watchSoft to c.watch
    }
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(3.dp))
            .background(bg)
            .padding(horizontal = 6.dp, vertical = 2.dp)
    ) {
        Text(
            text = level,
            style = MaterialTheme.typography.labelSmall.copy(
                fontFamily = FontFamily.SansSerif,
                fontSize = 10.5.sp,
                fontWeight = FontWeight.SemiBold,
            ),
            color = fg,
            maxLines = 1,
        )
    }
}

@Suppress("DEPRECATION")
@Composable
fun RichEditorialText(
    text: String,
    style: TextStyle,
    color: Color,
    modifier: Modifier = Modifier,
) {
    val c = EditorialThemeColors
    val context = LocalContext.current

    // 解析 **bold**, `code`, [label](url), 〔evidence〕
    val annotated = remember(text, color, c.accent, c.muted, c.accentSoft) {
        buildAnnotatedString {
            val pattern = Regex("""\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\((https?://[^)\s]+)\)|(〔[^〕]+〕)""")
            var cursor = 0
            for (m in pattern.findAll(text)) {
                if (m.range.first > cursor) {
                    append(text.substring(cursor, m.range.first))
                }
                when {
                    m.groupValues[1].isNotEmpty() -> {
                        val s = length
                        append(m.groupValues[1])
                        addStyle(SpanStyle(fontWeight = FontWeight.Bold, color = color), s, length)
                    }
                    m.groupValues[2].isNotEmpty() -> {
                        val s = length
                        append(m.groupValues[2])
                        addStyle(
                            SpanStyle(
                                fontFamily = FontFamily.Monospace,
                                background = c.accentSoft.copy(alpha = 0.7f),
                                fontSize = style.fontSize * 0.92f,
                            ),
                            s,
                            length,
                        )
                    }
                    m.groupValues[3].isNotEmpty() -> {
                        val s = length
                        append(m.groupValues[3])
                        addStringAnnotation("URL", m.groupValues[4], s, length)
                        addStyle(
                            SpanStyle(
                                color = c.accent,
                                textDecoration = TextDecoration.Underline,
                                fontWeight = FontWeight.Medium,
                            ),
                            s,
                            length,
                        )
                    }
                    m.groupValues[5].isNotEmpty() -> {
                        val s = length
                        append(m.groupValues[5])
                        addStyle(
                            SpanStyle(
                                color = c.muted,
                                fontSize = style.fontSize * 0.80f,
                            ),
                            s,
                            length,
                        )
                    }
                }
                cursor = m.range.last + 1
            }
            if (cursor < text.length) {
                append(text.substring(cursor))
            }
        }
    }

    val hasUrls = remember(annotated) { annotated.getStringAnnotations("URL", 0, annotated.length).isNotEmpty() }
    if (hasUrls) {
        ClickableText(
            text = annotated,
            style = style.copy(color = color),
            modifier = modifier,
            onClick = { offset ->
                annotated.getStringAnnotations("URL", offset, offset)
                    .firstOrNull()?.item?.let { openExternalUrl(context, it) }
            },
        )
    } else {
        Text(
            text = annotated,
            style = style,
            color = color,
            modifier = modifier,
        )
    }
}

@Composable
fun SvgChartCard(
    blobUrl: String,
    title: String,
    caption: String,
    alt: String,
    modifier: Modifier = Modifier,
    lightFrame: Boolean = true,
) {
    val c = EditorialThemeColors
    var showLightbox by remember { mutableStateOf(false) }

    Surface(
        modifier = modifier.fillMaxWidth(),
        color = c.sheet,
        shape = RoundedCornerShape(4.dp),
        border = BorderStroke(1.dp, c.rule),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            if (title.isNotBlank()) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = c.ink,
                    modifier = Modifier.padding(bottom = 8.dp),
                )
            }
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(3.dp))
                    .background(if (lightFrame) Color(0xFFF9FAF9) else c.paper)
                    .border(0.5.dp, c.rule, RoundedCornerShape(3.dp))
                    .clickable { showLightbox = true }
            ) {
                SubcomposeAsyncImage(
                    model = BlobImageRequest(blobUrl),
                    contentDescription = alt.ifBlank { title },
                    contentScale = ContentScale.FillWidth,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 4.dp),
                    loading = {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(180.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(22.dp),
                                strokeWidth = 2.dp,
                                color = c.accent,
                            )
                        }
                    },
                    error = {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(120.dp)
                                .padding(12.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = alt.ifBlank { "图表暂不可用（离线未缓存）" },
                                style = MaterialTheme.typography.bodySmall,
                                color = c.muted,
                                maxLines = 4,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    },
                )
            }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp),
                verticalAlignment = Alignment.Top,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                if (caption.isNotBlank()) {
                    Text(
                        text = caption,
                        style = MaterialTheme.typography.bodySmall.copy(lineHeight = 17.sp),
                        color = c.muted,
                        modifier = Modifier.weight(1f),
                    )
                } else {
                    Spacer(Modifier.weight(1f))
                }
                Spacer(Modifier.width(8.dp))
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(3.dp))
                        .border(0.8.dp, c.accent, RoundedCornerShape(3.dp))
                        .clickable { showLightbox = true }
                        .padding(horizontal = 8.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Default.ZoomIn,
                        contentDescription = "放大图表",
                        tint = c.accent,
                        modifier = Modifier.size(14.dp),
                    )
                    Spacer(Modifier.width(3.dp))
                    Text(
                        text = "放大",
                        style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.SansSerif),
                        color = c.accent,
                    )
                }
            }
        }
    }

    if (showLightbox) {
        SvgChartLightboxDialog(
            blobUrl = blobUrl,
            title = title,
            caption = caption,
            alt = alt,
            onDismiss = { showLightbox = false },
        )
    }
}

@Composable
fun SvgChartLightboxDialog(
    blobUrl: String,
    title: String,
    caption: String,
    alt: String,
    onDismiss: () -> Unit,
) {
    var scale by remember { mutableFloatStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier.fillMaxSize(),
            color = Color(0xFF0E1619),
        ) {
            Column(modifier = Modifier.fillMaxSize().statusBarsPadding()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Color(0xFF14211D))
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    TextButton(onClick = { scale = 1f; offset = Offset.Zero }) {
                        Text("100%", color = if (scale < 1.2f) Color(0xFFFFE24D) else Color(0xFFE9EFEA))
                    }
                    TextButton(onClick = { scale = 1.8f; offset = Offset.Zero }) {
                        Text("180%", color = if (scale in 1.2f..2.2f) Color(0xFFFFE24D) else Color(0xFFE9EFEA))
                    }
                    TextButton(onClick = { scale = 2.8f; offset = Offset.Zero }) {
                        Text("280%", color = if (scale > 2.2f) Color(0xFFFFE24D) else Color(0xFFE9EFEA))
                    }
                    Spacer(Modifier.weight(1f))
                    Text(
                        text = "${(scale * 100).toInt()}%",
                        color = Color(0xFFA9B9B0),
                        style = MaterialTheme.typography.labelSmall,
                    )
                    IconButton(onClick = onDismiss) {
                        Icon(Icons.Default.Close, contentDescription = "关闭", tint = Color(0xFFE9EFEA))
                    }
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .background(Color(0xFFF9FAF9))
                        .pointerInput(Unit) {
                            detectTapGestures(
                                onDoubleTap = {
                                    if (scale > 1.2f) {
                                        scale = 1f
                                        offset = Offset.Zero
                                    } else {
                                        scale = 2.2f
                                    }
                                }
                            )
                        }
                        .pointerInput(Unit) {
                            detectTransformGestures { _, pan, zoom, _ ->
                                val next = (scale * zoom).coerceIn(1f, 4.5f)
                                scale = next
                                if (next <= 1.01f) {
                                    offset = Offset.Zero
                                } else {
                                    val maxOffset = (next - 1f) * 800f
                                    offset = Offset(
                                        x = (offset.x + pan.x).coerceIn(-maxOffset, maxOffset),
                                        y = (offset.y + pan.y).coerceIn(-maxOffset, maxOffset),
                                    )
                                }
                            }
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    SubcomposeAsyncImage(
                        model = BlobImageRequest(blobUrl),
                        contentDescription = alt.ifBlank { title },
                        contentScale = ContentScale.Fit,
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(8.dp)
                            .graphicsLayer(
                                scaleX = scale,
                                scaleY = scale,
                                translationX = offset.x,
                                translationY = offset.y,
                            ),
                    )
                }
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Color(0xFF14211D))
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 16.dp, vertical = 12.dp)
                ) {
                    if (title.isNotBlank()) {
                        Text(
                            text = title,
                            style = MaterialTheme.typography.titleSmall,
                            color = Color(0xFFE9EFEA),
                        )
                        Spacer(Modifier.height(4.dp))
                    }
                    if (caption.isNotBlank()) {
                        Text(
                            text = caption,
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFFA9B9B0),
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun SourceListSection(
    sources: List<SourceRef>,
    title: String = "来源与证据等级",
    initiallyExpanded: Boolean = false,
) {
    if (sources.isEmpty()) return
    val c = EditorialThemeColors
    val context = LocalContext.current
    var expanded by remember { mutableStateOf(initiallyExpanded) }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        color = c.sheet,
        shape = RoundedCornerShape(4.dp),
        border = BorderStroke(1.dp, c.rule),
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { expanded = !expanded }
                    .padding(horizontal = 14.dp, vertical = 11.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "$title（${sources.size}）",
                    style = MaterialTheme.typography.titleSmall,
                    color = c.ink,
                    modifier = Modifier.weight(1f),
                )
                Icon(
                    imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                    contentDescription = null,
                    tint = c.muted,
                )
            }
            if (expanded) {
                HorizontalDivider(color = c.rule)
                sources.forEachIndexed { idx, src ->
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable(enabled = src.url.startsWith("http")) {
                                openExternalUrl(context, src.url)
                            }
                            .padding(horizontal = 14.dp, vertical = 10.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            EvidenceLevelBadge(src.level)
                            Spacer(Modifier.weight(1f))
                            if (src.url.startsWith("http")) {
                                Icon(
                                    imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                                    contentDescription = "打开原文",
                                    tint = c.accent,
                                    modifier = Modifier.size(14.dp),
                                )
                            }
                        }
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "${idx + 1}. ${src.label.ifBlank { src.url }}",
                            style = MaterialTheme.typography.bodySmall,
                            color = c.ink2,
                        )
                    }
                    if (idx < sources.lastIndex) {
                        HorizontalDivider(color = c.rule.copy(alpha = 0.6f))
                    }
                }
            }
        }
    }
}
