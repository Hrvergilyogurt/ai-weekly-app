package io.github.hrvergilyogurt.aiweekly.ui.reader

import android.content.Intent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.FormatSize
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.hrvergilyogurt.aiweekly.BuildConfig
import io.github.hrvergilyogurt.aiweekly.data.model.Article
import io.github.hrvergilyogurt.aiweekly.data.model.ArticleBlock
import io.github.hrvergilyogurt.aiweekly.data.model.anchorFiguresToBlocks
import io.github.hrvergilyogurt.aiweekly.data.prefs.BookmarkEntry
import io.github.hrvergilyogurt.aiweekly.data.prefs.ReadingProgress
import io.github.hrvergilyogurt.aiweekly.data.prefs.ThemeMode
import io.github.hrvergilyogurt.aiweekly.data.prefs.UserLibraryState
import io.github.hrvergilyogurt.aiweekly.ui.components.RichEditorialText
import io.github.hrvergilyogurt.aiweekly.ui.components.SourceListSection
import io.github.hrvergilyogurt.aiweekly.ui.components.SvgChartCard
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialSansFamily
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialSerifFamily
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ArticleReaderScreen(
    article: Article,
    bookmarkKey: String,
    bookmarkKind: String,
    issueNo: Int?,
    libraryState: UserLibraryState,
    onBack: () -> Unit,
    onToggleBookmark: (BookmarkEntry) -> Unit,
    onSaveProgress: (ReadingProgress) -> Unit,
    onThemeChange: (ThemeMode) -> Unit,
    onFontScaleChange: (Float) -> Unit,
    onSerifToggle: (Boolean) -> Unit,
    prevTitle: String? = null,
    nextTitle: String? = null,
    onPrevClick: (() -> Unit)? = null,
    onNextClick: (() -> Unit)? = null,
) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    val isBookmarked = libraryState.bookmarks.any { it.key == bookmarkKey }
    var showTypeSheet by remember { mutableStateOf(false) }

    val anchored = remember(article.stableId, article.body, article.figures) {
        anchorFiguresToBlocks(article.parsedBlocks, article.figures)
    }

    val initialIndex = remember(bookmarkKey) {
        libraryState.progress[bookmarkKey]?.firstItemIndex ?: 0
    }
    val listState = rememberLazyListState(initialFirstVisibleItemIndex = initialIndex)

    // 持久化阅读进度
    LaunchedEffect(listState, bookmarkKey) {
        snapshotFlow { listState.firstVisibleItemIndex to listState.layoutInfo.totalItemsCount }
            .map { (idx, total) ->
                val pct = if (total <= 1) 0 else ((idx.toFloat() / (total - 1).toFloat()) * 100).toInt().coerceIn(0, 100)
                idx to pct
            }
            .distinctUntilChanged()
            .collect { (idx, pct) ->
                onSaveProgress(
                    ReadingProgress(
                        key = bookmarkKey,
                        title = article.title,
                        section = article.displaySection,
                        kind = bookmarkKind,
                        issueNo = issueNo,
                        targetId = article.stableId,
                        firstItemIndex = idx,
                        percent = pct,
                    )
                )
            }
    }

    DisposableEffect(Unit) {
        onDispose {}
    }

    val bodyFont = if (libraryState.useSerifBody) EditorialSerifFamily else EditorialSansFamily
    val scale = libraryState.fontScale

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(c.paper)
    ) {
        // 顶部阅读工具栏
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
                Text(
                    text = article.displaySection,
                    style = MaterialTheme.typography.titleSmall,
                    color = c.bandFg,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                IconButton(onClick = { showTypeSheet = true }) {
                    Icon(Icons.Default.FormatSize, contentDescription = "排版设置", tint = c.bandFg)
                }
                IconButton(
                    onClick = {
                        onToggleBookmark(
                            BookmarkEntry(
                                key = bookmarkKey,
                                kind = bookmarkKind,
                                issueNo = issueNo,
                                targetId = article.stableId,
                                title = article.title,
                                section = article.displaySection,
                            )
                        )
                    }
                ) {
                    Icon(
                        imageVector = if (isBookmarked) Icons.Default.Bookmark else Icons.Default.BookmarkBorder,
                        contentDescription = if (isBookmarked) "取消收藏" else "收藏",
                        tint = if (isBookmarked) c.marker else c.bandFg,
                    )
                }
                IconButton(
                    onClick = {
                        val shareUrl = if (bookmarkKind == "special") {
                            "${BuildConfig.FEED_BASE_URL}/#special/${article.stableId}"
                        } else {
                            BuildConfig.FEED_BASE_URL
                        }
                        val shareText = buildString {
                            append("《").append(article.title).append("》\n")
                            if (article.displayDeck.isNotBlank()) {
                                append(article.displayDeck.take(140)).append("\n")
                            }
                            append("来源：AI商业周刊 ").append(shareUrl)
                        }
                        context.startActivity(
                            Intent.createChooser(
                                Intent(Intent.ACTION_SEND).apply {
                                    type = "text/plain"
                                    putExtra(Intent.EXTRA_TEXT, shareText)
                                },
                                "分享文章",
                            )
                        )
                    }
                ) {
                    Icon(Icons.Default.Share, contentDescription = "分享", tint = c.bandFg)
                }
            }
        }

        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(horizontal = 18.dp, vertical = 18.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            // 文章抬头
            item(key = "header") {
                Column(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (article.kicker.isNotBlank()) {
                            Text(
                                text = article.kicker,
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                        if (article.issueLabel.isNotBlank()) {
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(3.dp))
                                    .background(c.accentSoft)
                                    .padding(horizontal = 6.dp, vertical = 2.dp)
                            ) {
                                Text(
                                    text = article.issueLabel,
                                    style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.5.sp),
                                    color = c.accent,
                                )
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = article.title,
                        style = MaterialTheme.typography.headlineLarge.copy(
                            fontSize = (24f * scale.coerceAtMost(1.22f)).sp,
                            lineHeight = (33f * scale.coerceAtMost(1.22f)).sp,
                        ),
                        color = c.ink,
                    )
                    if (article.displayDeck.isNotBlank()) {
                        Spacer(Modifier.height(10.dp))
                        Row(modifier = Modifier.fillMaxWidth()) {
                            Box(
                                modifier = Modifier
                                    .width(3.dp)
                                    .height(52.dp)
                                    .background(c.accent)
                            )
                            Spacer(Modifier.width(10.dp))
                            Text(
                                text = article.displayDeck,
                                style = MaterialTheme.typography.bodyMedium.copy(
                                    fontFamily = bodyFont,
                                    fontSize = (15f * scale).sp,
                                    lineHeight = (24f * scale).sp,
                                ),
                                color = c.ink2,
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    val metaParts = buildList {
                        if (article.displayAuthor.isNotBlank()) add(article.displayAuthor)
                        if (article.asOf.isNotBlank()) add("截至 ${article.asOf}")
                        else if (article.day.isNotBlank()) add(article.day)
                        if (article.displayMinutes > 0) add("约 ${article.displayMinutes} 分钟")
                    }
                    if (metaParts.isNotEmpty()) {
                        Text(
                            text = metaParts.joinToString(" · "),
                            style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.SansSerif),
                            color = c.muted,
                        )
                    }
                    if (article.module.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = "关联课程：${article.module}",
                            style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.SansSerif),
                            color = c.accent,
                        )
                    }
                    Spacer(Modifier.height(12.dp))
                    HorizontalDivider(color = c.rule)
                }
            }

            // 题图插画
            article.art?.takeIf { it.url.isNotBlank() || it.file.isNotBlank() }?.let { art ->
                item(key = "lead-art") {
                    SvgChartCard(
                        blobUrl = art.url.ifBlank { art.file },
                        title = "",
                        caption = listOf(art.caption, art.credit).filter { it.isNotBlank() }.joinToString(" · "),
                        alt = art.alt,
                    )
                }
            }

            // 正文 10 类结构化块 + 锚定 SVG 图表
            itemsIndexed(
                items = anchored.blocks,
                key = { idx, _ -> "blk-$idx" },
            ) { idx, block ->
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    RenderArticleBlock(block = block, bodyFont = bodyFont, scale = scale)
                    anchored.figuresAfterBlock[idx]?.forEach { fig ->
                        SvgChartCard(
                            blobUrl = fig.url.ifBlank { fig.file },
                            title = fig.title,
                            caption = fig.caption,
                            alt = fig.alt,
                        )
                    }
                }
            }

            // 未锚定到段落的尾部图表
            if (anchored.trailingFigures.isNotEmpty()) {
                itemsIndexed(anchored.trailingFigures, key = { idx, _ -> "tfig-$idx" }) { _, fig ->
                    SvgChartCard(
                        blobUrl = fig.url.ifBlank { fig.file },
                        title = fig.title,
                        caption = fig.caption,
                        alt = fig.alt,
                    )
                }
            }

            // 参考资料与证据等级
            if (article.sources.isNotEmpty()) {
                item(key = "sources") {
                    Spacer(Modifier.height(4.dp))
                    SourceListSection(sources = article.sources, initiallyExpanded = false)
                }
            }

            // 上一篇 / 下一篇
            if (onPrevClick != null || onNextClick != null) {
                item(key = "nav-footer") {
                    Spacer(Modifier.height(6.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        if (onPrevClick != null) {
                            OutlinedButton(
                                onClick = onPrevClick,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(4.dp),
                                border = BorderStroke(1.dp, c.rule),
                            ) {
                                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text(prevTitle?.take(10) ?: "上一篇", maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                        if (onNextClick != null) {
                            OutlinedButton(
                                onClick = onNextClick,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(4.dp),
                                border = BorderStroke(1.dp, c.accent),
                            ) {
                                Text(nextTitle?.take(10) ?: "下一篇", maxLines = 1, overflow = TextOverflow.Ellipsis, color = c.accent)
                                Spacer(Modifier.width(4.dp))
                                Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null, modifier = Modifier.size(16.dp), tint = c.accent)
                            }
                        }
                    }
                    Spacer(Modifier.height(20.dp))
                }
            }
        }
    }

    if (showTypeSheet) {
        ModalBottomSheet(
            onDismissRequest = { showTypeSheet = false },
            containerColor = c.sheet,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Text("阅读排版设置", style = MaterialTheme.typography.titleMedium, color = c.ink)

                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("纸张主题", style = MaterialTheme.typography.labelMedium, color = c.muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(
                            ThemeMode.SYSTEM to "跟随系统",
                            ThemeMode.LIGHT to "浅色纸张",
                            ThemeMode.DARK to "深色护眼",
                        ).forEach { (mode, label) ->
                            FilterChip(
                                selected = libraryState.themeMode == mode,
                                onClick = { onThemeChange(mode) },
                                label = { Text(label) },
                            )
                        }
                    }
                }

                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("正文字号", style = MaterialTheme.typography.labelMedium, color = c.muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(0.95f to "标准", 1.08f to "偏大", 1.2f to "大号", 1.32f to "特大").forEach { (s, label) ->
                            FilterChip(
                                selected = kotlin.math.abs(libraryState.fontScale - s) < 0.04f,
                                onClick = { onFontScaleChange(s) },
                                label = { Text(label) },
                            )
                        }
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column {
                        Text("衬线体正文排版", style = MaterialTheme.typography.titleSmall, color = c.ink)
                        Text("关闭时使用无衬线黑体", style = MaterialTheme.typography.bodySmall, color = c.muted)
                    }
                    Switch(
                        checked = libraryState.useSerifBody,
                        onCheckedChange = onSerifToggle,
                    )
                }

                Spacer(Modifier.height(16.dp))
            }
        }
    }
}

@Composable
private fun RenderArticleBlock(
    block: ArticleBlock,
    bodyFont: FontFamily,
    scale: Float,
) {
    val c = EditorialThemeColors
    val bodyStyle = MaterialTheme.typography.bodyLarge.copy(
        fontFamily = bodyFont,
        fontSize = (16f * scale).sp,
        lineHeight = (27f * scale).sp,
    )

    when (block) {
        is ArticleBlock.Paragraph -> {
            RichEditorialText(text = block.text, style = bodyStyle, color = c.ink2)
        }
        is ArticleBlock.Heading -> {
            Text(
                text = block.text,
                style = MaterialTheme.typography.headlineSmall.copy(
                    fontFamily = EditorialSerifFamily,
                    fontSize = (19.5f * scale.coerceAtMost(1.22f)).sp,
                    lineHeight = (28f * scale.coerceAtMost(1.22f)).sp,
                ),
                color = c.ink,
                modifier = Modifier.padding(top = 8.dp),
            )
        }
        is ArticleBlock.BulletList -> {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                block.items.forEach { entry ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text("•", style = bodyStyle, color = c.accent, fontWeight = FontWeight.Bold)
                        Column(modifier = Modifier.weight(1f)) {
                            if (entry.lead.isNotBlank()) {
                                Text(
                                    text = entry.lead,
                                    style = bodyStyle.copy(fontWeight = FontWeight.Bold),
                                    color = c.ink,
                                )
                            }
                            if (entry.detail.isNotBlank()) {
                                RichEditorialText(text = entry.detail, style = bodyStyle, color = c.ink2)
                            }
                        }
                    }
                }
            }
        }
        is ArticleBlock.DataTable -> {
            Surface(
                color = c.sheet,
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.rule),
            ) {
                Column(modifier = Modifier.fillMaxWidth()) {
                    if (block.caption.isNotBlank()) {
                        Text(
                            text = block.caption,
                            style = MaterialTheme.typography.titleSmall,
                            color = c.ink,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                        )
                        HorizontalDivider(color = c.rule)
                    }
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState())
                    ) {
                        Column {
                            val colCount = maxOf(block.headers.size, block.rows.maxOfOrNull { it.size } ?: 0)
                            val colWidth = if (colCount <= 3) 148.dp else 132.dp
                            if (block.headers.isNotEmpty()) {
                                Row(modifier = Modifier.background(c.band)) {
                                    block.headers.forEach { h ->
                                        Text(
                                            text = h,
                                            style = MaterialTheme.typography.labelMedium,
                                            color = c.bandFg,
                                            fontWeight = FontWeight.Bold,
                                            modifier = Modifier
                                                .width(colWidth)
                                                .padding(horizontal = 10.dp, vertical = 8.dp),
                                        )
                                    }
                                }
                            }
                            block.rows.forEachIndexed { rIdx, row ->
                                Row(
                                    modifier = Modifier.background(
                                        if (rIdx % 2 == 1) c.tableStripe else c.sheet
                                    )
                                ) {
                                    row.forEach { cell ->
                                        Text(
                                            text = cell,
                                            style = MaterialTheme.typography.bodySmall.copy(
                                                fontSize = 12.5.sp,
                                                lineHeight = 18.sp,
                                                fontFeatureSettings = "tnum",
                                            ),
                                            color = c.ink2,
                                            modifier = Modifier
                                                .width(colWidth)
                                                .padding(horizontal = 10.dp, vertical = 8.dp),
                                        )
                                    }
                                }
                                if (rIdx < block.rows.lastIndex) {
                                    HorizontalDivider(color = c.rule.copy(alpha = 0.5f))
                                }
                            }
                        }
                    }
                    if (block.note.isNotBlank()) {
                        HorizontalDivider(color = c.rule)
                        Text(
                            text = block.note,
                            style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp),
                            color = c.muted,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                        )
                    }
                }
            }
        }
        is ArticleBlock.DebateAsk -> {
            Surface(
                color = c.accentSoft.copy(alpha = 0.55f),
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.accent.copy(alpha = 0.4f)),
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = "思考与辩论",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.accent,
                        fontWeight = FontWeight.Bold,
                    )
                    if (block.question.isNotBlank()) {
                        Text(
                            text = "问：${block.question}",
                            style = bodyStyle.copy(fontWeight = FontWeight.Bold),
                            color = c.ink,
                        )
                    }
                    if (block.answer.isNotBlank()) {
                        RichEditorialText(text = "答：${block.answer}", style = bodyStyle, color = c.ink2)
                    }
                    if (block.prompt.isNotBlank()) {
                        RichEditorialText(text = block.prompt, style = bodyStyle, color = c.ink)
                    }
                }
            }
        }
        is ArticleBlock.StatsGrid -> {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                block.items.forEach { stat ->
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 12.dp)
                        ) {
                            Text(
                                text = stat.value,
                                style = MaterialTheme.typography.titleLarge.copy(
                                    fontFamily = EditorialSerifFamily,
                                    fontFeatureSettings = "tnum",
                                ),
                                color = c.accent,
                            )
                            if (stat.label.isNotBlank()) {
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    text = stat.label,
                                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 18.sp),
                                    color = c.ink2,
                                )
                            }
                        }
                    }
                }
            }
        }
        is ArticleBlock.FormulaBox -> {
            Surface(
                color = c.band,
                shape = RoundedCornerShape(4.dp),
            ) {
                Column(modifier = Modifier.fillMaxWidth().padding(14.dp)) {
                    Text(
                        text = block.formula,
                        style = MaterialTheme.typography.bodyMedium.copy(
                            fontFamily = FontFamily.Monospace,
                            fontWeight = FontWeight.SemiBold,
                            lineHeight = 23.sp,
                        ),
                        color = c.marker,
                    )
                    if (block.note.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = block.note,
                            style = MaterialTheme.typography.bodySmall,
                            color = c.bandMuted,
                        )
                    }
                }
            }
        }
        is ArticleBlock.StepsChain -> {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                block.items.forEachIndexed { idx, step ->
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth().padding(12.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(22.dp)
                                    .clip(RoundedCornerShape(11.dp))
                                    .background(c.accent),
                                contentAlignment = Alignment.Center,
                            ) {
                                Text(
                                    text = "${idx + 1}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.bandFg,
                                    fontWeight = FontWeight.Bold,
                                )
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                if (step.lead.isNotBlank()) {
                                    Text(step.lead, style = bodyStyle.copy(fontWeight = FontWeight.Bold), color = c.ink)
                                }
                                if (step.detail.isNotBlank()) {
                                    RichEditorialText(text = step.detail, style = bodyStyle, color = c.ink2)
                                }
                            }
                        }
                    }
                }
            }
        }
        is ArticleBlock.PullQuote -> {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(c.sheet, RoundedCornerShape(4.dp))
                    .padding(14.dp)
            ) {
                Box(
                    modifier = Modifier
                        .width(3.5.dp)
                        .height(48.dp)
                        .background(c.marker)
                )
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "“${block.text}”",
                        style = MaterialTheme.typography.titleMedium.copy(
                            fontFamily = EditorialSerifFamily,
                            fontStyle = FontStyle.Italic,
                            lineHeight = 25.sp,
                        ),
                        color = c.ink,
                    )
                    if (block.by.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = "—— ${block.by}",
                            style = MaterialTheme.typography.bodySmall,
                            color = c.muted,
                        )
                    }
                }
            }
        }
        is ArticleBlock.MethodNote -> {
            Surface(
                color = c.watchSoft.copy(alpha = 0.65f),
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(0.8.dp, c.watch.copy(alpha = 0.4f)),
            ) {
                RichEditorialText(
                    text = block.text,
                    style = MaterialTheme.typography.bodySmall.copy(
                        fontSize = (13.5f * scale.coerceAtMost(1.2f)).sp,
                        lineHeight = (21f * scale.coerceAtMost(1.2f)).sp,
                    ),
                    color = c.ink2,
                    modifier = Modifier.padding(12.dp),
                )
            }
        }
        is ArticleBlock.Unknown -> {
            if (block.text.isNotBlank()) {
                RichEditorialText(text = block.text, style = bodyStyle, color = c.ink2)
            }
        }
    }
}
