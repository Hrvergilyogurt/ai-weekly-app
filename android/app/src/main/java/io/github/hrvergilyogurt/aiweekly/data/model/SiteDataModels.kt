package io.github.hrvergilyogurt.aiweekly.data.model

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject

@Serializable
data class UnicornMeta(
    val asOf: String = "",
    val count: Int = 0,
    val note: String = "",
    val rosterAsset: String = "",
    val updatedAt: String = "",
    val week: JsonElement? = null,
)

@Serializable
data class UnicornCompany(
    val name: String = "",
    val region: String = "",
    val country: String = "",
    val layer: String = "",
    val what: String = "",
    val `val`: String = "",
    val valUsd: Double? = null,
    val basis: String = "",
    val date: String = "",
    val round: String = "",
    val higher: String = "",
    val status: String = "",
    val note: String = "",
    val added: String = "",
    val src: JsonElement? = null,
)

@Serializable
data class UnicornRosterPayload(
    val asOf: String = "",
    val count: Int = 0,
    val updatedAt: String = "",
    val roster: List<UnicornCompany> = emptyList(),
)

@Serializable
data class WatchGroup(
    val id: String = "",
    val name: String = "",
)

@Serializable
data class WatchEventNote(
    val date: String = "",
    val text: String = "",
)

@Serializable
data class WatchItem(
    val id: String = "",
    val group: String = "",
    val name: String = "",
    val question: String = "",
    val pro: String = "",
    val con: String = "",
    val status: String = "",
    val statusLabel: String = "",
    val `when`: String = "",
    val whenLabel: String = "",
    val latest: WatchEventNote? = null,
    val history: List<WatchEventNote> = emptyList(),
    val sources: List<SourceRef> = emptyList(),
)

@Serializable
data class WatchLogEntry(
    val at: String = "",
    val text: String = "",
)

@Serializable
data class WatchTracker(
    val id: String = "",
    val title: String = "",
    val asOf: String = "",
    val intro: String = "",
    val note: String = "",
    val special: String = "",
    val updatedAt: String = "",
    val groups: List<WatchGroup> = emptyList(),
    val items: List<WatchItem> = emptyList(),
    val log: List<WatchLogEntry> = emptyList(),
)

@Serializable
data class ProgressIndicator(
    val name: String = "",
    val value: String = "",
    val date: String = "",
    val trend: String = "",
    val region: String = "",
    val ring: String = "",
    val note: String = "",
    val src: JsonElement? = null,
)

@Serializable
data class ProgressData(
    val asOf: String = "",
    val updatedAt: String = "",
    val indicators: List<ProgressIndicator> = emptyList(),
    val sources: JsonObject? = null,
)

@Serializable
data class DomesticChangelogItem(
    val date: String = "",
    val text: String = "",
)

@Serializable
data class DomesticSegment(
    val id: String = "",
    val name: String = "",
    val chain: String = "",
    val status: String = "",
    val benchmark: String = "",
    val bottleneck: String = "",
    val summary: String = "",
    val note: String = "",
    val reading: String = "",
)

@Serializable
data class DomesticData(
    val asOf: String = "",
    val title: String = "",
    val intro: String = "",
    val method: JsonElement? = null,
    val summary: JsonElement? = null,
    val changelog: List<DomesticChangelogItem> = emptyList(),
    val segments: List<DomesticSegment> = emptyList(),
)

@Serializable
data class IndustryCardMeta(
    val date: String = "",
    val sub: String = "",
    val note: String = "",
    val kicker: String = "",
    val lede: String = "",
)

@Serializable
data class IndustryData(
    val asOf: String = "",
    val updatedAt: String = "",
    val cards: Map<String, IndustryCardMeta> = emptyMap(),
)
