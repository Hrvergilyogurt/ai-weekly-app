package io.github.hrvergilyogurt.aiweekly.ui.today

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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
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
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.hrvergilyogurt.aiweekly.data.model.Article
import io.github.hrvergilyogurt.aiweekly.data.model.DailyBrief
import io.github.hrvergilyogurt.aiweekly.data.model.DailyChart
import io.github.hrvergilyogurt.aiweekly.data.model.FeedDoc
import io.github.hrvergilyogurt.aiweekly.data.model.WatchItem
import io.github.hrvergilyogurt.aiweekly.data.model.WatchTracker
import io.github.hrvergilyogurt.aiweekly.data.sync.AppContentSnapshot
import io.github.hrvergilyogurt.aiweekly.ui.components.EvidenceLevelBadge
import io.github.hrvergilyogurt.aiweekly.ui.components.RichEditorialText
import io.github.hrvergilyogurt.aiweekly.ui.components.SourceListSection
import io.github.hrvergilyogurt.aiweekly.ui.components.SvgChartCard
import io.github.hrvergilyogurt.aiweekly.ui.components.openExternalUrl
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors

@Composable
fun TodayScreen(
    snapshot: AppContentSnapshot,
    selectedBriefDay: String?,
    selectedTrackerId: String?,
    onSelectBriefDay: (String) -> Unit,
    onSelectTrackerId: (String) -> Unit,
    onNavigateToSpecial: (String) -> Unit,
    onOpenSpecialsTab: () -> Unit = {},
    initialSubTab: Int = 0,
) {
    val c = EditorialThemeColors
    var subTab by rememberSaveable(initialSubTab) { mutableIntStateOf(initialSubTab) }
    val tabs = listOf("每日简报", "每日一图", "动态追踪 (${snapshot.trackers.size})")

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
            tabs.forEachIndexed { idx, label ->
                Tab(
                    selected = subTab == idx,
                    onClick = { subTab = idx },
                    text = {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelLarge,
                            color = if (subTab == idx) c.accent else c.muted,
                            maxLines = 1,
                        )
                    },
                )
            }
        }

        when (subTab) {
            0 -> BriefsTabContent(
                briefs = snapshot.briefs,
                specials = snapshot.specials,
                selectedDay = selectedBriefDay,
                onSelectDay = onSelectBriefDay,
                onNavigateToSpecial = onNavigateToSpecial,
                onOpenSpecialsTab = onOpenSpecialsTab,
            )
            1 -> DailyChartsTabContent(dcharts = snapshot.dcharts)
            else -> TrackersTabContent(
                trackers = snapshot.trackers,
                selectedId = selectedTrackerId,
                onSelectId = onSelectTrackerId,
                onNavigateToSpecial = onNavigateToSpecial,
            )
        }
    }
}

@Composable
private fun SpecialReportsHomeBanner(
    specials: List<FeedDoc<Article>>,
    onOpenLatest: (String) -> Unit,
    onOpenSpecialsTab: () -> Unit,
) {
    val c = EditorialThemeColors
    val latest = specials.firstOrNull() ?: return
    val dateLabel = latest.data.asOf.ifBlank { latest.data.day }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 14.dp),
        color = c.band,
        shape = RoundedCornerShape(4.dp),
        border = BorderStroke(1.dp, c.marker.copy(alpha = 0.45f)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .height(142.dp)
                    .background(c.marker)
            )
            Column(
                modifier = Modifier
                    .weight(1f)
                    .padding(horizontal = 13.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(2.dp))
                            .background(c.marker)
                            .padding(horizontal = 7.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "特别报道 · 网站先发",
                            style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.5.sp),
                            color = c.band,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                    Text(
                        text = "全部 ${specials.size} 篇 →",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.marker,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.clickable { onOpenSpecialsTab() },
                    )
                }

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { onOpenLatest(latest.id) },
                    verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Text(
                        text = latest.data.title,
                        style = MaterialTheme.typography.titleMedium.copy(
                            fontSize = 16.sp,
                            lineHeight = 22.sp,
                            fontWeight = FontWeight.Bold,
                        ),
                        color = c.bandFg,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    if (dateLabel.isNotBlank()) {
                        Text(
                            text = dateLabel,
                            style = MaterialTheme.typography.labelSmall,
                            color = c.bandMuted,
                        )
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = onOpenSpecialsTab,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = c.accent,
                            contentColor = Color.White,
                        ),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp),
                        shape = RoundedCornerShape(3.dp),
                        modifier = Modifier.height(34.dp),
                    ) {
                        Text(
                            text = "进入特别报道专栏",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Bold,
                            maxLines = 1,
                        )
                    }
                    OutlinedButton(
                        onClick = { onOpenLatest(latest.id) },
                        border = BorderStroke(1.dp, c.marker),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = c.marker),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp),
                        shape = RoundedCornerShape(3.dp),
                        modifier = Modifier.height(34.dp),
                    ) {
                        Text(
                            text = "阅读最新 →",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun BriefsTabContent(
    briefs: List<DailyBrief>,
    specials: List<FeedDoc<Article>>,
    selectedDay: String?,
    onSelectDay: (String) -> Unit,
    onNavigateToSpecial: (String) -> Unit,
    onOpenSpecialsTab: () -> Unit,
) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    if (briefs.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("暂无简报数据", color = c.muted)
        }
        return
    }
    val activeBrief = briefs.firstOrNull { it.day == selectedDay } ?: briefs.first()

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        // 60 天日期切换条
        item {
            LazyRow(
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(briefs, key = { it.day }) { b ->
                    val selected = b.day == activeBrief.day
                    val shortDay = b.day.removePrefix("2026-").removePrefix("2027-")
                    FilterChip(
                        selected = selected,
                        onClick = { onSelectDay(b.day) },
                        label = {
                            Text(
                                text = "$shortDay ${b.weekday}".trim(),
                                style = MaterialTheme.typography.labelSmall,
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

        // 首页显眼「特别报道」快捷入口卡片
        if (specials.isNotEmpty()) {
            item(key = "specials-home-banner") {
                SpecialReportsHomeBanner(
                    specials = specials,
                    onOpenLatest = onNavigateToSpecial,
                    onOpenSpecialsTab = onOpenSpecialsTab,
                )
            }
        }

        // 标题头与核心读数卡
        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = "${activeBrief.date.ifBlank { activeBrief.day }} ${activeBrief.weekday}".trim(),
                        style = MaterialTheme.typography.headlineMedium,
                        color = c.ink,
                    )
                    if (activeBrief.label.isNotBlank()) {
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(3.dp))
                                .background(c.accentSoft)
                                .padding(horizontal = 7.dp, vertical = 3.dp)
                        ) {
                            Text(
                                text = activeBrief.label,
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                            )
                        }
                    }
                }
                if (activeBrief.asOf.isNotBlank()) {
                    Text(
                        text = "数据截至：${activeBrief.asOf}",
                        style = MaterialTheme.typography.bodySmall,
                        color = c.muted,
                    )
                }

                activeBrief.figure?.let { fig ->
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Row(modifier = Modifier.fillMaxWidth()) {
                            Box(
                                modifier = Modifier
                                    .width(4.dp)
                                    .height(112.dp)
                                    .background(c.accent)
                            )
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .padding(14.dp)
                            ) {
                                Text(
                                    text = "今日关键数字",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.accent,
                                )
                                Spacer(Modifier.height(4.dp))
                                Row(verticalAlignment = Alignment.Bottom) {
                                    Text(
                                        text = fig.value,
                                        style = MaterialTheme.typography.headlineLarge.copy(
                                            fontFeatureSettings = "tnum",
                                        ),
                                        color = c.ink,
                                    )
                                    if (fig.unit.isNotBlank()) {
                                        Spacer(Modifier.width(6.dp))
                                        Text(
                                            text = fig.unit,
                                            style = MaterialTheme.typography.titleSmall,
                                            color = c.muted,
                                            modifier = Modifier.padding(bottom = 3.dp),
                                        )
                                    }
                                }
                                Spacer(Modifier.height(6.dp))
                                Text(
                                    text = fig.text,
                                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                                    color = c.ink2,
                                )
                                fig.sourceRef?.let { src ->
                                    Spacer(Modifier.height(6.dp))
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                                        modifier = Modifier.clickable(enabled = src.url.startsWith("http")) {
                                            openExternalUrl(context, src.url)
                                        },
                                    ) {
                                        EvidenceLevelBadge(src.level)
                                        Text(
                                            text = src.label,
                                            style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.sp),
                                            color = c.accent,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f, fill = false),
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 要闻列表
        item {
            Text(
                text = "今日要闻（${activeBrief.items.size}）",
                style = MaterialTheme.typography.titleSmall,
                color = c.muted,
                modifier = Modifier.padding(start = 14.dp, end = 14.dp, top = 4.dp),
            )
        }

        itemsIndexed(activeBrief.items, key = { idx, it -> "${activeBrief.day}-$idx-${it.title}" }) { idx, item ->
            var showSources by remember { mutableStateOf(false) }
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
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = (idx + 1).toString().padStart(2, '0'),
                            style = MaterialTheme.typography.labelSmall,
                            color = c.accent,
                        )
                        if (item.tag.isNotBlank()) {
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(3.dp))
                                    .background(c.accentSoft)
                                    .padding(horizontal = 6.dp, vertical = 2.dp)
                            ) {
                                Text(
                                    text = item.tag,
                                    style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.5.sp),
                                    color = c.accent,
                                )
                            }
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = item.title,
                        style = MaterialTheme.typography.titleLarge.copy(fontSize = 17.5.sp, lineHeight = 25.sp),
                        color = c.ink,
                    )
                    Spacer(Modifier.height(8.dp))
                    RichEditorialText(
                        text = item.text,
                        style = MaterialTheme.typography.bodyMedium,
                        color = c.ink2,
                    )
                    if (item.why.isNotBlank()) {
                        Spacer(Modifier.height(10.dp))
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(c.paper, RoundedCornerShape(3.dp))
                                .padding(10.dp)
                        ) {
                            Box(
                                modifier = Modifier
                                    .width(3.dp)
                                    .height(40.dp)
                                    .background(c.marker)
                            )
                            Spacer(Modifier.width(10.dp))
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "为何重要",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.ink,
                                    fontWeight = FontWeight.Bold,
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    text = item.why,
                                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                                    color = c.ink2,
                                )
                            }
                        }
                    }
                    if (item.srcs.isNotEmpty()) {
                        Spacer(Modifier.height(8.dp))
                        Row(
                            modifier = Modifier
                                .clickable { showSources = !showSources }
                                .padding(vertical = 2.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "信源（${item.srcs.size}）",
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                            )
                            Icon(
                                imageVector = if (showSources) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                                contentDescription = null,
                                tint = c.accent,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                        if (showSources) {
                            Spacer(Modifier.height(4.dp))
                            item.srcs.forEach { src ->
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable(enabled = src.url.startsWith("http")) {
                                            openExternalUrl(context, src.url)
                                        }
                                        .padding(vertical = 4.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    EvidenceLevelBadge(src.level)
                                    Text(
                                        text = src.label,
                                        style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp),
                                        color = c.ink2,
                                        modifier = Modifier.weight(1f),
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                    if (src.url.startsWith("http")) {
                                        Icon(
                                            imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                                            contentDescription = null,
                                            tint = c.accent,
                                            modifier = Modifier.size(13.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 外刊精选
        if (activeBrief.picks.isNotEmpty()) {
            item {
                Text(
                    text = "外刊精选（${activeBrief.picks.size}）",
                    style = MaterialTheme.typography.titleSmall,
                    color = c.muted,
                    modifier = Modifier.padding(start = 14.dp, end = 14.dp, top = 6.dp),
                )
            }
            items(activeBrief.picks) { pick ->
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp)
                        .clickable(enabled = pick.sourceRef?.url?.startsWith("http") == true) {
                            pick.sourceRef?.url?.let { openExternalUrl(context, it) }
                        },
                    color = c.sheet,
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(1.dp, c.rule),
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = pick.from.ifBlank { "深度选读" },
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                                fontWeight = FontWeight.Bold,
                            )
                            pick.sourceRef?.level?.let { EvidenceLevelBadge(it) }
                        }
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text = pick.title,
                            style = MaterialTheme.typography.titleMedium,
                            color = c.ink,
                        )
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text = pick.text,
                            style = MaterialTheme.typography.bodySmall.copy(lineHeight = 20.sp),
                            color = c.ink2,
                        )
                    }
                }
            }
        }

        // 近期关注日程
        if (activeBrief.watch.isNotEmpty()) {
            item {
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 4.dp),
                    color = c.sheet,
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(1.dp, c.rule),
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text(
                            text = "接下来盯什么",
                            style = MaterialTheme.typography.titleSmall,
                            color = c.ink,
                        )
                        Spacer(Modifier.height(8.dp))
                        activeBrief.watch.forEachIndexed { idx, w ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(vertical = 5.dp),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                Text(
                                    text = w.whenText,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.accent,
                                    modifier = Modifier.width(84.dp),
                                )
                                Text(
                                    text = w.text,
                                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                                    color = c.ink2,
                                    modifier = Modifier.weight(1f),
                                )
                            }
                            if (idx < activeBrief.watch.lastIndex) {
                                HorizontalDivider(color = c.rule.copy(alpha = 0.5f))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DailyChartsTabContent(dcharts: List<DailyChart>) {
    val c = EditorialThemeColors
    if (dcharts.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("暂无每日一图", color = c.muted)
        }
        return
    }
    var selectedDay by rememberSaveable { mutableStateOf(dcharts.first().day) }
    val active = dcharts.firstOrNull { it.day == selectedDay } ?: dcharts.first()

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            LazyRow(
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(dcharts, key = { it.day }) { dc ->
                    val selected = dc.day == active.day
                    val shortDay = dc.day.removePrefix("2026-").removePrefix("2027-")
                    FilterChip(
                        selected = selected,
                        onClick = { selectedDay = dc.day },
                        label = {
                            Text(
                                text = "$shortDay · ${dc.tag.ifBlank { dc.weekday }}",
                                style = MaterialTheme.typography.labelSmall,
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

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Column {
                    Text(
                        text = "${active.date.ifBlank { active.day }} · ${active.tag.ifBlank { "每日一图" }}",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.accent,
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(
                        text = active.title,
                        style = MaterialTheme.typography.headlineMedium,
                        color = c.ink,
                    )
                }

                SvgChartCard(
                    blobUrl = active.url.ifBlank { active.file },
                    title = "",
                    caption = active.caption,
                    alt = active.alt,
                )

                if (active.checks.isNotEmpty()) {
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Column(modifier = Modifier.padding(12.dp)) {
                            Text(
                                text = "关键核验读数",
                                style = MaterialTheme.typography.labelSmall,
                                color = c.muted,
                            )
                            Spacer(Modifier.height(6.dp))
                            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                items(active.checks) { v ->
                                    Box(
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(3.dp))
                                            .background(c.accentSoft)
                                            .padding(horizontal = 10.dp, vertical = 5.dp)
                                    ) {
                                        Text(
                                            text = v,
                                            style = MaterialTheme.typography.labelSmall,
                                            color = c.accent,
                                            fontWeight = FontWeight.Bold,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                if (active.read.isNotEmpty()) {
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            Text(
                                text = "读图解析",
                                style = MaterialTheme.typography.titleSmall,
                                color = c.ink,
                            )
                            active.read.forEach { para ->
                                RichEditorialText(
                                    text = para,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = c.ink2,
                                )
                            }
                        }
                    }
                }

                SourceListSection(sources = active.srcs)
            }
        }
    }
}

@Composable
private fun TrackersTabContent(
    trackers: List<WatchTracker>,
    selectedId: String?,
    onSelectId: (String) -> Unit,
    onNavigateToSpecial: (String) -> Unit,
) {
    val c = EditorialThemeColors
    if (trackers.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("暂无动态追踪面板", color = c.muted)
        }
        return
    }
    val active = trackers.firstOrNull { it.id == selectedId } ?: trackers.first()

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            LazyRow(
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(trackers, key = { it.id }) { tr ->
                    val selected = tr.id == active.id
                    val shortTitle = tr.title
                        .replace("追踪：", "")
                        .replace("监测：", "")
                        .take(10)
                    FilterChip(
                        selected = selected,
                        onClick = { onSelectId(tr.id) },
                        label = { Text(shortTitle, style = MaterialTheme.typography.labelMedium) },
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
                    Text(
                        text = active.title,
                        style = MaterialTheme.typography.titleLarge,
                        color = c.ink,
                    )
                    if (active.asOf.isNotBlank()) {
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "更新截至：${active.asOf}",
                            style = MaterialTheme.typography.labelSmall,
                            color = c.accent,
                        )
                    }
                    if (active.intro.isNotBlank()) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text = active.intro,
                            style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                            color = c.ink2,
                        )
                    }
                    if (active.special.isNotBlank()) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text = "关联特别报道：阅读完整分析 →",
                            style = MaterialTheme.typography.labelMedium,
                            color = c.accent,
                            modifier = Modifier.clickable { onNavigateToSpecial(active.special) },
                        )
                    }
                }
            }
        }

        items(active.items, key = { "${active.id}-${it.id}" }) { item ->
            TrackerItemCard(item)
        }

        if (active.log.isNotEmpty()) {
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
                        Text(
                            text = "近期巡查日志",
                            style = MaterialTheme.typography.titleSmall,
                            color = c.ink,
                        )
                        Spacer(Modifier.height(8.dp))
                        active.log.take(8).forEachIndexed { idx, lg ->
                            Column(modifier = Modifier.padding(vertical = 5.dp)) {
                                Text(
                                    text = lg.at,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.accent,
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    text = lg.text,
                                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                                    color = c.ink2,
                                )
                            }
                            if (idx < minOf(7, active.log.lastIndex)) {
                                HorizontalDivider(color = c.rule.copy(alpha = 0.5f))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TrackerItemCard(item: WatchItem) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    var expanded by remember { mutableStateOf(false) }

    val (badgeBg, badgeFg, statusText) = when (item.status.lowercase()) {
        "pro", "bull", "ok" -> Triple(c.okSoft, c.ok, "偏向正方")
        "con", "bear", "alert" -> Triple(c.alertSoft, c.alert, "偏向反方")
        else -> Triple(c.watchSoft, c.watch, "持续观察")
    }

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
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = item.name,
                    style = MaterialTheme.typography.titleMedium,
                    color = c.ink,
                    modifier = Modifier.weight(1f),
                )
                Spacer(Modifier.width(8.dp))
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(3.dp))
                        .background(badgeBg)
                        .padding(horizontal = 7.dp, vertical = 3.dp)
                ) {
                    Text(
                        text = statusText,
                        style = MaterialTheme.typography.labelSmall,
                        color = badgeFg,
                    )
                }
            }
            if (item.statusLabel.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = item.statusLabel,
                    style = MaterialTheme.typography.bodySmall,
                    color = badgeFg,
                )
            }
            item.latest?.let { lat ->
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "${lat.date} · ${lat.text}",
                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 20.sp),
                    color = c.ink2,
                )
            }
            Spacer(Modifier.height(8.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { expanded = !expanded },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = if (expanded) "收起正反标准与时间线" else "展开正反标准与历史（${item.history.size}）",
                    style = MaterialTheme.typography.labelSmall,
                    color = c.accent,
                )
                Icon(
                    imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                    contentDescription = null,
                    tint = c.accent,
                    modifier = Modifier.size(16.dp),
                )
            }
            if (expanded) {
                Spacer(Modifier.height(8.dp))
                if (item.pro.isNotBlank()) {
                    Text("正方触发：${item.pro}", style = MaterialTheme.typography.bodySmall, color = c.ok)
                    Spacer(Modifier.height(4.dp))
                }
                if (item.con.isNotBlank()) {
                    Text("反方触发：${item.con}", style = MaterialTheme.typography.bodySmall, color = c.alert)
                    Spacer(Modifier.height(6.dp))
                }
                item.history.asReversed().take(10).forEach { h ->
                    Text(
                        text = "• ${h.date}：${h.text}",
                        style = MaterialTheme.typography.bodySmall.copy(lineHeight = 18.sp),
                        color = c.muted,
                        modifier = Modifier.padding(vertical = 2.dp),
                    )
                }
                if (item.sources.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    item.sources.take(5).forEach { s ->
                        if (s.url.startsWith("http")) {
                            Text(
                                text = "↗ ${s.label}",
                                style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp),
                                color = c.accent,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier
                                    .clickable { openExternalUrl(context, s.url) }
                                    .padding(vertical = 2.dp),
                            )
                        }
                    }
                }
            }
        }
    }
}
