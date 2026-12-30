package io.github.hrvergilyogurt.aiweekly.ui.specials

import android.annotation.SuppressLint
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.webkit.WebViewAssetLoader
import io.github.hrvergilyogurt.aiweekly.BuildConfig
import io.github.hrvergilyogurt.aiweekly.data.local.SeedAndMirrorStore
import io.github.hrvergilyogurt.aiweekly.ui.components.openExternalUrl
import io.github.hrvergilyogurt.aiweekly.ui.theme.EditorialThemeColors

private const val ASSET_HOST = "appassets.androidplatform.net"
private const val ASSET_PREFIX = "/seed/"

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun InteractiveDeskScreen(
    title: String,
    seedRelPath: String,
    assetStore: SeedAndMirrorStore,
    onBack: () -> Unit,
    onNavigateRootTab: (String) -> Unit,
) {
    val c = EditorialThemeColors
    val context = LocalContext.current
    var canGoBack by remember { mutableStateOf(false) }
    var webViewRef by remember { mutableStateOf<WebView?>(null) }

    val assetLoader = remember(assetStore) {
        WebViewAssetLoader.Builder()
            .setDomain(ASSET_HOST)
            .addPathHandler(ASSET_PREFIX, object : WebViewAssetLoader.PathHandler {
                override fun handle(path: String): WebResourceResponse? {
                    val clean = path.substringBefore('?').substringBefore('#').trimStart('/')
                    val candidates = buildList {
                        if (clean.isEmpty()) {
                            add("index.html")
                        } else if (clean.endsWith('/')) {
                            add("${clean}index.html")
                        } else {
                            add(clean)
                            if (!clean.substringAfterLast('/').contains('.')) {
                                add("$clean/index.html")
                            }
                        }
                    }
                    for (cand in candidates) {
                        val stream = assetStore.openInputStream(cand) ?: continue
                        val mime = mimeForPath(cand)
                        val encoding = if (isTextMime(mime)) "UTF-8" else null
                        return WebResourceResponse(mime, encoding, stream)
                    }
                    return null
                }
            })
            .build()
    }

    BackHandler(enabled = canGoBack) {
        webViewRef?.goBack()
    }

    DisposableEffect(Unit) {
        onDispose {
            webViewRef?.destroy()
            webViewRef = null
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Surface(color = c.band, contentColor = c.bandFg) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(
                    onClick = {
                        if (webViewRef?.canGoBack() == true) webViewRef?.goBack() else onBack()
                    }
                ) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回", tint = c.bandFg)
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleSmall,
                        color = c.bandFg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = "离线本地互动引擎",
                        style = MaterialTheme.typography.labelSmall,
                        color = c.bandMuted,
                    )
                }
                IconButton(onClick = onBack) {
                    Icon(Icons.Default.Close, contentDescription = "关闭", tint = c.bandFg)
                }
            }
        }

        AndroidView(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            factory = { ctx ->
                WebView(ctx).apply {
                    settings.javaScriptEnabled = true
                    settings.domStorageEnabled = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    settings.cacheMode = WebSettings.LOAD_DEFAULT
                    settings.builtInZoomControls = true
                    settings.displayZoomControls = false
                    settings.userAgentString = "${settings.userAgentString} AIWeeklyAndroid/${BuildConfig.VERSION_NAME}"

                    webViewClient = object : WebViewClient() {
                        override fun shouldInterceptRequest(
                            view: WebView,
                            request: WebResourceRequest,
                        ): WebResourceResponse? {
                            return assetLoader.shouldInterceptRequest(request.url)
                        }

                        override fun shouldOverrideUrlLoading(
                            view: WebView,
                            request: WebResourceRequest,
                        ): Boolean {
                            val uri = request.url
                            val host = uri.host.orEmpty()
                            if (host == ASSET_HOST) {
                                val p = uri.path.orEmpty()
                                // 拦截回到主站根目录或 hash 的链接，切回原生客户端栏目
                                if (p == "/seed/" || p == "/seed/index.html" || p == "/seed") {
                                    val frag = uri.fragment.orEmpty()
                                    when {
                                        frag == "today" -> onNavigateRootTab("today")
                                        frag.startsWith("special/") -> onNavigateRootTab(frag)
                                        else -> onBack()
                                    }
                                    return true
                                }
                                return false
                            }
                            if (uri.scheme == "http" || uri.scheme == "https") {
                                openExternalUrl(context, uri.toString())
                                return true
                            }
                            return false
                        }

                        override fun onPageFinished(view: WebView, url: String?) {
                            canGoBack = view.canGoBack()
                            // 隐藏网页版安装提示悬浮球与底部栏
                            view.evaluateJavascript(
                                "(function(){var s=document.createElement('style');s.textContent='.aiw-fab-install,.aiw-dock,.aiw-modal-bg{display:none!important}';document.head&&document.head.appendChild(s);})();",
                                null,
                            )
                        }
                    }

                    webViewRef = this
                    val startUrl = "https://$ASSET_HOST$ASSET_PREFIX${seedRelPath.trimStart('/')}"
                    loadUrl(startUrl)
                }
            },
        )
    }
}

private fun mimeForPath(path: String): String {
    return when (path.substringAfterLast('.', "").lowercase()) {
        "html", "htm" -> "text/html"
        "css" -> "text/css"
        "js", "mjs" -> "application/javascript"
        "json" -> "application/json"
        "svg" -> "image/svg+xml"
        "png" -> "image/png"
        "jpg", "jpeg" -> "image/jpeg"
        "webp" -> "image/webp"
        "woff2" -> "font/woff2"
        "woff" -> "font/woff"
        "ttf" -> "font/ttf"
        "webmanifest" -> "application/manifest+json"
        else -> "application/octet-stream"
    }
}

private fun isTextMime(mime: String): Boolean {
    return mime.startsWith("text/") ||
        mime == "application/javascript" ||
        mime == "application/json" ||
        mime == "image/svg+xml"
}
