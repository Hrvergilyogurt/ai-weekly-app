package io.github.hrvergilyogurt.aiweekly.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import io.github.hrvergilyogurt.aiweekly.data.prefs.ThemeMode

@Immutable
data class EditorialColors(
    val isDark: Boolean,
    val paper: Color,
    val sheet: Color,
    val ink: Color,
    val ink2: Color,
    val muted: Color,
    val rule: Color,
    val accent: Color,
    val accentSoft: Color,
    val marker: Color,
    val band: Color,
    val bandFg: Color,
    val bandMuted: Color,
    val ok: Color,
    val okSoft: Color,
    val watch: Color,
    val watchSoft: Color,
    val alert: Color,
    val alertSoft: Color,
    val tableStripe: Color,
)

private val LightEditorialColors = EditorialColors(
    isDark = false,
    paper = EditorialLight.Paper,
    sheet = EditorialLight.Sheet,
    ink = EditorialLight.Ink,
    ink2 = EditorialLight.Ink2,
    muted = EditorialLight.Muted,
    rule = EditorialLight.Rule,
    accent = EditorialLight.Accent,
    accentSoft = EditorialLight.AccentSoft,
    marker = EditorialLight.Marker,
    band = EditorialLight.Band,
    bandFg = EditorialLight.BandFg,
    bandMuted = EditorialLight.BandMuted,
    ok = EditorialLight.Ok,
    okSoft = EditorialLight.OkSoft,
    watch = EditorialLight.Watch,
    watchSoft = EditorialLight.WatchSoft,
    alert = EditorialLight.Alert,
    alertSoft = EditorialLight.AlertSoft,
    tableStripe = EditorialLight.TableStripe,
)

private val DarkEditorialColors = EditorialColors(
    isDark = true,
    paper = EditorialDark.Paper,
    sheet = EditorialDark.Sheet,
    ink = EditorialDark.Ink,
    ink2 = EditorialDark.Ink2,
    muted = EditorialDark.Muted,
    rule = EditorialDark.Rule,
    accent = EditorialDark.Accent,
    accentSoft = EditorialDark.AccentSoft,
    marker = EditorialDark.Marker,
    band = EditorialDark.Band,
    bandFg = EditorialDark.BandFg,
    bandMuted = EditorialDark.BandMuted,
    ok = EditorialDark.Ok,
    okSoft = EditorialDark.OkSoft,
    watch = EditorialDark.Watch,
    watchSoft = EditorialDark.WatchSoft,
    alert = EditorialDark.Alert,
    alertSoft = EditorialDark.AlertSoft,
    tableStripe = EditorialDark.TableStripe,
)

val LocalEditorialColors = staticCompositionLocalOf { LightEditorialColors }

val EditorialThemeColors: EditorialColors
    @Composable
    @ReadOnlyComposable
    get() = LocalEditorialColors.current

private val LightScheme = lightColorScheme(
    primary = EditorialLight.Accent,
    onPrimary = Color.White,
    primaryContainer = EditorialLight.AccentSoft,
    onPrimaryContainer = EditorialLight.Band,
    secondary = EditorialLight.Band,
    onSecondary = EditorialLight.BandFg,
    background = EditorialLight.Paper,
    onBackground = EditorialLight.Ink,
    surface = EditorialLight.Sheet,
    onSurface = EditorialLight.Ink,
    surfaceVariant = EditorialLight.Paper,
    onSurfaceVariant = EditorialLight.Ink2,
    outline = EditorialLight.Rule,
    outlineVariant = EditorialLight.Rule,
    error = EditorialLight.Alert,
)

private val DarkScheme = darkColorScheme(
    primary = EditorialDark.Accent,
    onPrimary = Color(0xFF06231C),
    primaryContainer = EditorialDark.AccentSoft,
    onPrimaryContainer = EditorialDark.Ink,
    secondary = EditorialDark.Band,
    onSecondary = EditorialDark.BandFg,
    background = EditorialDark.Paper,
    onBackground = EditorialDark.Ink,
    surface = EditorialDark.Sheet,
    onSurface = EditorialDark.Ink,
    surfaceVariant = Color(0xFF1A2429),
    onSurfaceVariant = EditorialDark.Ink2,
    outline = EditorialDark.Rule,
    outlineVariant = EditorialDark.Rule,
    error = EditorialDark.Alert,
)

@Composable
fun AIWeeklyTheme(
    themeMode: ThemeMode = ThemeMode.SYSTEM,
    content: @Composable () -> Unit,
) {
    val dark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }
    val colors = if (dark) DarkEditorialColors else LightEditorialColors
    val scheme = if (dark) DarkScheme else LightScheme

    CompositionLocalProvider(LocalEditorialColors provides colors) {
        MaterialTheme(
            colorScheme = scheme,
            typography = EditorialTypography,
            content = content,
        )
    }
}
