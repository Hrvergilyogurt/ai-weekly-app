package io.github.hrvergilyogurt.aiweekly

import io.github.hrvergilyogurt.aiweekly.data.local.BlobResolver
import io.github.hrvergilyogurt.aiweekly.data.local.SeedAndMirrorStore
import io.github.hrvergilyogurt.aiweekly.data.sync.FeedSyncRepository
import io.github.hrvergilyogurt.aiweekly.data.sync.PdfCacheManager
import io.github.hrvergilyogurt.aiweekly.data.sync.SyncOutcome
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class FeedSyncAndSearchTest {

    private fun sampleManifest(rev: String, latest: String, briefsFile: String, specialsFile: String): String =
        """{"rev":"$rev","latest":"$latest","files":{"briefs":"$briefsFile","specials":"$specialsFile"}}"""

    private fun sampleBriefsJson(day: String, title: String): String =
        """[{"id":"$day","data":{"day":"$day","date":"$day","weekday":"周三","items":[{"tag":"算力","title":"$title","text":"算力供给紧张","why":"资本开支重定价"}]}}]"""

    private fun sampleSpecialsJson(): String =
        """[{"id":"sp-1","data":{"title":"Anthropic 估值研究","column":"特别报道","day":"2026-12-20","deck":"深度拆解现金流","body":[{"t":"p","text":"测试正文"}]}}]"""

    @Test
    fun deltaSyncSkipsUnchangedCollectionsAndBlocksDowngrade() = runTest {
        val seedDir = Files.createTempDirectory("aiw_seed_unit").toFile()
        val mirrorDir = Files.createTempDirectory("aiw_mirror_unit").toFile()
        val pdfDir = Files.createTempDirectory("aiw_pdf_unit").toFile()
        val server = MockWebServer()
        server.start()

        try {
            val baseUrl = server.url("/").toString().trimEnd('/')
            val store = SeedAndMirrorStore(mirrorDir = mirrorDir, seedDir = seedDir)
            store.writeMirrorText("feed.json", sampleManifest("rev1", "2026-12-30", "feed/briefs.aaa.json", "feed/specials.bbb.json"))
            store.writeMirrorText("feed/briefs.aaa.json", sampleBriefsJson("2026-12-30", "今日算力追踪"))
            store.writeMirrorText("feed/specials.bbb.json", sampleSpecialsJson())

            val repo = FeedSyncRepository(
                store = store,
                blobResolver = BlobResolver(store, baseUrl),
                pdfCache = PdfCacheManager(pdfDir, baseUrl),
                baseUrl = baseUrl,
            )
            repo.loadLocalSnapshot()
            assertEquals(1, repo.snapshot.value.briefs.size)

            // 1. 相同 rev：只请求 feed.json，不重复拉取集合
            server.enqueue(
                MockResponse().setBody(sampleManifest("rev1", "2026-12-30", "feed/briefs.aaa.json", "feed/specials.bbb.json"))
            )
            val upToDate = repo.syncNow()
            assertTrue(upToDate is SyncOutcome.UpToDate)
            assertEquals(1, server.requestCount)

            // 2. 更旧日期：防降级拦截
            server.enqueue(
                MockResponse().setBody(sampleManifest("rev0", "2026-12-28", "feed/briefs.old.json", "feed/specials.bbb.json"))
            )
            val downgraded = repo.syncNow()
            assertTrue(downgraded is SyncOutcome.KeptNewerLocal)
            assertEquals(2, server.requestCount)

            // 3. 仅 briefs 哈希变化：只拉取 feed.json + briefs.ccc.json（specials 不重复下载）
            server.enqueue(
                MockResponse().setBody(sampleManifest("rev2", "2026-12-31", "feed/briefs.ccc.json", "feed/specials.bbb.json"))
            )
            server.enqueue(
                MockResponse().setBody(sampleBriefsJson("2026-12-31", "跨年算力资本开支新指引"))
            )
            val updated = repo.syncNow()
            assertTrue(updated is SyncOutcome.Updated)
            updated as SyncOutcome.Updated
            assertEquals(listOf("briefs"), updated.changedCollections)
            assertEquals("2026-12-31", repo.snapshot.value.briefs.first().day)
            assertEquals(4, server.requestCount)

            // 4. 跨库搜索校验
            val briefHits = repo.search("跨年算力")
            assertEquals(1, briefHits.size)
            assertEquals("brief", briefHits.first().targetKind)

            val spHits = repo.search("Anthropic")
            assertEquals(1, spHits.size)
            assertEquals("special", spHits.first().targetKind)
        } finally {
            server.shutdown()
            seedDir.deleteRecursively()
            mirrorDir.deleteRecursively()
            pdfDir.deleteRecursively()
        }
    }
}
