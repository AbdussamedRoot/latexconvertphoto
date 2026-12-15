package de.notiz2paper.app.ui.start

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.Dienste
import de.notiz2paper.app.daten.Api
import de.notiz2paper.app.daten.QrInhalt
import de.notiz2paper.app.daten.qrLesen
import de.notiz2paper.app.ui.Blau
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.HinweisKarte
import de.notiz2paper.app.ui.kamera.MitKameraErlaubnis
import de.notiz2paper.app.ui.kamera.QrScanner
import de.notiz2paper.app.ui.meldung
import kotlinx.coroutines.launch

@Composable
fun Willkommen(onWeiter: () -> Unit) {
    Column(Modifier.fillMaxSize().systemBarsPadding().padding(24.dp).verticalScroll(rememberScrollState())) {
        Text("Notiz2Paper", style = MaterialTheme.typography.displaySmall, color = Blau, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("Aus Fotos deiner handschriftlichen Notizen wird sauberes LaTeX in der Vorlage deiner Wahl.",
            style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(20.dp))
        Text("Beim ersten Start (etwa 15 Minuten):", fontWeight = FontWeight.SemiBold)
        listOf(
            "1. Foto-Schule: wie Fotos gut lesbar werden",
            "2. Mit deinem PC verbinden (QR-Code)",
            "3. Schriftprobe: bestimmte Zeichen schreiben und fotografieren",
            "4. Probefoto einer echten Notizseite",
        ).forEach { Text(it, Modifier.padding(start = 8.dp, top = 4.dp)) }
        Spacer(Modifier.height(20.dp))
        HinweisKarte("Versprochen", "• Es wird nichts erfunden und nichts „verbessert“ – nur übernommen, was auf deinen Fotos steht.\n" +
            "• Unleserliches wird nie geraten, sondern als \\todo{unleserlich} markiert und dir gezeigt.\n" +
            "• Deine Herleitung bleibt deine Herleitung.\n" +
            "• Fotos verlassen deine Geräte nur für die Erkennung über Claude.")
        Spacer(Modifier.height(24.dp))
        Button(onClick = onWeiter, Modifier.fillMaxWidth()) { Text("Los geht’s") }
    }
}

/** Kopplung mit dem PC: QR-Code scannen (oder Adresse und Code abtippen). */
@Composable
fun Koppeln(onFertig: () -> Unit, onUeberspringen: (() -> Unit)? = null) {
    val scope = rememberCoroutineScope()
    var laeuft by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    var manuell by remember { mutableStateOf(false) }

    fun mitQr(qr: QrInhalt) {
        if (laeuft) return
        laeuft = true
        fehler = null
        scope.launch {
            try {
                Api.koppeln(Dienste.einstellungen, qr)
                onFertig()
            } catch (e: Exception) {
                fehler = e.meldung()
            } finally {
                laeuft = false
            }
        }
    }

    Column(Modifier.fillMaxSize().systemBarsPadding().padding(20.dp)) {
        Text("Mit dem PC verbinden", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("Am PC im Ordner „server“ den Befehl  n2p server  starten. Dort erscheint ein QR-Code – halte die Kamera darauf.",
            style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(12.dp))
        MitKameraErlaubnis {
            QrScanner(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(16.dp))) { text ->
                val qr = qrLesen(text)
                if (qr == null) fehler = "Das ist kein Notiz2Paper-QR-Code." else mitQr(qr)
            }
        }
        Spacer(Modifier.height(12.dp))
        if (laeuft) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.padding(end = 12.dp))
                Text("Verbinde sicher mit dem PC …")
            }
        }
        fehler?.let { FehlerKarte(it) }
        Spacer(Modifier.weight(1f))
        Text("Das Handy muss im selben WLAN sein wie der PC – oder unterwegs per Tailscale verbunden (siehe README).",
            style = MaterialTheme.typography.bodySmall)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(onClick = { manuell = true }) { Text("Code abtippen") }
            if (onUeberspringen != null) TextButton(onClick = onUeberspringen) { Text("Später") }
        }
    }
    if (manuell) ManuellKoppeln(onAbbrechen = { manuell = false }) { manuell = false; mitQr(it) }
}

/** Ohne Kamera: Adresse, Port und Code eingeben; den Zertifikat-Fingerabdruck vergleicht der Mensch. */
@Composable
private fun ManuellKoppeln(onAbbrechen: () -> Unit, onOk: (QrInhalt) -> Unit) {
    val scope = rememberCoroutineScope()
    var host by remember { mutableStateOf("") }
    var port by remember { mutableStateOf("8443") }
    var code by remember { mutableStateOf("") }
    var pruefen by remember { mutableStateOf<Pair<String, String>?>(null) }   // (PC-Name, Fingerabdruck)
    var fehler by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = onAbbrechen,
        title = { Text(if (pruefen == null) "Code abtippen" else "Fingerabdruck vergleichen") },
        text = {
            Column {
                val p = pruefen
                if (p == null) {
                    OutlinedTextField(host, { host = it.trim() }, label = { Text("Adresse des PCs (z. B. 192.168.178.20)") }, singleLine = true)
                    OutlinedTextField(port, { port = it.filter(Char::isDigit) }, label = { Text("Port") }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                    OutlinedTextField(code, { code = it.uppercase() }, label = { Text("Kopplungs-Code (z. B. K7QM-3XPA)") }, singleLine = true)
                } else {
                    Text("Der PC „${p.first}“ meldet diesen Fingerabdruck:")
                    Spacer(Modifier.height(8.dp))
                    Text("${p.second.take(16)}…${p.second.takeLast(8)}", fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(8.dp))
                    Text("Stimmt er mit der Zeile „Zertifikat-Fingerabdruck“ am PC überein? Nur dann verbinden.")
                }
                fehler?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val p = pruefen
                if (p == null) {
                    scope.launch {
                        try {
                            val (hallo, fp) = Api.fingerabdruckHolen(host, port.toIntOrNull() ?: 8443)
                            pruefen = hallo.name to fp
                            fehler = null
                        } catch (e: Exception) {
                            fehler = e.meldung()
                        }
                    }
                } else {
                    onOk(QrInhalt(1, p.first, port.toIntOrNull() ?: 8443, listOf(host), p.second, code))
                }
            }) { Text(if (pruefen == null) "Weiter" else "Stimmt – verbinden") }
        },
        dismissButton = { TextButton(onClick = onAbbrechen) { Text("Abbrechen") } },
    )
}
