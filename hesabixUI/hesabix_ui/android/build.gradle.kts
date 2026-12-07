import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import org.jetbrains.kotlin.gradle.tasks.KotlinJvmCompile

plugins {
    id("org.jetbrains.kotlin.android") apply false
}

val hesabixGradleMirror: String =
    providers.gradleProperty("hesabix.gradle.mirror")
        .orElse("https://maven.myket.ir")
        .get()
        .trimEnd('/')

// مخازن: اول آینهٔ داخلی (upstream: Maven مایکت)؛ در صورت خطای شبکه، Maven Central و google به‌عنوان fallback.
allprojects {
    repositories {
        // Independent Google Maven mirror for CI environments where dl.google.com is unavailable.
        maven {
            url = uri("https://maven.aliyun.com/repository/google")
            content {
                includeGroupByRegex("com\\.android(\\..*)?")
                includeGroupByRegex("androidx(\\..*)?")
                includeGroupByRegex("com\\.google\\.(android|firebase|gms|mlkit|testing\\.platform|ar)(\\..*)?")
            }
        }
        maven { url = uri("https://maven.aliyun.com/repository/public") }
        // Myket: androidx/* و com/* بدون پیشوند android/maven2
        maven { url = uri("https://maven.myket.ir/") }
        maven { url = uri("${hesabixGradleMirror}/android/maven2/") }
        maven { url = uri("${hesabixGradleMirror}/maven2/") }
        maven { url = uri("${hesabixGradleMirror}/gradle-plugins/") }
        mavenCentral()
        google()
    }
}

val newBuildDir: Directory =
    rootProject.layout.buildDirectory
        .dir("../../build")
        .get()
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)

    afterEvaluate {
        // file_picker 10.3.3 declares Java 11 but retains Kotlin 1.8.
        // Align only this plugin's Kotlin bytecode with its Java target.
        // Keep Kotlin's JVM target validation enabled; no global override.
        if (project.path == ":file_picker") {
            tasks.withType<KotlinJvmCompile>().configureEach {
                compilerOptions.jvmTarget.set(JvmTarget.JVM_11)
            }
        }
        if (project.hasProperty("android")) {
            repositories {
                maven {
            url = uri("https://maven.aliyun.com/repository/google")
            content {
                includeGroupByRegex("com\\.android(\\..*)?")
                includeGroupByRegex("androidx(\\..*)?")
                includeGroupByRegex("com\\.google\\.(android|firebase|gms|mlkit|testing\\.platform|ar)(\\..*)?")
            }
        }
        maven { url = uri("https://maven.aliyun.com/repository/public") }
                maven { url = uri("https://maven.myket.ir/") }
                maven { url = uri("${hesabixGradleMirror}/") }
                maven { url = uri("${hesabixGradleMirror}/android/maven2/") }
                maven { url = uri("${hesabixGradleMirror}/maven2/") }
                maven { url = uri("${hesabixGradleMirror}/gradle-plugins/") }
                mavenCentral()
                google()
            }
        }
    }
}
subprojects {
    project.evaluationDependsOn(":app")

    buildscript {
        repositories {
            maven {
            url = uri("https://maven.aliyun.com/repository/google")
            content {
                includeGroupByRegex("com\\.android(\\..*)?")
                includeGroupByRegex("androidx(\\..*)?")
                includeGroupByRegex("com\\.google\\.(android|firebase|gms|mlkit|testing\\.platform|ar)(\\..*)?")
            }
        }
        maven { url = uri("https://maven.aliyun.com/repository/public") }
            maven { url = uri("https://maven.myket.ir/") }
            maven { url = uri("${hesabixGradleMirror}/") }
            maven { url = uri("${hesabixGradleMirror}/android/maven2/") }
            maven { url = uri("${hesabixGradleMirror}/maven2/") }
            maven { url = uri("${hesabixGradleMirror}/gradle-plugins/") }
            mavenCentral()
            google()
        }
    }
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
