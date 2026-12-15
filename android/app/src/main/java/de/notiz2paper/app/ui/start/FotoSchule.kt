package de.notiz2paper.app.ui.start

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.Gruen
import de.notiz2paper.app.ui.Rot
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** Ein Tipp der Foto-Schule: so ja (links), so nicht (rechts). */
private class Tipp(
    val titel: String,
    val text: String,
    val gut: DrawScope.(TextMeasurer) -> Unit,
    val schlecht: DrawScope.(TextMeasurer) -> Unit,
    val gutText: String,
    val schlechtText: String,
)

// ------------------------------------------------------------------ Zeichen-Helfer

private val Tisch = Color(0xFF8D6E63)
private val Papier = Color(0xFFFFFDF7)
private val Karo = Color(0xFFBBD3EE)
private val Tinte = Color(0xFF1A237E)

private fun DrawScope.tisch() = drawRect(Tisch)

private fun DrawScope.blatt(l: Float, o: Float, b: Float, h: Float, tinte: Color = Tinte, unschaerfe: Int = 0) {
    drawRoundRect(Color(0x33000000), Offset(l + 4, o + 5), Size(b, h), CornerRadius(4f))
    drawRect(Papier, Offset(l, o), Size(b, h))
    val schritt = b / 14
    var x = l + schritt
    while (x < l + b) { drawLine(Karo, Offset(x, o), Offset(x, o + h), 1f); x += schritt }
    var y = o + schritt
    while (y < o + h) { drawLine(Karo, Offset(l, y), Offset(l + b, y), 1f); y += schritt }
    // „Handschrift“: Wellenlinien
    for (z in 0 until 5) {
        val zy = o + h * (0.18f + z * 0.16f)
        val laenge = b * (0.55f + 0.08f * (z % 3))
        val versatz = if (unschaerfe > 0) listOf(-4f, 0f, 4f) else listOf(0f)
        for (v in versatz) {
            val p = Path()
            p.moveTo(l + b * 0.12f + v, zy)
            var t = 0f
            while (t < laenge) {
                p.lineTo(l + b * 0.12f + t + v, zy + sin(t / 6f) * h * 0.022f + v * 0.5f)
                t += 3f
            }
            drawPath(p, tinte.copy(alpha = if (unschaerfe > 0) 0.35f else 1f), style = Stroke(width = 3f))
        }
    }
}

private fun DrawScope.lampe(x: Float, y: Float, r: Float) {
    for (i in 0 until 8) {
        val w = (i * PI / 4).toFloat()
        drawLine(Color(0xFFFFD54F), Offset(x + cos(w) * r * 1.3f, y + sin(w) * r * 1.3f),
            Offset(x + cos(w) * r * 1.9f, y + sin(w) * r * 1.9f), 4f)
    }
    drawCircle(Color(0xFFFFEB3B), r, Offset(x, y))
}

private fun DrawScope.handy(x: Float, y: Float, b: Float, h: Float, winkel: Float = 0f) {
    rotate(winkel, Offset(x + b / 2, y + h / 2)) {
        drawRoundRect(Color(0xFF263238), Offset(x, y), Size(b, h), CornerRadius(10f))
        drawCircle(Color(0xFF90A4AE), b * 0.12f, Offset(x + b / 2, y + h * 0.15f))
    }
}

private fun DrawScope.standardBlatt(tinte: Color = Tinte, unschaerfe: Int = 0) {
    tisch()
    blatt(size.width * 0.2f, size.height * 0.12f, size.width * 0.6f, size.height * 0.78f, tinte, unschaerfe)
}

private val TIPPS = listOf(
    Tipp(
        "Helles, gleichmäßiges Licht",
        "Am besten Tageslicht am Fenster oder die Deckenlampe. Im Dunkeln wird die Schrift blass und das Foto verrauscht.",
        gut = { standardBlatt(); lampe(size.width * 0.86f, size.height * 0.12f, size.minDimension * 0.07f) },
        schlecht = { standardBlatt(Tinte.copy(alpha = 0.5f)); drawRect(Color(0xAA000000)) },
        gutText = "hell", schlechtText = "zu dunkel",
    ),
    Tipp(
        "Kein eigener Schatten",
        "Halte das Handy nie zwischen Lampe und Blatt. Licht von der Seite oder schräg von vorne ist ideal.",
        gut = {
            standardBlatt()
            lampe(size.width * 0.1f, size.height * 0.1f, size.minDimension * 0.06f)
            handy(size.width * 0.42f, size.height * 0.36f, size.width * 0.18f, size.height * 0.26f)
        },
        schlecht = {
            standardBlatt()
            val p = Path().apply {
                moveTo(size.width * 0.28f, size.height * 0.3f); lineTo(size.width * 0.7f, size.height * 0.25f)
                lineTo(size.width * 0.8f, size.height * 0.9f); lineTo(size.width * 0.2f, size.height * 0.9f); close()
            }
            drawPath(p, Color(0x88000000))
            lampe(size.width * 0.5f, size.height * 0.06f, size.minDimension * 0.06f)
            handy(size.width * 0.42f, size.height * 0.36f, size.width * 0.18f, size.height * 0.26f)
        },
        gutText = "Licht von der Seite", schlechtText = "Schatten vom Handy",
    ),
    Tipp(
        "Gerade von oben, ganzes Blatt",
        "Blatt flach hinlegen, Handy parallel darüber halten. Alle vier Ecken sollen im Rahmen sein – mit etwas Tisch drumherum.",
        gut = {
            tisch()
            blatt(size.width * 0.22f, size.height * 0.12f, size.width * 0.56f, size.height * 0.76f)
            drawRoundRect(Gruen, Offset(size.width * 0.14f, size.height * 0.06f), Size(size.width * 0.72f, size.height * 0.88f),
                CornerRadius(12f), style = Stroke(5f))
        },
        schlecht = {
            tisch()
            rotate(-14f) { blatt(size.width * 0.12f, size.height * 0.05f, size.width * 0.8f, size.height * 1.0f) }
            drawRoundRect(Rot, Offset(size.width * 0.14f, size.height * 0.06f), Size(size.width * 0.72f, size.height * 0.88f),
                CornerRadius(12f), style = Stroke(5f))
        },
        gutText = "ganz und gerade", schlechtText = "schief, Ecken fehlen",
    ),
    Tipp(
        "Ruhig halten – scharf",
        "Kurz warten, bis die App „Gut so“ zeigt. Unscharfe Indizes kann niemand sicher lesen – die App würde sie als unsicher markieren.",
        gut = { standardBlatt() },
        schlecht = { standardBlatt(unschaerfe = 1) },
        gutText = "scharf", schlechtText = "verwackelt",
    ),
    Tipp(
        "Kein Blitz, keine Spiegelung",
        "Blitz und glänzendes Papier erzeugen helle Flecken, unter denen Schrift verschwindet. Notfalls die Lampe der App nutzen und das Blatt leicht drehen.",
        gut = { standardBlatt() },
        schlecht = {
            standardBlatt()
            drawOval(Brush.radialGradient(listOf(Color.White, Color(0x00FFFFFF)), Offset(size.width * 0.5f, size.height * 0.45f),
                size.minDimension * 0.3f), Offset(size.width * 0.25f, size.height * 0.25f), Size(size.width * 0.5f, size.height * 0.4f))
        },
        gutText = "gleichmäßig", schlechtText = "Lichtfleck",
    ),
    Tipp(
        "Nah ran statt zoomen",
        "Für winzige Indizes (z. B. ξ^a_{;b}) zusätzlich eine Nahaufnahme der Stelle machen. Die App setzt beides zusammen.",
        gut = { m ->
            tisch()
            drawRect(Papier, Offset(size.width * 0.08f, size.height * 0.15f), Size(size.width * 0.84f, size.height * 0.7f))
            drawText(m, "∇ₐξᵇ", Offset(size.width * 0.2f, size.height * 0.3f),
                TextStyle(fontSize = 34.sp, color = Tinte, fontStyle = FontStyle.Italic))
        },
        schlecht = { m ->
            standardBlatt()
            drawText(m, "∇ₐξᵇ", Offset(size.width * 0.55f, size.height * 0.8f),
                TextStyle(fontSize = 7.sp, color = Tinte))
        },
        gutText = "Nahaufnahme", schlechtText = "winzig im Ganzen",
    ),
)

@Composable
private fun Bildpaar(t: Tipp) {
    val messer = rememberTextMeasurer()
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        for ((gut, zeichnen, text) in listOf(Triple(true, t.gut, t.gutText), Triple(false, t.schlecht, t.schlechtText))) {
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.fillMaxWidth().aspectRatio(0.8f).clip(RoundedCornerShape(12.dp))) {
                    Canvas(Modifier.fillMaxSize()) { zeichnen(messer) }
                }
                Spacer(Modifier.height(6.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(if (gut) Icons.Default.CheckCircle else Icons.Default.Cancel, null, tint = if (gut) Gruen else Rot)
                    Spacer(Modifier.width(4.dp))
                    Text(text, fontWeight = FontWeight.SemiBold, color = if (gut) Gruen else Rot)
                }
            }
        }
    }
}

/** Foto-Schule: sechs Tipps mit Bildern. ``onFertig`` nach dem letzten Tipp. */
@Composable
fun FotoSchule(onFertig: () -> Unit, onZurueck: (() -> Unit)? = null) {
    var seite by remember { mutableIntStateOf(0) }
    val t = TIPPS[seite]
    Column(Modifier.fillMaxSize().systemBarsPadding().padding(20.dp)) {
        Text("Foto-Schule  ${seite + 1}/${TIPPS.size}", style = MaterialTheme.typography.labelLarge, color = Blau)
        Spacer(Modifier.height(4.dp))
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            Text(t.titel, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(16.dp))
            Bildpaar(t)
            Spacer(Modifier.height(16.dp))
            Text(t.text, style = MaterialTheme.typography.bodyLarge)
            if (seite == TIPPS.lastIndex) {
                Spacer(Modifier.height(16.dp))
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFE8F5E9))) {
                    Text("Die App prüft jedes Foto auf Licht, Schärfe und Schatten und warnt dich, bevor die Erkennung " +
                        "startet. Diese Tipps findest du später unter Einstellungen → Foto-Schule.",
                        Modifier.padding(12.dp), style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), horizontalArrangement = Arrangement.Center) {
            TIPPS.indices.forEach {
                Box(Modifier.padding(3.dp).size(8.dp).clip(CircleShape).background(if (it == seite) Blau else Color.LightGray))
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            if (seite > 0) OutlinedButton(onClick = { seite-- }) { Text("Zurück") }
            else if (onZurueck != null) OutlinedButton(onClick = onZurueck) { Text("Zurück") } else Spacer(Modifier.width(1.dp))
            Button(onClick = { if (seite < TIPPS.lastIndex) seite++ else onFertig() }) {
                Text(if (seite < TIPPS.lastIndex) "Weiter" else "Verstanden")
            }
        }
    }
}

/** Kurzfassung der Tipps (z. B. in der Kamera und vor der Kalibrierung). */
val FOTO_KURZTIPPS = listOf(
    "helles Licht, kein Blitz", "kein Schatten vom Handy", "gerade von oben, ganzes Blatt", "ruhig halten",
)

