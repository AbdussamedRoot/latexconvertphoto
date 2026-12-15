# Eigene Klassen vollständig behalten (Datenmodelle für kotlinx.serialization, Compose-Oberfläche).
# R8 verkleinert und optimiert trotzdem alle Bibliotheken (Compose, Icons, OkHttp, ML Kit).
-keep class de.notiz2paper.app.** { *; }
-keepattributes *Annotation*, InnerClasses, Signature
-dontwarn org.bouncycastle.**
-dontwarn org.conscrypt.**
-dontwarn org.openjsse.**
