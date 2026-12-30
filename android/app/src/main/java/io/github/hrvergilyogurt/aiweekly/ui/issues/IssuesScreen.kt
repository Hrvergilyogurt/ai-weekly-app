package io.github.hrvergilyogurt.aiweekly.ui.issues

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.SubcomposeAsyncImage
import io.github.hrvergilyogurt.aiweekly.BlobImageRequest
import io.github.hrvergilyogurt.aiweekly.data.model.IssuePayload
import io.github.hrvergilyogurt.aiweekly.data.model.IssueSummary
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyDigest
import io.github.hrvergilyogurt.aiweekly.data.sync.AppContentSnapshot
import io.github.hrvergilyogurt.aiweekly.data.sync.FeedSyncRepository
import io.github.hrvergilyogurt.aiweekly.ui.components.formatBytes
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import kotlinx.coroutines.launch

@Composable
fun IssuesScreen(
    snapshot: AppContentSnapshot,
    repository: FeedSyncRepository,
    bookmarkedKeys: Set<String>,
    selectedIssueNo: Int?,
    onSelectIssueNo: (Int) -> Unit,
    onOpenFront: (Int) -> Unit,
    onOpenArticle: (Int, String) -> Unit,
    onOpenPdf: (IssueSummary) -> Unit,
) {
    val c = EditorialThemeColors
    val scope = rememberCoroutineScope()

    if (snapshot.issues.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize().background(c.paper), contentAlignment = Alignment.Center) {
            Text("暂无周刊数据", color = c.muted)
        }
        return
    }

    val activeIssue = snapshot.issues.firstOrNull { it.no == selectedIssueNo } ?: snapshot.issues.first()
    var payload by remember(activeIssue.no) { mutableStateOf(snapshot.cachedIssuePayloads[activeIssue.no]) }
    var loadingPayload by remember(activeIssue.no) { mutableStateOf(false) }
    var loadError by remember(activeIssue.no) { mutableStateOf<String?>(null) }

    var downloadingAll by remember(activeIssue.no) { mutableStateOf(false) }
    var downloadProgress by remember(activeIssue.no) { mutableFloatStateOf(0f) }
    var downloadStatus by remember(activeIssue.no) { mutableStateOf("") }
    var pdfCached by remember(activeIssue.no) {
        mutableStateOf(activeIssue.pdf?.let { repository.pdfCache.isCached(it) } ?: false)
    }
    var showWeeklyDigest by remember(activeIssue.no) { mutableStateOf(false) }

    LaunchedEffect(activeIssue.no, snapshot.cachedIssuePayloads[activeIssue.no]) {
        val cached = snapshot.cachedIssuePayloads[activeIssue.no]
        if (cached != null) {
            payload = cached
            loadError = null
        } else {
            loadingPayload = true
            loadError = null
            repository.getOrFetchIssuePayload(activeIssue)
                .onSuccess { payload = it }
                .onFailure { loadError = it.message ?: "正文加载失败" }
            loadingPayload = false
        }
        pdfCached = activeIssue.pdf?.let { repository.pdfCache.isCached(it) } ?: false
    }

    val weeklyForIssue: WeeklyDigest? = remember(snapshot.weekly, activeIssue.no, activeIssue.day) {
        snapshot.weekly.firstOrNull { it.no == activeIssue.no }
            ?: snapshot.weekly.firstOrNull { it.day == activeIssue.day }
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(c.paper),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        // 往期书架选择器
        item {
            LazyRow(
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(snapshot.issues, key = { it.no }) { issue ->
                    val selected = issue.no == activeIssue.no
                    val cachedLocal = repository.isIssueJsonCached(issue)
                    FilterChip(
                        selected = selected,
                        onClick = { onSelectIssueNo(issue.no) },
                        label = {
                            Text(
                                text = "第 ${issue.no.toString().padStart(2, '0')} 期" + if (cachedLocal) "" else " · 在线",
                                style = MaterialTheme.typography.labelMedium,
                            )
                        },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = c.band,
                            selectedLabelColor = c.bandFg,
                            containerColor = c.sheet,
                            labelColor = c.ink2,
                        ),
                        border = FilterChipDefaults.filterChipBorder(
                            enabled = true,
                            selected = selected,
                            borderColor = c.rule,
                            selectedBorderColor = c.band,
                        ),
                    )
                }
            }
        }

        // 本期封面卡片
        item {
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp),
                color = c.sheet,
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.rule),
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(14.dp),
                        verticalAlignment = Alignment.Top,
                    ) {
                        // 封面插画
                        activeIssue.coverArt?.let { art ->
                            Box(
                                modifier = Modifier
                                    .width(106.dp)
                                    .height(142.dp)
                                    .clip(RoundedCornerShape(3.dp))
                                    .background(Color(0xFFF9F4EC))
                                    .padding(3.dp)
                            ) {
                                SubcomposeAsyncImage(
                                    model = BlobImageRequest(art.url.ifBlank { art.file }),
                                    contentDescription = art.alt,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize(),
                                )
                            }
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "第 ${activeIssue.no.toString().padStart(2, '0')} 期 · ${activeIssue.dateLabel.ifBlank { activeIssue.day }}",
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                            )
                            Spacer(Modifier.height(6.dp))
                            Text(
                                text = activeIssue.theme,
                                style = MaterialTheme.typography.headlineSmall.copy(lineHeight = 25.sp),
                                color = c.ink,
                            )
                            if (activeIssue.asOf.isNotBlank()) {
                                Spacer(Modifier.height(6.dp))
                                Text(
                                    text = "截至：${activeIssue.asOf}",
                                    style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp),
                                    color = c.muted,
                                )
                            }
                            activeIssue.pdf?.let { pdf ->
                                Spacer(Modifier.height(6.dp))
                                Text(
                                    text = "A4 原版 ${pdf.pages} 页 · ${formatBytes(pdf.sizeBytes)}" +
                                        if (pdfCached) " · 已离线" else "",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (pdfCached) c.ok else c.muted,
                                )
                            }
                        }
                    }

                    Spacer(Modifier.height(12.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Button(
                            onClick = { onOpenFront(activeIssue.no) },
                            enabled = payload?.front != null,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(4.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = c.accent),
                        ) {
                            Icon(Icons.Default.MenuBook, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(5.dp))
                            Text("卷首语", maxLines = 1)
                        }
                        if (activeIssue.pdf != null) {
                            OutlinedButton(
                                onClick = { onOpenPdf(activeIssue) },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(4.dp),
                                border = BorderStroke(1.dp, c.accent),
                            ) {
                                Icon(
                                    Icons.Default.PictureAsPdf,
                                    contentDescription = null,
                                    tint = c.accent,
                                    modifier = Modifier.size(16.dp),
                                )
                                Spacer(Modifier.width(5.dp))
                                Text("阅读 PDF", color = c.accent, maxLines = 1)
                            }
                        }
                    }

                    Spacer(Modifier.height(8.dp))
                    if (downloadingAll) {
                        LinearProgressIndicator(
                            progress = { downloadProgress },
                            modifier = Modifier.fillMaxWidth(),
                            color = c.accent,
                            trackColor = c.accentSoft,
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(downloadStatus, style = MaterialTheme.typography.bodySmall, color = c.muted)
                    } else {
                        val fullyOffline = repository.isIssueJsonCached(activeIssue) && pdfCached
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(4.dp))
                                .background(if (fullyOffline) c.okSoft else c.paper)
                                .clickable(enabled = !downloadingAll && !fullyOffline) {
                                    downloadingAll = true
                                    scope.launch {
                                        repository.downloadEntireIssueOffline(activeIssue, includePdf = true) { p, msg ->
                                            downloadProgress = p
                                            downloadStatus = msg
                                        }.onSuccess {
                                            pdfCached = activeIssue.pdf?.let { repository.pdfCache.isCached(it) } ?: false
                                            downloadStatus = "整期已离线缓存"
                                        }.onFailure {
                                            downloadStatus = it.message ?: "缓存失败"
                                        }
                                        downloadingAll = false
                                    }
                                }
                                .padding(horizontal = 12.dp, vertical = 9.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            Icon(
                                imageVector = if (fullyOffline) Icons.Default.CheckCircle else Icons.Default.Download,
                                contentDescription = null,
                                tint = if (fullyOffline) c.ok else c.accent,
                                modifier = Modifier.size(16.dp),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(
                                text = if (fullyOffline) "整期全文、图表与 PDF 已离线就绪" else "一键离线整期（含全文、图表与 PDF）",
                                style = MaterialTheme.typography.labelMedium,
                                color = if (fullyOffline) c.ok else c.accent,
                            )
                        }
                        if (downloadStatus.isNotBlank() && !fullyOffline) {
                            Text(
                                text = downloadStatus,
                                style = MaterialTheme.typography.bodySmall,
                                color = c.alert,
                                modifier = Modifier.padding(top = 4.dp),
                            )
                        }
                    }
                }
            }
        }

        // 周度全景与四维泡沫温度计
        if (weeklyForIssue != null) {
            item {
                WeeklyDigestAccordion(
                    digest = weeklyForIssue,
                    expanded = showWeeklyDigest,
                    onToggle = { showWeeklyDigest = !showWeeklyDigest },
                )
            }
        }

        // 目录状态 / 文章列表
        when {
            loadingPayload -> {
                item {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(32.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            CircularProgressIndicator(color = c.accent)
                            Spacer(Modifier.height(10.dp))
                            Text("正在加载第 ${activeIssue.no} 期目录与全文…", style = MaterialTheme.typography.bodySmall, color = c.muted)
                        }
                    }
                }
            }
            loadError != null -> {
                item {
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp),
                        color = c.alertSoft,
                        shape = RoundedCornerShape(4.dp),
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text("无法加载本期正文：$loadError", style = MaterialTheme.typography.bodySmall, color = c.alert)
                            Spacer(Modifier.height(6.dp))
                            Text(
                                text = "点击重试",
                                style = MaterialTheme.typography.labelLarge,
                                color = c.accent,
                                modifier = Modifier.clickable {
                                    loadingPayload = true
                                    loadError = null
                                    scope.launch {
                                        repository.getOrFetchIssuePayload(activeIssue)
                                            .onSuccess { payload = it }
                                            .onFailure { loadError = it.message ?: "加载失败" }
                                        loadingPayload = false
                                    }
                                },
                            )
                        }
                    }
                }
            }
            payload != null -> {
                val p: IssuePayload = payload!!
                item {
                    Text(
                        text = "本期目录（${p.articles.size} 篇）",
                        style = MaterialTheme.typography.titleSmall,
                        color = c.muted,
                        modifier = Modifier.padding(start = 14.dp, end = 14.dp, top = 4.dp),
                    )
                }
                val grouped = p.articles.groupBy { it.displaySection }
                grouped.forEach { (section, articles) ->
                    item(key = "sec-${activeIssue.no}-$section") {
                        Text(
                            text = section,
                            style = MaterialTheme.typography.labelSmall,
                            color = c.accent,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(start = 14.dp, end = 14.dp, top = 6.dp),
                        )
                    }
                    items(articles, key = { "art-${activeIssue.no}-${it.stableId}" }) { art ->
                        val bmKey = "issue:${activeIssue.no}:${art.stableId}"
                        val isSaved = bookmarkedKeys.contains(bmKey)
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp)
                                .clickable { onOpenArticle(activeIssue.no, art.stableId) },
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(14.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = art.kicker.ifBlank { art.displaySection },
                                        style = MaterialTheme.typography.labelSmall,
                                        color = c.muted,
                                        modifier = Modifier.weight(1f),
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                    if (art.displayMinutes > 0) {
                                        Text(
                                            text = "约 ${art.displayMinutes} 分钟",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = c.muted,
                                        )
                                    }
                                    if (isSaved) {
                                        Spacer(Modifier.width(6.dp))
                                        Icon(
                                            imageVector = Icons.Default.Bookmark,
                                            contentDescription = "已收藏",
                                            tint = c.accent,
                                            modifier = Modifier.size(14.dp),
                                        )
                                    }
                                }
                                Spacer(Modifier.height(5.dp))
                                Text(
                                    text = art.title,
                                    style = MaterialTheme.typography.titleMedium.copy(fontSize = 16.5.sp),
                                    color = c.ink,
                                )
                                if (art.displayDeck.isNotBlank()) {
                                    Spacer(Modifier.height(4.dp))
                                    Text(
                                        text = art.displayDeck,
                                        style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                                        color = c.ink2,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun WeeklyDigestAccordion(
    digest: WeeklyDigest,
    expanded: Boolean,
    onToggle: () -> Unit,
) {
    val c = EditorialThemeColors
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 14.dp),
        color = c.sheet,
        shape = RoundedCornerShape(4.dp),
        border = BorderStroke(1.dp, c.rule),
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(onClick = onToggle)
                    .padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "本周全景与四维温度计",
                        style = MaterialTheme.typography.titleSmall,
                        color = c.ink,
                    )
                    if (digest.range.isNotBlank()) {
                        Text(
                            text = "统计区间：${digest.range}",
                            style = MaterialTheme.typography.labelSmall,
                            color = c.muted,
                        )
                    }
                }
                Icon(
                    imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                    contentDescription = null,
                    tint = c.muted,
                )
            }
            if (expanded) {
                HorizontalDivider(color = c.rule)
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    digest.bubble?.dims?.forEach { dim ->
                        val (bg, fg) = when {
                            dim.status.contains("热") || dim.status.contains("警") || dim.status.contains("高") ->
                                c.alertSoft to c.alert
                            dim.status.contains("冷") || dim.status.contains("稳") || dim.status.contains("低") ->
                                c.okSoft to c.ok
                            else -> c.watchSoft to c.watch
                        }
                        Surface(
                            color = c.paper,
                            shape = RoundedCornerShape(3.dp),
                            border = BorderStroke(0.5.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(10.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Text(dim.name, style = MaterialTheme.typography.titleSmall, color = c.ink)
                                    Box(
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(3.dp))
                                            .background(bg)
                                            .padding(horizontal = 6.dp, vertical = 2.dp)
                                    ) {
                                        Text(dim.status, style = MaterialTheme.typography.labelSmall, color = fg)
                                    }
                                }
                                if (dim.key.isNotBlank()) {
                                    Text(dim.key, style = MaterialTheme.typography.labelSmall, color = c.accent, modifier = Modifier.padding(top = 3.dp))
                                }
                                if (dim.text.isNotBlank()) {
                                    Text(dim.text, style = MaterialTheme.typography.bodySmall, color = c.ink2, modifier = Modifier.padding(top = 3.dp))
                                }
                            }
                        }
                    }

                    if (digest.ahead.isNotEmpty()) {
                        Text("下周前瞻", style = MaterialTheme.typography.labelSmall, color = c.accent, fontWeight = FontWeight.Bold)
                        digest.ahead.forEach { a ->
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(a.date, style = MaterialTheme.typography.labelSmall, color = c.accent, modifier = Modifier.width(44.dp))
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(a.event, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, color = c.ink)
                                    if (a.watch.isNotBlank()) {
                                        Text(a.watch, style = MaterialTheme.typography.bodySmall, color = c.muted)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
