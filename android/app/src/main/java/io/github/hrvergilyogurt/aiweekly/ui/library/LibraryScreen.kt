package io.github.hrvergilyogurt.aiweekly.ui.library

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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.TabRowDefaults.SecondaryIndicator
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import io.github.hrvergilyogurt.aiweekly.BuildConfig
import io.github.hrvergilyogurt.aiweekly.data.prefs.BookmarkEntry
import io.github.hrvergilyogurt.aiweekly.data.prefs.ReadingProgress
import io.github.hrvergilyogurt.aiweekly.data.prefs.ThemeMode
import io.github.hrvergilyogurt.aiweekly.data.prefs.UserLibraryState
import io.github.hrvergilyogurt.aiweekly.data.sync.AppContentSnapshot
import io.github.hrvergilyogurt.aiweekly.data.sync.FeedSyncRepository
import io.github.hrvergilyogurt.aiweekly.data.sync.SearchHit
import io.github.hrvergilyogurt.aiweekly.ui.components.formatBytes
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun LibraryScreen(
    snapshot: AppContentSnapshot,
    repository: FeedSyncRepository,
    libraryState: UserLibraryState,
    isSyncing: Boolean,
    syncMessage: String,
    onSyncNow: () -> Unit,
    onOpenSearch: () -> Unit,
    onOpenBookmark: (BookmarkEntry) -> Unit,
    onRemoveBookmark: (BookmarkEntry) -> Unit,
    onOpenHistory: (ReadingProgress) -> Unit,
    onClearHistory: () -> Unit,
    onThemeChange: (ThemeMode) -> Unit,
    onFontScaleChange: (Float) -> Unit,
    onSerifToggle: (Boolean) -> Unit,
) {
    val c = EditorialThemeColors
    val scope = rememberCoroutineScope()
    var subTab by rememberSaveable { mutableIntStateOf(0) }
    var storageTick by remember { mutableIntStateOf(0) }

    val mirrorBytes = remember(storageTick, snapshot.manifest.rev) { repository.mirrorSizeBytes() }
    val pdfBytes = remember(storageTick) { repository.pdfCache.cachedSizeBytes() }

    Column(modifier = Modifier.fillMaxSize().background(c.paper)) {
        TabRow(
            selectedTabIndex = subTab,
            containerColor = c.sheet,
            contentColor = c.accent,
            indicator = { positions ->
                SecondaryIndicator(
                    modifier = Modifier.tabIndicatorOffset(positions[subTab]),
                    height = 2.5.dp,
                    color = c.accent,
                )
            },
            divider = { HorizontalDivider(color = c.rule) },
        ) {
            listOf("收藏 (${libraryState.bookmarks.size})", "最近阅读", "离线与设置").forEachIndexed { idx, label ->
                Tab(
                    selected = subTab == idx,
                    onClick = { subTab = idx },
                    text = {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelLarge.copy(fontSize = 12.5.sp),
                            color = if (subTab == idx) c.accent else c.muted,
                            maxLines = 1,
                        )
                    },
                )
            }
        }

        when (subTab) {
            0 -> {
                if (libraryState.bookmarks.isEmpty()) {
                    EmptyPlaceholder(
                        icon = Icons.Default.Bookmark,
                        message = "还没有收藏文章。在阅读器右上角点击书签即可离线保存。",
                        actionLabel = "全文检索",
                        onAction = onOpenSearch,
                    )
                } else {
                    LazyColumn(
                        contentPadding = PaddingValues(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        items(libraryState.bookmarks, key = { it.key }) { bm ->
                            Surface(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onOpenBookmark(bm) },
                                color = c.sheet,
                                shape = RoundedCornerShape(4.dp),
                                border = BorderStroke(1.dp, c.rule),
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = listOfNotNull(
                                                bm.issueNo?.let { "第 ${it.toString().padStart(2, '0')} 期" },
                                                bm.section,
                                            ).joinToString(" · "),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = c.accent,
                                        )
                                        Spacer(Modifier.height(4.dp))
                                        Text(bm.title, style = MaterialTheme.typography.titleMedium, color = c.ink)
                                    }
                                    IconButton(onClick = { onRemoveBookmark(bm) }) {
                                        Icon(Icons.Default.DeleteOutline, contentDescription = "移除收藏", tint = c.muted)
                                    }
                                }
                            }
                        }
                    }
                }
            }
            1 -> {
                val history = libraryState.progress.values.sortedByDescending { it.updatedAt }
                if (history.isEmpty()) {
                    EmptyPlaceholder(
                        icon = Icons.Default.History,
                        message = "暂无阅读记录，打开任意周刊或特报后会自动记录进度。",
                    )
                } else {
                    LazyColumn(
                        contentPadding = PaddingValues(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        item {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text("最近阅读（${history.size}）", style = MaterialTheme.typography.titleSmall, color = c.muted)
                                Text(
                                    text = "清空记录",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.alert,
                                    modifier = Modifier.clickable(onClick = onClearHistory),
                                )
                            }
                        }
                        items(history, key = { it.key }) { item ->
                            Surface(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onOpenHistory(item) },
                                color = c.sheet,
                                shape = RoundedCornerShape(4.dp),
                                border = BorderStroke(1.dp, c.rule),
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = item.section,
                                            style = MaterialTheme.typography.labelSmall,
                                            color = c.accent,
                                        )
                                        Spacer(Modifier.height(3.dp))
                                        Text(item.title, style = MaterialTheme.typography.titleSmall, color = c.ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                    }
                                    Spacer(Modifier.width(8.dp))
                                    Text(
                                        text = "${item.percent}%",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = c.muted,
                                    )
                                }
                            }
                        }
                    }
                }
            }
            else -> {
                LazyColumn(
                    contentPadding = PaddingValues(14.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    // 数据版本与同步状态
                    item {
                        Surface(
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("数据同步与版本", style = MaterialTheme.typography.titleSmall, color = c.ink)
                                Text(
                                    text = "客户端版本：v${BuildConfig.VERSION_NAME}（${BuildConfig.APPLICATION_ID}）",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = c.ink2,
                                )
                                Text(
                                    text = "最新简报：${snapshot.manifest.latest.ifBlank { "未知" }} · 数据指纹：${snapshot.manifest.rev.ifBlank { "-" }}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.muted,
                                )
                                if (libraryState.lastSyncEpochMs > 0L) {
                                    val fmt = remember { SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.CHINA) }
                                    Text(
                                        text = "上次同步：${fmt.format(Date(libraryState.lastSyncEpochMs))}",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = c.muted,
                                    )
                                }
                                if (syncMessage.isNotBlank()) {
                                    Text(syncMessage, style = MaterialTheme.typography.bodySmall, color = c.accent)
                                }
                                Button(
                                    onClick = onSyncNow,
                                    enabled = !isSyncing,
                                    modifier = Modifier.fillMaxWidth(),
                                    shape = RoundedCornerShape(4.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = c.accent),
                                ) {
                                    Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text(if (isSyncing) "正在检查增量更新…" else "立即同步最新内容")
                                }
                            }
                        }
                    }

                    // 离线存储管理
                    item {
                        Surface(
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("离线缓存与存储", style = MaterialTheme.typography.titleSmall, color = c.ink)
                                Text(
                                    text = "已内置出厂种子：60 期简报、最新正刊、32 篇特报、382 家独角兽与 4 大交互专区（飞行模式可直读）。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = c.muted,
                                )
                                Text(
                                    text = "增量更新缓存：${formatBytes(mirrorBytes)} · 已缓存 PDF：${formatBytes(pdfBytes)}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.ink2,
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    OutlinedButton(
                                        onClick = {
                                            repository.pdfCache.clearAll()
                                            storageTick++
                                        },
                                        modifier = Modifier.weight(1f),
                                        shape = RoundedCornerShape(4.dp),
                                    ) {
                                        Text("清理 PDF 缓存", fontSize = 12.5.sp)
                                    }
                                    OutlinedButton(
                                        onClick = {
                                            scope.launch {
                                                repository.clearMirrorCache()
                                                repository.loadLocalSnapshot()
                                                storageTick++
                                            }
                                        },
                                        modifier = Modifier.weight(1f),
                                        shape = RoundedCornerShape(4.dp),
                                    ) {
                                        Text("重置增量缓存", fontSize = 12.5.sp)
                                    }
                                }
                            }
                        }
                    }

                    // 每期 PDF 快捷管理
                    item {
                        Surface(
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("各期 A4 杂志 PDF 缓存", style = MaterialTheme.typography.titleSmall, color = c.ink)
                                snapshot.issues.forEachIndexed { idx, issue ->
                                    val pdf = issue.pdf ?: return@forEachIndexed
                                    val cached = remember(storageTick, issue.no) { repository.pdfCache.isCached(pdf) }
                                    Row(
                                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = "第 ${issue.no.toString().padStart(2, '0')} 期（${pdf.pages} 页）",
                                                style = MaterialTheme.typography.bodySmall,
                                                fontWeight = FontWeight.SemiBold,
                                                color = c.ink,
                                            )
                                            Text(
                                                text = "${formatBytes(pdf.sizeBytes)} · " + if (cached) "已离线" else "未下载",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = if (cached) c.ok else c.muted,
                                            )
                                        }
                                        if (cached) {
                                            IconButton(onClick = {
                                                repository.pdfCache.delete(pdf)
                                                storageTick++
                                            }) {
                                                Icon(Icons.Default.DeleteOutline, contentDescription = "删除", tint = c.muted, modifier = Modifier.size(18.dp))
                                            }
                                        } else {
                                            IconButton(onClick = {
                                                scope.launch {
                                                    repository.pdfCache.ensureDownloaded(pdf)
                                                    storageTick++
                                                }
                                            }) {
                                                Icon(Icons.Default.Download, contentDescription = "下载", tint = c.accent, modifier = Modifier.size(18.dp))
                                            }
                                        }
                                    }
                                    if (idx < snapshot.issues.lastIndex) {
                                        HorizontalDivider(color = c.rule.copy(alpha = 0.5f))
                                    }
                                }
                            }
                        }
                    }

                    // 主题与阅读偏好
                    item {
                        Surface(
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                Text("阅读与显示偏好", style = MaterialTheme.typography.titleSmall, color = c.ink)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    listOf(
                                        ThemeMode.SYSTEM to "跟随系统",
                                        ThemeMode.LIGHT to "浅色纸张",
                                        ThemeMode.DARK to "深色护眼",
                                    ).forEach { (m, label) ->
                                        FilterChip(
                                            selected = libraryState.themeMode == m,
                                            onClick = { onThemeChange(m) },
                                            label = { Text(label) },
                                        )
                                    }
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    listOf(0.95f to "标准", 1.08f to "偏大", 1.2f to "大号", 1.32f to "特大").forEach { (s, label) ->
                                        FilterChip(
                                            selected = kotlin.math.abs(libraryState.fontScale - s) < 0.04f,
                                            onClick = { onFontScaleChange(s) },
                                            label = { Text(label) },
                                        )
                                    }
                                }
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Text("正文使用衬线体", style = MaterialTheme.typography.bodyMedium, color = c.ink)
                                    Switch(checked = libraryState.useSerifBody, onCheckedChange = onSerifToggle)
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
private fun EmptyPlaceholder(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    message: String,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
) {
    val c = EditorialThemeColors
    Column(
        modifier = Modifier.fillMaxSize().padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(icon, contentDescription = null, tint = c.muted, modifier = Modifier.size(40.dp))
        Spacer(Modifier.height(10.dp))
        Text(message, style = MaterialTheme.typography.bodySmall, color = c.muted)
        if (actionLabel != null && onAction != null) {
            Spacer(Modifier.height(14.dp))
            OutlinedButton(onClick = onAction, shape = RoundedCornerShape(4.dp)) {
                Text(actionLabel)
            }
        }
    }
}

@Composable
fun GlobalSearchDialog(
    repository: FeedSyncRepository,
    onDismiss: () -> Unit,
    onSelectHit: (SearchHit) -> Unit,
) {
    val c = EditorialThemeColors
    var query by remember { mutableStateOf("") }
    val hits = remember(query) {
        if (query.trim().length < 2) emptyList() else repository.search(query, limit = 60)
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier.fillMaxSize(),
            color = c.paper,
        ) {
            Column(modifier = Modifier.fillMaxSize().statusBarsPadding()) {
                Surface(color = c.sheet, shadowElevation = 1.dp) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        OutlinedTextField(
                            value = query,
                            onValueChange = { query = it },
                            placeholder = { Text("搜索简报、周刊、特报、独角兽或追踪器…", style = MaterialTheme.typography.bodySmall) },
                            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, modifier = Modifier.size(18.dp)) },
                            trailingIcon = {
                                if (query.isNotEmpty()) {
                                    IconButton(onClick = { query = "" }) {
                                        Icon(Icons.Default.Clear, contentDescription = "清除", modifier = Modifier.size(18.dp))
                                    }
                                }
                            },
                            singleLine = true,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(4.dp),
                        )
                        IconButton(onClick = onDismiss) {
                            Icon(Icons.Default.Close, contentDescription = "关闭", tint = c.ink)
                        }
                    }
                }

                when {
                    query.trim().length < 2 -> {
                        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            Text("输入至少 2 个字开始跨库离线检索", style = MaterialTheme.typography.bodySmall, color = c.muted)
                        }
                    }
                    hits.isEmpty() -> {
                        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            Text("未找到与「$query」匹配的内容", style = MaterialTheme.typography.bodySmall, color = c.muted)
                        }
                    }
                    else -> {
                        LazyColumn(
                            contentPadding = PaddingValues(14.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            item {
                                Text(
                                    text = "共匹配 ${hits.size} 条结果",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.muted,
                                )
                            }
                            items(hits, key = { it.id }) { hit ->
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable {
                                            onSelectHit(hit)
                                            onDismiss()
                                        },
                                    color = c.sheet,
                                    shape = RoundedCornerShape(4.dp),
                                    border = BorderStroke(1.dp, c.rule),
                                ) {
                                    Column(modifier = Modifier.padding(12.dp)) {
                                        Box(
                                            modifier = Modifier
                                                .clip(RoundedCornerShape(3.dp))
                                                .background(c.accentSoft)
                                                .padding(horizontal = 6.dp, vertical = 2.dp)
                                        ) {
                                            Text(
                                                text = hit.category,
                                                style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.sp),
                                                color = c.accent,
                                            )
                                        }
                                        Spacer(Modifier.height(4.dp))
                                        Text(hit.title, style = MaterialTheme.typography.titleSmall, color = c.ink)
                                        if (hit.subtitle.isNotBlank()) {
                                            Spacer(Modifier.height(3.dp))
                                            Text(
                                                text = hit.subtitle,
                                                style = MaterialTheme.typography.bodySmall,
                                                color = c.muted,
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
    }
}
