package de.notiz2paper.app.ui.start

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Print
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Glyphe
import de.notiz2paper.app.daten.JSON
import de.notiz2paper.app.daten.KalErgebnis
import de.notiz2paper.app.daten.KalibrierInfo
import de.notiz2paper.app.ui.BildCache
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.kamera.FotoKamera
import de.notiz2paper.app.ui.kamera.MitKameraErlaubnis
import de.notiz2paper.app.ui.kamera.Rahmen
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.rememberLadung
import kotlinx.coroutines.launch
import java.io.File

/** Datei über das Android-Teilen-Menü weitergeben (PDF, ZIP …). */
fun teilen(ctx: Context, datei: File, mime: String, titel: String = "Teilen") {
    val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.dateien", datei)
    val i = Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    ctx.startActivity(Intent.createChooser(i, titel))
}

fun teilenDatei(ctx: Context, name: String): File = File(ctx.cacheDir, "teilen").apply { mkdirs() }.let { File(it, name) }

private enum class Modus { WAHL, DRUCKER, OHNE, PROFIL }
private data class Aufnahme(val modus: String, val von: Int, val bis: Int, val titel: String)

/** Schriftprofil anlegen: mit oder ohne Drucker, danach die ausgeschnittenen Zeichen prüfen. */
@Composable
fun Kalibrierung(onFertig: () -> Unit, onUeberspringen: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val info = rememberLadung { Dienste.api.get<KalibrierInfo>("/api/kalibrierung") }
    var modus by remember { mutableStateOf(Modus.WAHL) }
    var aufnahme by remember { mutableStateOf<Aufnahme?>(null) }
    var laedtHoch by remember { mutableStateOf(false) }
    var ergebnis by remember { mutableStateOf<KalErgebnis?>(null) }
    var meldung by remember { mutableStateOf<String?>(null) }
    var erledigt by remember { mutableStateOf(setOf<String>()) }

    val a = aufnahme
    if (a != null) {
        MitKameraErlaubnis {
            FotoKamera(a.titel, "Ganzes Blatt, gerade von oben, helles Licht ohne Schatten" +
                if (a.modus == "drucker") " – alle vier Ecken-Marker müssen zu sehen sein." else ".",
                rahmen = Rahmen.A4,
                onAbbrechen = { aufnahme = null },
                onFoto = { datei ->
                    aufnahme = null
                    laedtHoch = true
                    ergebnis = null
                    scope.launch {
                        try {
                            val text = Dienste.api.hochladen("/api/kalibrierung/foto", datei.readBytes(), "kalibrierung.jpg",
                                mapOf("modus" to a.modus, "von" to a.von.toString(), "bis" to a.bis.toString()))
                            ergebnis = JSON.decodeFromString(KalErgebnis.serializer(), text)
                            if (ergebnis!!.gefunden.isNotEmpty()) erledigt = erledigt + a.titel
                            BildCache.vergessen("/api/kalibrierung")
                            info.neuLaden()
                        } catch (e: Exception) {
                            meldung = e.meldung()
                        } finally {
                            laedtHoch = false
                            datei.delete()
                        }
                    }
                })
        }
        return
    }

    Column(Modifier.fillMaxSize().systemBarsPadding().padding(20.dp).verticalScroll(rememberScrollState())) {
        Text("Deine Schriftprobe", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(6.dp))
        Text("Du schreibst einmal alle wichtigen Zeichen (lateinisch, griechisch, Ziffern, ∇ ∂ δ ∧ ⊗ ⊕ ∫ ∮ ∑, Indizes, " +
            "Striche, Komma- und Semikolon-Ableitungen) und fotografierst sie. So lernt die Erkennung deine Handschrift " +
            "und unterscheidet z. B. ν/v, ξ/ζ, ω/w und ∂/δ/d sicherer.", style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(16.dp))
        val i = info.daten
        when {
            info.fehler != null -> FehlerKarte(info.fehler!!) { info.neuLaden() }
            i == null -> Laden("Verbinde mit dem PC …", Modifier.fillMaxWidth().height(120.dp))
            else -> when (modus) {
                Modus.WAHL -> Wahl({ modus = it }, i)
                Modus.DRUCKER -> MitDrucker(i, erledigt, { aufnahme = it }, { msg -> meldung = msg }, ctx)
                Modus.OHNE -> OhneDrucker(i, erledigt) { aufnahme = it }
                Modus.PROFIL -> ProfilPruefen(onBestaetigt = onFertig)
            }
        }
        if (laedtHoch) Row(Modifier.padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(28.dp))
            Spacer(Modifier.width(12.dp))
            Text("Zeichen werden ausgeschnitten …")
        }
        ergebnis?.let { ErgebnisKarte(it) }
        meldung?.let { FehlerKarte(it) }
        Spacer(Modifier.height(16.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            if (modus != Modus.WAHL) TextButton(onClick = { modus = if (modus == Modus.PROFIL) Modus.WAHL else Modus.WAHL; ergebnis = null }) {
                Text("Zurück")
            } else TextButton(onClick = onUeberspringen) { Text("Später") }
            if (modus == Modus.DRUCKER || modus == Modus.OHNE) {
                Button(onClick = { modus = Modus.PROFIL }, enabled = (i?.profil?.symbole ?: 0) > 0) { Text("Ergebnis prüfen") }
            }
        }
    }
}

@Composable
private fun Wahl(waehle: (Modus) -> Unit, i: KalibrierInfo) {
    if (i.profil.symbole > 0) {
        HinweisKarte("Schon ${i.profil.symbole} von ${i.profil.gesamt} Zeichen im Profil",
            if (i.profil.bestaetigt) "Dein Profil ist bestätigt. Du kannst es jederzeit ergänzen." else "Du kannst ergänzen oder direkt prüfen.")
        Spacer(Modifier.height(12.dp))
        OutlinedButton(onClick = { waehle(Modus.PROFIL) }, Modifier.fillMaxWidth()) { Text("Vorhandenes Profil prüfen") }
        Spacer(Modifier.height(12.dp))
    }
    WahlKarte(Icons.Default.Print, "Mit Drucker", "Blatt mit Kästchen ausdrucken (${i.blaetter} Seiten), jedes Zeichen zweimal " +
        "hineinschreiben, fotografieren. Am genauesten.") { waehle(Modus.DRUCKER) }
    Spacer(Modifier.height(12.dp))
    WahlKarte(Icons.Default.Edit, "Ohne Drucker", "Die App zeigt Zeile für Zeile, was du auf kariertes Papier schreibst " +
        "(${i.zeilen.size} kurze Zeilen auf zwei Blättern).") { waehle(Modus.OHNE) }
    Spacer(Modifier.height(12.dp))
    Text("Fotografiere wie in der Foto-Schule: helles Licht, kein Schatten, gerade von oben.", style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun WahlKarte(icon: ImageVector, titel: String, text: String, onClick: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick), colors = CardDefaults.cardColors(containerColor = Color(0xFFE3EEF9))) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, Modifier.size(36.dp), tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.width(14.dp))
            Column {
                Text(titel, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(text, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
private fun MitDrucker(i: KalibrierInfo, erledigt: Set<String>, aufnehmen: (Aufnahme) -> Unit, melde: (String) -> Unit, ctx: Context) {
    val scope = rememberCoroutineScope()
    var arbeitet by remember { mutableStateOf(false) }
    HinweisKarte("So geht’s", "1. Blatt drucken (A4, 100 %, nicht „an Seite anpassen“).\n2. In jedes Kästchen das kleine Zeichen " +
        "darüber zweimal in deiner normalen Handschrift schreiben.\n3. Jedes Blatt flach hinlegen und fotografieren – alle vier " +
        "schwarzen Ecken-Marker müssen im Bild sein.")
    Spacer(Modifier.height(12.dp))
    Button(onClick = {
        scope.launch {
            try { Dienste.api.senden("POST", "/api/kalibrierung/blatt/oeffnen"); melde("Das Blatt ist am PC geöffnet – dort drucken.") }
            catch (e: Exception) { melde(e.meldung()) }
        }
    }, Modifier.fillMaxWidth()) { Text("Blatt am PC öffnen (zum Drucken)") }
    OutlinedButton(onClick = {
        arbeitet = true
        scope.launch {
            try {
                val (daten, _) = Dienste.api.bytes("/api/kalibrierung/blatt.pdf")
                val f = teilenDatei(ctx, "kalibrierungsblatt.pdf").apply { writeBytes(daten) }
                teilen(ctx, f, "application/pdf", "Kalibrierungsblatt drucken oder senden")
            } catch (e: Exception) { melde(e.meldung()) } finally { arbeitet = false }
        }
    }, Modifier.fillMaxWidth(), enabled = !arbeitet) { Text("Blatt aufs Handy laden (Drucken/Teilen)") }
    Spacer(Modifier.height(12.dp))
    for (n in 1..i.blaetter) {
        val titel = "Blatt $n fotografieren"
        Button(onClick = { aufnehmen(Aufnahme("drucker", 1, 1, titel)) }, Modifier.fillMaxWidth()) {
            Text(if (titel in erledigt) "✓ $titel (nochmal)" else titel)
        }
    }
}

@Composable
private fun OhneDrucker(i: KalibrierInfo, erledigt: Set<String>, aufnehmen: (Aufnahme) -> Unit) {
    HinweisKarte("Regeln fürs Abschreiben", "• Kariertes Papier, Blatt hochkant.\n• Jede Zeile auf eine eigene Karo-Zeile, " +
        "darunter eine Karo-Zeile frei lassen.\n• Zwischen zwei Zeichen ein Kästchen frei lassen.\n• Jedes Zeichen einmal, " +
        "in deiner normalen Schrift.\n• Nichts anderes aufs Blatt (keine Nummern, keine Überschrift).")
    val haelfte = (i.zeilen.size + 1) / 2
    val blaetter = listOf(i.zeilen.take(haelfte), i.zeilen.drop(haelfte))
    blaetter.forEachIndexed { bi, zeilen ->
        if (zeilen.isEmpty()) return@forEachIndexed
        Spacer(Modifier.height(16.dp))
        Text("Blatt ${bi + 1}: Zeilen ${zeilen.first().nr}–${zeilen.last().nr}", style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold)
        zeilen.forEach { z ->
            Column(Modifier.fillMaxWidth().padding(vertical = 4.dp).border(1.dp, Color(0xFFDDE3EA), RoundedCornerShape(8.dp))
                .background(Color.White, RoundedCornerShape(8.dp)).padding(8.dp)) {
                Text("Zeile ${z.nr}:  " + z.anzeige.joinToString("   "), style = MaterialTheme.typography.bodyMedium)
                ServerBild("/api/kalibrierung/zeile/${z.nr}.png", Modifier.fillMaxWidth().padding(top = 4.dp))
            }
        }
        val titel = "Blatt ${bi + 1} fotografieren"
        Button(onClick = { aufnehmen(Aufnahme("ohne", zeilen.first().nr, zeilen.last().nr, titel)) },
            Modifier.fillMaxWidth().padding(top = 6.dp)) {
            Text(if (titel in erledigt) "✓ $titel (nochmal)" else titel)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ErgebnisKarte(e: KalErgebnis) {
    Card(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text("${e.gefunden.size} Zeichen erkannt" + (e.blatt?.let { " (Blatt $it)" } ?: ""), fontWeight = FontWeight.SemiBold)
            e.warnungen.forEach { Text("⚠ $it", color = Color(0xFF8D6E00), style = MaterialTheme.typography.bodySmall) }
            if (e.fehlend.isNotEmpty() && e.gefunden.isNotEmpty()) {
                Text("Leer oder nicht gefunden: ${e.fehlend.size}", style = MaterialTheme.typography.bodySmall)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                e.gefunden.take(40).forEach { g -> GlyphKachel(g, null) }
            }
        }
    }
}

@Composable
private fun GlyphKachel(g: Glyphe, onEntfernen: ((String) -> Unit)?) {
    Column(Modifier.padding(vertical = 3.dp).width(64.dp).border(1.dp, Color(0xFFDDE3EA), RoundedCornerShape(6.dp)).padding(4.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Text(g.anzeige.ifBlank { g.symbol }, style = MaterialTheme.typography.labelLarge)
        g.bilder.firstOrNull()?.let { b ->
            Box(Modifier.height(44.dp).fillMaxWidth().let { m -> if (onEntfernen != null) m.clickable { onEntfernen(b) } else m },
                contentAlignment = Alignment.Center) {
                ServerBild("/api/kalibrierung/glyphe/$b", Modifier.height(44.dp))
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ProfilPruefen(onBestaetigt: () -> Unit) {
    val scope = rememberCoroutineScope()
    val glyphen = rememberLadung { Dienste.api.get<List<Glyphe>>("/api/kalibrierung/glyphen") }
    var entfernen by remember { mutableStateOf<String?>(null) }
    var zaehler by remember { mutableIntStateOf(0) }
    Text("Prüfe die ausgeschnittenen Zeichen", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
    Text("Steht über einem Bild das falsche Zeichen (oder ist es abgeschnitten)? Tippe darauf, um es zu entfernen.",
        style = MaterialTheme.typography.bodySmall)
    Spacer(Modifier.height(8.dp))
    val g = glyphen.daten
    when {
        glyphen.fehler != null -> FehlerKarte(glyphen.fehler!!) { glyphen.neuLaden() }
        g == null -> Laden(modifier = Modifier.fillMaxWidth().height(100.dp))
        else -> FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            g.forEach { GlyphKachel(it) { pfad -> entfernen = pfad } }
        }
    }
    Spacer(Modifier.height(16.dp))
    Text("Deine ähnlichen Zeichen nebeneinander", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
    Text("Diese Schriftprobe bekommt die Erkennung bei jedem Foto mit (ν/v, ξ/ζ, ω/w, α/a, ∂/δ/d, 1/l/I …).",
        style = MaterialTheme.typography.bodySmall)
    ServerBild("/api/kalibrierung/schriftprobe.png?n=$zaehler", Modifier.fillMaxWidth().padding(vertical = 8.dp))
    Button(onClick = {
        scope.launch {
            runCatching { Dienste.api.senden("POST", "/api/kalibrierung/bestaetigen") }
            onBestaetigt()
        }
    }, Modifier.fillMaxWidth(), enabled = (g?.size ?: 0) > 0) { Text("Profil bestätigen") }

    entfernen?.let { pfad ->
        AlertDialog(onDismissRequest = { entfernen = null }, title = { Text("Schriftprobe entfernen?") },
            text = { ServerBild("/api/kalibrierung/glyphe/$pfad", Modifier.height(80.dp)) },
            confirmButton = {
                TextButton(onClick = {
                    entfernen = null
                    scope.launch {
                        runCatching { Dienste.api.delete("/api/kalibrierung/glyphe/$pfad") }
                        BildCache.vergessen("/api/kalibrierung")
                        zaehler++
                        glyphen.neuLaden()
                    }
                }) { Text("Entfernen") }
            },
            dismissButton = { TextButton(onClick = { entfernen = null }) { Text("Behalten") } })
    }
}
