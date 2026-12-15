package de.notiz2paper.app.ui.projekte

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.InputChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Aufgeloest
import de.notiz2paper.app.daten.FeldInfo
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.Variante
import de.notiz2paper.app.daten.Vorlage
import de.notiz2paper.app.daten.VorlagenAntwort
import de.notiz2paper.app.daten.anzeige
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.PdfAnsicht
import de.notiz2paper.app.ui.Rot
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.rememberLadung
import de.notiz2paper.app.ui.start.teilenDatei
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Vorlagen werden einmal pro App-Start geladen. */
object VorlagenSpeicher {
    private var cache: VorlagenAntwort? = null
    suspend fun holen(): VorlagenAntwort = cache ?: Dienste.api.vorlagen().also { cache = it }
}

// =================================================================== Galerie

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Galerie(titel: String = "Vorlage wählen", onWahl: (Vorlage, Variante) -> Unit, onZurueck: () -> Unit) {
    val daten = rememberLadung { VorlagenSpeicher.holen() }
    var vorschau by remember { mutableStateOf<Vorlage?>(null) }
    Scaffold(topBar = {
        TopAppBar(title = { Text(titel) }, navigationIcon = {
            IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        })
    }) { pad ->
        val d = daten.daten
        when {
            daten.fehler != null -> FehlerKarte(daten.fehler!!, Modifier.padding(pad)) { daten.neuLaden() }
            d == null -> Laden("Vorlagen werden geladen …", Modifier.fillMaxSize().padding(pad))
            else -> LazyVerticalGrid(GridCells.Adaptive(150.dp), Modifier.padding(pad), contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                d.vorlagen.groupBy { it.kategorieName.ifBlank { it.kategorie } }.forEach { (kat, liste) ->
                    item(span = { GridItemSpan(maxLineSpan) }) {
                        Text(kat, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold, color = Blau,
                            modifier = Modifier.padding(top = 8.dp))
                    }
                    items(liste, key = { it.id }) { v -> VorlagenKachel(v) { vorschau = v } }
                }
            }
        }
    }
    vorschau?.let { v -> VorlagenVorschau(v, onSchliessen = { vorschau = null }) { var_ -> vorschau = null; onWahl(v, var_) } }
}

@Composable
private fun VorlagenKachel(v: Vorlage, onClick: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        val erste = v.varianten.firstOrNull()
        Box(Modifier.fillMaxWidth().aspectRatio(0.72f).background(Color(0xFFE9ECF1)), contentAlignment = Alignment.Center) {
            if (erste != null && erste.vorschau) ServerBild("/api/vorlagen/${v.id}/${erste.id}/klein.png", Modifier.fillMaxWidth())
            else Text(v.name, Modifier.padding(8.dp))
        }
        Column(Modifier.padding(8.dp)) {
            Text(v.name, style = MaterialTheme.typography.titleSmall, maxLines = 3)
            if (v.varianten.size > 1) Text("${v.varianten.size} Varianten", style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** Ganzseiten-Vorschau mit Beispielinhalt (Schwarzschild-Herleitung), Variante umschaltbar. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun VorlagenVorschau(v: Vorlage, onSchliessen: () -> Unit, onWahl: (Variante) -> Unit) {
    val ctx = LocalContext.current
    var variante by remember { mutableStateOf(v.varianten.first()) }
    val pdf = rememberLadung(variante.id) {
        val (daten, _) = Dienste.api.bytes("/api/vorlagen/${v.id}/${variante.id}/beispiel.pdf")
        teilenDatei(ctx, "vorschau_${v.id}_${variante.id}.pdf").apply { writeBytes(daten) }
    }
    AlertDialog(
        onDismissRequest = onSchliessen,
        title = { Text(v.name) },
        text = {
            Column(Modifier.height(520.dp)) {
                if (v.varianten.size > 1) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        v.varianten.forEach { x ->
                            FilterChip(selected = x.id == variante.id, onClick = { variante = x }, label = { Text(x.name.ifBlank { x.id }, maxLines = 1) })
                        }
                    }
                }
                Text(variante.beschreibung.ifBlank { v.beschreibung }, style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(6.dp))
                val f: File? = pdf.daten
                when {
                    pdf.fehler != null -> FehlerKarte(pdf.fehler!!) { pdf.neuLaden() }
                    f == null || pdf.laedt -> Laden("Beispielseite wird gesetzt …", Modifier.fillMaxWidth().weight(1f))
                    else -> PdfAnsicht(f, Modifier.fillMaxWidth().weight(1f))
                }
            }
        },
        confirmButton = { Button(onClick = { onWahl(variante) }) { Text("Diese Vorlage wählen") } },
        dismissButton = { TextButton(onClick = onSchliessen) { Text("Zurück") } },
    )
}

// =================================================================== Assistent

private val SCHULFELDER = listOf("schule", "fach", "kurs", "lehrkraft", "schuljahr", "ort")
private val ORCID = Regex("""^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$""")

fun woerterZaehlen(s: String): Int = s.trim().split(Regex("\\s+")).count { it.isNotBlank() }

/**
 * Fragt genau die Felder ab, die die Vorlage braucht (Pflicht zuerst, Grenzen aus dem Manifest).
 * Neues Projekt: ``projekt == null``; sonst werden die Angaben des Projekts bearbeitet.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Assistent(vorlageId: String, varianteId: String?, projekt: Projekt?, onFertig: (String) -> Unit, onZurueck: () -> Unit) {
    val scope = rememberCoroutineScope()
    val daten = rememberLadung { VorlagenSpeicher.holen() }
    val werte = remember { mutableStateMapOf<String, JsonElement>() }
    val optionen = remember { mutableStateMapOf<String, JsonElement>() }
    var grenzen by remember { mutableStateOf(JsonObject(emptyMap())) }
    var geladen by remember { mutableStateOf(false) }
    var schritt by remember { mutableIntStateOf(0) }
    var fehler by remember { mutableStateOf<String?>(null) }
    var speichert by remember { mutableStateOf(false) }
    val d = daten.daten
    val v = d?.vorlagen?.firstOrNull { it.id == vorlageId }
    val variante = v?.varianten?.firstOrNull { it.id == varianteId } ?: v?.varianten?.firstOrNull()

    LaunchedEffect(v, variante) {
        if (v == null || variante == null || geladen) return@LaunchedEffect
        if (projekt != null) {
            projekt.metadaten.forEach { (k, x) -> werte[k] = x }
            projekt.layout.optionen.forEach { (k, x) -> optionen[k] = x }
        } else {
            runCatching { Dienste.api.get<JsonObject>("/api/profil") }.getOrNull()?.forEach { (k, x) -> werte[k] = x }
        }
        variante.optionen.forEach { (k, x) -> if (k !in optionen) optionen[k] = x }
        grenzen = variante.grenzen
        geladen = true
    }

    fun aufloesen() {
        val vv = v ?: return
        scope.launch {
            runCatching {
                Dienste.api.post<Aufgeloest>("/api/vorlagen/${vv.id}/aufloesen", JsonObject(mapOf(
                    "variante" to JsonPrimitive(variante?.id), "optionen" to JsonObject(optionen.toMap()))))
            }.onSuccess { grenzen = it.grenzen; it.optionen.forEach { (k, x) -> optionen[k] = x } }.onFailure { fehler = it.meldung() }
        }
    }

    Scaffold(topBar = {
        TopAppBar(title = { Text(if (projekt == null) "Neues Projekt" else "Angaben bearbeiten") }, navigationIcon = {
            IconButton(onClick = { if (schritt > 0) schritt-- else onZurueck() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        })
    }, bottomBar = {
        if (d != null && v != null && variante != null && geladen) Row(
            Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface).navigationBarsPadding().padding(12.dp),
            horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            if (schritt > 0) OutlinedButton(onClick = { schritt-- }) { Text("Zurück") } else Spacer(Modifier.width(1.dp))
            Button(enabled = !speichert, onClick = {
                            if (schritt < 2) { schritt++; return@Button }
                            speichert = true
                            fehler = null
                            scope.launch {
                                try {
                                    if (optionen["sprache"] != null) werte["sprache"] = optionen["sprache"]!!
                                    val meta = JsonObject(werte.toMap())
                                    val profil = JsonObject(werte.filterKeys { it in listOf("autoren", "affiliationen") + SCHULFELDER })
                                    runCatching { Dienste.api.put<JsonObject>("/api/profil", profil) }
                                    val layout = JsonObject(mapOf("vorlage" to JsonPrimitive(v.id), "variante" to JsonPrimitive(variante.id),
                                        "optionen" to JsonObject(optionen.toMap())))
                                    val pid = if (projekt == null) {
                                        Dienste.api.post<Projekt>("/api/projekte", JsonObject(mapOf("layout" to layout, "metadaten" to meta))).id
                                    } else {
                                        Dienste.api.put<Projekt>("/api/projekte/${projekt.id}/layout", layout)
                                        Dienste.api.put<Projekt>("/api/projekte/${projekt.id}/metadaten", JsonObject(mapOf("metadaten" to meta))).id
                                    }
                                    onFertig(pid)
                                } catch (e: Exception) {
                                    fehler = e.meldung()
                                } finally {
                                    speichert = false
                                }
                            }
                        }) { Text(if (schritt < 2) "Weiter" else if (projekt == null) "Projekt anlegen" else "Speichern") }
        }
    }) { pad ->
        if (d == null || v == null || variante == null || !geladen) {
            if (daten.fehler != null) FehlerKarte(daten.fehler!!, Modifier.padding(pad)) { daten.neuLaden() }
            else Laden(modifier = Modifier.fillMaxSize().padding(pad))
            return@Scaffold
        }
        val pflicht = v.felder.pflicht
        val optional = v.felder.optional
        val sprache = optionen["sprache"]?.anzeige() ?: werte["sprache"]?.anzeige() ?: "de"
        LazyColumn(Modifier.padding(pad).fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                Text("${v.name} · ${variante.name.ifBlank { variante.id }}", style = MaterialTheme.typography.titleMedium, color = Blau)
                Text(listOf("Vorlage", "Angaben", "Fertig")[schritt] + "  (${schritt + 1}/3)", style = MaterialTheme.typography.labelLarge)
            }
            when (schritt) {
                0 -> {
                    v.hinweise.forEach { h -> item { HinweisKarte("Hinweis", h) } }
                    v.optionen.forEach { (name, info) ->
                        item {
                            Auswahl(info.name.ifBlank { name }, info.werte, optionen[name] ?: info.standard, info.namen) { neu ->
                                optionen[name] = neu
                                aufloesen()
                            }
                        }
                    }
                    item { GrenzenText(grenzen) }
                }
                1 -> {
                    item { Text("Pflichtangaben", fontWeight = FontWeight.Bold) }
                    pflicht.forEach { f -> item { Feld(f, d.felder[f], werte, grenzen, d, v, sprache, pflicht = true) } }
                    if (optional.isNotEmpty()) {
                        item { Text("Weitere Angaben (freiwillig)", fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 8.dp)) }
                        optional.forEach { f -> item { Feld(f, d.felder[f], werte, grenzen, d, v, sprache, pflicht = false) } }
                    }
                }
                else -> {
                    val fehlend = pflicht.filter { leer(werte[it]) }
                    item {
                        if (fehlend.isEmpty()) HinweisKarte("Alles da", "Du kannst die Angaben später jederzeit ändern.")
                        else HinweisKarte("Noch offen: " + fehlend.joinToString { d.felder[it]?.name ?: it },
                            "Du kannst das Projekt trotzdem anlegen und die Angaben später ergänzen.", Color(0xFFFFF4D6))
                    }
                    item {
                        Text("Deine Angaben (Name, Institution, Schule …) werden als Profil gespeichert und beim nächsten Projekt vorgeschlagen.",
                            style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            fehler?.let { item { FehlerKarte(it) } }
        }
    }
}

private fun leer(x: JsonElement?): Boolean = when (x) {
    null -> true
    is JsonPrimitive -> x.contentOrNull.isNullOrBlank()
    is JsonArray -> x.isEmpty()
    else -> false
}

@Composable
private fun GrenzenText(g: JsonObject) {
    val teile = buildList {
        g["aps_woerter"]?.jsonPrimitive?.intOrNull?.let { add("höchstens $it Wörter (APS-Längenregel)") }
        g["abstract_woerter"]?.jsonPrimitive?.intOrNull?.let { add("Abstract bis $it Wörter") }
        g["abstract_zeichen"]?.jsonPrimitive?.intOrNull?.let { add("Abstract bis $it Zeichen") }
    }
    if (teile.isNotEmpty()) {
        val richt = g["richtwert"]?.jsonPrimitive?.booleanOrNull == true
        HinweisKarte(if (richt) "Richtwerte dieser Zeitschrift" else "Grenzen dieser Zeitschrift", teile.joinToString(" · "))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Auswahl(titel: String, werte: List<JsonElement>, aktuell: JsonElement?, namen: Map<String, String>, onWahl: (JsonElement) -> Unit) {
    var offen by remember { mutableStateOf(false) }
    fun name(x: JsonElement?) = x?.let { namen[it.anzeige()] ?: when (it.anzeige()) { "true" -> "ja"; "false" -> "nein"; else -> it.anzeige() } } ?: ""
    ExposedDropdownMenuBox(expanded = offen, onExpandedChange = { offen = it }) {
        OutlinedTextField(name(aktuell), {}, readOnly = true, label = { Text(titel) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(offen) },
            modifier = Modifier.fillMaxWidth().menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable))
        ExposedDropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
            werte.forEach { w -> DropdownMenuItem(text = { Text(name(w)) }, onClick = { offen = false; onWahl(w) }) }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Feld(
    name: String, info: FeldInfo?, werte: MutableMap<String, JsonElement>, grenzen: JsonObject, d: VorlagenAntwort,
    v: Vorlage, sprache: String, pflicht: Boolean,
) {
    val titel = (info?.name ?: name) + if (pflicht) " *" else ""
    val art = info?.art ?: "text"
    Column {
        when (art) {
            "autoren" -> AutorenFeld(titel, werte, d, v)
            "liste" -> ListenFeld(titel, info?.hilfe, werte, name)
            else -> {
                val text = werte[name]?.anzeige() ?: ""
                OutlinedTextField(text, { werte[name] = JsonPrimitive(it) }, label = { Text(titel) },
                    modifier = Modifier.fillMaxWidth(), singleLine = art != "mehrzeilig", minLines = if (art == "mehrzeilig") 4 else 1)
                if (art == "datum") TextButton(onClick = {
                    werte[name] = JsonPrimitive(SimpleDateFormat("dd.MM.yyyy", Locale.GERMANY).format(Date()))
                }) { Text("Heute") }
                if (info?.zaehler == true) {
                    val w = woerterZaehlen(text)
                    val maxW = grenzen["abstract_woerter"]?.jsonPrimitive?.intOrNull
                    val maxZ = grenzen["abstract_zeichen"]?.jsonPrimitive?.intOrNull
                    val zuLang = (maxW != null && w > maxW) || (maxZ != null && text.length > maxZ)
                    Text(buildString {
                        append("$w Wörter")
                        if (maxW != null) append(" von höchstens $maxW")
                        append(" · ${text.length} Zeichen")
                        if (maxZ != null) append(" von höchstens $maxZ")
                    }, color = if (zuLang) Rot else Color.Gray, style = MaterialTheme.typography.bodySmall)
                }
                val vorschlag = if (sprache == "en") info?.vorschlagEn else info?.vorschlagDe
                if (vorschlag != null && text.isBlank()) TextButton(onClick = { werte[name] = JsonPrimitive(vorschlag) }) {
                    Text("Vorschlag einfügen (bitte prüfen und anpassen)")
                }
                info?.hilfe?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = Color.Gray) }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ListenFeld(titel: String, hilfe: String?, werte: MutableMap<String, JsonElement>, name: String) {
    val liste = (werte[name] as? JsonArray)?.map { it.anzeige() } ?: emptyList()
    var neu by remember { mutableStateOf("") }
    Text(titel, fontWeight = FontWeight.SemiBold)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        liste.forEachIndexed { i, s ->
            InputChip(selected = false, onClick = {}, label = { Text(s) }, trailingIcon = {
                Icon(Icons.Default.Delete, "Entfernen", Modifier.size(18.dp).clickable {
                    werte[name] = JsonArray(liste.filterIndexed { j, _ -> j != i }.map { JsonPrimitive(it) })
                })
            })
        }
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(neu, { neu = it }, Modifier.weight(1f), singleLine = true, placeholder = { Text("hinzufügen") })
        IconButton(onClick = {
            if (neu.isNotBlank()) { werte[name] = JsonArray((liste + neu.trim()).map { JsonPrimitive(it) }); neu = "" }
        }) { Icon(Icons.Default.Add, "Hinzufügen") }
    }
    if (name == "affiliationen" && liste.isEmpty()) TextButton(onClick = {
        werte[name] = JsonArray(listOf(JsonPrimitive("Independent researcher")))
    }) { Text("„Independent researcher“ eintragen") }
    hilfe?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = Color.Gray) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AutorenFeld(titel: String, werte: MutableMap<String, JsonElement>, d: VorlagenAntwort, v: Vorlage) {
    val autoren = (werte["autoren"] as? JsonArray)?.map { it.jsonObject } ?: emptyList()
    val affs = (werte["affiliationen"] as? JsonArray)?.map { it.anzeige() } ?: emptyList()
    fun setzen(neu: List<JsonObject>) { werte["autoren"] = JsonArray(neu) }
    Text(titel, fontWeight = FontWeight.SemiBold)
    autoren.forEachIndexed { i, a ->
        Card(Modifier.fillMaxWidth().padding(vertical = 4.dp), border = BorderStroke(1.dp, Color(0xFFDDE3EA)),
            colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.padding(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${i + 1}.", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    IconButton(onClick = { if (i > 0) setzen(autoren.toMutableList().apply { add(i - 1, removeAt(i)) }) }) {
                        Icon(Icons.Default.KeyboardArrowUp, "nach oben")
                    }
                    IconButton(onClick = { if (i < autoren.lastIndex) setzen(autoren.toMutableList().apply { add(i + 1, removeAt(i)) }) }) {
                        Icon(Icons.Default.KeyboardArrowDown, "nach unten")
                    }
                    IconButton(onClick = { setzen(autoren.filterIndexed { j, _ -> j != i }) }) { Icon(Icons.Default.Delete, "Entfernen") }
                }
                fun aendern(k: String, x: JsonElement) = setzen(autoren.toMutableList().apply { set(i, JsonObject(a + (k to x))) })
                v.autorfelder.forEach { f ->
                    val info = d.autorfelder[f]
                    when (info?.art ?: "text") {
                        "schalter" -> Row(verticalAlignment = Alignment.CenterVertically) {
                            Switch(a[f]?.jsonPrimitive?.booleanOrNull == true, { aendern(f, JsonPrimitive(it)) })
                            Spacer(Modifier.width(8.dp))
                            Text(info?.name ?: f)
                        }
                        "auswahl" -> if (affs.isNotEmpty()) {
                            val gewaehlt = (a[f] as? JsonArray)?.mapNotNull { it.jsonPrimitive.intOrNull }?.toSet() ?: emptySet()
                            Text(info?.name ?: f, style = MaterialTheme.typography.bodySmall)
                            affs.forEachIndexed { k, s ->
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Checkbox(k in gewaehlt, { an ->
                                        val neu = if (an) gewaehlt + k else gewaehlt - k
                                        aendern(f, JsonArray(neu.sorted().map { JsonPrimitive(it) }))
                                    })
                                    Text(s, maxLines = 2)
                                }
                            }
                        }
                        else -> {
                            val t = a[f]?.anzeige() ?: ""
                            OutlinedTextField(t, { aendern(f, JsonPrimitive(it)) }, label = { Text(info?.name ?: f) },
                                singleLine = true, modifier = Modifier.fillMaxWidth(),
                                isError = f == "orcid" && t.isNotBlank() && !ORCID.matches(t.trim()))
                        }
                    }
                }
            }
        }
    }
    OutlinedButton(onClick = { setzen(autoren + JsonObject(mapOf("name" to JsonPrimitive(""), "affiliationen" to
        JsonArray(if (affs.size == 1) listOf(JsonPrimitive(0)) else emptyList())))) }) {
        Icon(Icons.Default.Add, null)
        Text("Person hinzufügen")
    }
}

