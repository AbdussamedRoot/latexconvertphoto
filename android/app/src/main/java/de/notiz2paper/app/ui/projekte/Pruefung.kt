package de.notiz2paper.app.ui.projekte

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Block
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.PruefEintrag
import de.notiz2paper.app.daten.kodiere
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.ServerBild
import de.notiz2paper.app.ui.ampelFarbe
import de.notiz2paper.app.ui.ampelText
import de.notiz2paper.app.ui.meldung
import de.notiz2paper.app.ui.rememberLadung
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive

/** Prüfansicht: unsichere Zeilen zuerst, Foto-Ausschnitt und gesetzte Formel untereinander. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Pruefung(pid: String, onZurueck: () -> Unit, onImEditor: () -> Unit) {
    val scope = rememberCoroutineScope()
    val snack = remember { SnackbarHostState() }
    val liste = rememberLadung { Dienste.api.get<List<PruefEintrag>>("/api/projekte/$pid/pruefung") }
    var projekt by remember { mutableStateOf<Projekt?>(null) }
    var bearbeiten by remember { mutableStateOf<Block?>(null) }
    var erledigt by remember { mutableStateOf(setOf<String>()) }

    fun speichern(b: Block, felder: Map<String, JsonElement>) {
        scope.launch {
            runCatching { Dienste.api.blockAendern(pid, b.id, felder) }
                .onSuccess { erledigt = erledigt + b.id }
                .onFailure { snack.showSnackbar(it.meldung()) }
        }
    }

    Scaffold(snackbarHost = { SnackbarHost(snack) }, topBar = {
        TopAppBar(title = { Text("Prüfen") }, navigationIcon = {
            IconButton(onClick = onZurueck) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") }
        }, actions = { TextButton(onClick = onImEditor) { Text("Editor") } })
    }) { pad ->
        val l = liste.daten?.filter { it.block.id !in erledigt }
        when {
            liste.fehler != null -> FehlerKarte(liste.fehler!!, Modifier.padding(pad)) { liste.neuLaden() }
            l == null -> Laden(modifier = Modifier.padding(pad).fillMaxSize())
            l.isEmpty() -> Column(Modifier.padding(pad).padding(20.dp)) {
                HinweisKarte("Alles geprüft", "Es gibt keine unsicheren Stellen mehr. Im Editor siehst du das Ergebnis als PDF.")
                Spacer(Modifier.height(12.dp))
                Button(onClick = onImEditor) { Text("Zum Editor") }
            }
            else -> LazyColumn(Modifier.padding(pad).fillMaxSize(), contentPadding = PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                item {
                    Text("${l.size} Stelle${if (l.size == 1) "" else "n"} zum Prüfen – oben dein Foto, darunter, wie es gesetzt wird. " +
                        "Stimmt etwas nicht, korrigiere es. Geraten wird nie.", style = MaterialTheme.typography.bodyMedium)
                }
                items(l, key = { it.block.id }) { e ->
                    PruefKarte(pid, e,
                        onStimmt = { speichern(e.block, mapOf("geprueft" to JsonPrimitive(true))) },
                        onLesart = { alt ->
                            val felder: Map<String, JsonElement> = if (e.block.art == "herleitung" && e.zeilen.size > 1) {
                                mapOf("zeilen" to JsonArray(e.block.zeilen.mapIndexed { i, z ->
                                    JsonPrimitive(if (e.zeilen.getOrNull(i)?.alternativen?.contains(alt) == true) alt else z)
                                }))
                            } else mapOf("inhalt" to JsonPrimitive(alt))
                            speichern(e.block, felder)
                        },
                        onAendern = {
                            scope.launch { if (projekt == null) projekt = runCatching { Dienste.api.projekt(pid) }.getOrNull() }
                            bearbeiten = e.block
                        },
                        onUnleserlich = { speichern(e.block, mapOf("art" to JsonPrimitive("todo"), "inhalt" to JsonPrimitive("unleserlich"))) })
                }
            }
        }
    }
    bearbeiten?.let { b ->
        BlockDialog(projekt, b, onAbbrechen = { bearbeiten = null }) { felder ->
            bearbeiten = null
            speichern(b, felder + ("geprueft" to JsonPrimitive(true)))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PruefKarte(pid: String, e: PruefEintrag, onStimmt: () -> Unit, onLesart: (String) -> Unit, onAendern: () -> Unit,
                       onUnleserlich: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Row {
            Box(Modifier.width(6.dp).height(40.dp).background(ampelFarbe(e.ampel), RoundedCornerShape(topStart = 12.dp)))
            Column(Modifier.padding(12.dp)) {
                Text(ampelText(e.ampel).replaceFirstChar { it.uppercase() } + " · Foto ${e.foto.removePrefix("f")}",
                    fontWeight = FontWeight.SemiBold, color = ampelFarbe(e.ampel))
                Spacer(Modifier.height(6.dp))
                Text("Foto", style = MaterialTheme.typography.labelSmall, color = Color.Gray)
                e.zeilen.forEach { z -> z.ausschnitt?.let { ServerBild("/api/projekte/$pid/$it", Modifier.fillMaxWidth().padding(vertical = 2.dp)) } }
                Text("So wird es gesetzt", style = MaterialTheme.typography.labelSmall, color = Color.Gray)
                val b = e.block
                if (b.art == "formel" || b.art == "herleitung") {
                    val src = if (b.art == "herleitung") "\\begin{aligned}" + b.zeilen.joinToString("\\\\") + "\\end{aligned}" else b.inhalt
                    ServerBild("/api/formel.png?latex=${kodiere(src)}", Modifier.fillMaxWidth().padding(vertical = 2.dp))
                } else if (b.art == "text") {
                    ServerBild("/api/formel.png?art=text&latex=${kodiere(b.inhalt)}", Modifier.fillMaxWidth().padding(vertical = 2.dp))
                }
                Text(b.bearbeitText, fontFamily = FontFamily.Monospace, fontSize = 12.sp, color = Color.DarkGray)
                e.zeilen.flatMap { it.gruende }.distinct().forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
                e.zeilen.flatMap { it.warnungen }.distinct().forEach {
                    Text("ⓘ $it (nur ein Hinweis – geändert wird nichts)", style = MaterialTheme.typography.bodySmall, color = Color(0xFF5D4037))
                }
                val alternativen = e.zeilen.flatMap { it.alternativen }.distinct().filter { it != b.inhalt }
                if (alternativen.isNotEmpty()) {
                    Text("Andere Lesarten – tippen, wenn sie dem Foto entspricht:", style = MaterialTheme.typography.labelSmall,
                        modifier = Modifier.padding(top = 6.dp))
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        alternativen.take(4).forEach { a ->
                            AssistChip(onClick = { onLesart(a) }, label = { Text(a, fontFamily = FontFamily.Monospace, fontSize = 12.sp, maxLines = 2) })
                        }
                    }
                }
                Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Button(onClick = onStimmt) { Text("Stimmt so") }
                    OutlinedButton(onClick = onAendern) { Text("Ändern") }
                    TextButton(onClick = onUnleserlich) { Text("Unleserlich") }
                }
            }
        }
    }
}
