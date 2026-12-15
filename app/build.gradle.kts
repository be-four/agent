plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}
android {
    namespace = "lab.neuralis"
    compileSdk = 35
    defaultConfig {
        applicationId = "lab.neuralis"
        minSdk = 24
        targetSdk = 34
        versionCode = 3
        versionName = "3.0.0"
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
chaquopy {
    defaultConfig {
        version = "3.11"
        pip { install("certifi==2025.11.12"); install("numpy==1.26.2") }
    }
}
dependencies {
    implementation("androidx.webkit:webkit:1.12.1")
}
