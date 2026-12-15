package de.notiz2paper.app.ui.projekte

import android.app.Activity
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.Checklist
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.DocumentScanner
import androidx.compose.material.icons.filled.DragHandle
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import com.google.mlkit.vision.documentscanner.GmsDocumentScannerOptions
import com.google.mlkit.vision.documentscanner.GmsDocumentScanning
import com.google.mlkit.vision.documentscanner.GmsDocumentScanningResult
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Abschnitt
import de.notiz2paper.app.daten.Auftrag
import de.notiz2paper.app.daten.Eintrag
import de.notiz2paper.app.daten.FotoAntwort
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.ui.ABSCHNITT_NAMEN
import de.notiz2paper.app.ui.AmpelPunkt
import de.notiz2paper.app.ui.AuftragKarte
import de.notiz2paper.app.ui.BildCache
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.Gelb
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.QualitaetsDialog
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.abschnittTitel
import de.notiz2paper.app.ui.auftragVerfolgen
import de.notiz2paper.app.ui.kamera.FotoKamera
import de.notiz2paper.app.ui.kamera.MitKameraErlaubnis
import de.notiz2paper.app.ui.kamera.Rahmen
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.uriLesen
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** Wohin ein neues Foto kommt. */
private data class Ziel(val abschnitt: String, val nach: String? = null, val nahaufnahmeVon: String? = null)

private sealed class Zeile(val key: String) {
    class Kopf(val a: Abschnitt) : Zeile("a:" + a.id)
    class Eintr(val e: Eintrag) : Zeile(e.id)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjektSeite(
    pid: String,
    onZurueck: () -> Unit,
    onEditor: (String?) -> Unit,
    onPruefen: () -> Unit,
    onVersionen: () -> Unit,
    onAngaben: () -> Unit,
    onVorlageWechseln: () -> Unit,
    onLiteratur: () -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val snack = remember { SnackbarHostState() }
    var projekt by remember { mutableStateOf<Projekt?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    var auftrag by remember { mutableStateOf<Auftrag?>(null) }
    var kamera by remember { mutableStateOf<Ziel?>(null) }
    var gespeichert by remember { mutableIntStateOf(0) }
    val warnungen = remember { mutableStateListOf<FotoAntwort>() }
    var hinzufuegenFuer by remember { mutableStateOf<String?>(null) }
    var textBearbeiten by remember { mutableStateOf<Pair<String, Eintrag?>?>(null) }   // (Abschnitt, Eintrag | neu)
    var menue by remember { mutableStateOf(false) }
    var loeschenFragen by remember { mutableStateOf(false) }
    var galerieZiel by remember { mutableStateOf<Ziel?>(null) }
    var offenePruefungen by remember { mutableIntStateOf(0) }

    suspend fun laden() {
        try {
            val p = Dienste.api.projekt(pid)
            projekt = p
            fehler = null
            offenePruefungen = p.alleBloecke().count { (it.ampel == "rot" || it.ampel == "gelb") && it.quelle?.geprueft != true }
        } catch (e: Exception) {
            fehler = e.meldung()
        }
    }

    fun erkennungVerfolgen(a: Auftrag) {
        auftrag = a
        scope.launch {
            try {
                val fertig = auftragVerfolgen(a.id) { auftrag = it }
                laden()
                if (fertig.status == "fertig") {
                    auftrag = null
                    snack.showSnackbar(if (offenePruefungen > 0) "Erkennung fertig – $offenePruefungen Stellen zum Prüfen" else "Erkennung fertig")
                }
            } catch (e: Exception) {
                fehler = e.meldung()
            }
        }
    }

    LaunchedEffect(pid) {
        laden()
        runCatching { Dienste.api.get<List<Auftrag>>("/api/projekte/$pid/auftraege") }.getOrNull()
            ?.firstOrNull { it.laeuft && it.art == "erkennung" }?.let { erkennungVerfolgen(it) }
    }

    suspend fun hochladen(ziel: Ziel, daten: ByteArray) {
        try {
            val r = Dienste.api.fotoHochladen(pid, daten, ziel.abschnitt, ziel.nach, ziel.nahaufnahmeVon)
            gespeichert++
            if (r.qualitaet.warnungen.isNotEmpty()) warnungen.add(r)
            laden()
        } catch (e: Exception) {
            snack.showSnackbar("Foto nicht gespeichert: ${e.meldung()}")
        }
    }

    val galerie = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(30)) { uris ->
        val z = galerieZiel ?: return@rememberLauncherForActivityResult
        scope.launch {
            for (u in uris) runCatching { uriLesen(ctx, u) }.onSuccess { hochladen(z, it) }
            if (uris.isNotEmpty()) snack.showSnackbar("${uris.size} Foto(s) hinzugefügt")
        }
    }
    val scanner = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { r ->
        val z = galerieZiel ?: return@rememberLauncherForActivityResult
        if (r.resultCode != Activity.RESULT_OK) return@rememberLauncherForActivityResult
        val seiten = GmsDocumentScanningResult.fromActivityResultIntent(r.data)?.pages ?: return@rememberLauncherForActivityResult
        scope.launch { for (s in seiten) runCatching { uriLesen(ctx, s.imageUri) }.onSuccess { hochladen(z, it) } }
    }

    fun scannerStarten(z: Ziel) {
        galerieZiel = z
        val opt = GmsDocumentScannerOptions.Builder().setGalleryImportAllowed(false).setPageLimit(20)
            .setResultFormats(GmsDocumentScannerOptions.RESULT_FORMAT_JPEG)
            .setScannerMode(GmsDocumentScannerOptions.SCANNER_MODE_BASE).build()
        scope.launch {
            try {
                val sender = GmsDocumentScanning.getClient(opt).getStartScanIntent(ctx as Activity).await()
                scanner.launch(IntentSenderRequest.Builder(sender).build())
            } catch (e: Exception) {
                snack.showSnackbar("Dokumentenscanner nicht verfügbar (Google-Play-Dienste?): ${e.meldung()}")
            }
        }
    }

    // ------------------------------------------------------------------ Kamera (Serienaufnahme)
    val k = kamera
    if (k != null) {
        MitKameraErlaubnis {
            val nah = k.nahaufnahmeVon != null
            FotoKamera(
                titel = if (nah) "Nahaufnahme" else "${projekt?.abschnitte?.firstOrNull { it.id == k.abschnitt }?.let { abschnittTitel(it) } ?: ""}" +
                    if (gespeichert > 0) " · $gespeichert gespeichert" else "",
                hinweis = if (nah) "Nah an die kleinen Indizes – die Stelle soll scharf und groß sein." else
                    "Eine Seite pro Foto. Nach dem Foto kannst du gleich die nächste Seite aufnehmen; fertig mit ✕.",
                rahmen = if (nah) Rahmen.FREI else Rahmen.A4,
                onAbbrechen = { kamera = null },
                onFoto = { f ->
                    if (nah) kamera = null
                    scope.launch { hochladen(k, f.readBytes()); f.delete() }
                },
            )
        }
        return
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snack) },
        topBar = {
            TopAppBar(
                title = { Text(projekt?.titel ?: "Projekt", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = { IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") } },
                actions = {
                    IconButton(onClick = onPruefen) {
                        BadgedBox(badge = { if (offenePruefungen > 0) Badge { Text("$offenePruefungen") } }) {
                            Icon(Icons.Default.Checklist, "Prüfen")
                        }
                    }
                    IconButton(onClick = { onEditor(null) }) { Icon(Icons.Default.Description, "LaTeX und PDF") }
                    IconButton(onClick = { menue = true }) { Icon(Icons.Default.MoreVert, "Mehr") }
                    DropdownMenu(menue, { menue = false }) {
                        DropdownMenuItem(text = { Text("Angaben bearbeiten") }, onClick = { menue = false; onAngaben() })
                        DropdownMenuItem(text = { Text("Vorlage wechseln") }, onClick = { menue = false; onVorlageWechseln() })
                        DropdownMenuItem(text = { Text("Literatur") }, onClick = { menue = false; onLiteratur() })
                        DropdownMenuItem(text = { Text("Versionen") }, onClick = { menue = false; onVersionen() })
                        DropdownMenuItem(text = { Text("Abschnitt hinzufügen") }, onClick = {
                            menue = false
                            val p = projekt ?: return@DropdownMenuItem
                            scope.launch {
                                runCatching { gliederungSpeichern(p.id, p.abschnitte + Abschnitt("", "Neuer Abschnitt", "frei")) }
                                    .onFailure { snack.showSnackbar(it.meldung()) }
                                laden()
                            }
                        })
                        DropdownMenuItem(text = { Text("Projekt löschen") }, onClick = { menue = false; loeschenFragen = true })
                    }
                },
            )
        },
    ) { pad ->
        val p = projekt
        when {
            p == null && fehler != null -> FehlerKarte(fehler!!, Modifier.padding(pad)) { scope.launch { laden() } }
            p == null -> Laden(modifier = Modifier.padding(pad).fillMaxSize())
            else -> Gliederung(p, Modifier.padding(pad), auftrag, fehler,
                onHinzufuegen = { hinzufuegenFuer = it },
                onFotoAktion = { e, aktion ->
                    when (aktion) {
                        "nah" -> { gespeichert = 0; kamera = Ziel(abschnittVon(p, e.id), nahaufnahmeVon = e.foto) }
                        "neu" -> scope.launch {
                            runCatching { Dienste.api.erkennen(pid, listOfNotNull(e.foto)) }.onSuccess { erkennungVerfolgen(it) }
                                .onFailure { snack.showSnackbar(it.meldung()) }
                        }
                        "loeschen" -> scope.launch { runCatching { Dienste.api.delete("/api/projekte/$pid/eintraege/${e.id}") }; laden() }
                        "editor" -> onEditor(e.foto)
                    }
                },
                onText = { a, e -> textBearbeiten = a to e },
                onVerschoben = { neu ->
                    projekt = p.copy(abschnitte = neu)
                    scope.launch { runCatching { gliederungSpeichern(pid, neu) }.onFailure { snack.showSnackbar(it.meldung()) }; laden() }
                },
                onErkennen = {
                    scope.launch {
                        runCatching { Dienste.api.erkennen(pid) }.onSuccess { erkennungVerfolgen(it) }
                            .onFailure { snack.showSnackbar(it.meldung()) }
                    }
                },
                onAbschnittUmbenennen = { a, titel ->
                    scope.launch {
                        runCatching { gliederungSpeichern(pid, p.abschnitte.map { if (it.id == a.id) it.copy(titel = titel) else it }) }
                            .onFailure { snack.showSnackbar(it.meldung()) }
                        laden()
                    }
                },
            )
        }
    }

    hinzufuegenFuer?.let { aid ->
        AlertDialog(onDismissRequest = { hinzufuegenFuer = null }, title = { Text("Hinzufügen") }, text = {
            Column {
                listOf(
                    Triple(Icons.Default.CameraAlt, "Fotos aufnehmen (mit Rahmen)") { gespeichert = 0; kamera = Ziel(aid) },
                    Triple(Icons.Default.PhotoLibrary, "Aus der Galerie (mehrere)") {
                        galerieZiel = Ziel(aid); galerie.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    },
                    Triple(Icons.Default.DocumentScanner, "Dokumentenscanner (Google)") { scannerStarten(Ziel(aid)) },
                    Triple(Icons.Default.Edit, "Text tippen oder diktieren") { textBearbeiten = aid to null },
                ).forEach { (icon, text, aktion) ->
                    Row(Modifier.fillMaxWidth().clickable { hinzufuegenFuer = null; aktion() }.padding(vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Icon(icon, null, tint = Blau)
                        Spacer(Modifier.width(14.dp))
                        Text(text)
                    }
                }
            }
        }, confirmButton = { TextButton(onClick = { hinzufuegenFuer = null }) { Text("Abbrechen") } })
    }

    textBearbeiten?.let { (aid, e) ->
        TextDialog(e?.bloecke?.firstOrNull()?.inhalt ?: "", projekt?.sprache ?: "de", onAbbrechen = { textBearbeiten = null }) { text ->
            textBearbeiten = null
            scope.launch {
                runCatching {
                    if (e == null) {
                        Dienste.api.post<JsonObject>("/api/projekte/$pid/eintraege", JsonObject(mapOf(
                            "abschnitt" to JsonPrimitive(aid), "inhalt" to JsonPrimitive(text))))
                    } else {
                        val b = e.bloecke.firstOrNull()
                        if (b != null) Dienste.api.blockAendern(pid, b.id, mapOf("inhalt" to JsonPrimitive(text)))
                    }
                }.onFailure { snack.showSnackbar(it.meldung()) }
                laden()
            }
        }
    }

    warnungen.firstOrNull()?.let { w ->
        QualitaetsDialog(w.qualitaet,
            onNeu = {
                warnungen.removeAt(0)
                val p = projekt
                scope.launch {
                    w.eintrag?.let { runCatching { Dienste.api.delete("/api/projekte/$pid/eintraege/${it.id}") } }
                    laden()
                }
                if (p != null && w.eintrag != null) { gespeichert = 0; kamera = Ziel(abschnittVon(p, w.eintrag.id)) }
            },
            onTrotzdem = { warnungen.removeAt(0) })
    }

    if (loeschenFragen) {
        AlertDialog(onDismissRequest = { loeschenFragen = false }, title = { Text("Projekt löschen?") },
            text = { Text("Fotos, Erkennung und alle Versionen dieses Projekts werden auf dem PC gelöscht.") },
            confirmButton = {
                TextButton(onClick = {
                    loeschenFragen = false
                    scope.launch { runCatching { Dienste.api.delete("/api/projekte/$pid") }; onZurueck() }
                }) { Text("Löschen", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { loeschenFragen = false }) { Text("Abbrechen") } })
    }
}

private fun abschnittVon(p: Projekt, eid: String): String =
    p.abschnitte.firstOrNull { a -> a.eintraege.any { it.id == eid } }?.id ?: p.abschnitte.first().id

suspend fun gliederungSpeichern(pid: String, abschnitte: List<Abschnitt>) {
    val liste = abschnitte.map { a ->
        JsonObject(buildMap {
            if (a.id.isNotBlank()) put("id", JsonPrimitive(a.id))
            put("titel", JsonPrimitive(a.titel))
            put("art", JsonPrimitive(a.art))
            put("eintraege", JsonArray(a.eintraege.map { JsonPrimitive(it.id) }))
        })
    }
    Dienste.api.put<JsonObject>("/api/projekte/$pid/gliederung", JsonObject(mapOf("abschnitte" to JsonArray(liste))))
}

/** Abschnitte mit ihren Einträgen; Einträge lassen sich lange drücken und verschieben (auch zwischen Abschnitten). */
@Composable
private fun Gliederung(
    p: Projekt,
    modifier: Modifier,
    auftrag: Auftrag?,
    fehler: String?,
    onHinzufuegen: (String) -> Unit,
    onFotoAktion: (Eintrag, String) -> Unit,
    onText: (String, Eintrag) -> Unit,
    onVerschoben: (List<Abschnitt>) -> Unit,
    onErkennen: () -> Unit,
    onAbschnittUmbenennen: (Abschnitt, String) -> Unit,
) {
    val zeilen = remember(p) {
        mutableStateListOf<Zeile>().apply { p.abschnitte.forEach { a -> add(Zeile.Kopf(a)); a.eintraege.forEach { add(Zeile.Eintr(it)) } } }
    }
    val liste = rememberLazyListState()
    var gezogen by remember { mutableStateOf<String?>(null) }
    var versatz by remember { mutableFloatStateOf(0f) }
    var umbenennen by remember { mutableStateOf<Abschnitt?>(null) }
    val neueFotos = p.abschnitte.flatMap { it.eintraege }.count { it.typ == "foto" && it.status != "erkannt" }

    fun ergebnis(): List<Abschnitt> {
        val out = mutableListOf<Abschnitt>()
        for (z in zeilen) when (z) {
            is Zeile.Kopf -> out.add(z.a.copy(eintraege = emptyList()))
            is Zeile.Eintr -> if (out.isNotEmpty()) out[out.lastIndex] = out.last().copy(eintraege = out.last().eintraege + z.e)
        }
        return out
    }

    LazyColumn(modifier.fillMaxSize(), state = liste, contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (auftrag != null) item { AuftragKarte(auftrag) }
        if (fehler != null) item { FehlerKarte(fehler) }
        if (neueFotos > 0 && auftrag?.laeuft != true) item {
            Button(onClick = onErkennen, Modifier.fillMaxWidth()) { Text(if (neueFotos == 1) "1 Foto erkennen" else "$neueFotos Fotos erkennen") }
        }
        if (p.abschnitte.all { it.eintraege.isEmpty() }) item {
            HinweisKarte("So geht’s", "Tippe bei einem Abschnitt auf +, um Fotos deiner Notizen hinzuzufügen. Du kannst Fotos " +
                "und eigenen Text später durch langes Drücken verschieben.")
        }
        items(zeilen, key = { it.key }) { z ->
            when (z) {
                is Zeile.Kopf -> Row(Modifier.fillMaxWidth().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(abschnittTitel(z.a), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold,
                        color = Blau, modifier = Modifier.weight(1f).clickable { umbenennen = z.a })
                    IconButton(onClick = { onHinzufuegen(z.a.id) }) { Icon(Icons.Default.Add, "Hinzufügen zu ${abschnittTitel(z.a)}") }
                }
                is Zeile.Eintr -> {
                    val zieht = gezogen == z.e.id
                    Box(Modifier.zIndex(if (zieht) 1f else 0f).graphicsLayer { translationY = if (zieht) versatz else 0f }
                        .pointerInput(z.e.id, zeilen) {
                            detectDragGesturesAfterLongPress(
                                onDragStart = { gezogen = z.e.id; versatz = 0f },
                                onDragEnd = { gezogen = null; versatz = 0f; onVerschoben(ergebnis()) },
                                onDragCancel = { gezogen = null; versatz = 0f },
                                onDrag = { ch, d ->
                                    ch.consume()
                                    versatz += d.y
                                    val info = liste.layoutInfo.visibleItemsInfo
                                    val ich = info.firstOrNull { it.key == z.e.id } ?: return@detectDragGesturesAfterLongPress
                                    val mitte = ich.offset + versatz + ich.size / 2f
                                    val ziel = info.firstOrNull { it.key != z.e.id && mitte > it.offset && mitte < it.offset + it.size }
                                        ?: return@detectDragGesturesAfterLongPress
                                    val von = zeilen.indexOfFirst { it.key == z.e.id }
                                    val nach = zeilen.indexOfFirst { it.key == ziel.key }
                                    if (von < 0 || nach <= 0) return@detectDragGesturesAfterLongPress   // nie vor den ersten Abschnitt
                                    zeilen.add(nach, zeilen.removeAt(von))
                                    versatz += (ich.offset - ziel.offset).toFloat()
                                },
                            )
                        }) {
                        EintragKarte(p, z.e, zieht, onFotoAktion) { onText(abschnittVon(p, z.e.id), z.e) }
                    }
                }
            }
        }
        item { Spacer(Modifier.height(60.dp)) }
    }

    umbenennen?.let { a ->
        var titel by remember(a.id) { mutableStateOf(abschnittTitel(a)) }
        AlertDialog(onDismissRequest = { umbenennen = null }, title = { Text("Abschnitt umbenennen") },
            text = {
                Column {
                    OutlinedTextField(titel, { titel = it }, singleLine = true)
                    Text("Art: ${ABSCHNITT_NAMEN[a.art] ?: a.art}", style = MaterialTheme.typography.bodySmall)
                }
            },
            confirmButton = { TextButton(onClick = { umbenennen = null; onAbschnittUmbenennen(a, titel) }) { Text("Speichern") } },
            dismissButton = { TextButton(onClick = { umbenennen = null }) { Text("Abbrechen") } })
    }
}

@Composable
private fun EintragKarte(p: Projekt, e: Eintrag, zieht: Boolean, onFotoAktion: (Eintrag, String) -> Unit, onText: () -> Unit) {
    var menue by remember { mutableStateOf(false) }
    Card(Modifier.fillMaxWidth(), elevation = CardDefaults.cardElevation(if (zieht) 8.dp else 1.dp),
        colors = CardDefaults.cardColors(containerColor = if (zieht) Color(0xFFE3EEF9) else Color.White)) {
        Row(Modifier.padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.DragHandle, "Lange drücken zum Verschieben", tint = Color.LightGray)
            Spacer(Modifier.width(6.dp))
            if (e.typ == "foto" && e.foto != null) {
                ServerBild("/api/projekte/${p.id}/fotos/${e.foto}?breite=240", Modifier.size(width = 64.dp, height = 84.dp)
                    .background(Color(0xFFEEEEEE), RoundedCornerShape(4.dp)).clickable { onFotoAktion(e, "editor") },
                    contentScale = ContentScale.Crop)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f).clickable { onFotoAktion(e, "editor") }) {
                    val info = p.fotos[e.foto]
                    Text("Foto ${e.foto.removePrefix("f")}" + (info?.nahaufnahmen?.size?.takeIf { it > 0 }?.let { " + $it Nahaufnahme(n)" } ?: ""),
                        fontWeight = FontWeight.SemiBold)
                    if (e.status == "erkannt") {
                        val z = e.bloecke.groupingBy { if (it.quelle?.geprueft == true) "gruen" else it.ampel ?: "gruen" }.eachCount()
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            listOf("rot", "gelb", "gruen").forEach { f ->
                                if ((z[f] ?: 0) > 0) { AmpelPunkt(f, 10); Text(" ${z[f]}  ", style = MaterialTheme.typography.bodySmall) }
                            }
                        }
                    } else Text("noch nicht erkannt", style = MaterialTheme.typography.bodySmall, color = Color.Gray)
                    if (info?.qualitaet?.warnungen?.isNotEmpty() == true) Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Warning, null, Modifier.size(14.dp), tint = Gelb)
                        Text(" " + info.qualitaet.warnungen.first(), style = MaterialTheme.typography.bodySmall, maxLines = 1,
                            overflow = TextOverflow.Ellipsis)
                    }
                }
            } else {
                val text = e.bloecke.joinToString("\n") { it.bearbeitText }
                Column(Modifier.weight(1f).clickable(onClick = onText)) {
                    Text("Eigener Text", style = MaterialTheme.typography.labelMedium, color = Color.Gray)
                    Text(text.ifBlank { "(leer)" }, maxLines = 4, overflow = TextOverflow.Ellipsis)
                }
            }
            Box {
                IconButton(onClick = { menue = true }) { Icon(Icons.Default.MoreVert, "Aktionen") }
                DropdownMenu(menue, { menue = false }) {
                    if (e.typ == "foto") {
                        DropdownMenuItem(text = { Text("Im Editor zeigen") }, onClick = { menue = false; onFotoAktion(e, "editor") })
                        DropdownMenuItem(text = { Text("Nahaufnahme hinzufügen") }, onClick = { menue = false; onFotoAktion(e, "nah") })
                        DropdownMenuItem(text = { Text(if (e.status == "erkannt") "Neu erkennen (Änderungen gehen verloren)" else "Jetzt erkennen") },
                            onClick = { menue = false; onFotoAktion(e, "neu") })
                    } else {
                        DropdownMenuItem(text = { Text("Bearbeiten") }, onClick = { menue = false; onText() })
                    }
                    DropdownMenuItem(text = { Text("Löschen") }, onClick = { menue = false; onFotoAktion(e, "loeschen") })
                }
            }
        }
    }
}

/** Text tippen oder diktieren (Spracherkennung des Handys). Inline-Formeln als $...$. */
@Composable
fun TextDialog(start: String, sprache: String, onAbbrechen: () -> Unit, onOk: (String) -> Unit) {
    var text by remember { mutableStateOf(start) }
    val diktat = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        val t = r.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (r.resultCode == Activity.RESULT_OK && t != null) text = (text.trimEnd() + " " + t).trim()
    }
    AlertDialog(onDismissRequest = onAbbrechen, title = { Text("Eigener Text") }, text = {
        Column {
            OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth(), minLines = 5,
                placeholder = { Text("Text zwischen den Fotos. Formeln im Text als \$...\$, z. B. \$r = 2M\$.") })
            TextButton(onClick = {
                diktat.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE, if (sprache == "en") "en-US" else "de-DE"))
            }) {
                Icon(Icons.Default.Mic, null)
                Text(" Diktieren")
            }
        }
    }, confirmButton = { TextButton(onClick = { onOk(text) }) { Text("Speichern") } },
        dismissButton = { TextButton(onClick = onAbbrechen) { Text("Abbrechen") } })
}
