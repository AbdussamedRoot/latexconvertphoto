package de.notiz2paper.app.daten

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/** Inhalt des QR-Codes, den der PC bei `n2p server` bzw. `n2p koppeln` zeigt. */
@Serializable
data class QrInhalt(val n2p: Int, val name: String, val port: Int, val hosts: List<String>, val fp: String, val code: String)

/** Gespeicherte Kopplung mit dem PC. */
@Serializable
data class Kopplung(
    val name: String,
    val port: Int,
    val hosts: List<String>,
    val fp: String,
    val token: String,
    val aktiverHost: String? = null,
)

@Serializable data class Hallo(val app: String, val api: Int = 1, val version: String = "", val name: String = "")
@Serializable data class KoppelAntwort(val token: String, val geraet: String, val name: String)

@Serializable
data class ProfilStatus(
    val symbole: Int = 0,
    val gesamt: Int = 0,
    val bestaetigt: Boolean = false,
    val korrekturen: Int = 0,
    val fehlend: List<String> = emptyList(),
)

@Serializable
data class ServerStatus(
    val version: String = "",
    val name: String = "",
    val claude: Boolean = false,
    val latex: Boolean = false,
    val synctex: Boolean = false,
    val profil: ProfilStatus = ProfilStatus(),
    val geraete: Int = 0,
    val laufend: List<Auftrag> = emptyList(),
)

// ------------------------------------------------------------------ Vorlagen

@Serializable
data class VorlagenAntwort(
    val vorlagen: List<Vorlage>,
    val felder: Map<String, FeldInfo> = emptyMap(),
    val autorfelder: Map<String, FeldInfo> = emptyMap(),
    val kategorien: Map<String, String> = emptyMap(),
)

@Serializable
data class Vorlage(
    val id: String,
    val name: String,
    val kategorie: String = "",
    @SerialName("kategorie_name") val kategorieName: String = "",
    val beschreibung: String = "",
    val optionen: Map<String, OptionInfo> = emptyMap(),
    val varianten: List<Variante> = emptyList(),
    val felder: Felder = Felder(),
    val hinweise: List<String> = emptyList(),
    val autorfelder: List<String> = listOf("name"),
    val eigene: Boolean = false,
)

@Serializable
data class OptionInfo(
    val name: String = "",
    val werte: List<JsonElement> = emptyList(),
    val standard: JsonElement? = null,
    val namen: Map<String, String> = emptyMap(),
)

@Serializable
data class Variante(
    val id: String,
    val name: String = "",
    val beschreibung: String = "",
    val optionen: JsonObject = JsonObject(emptyMap()),
    val grenzen: JsonObject = JsonObject(emptyMap()),
    val vorschau: Boolean = false,
)

@Serializable data class Felder(val pflicht: List<String> = emptyList(), val optional: List<String> = emptyList())

@Serializable
data class FeldInfo(
    val name: String,
    val art: String = "text",
    val hilfe: String? = null,
    val zaehler: Boolean = false,
    @SerialName("vorschlag_de") val vorschlagDe: String? = null,
    @SerialName("vorschlag_en") val vorschlagEn: String? = null,
)

@Serializable data class Aufgeloest(val optionen: JsonObject, val grenzen: JsonObject = JsonObject(emptyMap()))

// ------------------------------------------------------------------ Projekte

@Serializable
data class ProjektKurz(
    val id: String,
    val titel: String = "",
    val vorlage: String? = null,
    val variante: String? = null,
    val geaendert: Double? = null,
    val fotos: Int = 0,
    val version: Int = 0,
    val probe: Boolean = false,
)

@Serializable
data class Projekt(
    val id: String,
    val version: Int = 0,
    val metadaten: JsonObject = JsonObject(emptyMap()),
    val layout: LayoutInfo,
    val abschnitte: List<Abschnitt> = emptyList(),
    val literatur: String = "",
    val glossar: List<GlossarEintrag> = emptyList(),
    val fotos: Map<String, FotoInfo> = emptyMap(),
    val probe: Boolean = false,
) {
    val titel: String get() = metadaten.text("titel").ifBlank { "Ohne Titel" }
    val sprache: String get() = metadaten.text("sprache").ifBlank { "de" }
    fun alleBloecke(): List<Block> = abschnitte.flatMap { a -> a.eintraege.flatMap { it.bloecke } }
    fun block(id: String): Block? = alleBloecke().firstOrNull { it.id == id }
}

@Serializable data class LayoutInfo(val vorlage: String, val variante: String? = null, val optionen: JsonObject = JsonObject(emptyMap()))
@Serializable data class GlossarEintrag(val latex: String, val beschreibung: String = "")

@Serializable
data class Abschnitt(val id: String, val titel: String = "", val art: String = "frei", val eintraege: List<Eintrag> = emptyList())

@Serializable
data class Eintrag(val id: String, val typ: String, val foto: String? = null, val status: String? = null, val bloecke: List<Block> = emptyList())

@Serializable
data class Block(
    val id: String = "",
    val art: String,
    val inhalt: String = "",
    val zeilen: List<String> = emptyList(),
    val eingerahmt: Boolean = false,
    val nummeriert: Boolean = true,
    val label: String? = null,
    val ergaenzung: Boolean = false,
    val typ: String? = null,
    val titel: String = "",
    val kinder: List<Block> = emptyList(),
    val pfad: String? = null,
    val unterschrift: String = "",
    val breite: Double = 0.6,
    val quelle: Quelle? = null,
    val ampel: String? = null,
) {
    /** Text zum Bearbeiten: Herleitungen eine Zeile pro Rechenschritt. */
    val bearbeitText: String get() = if (art == "herleitung") zeilen.joinToString("\n") else inhalt
}

@Serializable
data class Quelle(
    val foto: String? = null,
    val seite: Int? = null,
    val items: List<String> = emptyList(),
    val bbox: List<Double>? = null,
    val geprueft: Boolean = false,
    val korrigiert: Boolean = false,
)

@Serializable
data class FotoInfo(
    val datei: String,
    val breite: Int = 0,
    val hoehe: Int = 0,
    val qualitaet: Qualitaet? = null,
    val nahaufnahmen: List<String> = emptyList(),
    val name: String = "",
)

@Serializable
data class Qualitaet(
    val ok: Boolean = true,
    val warnungen: List<String> = emptyList(),
    val schaerfe: Double? = null,
    val helligkeit: Double? = null,
    @SerialName("px_pro_mm") val pxProMm: Double? = null,
    @SerialName("blatt_gefunden") val blattGefunden: Boolean = false,
    val papier: String? = null,
)

@Serializable data class FotoAntwort(val foto: String, val eintrag: Eintrag? = null, val qualitaet: Qualitaet = Qualitaet())

@Serializable
data class Auftrag(
    val id: String,
    val art: String = "",
    val projekt: String? = null,
    val status: String = "wartet",
    val schritt: String = "",
    val fortschritt: Double = 0.0,
    val meldungen: List<String> = emptyList(),
    val ergebnis: JsonElement? = null,
    val fehler: String = "",
) {
    val laeuft: Boolean get() = status == "wartet" || status == "laeuft"
}

@Serializable
data class PruefEintrag(
    val block: Block,
    val abschnitt: String,
    val eintrag: String,
    val foto: String,
    val ampel: String,
    val geprueft: Boolean = false,
    val zeilen: List<PruefZeile> = emptyList(),
)

@Serializable
data class PruefZeile(
    val id: String,
    val latex: String,
    val ampel: String = "rot",
    val gruende: List<String> = emptyList(),
    val alternativen: List<String> = emptyList(),
    val warnungen: List<String> = emptyList(),
    val ausschnitt: String? = null,
)

@Serializable
data class SetzErgebnis(
    val ok: Boolean,
    val seiten: Int = 0,
    @SerialName("dauer_s") val dauer: Double = 0.0,
    val pdf: Boolean = false,
    val version: Int? = null,
    val meldungen: List<Meldung> = emptyList(),
    val statistik: JsonObject? = null,
    val grenzen: List<String> = emptyList(),
)

@Serializable
data class Meldung(val art: String, val text: String = "", val erklaerung: String = "", val zeile: Int? = null, val block: String? = null)

@Serializable data class SyncPunkt(val block: String? = null, val abschnitt: String? = null, val zeile: Int? = null)
@Serializable data class SyncBox(val seite: Int, val x: Double, val y: Double, val b: Double, val h: Double)

@Serializable data class Version(val nr: Int, val zeit: Double, val grund: String)
@Serializable data class Diff(val von: Int, val bis: Int? = null, val zeilen: List<DiffZeile> = emptyList())
@Serializable data class DiffZeile(val art: String, val text: String)

@Serializable data class LiteraturAntwort(val art: String = "", val schluessel: String = "", val bibtex: String = "", val neu: Boolean = false, val zitat: String = "")

// ------------------------------------------------------------------ Kalibrierung

@Serializable
data class KalibrierInfo(
    val zeilen: List<KalZeile> = emptyList(),
    val blaetter: Int = 2,
    val profil: ProfilStatus = ProfilStatus(),
    val verwechslungen: List<List<String>> = emptyList(),
)

@Serializable data class KalZeile(val nr: Int, val symbole: List<String>, val anzeige: List<String>)

@Serializable
data class KalErgebnis(
    val blatt: Int? = null,
    val marker: Int = 0,
    val gefunden: List<Glyphe> = emptyList(),
    val fehlend: List<String> = emptyList(),
    val warnungen: List<String> = emptyList(),
)

@Serializable data class Glyphe(val symbol: String, val anzeige: String = "", val bilder: List<String> = emptyList())

// ------------------------------------------------------------------ JSON-Helfer

fun JsonObject.text(key: String): String =
    (this[key] as? JsonPrimitive)?.contentOrNull ?: ""

fun JsonObject.liste(key: String): List<String> =
    (this[key] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()

fun JsonElement.anzeige(): String = (this as? JsonPrimitive)?.contentOrNull ?: toString()

fun JsonObject.zahl(key: String): Double? = (this[key] as? JsonPrimitive)?.contentOrNull?.toDoubleOrNull()

fun JsonElement?.alsText(): String = (this as? JsonPrimitive)?.let { it.contentOrNull ?: "" } ?: ""

fun JsonElement.primitivText(): String = jsonPrimitive.content
