# kotlinx.serialization: Modelle behalten
-keepattributes *Annotation*, InnerClasses
-keepclassmembers class de.notiz2paper.app.daten.** { *** Companion; }
-keepclasseswithmembers class de.notiz2paper.app.daten.** { kotlinx.serialization.KSerializer serializer(...); }
-dontwarn org.bouncycastle.**
-dontwarn org.conscrypt.**
-dontwarn org.openjsse.**
