package io.github.hrvergilyogurt.aiweekly.data.prefs

import android.content.Context
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import io.github.hrvergilyogurt.aiweekly.data.model.AppJson
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.MapSerializer
import kotlinx.serialization.builtins.serializer

private val Context.aiwDataStore by preferencesDataStore(name = "aiweekly_prefs")

enum class ThemeMode { SYSTEM, LIGHT, DARK }

@Serializable
data class BookmarkEntry(
    val key: String,
    val kind: String, // "issue_article" | "special" | "front"
    val issueNo: Int? = null,
    val targetId: String,
    val title: String,
    val section: String,
    val savedAt: Long = System.currentTimeMillis(),
)

@Serializable
data class ReadingProgress(
    val key: String,
    val title: String,
    val section: String,
    val kind: String,
    val issueNo: Int? = null,
    val targetId: String,
    val firstItemIndex: Int = 0,
    val percent: Int = 0,
    val updatedAt: Long = System.currentTimeMillis(),
)

data class UserLibraryState(
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val fontScale: Float = 1.0f,
    val useSerifBody: Boolean = false,
    val lastSyncEpochMs: Long = 0L,
    val bookmarks: List<BookmarkEntry> = emptyList(),
    val progress: Map<String, ReadingProgress> = emptyMap(),
)

class UserLibraryStore(private val context: Context) {

    private object Keys {
        val THEME = stringPreferencesKey("theme_mode")
        val FONT_SCALE = floatPreferencesKey("font_scale")
        val SERIF_BODY = booleanPreferencesKey("serif_body")
        val LAST_SYNC = longPreferencesKey("last_sync_ms")
        val BOOKMARKS = stringPreferencesKey("bookmarks_json")
        val PROGRESS = stringPreferencesKey("progress_json")
    }

    val state: Flow<UserLibraryState> = context.aiwDataStore.data.map { prefs ->
        val theme = runCatching { ThemeMode.valueOf(prefs[Keys.THEME] ?: "SYSTEM") }
            .getOrDefault(ThemeMode.SYSTEM)
        val bookmarks = prefs[Keys.BOOKMARKS]?.let { raw ->
            runCatching {
                AppJson.decodeFromString(ListSerializer(BookmarkEntry.serializer()), raw)
            }.getOrNull()
        }.orEmpty()
        val progress = prefs[Keys.PROGRESS]?.let { raw ->
            runCatching {
                AppJson.decodeFromString(MapSerializer(String.serializer(), ReadingProgress.serializer()), raw)
            }.getOrNull()
        }.orEmpty()
        UserLibraryState(
            themeMode = theme,
            fontScale = prefs[Keys.FONT_SCALE] ?: 1.0f,
            useSerifBody = prefs[Keys.SERIF_BODY] ?: false,
            lastSyncEpochMs = prefs[Keys.LAST_SYNC] ?: 0L,
            bookmarks = bookmarks.sortedByDescending { it.savedAt },
            progress = progress,
        )
    }

    suspend fun setThemeMode(mode: ThemeMode) {
        context.aiwDataStore.edit { it[Keys.THEME] = mode.name }
    }

    suspend fun setFontScale(scale: Float) {
        context.aiwDataStore.edit { it[Keys.FONT_SCALE] = scale.coerceIn(0.9f, 1.4f) }
    }

    suspend fun setUseSerifBody(serif: Boolean) {
        context.aiwDataStore.edit { it[Keys.SERIF_BODY] = serif }
    }

    suspend fun markSyncedNow() {
        context.aiwDataStore.edit { it[Keys.LAST_SYNC] = System.currentTimeMillis() }
    }

    suspend fun toggleBookmark(entry: BookmarkEntry) {
        context.aiwDataStore.edit { prefs ->
            val current = prefs[Keys.BOOKMARKS]?.let { raw ->
                runCatching {
                    AppJson.decodeFromString(ListSerializer(BookmarkEntry.serializer()), raw)
                }.getOrNull()
            }.orEmpty().toMutableList()

            val idx = current.indexOfFirst { it.key == entry.key }
            if (idx >= 0) {
                current.removeAt(idx)
            } else {
                current.add(0, entry.copy(savedAt = System.currentTimeMillis()))
            }
            prefs[Keys.BOOKMARKS] = AppJson.encodeToString(
                ListSerializer(BookmarkEntry.serializer()),
                current.take(200),
            )
        }
    }

    suspend fun saveProgress(entry: ReadingProgress) {
        context.aiwDataStore.edit { prefs ->
            val current = prefs[Keys.PROGRESS]?.let { raw ->
                runCatching {
                    AppJson.decodeFromString(MapSerializer(String.serializer(), ReadingProgress.serializer()), raw)
                }.getOrNull()
            }.orEmpty().toMutableMap()
            current[entry.key] = entry.copy(updatedAt = System.currentTimeMillis())
            // 保留最近阅读的 120 篇
            val trimmed = current.entries
                .sortedByDescending { it.value.updatedAt }
                .take(120)
                .associate { it.key to it.value }
            prefs[Keys.PROGRESS] = AppJson.encodeToString(
                MapSerializer(String.serializer(), ReadingProgress.serializer()),
                trimmed,
            )
        }
    }

    suspend fun clearHistory() {
        context.aiwDataStore.edit { it.remove(Keys.PROGRESS) }
    }
}
