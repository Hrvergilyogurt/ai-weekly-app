import java.io.File
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

fun loadLocalSigningProps(): Properties? {
    val userHome = System.getProperty("user.home")
    val file = File(userHome, ".keystore/aiweekly-signing.properties")
    if (!file.exists()) return null
    return Properties().apply {
        file.inputStream().use { load(it) }
    }
}

val envKeystorePath = System.getenv("ANDROID_KEYSTORE_PATH")
val envKeystorePwd = System.getenv("ANDROID_KEYSTORE_PASSWORD")
val envKeyAlias = System.getenv("ANDROID_KEY_ALIAS")
val envKeyPwd = System.getenv("ANDROID_KEY_PASSWORD")
val localSigning = if (envKeystorePath.isNullOrBlank()) loadLocalSigningProps() else null

val hasReleaseSigning = (!envKeystorePath.isNullOrBlank() && File(envKeystorePath).exists() &&
    !envKeystorePwd.isNullOrBlank() && !envKeyAlias.isNullOrBlank() && !envKeyPwd.isNullOrBlank()) ||
    (localSigning != null && File(localSigning.getProperty("storeFile", "")).exists())

android {
    namespace = "io.github.hrvergilyogurt.aiweekly"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.hrvergilyogurt.aiweekly"
        minSdk = 26
        targetSdk = 35
        versionCode = 10000
        versionName = "1.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField(
            "String",
            "FEED_BASE_URL",
            "\"https://hrvergilyogurt.github.io/ai-weekly-app\""
        )
    }

    signingConfigs {
        create("release") {
            if (!envKeystorePath.isNullOrBlank() && File(envKeystorePath).exists()) {
                storeFile = File(envKeystorePath)
                storePassword = envKeystorePwd
                keyAlias = envKeyAlias
                keyPassword = envKeyPwd
            } else if (localSigning != null) {
                storeFile = File(localSigning.getProperty("storeFile"))
                storePassword = localSigning.getProperty("storePassword")
                keyAlias = localSigning.getProperty("keyAlias")
                keyPassword = localSigning.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            signingConfig = if (hasReleaseSigning) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    androidResources {
        noCompress += listOf("woff2", "ttf")
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }

    lint {
        abortOnError = false
        checkReleaseBuilds = true
    }

    testOptions {
        unitTests.all {
            it.systemProperty("aiweekly.docsDir", File(rootProject.projectDir, "../docs").canonicalPath)
            it.systemProperty("aiweekly.seedDir", File(project.projectDir, "src/main/assets/seed").canonicalPath)
        }
    }
}

tasks.register<Exec>("syncAndroidSeed") {
    workingDir = rootProject.projectDir.parentFile
    commandLine("python3", "scripts/sync_android_seed.py")
}

tasks.named("preBuild") {
    dependsOn("syncAndroidSeed")
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.androidx.webkit)
    implementation(libs.androidx.browser)

    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.foundation)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons.extended)
    debugImplementation(libs.androidx.compose.ui.tooling)

    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.okhttp)
    implementation(libs.coil.compose)
    implementation(libs.coil.svg)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.okhttp.mockwebserver)
}
