package de.notiz2paper.app.ui.start

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Auftrag
import de.notiz2paper.app.daten.FotoAntwort
import de.notiz2paper.app.daten.JSON
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.PruefEintrag
import de.notiz2paper.app.ui.AmpelPunkt
import de.notiz2paper.app.ui.AuftragKarte
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.QualitaetsDialog
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.ampelText
import de.notiz2paper.app.ui.auftragVerfolgen
import de.notiz2paper.app.ui.kamera.FotoKamera
import de.notiz2paper.app.ui.kamera.MitKameraErlaubnis
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.uriLesen
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Probefoto einer echten Notizseite: hochladen, erkennen, Ergebnis mit Ampel zeigen. */
@Composable
fun Probefoto(onFertig: (String?) -> Unit, onUeberspringen: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var kamera by remember { mutableStateOf(false) }
    var pid by remember { mutableStateOf<String?>(null) }
    var schritt by remember { mutableStateOf<String?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    var auftrag by remember { mutableStateOf<Auftrag?>(null) }
    var warnung by remember { mutableStateOf<FotoAntwort?>(null) }
    var ergebnis by remember { mutableStateOf<List<PruefEintrag>?>(null) }

    fun erkennen(projekt: String) {
        scope.launch {
            try {
                schritt = "Erkennung startet …"
                val a = Dienste.api.erkennen(projekt)
                val fertig = auftragVerfolgen(a.id) { auftrag = it }
                if (fertig.status == "fertig") {
                    ergebnis = Dienste.api.get("/api/projekte/$projekt/pruefung?alle=true")
                } else fehler = fertig.fehler
            } catch (e: Exception) {
                fehler = e.meldung()
            } finally {
                schritt = null
            }
        }
    }

    fun hochladen(daten: ByteArray) {
        scope.launch {
            try {
                fehler = null
                schritt = "Foto wird zum PC geschickt und geprüft …"
                val projekt = pid ?: Dienste.api.post<Projekt>("/api/projekte", buildJsonObject {
                    put("layout", buildJsonObject { put("vorlage", "arxiv") })
                    put("metadaten", buildJsonObject { put("titel", "Probefoto"); put("sprache", "de") })
                    put("probe", true)
                }).id.also { pid = it }
                val p = Dienste.api.projekt(projekt)
                val r = Dienste.api.fotoHochladen(projekt, daten, p.abschnitte.first().id)
                if (r.qualitaet.warnungen.isNotEmpty()) warnung = r else erkennen(projekt)
            } catch (e: Exception) {
                fehler = e.meldung()
            } finally {
                if (warnung == null && auftrag == null) schritt = null
            }
        }
    }

    val galerie = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch { runCatching { uriLesen(ctx, uri) }.onSuccess { hochladen(it) }.onFailure { fehler = it.meldung() } }
    }

    if (kamera) {
        MitKameraErlaubnis {
            FotoKamera("Probefoto", "Eine echte Notizseite – ganzes Blatt, gerade von oben.", onAbbrechen = { kamera = false },
                onFoto = { f -> kamera = false; hochladen(f.readBytes()); f.delete() })
        }
        return
    }

    Column(Modifier.fillMaxSize().systemBarsPadding().padding(20.dp).verticalScroll(rememberScrollState())) {
        Text("Probefoto", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(6.dp))
        Text("Fotografiere eine echte Seite deiner Notizen. Danach siehst du, wie sicher jede Zeile erkannt wurde.",
            style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(16.dp))
        val e = ergebnis
        val a = auftrag
        when {
            e != null -> ProbeErgebnis(e, pid!!)
            a != null && a.laeuft -> AuftragKarte(a)
            schritt != null -> Laden(schritt!!, Modifier.fillMaxWidth().height(140.dp))
            else -> {
                Button(onClick = { kamera = true }, Modifier.fillMaxWidth()) { Text("Foto aufnehmen") }
                OutlinedButton(onClick = { galerie.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                    Modifier.fillMaxWidth()) { Text("Foto aus der Galerie wählen") }
            }
        }
        a?.takeIf { it.status == "fehler" }?.let { AuftragKarte(it) }
        fehler?.let { FehlerKarte(it) }
        Spacer(Modifier.height(16.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(onClick = onUeberspringen) { Text(if (e == null) "Überspringen" else "") }
            if (e != null) Button(onClick = { onFertig(pid) }) { Text("Fertig") }
        }
    }

    warnung?.let { w ->
        QualitaetsDialog(w.qualitaet,
            onNeu = {
                warnung = null
                schritt = null
                scope.launch { w.eintrag?.let { runCatching { Dienste.api.delete("/api/projekte/$pid/eintraege/${it.id}") } } }
                kamera = true
            },
            onTrotzdem = { warnung = null; pid?.let { erkennen(it) } })
    }
}

@Composable
private fun ProbeErgebnis(liste: List<PruefEintrag>, pid: String) {
    val zahl = liste.groupingBy { it.ampel }.eachCount()
    HinweisKarte("Ergebnis: ${liste.size} Blöcke",
        "${zahl["gruen"] ?: 0} sicher (grün) · ${zahl["gelb"] ?: 0} prüfen (gelb) · ${zahl["rot"] ?: 0} unsicher (rot)\n\n" +
            "Gelb und Rot heißt: Die unabhängigen Lesungen waren sich nicht einig oder die Gegenprüfung hat etwas " +
            "gefunden. Diese Stellen zeigt dir die App im Projekt unter „Prüfen“ zuerst.")
    Spacer(Modifier.height(12.dp))
    liste.forEach { p ->
        Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
            Column(Modifier.padding(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    AmpelPunkt(p.ampel)
                    Spacer(Modifier.width(8.dp))
                    Text(ampelText(p.ampel), fontWeight = FontWeight.SemiBold)
                }
                p.zeilen.firstOrNull()?.ausschnitt?.let { ServerBild("/api/projekte/$pid/$it", Modifier.fillMaxWidth().padding(vertical = 6.dp)) }
                Text(p.block.bearbeitText, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall)
                p.zeilen.flatMap { it.gruende }.distinct().take(2).forEach {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

