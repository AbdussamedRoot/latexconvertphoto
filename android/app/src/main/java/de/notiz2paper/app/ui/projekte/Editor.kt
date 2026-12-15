package de.notiz2paper.app.ui.projekte

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Checklist
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.ZoomIn
import androidx.compose.material.icons.filled.ZoomOut
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Tab
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Block
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.SetzErgebnis
import de.notiz2paper.app.daten.SyncBox
import de.notiz2paper.app.daten.SyncPunkt
import de.notiz2paper.app.daten.kodiere
import de.notiz2paper.app.ui.BLOCK_NAMEN
import de.notiz2paper.app.ui.Bild
import de.notiz2paper.app.ui.BildCache
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Hellblau
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.PdfAnsicht
import de.notiz2paper.app.ui.Rot
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.abschnittTitel
import de.notiz2paper.app.ui.ampelFarbe
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.start.teilen
import de.notiz2paper.app.ui.start.teilenDatei
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import java.io.File

/** Editor mit drei Ansichten: Foto | LaTeX-Code | PDF. Tippen springt zwischen ihnen hin und her. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Editor(pid: String, startFoto: String?, onZurueck: () -> Unit, onPruefen: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val snack = remember { SnackbarHostState() }
    var projekt by remember { mutableStateOf<Projekt?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    var tab by remember { mutableIntStateOf(if (startFoto != null) 0 else 2) }
    var gewaehlt by remember { mutableStateOf<String?>(null) }
    var foto by remember { mutableStateOf(startFoto) }
    var ergebnis by remember { mutableStateOf<SetzErgebnis?>(null) }
    var setzt by remember { mutableStateOf(false) }
    var pdf by remember { mutableStateOf<File?>(null) }
    var markierung by remember { mutableStateOf<SyncBox?>(null) }
    var bearbeiten by remember { mutableStateOf<Block?>(null) }
    var zoom by remember { mutableFloatStateOf(1f) }
    var setzJob by remember { mutableStateOf<Job?>(null) }

    suspend fun laden() {
        runCatching { Dienste.api.projekt(pid) }.onSuccess { projekt = it; fehler = null }.onFailure { fehler = it.meldung() }
    }

    fun setzen(verzoegert: Boolean = false) {
        setzJob?.cancel()
        setzJob = scope.launch {
            if (verzoegert) delay(900)
            setzt = true
            try {
                val e = Dienste.api.post<SetzErgebnis>("/api/projekte/$pid/kompilieren")
                ergebnis = e
                if (e.pdf) {
                    val (daten, _) = Dienste.api.bytes("/api/projekte/$pid/pdf")
                    val f = teilenDatei(ctx, "projekt_${pid}_${System.currentTimeMillis()}.pdf").apply { writeBytes(daten) }
                    pdf?.delete()
                    pdf = f
                }
            } catch (e: Exception) {
                snack.showSnackbar("Setzen fehlgeschlagen: ${e.meldung()}")
            } finally {
                setzt = false
            }
        }
    }

    fun zeigeImPdf(bid: String) {
        scope.launch {
            runCatching { Dienste.api.get<SyncBox>("/api/projekte/$pid/synctex/block/$bid") }
                .onSuccess { markierung = it; tab = 2 }
                .onFailure { snack.showSnackbar(it.meldung()) }
        }
    }

    fun waehle(bid: String, wechsel: Int? = null) {
        gewaehlt = bid
        projekt?.block(bid)?.quelle?.foto?.let { foto = it }
        if (wechsel != null) tab = wechsel
    }

    LaunchedEffect(pid) {
        laden()
        setzen()
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snack) },
        topBar = {
            TopAppBar(title = { Text(projekt?.titel ?: "Editor", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = { IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") } },
                actions = {
                    IconButton(onClick = onPruefen) { Icon(Icons.Default.Checklist, "Prüfen") }
                    IconButton(onClick = { setzen() }, enabled = !setzt) { Icon(Icons.Default.Refresh, "Neu setzen") }
                    IconButton(onClick = { pdf?.let { teilen(ctx, it, "application/pdf", "PDF teilen") } }, enabled = pdf != null) {
                        Icon(Icons.Default.Share, "PDF teilen")
                    }
                })
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            PrimaryTabRow(selectedTabIndex = tab) {
                listOf("Foto", "LaTeX-Code", "PDF").forEachIndexed { i, t -> Tab(tab == i, { tab = i }, text = { Text(t) }) }
            }
            if (setzt) LinearProgressIndicator(Modifier.fillMaxWidth())
            val p = projekt
            when {
                p == null && fehler != null -> FehlerKarte(fehler!!) { scope.launch { laden() } }
                p == null -> Laden()
                tab == 0 -> FotoAnsicht(p, foto, gewaehlt, { foto = it }) { bid -> waehle(bid) }
                tab == 1 -> CodeAnsicht(p, gewaehlt, ergebnis, { waehle(it) }, { bearbeiten = it },
                    { zeigeImPdf(it) }, { bid -> waehle(bid, 0) })
                else -> Column(Modifier.fillMaxSize()) {
                    SetzZusammenfassung(ergebnis, setzt) { bid -> waehle(bid, 1) }
                    val f = pdf
                    if (f == null) {
                        if (!setzt) HinweisKarte("Noch kein PDF", "Füge Fotos hinzu und lass sie erkennen – oder tippe oben auf ↻.",
                            modifier = Modifier.padding(12.dp))
                    } else Box(Modifier.weight(1f)) {
                        PdfAnsicht(f, Modifier.fillMaxSize(), zoom = zoom, markierung = markierung) { seite, x, y ->
                            scope.launch {
                                runCatching { Dienste.api.get<SyncPunkt>("/api/projekte/$pid/synctex?seite=$seite&x=$x&y=$y") }
                                    .onSuccess { r ->
                                        if (r.block != null) {
                                            waehle(r.block)
                                            markierung = runCatching { Dienste.api.get<SyncBox>("/api/projekte/$pid/synctex/block/${r.block}") }.getOrNull()
                                        } else snack.showSnackbar("Hier steht kein Block aus deinen Notizen (Titel, Kopf …).")
                                    }
                                    .onFailure { snack.showSnackbar(it.meldung()) }
                            }
                        }
                        IconButton(onClick = { zoom = if (zoom > 1f) 1f else 2f }, Modifier.align(Alignment.TopEnd)
                            .padding(8.dp).background(Color(0xCCFFFFFF), RoundedCornerShape(50))) {
                            Icon(if (zoom > 1f) Icons.Default.ZoomOut else Icons.Default.ZoomIn, "Zoom")
                        }
                    }
                    val b = gewaehlt?.let { p.block(it) }
                    if (b != null) GewaehltLeiste(b,
                        onCode = { tab = 1 },
                        onFoto = if (b.quelle?.foto != null) ({ tab = 0 }) else null,
                        onBearbeiten = { bearbeiten = b })
                }
            }
        }
    }

    bearbeiten?.let { b ->
        BlockDialog(projekt, b, onAbbrechen = { bearbeiten = null }) { felder ->
            bearbeiten = null
            scope.launch {
                runCatching { Dienste.api.blockAendern(pid, b.id, felder) }
                    .onSuccess { laden(); if (Dienste.einstellungen.liveVorschau) setzen(verzoegert = true) }
                    .onFailure { snack.showSnackbar(it.meldung()) }
            }
        }
    }
}

@Composable
private fun SetzZusammenfassung(e: SetzErgebnis?, setzt: Boolean, onBlock: (String) -> Unit) {
    if (e == null) {
        if (setzt) Text("Wird gesetzt …", Modifier.padding(12.dp))
        return
    }
    val woerter = e.statistik?.get("woerter_text")?.jsonPrimitive?.intOrNull
    var offen by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().background(Color(0xFFF1F4F8)).padding(horizontal = 12.dp, vertical = 6.dp)) {
        Text(buildString {
            append(if (e.ok) "✓ " else "✗ ")
            append("${e.seiten} Seite${if (e.seiten == 1) "" else "n"}")
            if (woerter != null) append(" · $woerter Wörter")
            append(" · ${"%.1f".format(e.dauer)} s")
        }, fontWeight = FontWeight.SemiBold, color = if (e.ok) Color(0xFF2E7D32) else Rot)
        e.grenzen.forEach { Text("⚠ $it", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8D6E00)) }
        val fehler = e.meldungen.filter { it.art == "fehler" }
        val warn = e.meldungen.filter { it.art != "fehler" }
        if (fehler.isNotEmpty() || warn.isNotEmpty()) {
            TextButton(onClick = { offen = !offen }) {
                Text("${fehler.size} Fehler, ${warn.size} Hinweise " + if (offen) "ausblenden" else "anzeigen")
            }
            if (offen) (fehler + warn).take(20).forEach { m ->
                Column(Modifier.fillMaxWidth().padding(vertical = 3.dp).let { if (m.block != null) it.clickable { onBlock(m.block) } else it }) {
                    Text(m.erklaerung.ifBlank { m.text }, style = MaterialTheme.typography.bodySmall,
                        color = if (m.art == "fehler") Rot else Color.DarkGray)
                    if (m.block != null) Text("→ zum Block ${m.block}", style = MaterialTheme.typography.labelSmall, color = Hellblau)
                }
            }
        }
    }
}

@Composable
private fun GewaehltLeiste(b: Block, onCode: () -> Unit, onFoto: (() -> Unit)?, onBearbeiten: () -> Unit) {
    Row(Modifier.fillMaxWidth().background(Color(0xFFE3EEF9)).padding(horizontal = 8.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text("${BLOCK_NAMEN[b.art] ?: b.art}: ${b.bearbeitText}", Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
            fontFamily = FontFamily.Monospace, fontSize = 12.sp)
        TextButton(onClick = onCode) { Text("Code") }
        if (onFoto != null) TextButton(onClick = onFoto) { Text("Foto") }
        TextButton(onClick = onBearbeiten) { Text("Ändern") }
    }
}

// ------------------------------------------------------------------ Code-Ansicht

@Composable
private fun CodeAnsicht(
    p: Projekt, gewaehlt: String?, ergebnis: SetzErgebnis?, onWahl: (String) -> Unit, onBearbeiten: (Block) -> Unit,
    onImPdf: (String) -> Unit, onImFoto: (String) -> Unit,
) {
    var ganz by remember { mutableStateOf(false) }
    val liste = rememberLazyListState()
    val bloecke = p.abschnitte.flatMap { a -> listOf<Any>(a) + a.eintraege.flatMap { it.bloecke } }
    val fehlerBloecke = ergebnis?.meldungen?.filter { it.art == "fehler" }?.mapNotNull { it.block }?.toSet() ?: emptySet()
    LaunchedEffect(gewaehlt) {
        val i = bloecke.indexOfFirst { it is Block && it.id == gewaehlt }
        if (i >= 0) liste.animateScrollToItem(i + 1)
    }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.padding(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(!ganz, { ganz = false }, label = { Text("Blöcke") })
            FilterChip(ganz, { ganz = true }, label = { Text("Ganzer Quelltext") })
        }
        if (ganz) {
            var tex by remember { mutableStateOf<String?>(null) }
            LaunchedEffect(ergebnis) { tex = runCatching { Dienste.api.text("/api/projekte/${p.id}/tex") }.getOrElse { it.meldung() } }
            SelectionContainer {
                Text(tex ?: "Lädt …", Modifier.fillMaxSize().verticalScroll(rememberScrollState()).horizontalScroll(rememberScrollState())
                    .padding(8.dp), fontFamily = FontFamily.Monospace, fontSize = 11.sp)
            }
            return
        }
        LazyColumn(Modifier.fillMaxSize(), state = liste, contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item { Text("Tippe auf einen Block, um ihn zu wählen; „Ändern“ korrigiert ihn. Rot/gelb = bitte prüfen.",
                style = MaterialTheme.typography.bodySmall) }
            items(bloecke) { x ->
                when (x) {
                    is Block -> {
                        val sel = x.id == gewaehlt
                        Row(Modifier.fillMaxWidth().border(if (sel) 2.dp else 1.dp, if (sel) Blau else Color(0xFFDDE3EA), RoundedCornerShape(8.dp))
                            .background(Color.White, RoundedCornerShape(8.dp)).clickable { onWahl(x.id) }) {
                            val farbe = if (x.quelle?.geprueft == true) ampelFarbe("gruen") else ampelFarbe(x.ampel ?: if (x.ergaenzung) null else "gruen")
                            Box(Modifier.width(6.dp).height(54.dp).background(farbe, RoundedCornerShape(topStart = 8.dp, bottomStart = 8.dp)))
                            Column(Modifier.weight(1f).padding(8.dp)) {
                                Text((BLOCK_NAMEN[x.art] ?: x.art) + (if (x.eingerahmt) " · eingerahmt" else "") +
                                    (if (x.ergaenzung) " · eigener Text" else "") + (if (x.id in fehlerBloecke) " · LaTeX-Fehler" else ""),
                                    style = MaterialTheme.typography.labelSmall, color = if (x.id in fehlerBloecke) Rot else Color.Gray)
                                Text(x.bearbeitText.ifBlank { x.pfad ?: "" }, fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                                    maxLines = if (sel) 30 else 4, overflow = TextOverflow.Ellipsis)
                                if (sel) Row {
                                    TextButton(onClick = { onBearbeiten(x) }) { Text("Ändern") }
                                    TextButton(onClick = { onImPdf(x.id) }) { Text("Im PDF") }
                                    if (x.quelle?.foto != null) TextButton(onClick = { onImFoto(x.id) }) { Text("Im Foto") }
                                }
                            }
                        }
                    }
                    is de.notiz2paper.app.daten.Abschnitt -> if (x.eintraege.any { it.bloecke.isNotEmpty() }) {
                        Text(abschnittTitel(x), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold, color = Blau,
                            modifier = Modifier.padding(top = 8.dp))
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ Foto-Ansicht

@Composable
private fun FotoAnsicht(p: Projekt, foto: String?, gewaehlt: String?, onFoto: (String) -> Unit, onWahl: (String) -> Unit) {
    val fotos = p.abschnitte.flatMap { a -> a.eintraege.filter { it.typ == "foto" && it.foto != null }.map { it.foto!! } }
    if (fotos.isEmpty()) {
        HinweisKarte("Noch keine Fotos", "Füge im Projekt Fotos hinzu.", modifier = Modifier.padding(12.dp))
        return
    }
    val aktuell = foto?.takeIf { it in fotos } ?: fotos.first()
    val bloecke = p.alleBloecke().filter { it.quelle?.foto == aktuell && it.quelle.bbox?.size == 4 }
    Column(Modifier.fillMaxSize()) {
        LazyRow(contentPadding = PaddingValues(8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            items(fotos) { f -> FilterChip(f == aktuell, { onFoto(f) }, label = { Text("Foto ${f.removePrefix("f")}") }) }
        }
        Text("Rahmen = erkannte Blöcke. Antippen wählt den Block (dann „LaTeX-Code“ oder „PDF“).",
            Modifier.padding(horizontal = 12.dp), style = MaterialTheme.typography.bodySmall)
        Box(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(8.dp)) {
            ServerBild("/api/projekte/${p.id}/fotos/$aktuell?breite=1400&entzerrt=true", Modifier.fillMaxWidth()) { bild ->
                Rahmen(bild, bloecke, gewaehlt, onWahl)
            }
        }
    }
}

@Composable
private fun Rahmen(bild: Bild, bloecke: List<Block>, gewaehlt: String?, onWahl: (String) -> Unit) {
    val faktor = bild.faktor ?: 1.0
    Canvas(Modifier.fillMaxWidth().aspectRatio(bild.breite.toFloat() / bild.hoehe).pointerInput(bloecke) {
        detectTapGestures { o ->
            val s = size.width / bild.breite.toFloat()
            bloecke.firstOrNull { b ->
                val bb = b.quelle!!.bbox!!
                val x = o.x / s / faktor
                val y = o.y / s / faktor
                x >= bb[0] && x <= bb[2] && y >= bb[1] && y <= bb[3]
            }?.let { onWahl(it.id) }
        }
    }) {
        val s = size.width / bild.breite.toFloat() * faktor.toFloat()
        bloecke.forEach { b ->
            val bb = b.quelle!!.bbox!!
            val sel = b.id == gewaehlt
            val farbe = if (b.quelle.geprueft) ampelFarbe("gruen") else ampelFarbe(b.ampel)
            drawRect(farbe.copy(alpha = if (sel) 0.25f else 0.08f), Offset((bb[0] * s).toFloat(), (bb[1] * s).toFloat()),
                Size(((bb[2] - bb[0]) * s).toFloat(), ((bb[3] - bb[1]) * s).toFloat()))
            drawRect(if (sel) Blau else farbe, Offset((bb[0] * s).toFloat(), (bb[1] * s).toFloat()),
                Size(((bb[2] - bb[0]) * s).toFloat(), ((bb[3] - bb[1]) * s).toFloat()), style = Stroke(if (sel) 5f else 2.5f))
        }
    }
}

// ------------------------------------------------------------------ Block bearbeiten

/** Zeigt (wenn vorhanden) den Fotoausschnitt über dem Code, damit Foto und LaTeX direkt verglichen werden können. */
@Composable
fun BlockDialog(p: Projekt?, b: Block, onAbbrechen: () -> Unit, onSpeichern: (Map<String, JsonElement>) -> Unit) {
    var text by remember(b.id) { mutableStateOf(b.bearbeitText) }
    var eingerahmt by remember(b.id) { mutableStateOf(b.eingerahmt) }
    var vorschau by remember(b.id) { mutableIntStateOf(0) }
    AlertDialog(onDismissRequest = onAbbrechen, title = { Text("${BLOCK_NAMEN[b.art] ?: b.art} bearbeiten") }, text = {
        Column(Modifier.verticalScroll(rememberScrollState())) {
            val q = b.quelle
            if (p != null && q?.foto != null && q.bbox?.size == 4) FotoAusschnitt(p.id, q.foto, q.bbox)
            OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth(), minLines = 3,
                textStyle = MaterialTheme.typography.bodyMedium.copy(fontFamily = FontFamily.Monospace),
                label = { Text(if (b.art == "herleitung") "LaTeX, eine Zeile pro Rechenschritt" else if (b.art == "text") "Text mit \$…\$" else "LaTeX") })
            if (b.art in listOf("formel", "herleitung")) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(eingerahmt, { eingerahmt = it })
                    Text("eingerahmtes Ergebnis")
                }
                TextButton(onClick = { vorschau++ }) { Text("Gesetzt anzeigen") }
                if (vorschau > 0) {
                    val src = if (b.art == "herleitung") "\\begin{aligned}" + text.lines().joinToString("\\\\") + "\\end{aligned}" else text
                    ServerBild("/api/formel.png?latex=${kodiere(src)}", Modifier.fillMaxWidth().padding(vertical = 4.dp))
                }
            }
            TextButton(onClick = { text = "\\todo{unleserlich}" }) { Text("Unleserlich markieren") }
            Text("Korrekturen an erkannten Zeilen merkt sich dein Schriftprofil – die Erkennung lernt daraus.",
                style = MaterialTheme.typography.bodySmall, color = Color.Gray)
        }
    }, confirmButton = {
        TextButton(onClick = {
            val felder = mutableMapOf<String, JsonElement>("eingerahmt" to JsonPrimitive(eingerahmt))
            if (text.trim() == "\\todo{unleserlich}") {
                felder["art"] = JsonPrimitive("todo"); felder["inhalt"] = JsonPrimitive("unleserlich")
            } else if (b.art == "herleitung") felder["zeilen"] = JsonArray(text.lines().filter { it.isNotBlank() }.map { JsonPrimitive(it) })
            else felder["inhalt"] = JsonPrimitive(text)
            onSpeichern(felder)
        }) { Text("Speichern") }
    }, dismissButton = { TextButton(onClick = onAbbrechen) { Text("Abbrechen") } })
}

/** Schneidet den Bereich eines Blocks aus dem entzerrten Foto (aus dem Bild-Zwischenspeicher). */
@Composable
fun FotoAusschnitt(pid: String, foto: String, bbox: List<Double>) {
    val pfad = "/api/projekte/$pid/fotos/$foto?breite=1400&entzerrt=true"
    var bild by remember(pfad) { mutableStateOf(BildCache.holen(pfad)) }
    LaunchedEffect(pfad) { if (bild == null) bild = runCatching { BildCache.laden(pfad) }.getOrNull() }
    val b = bild ?: return
    val f = b.faktor ?: 1.0
    val x0 = ((bbox[0] * f).toInt() - 8).coerceIn(0, b.breite - 1)
    val y0 = ((bbox[1] * f).toInt() - 8).coerceIn(0, b.hoehe - 1)
    val x1 = ((bbox[2] * f).toInt() + 8).coerceIn(x0 + 1, b.breite)
    val y1 = ((bbox[3] * f).toInt() + 8).coerceIn(y0 + 1, b.hoehe)
    Canvas(Modifier.fillMaxWidth().aspectRatio((x1 - x0).toFloat() / (y1 - y0)).clipToBounds()
        .border(1.dp, Color(0xFFDDE3EA))) {
        drawImage(b.bitmap, srcOffset = IntOffset(x0, y0), srcSize = IntSize(x1 - x0, y1 - y0),
            dstSize = IntSize(size.width.toInt(), size.height.toInt()))
    }
    Spacer(Modifier.height(8.dp))
}

