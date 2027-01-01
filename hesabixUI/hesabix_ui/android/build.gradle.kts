val hesabixGradleMirror: String =
    providers.gradleProperty("hesabix.gradle.mirror")
        .orElse("https://maven.myket.ir")
        .get()
        .trimEnd('/')

// مخازن: اول آینهٔ داخلی (upstream: Maven مایکت)؛ در صورت خطای شبکه، Maven Central و google به‌عنوان fallback.
allprojects {
    repositories {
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
        if (project.hasProperty("android")) {
            repositories {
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
    buildscript {
        repositories {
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
// Plugin scripts such as android_file_picker read the Flutter Gradle
// extension while they evaluate. Evaluate :app first so that extension exists.
subprojects {
    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
