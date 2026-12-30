package io.github.hrvergilyogurt.aiweekly.data.sync

import io.github.hrvergilyogurt.aiweekly.data.local.BlobResolver
import io.github.hrvergilyogurt.aiweekly.data.local.SeedAndMirrorStore
import io.github.hrvergilyogurt.aiweekly.data.model.AppJson
import io.github.hrvergilyogurt.aiweekly.data.model.DailyBrief
import io.github.hrvergilyogurt.aiweekly.data.model.DailyChart
import io.github.hrvergilyogurt.aiweekly.data.model.DomesticData
import io.github.hrvergilyogurt.aiweekly.data.model.FeedDoc
import io.github.hrvergilyogurt.aiweekly.data.model.FeedManifest
import io.github.hrvergilyogurt.aiweekly.data.model.IndustryData
import io.github.hrvergilyogurt.aiweekly.data.model.IssuePayload
import io.github.hrvergilyogurt.aiweekly.data.model.IssueSummary
import io.github.hrvergilyogurt.aiweekly.data.model.ProgressData
import io.github.hrvergilyogurt.aiweekly.data.model.Article
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornCompany
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornMeta
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornRosterPayload
import io.github.hrvergilyogurt.aiweekly.data.model.WatchTracker
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyChartDataset
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyDigest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonElement
import okhttp3.CacheControl
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

data class AppContentSnapshot(
    val manifest: FeedManifest = FeedManifest(),
    val briefs: List<DailyBrief> = emptyList(),
    val dcharts: List<DailyChart> = emptyList(),
    val issues: List<IssueSummary> = emptyList(),
    val weekly: List<WeeklyDigest> = emptyList(),
    val specials: List<FeedDoc<Article>> = emptyList(),
    val charts: Map<String, WeeklyChartDataset> = emptyMap(),
    val unicornMeta: UnicornMeta? = null,
    val unicorns: List<UnicornCompany> = emptyList(),
    val trackers: List<WatchTracker> = emptyList(),
    val progress: ProgressData? = null,
    val domestic: DomesticData? = null,
    val industry: IndustryData? = null,
    val cachedIssuePayloads: Map<Int, IssuePayload> = emptyMap(),
)

sealed interface SyncOutcome {
    data class UpToDate(val rev: String, val latest: String) : SyncOutcome
    data class Updated(val rev: String, val latest: String, val changedCollections: List<String>) : SyncOutcome
    data class KeptNewerLocal(val localLatest: String, val remoteLatest: String) : SyncOutcome
    data class OfflineOrError(val message: String) : SyncOutcome
}

data class SearchHit(
    val id: String,
    val category: String,
    val title: String,
    val subtitle: String,
    val targetKind: String,
    val targetId: String,
    val issueNo: Int? = null,
)

class FeedSyncRepository(
    val store: SeedAndMirrorStore,
    val blobResolver: BlobResolver,
    val pdfCache: PdfCacheManager,
    private val baseUrl: String,
    private val client: OkHttpClient = defaultClient(),
) {
    private val _snapshot = MutableStateFlow(AppContentSnapshot())
    val snapshot: StateFlow<AppContentSnapshot> = _snapshot.asStateFlow()

    private val syncMutex = Mutex()
    private val issueCache = mutableMapOf<Int, IssuePayload>()

    suspend fun loadLocalSnapshot() = withContext(Dispatchers.IO) {
        val manifestText = store.readText("feed.json") ?: return@withContext
        val manifest = runCatching {
            AppJson.decodeFromString(FeedManifest.serializer(), manifestText)
        }.getOrNull() ?: return@withContext

        val loaded = decodeSnapshot(manifest)
        _snapshot.value = loaded
    }

    private fun decodeSnapshot(manifest: FeedManifest): AppContentSnapshot {
        fun <T> readCollection(name: String, serializer: kotlinx.serialization.KSerializer<T>): List<FeedDoc<T>> {
            val rel = manifest.files[name] ?: return emptyList()
            val raw = store.readText(rel) ?: return emptyList()
            return runCatching {
                AppJson.decodeFromString(ListSerializer(FeedDoc.serializer(serializer)), raw)
            }.getOrElse { emptyList() }
        }

        val briefs = readCollection("briefs", DailyBrief.serializer())
            .map { it.data }
            .sortedByDescending { it.day }
        val dcharts = readCollection("dcharts", DailyChart.serializer())
            .map { it.data }
            .sortedByDescending { it.day }
        val issues = readCollection("issues", IssueSummary.serializer())
            .map { it.data }
            .sortedByDescending { it.no }
        val weekly = readCollection("weekly", WeeklyDigest.serializer())
            .map { it.data }
            .sortedByDescending { it.day }
        val specials = readCollection("specials", Article.serializer())
            .sortedByDescending { it.data.day }
        val charts = readCollection("charts", WeeklyChartDataset.serializer())
            .associate { it.id to it.data }

        val rawSiteDocs = readCollection("sitedata", JsonElement.serializer())
        var unicornMeta: UnicornMeta? = null
        var unicorns: List<UnicornCompany> = emptyList()
        var progress: ProgressData? = null
        var domestic: DomesticData? = null
        var industry: IndustryData? = null
        val trackers = mutableListOf<WatchTracker>()

        for (doc in rawSiteDocs) {
            when {
                doc.id == "unicorns" -> {
                    unicornMeta = runCatching {
                        AppJson.decodeFromJsonElement(UnicornMeta.serializer(), doc.data)
                    }.getOrNull()
                    val ra = unicornMeta?.rosterAsset.orEmpty()
                    if (ra.isNotBlank()) {
                        val rawRoster = store.readText("_blob/$ra.json")
                        if (rawRoster != null) {
                            unicorns = runCatching {
                                AppJson.decodeFromString(UnicornRosterPayload.serializer(), rawRoster).roster
                            }.getOrElse { emptyList() }
                        }
                    }
                }
                doc.id == "progress" -> {
                    progress = runCatching {
                        AppJson.decodeFromJsonElement(ProgressData.serializer(), doc.data)
                    }.getOrNull()
                }
                doc.id == "domestic" -> {
                    domestic = runCatching {
                        AppJson.decodeFromJsonElement(DomesticData.serializer(), doc.data)
                    }.getOrNull()
                }
                doc.id == "industry" -> {
                    industry = runCatching {
                        AppJson.decodeFromJsonElement(IndustryData.serializer(), doc.data)
                    }.getOrNull()
                }
                doc.id.startsWith("watch-") -> {
                    runCatching {
                        AppJson.decodeFromJsonElement(WatchTracker.serializer(), doc.data)
                            .copy(id = doc.id)
                    }.getOrNull()?.let(trackers::add)
                }
            }
        }

        // 预加载所有本地已有的正刊全文 JSON（出厂含最新一期）
        for (issue in issues) {
            if (issue.contentAsset.isNotBlank() && !issueCache.containsKey(issue.no)) {
                val rel = "_blob/${issue.contentAsset}.json"
                val raw = store.readText(rel)
                if (raw != null) {
                    runCatching {
                        AppJson.decodeFromString(IssuePayload.serializer(), raw)
                    }.getOrNull()?.let { payload ->
                        issueCache[issue.no] = payload
                    }
                }
            }
        }

        return AppContentSnapshot(
            manifest = manifest,
            briefs = briefs,
            dcharts = dcharts,
            issues = issues,
            weekly = weekly,
            specials = specials,
            charts = charts,
            unicornMeta = unicornMeta,
            unicorns = unicorns,
            trackers = trackers.sortedBy { it.id },
            progress = progress,
            domestic = domestic,
            industry = industry,
            cachedIssuePayloads = issueCache.toMap(),
        )
    }

    suspend fun syncNow(): SyncOutcome = syncMutex.withLock {
        withContext(Dispatchers.IO) {
            try {
                val cleanBase = baseUrl.trimEnd('/')
                val manifestRaw = fetchString("$cleanBase/feed.json", noCache = true)
                    ?: return@withContext SyncOutcome.OfflineOrError("无法连接数据源，继续使用本地离线内容")
                val remote = AppJson.decodeFromString(FeedManifest.serializer(), manifestRaw)
                if (remote.files.isEmpty()) {
                    return@withContext SyncOutcome.OfflineOrError("远端清单格式异常")
                }

                val local = _snapshot.value.manifest
                if (local.latest.isNotEmpty() && remote.latest.isNotEmpty() && remote.latest < local.latest) {
                    return@withContext SyncOutcome.KeptNewerLocal(local.latest, remote.latest)
                }

                val changed = mutableListOf<String>()
                for ((col, relPath) in remote.files) {
                    val localPath = local.files[col]
                    if (localPath == relPath && store.exists(relPath)) continue
                    val body = fetchString("$cleanBase/$relPath", noCache = false)
                        ?: return@withContext SyncOutcome.OfflineOrError("增量拉取 $col 失败，已保留本地旧版")
                    store.writeMirrorText(relPath, body)
                    changed.add(col)
                }

                if (changed.isEmpty() && remote.rev == local.rev) {
                    return@withContext SyncOutcome.UpToDate(local.rev, local.latest)
                }

                store.writeMirrorText("feed.json", manifestRaw)

                // 如果独角兽名录指向了新的 rosterAsset，顺带增量缓存
                if (changed.contains("sitedata")) {
                    val sdRel = remote.files["sitedata"]
                    if (sdRel != null) {
                        val sdRaw = store.readText(sdRel)
                        if (sdRaw != null) {
                            val docs = runCatching {
                                AppJson.decodeFromString(
                                    ListSerializer(FeedDoc.serializer(JsonElement.serializer())),
                                    sdRaw,
                                )
                            }.getOrElse { emptyList() }
                            val ra = docs.firstOrNull { it.id == "unicorns" }?.data?.let {
                                runCatching { AppJson.decodeFromJsonElement(UnicornMeta.serializer(), it).rosterAsset }.getOrNull()
                            }
                            if (!ra.isNullOrBlank() && !store.exists("_blob/$ra.json")) {
                                fetchString("$cleanBase/_blob/$ra.json", noCache = false)?.let {
                                    store.writeMirrorText("_blob/$ra.json", it)
                                }
                            }
                        }
                    }
                }

                blobResolver.refreshMap()
                _snapshot.value = decodeSnapshot(remote)
                SyncOutcome.Updated(remote.rev, remote.latest, changed)
            } catch (e: Exception) {
                SyncOutcome.OfflineOrError(e.message ?: "同步失败，已保留离线内容")
            }
        }
    }

    suspend fun getOrFetchIssuePayload(issue: IssueSummary): Result<IssuePayload> = withContext(Dispatchers.IO) {
        runCatching {
            issueCache[issue.no]?.let { return@runCatching it }
            val asset = issue.contentAsset
            require(asset.isNotBlank()) { "本期缺少内容索引" }
            val rel = "_blob/$asset.json"
            val localRaw = store.readText(rel)
            val raw = localRaw ?: run {
                val url = "${baseUrl.trimEnd('/')}/_blob/$asset.json"
                fetchString(url, noCache = false)?.also { store.writeMirrorText(rel, it) }
                    ?: error("下载第 ${issue.no} 期全文失败，请检查网络")
            }
            val payload = AppJson.decodeFromString(IssuePayload.serializer(), raw)
            issueCache[issue.no] = payload
            _snapshot.value = _snapshot.value.copy(cachedIssuePayloads = issueCache.toMap())
            payload
        }
    }

    suspend fun loadOrFetchBlobBytes(urlOrId: String): ByteArray? = withContext(Dispatchers.IO) {
        val localRel = blobResolver.resolveLocalRelPath(urlOrId)
        if (localRel != null) {
            store.readBytes(localRel)?.let { return@withContext it }
        }
        val remoteUrl = blobResolver.resolveRemoteUrl(urlOrId)
        val req = Request.Builder().url(remoteUrl).build()
        runCatching {
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@use null
                val bytes = resp.body?.bytes() ?: return@use null
                val saveRel = localRel ?: "_blob/${blobResolver.extractId(urlOrId)}.svg"
                store.writeMirrorBytes(saveRel, bytes)
                bytes
            }
        }.getOrNull()
    }

    suspend fun downloadEntireIssueOffline(
        issue: IssueSummary,
        includePdf: Boolean = true,
        onProgress: (Float, String) -> Unit = { _, _ -> },
    ): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            onProgress(0.05f, "正在下载第 ${issue.no} 期正文…")
            val payload = getOrFetchIssuePayload(issue).getOrThrow()

            val blobUrls = buildSet {
                issue.coverArt?.url?.takeIf { it.isNotBlank() }?.let(::add)
                for (art in payload.articles) {
                    art.art?.url?.takeIf { it.isNotBlank() }?.let(::add)
                    art.figures.forEach { if (it.url.isNotBlank()) add(it.url) }
                }
            }.toList()

            val pdfWeight = if (includePdf && issue.pdf != null) 0.55f else 0f
            val blobWeight = 0.90f - pdfWeight
            blobUrls.forEachIndexed { idx, url ->
                val localRel = blobResolver.resolveLocalRelPath(url)
                if (localRel == null || !store.exists(localRel)) {
                    loadOrFetchBlobBytes(url)
                }
                val ratio = if (blobUrls.isEmpty()) 1f else (idx + 1).toFloat() / blobUrls.size
                onProgress(0.08f + ratio * blobWeight, "正在缓存图表 ${idx + 1}/${blobUrls.size}…")
            }

            if (includePdf && issue.pdf != null) {
                onProgress(0.45f, "正在缓存原版 PDF…")
                pdfCache.ensureDownloaded(issue.pdf) { p ->
                    onProgress(0.45f + p * 0.55f, "正在缓存原版 PDF ${(p * 100).toInt()}%…")
                }.getOrThrow()
            }
            onProgress(1f, "已完成离线缓存")
        }
    }

    fun isIssueJsonCached(issue: IssueSummary): Boolean {
        if (issueCache.containsKey(issue.no)) return true
        return issue.contentAsset.isNotBlank() && store.exists("_blob/${issue.contentAsset}.json")
    }

    fun mirrorSizeBytes(): Long {
        return store.mirrorDir.walkTopDown()
            .filter { it.isFile }
            .sumOf { it.length() }
    }

    fun clearMirrorCache() {
        store.mirrorDir.listFiles()?.forEach { it.deleteRecursively() }
        blobResolver.refreshMap()
    }

    fun search(query: String, limit: Int = 50): List<SearchHit> {
        val q = query.trim().lowercase()
        if (q.isEmpty()) return emptyList()
        val snap = _snapshot.value
        val results = mutableListOf<SearchHit>()

        // 1. Issues articles (cached locally)
        for ((no, payload) in snap.cachedIssuePayloads.entries.sortedByDescending { it.key }) {
            for (art in payload.articles) {
                if (art.title.lowercase().contains(q) ||
                    art.displayDeck.lowercase().contains(q) ||
                    art.displaySection.lowercase().contains(q) ||
                    art.plainTextSummary().lowercase().contains(q)
                ) {
                    results.add(
                        SearchHit(
                            id = "issue-$no-${art.stableId}",
                            category = "第 ${no.toString().padStart(2, '0')} 期",
                            title = art.title,
                            subtitle = art.displayDeck.ifBlank { art.displaySection }.take(90),
                            targetKind = "issue_article",
                            targetId = art.stableId,
                            issueNo = no,
                        )
                    )
                }
            }
        }

        // 2. Special reports
        for (sp in snap.specials) {
            val a = sp.data
            if (a.title.lowercase().contains(q) ||
                a.displayDeck.lowercase().contains(q) ||
                a.plainTextSummary().lowercase().contains(q)
            ) {
                results.add(
                    SearchHit(
                        id = "special-${sp.id}",
                        category = a.column.ifBlank { "专题报道" },
                        title = a.title,
                        subtitle = a.displayDeck.take(90),
                        targetKind = "special",
                        targetId = sp.id,
                    )
                )
            }
        }

        // 3. Daily briefs
        for (b in snap.briefs) {
            for ((idx, item) in b.items.withIndex()) {
                if (item.title.lowercase().contains(q) ||
                    item.text.lowercase().contains(q) ||
                    item.why.lowercase().contains(q)
                ) {
                    results.add(
                        SearchHit(
                            id = "brief-${b.day}-$idx",
                            category = "简报 ${b.day}",
                            title = item.title,
                            subtitle = item.text.take(90),
                            targetKind = "brief",
                            targetId = b.day,
                        )
                    )
                }
            }
        }

        // 4. Unicorns
        for (u in snap.unicorns) {
            if (u.name.lowercase().contains(q) ||
                u.what.lowercase().contains(q) ||
                u.layer.lowercase().contains(q) ||
                u.country.lowercase().contains(q)
            ) {
                results.add(
                    SearchHit(
                        id = "unicorn-${u.name}",
                        category = "独角兽 · ${u.layer.ifBlank { u.region }}",
                        title = "${u.name}（${u.`val`.ifBlank { u.country }}）",
                        subtitle = u.what.take(90),
                        targetKind = "unicorn",
                        targetId = u.name,
                    )
                )
            }
        }

        // 5. Watch trackers
        for (tr in snap.trackers) {
            for (item in tr.items) {
                if (item.name.lowercase().contains(q) ||
                    item.question.lowercase().contains(q) ||
                    item.latest?.text?.lowercase()?.contains(q) == true
                ) {
                    results.add(
                        SearchHit(
                            id = "tracker-${tr.id}-${item.id}",
                            category = "追踪 · ${tr.title.take(10)}",
                            title = item.name,
                            subtitle = item.statusLabel.ifBlank { item.question }.take(90),
                            targetKind = "tracker",
                            targetId = tr.id,
                        )
                    )
                }
            }
        }

        return results.take(limit)
    }

    private fun fetchString(url: String, noCache: Boolean): String? {
        val builder = Request.Builder().url(url)
        if (noCache) builder.cacheControl(CacheControl.FORCE_NETWORK)
        return runCatching {
            client.newCall(builder.build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use null
                resp.body?.string()
            }
        }.getOrNull()
    }

    companion object {
        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(12, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .followRedirects(true)
            .build()
    }
}
