package io.github.hrvergilyogurt.aiweekly.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

@Serializable
data class ArticleArt(
    val url: String = "",
    val file: String = "",
    val alt: String = "",
    val caption: String = "",
    val credit: String = "",
)

@Serializable
data class ArticleFigure(
    val url: String = "",
    val file: String = "",
    val title: String = "",
    val alt: String = "",
    val caption: String = "",
    val after: String = "",
    val span: String = "",
    val kind: String = "",
)

@Serializable
data class Article(
    val id: String = "",
    val slug: String = "",
    val section: String = "",
    val column: String = "",
    val kicker: String = "",
    val title: String = "",
    val sub: String = "",
    val subtitle: String = "",
    val deck: String = "",
    val dek: String = "",
    val lead: String = "",
    val summary: String = "",
    val abstract: String = "",
    @SerialName("core_thesis") val coreThesis: String = "",
    val byline: String = "",
    val author: String = "",
    val authors: List<String> = emptyList(),
    val minutes: Int = 0,
    @SerialName("reading_time") val readingTime: Int = 0,
    val day: String = "",
    val asOf: String = "",
    val issueLabel: String = "",
    val module: String = "",
    val tracker: String = "",
    val updatedAt: String = "",
    val art: ArticleArt? = null,
    val figures: List<ArticleFigure> = emptyList(),
    val body: List<JsonObject> = emptyList(),
    val sources: List<SourceRef> = emptyList(),
    val related: JsonElement? = null,
) {
    val stableId: String
        get() = id.ifBlank { slug.ifBlank { title.hashCode().toString() } }

    val displayDeck: String
        get() = deck.ifBlank { dek.ifBlank { lead.ifBlank { summary.ifBlank { abstract.ifBlank { sub.ifBlank { subtitle } } } } } }

    val displaySection: String
        get() = section.ifBlank { column.ifBlank { kicker.ifBlank { "正文" } } }

    val displayAuthor: String
        get() = byline.ifBlank { author.ifBlank { authors.joinToString("、") } }

    val displayMinutes: Int
        get() = if (minutes > 0) minutes else readingTime

    val parsedBlocks: List<ArticleBlock>
        get() = body.map(::parseArticleBlock)

    val relatedLinks: List<Pair<String, String>>
        get() {
            val arr = related as? JsonArray ?: return emptyList()
            return arr.mapNotNull { el ->
                when (el) {
                    is JsonObject -> {
                        val label = el.str("title", "label", "name", "text")
                        val target = el.str("url", "id", "slug", "anchor")
                        if (label.isBlank()) null else label to target
                    }
                    is JsonPrimitive -> {
                        val s = el.contentOrNull.orEmpty()
                        if (s.isBlank()) null else s to ""
                    }
                    else -> null
                }
            }
        }

    fun plainTextSummary(): String = buildString {
        append(title)
        append(' ')
        append(displayDeck)
        append(' ')
        append(coreThesis)
        append(' ')
        append(displaySection)
        append(' ')
        for (block in parsedBlocks) {
            append(block.searchableText())
            append(' ')
        }
    }
}

sealed interface ArticleBlock {
    fun searchableText(): String

    data class Paragraph(val text: String) : ArticleBlock {
        override fun searchableText() = text
    }

    data class Heading(val text: String) : ArticleBlock {
        override fun searchableText() = text
    }

    data class BulletList(val items: List<ListEntry>) : ArticleBlock {
        override fun searchableText() = items.joinToString(" ") { "${it.lead} ${it.detail}" }
    }

    data class DataTable(
        val caption: String,
        val headers: List<String>,
        val rows: List<List<String>>,
        val note: String,
    ) : ArticleBlock {
        override fun searchableText() = buildString {
            append(caption); append(' ')
            append(headers.joinToString(" ")); append(' ')
            rows.forEach { append(it.joinToString(" ")); append(' ') }
            append(note)
        }
    }

    data class DebateAsk(
        val question: String,
        val answer: String,
        val prompt: String,
    ) : ArticleBlock {
        override fun searchableText() = "$question $answer $prompt"
    }

    data class StatsGrid(val items: List<StatCell>) : ArticleBlock {
        override fun searchableText() = items.joinToString(" ") { "${it.value} ${it.label}" }
    }

    data class FormulaBox(val formula: String, val note: String) : ArticleBlock {
        override fun searchableText() = "$formula $note"
    }

    data class StepsChain(val items: List<ListEntry>) : ArticleBlock {
        override fun searchableText() = items.joinToString(" ") { "${it.lead} ${it.detail}" }
    }

    data class PullQuote(val text: String, val by: String) : ArticleBlock {
        override fun searchableText() = "$text $by"
    }

    data class MethodNote(val text: String) : ArticleBlock {
        override fun searchableText() = text
    }

    data class Unknown(val rawType: String, val text: String) : ArticleBlock {
        override fun searchableText() = text
    }
}

data class ListEntry(
    val lead: String = "",
    val detail: String = "",
)

data class StatCell(
    val value: String,
    val label: String,
)

private fun parseListEntries(arr: JsonArray?): List<ListEntry> {
    if (arr == null) return emptyList()
    return arr.mapNotNull { el ->
        when (el) {
            is JsonPrimitive -> {
                val txt = el.contentOrNull.orEmpty()
                if (txt.isBlank()) null else ListEntry(detail = txt)
            }
            is JsonObject -> {
                val lead = el.str("v", "name", "title", "key", "k")
                val detail = el.str("l", "note", "text", "desc", "value")
                if (lead.isBlank() && detail.isBlank()) null else ListEntry(lead, detail)
            }
            else -> null
        }
    }
}

fun parseArticleBlock(obj: JsonObject): ArticleBlock {
    val rawType = (obj["t"] ?: obj["type"])?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
    return when (rawType) {
        "p" -> ArticleBlock.Paragraph(obj.str("text"))
        "h" -> ArticleBlock.Heading(obj.str("text"))
        "list" -> ArticleBlock.BulletList(parseListEntries(obj["items"] as? JsonArray))
        "table" -> {
            val headers = obj.strList("head").ifEmpty { obj.strList("headers") }
            val rows = (obj["rows"] as? JsonArray)?.mapNotNull { rowEl ->
                when (rowEl) {
                    is JsonArray -> rowEl.map { it.toDisplayString() }
                    else -> null
                }
            }.orEmpty()
            ArticleBlock.DataTable(
                caption = obj.str("cap"),
                headers = headers,
                rows = rows,
                note = obj.str("note"),
            )
        }
        "ask" -> ArticleBlock.DebateAsk(
            question = obj.str("q"),
            answer = obj.str("a"),
            prompt = obj.str("text"),
        )
        "stats" -> {
            val cells = (obj["items"] as? JsonArray)?.mapNotNull { el ->
                if (el is JsonObject) {
                    val v = el.str("v", "value", "num")
                    val l = el.str("l", "label", "text", "name")
                    if (v.isBlank() && l.isBlank()) null else StatCell(v, l)
                } else null
            }.orEmpty()
            ArticleBlock.StatsGrid(cells)
        }
        "formula" -> ArticleBlock.FormulaBox(
            formula = obj.str("text"),
            note = obj.str("note"),
        )
        "steps" -> ArticleBlock.StepsChain(parseListEntries(obj["items"] as? JsonArray))
        "quote" -> ArticleBlock.PullQuote(
            text = obj.str("text"),
            by = obj.str("by"),
        )
        "note" -> ArticleBlock.MethodNote(obj.str("text"))
        else -> ArticleBlock.Unknown(rawType, obj.str("text"))
    }
}

data class AnchoredArticleContent(
    val blocks: List<ArticleBlock>,
    val figuresAfterBlock: Map<Int, List<ArticleFigure>>,
    val trailingFigures: List<ArticleFigure>,
)

fun anchorFiguresToBlocks(blocks: List<ArticleBlock>, figures: List<ArticleFigure>): AnchoredArticleContent {
    if (figures.isEmpty()) return AnchoredArticleContent(blocks, emptyMap(), emptyList())
    val mapped = mutableMapOf<Int, MutableList<ArticleFigure>>()
    val trailing = mutableListOf<ArticleFigure>()
    for (fig in figures) {
        val anchor = fig.after.trim()
        if (anchor.isEmpty()) {
            trailing.add(fig)
            continue
        }
        val idx = blocks.indexOfFirst { it.searchableText().contains(anchor) }
        if (idx >= 0) {
            mapped.getOrPut(idx) { mutableListOf() }.add(fig)
        } else {
            trailing.add(fig)
        }
    }
    return AnchoredArticleContent(blocks, mapped, trailing)
}
