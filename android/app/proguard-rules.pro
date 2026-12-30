# Keep kotlinx.serialization annotations and generated serializers
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}

-keep,includedescriptorclasses class io.github.hrvergilyogurt.aiweekly.data.model.**$$serializer { *; }
-keepclassmembers class io.github.hrvergilyogurt.aiweekly.data.model.** {
    *** Companion;
}
-keepclasseswithmembers class io.github.hrvergilyogurt.aiweekly.data.model.** {
    kotlinx.serialization.KSerializer serializer(...);
}

# OkHttp optional platform warnings
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn javax.annotation.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**
