package de.notiz2paper.app.ui

import android.content.Context
import android.net.Uri
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Auftrag
import de.notiz2paper.app.daten.Qualitaet
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/** Fragt den Auftrag regelmäßig ab, bis er fertig ist. */
suspend fun auftragVerfolgen(aid: String, onUpdate: (Auftrag) -> Unit): Auftrag {
    var fehlerInFolge = 0
    while (true) {
        try {
            val a = Dienste.api.auftrag(aid)
            onUpdate(a)
            fehlerInFolge = 0
            if (!a.laeuft) return a
        } catch (e: Exception) {
            if (++fehlerInFolge >= 8) throw e
        }
        delay(1500)
    }
}

suspend fun uriLesen(ctx: Context, uri: Uri): ByteArray = withContext(Dispatchers.IO) {
    ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: throw IllegalStateException("Bild nicht lesbar")
}

/** Warnung vor der Erkennung, wenn das Foto unscharf, dunkel, schief … ist. */
@Composable
fun QualitaetsDialog(q: Qualitaet, onNeu: () -> Unit, onTrotzdem: () -> Unit) {
    AlertDialog(
        onDismissRequest = onTrotzdem,
        title = { Text("Das Foto ist nicht ideal") },
        text = {
            Column {
                q.warnungen.forEach { Text("• $it", Modifier.padding(bottom = 4.dp)) }
                Spacer(Modifier.height(6.dp))
                Text("Bei schlechten Fotos markiert die Erkennung mehr Stellen als unsicher. Neu aufnehmen lohnt sich meistens.",
                    style = MaterialTheme.typography.bodySmall)
            }
        },
        confirmButton = { TextButton(onClick = onNeu) { Text("Neu aufnehmen") } },
        dismissButton = { TextButton(onClick = onTrotzdem) { Text("Trotzdem verwenden") } },
    )
}

@Composable
fun AuftragKarte(a: Auftrag, modifier: Modifier = Modifier) {
    Card(modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(if (a.status == "fehler") "Erkennung fehlgeschlagen" else a.schritt.ifBlank { "Erkennung läuft" },
                fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(8.dp))
            if (a.status == "fehler") {
                Text(a.fehler, color = MaterialTheme.colorScheme.error)
            } else {
                LinearProgressIndicator(progress = { a.fortschritt.toFloat().coerceIn(0.02f, 1f) }, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(6.dp))
                Text("Jede Zeile wird dreimal unabhängig gelesen und verglichen. Das dauert pro Seite einige Minuten.",
                    style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}
