package de.notiz2paper.app

import android.graphics.Bitmap
import androidx.compose.material3.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import android.graphics.Canvas
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import de.notiz2paper.app.daten.Api
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.daten.QrInhalt
import de.notiz2paper.app.daten.qrLesen
import de.notiz2paper.app.daten.sha256Hex
import de.notiz2paper.app.ui.Notiz2PaperThema
import de.notiz2paper.app.ui.projekte.Assistent
import de.notiz2paper.app.ui.projekte.Editor
import de.notiz2paper.app.ui.projekte.Einstellungen
import de.notiz2paper.app.ui.projekte.Galerie
import de.notiz2paper.app.ui.projekte.ProjektListe
import de.notiz2paper.app.ui.projekte.ProjektSeite
import de.notiz2paper.app.ui.projekte.Pruefung
import de.notiz2paper.app.ui.projekte.Versionen
import de.notiz2paper.app.ui.projekte.woerterZaehlen
import de.notiz2paper.app.ui.start.FotoSchule
import de.notiz2paper.app.ui.start.Kalibrierung
import de.notiz2paper.app.ui.start.Willkommen
import kotlinx.coroutines.runBlocking
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.BeforeClass
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.net.Socket
import java.nio.file.Files

/**
 * Die App auf der JVM (Robolectric) gegen den echten Python-Server (TLS, Kopplung, Vorlagen, LaTeX);
 * nur die Erkennung kommt aus einem festen Ersatz-Backend. Nebenbei entstehen Bildschirmfotos
 * (Redmi-13C-Format) unter app/build/bildschirme/.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h800dp-xhdpi")
class AppTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()
    private val ziel = File("build/bildschirme").apply { mkdirs() }

    /** Wartet, ohne die App anzuhalten (Robolectric: die Haupt-Schleife läuft dabei weiter). */
    private fun pause(ms: Long) {
        val ende = System.currentTimeMillis() + ms
        compose.waitUntil(ms + 5_000) { System.currentTimeMillis() >= ende }
    }

    private fun foto(name: String, warten: Long = 0) {
        if (warten > 0) pause(warten)
        compose.waitForIdle()
        compose.runOnUiThread {
            val v = compose.activity.window.decorView
            val bmp = Bitmap.createBitmap(v.width, v.height, Bitmap.Config.ARGB_8888)
            v.draw(Canvas(bmp))
            File(ziel, "$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun warte(text: String, ms: Long = 60_000) {
        try {
            compose.waitUntil(ms) { compose.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty() }
        } catch (e: ComposeTimeoutException) {
            foto("FEHLER_wartet_auf_" + text.filter { it.isLetterOrDigit() }.take(20))
            throw AssertionError("Text „$text“ erscheint nicht", e)
        }
    }

    private fun keinFehler() {
        assertTrue("Fehlerkarte sichtbar", compose.onAllNodesWithText("Nochmal versuchen").fetchSemanticsNodes().isEmpty())
    }

    companion object {
        private var server: Process? = null
        private lateinit var qr: QrInhalt
        private lateinit var testfoto: File

        @BeforeClass @JvmStatic
        fun serverStarten() {
            val home = Files.createTempDirectory("n2p-app").toFile()
            testfoto = File(home, "testfoto.jpg")
            val port = 18600 + (System.nanoTime() % 300).toInt()
            val p = ProcessBuilder("python3", "-m", "notiz2paper.api.testserver", "--port", "$port", "--home", home.path,
                "--foto", testfoto.path).directory(File(System.getProperty("n2p.server") ?: "../../server"))
                .redirectErrorStream(true).start()
            server = p
            val leser = p.inputStream.bufferedReader()
            qr = qrLesen(leser.readLine() ?: error("Server startet nicht")) ?: error("Kein QR-Inhalt")
            Thread { leser.forEachLine { println("[server] $it") } }.apply { isDaemon = true }.start()
            repeat(100) {
                try { Socket("127.0.0.1", port).close(); return } catch (_: Exception) { Thread.sleep(200) }
            }
            error("Server nicht erreichbar")
        }

        @AfterClass @JvmStatic
        fun serverStoppen() { server?.destroy() }
    }

    // ------------------------------------------------------------------ reine Logik

    @Test
    fun qrUndHilfsfunktionen() {
        val fp = "a".repeat(64)
        val ok = qrLesen("""{"n2p":1,"name":"PC","port":8443,"hosts":["192.168.1.2","100.64.1.2"],"fp":"$fp","code":"ABCD-EFGH"}""")
        assertNotNull(ok)
        assertEquals(listOf("192.168.1.2", "100.64.1.2"), ok!!.hosts)
        assertNull(qrLesen("""{"n2p":1,"name":"PC","port":8443,"hosts":[],"fp":"$fp","code":"X"}"""))
        assertNull(qrLesen("https://example.org"))
        assertEquals("2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824", sha256Hex("hello".toByteArray()))
        assertEquals(5, woerterZaehlen("  Die Smarr-Formel gilt für Kerr \n"))
    }

    // ------------------------------------------------------------------ erster Start (ohne Server)

    @Test
    fun ersterStart() {
        var seite by mutableStateOf(0)
        compose.setContent { Notiz2PaperThema { Surface { if (seite == 0) Willkommen {} else FotoSchule({}) } } }
        warte("Los geht")
        foto("01_willkommen")
        seite = 1
        for (i in 1..6) {
            warte("Foto-Schule  $i/6")
            foto("02_fotoschule_$i")
            compose.onNodeWithText(if (i < 6) "Weiter" else "Verstanden").performClick()
        }
    }

    // ------------------------------------------------------------------ mit Server

    @Test
    fun ablaufMitServer() {
        val k = runBlocking { Api.koppeln(Dienste.einstellungen, qr) }
        assertEquals("Test-PC", k.name)
        assertEquals(qr.fp, k.fp)
        // OkHttp einmal außerhalb der Oberfläche starten (unter Robolectric sonst sehr langsam beim ersten Aufruf)
        assertEquals(15, runBlocking { Dienste.api.vorlagen() }.vorlagen.size)

        var bild by mutableStateOf("galerie")
        var pid by mutableStateOf("")
        compose.setContent {
            Notiz2PaperThema {
                Surface {
                    when (bild) {
                        "galerie" -> Galerie(onWahl = { _, _ -> }, onZurueck = {})
                        "assistent" -> Assistent("aps", "prd-reprint", null, onFertig = { pid = it }, onZurueck = {})
                        "liste" -> ProjektListe({}, {}, {})
                        "projekt" -> ProjektSeite(pid, {}, {}, {}, {}, {}, {}, {})
                        "pruefung" -> Pruefung(pid, {}, {})
                        "editor" -> Editor(pid, null, {}, {})
                        "editorfoto" -> Editor(pid, "f1", {}, {})
                        "versionen" -> Versionen(pid) {}
                        "kalibrierung" -> Kalibrierung({}, {})
                        "einstellungen" -> Einstellungen({}, {}, {}, {}, {})
                    }
                }
            }
        }
        // Galerie mit Vorschaubildern
        warte("Fachzeitschriften")
        foto("03_galerie", 2500)
        keinFehler()

        // Assistent: Felder und Grenzen aus dem Manifest, Projekt wird angelegt
        bild = "assistent"
        warte("Physical Review D")
        foto("04_assistent_vorlage")
        compose.onNodeWithText("Weiter").performClick()
        warte("Pflichtangaben")
        compose.onNodeWithText("Titel *").performTextInput("Smarr-Formel für Kerr")
        compose.onNodeWithText("Abstract *").performTextInput("Wir leiten die Smarr-Formel für Kerr-Schwarze-Löcher her.")
        foto("05_assistent_angaben")
        compose.onNodeWithText("Weiter").performClick()
        warte("Projekt anlegen")
        compose.onNodeWithText("Projekt anlegen").performClick()
        compose.waitUntil(30_000) { pid.isNotEmpty() }
        val p0 = runBlocking { Dienste.api.projekt(pid) }
        assertEquals("aps", p0.layout.vorlage)
        assertEquals("Smarr-Formel für Kerr", p0.titel)

        // Foto hochladen (die Kamera gibt es auf der JVM nicht) und in der App erkennen lassen
        val rechnung = p0.abschnitte.first { it.art == "rechnung" }.id
        val r = runBlocking { Dienste.api.fotoHochladen(pid, testfoto.readBytes(), rechnung) }
        assertEquals("foto", r.eintrag?.typ)
        bild = "projekt"
        warte("1 Foto erkennen")
        foto("06_projekt_neu")
        compose.onNodeWithText("1 Foto erkennen").performClick()
        compose.waitUntil(120_000) {
            runBlocking { Dienste.api.projekt(pid) }.abschnitte.flatMap { it.eintraege }.any { it.status == "erkannt" }
        }
        compose.waitUntil(60_000) { compose.onAllNodesWithText("noch nicht erkannt").fetchSemanticsNodes().isEmpty() }
        foto("07_projekt_erkannt", 1500)

        // Prüfansicht: unsichere Zeilen zuerst
        bild = "pruefung"
        warte("Stimmt so")
        foto("08_pruefung", 3000)
        keinFehler()
        val vorher = compose.onAllNodesWithText("Stimmt so").fetchSemanticsNodes().size
        compose.onAllNodesWithText("Stimmt so").onFirst().performClick()
        compose.waitUntil(20_000) { compose.onAllNodesWithText("Stimmt so").fetchSemanticsNodes().size < vorher }

        // Editor: Setzen über den Server (PDF), Code- und Foto-Ansicht
        bild = "editor"
        warte("Seite", 120_000)
        foto("09_editor_pdf", 1500)
        compose.onNodeWithText("LaTeX-Code").performClick()
        warte("Formel")
        foto("10_editor_code")
        bild = "editorfoto"
        warte("Rahmen = erkannte Blöcke")
        foto("11_editor_foto", 3000)

        bild = "versionen"
        warte("Erkennung")
        foto("12_versionen")

        bild = "kalibrierung"
        warte("Ohne Drucker")
        foto("13_kalibrierung_wahl")
        compose.onNodeWithText("Ohne Drucker").performClick()
        warte("Blatt 1: Zeilen")
        foto("14_kalibrierung_ohne_drucker", 4000)

        bild = "einstellungen"
        warte("Claude Code")
        foto("15_einstellungen")

        bild = "liste"
        warte("Smarr-Formel für Kerr")
        foto("16_projektliste")
        keinFehler()

        val p = runBlocking { Dienste.api.get<Projekt>("/api/projekte/$pid") }
        assertTrue(p.alleBloecke().size >= 3)
        assertTrue(p.alleBloecke().any { it.quelle?.geprueft == true })
    }
}
