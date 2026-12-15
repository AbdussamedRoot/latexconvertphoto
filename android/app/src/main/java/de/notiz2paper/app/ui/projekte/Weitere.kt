package de.notiz2paper.app.ui.projekte

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import android.content.ClipData
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Diff
import de.notiz2paper.app.daten.LiteraturAntwort
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.ProjektKurz
import de.notiz2paper.app.daten.ServerStatus
import de.notiz2paper.app.daten.Version
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.Gruen
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.Rot
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.rememberLadung
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private fun datum(sek: Double?): String =
    if (sek == null) "" else SimpleDateFormat("dd.MM.yyyy HH:mm", Locale.GERMANY).format(Date((sek * 1000).toLong()))

// =================================================================== Projektliste

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjektListe(onOeffnen: (String) -> Unit, onNeu: () -> Unit, onEinstellungen: () -> Unit) {
    val liste = rememberLadung { Dienste.api.projekte() }
    Scaffold(
        topBar = {
            TopAppBar(title = { Text("Notiz2Paper", color = Blau, fontWeight = FontWeight.Bold) }, actions = {
                IconButton(onClick = onEinstellungen) { Icon(Icons.Default.Settings, "Einstellungen") }
            })
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(onClick = onNeu, icon = { Icon(Icons.Default.Add, null) }, text = { Text("Neues Projekt") })
        },
    ) { pad ->
        val l = liste.daten
        when {
            liste.fehler != null -> FehlerKarte(liste.fehler!!, Modifier.padding(pad)) { liste.neuLaden() }
            l == null -> Laden("Verbinde mit dem PC …", Modifier.padding(pad).fillMaxSize())
            l.isEmpty() -> Column(Modifier.padding(pad).padding(20.dp)) {
                HinweisKarte("Noch keine Projekte", "Tippe auf „Neues Projekt“, wähle eine Vorlage und füge Fotos deiner Notizen hinzu.")
            }
            else -> LazyColumn(Modifier.padding(pad), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(l, key = { it.id }) { p -> ProjektKarte(p) { onOeffnen(p.id) } }
                item { Spacer(Modifier.height(80.dp)) }
            }
        }
    }
}

@Composable
private fun ProjektKarte(p: ProjektKurz, onClick: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Column(Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.titel, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f),
                    maxLines = 2, overflow = TextOverflow.Ellipsis)
                if (p.probe) Text("Probe", style = MaterialTheme.typography.labelSmall, color = Color.Gray)
            }
            Text("${p.vorlage ?: ""} ${p.variante ?: ""} · ${p.fotos} Foto(s) · ${datum(p.geaendert)}",
                style = MaterialTheme.typography.bodySmall, color = Color.Gray)
        }
    }
}

// =================================================================== Versionen

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Versionen(pid: String, onZurueck: () -> Unit) {
    val scope = rememberCoroutineScope()
    val snack = remember { SnackbarHostState() }
    val liste = rememberLadung { Dienste.api.get<List<Version>>("/api/projekte/$pid/versionen") }
    var diff by remember { mutableStateOf<Pair<Version, Diff?>?>(null) }
    Scaffold(snackbarHost = { SnackbarHost(snack) }, topBar = {
        TopAppBar(title = { Text("Versionen") }, navigationIcon = {
            IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        })
    }) { pad ->
        val l = liste.daten
        when {
            liste.fehler != null -> FehlerKarte(liste.fehler!!, Modifier.padding(pad)) { liste.neuLaden() }
            l == null -> Laden(modifier = Modifier.padding(pad).fillMaxSize())
            else -> LazyColumn(Modifier.padding(pad), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                item { Text("Jede Änderung wird automatisch gespeichert. Tippe auf eine Version, um die Unterschiede zur aktuellen zu sehen.",
                    style = MaterialTheme.typography.bodySmall) }
                items(l, key = { it.nr }) { v ->
                    Card(Modifier.fillMaxWidth().clickable {
                        diff = v to null
                        scope.launch { diff = v to runCatching { Dienste.api.get<Diff>("/api/projekte/$pid/versionen/${v.nr}/diff") }.getOrNull() }
                    }) {
                        Row(Modifier.padding(12.dp)) {
                            Text("${v.nr}", fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 12.dp))
                            Column {
                                Text(v.grund)
                                Text(datum(v.zeit), style = MaterialTheme.typography.bodySmall, color = Color.Gray)
                            }
                        }
                    }
                }
            }
        }
    }
    diff?.let { (v, d) ->
        AlertDialog(onDismissRequest = { diff = null }, title = { Text("Version ${v.nr} → jetzt") }, text = {
            Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState())) {
                when {
                    d == null -> Laden(modifier = Modifier.fillMaxWidth().height(80.dp))
                    d.zeilen.isEmpty() -> Text("Keine Unterschiede.")
                    else -> d.zeilen.forEach { z ->
                        val farbe = when (z.art) { "+" -> Color(0xFFE6F4EA); "-" -> Color(0xFFFDECEA); "@" -> Color(0xFFEEEEEE); else -> Color.Transparent }
                        Text((if (z.art == "@") "…" else z.art + " ") + z.text, Modifier.fillMaxWidth().background(farbe)
                            .horizontalScroll(rememberScrollState()), fontFamily = FontFamily.Monospace, fontSize = 11.sp, maxLines = 3)
                    }
                }
            }
        }, confirmButton = {
            TextButton(onClick = {
                diff = null
                scope.launch {
                    runCatching { Dienste.api.post<Projekt>("/api/projekte/$pid/versionen/${v.nr}/wiederherstellen") }
                        .onSuccess { snack.showSnackbar("Version ${v.nr} wiederhergestellt (als neue Version)"); liste.neuLaden() }
                        .onFailure { snack.showSnackbar(it.meldung()) }
                }
            }) { Text("Diese Version wiederherstellen") }
        }, dismissButton = { TextButton(onClick = { diff = null }) { Text("Schließen") } })
    }
}

// =================================================================== Literatur

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Literatur(pid: String, onZurueck: () -> Unit) {
    val scope = rememberCoroutineScope()
    val snack = remember { SnackbarHostState() }
    val zwischenablage = LocalClipboard.current
    var bib by remember { mutableStateOf<String?>(null) }
    var kennung by remember { mutableStateOf("") }
    var arbeitet by remember { mutableStateOf(false) }
    var zuletzt by remember { mutableStateOf<LiteraturAntwort?>(null) }
    LaunchedEffect(pid) { bib = runCatching { Dienste.api.projekt(pid).literatur }.getOrElse { "" } }
    Scaffold(snackbarHost = { SnackbarHost(snack) }, topBar = {
        TopAppBar(title = { Text("Literatur") }, navigationIcon = {
            IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        })
    }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState())) {
            Text("arXiv-Nummer, DOI oder INSPIRE-Schlüssel eingeben – der PC holt den BibTeX-Eintrag von INSPIRE-HEP.",
                style = MaterialTheme.typography.bodyMedium)
            OutlinedTextField(kennung, { kennung = it }, Modifier.fillMaxWidth(), singleLine = true,
                placeholder = { Text("z. B. gr-qc/0507080, 10.1103/PhysRevLett.30.71, Smarr:1972kt") })
            Button(enabled = !arbeitet && kennung.isNotBlank(), onClick = {
                arbeitet = true
                scope.launch {
                    try {
                        val r = Dienste.api.post<LiteraturAntwort>("/api/projekte/$pid/literatur/hinzufuegen",
                            JsonObject(mapOf("kennung" to JsonPrimitive(kennung))))
                        zuletzt = r
                        bib = Dienste.api.projekt(pid).literatur
                        kennung = ""
                        snack.showSnackbar(if (r.neu) "Hinzugefügt: ${r.schluessel}" else "War schon vorhanden: ${r.schluessel}")
                    } catch (e: Exception) {
                        snack.showSnackbar(e.meldung())
                    } finally {
                        arbeitet = false
                    }
                }
            }) { Text("Hinzufügen") }
            zuletzt?.let { r ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(r.zitat, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1f))
                    TextButton(onClick = { scope.launch { zwischenablage.setClipEntry(ClipEntry(ClipData.newPlainText("Zitat", r.zitat))) } }) { Text("Kopieren") }
                }
                Text("Im eigenen Text so zitieren (Eintrag „Text tippen“).", style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.height(16.dp))
            Text("BibTeX des Projekts", fontWeight = FontWeight.Bold)
            val b = bib
            if (b == null) Laden(modifier = Modifier.fillMaxWidth().height(60.dp)) else {
                OutlinedTextField(b, { bib = it }, Modifier.fillMaxWidth().heightIn(min = 200.dp),
                    textStyle = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace))
                OutlinedButton(onClick = {
                    scope.launch {
                        runCatching { Dienste.api.put<Projekt>("/api/projekte/$pid/literatur", JsonObject(mapOf("bibtex" to JsonPrimitive(b)))) }
                            .onSuccess { snack.showSnackbar("Gespeichert") }.onFailure { snack.showSnackbar(it.meldung()) }
                    }
                }) { Text("Speichern") }
            }
        }
    }
}

// =================================================================== Einstellungen

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Einstellungen(onZurueck: () -> Unit, onKoppeln: () -> Unit, onFotoSchule: () -> Unit, onKalibrierung: () -> Unit,
                  onProbefoto: () -> Unit) {
    val scope = rememberCoroutineScope()
    val k = Dienste.einstellungen.kopplung
    val status = rememberLadung { Dienste.api.status() }
    var live by remember { mutableStateOf(Dienste.einstellungen.liveVorschau) }
    var entkoppeln by remember { mutableStateOf(false) }
    Scaffold(topBar = {
        TopAppBar(title = { Text("Einstellungen") }, navigationIcon = {
            IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        })
    }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Verbindung", fontWeight = FontWeight.Bold, color = Blau)
            if (k == null) {
                Text("Nicht gekoppelt.")
            } else {
                Text("PC: ${k.name}")
                Text("Adresse: ${k.aktiverHost ?: "–"}:${k.port}  (bekannt: ${k.hosts.joinToString()})", style = MaterialTheme.typography.bodySmall)
                Text("Zertifikat: ${k.fp.take(16)}…${k.fp.takeLast(8)}", fontFamily = FontFamily.Monospace, fontSize = 12.sp)
            }
            val s: ServerStatus? = status.daten
            when {
                status.fehler != null -> Text(status.fehler!!, color = Rot)
                s != null -> {
                    Text(if (s.claude) "✓ Claude Code gefunden (Erkennung über dein Abo)" else "✗ Claude Code fehlt am PC – siehe README",
                        color = if (s.claude) Gruen else Rot)
                    Text(if (s.latex) "✓ LaTeX gefunden" else "✗ LaTeX fehlt am PC – siehe README", color = if (s.latex) Gruen else Rot)
                    Text("Schriftprofil: ${s.profil.symbole} von ${s.profil.gesamt} Zeichen" +
                        (if (s.profil.bestaetigt) ", bestätigt" else "") + " · ${s.profil.korrekturen} gelernte Korrekturen",
                        style = MaterialTheme.typography.bodySmall)
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { scope.launch { Dienste.api.hostSuchen(); status.neuLaden() } }) { Text("Verbindung testen") }
                OutlinedButton(onClick = onKoppeln) { Text("Neu koppeln") }
            }
            TextButton(onClick = { entkoppeln = true }) { Text("Entkoppeln", color = Rot) }
            Spacer(Modifier.height(8.dp))
            Text("Fotos und Schrift", fontWeight = FontWeight.Bold, color = Blau)
            OutlinedButton(onClick = onFotoSchule, Modifier.fillMaxWidth()) { Text("Foto-Schule ansehen") }
            OutlinedButton(onClick = onKalibrierung, Modifier.fillMaxWidth()) { Text("Schriftprobe ergänzen oder wiederholen") }
            OutlinedButton(onClick = onProbefoto, Modifier.fillMaxWidth()) { Text("Probefoto machen") }
            Spacer(Modifier.height(8.dp))
            Text("Editor", fontWeight = FontWeight.Bold, color = Blau)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Switch(live, { live = it; Dienste.einstellungen.liveVorschau = it })
                Text("  Nach jeder Änderung automatisch neu setzen")
            }
            Spacer(Modifier.height(8.dp))
            Text("Unterwegs: Installiere Tailscale auf PC und Handy und melde dich bei beiden mit demselben Konto an. " +
                "Die App findet den PC dann auch außerhalb des WLANs (danach einmal neu koppeln).", style = MaterialTheme.typography.bodySmall)
        }
    }
    if (entkoppeln) AlertDialog(onDismissRequest = { entkoppeln = false }, title = { Text("Entkoppeln?") },
        text = { Text("Die App vergisst den PC. Deine Projekte bleiben auf dem PC erhalten.") },
        confirmButton = { TextButton(onClick = { entkoppeln = false; Dienste.einstellungen.kopplung = null; onKoppeln() }) { Text("Entkoppeln") } },
        dismissButton = { TextButton(onClick = { entkoppeln = false }) { Text("Abbrechen") } })
}
