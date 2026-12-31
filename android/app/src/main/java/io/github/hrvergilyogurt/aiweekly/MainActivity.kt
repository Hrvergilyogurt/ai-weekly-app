package io.github.hrvergilyogurt.aiweekly

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.DataUsage
import androidx.compose.material.icons.filled.Layers
import androidx.compose.material.icons.filled.Newspaper
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.hrvergilyogurt.aiweekly.data.model.Article
import io.github.hrvergilyogurt.aiweekly.data.model.IssueSummary
import io.github.hrvergilyogurt.aiweekly.data.prefs.UserLibraryState
import io.github.hrvergilyogurt.aiweekly.data.sync.SyncOutcome
import io.github.hrvergilyogurt.aiweekly.ui.components.EditorialMastheadBar
import io.github.hrvergilyogurt.aiweekly.ui.data.DataHubScreen
import io.github.hrvergilyogurt.aiweekly.ui.issues.IssuesScreen
import io.github.hrvergilyogurt.aiweekly.ui.library.GlobalSearchDialog
import io.github.hrvergilyogurt.aiweekly.ui.library.LibraryScreen
import io.github.hrvergilyogurt.aiweekly.ui.pdf.MagazinePdfScreen
import io.github.hrvergilyogurt.aiweekly.ui.reader.ArticleReaderScreen
import io.github.hrvergilyogurt.aiweekly.ui.specials.InteractiveDeskScreen
import io.github.hrvergilyogurt.aiweekly.ui.specials.SpecialsScreen
import io.github.hrvergilyogurt.aiweekly.ui.theme.AIWeeklyTheme
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors
import io.github.hrvergilyogurt.aiweekly.ui.today.TodayScreen
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private enum class MainTab(val label: String, val icon: ImageVector) {
    TODAY("今日", Icons.Default.Newspaper),
    ISSUES("周刊", Icons.AutoMirrored.Filled.MenuBook),
    SPECIALS("特别报道", Icons.Default.Layers),
    DATA("数据", Icons.Default.DataUsage),
    LIBRARY("书签", Icons.Default.Bookmark),
}

private sealed interface OverlayRoute {
    data class IssueArticle(val issueNo: Int, val articleId: String) : OverlayRoute
    data class IssueFront(val issueNo: Int) : OverlayRoute
    data class SpecialArticle(val specialId: String) : OverlayRoute
    data class PdfViewer(val issue: IssueSummary) : OverlayRoute
    data class Desk(val title: String, val seedRelPath: String) : OverlayRoute
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val app = application as AIWeeklyApp
        val initialFragment = intent?.data?.fragment.orEmpty()

        setContent {
            val libraryState by app.libraryStore.state.collectAsState(initial = UserLibraryState())
            AIWeeklyTheme(themeMode = libraryState.themeMode) {
                AIWeeklyRoot(
                    app = app,
                    libraryState = libraryState,
                    initialFragment = initialFragment,
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
    }
}

@Composable
private fun AIWeeklyRoot(
    app: AIWeeklyApp,
    libraryState: UserLibraryState,
    initialFragment: String,
) {
    val c = EditorialThemeColors
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }

    val snapshot by app.repository.snapshot.collectAsState()
    var activeTab by rememberSaveable {
        mutableStateOf(
            when {
                initialFragment == "specials" || initialFragment.startsWith("special/") -> MainTab.SPECIALS
                initialFragment == "unicorns" -> MainTab.DATA
                initialFragment == "today" -> MainTab.TODAY
                else -> MainTab.TODAY
            }
        )
    }
    var overlay by remember {
        mutableStateOf<OverlayRoute?>(
            if (initialFragment.startsWith("special/")) {
                OverlayRoute.SpecialArticle(initialFragment.removePrefix("special/"))
            } else null
        )
    }

    var selectedBriefDay by rememberSaveable { mutableStateOf<String?>(null) }
    var selectedTrackerId by rememberSaveable { mutableStateOf<String?>(null) }
    var todayInitialSubTab by rememberSaveable { mutableIntStateOf(0) }
    var specialsInitialSubTab by rememberSaveable { mutableIntStateOf(0) }
    var selectedIssueNo by rememberSaveable { mutableStateOf<Int?>(null) }
    var dataInitialFilter by rememberSaveable { mutableStateOf("") }

    var showSearch by remember { mutableStateOf(false) }
    var isSyncing by remember { mutableStateOf(false) }
    var syncStatusText by remember { mutableStateOf("") }

    fun triggerSync(showToast: Boolean) {
        if (isSyncing) return
        isSyncing = true
        scope.launch {
            val outcome = app.repository.syncNow()
            when (outcome) {
                is SyncOutcome.Updated -> {
                    app.libraryStore.markSyncedNow()
                    val msg = "已同步最新内容（${outcome.latest} · 更新 ${outcome.changedCollections.size} 项）"
                    syncStatusText = msg
                    if (showToast) snackbarHostState.showSnackbar(msg)
                }
                is SyncOutcome.UpToDate -> {
                    app.libraryStore.markSyncedNow()
                    val msg = "已是最新版本（${outcome.latest}）"
                    syncStatusText = msg
                    if (showToast) snackbarHostState.showSnackbar(msg)
                }
                is SyncOutcome.KeptNewerLocal -> {
                    syncStatusText = "本地版本更新（${outcome.localLatest}）"
                }
                is SyncOutcome.OfflineOrError -> {
                    syncStatusText = outcome.message
                    if (showToast) snackbarHostState.showSnackbar(outcome.message)
                }
            }
            isSyncing = false
        }
    }

    // 启动：先秒开离线种子/本地镜像，随后后台静默校验增量更新
    LaunchedEffect(Unit) {
        app.repository.loadLocalSnapshot()
        triggerSync(showToast = false)
    }

    BackHandler(enabled = overlay != null) {
        overlay = null
    }

    val bookmarkedKeys = remember(libraryState.bookmarks) {
        libraryState.bookmarks.map { it.key }.toSet()
    }

    val currentOverlay = overlay
    if (currentOverlay != null) {
        when (currentOverlay) {
            is OverlayRoute.IssueFront -> {
                val payload = snapshot.cachedIssuePayloads[currentOverlay.issueNo]
                val front = payload?.front
                if (payload != null && front != null) {
                    val frontArticle = remember(payload.no) {
                        Article(
                            id = "front-${payload.no}",
                            section = "第 ${payload.no.toString().padStart(2, '0')} 期 · 卷首语",
                            kicker = payload.dateLabel,
                            title = front.title.ifBlank { payload.theme },
                            byline = front.byline,
                            asOf = payload.asOf,
                            body = front.paras.map { p -> buildJsonObject { put("t", "p"); put("text", p) } },
                        )
                    }
                    ArticleReaderScreen(
                        article = frontArticle,
                        bookmarkKey = "front:${payload.no}",
                        bookmarkKind = "front",
                        issueNo = payload.no,
                        libraryState = libraryState,
                        onBack = { overlay = null },
                        onToggleBookmark = { bm -> scope.launch { app.libraryStore.toggleBookmark(bm) } },
                        onSaveProgress = { pr -> scope.launch { app.libraryStore.saveProgress(pr) } },
                        onThemeChange = { m -> scope.launch { app.libraryStore.setThemeMode(m) } },
                        onFontScaleChange = { s -> scope.launch { app.libraryStore.setFontScale(s) } },
                        onSerifToggle = { v -> scope.launch { app.libraryStore.setUseSerifBody(v) } },
                        nextTitle = payload.articles.firstOrNull()?.title,
                        onNextClick = payload.articles.firstOrNull()?.let { firstArt ->
                            { overlay = OverlayRoute.IssueArticle(payload.no, firstArt.stableId) }
                        },
                    )
                } else {
                    overlay = null
                }
            }

            is OverlayRoute.IssueArticle -> {
                val payload = snapshot.cachedIssuePayloads[currentOverlay.issueNo]
                val arts = payload?.articles.orEmpty()
                val idx = arts.indexOfFirst { it.stableId == currentOverlay.articleId }
                if (idx >= 0) {
                    val art = arts[idx]
                    val prev = arts.getOrNull(idx - 1)
                    val next = arts.getOrNull(idx + 1)
                    ArticleReaderScreen(
                        article = art,
                        bookmarkKey = "issue:${currentOverlay.issueNo}:${art.stableId}",
                        bookmarkKind = "issue_article",
                        issueNo = currentOverlay.issueNo,
                        libraryState = libraryState,
                        onBack = { overlay = null },
                        onToggleBookmark = { bm -> scope.launch { app.libraryStore.toggleBookmark(bm) } },
                        onSaveProgress = { pr -> scope.launch { app.libraryStore.saveProgress(pr) } },
                        onThemeChange = { m -> scope.launch { app.libraryStore.setThemeMode(m) } },
                        onFontScaleChange = { s -> scope.launch { app.libraryStore.setFontScale(s) } },
                        onSerifToggle = { v -> scope.launch { app.libraryStore.setUseSerifBody(v) } },
                        prevTitle = prev?.title,
                        nextTitle = next?.title,
                        onPrevClick = prev?.let { { overlay = OverlayRoute.IssueArticle(currentOverlay.issueNo, it.stableId) } },
                        onNextClick = next?.let { { overlay = OverlayRoute.IssueArticle(currentOverlay.issueNo, it.stableId) } },
                    )
                } else {
                    overlay = null
                }
            }

            is OverlayRoute.SpecialArticle -> {
                val doc = snapshot.specials.firstOrNull { it.id == currentOverlay.specialId }
                if (doc != null) {
                    ArticleReaderScreen(
                        article = doc.data.copy(id = doc.id),
                        bookmarkKey = "special:${doc.id}",
                        bookmarkKind = "special",
                        issueNo = null,
                        libraryState = libraryState,
                        onBack = { overlay = null },
                        onToggleBookmark = { bm -> scope.launch { app.libraryStore.toggleBookmark(bm) } },
                        onSaveProgress = { pr -> scope.launch { app.libraryStore.saveProgress(pr) } },
                        onThemeChange = { m -> scope.launch { app.libraryStore.setThemeMode(m) } },
                        onFontScaleChange = { s -> scope.launch { app.libraryStore.setFontScale(s) } },
                        onSerifToggle = { v -> scope.launch { app.libraryStore.setUseSerifBody(v) } },
                    )
                } else {
                    overlay = null
                }
            }

            is OverlayRoute.PdfViewer -> {
                MagazinePdfScreen(
                    issue = currentOverlay.issue,
                    pdfCache = app.pdfCache,
                    onBack = { overlay = null },
                )
            }

            is OverlayRoute.Desk -> {
                InteractiveDeskScreen(
                    title = currentOverlay.title,
                    seedRelPath = currentOverlay.seedRelPath,
                    assetStore = app.assetStore,
                    onBack = { overlay = null },
                    onNavigateRootTab = { target ->
                        overlay = null
                        when {
                            target == "today" -> {
                                activeTab = MainTab.TODAY
                                todayInitialSubTab = 0
                            }
                            target.startsWith("special/") -> {
                                overlay = OverlayRoute.SpecialArticle(target.removePrefix("special/"))
                            }
                        }
                    },
                )
            }
        }
    } else {
        Scaffold(
            containerColor = c.paper,
            snackbarHost = { SnackbarHost(snackbarHostState) },
            topBar = {
                val subtitle = buildString {
                    append("算力 · Token · 资本 · 企业")
                    if (snapshot.manifest.latest.isNotBlank()) {
                        append("  |  ")
                        append(snapshot.manifest.latest)
                    }
                }
                EditorialMastheadBar(
                    subtitle = subtitle,
                    isSyncing = isSyncing,
                    onSearchClick = { showSearch = true },
                    onSyncClick = { triggerSync(showToast = true) },
                )
            },
            bottomBar = {
                HorizontalDivider(color = c.rule)
                NavigationBar(
                    containerColor = c.sheet,
                    tonalElevation = 0.dp,
                ) {
                    MainTab.entries.forEach { tab ->
                        val selected = tab == activeTab
                        NavigationBarItem(
                            selected = selected,
                            onClick = { activeTab = tab },
                            icon = { Icon(tab.icon, contentDescription = tab.label) },
                            label = {
                                Text(
                                    text = tab.label,
                                    maxLines = 1,
                                    softWrap = false,
                                    fontSize = 11.sp,
                                )
                            },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = c.accent,
                                selectedTextColor = c.accent,
                                indicatorColor = c.accentSoft,
                                unselectedIconColor = c.muted,
                                unselectedTextColor = c.muted,
                            ),
                        )
                    }
                }
            },
        ) { innerPadding ->
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
            ) {
                when (activeTab) {
                    MainTab.TODAY -> TodayScreen(
                        snapshot = snapshot,
                        selectedBriefDay = selectedBriefDay,
                        selectedTrackerId = selectedTrackerId,
                        onSelectBriefDay = { selectedBriefDay = it },
                        onSelectTrackerId = { selectedTrackerId = it },
                        onNavigateToSpecial = { spId -> overlay = OverlayRoute.SpecialArticle(spId) },
                        onOpenSpecialsTab = {
                            specialsInitialSubTab = 0
                            activeTab = MainTab.SPECIALS
                        },
                        initialSubTab = todayInitialSubTab,
                    )

                    MainTab.ISSUES -> IssuesScreen(
                        snapshot = snapshot,
                        repository = app.repository,
                        bookmarkedKeys = bookmarkedKeys,
                        selectedIssueNo = selectedIssueNo,
                        onSelectIssueNo = { selectedIssueNo = it },
                        onOpenFront = { no -> overlay = OverlayRoute.IssueFront(no) },
                        onOpenArticle = { no, artId -> overlay = OverlayRoute.IssueArticle(no, artId) },
                        onOpenPdf = { issue -> overlay = OverlayRoute.PdfViewer(issue) },
                    )

                    MainTab.SPECIALS -> SpecialsScreen(
                        snapshot = snapshot,
                        bookmarkedKeys = bookmarkedKeys,
                        onOpenSpecial = { spId -> overlay = OverlayRoute.SpecialArticle(spId) },
                        onOpenDesk = { title, path -> overlay = OverlayRoute.Desk(title, path) },
                        initialSubTab = specialsInitialSubTab,
                    )

                    MainTab.DATA -> DataHubScreen(
                        snapshot = snapshot,
                        initialFilter = dataInitialFilter,
                    )

                    MainTab.LIBRARY -> LibraryScreen(
                        snapshot = snapshot,
                        repository = app.repository,
                        libraryState = libraryState,
                        isSyncing = isSyncing,
                        syncMessage = syncStatusText,
                        onSyncNow = { triggerSync(showToast = true) },
                        onOpenSearch = { showSearch = true },
                        onOpenBookmark = { bm ->
                            when (bm.kind) {
                                "front" -> bm.issueNo?.let { overlay = OverlayRoute.IssueFront(it) }
                                "issue_article" -> bm.issueNo?.let {
                                    overlay = OverlayRoute.IssueArticle(it, bm.targetId)
                                }
                                else -> overlay = OverlayRoute.SpecialArticle(bm.targetId)
                            }
                        },
                        onRemoveBookmark = { bm -> scope.launch { app.libraryStore.toggleBookmark(bm) } },
                        onOpenHistory = { pr ->
                            when (pr.kind) {
                                "front" -> pr.issueNo?.let { overlay = OverlayRoute.IssueFront(it) }
                                "issue_article" -> pr.issueNo?.let {
                                    overlay = OverlayRoute.IssueArticle(it, pr.targetId)
                                }
                                else -> overlay = OverlayRoute.SpecialArticle(pr.targetId)
                            }
                        },
                        onClearHistory = { scope.launch { app.libraryStore.clearHistory() } },
                        onThemeChange = { m -> scope.launch { app.libraryStore.setThemeMode(m) } },
                        onFontScaleChange = { s -> scope.launch { app.libraryStore.setFontScale(s) } },
                        onSerifToggle = { v -> scope.launch { app.libraryStore.setUseSerifBody(v) } },
                    )
                }
            }
        }
    }

    if (showSearch) {
        GlobalSearchDialog(
            repository = app.repository,
            onDismiss = { showSearch = false },
            onSelectHit = { hit ->
                when (hit.targetKind) {
                    "issue_article" -> hit.issueNo?.let {
                        overlay = OverlayRoute.IssueArticle(it, hit.targetId)
                    }
                    "special" -> overlay = OverlayRoute.SpecialArticle(hit.targetId)
                    "brief" -> {
                        activeTab = MainTab.TODAY
                        todayInitialSubTab = 0
                        selectedBriefDay = hit.targetId
                    }
                    "unicorn" -> {
                        activeTab = MainTab.DATA
                        dataInitialFilter = hit.targetId
                    }
                    "tracker" -> {
                        activeTab = MainTab.TODAY
                        todayInitialSubTab = 2
                        selectedTrackerId = hit.targetId
                    }
                }
            },
        )
    }
}
