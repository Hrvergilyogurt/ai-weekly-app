package io.github.hrvergilyogurt.aiweekly.ui.specials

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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Analytics
import androidx.compose.material.icons.filled.AutoStories
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.LibraryBooks
import androidx.compose.material.icons.filled.Rule
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.hrvergilyogurt.aiweekly.data.sync.AppContentSnapshot
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors

private data class DeskItem(
    val title: String,
    val subtitle: String,
    val path: String,
    val icon: ImageVector,
)

private val INTERACTIVE_DESKS = listOf(
    DeskItem("读图课", "8 堂互动精读含瑞信推演", "reading/index.html", Icons.Default.AutoStories),
    DeskItem("算力供需追踪", "订单、现金流与景气拐点", "compute-tracker/index.html", Icons.Default.Analytics),
    DeskItem("全球 AI 监管", "中美欧立法沙盘与法案", "regulation/index.html", Icons.Default.Gavel),
    DeskItem("VC 研报库", "机构展望与深度底稿索引", "research-library/index.html", Icons.Default.LibraryBooks),
)

@Composable
fun SpecialsScreen(
    snapshot: AppContentSnapshot,
    bookmarkedKeys: Set<String>,
    onOpenSpecial: (String) -> Unit,
    onOpenDesk: (title: String, seedRelPath: String) -> Unit,
    initialSubTab: Int = 0,
) {
    val c = EditorialThemeColors
    var subTab by rememberSaveable(initialSubTab) { mutableIntStateOf(initialSubTab) }
    var selectedFilter by rememberSaveable { mutableStateOf("全部") }

    val tabs = listOf(
        "特别报道 (${snapshot.specials.size})",
        "研究专区 (${INTERACTIVE_DESKS.size + 1})",
    )
    val columns = listOf("全部", "特别报道", "科技前沿")
    val filtered = if (selectedFilter == "全部") {
        snapshot.specials
    } else {
        snapshot.specials.filter { it.data.column == selectedFilter }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(c.paper)
    ) {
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

        if (subTab == 1) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item {
                    Text(
                        text = "离线交互工具与研究专区",
                        style = MaterialTheme.typography.titleSmall,
                        color = c.muted,
                    )
                }

                // 2x2 交互专区卡片
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        INTERACTIVE_DESKS.chunked(2).forEach { pair ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                pair.forEach { desk ->
                                    Surface(
                                        modifier = Modifier
                                            .weight(1f)
                                            .clickable { onOpenDesk(desk.title, desk.path) },
                                        color = c.sheet,
                                        shape = RoundedCornerShape(4.dp),
                                        border = BorderStroke(1.dp, c.rule),
                                    ) {
                                        Column(modifier = Modifier.padding(12.dp)) {
                                            Box(
                                                modifier = Modifier
                                                    .size(32.dp)
                                                    .clip(RoundedCornerShape(4.dp))
                                                    .background(c.accentSoft),
                                                contentAlignment = Alignment.Center,
                                            ) {
                                                Icon(
                                                    imageVector = desk.icon,
                                                    contentDescription = null,
                                                    tint = c.accent,
                                                    modifier = Modifier.size(18.dp),
                                                )
                                            }
                                            Spacer(Modifier.height(8.dp))
                                            Text(
                                                text = desk.title,
                                                style = MaterialTheme.typography.titleSmall,
                                                color = c.ink,
                                            )
                                            Spacer(Modifier.height(2.dp))
                                            Text(
                                                text = desk.subtitle,
                                                style = MaterialTheme.typography.bodySmall.copy(fontSize = 11.5.sp),
                                                color = c.muted,
                                                maxLines = 2,
                                                overflow = TextOverflow.Ellipsis,
                                            )
                                        }
                                    }
                                }
                            }
                        }
                        // 勘误与修订入口
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onOpenDesk("勘误与修订档案", "errata/2026-12-19.html") },
                            color = c.sheet,
                            shape = RoundedCornerShape(4.dp),
                            border = BorderStroke(1.dp, c.rule),
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Rule,
                                    contentDescription = null,
                                    tint = c.accent,
                                    modifier = Modifier.size(18.dp),
                                )
                                Spacer(Modifier.width(8.dp))
                                Text(
                                    text = "勘误与修订档案（第 08 / 09 期核校记录）",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = c.ink2,
                                    modifier = Modifier.weight(1f),
                                )
                                Text("查看 →", style = MaterialTheme.typography.labelSmall, color = c.accent)
                            }
                        }
                    }
                }
            }
            return@Column
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            // 特报筛选条
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        text = "深度特报（${filtered.size}）",
                        style = MaterialTheme.typography.titleSmall,
                        color = c.muted,
                        modifier = Modifier.weight(1f),
                    )
                    columns.forEach { col ->
                        val selected = selectedFilter == col
                        FilterChip(
                            selected = selected,
                            onClick = { selectedFilter = col },
                            label = { Text(col, style = MaterialTheme.typography.labelSmall) },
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

        items(filtered, key = { it.id }) { doc ->
            val sp = doc.data
            val bmKey = "special:${doc.id}"
            val isSaved = bookmarkedKeys.contains(bmKey)
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpenSpecial(doc.id) },
                color = c.sheet,
                shape = RoundedCornerShape(4.dp),
                border = BorderStroke(1.dp, c.rule),
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(3.dp))
                                .background(c.accentSoft)
                                .padding(horizontal = 6.dp, vertical = 2.dp)
                        ) {
                            Text(
                                text = sp.column.ifBlank { "特别报道" },
                                style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.5.sp),
                                color = c.accent,
                                fontWeight = FontWeight.SemiBold,
                            )
                        }
                        if (sp.day.isNotBlank()) {
                            Text(
                                text = sp.day,
                                style = MaterialTheme.typography.labelSmall,
                                color = c.muted,
                            )
                        }
                        Spacer(Modifier.weight(1f))
                        if (sp.displayMinutes > 0) {
                            Text(
                                text = "约 ${sp.displayMinutes} 分钟",
                                style = MaterialTheme.typography.labelSmall,
                                color = c.muted,
                            )
                        }
                        if (isSaved) {
                            Icon(
                                imageVector = Icons.Default.Bookmark,
                                contentDescription = "已收藏",
                                tint = c.accent,
                                modifier = Modifier.size(14.dp),
                            )
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = sp.title,
                        style = MaterialTheme.typography.titleLarge.copy(fontSize = 17.5.sp, lineHeight = 25.sp),
                        color = c.ink,
                    )
                    if (sp.displayDeck.isNotBlank()) {
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text = sp.displayDeck,
                            style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                            color = c.ink2,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if (sp.issueLabel.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = sp.issueLabel,
                            style = MaterialTheme.typography.labelSmall,
                            color = c.accent,
                        )
                    }
                }
            }
        }
        }
    }
}
