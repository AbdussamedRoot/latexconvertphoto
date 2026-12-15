package de.notiz2paper.app.ui

import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BrokenImage
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Abschnitt
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// ------------------------------------------------------------------ Farben und Thema

val Blau = Color(0xFF1F4E79)
val Hellblau = Color(0xFF2E75B6)
val Rot = Color(0xFFC62828)
val Gelb = Color(0xFFF9A825)
val Gruen = Color(0xFF2E7D32)

@Composable
fun Notiz2PaperThema(inhalt: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Blau, secondary = Hellblau, tertiary = Color(0xFF00796B),
            primaryContainer = Color(0xFFD6E4F5), secondaryContainer = Color(0xFFE3EEF9),
            background = Color(0xFFF8F9FC), surface = Color.White, error = Rot,
        ),
        content = inhalt,
    )
}

fun ampelFarbe(ampel: String?): Color = when (ampel) {
    "rot" -> Rot
    "gelb" -> Gelb
    "gruen" -> Gruen
    else -> Color.Gray
}

fun ampelText(ampel: String?): String = when (ampel) {
    "rot" -> "unsicher"
    "gelb" -> "prüfen"
    "gruen" -> "sicher"
    else -> "–"
}

@Composable
fun AmpelPunkt(ampel: String?, groesse: Int = 12) {
    Box(Modifier.size(groesse.dp).clip(CircleShape).background(ampelFarbe(ampel)))
}

val ABSCHNITT_NAMEN = mapOf(
    "einleitung" to "Einleitung", "setup" to "Setup", "rechnung" to "Rechnung", "ergebnisse" to "Ergebnisse",
    "diskussion" to "Diskussion", "anhang" to "Anhang", "frei" to "Abschnitt",
)

fun abschnittTitel(a: Abschnitt): String = a.titel.ifBlank { ABSCHNITT_NAMEN[a.art] ?: a.art }

val BLOCK_NAMEN = mapOf(
    "text" to "Text", "formel" to "Formel", "herleitung" to "Rechnung", "bild" to "Skizze", "kasten" to "Kasten",
    "todo" to "Hinweis", "roh" to "LaTeX", "randnotiz" to "Randnotiz",
)

fun Throwable.meldung(): String = message?.takeIf { it.isNotBlank() } ?: javaClass.simpleName

// ------------------------------------------------------------------ Laden mit Fehleranzeige

class Ladung<T> {
    var daten by mutableStateOf<T?>(null)
    var fehler by mutableStateOf<String?>(null)
    var laedt by mutableStateOf(false)
    var neuLaden: () -> Unit = {}
}

@Composable
fun <T> rememberLadung(vararg keys: Any?, laden: suspend () -> T): Ladung<T> {
    val l = remember(*keys) { Ladung<T>() }
    val scope = rememberCoroutineScope()
    l.neuLaden = {
        scope.launch {
            l.laedt = true
            l.fehler = null
            try {
                l.daten = laden()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                l.fehler = e.meldung()
            } finally {
                l.laedt = false
            }
        }
    }
    LaunchedEffect(*keys) { l.neuLaden() }
    return l
}

@Composable
fun Laden(text: String = "Lädt …", modifier: Modifier = Modifier.fillMaxSize()) {
    Column(modifier, verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
        CircularProgressIndicator()
        Spacer(Modifier.height(12.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center)
    }
}

@Composable
fun FehlerKarte(text: String, modifier: Modifier = Modifier, onNochmal: (() -> Unit)? = null) {
    Card(modifier.fillMaxWidth().padding(16.dp), colors = CardDefaults.cardColors(containerColor = Color(0xFFFDECEA))) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.Top) {
            Icon(Icons.Default.ErrorOutline, null, tint = Rot)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(text, style = MaterialTheme.typography.bodyMedium)
                if (onNochmal != null) {
                    Spacer(Modifier.height(8.dp))
                    Button(onClick = onNochmal) { Text("Nochmal versuchen") }
                }
            }
        }
    }
}

@Composable
fun HinweisKarte(titel: String, text: String, farbe: Color = Color(0xFFE3EEF9), modifier: Modifier = Modifier) {
    Card(modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = farbe), shape = RoundedCornerShape(12.dp)) {
        Column(Modifier.padding(14.dp)) {
            Text(titel, fontWeight = FontWeight.SemiBold)
            if (text.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(text, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

// ------------------------------------------------------------------ Bilder vom PC

class Bild(val bitmap: ImageBitmap, val faktor: Double?, val breite: Int, val hoehe: Int)

object BildCache {
    private val lru = object : LruCache<String, Bild>(48 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bild) = value.breite * value.hoehe * 4
    }

    fun holen(pfad: String): Bild? = lru.get(pfad)
    fun vergessen(praefix: String) {
        lru.snapshot().keys.filter { it.startsWith(praefix) }.forEach { lru.remove(it) }
    }

    suspend fun laden(pfad: String): Bild {
        lru.get(pfad)?.let { return it }
        val (daten, kopf) = Dienste.api.bytes(pfad)
        val bild = withContext(Dispatchers.Default) {
            val opt = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(daten, 0, daten.size, opt)
            var stufe = 1
            while (opt.outWidth / stufe > 4096 || opt.outHeight / stufe > 4096) stufe *= 2
            val bmp = BitmapFactory.decodeByteArray(daten, 0, daten.size, BitmapFactory.Options().apply { inSampleSize = stufe })
                ?: throw IllegalStateException("Bild nicht lesbar")
            Bild(bmp.asImageBitmap(), kopf["X-N2P-Faktor"]?.toDoubleOrNull()?.div(stufe), bmp.width, bmp.height)
        }
        lru.put(pfad, bild)
        return bild
    }
}

/** Lädt ein Bild vom PC (mit Token) und zeigt es an. */
@Composable
fun ServerBild(
    pfad: String,
    modifier: Modifier = Modifier,
    contentScale: ContentScale = ContentScale.Fit,
    beschreibung: String? = null,
    ueberlagerung: (@Composable (Bild) -> Unit)? = null,
) {
    var bild by remember(pfad) { mutableStateOf(BildCache.holen(pfad)) }
    var fehler by remember(pfad) { mutableStateOf(false) }
    LaunchedEffect(pfad) {
        if (bild == null) {
            try {
                bild = BildCache.laden(pfad)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                fehler = true
            }
        }
    }
    val b = bild
    when {
        b != null -> Box(modifier) {
            Image(b.bitmap, beschreibung, Modifier.fillMaxWidth(), contentScale = contentScale)
            ueberlagerung?.invoke(b)
        }
        fehler -> Box(modifier.height(80.dp), contentAlignment = Alignment.Center) {
            Icon(Icons.Default.BrokenImage, "Bild nicht verfügbar", tint = Color.Gray)
        }
        else -> Box(modifier.height(80.dp), contentAlignment = Alignment.Center) {
            CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
        }
    }
}
