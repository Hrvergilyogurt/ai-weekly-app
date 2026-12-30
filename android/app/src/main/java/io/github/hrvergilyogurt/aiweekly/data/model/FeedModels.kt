package io.github.hrvergilyogurt.aiweekly.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

val AppJson: Json = Json {
    ignoreUnknownKeys = true
    isLenient = true
    coerceInputValues = true
    explicitNulls = false
}

@Serializable
data class FeedManifest(
    val rev: String = "",
    val latest: String = "",
    val files: Map<String, String> = emptyMap(),
)

@Serializable
data class FeedDoc<T>(
    val id: String = "",
    val data: T,
)

@Serializable
data class SourceRef(
    val label: String = "",
    val level: String = "",
    val url: String = "",
)

fun JsonElement?.asSourceRef(lookup: Map<String, SourceRef> = emptyMap()): SourceRef? {
    return when (this) {
        is JsonObject -> {
            val label = this["label"]?.jsonPrimitive?.contentOrNull.orEmpty()
            val level = this["level"]?.jsonPrimitive?.contentOrNull.orEmpty()
            val url = this["url"]?.jsonPrimitive?.contentOrNull.orEmpty()
            if (label.isBlank() && url.isBlank()) null else SourceRef(label, level, url)
        }
        is JsonPrimitive -> {
            val text = this.contentOrNull?.trim().orEmpty()
            if (text.isEmpty()) null else lookup[text] ?: SourceRef(label = text)
        }
        else -> null
    }
}

fun JsonElement?.asStringValue(): String {
    return when (this) {
        is JsonPrimitive -> this.contentOrNull.orEmpty()
        else -> ""
    }
}

fun JsonObject.str(vararg keys: String): String {
    for (k in keys) {
        val v = this[k]
        if (v is JsonPrimitive) {
            val s = v.contentOrNull
            if (!s.isNullOrBlank()) return s
        }
    }
    return ""
}

fun JsonObject.strList(key: String): List<String> {
    val arr = this[key] as? JsonArray ?: return emptyList()
    return arr.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.filter { it.isNotBlank() }
}

@Serializable
data class GeneratedMeta(
    val at: String = "",
    val by: String = "",
)

@Serializable
data class BriefPick(
    val from: String = "",
    val title: String = "",
    val text: String = "",
    val src: JsonElement? = null,
) {
    val sourceRef: SourceRef? get() = src.asSourceRef()
}

@Serializable
data class BriefItem(
    val tag: String = "",
    val title: String = "",
    val text: String = "",
    val why: String = "",
    val link: JsonElement? = null,
    val srcs: List<SourceRef> = emptyList(),
) {
    val linkLabel: String
        get() = when (link) {
            is JsonObject -> link["label"]?.jsonPrimitive?.contentOrNull.orEmpty()
            is JsonPrimitive -> link.contentOrNull.orEmpty()
            else -> ""
        }

    val linkView: String
        get() = (link as? JsonObject)?.get("view")?.jsonPrimitive?.contentOrNull.orEmpty()
}

@Serializable
data class BriefWatch(
    @SerialName("when") val whenText: String = "",
    val text: String = "",
)

@Serializable
data class BriefFigure(
    val value: String = "",
    val unit: String = "",
    val text: String = "",
    val src: JsonElement? = null,
) {
    val sourceRef: SourceRef? get() = src.asSourceRef()
}

@Serializable
data class DailyBrief(
    val day: String = "",
    val date: String = "",
    val weekday: String = "",
    val label: String = "",
    val asOf: String = "",
    val generated: GeneratedMeta? = null,
    val figure: BriefFigure? = null,
    val picks: List<BriefPick> = emptyList(),
    val items: List<BriefItem> = emptyList(),
    val watch: List<BriefWatch> = emptyList(),
)

@Serializable
data class DailyChart(
    val day: String = "",
    val date: String = "",
    val weekday: String = "",
    val asOf: String = "",
    val tag: String = "",
    val title: String = "",
    val alt: String = "",
    val caption: String = "",
    val file: String = "",
    val url: String = "",
    val checks: List<String> = emptyList(),
    val read: List<String> = emptyList(),
    val srcs: List<SourceRef> = emptyList(),
    val link: JsonObject? = null,
) {
    val blobId: String
        get() = url.removePrefix("/_blob/").substringBefore('?').substringBefore('#')
}

@Serializable
data class CoverArt(
    val alt: String = "",
    val credit: String = "",
    val file: String = "",
    val url: String = "",
)

@Serializable
data class IssuePdf(
    val id: String = "",
    val name: String = "",
    val pages: Int = 0,
    val sizeBytes: Long = 0L,
    val url: String = "",
) {
    val resolvedId: String
        get() = id.ifBlank { url.removePrefix("/_blob/").substringBefore('?') }
}

@Serializable
data class IssueSummary(
    val no: Int = 0,
    val day: String = "",
    val dateLabel: String = "",
    val asOf: String = "",
    val theme: String = "",
    val contentAsset: String = "",
    val coverArt: CoverArt? = null,
    val pdf: IssuePdf? = null,
    val errata: JsonObject? = null,
    val generated: GeneratedMeta? = null,
)

@Serializable
data class IssueFront(
    val title: String = "",
    val byline: String = "",
    val paras: List<String> = emptyList(),
    val figures: JsonElement? = null,
) {
    val frontStats: List<Pair<String, String>>
        get() {
            val arr = figures as? JsonArray ?: return emptyList()
            return arr.mapNotNull { el ->
                when (el) {
                    is JsonObject -> {
                        val v = el.str("v", "value", "num")
                        val l = el.str("l", "label", "text")
                        if (v.isBlank() && l.isBlank()) null else v to l
                    }
                    else -> null
                }
            }
        }
}

@Serializable
data class IssuePayload(
    val no: Int = 0,
    val day: String = "",
    val dateLabel: String = "",
    val asOf: String = "",
    val theme: String = "",
    val coverArt: CoverArt? = null,
    val pdf: IssuePdf? = null,
    val front: IssueFront? = null,
    val articles: List<Article> = emptyList(),
    val generated: GeneratedMeta? = null,
)

@Serializable
data class WeeklyBubbleDim(
    val id: String = "",
    val name: String = "",
    val key: String = "",
    val status: String = "",
    val text: String = "",
    val src: List<SourceRef> = emptyList(),
)

@Serializable
data class WeeklyBubble(
    val asOf: String = "",
    val dims: List<WeeklyBubbleDim> = emptyList(),
)

@Serializable
data class WeeklyOverviewItem(
    val seg: String = "",
    val headline: String = "",
    val reading: String = "",
    val sources: List<SourceRef> = emptyList(),
)

@Serializable
data class WeeklyMarketLine(
    val lab: String = "",
    val text: String = "",
    val view: String = "",
    val anchor: String = "",
    val n: Int = 0,
)

@Serializable
data class WeeklyMarkets(
    val lines: List<WeeklyMarketLine> = emptyList(),
)

@Serializable
data class WeeklyNewsItem(
    val date: String = "",
    val field: String = "",
    val level: String = "",
    val title: String = "",
    val what: String = "",
    val why: String = "",
    val next: String = "",
    val sources: List<SourceRef> = emptyList(),
)

@Serializable
data class WeeklyAheadItem(
    val date: String = "",
    val event: String = "",
    val watch: String = "",
)

@Serializable
data class WeeklyDigest(
    val no: Int = 0,
    val day: String = "",
    val range: String = "",
    val briefDays: List<String> = emptyList(),
    val bubble: WeeklyBubble? = null,
    val overview: List<WeeklyOverviewItem> = emptyList(),
    val markets: WeeklyMarkets? = null,
    val news: List<WeeklyNewsItem> = emptyList(),
    val ahead: List<WeeklyAheadItem> = emptyList(),
)

@Serializable
data class WeeklyChartDataset(
    val asOf: String = "",
    val report: String = "",
    val updatedAt: String = "",
    val rows: List<JsonObject> = emptyList(),
)

fun JsonElement?.toDisplayString(): String {
    return when (this) {
        null -> ""
        is JsonPrimitive -> this.contentOrNull.orEmpty()
        else -> this.toString()
    }
}

fun JsonObject.numOrZero(key: String): Double =
    this[key]?.jsonPrimitive?.doubleOrNull ?: 0.0

fun JsonObject.intOrZero(key: String): Int =
    this[key]?.jsonPrimitive?.intOrNull ?: 0
