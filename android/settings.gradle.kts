pluginManagement {
    repositories {
        google()
        // Googles Spiegel von Maven Central (weniger Drosselung bei großen Dateien)
        maven("https://maven-central.storage-download.googleapis.com/maven2")
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        // Googles Spiegel von Maven Central (weniger Drosselung bei großen Dateien)
        maven("https://maven-central.storage-download.googleapis.com/maven2")
        mavenCentral()
    }
}
rootProject.name = "Notiz2Paper"
include(":app")
