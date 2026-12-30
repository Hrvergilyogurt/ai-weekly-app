package io.github.hrvergilyogurt.aiweekly

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.decode.DataSource
import coil.decode.ImageSource
import coil.decode.SvgDecoder
import coil.fetch.FetchResult
import coil.fetch.Fetcher
import coil.fetch.SourceResult
import coil.request.Options
import io.github.hrvergilyogurt.aiweekly.data.local.BlobResolver
import io.github.hrvergilyogurt.aiweekly.data.local.SeedAndMirrorStore
import io.github.hrvergilyogurt.aiweekly.data.prefs.UserLibraryStore
import io.github.hrvergilyogurt.aiweekly.data.sync.FeedSyncRepository
import io.github.hrvergilyogurt.aiweekly.data.sync.PdfCacheManager
import okio.Buffer
import java.io.File

data class BlobImageRequest(val urlOrId: String)

class AIWeeklyApp : Application(), ImageLoaderFactory {

    lateinit var assetStore: SeedAndMirrorStore
        private set
    lateinit var blobResolver: BlobResolver
        private set
    lateinit var pdfCache: PdfCacheManager
        private set
    lateinit var repository: FeedSyncRepository
        private set
    lateinit var libraryStore: UserLibraryStore
        private set

    override fun onCreate() {
        super.onCreate()
        assetStore = SeedAndMirrorStore(
            mirrorDir = File(filesDir, "mirror"),
            assets = assets,
        )
        blobResolver = BlobResolver(
            store = assetStore,
            baseUrl = BuildConfig.FEED_BASE_URL,
        )
        pdfCache = PdfCacheManager(
            pdfDir = File(filesDir, "pdf"),
            baseUrl = BuildConfig.FEED_BASE_URL,
        )
        repository = FeedSyncRepository(
            store = assetStore,
            blobResolver = blobResolver,
            pdfCache = pdfCache,
            baseUrl = BuildConfig.FEED_BASE_URL,
        )
        libraryStore = UserLibraryStore(this)
    }

    override fun newImageLoader(): ImageLoader {
        return ImageLoader.Builder(this)
            .components {
                add(SvgDecoder.Factory())
                add(BlobFetcherFactory(repository, blobResolver))
            }
            .crossfade(true)
            .build()
    }

    private class BlobFetcherFactory(
        private val repository: FeedSyncRepository,
        private val blobResolver: BlobResolver,
    ) : Fetcher.Factory<BlobImageRequest> {
        override fun create(
            data: BlobImageRequest,
            options: Options,
            imageLoader: ImageLoader,
        ): Fetcher = BlobFetcher(data.urlOrId, repository, blobResolver, options.context)
    }

    private class BlobFetcher(
        private val urlOrId: String,
        private val repository: FeedSyncRepository,
        private val blobResolver: BlobResolver,
        private val context: android.content.Context,
    ) : Fetcher {
        override suspend fun fetch(): FetchResult? {
            val localPath = blobResolver.resolveLocalRelPath(urlOrId)
            val wasLocal = localPath != null && repository.store.exists(localPath)
            val bytes = repository.loadOrFetchBlobBytes(urlOrId) ?: return null
            val mime = guessMime(localPath ?: urlOrId, bytes)
            val buffer = Buffer().write(bytes)
            return SourceResult(
                source = ImageSource(source = buffer, context = context),
                mimeType = mime,
                dataSource = if (wasLocal) DataSource.DISK else DataSource.NETWORK,
            )
        }

        private fun guessMime(path: String, bytes: ByteArray): String {
            val lower = path.lowercase()
            if (lower.endsWith(".svg")) return "image/svg+xml"
            if (lower.endsWith(".png")) return "image/png"
            if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg"
            if (lower.endsWith(".webp")) return "image/webp"
            val head = bytes.take(200).toByteArray().toString(Charsets.UTF_8).trimStart()
            if (head.startsWith("<svg") || head.contains("<svg")) return "image/svg+xml"
            return "image/png"
        }
    }
}
