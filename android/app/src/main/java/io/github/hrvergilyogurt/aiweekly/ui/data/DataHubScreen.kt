package io.github.hrvergilyogurt.aiweekly.ui.data

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornCompany
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyChartDataset
import io.github.hrvergilyogurt.aiweekly.data.model.str
import io.github.hrvergilyogurt.aiweekly.data.sync.AppContentSnapshot
import io.github.hrvergilyogurt.aiweekly.ui.components.EvidenceLevelBadge
import io.github.hrvergilyogurt.aiweekly.ui.components.openExternalUrl
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import kotlinx.serialization.json.JsonObject

private val CHART_LABELS = mapOf(
    "ai_labs" to "模型实验室",
    "hyperscalers" to "云巨头 CapEx",
    "indicators" to "景气指标",
    "token_share" to "Token 份额",
    "unicorns" to "新晋独角兽",
)

@Composable
fun DataHubScreen(
    snapshot: AppContentSnapshot,
    initialFilter: String = "",
) {
    val c = EditorialThemeColors
    var subTab by rememberSaveable { mutableIntStateOf(0) }
    val tabs = listOf("独角兽 (${snapshot.unicorns.size})", "周度数据 (5)", "能力与国产化")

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
                            style = MaterialTheme.typography.labelLarge.copy(fontSize = 12.5.sp),
                            color = if (subTab == idx) c.accent else c.muted,
                            maxLines = 1,
                        )
                    },
                )
            }
        }

        when (subTab) {
            0 -> UnicornsTab(snapshot.unicorns, snapshot.unicornMeta?.asOf.orEmpty(), initialFilter)
            1 -> WeeklyChartsTab(snapshot.charts)
            else -> ProgressAndDomesticTab(snapshot)
        }
    }
}

@Composable
private fun UnicornsTab(
    unicorns: List<UnicornCompany>,
    asOf: String,
    initialQuery: String,
) {
    val c = EditorialThemeColors
    var query by rememberSaveable(initialQuery) { mutableStateOf(initialQuery) }
    var selectedRegion by rememberSaveable { mutableStateOf("全部") }
    var selectedLayer by rememberSaveable { mutableStateOf("全部") }

    val regions = remember(unicorns) {
        listOf("全部") + unicorns.map { it.region }.filter { it.isNotBlank() }.distinct()
    }
    val layers = remember(unicorns) {
        listOf("全部") + unicorns.map { it.layer }.filter { it.isNotBlank() }.distinct().take(10)
    }

    val filtered = remember(unicorns, query, selectedRegion, selectedLayer) {
        val q = query.trim().lowercase()
        unicorns.filter { u ->
            (selectedRegion == "全部" || u.region == selectedRegion) &&
                (selectedLayer == "全部" || u.layer == selectedLayer) &&
                (q.isEmpty() || u.name.lowercase().contains(q) ||
                    u.what.lowercase().contains(q) ||
                    u.country.lowercase().contains(q) ||
                    u.layer.lowercase().contains(q))
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    placeholder = { Text("搜索企业名称、赛道、国家…", style = MaterialTheme.typography.bodySmall) },
                    leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, modifier = Modifier.size(18.dp)) },
                    trailingIcon = {
                        if (query.isNotEmpty()) {
                            IconButton(onClick = { query = "" }) {
                                Icon(Icons.Default.Clear, contentDescription = "清除", modifier = Modifier.size(18.dp))
                            }
                        }
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(4.dp),
                )
                Text(
                    text = "筛选结果 ${filtered.size} / ${unicorns.size} 家" + if (asOf.isNotBlank()) " · 截至 $asOf" else "",
                    style = MaterialTheme.typography.labelSmall,
                    color = c.muted,
                )
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(regions) { r ->
                        val sel = r == selectedRegion
                        FilterChip(
                            selected = sel,
                            onClick = { selectedRegion = r },
                            label = { Text(r, style = MaterialTheme.typography.labelSmall) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = c.band,
                                selectedLabelColor = c.bandFg,
                                containerColor = c.sheet,
                            ),
                        )
                    }
                    items(layers.drop(1)) { l ->
                        val sel = l == selectedLayer
                        FilterChip(
                            selected = sel,
                            onClick = { selectedLayer = if (sel) "全部" else l },
                            label = { Text(l, style = MaterialTheme.typography.labelSmall) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = c.accent,
                                selectedLabelColor = c.bandFg,
                                containerColor = c.sheet,
                            ),
                        )
                    }
                }
            }
        }

        items(filtered, key = { "${it.name}-${it.country}" }) { u ->
            var expanded by remember { mutableStateOf(false) }
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { expanded = !expanded },
                color = c.sheet,
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.rule),
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.Top,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = u.name,
                                style = MaterialTheme.typography.titleMedium,
                                color = c.ink,
                            )
                            Text(
                                text = listOf(u.country, u.layer, u.date).filter { it.isNotBlank() }.joinToString(" · "),
                                style = MaterialTheme.typography.labelSmall,
                                color = c.muted,
                            )
                        }
                        Spacer(Modifier.width(8.dp))
                        if (u.`val`.isNotBlank()) {
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(3.dp))
                                    .background(c.accentSoft)
                                    .padding(horizontal = 8.dp, vertical = 4.dp)
                            ) {
                                Text(
                                    text = u.`val`,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = c.accent,
                                    fontWeight = FontWeight.Bold,
                                )
                            }
                        }
                    }
                    if (u.what.isNotBlank()) {
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text = u.what,
                            style = MaterialTheme.typography.bodySmall,
                            color = c.ink2,
                        )
                    }
                    if (expanded) {
                        Spacer(Modifier.height(6.dp))
                        HorizontalDivider(color = c.rule.copy(alpha = 0.6f))
                        Spacer(Modifier.height(6.dp))
                        if (u.basis.isNotBlank()) {
                            Text("估值口径：${u.basis}", style = MaterialTheme.typography.bodySmall, color = c.muted)
                        }
                        if (u.round.isNotBlank()) {
                            Text("融资轮次：${u.round}", style = MaterialTheme.typography.bodySmall, color = c.ink2)
                        }
                        if (u.note.isNotBlank()) {
                            Text("备注：${u.note}", style = MaterialTheme.typography.bodySmall, color = c.muted)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun WeeklyChartsTab(charts: Map<String, WeeklyChartDataset>) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    val keys = remember(charts) {
        val preferred = listOf("ai_labs", "hyperscalers", "indicators", "token_share", "unicorns")
        preferred.filter { charts.containsKey(it) } + charts.keys.filter { it !in preferred }
    }
    if (keys.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("暂无周度数据", color = c.muted)
        }
        return
    }
    var selectedKey by rememberSaveable { mutableStateOf(keys.first()) }
    val dataset = charts[selectedKey] ?: return

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(keys) { key ->
                    val sel = key == selectedKey
                    FilterChip(
                        selected = sel,
                        onClick = { selectedKey = key },
                        label = { Text(CHART_LABELS[key] ?: key, style = MaterialTheme.typography.labelMedium) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = c.band,
                            selectedLabelColor = c.bandFg,
                            containerColor = c.sheet,
                        ),
                    )
                }
            }
        }

        item {
            Surface(
                color = c.sheet,
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.rule),
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Text(
                        text = dataset.report.ifBlank { CHART_LABELS[selectedKey] ?: selectedKey },
                        style = MaterialTheme.typography.titleMedium,
                        color = c.ink,
                    )
                    if (dataset.asOf.isNotBlank()) {
                        Text(
                            text = "截至 ${dataset.asOf} · 共 ${dataset.rows.size} 条记录",
                            style = MaterialTheme.typography.labelSmall,
                            color = c.muted,
                        )
                    }
                }
            }
        }

        items(dataset.rows) { row ->
            ChartDatasetRowCard(selectedKey, row) { url ->
                openExternalUrl(context, url)
            }
        }
    }
}

@Composable
private fun ChartDatasetRowCard(
    key: String,
    row: JsonObject,
    onOpenSource: (String) -> Unit,
) {
    val c = EditorialThemeColors
    val url = row.str("source_url")
    val evidence = row.str("evidence")

    val (title, metric, meta) = when (key) {
        "ai_labs" -> Triple(
            row.str("item", "company"),
            "${row.str("value")} ${row.str("unit")}".trim(),
            listOf(row.str("company"), row.str("period")).filter { it.isNotBlank() }.joinToString(" · "),
        )
        "hyperscalers" -> Triple(
            row.str("company_cn", "company"),
            "Q3 CapEx ${row.str("capex_q3_yi")} 亿美元",
            "云增速 ${row.str("cloud_growth_pct")}% · FCF Q3 ${row.str("fcf_q3_yi")} 亿 · ${row.str("report_date")}",
        )
        "indicators" -> Triple(
            row.str("label", "indicator"),
            "${row.str("value")} ${row.str("unit")}".trim(),
            listOf(row.str("group"), row.str("region"), row.str("period")).filter { it.isNotBlank() }.joinToString(" · "),
        )
        "token_share" -> Triple(
            row.str("provider"),
            "${row.str("share_pct")}%",
            "统计周截至 ${row.str("week_ending")}",
        )
        "unicorns" -> Triple(
            row.str("name"),
            "估值 ${row.str("valuation_yi")} 亿美元",
            listOf(row.str("country"), row.str("round"), row.str("date")).filter { it.isNotBlank() }.joinToString(" · "),
        )
        else -> Triple(row.str("title", "name", "item"), row.str("value"), row.str("note"))
    }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(enabled = url.startsWith("http")) { onOpenSource(url) },
        color = c.sheet,
        shape = RoundedCornerShape(4.dp),
        border = BorderStroke(1.dp, c.rule),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.Top,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = c.ink,
                    modifier = Modifier.weight(1f),
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = metric,
                    style = MaterialTheme.typography.labelSmall,
                    color = c.accent,
                    fontWeight = FontWeight.Bold,
                )
            }
            if (meta.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(text = meta, style = MaterialTheme.typography.bodySmall, color = c.ink2)
            }
            val note = row.str("note", "what")
            if (note.isNotBlank()) {
                Spacer(Modifier.height(3.dp))
                Text(text = note, style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp), color = c.muted, maxLines = 3, overflow = TextOverflow.Ellipsis)
            }
            if (evidence.isNotBlank() || url.startsWith("http")) {
                Spacer(Modifier.height(6.dp))
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (evidence.isNotBlank()) EvidenceLevelBadge(evidence)
                    Spacer(Modifier.weight(1f))
                    if (url.startsWith("http")) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                            contentDescription = "查看原始来源",
                            tint = c.accent,
                            modifier = Modifier.size(14.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ProgressAndDomesticTab(snapshot: AppContentSnapshot) {
    val c = EditorialThemeColors
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        snapshot.progress?.let { prog ->
            item {
                Text(
                    text = "AI 能力演进坐标（截至 ${prog.asOf}）",
                    style = MaterialTheme.typography.titleSmall,
                    color = c.muted,
                )
            }
            items(prog.indicators) { ind ->
                Surface(
                    color = c.sheet,
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(1.dp, c.rule),
                ) {
                    Column(modifier = Modifier.fillMaxWidth().padding(12.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(ind.name, style = MaterialTheme.typography.titleSmall, color = c.ink, modifier = Modifier.weight(1f))
                            Text(
                                text = "${ind.trend} ${ind.date}".trim(),
                                style = MaterialTheme.typography.labelSmall,
                                color = c.accent,
                            )
                        }
                        if (ind.value.isNotBlank()) {
                            Spacer(Modifier.height(4.dp))
                            Text(ind.value, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, color = c.ink2)
                        }
                        if (ind.note.isNotBlank()) {
                            Spacer(Modifier.height(4.dp))
                            Text(ind.note, style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp), color = c.muted)
                        }
                    }
                }
            }
        }

        snapshot.domestic?.let { dom ->
            item {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = dom.title.ifBlank { "国产自主可控追踪" } + if (dom.asOf.isNotBlank()) "（截至 ${dom.asOf}）" else "",
                    style = MaterialTheme.typography.titleSmall,
                    color = c.muted,
                )
            }
            if (dom.changelog.isNotEmpty()) {
                item {
                    Surface(
                        color = c.sheet,
                        shape = RoundedCornerShape(4.dp),
                        border = BorderStroke(1.dp, c.rule),
                    ) {
                        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("近期更新记录", style = MaterialTheme.typography.titleSmall, color = c.ink)
                            dom.changelog.take(6).forEachIndexed { idx, ch ->
                                Column {
                                    Text(ch.date, style = MaterialTheme.typography.labelSmall, color = c.accent)
                                    Spacer(Modifier.height(2.dp))
                                    Text(ch.text, style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp), color = c.ink2)
                                }
                                if (idx < minOf(5, dom.changelog.lastIndex)) {
                                    HorizontalDivider(color = c.rule.copy(alpha = 0.5f))
                                }
                            }
                        }
                    }
                }
            }
            items(dom.segments) { seg ->
                Surface(
                    color = c.sheet,
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(1.dp, c.rule),
                ) {
                    Column(modifier = Modifier.fillMaxWidth().padding(12.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(seg.name, style = MaterialTheme.typography.titleSmall, color = c.ink)
                            if (seg.status.isNotBlank()) {
                                Text(seg.status, style = MaterialTheme.typography.labelSmall, color = c.accent)
                            }
                        }
                        val body = seg.summary.ifBlank { seg.reading.ifBlank { seg.bottleneck.ifBlank { seg.benchmark.ifBlank { seg.note } } } }
                        if (body.isNotBlank()) {
                            Spacer(Modifier.height(4.dp))
                            Text(body, style = MaterialTheme.typography.bodySmall, color = c.ink2)
                        }
                    }
                }
            }
        }
    }
}
