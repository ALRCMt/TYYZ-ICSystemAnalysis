plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "top.tyyz2415.cardreader"
    compileSdk = 34
    buildToolsVersion = "34.0.0"

    defaultConfig {
        applicationId = "top.tyyz2415.cardreader"
        minSdk = 21
        targetSdk = 34
        versionCode = 15
        versionName = "1.4.1"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    // USB OTG 外接读卡器：CH340 / CP2102 / FTDI 等 USB 串口
    implementation("com.github.mik3y:usb-serial-for-android:3.7.0")
}

// 构建前把仓库里的整个 web 目录同步到 assets（index.html + css/js），保证网页只有一份源码
val syncWebAssets by tasks.registering(Sync::class) {
    from(rootProject.file("../web")) {
        exclude("README.md")
        filesMatching("index.html") {
            // APK 内用本地 file:// 资源，去掉网页版的 ?v= 缓存参数
            filter { line -> line.replace(Regex("\\?v=[0-9A-Za-z]+"), "") }
        }
    }
    into(layout.projectDirectory.dir("src/main/assets"))
}
tasks.named("preBuild") { dependsOn(syncWebAssets) }





