package io.github.hrvergilyogurt.aiweekly

import io.github.hrvergilyogurt.aiweekly.data.local.BlobResolver
import io.github.hrvergilyogurt.aiweekly.data.local.SeedAndMirrorStore
import io.github.hrvergilyogurt.aiweekly.data.model.AppJson
import io.github.hrvergilyogurt.aiweekly.data.model.Article
import io.github.hrvergilyogurt.aiweekly.data.model.ArticleBlock
import io.github.hrvergilyogurt.aiweekly.data.model.DailyBrief
import io.github.hrvergilyogurt.aiweekly.data.model.DailyChart
import io.github.hrvergilyogurt.aiweekly.data.model.FeedDoc
import io.github.hrvergilyogurt.aiweekly.data.model.FeedManifest
import io.github.hrvergilyogurt.aiweekly.data.model.IssuePayload
import io.github.hrvergilyogurt.aiweekly.data.model.IssueSummary
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornMeta
import io.github.hrvergilyogurt.aiweekly.data.model.UnicornRosterPayload
import io.github.hrvergilyogurt.aiweekly.data.model.WatchTracker
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyChartDataset
import io.github.hrvergilyogurt.aiweekly.data.model.WeeklyDigest
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonElement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/**
 * 直接针对仓库真实 docs/ 产物进行 100% 全量反序列化契约测试：
 * 覆盖全部 7 类集合、60 期简报、46 幅每日一图、9 期正刊全文（全部 241 篇文章）、
 * 32 篇特别报道、382 家独角兽、8 个动态追踪器以及 10 类正文块解析。
 */
class RealDocsContractTest {

    private fun docsDir(): File {
        val prop = System.getProperty("aiweekly.docsDir")
        if (!prop.isNullOrBlank()) {
            val f = File(prop)
            if (f.exists()) return f
        }
        val candidates = listOf(File("../docs"), File("../../docs"), File("docs"))
        return candidates.firstOrNull { File(it, "feed.json").exists() }
            ?: error("找不到 docs/feed.json")
    }

    private fun seedDir(): File {
        val prop = System.getProperty("aiweekly.seedDir")
        if (!prop.isNullOrBlank()) {
            val f = File(prop)
            if (f.exists()) return f
        }
        return File("src/main/assets/seed")
    }

    @Test
    fun parseAllRealCollectionsAndAllNineIssuesWithZeroUnknownBlocks() {
        val docs = docsDir()
        val manifest = AppJson.decodeFromString(
            FeedManifest.serializer(),
            File(docs, "feed.json").readText(Charsets.UTF_8),
        )
        assertTrue("feed.json must have 7 collections", manifest.files.size >= 7)

        val briefs = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(DailyBrief.serializer())),
            File(docs, manifest.files.getValue("briefs")).readText(Charsets.UTF_8),
        )
        assertEquals(60, briefs.size)

        val dcharts = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(DailyChart.serializer())),
            File(docs, manifest.files.getValue("dcharts")).readText(Charsets.UTF_8),
        )
        assertTrue("dcharts count=${dcharts.size}", dcharts.size >= 40)

        val issues = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(IssueSummary.serializer())),
            File(docs, manifest.files.getValue("issues")).readText(Charsets.UTF_8),
        )
        assertTrue("issues count=${issues.size}", issues.size >= 9)

        val weekly = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(WeeklyDigest.serializer())),
            File(docs, manifest.files.getValue("weekly")).readText(Charsets.UTF_8),
        )
        assertTrue("weekly count=${weekly.size}", weekly.size >= 9)

        val specials = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(Article.serializer())),
            File(docs, manifest.files.getValue("specials")).readText(Charsets.UTF_8),
        )
        assertTrue("specials count=${specials.size}", specials.size >= 30)

        val charts = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(WeeklyChartDataset.serializer())),
            File(docs, manifest.files.getValue("charts")).readText(Charsets.UTF_8),
        )
        assertEquals(5, charts.size)

        val sitedata = AppJson.decodeFromString(
            ListSerializer(FeedDoc.serializer(JsonElement.serializer())),
            File(docs, manifest.files.getValue("sitedata")).readText(Charsets.UTF_8),
        )
        val unicornDoc = sitedata.first { it.id == "unicorns" }
        val unicornMeta = AppJson.decodeFromJsonElement(UnicornMeta.serializer(), unicornDoc.data)
        val rosterRaw = File(docs, "_blob/${unicornMeta.rosterAsset}.json").readText(Charsets.UTF_8)
        val roster = AppJson.decodeFromString(UnicornRosterPayload.serializer(), rosterRaw)
        assertTrue("unicorn roster count=${roster.roster.size}", roster.roster.size >= 380)

        val trackers = sitedata.filter { it.id.startsWith("watch-") }.map {
            AppJson.decodeFromJsonElement(WatchTracker.serializer(), it.data)
        }
        assertEquals(8, trackers.size)

        val progress = AppJson.decodeFromJsonElement(
            io.github.hrvergilyogurt.aiweekly.data.model.ProgressData.serializer(),
            sitedata.first { it.id == "progress" }.data,
        )
        assertTrue(progress.indicators.isNotEmpty())

        val domestic = AppJson.decodeFromJsonElement(
            io.github.hrvergilyogurt.aiweekly.data.model.DomesticData.serializer(),
            sitedata.first { it.id == "domestic" }.data,
        )
        assertTrue(domestic.segments.isNotEmpty())

        val industry = AppJson.decodeFromJsonElement(
            io.github.hrvergilyogurt.aiweekly.data.model.IndustryData.serializer(),
            sitedata.first { it.id == "industry" }.data,
        )
        assertTrue(industry.cards.isNotEmpty())

        // 检查全部 32 篇特报与全部 9 期正刊的每一个段落块类型，断言零 Unknown
        var totalArticles = 0
        var totalBlocks = 0
        val unknownTypes = mutableSetOf<String>()

        fun auditArticle(art: Article) {
            totalArticles++
            for (blk in art.parsedBlocks) {
                totalBlocks++
                if (blk is ArticleBlock.Unknown) {
                    unknownTypes.add(blk.rawType)
                }
            }
        }

        specials.forEach { auditArticle(it.data) }

        val seed = seedDir()
        val tempMirror = Files.createTempDirectory("aiw_mirror_test").toFile()
        val store = SeedAndMirrorStore(mirrorDir = tempMirror, seedDir = seed)
        val resolver = BlobResolver(store, "https://hrvergilyogurt.github.io/ai-weekly-app")

        for (issueDoc in issues) {
            val issue = issueDoc.data
            assertNotNull("contentAsset missing for issue ${issue.no}", resolver.resolveLocalRelPath(issue.contentAsset))
            issue.coverArt?.url?.takeIf { it.isNotBlank() }?.let { url ->
                val rel = resolver.resolveLocalRelPath(url)
                assertNotNull("coverArt missing for issue ${issue.no}: $url", rel)
                assertTrue("coverArt not in seed: $rel", store.exists(rel!!))
            }
            issue.pdf?.resolvedId?.takeIf { it.isNotBlank() }?.let { pid ->
                val rel = resolver.resolveLocalRelPath(pid)
                assertNotNull("pdf mapping missing for issue ${issue.no}: $pid", rel)
                assertTrue("pdf should map under pdf/: $rel", rel!!.startsWith("pdf/"))
            }

            val payloadRaw = File(docs, "_blob/${issue.contentAsset}.json").readText(Charsets.UTF_8)
            val payload = AppJson.decodeFromString(IssuePayload.serializer(), payloadRaw)
            assertTrue("issue ${issue.no} should have articles", payload.articles.isNotEmpty())
            payload.articles.forEach(::auditArticle)
        }

        for (dc in dcharts) {
            val rel = resolver.resolveLocalRelPath(dc.data.url)
            assertNotNull("dchart blob missing for ${dc.data.day}", rel)
            assertTrue("dchart svg missing in seed: $rel", store.exists(rel!!))
        }

        assertTrue("Unexpected unknown article block types: $unknownTypes", unknownTypes.isEmpty())
        assertTrue("Expected >250 total articles, got $totalArticles", totalArticles > 250)
        assertTrue("Expected >3000 total blocks, got $totalBlocks", totalBlocks > 3000)

        tempMirror.deleteRecursively()
    }
}
