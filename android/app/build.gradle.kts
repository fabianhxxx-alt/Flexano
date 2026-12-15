plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Version kommt beim Bauen mit: gradle assembleRelease -PappVersion=1.0.0
val appVersion = (project.findProperty("appVersion") as String?) ?: "1.0.0"
val v = appVersion.split(".").map { it.toIntOrNull() ?: 0 } + listOf(0, 0, 0)

android {
    namespace = "app.flexano"
    compileSdk = 35

    defaultConfig {
        applicationId = "app.flexano"
        minSdk = 26
        targetSdk = 35
        versionName = appVersion
        versionCode = v[0] * 10000 + v[1] * 100 + v[2]
    }

    // Signatur-Schlüssel liegt NIE im Repository – er kommt beim Bauen über Umgebungsvariablen
    val ks = System.getenv("FLEXANO_KEYSTORE")
    signingConfigs {
        if (ks != null) {
            create("release") {
                storeFile = file(ks)
                storePassword = System.getenv("FLEXANO_KEYSTORE_PASS")
                keyAlias = System.getenv("FLEXANO_KEY_ALIAS") ?: "flexano"
                keyPassword = System.getenv("FLEXANO_KEYSTORE_PASS")
                storeType = "pkcs12"
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = if (ks != null) signingConfigs.getByName("release") else signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { buildConfig = true }
    packaging { resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" } }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
