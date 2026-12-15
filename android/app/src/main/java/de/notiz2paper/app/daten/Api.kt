package de.notiz2paper.app.daten

import android.content.Context
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Headers
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLHandshakeException
import javax.net.ssl.X509TrustManager

class ApiFehler(val code: Int, meldung: String) : Exception(meldung)

/** Einstellungen auf dem Handy (Kopplung, Fortschritt beim ersten Start). */
class Einstellungen(ctx: Context) {
    private val prefs = ctx.getSharedPreferences("notiz2paper", Context.MODE_PRIVATE)

    var kopplung: Kopplung?
        get() = prefs.getString("kopplung", null)?.let { runCatching { JSON.decodeFromString(Kopplung.serializer(), it) }.getOrNull() }
        set(v) = prefs.edit().apply { if (v == null) remove("kopplung") else putString("kopplung", JSON.encodeToString(Kopplung.serializer(), v)) }.apply()

    private fun flag(name: String) = prefs.getBoolean(name, false)
    private fun setze(name: String, v: Boolean) = prefs.edit().putBoolean(name, v).apply()

    var fotoSchuleGesehen: Boolean get() = flag("fotoschule"); set(v) = setze("fotoschule", v)
    var kalibrierungErledigt: Boolean get() = flag("kalibrierung"); set(v) = setze("kalibrierung", v)
    var probefotoErledigt: Boolean get() = flag("probefoto"); set(v) = setze("probefoto", v)
    var onboardingFertig: Boolean get() = flag("onboarding"); set(v) = setze("onboarding", v)
    var liveVorschau: Boolean get() = prefs.getBoolean("live", true); set(v) = setze("live", v)
}

val JSON = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true; coerceInputValues = true }

fun sha256Hex(daten: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(daten).joinToString("") { "%02x".format(it) }

/** Vertraut genau einem Zertifikat (Fingerabdruck aus dem QR-Code). Ohne ``fp`` wird nur gemerkt,
 *  welches Zertifikat der PC zeigt (manuelle Kopplung: der Mensch vergleicht den Fingerabdruck). */
class PinTrustManager(private val fp: String?) : X509TrustManager {
    @Volatile var gesehen: String? = null
    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("nicht unterstützt")

    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val cert = chain?.firstOrNull() ?: throw CertificateException("Kein Zertifikat")
        val ist = sha256Hex(cert.encoded)
        gesehen = ist
        if (fp != null && !ist.equals(fp, ignoreCase = true)) {
            throw CertificateException("Das Zertifikat gehört nicht zum gekoppelten PC.")
        }
    }

    override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
}

fun pinClient(tm: PinTrustManager, connectS: Long = 4): OkHttpClient {
    val ctx = SSLContext.getInstance("TLS")
    ctx.init(null, arrayOf(tm), SecureRandom())
    return OkHttpClient.Builder()
        .sslSocketFactory(ctx.socketFactory, tm)
        .hostnameVerifier { _, _ -> true }          // die Identität prüft der Fingerabdruck
        .connectTimeout(connectS, TimeUnit.SECONDS)
        .readTimeout(300, TimeUnit.SECONDS)
        .writeTimeout(180, TimeUnit.SECONDS)
        .build()
}

fun kodiere(s: String): String = URLEncoder.encode(s, "UTF-8").replace("+", "%20")

class Api(private val einst: Einstellungen) {
    private var client: OkHttpClient? = null
    private var clientFp: String? = null

    val gekoppelt: Boolean get() = einst.kopplung != null

    private fun kopplung(): Kopplung = einst.kopplung ?: throw ApiFehler(0, "Noch nicht mit dem PC gekoppelt.")

    private fun client(k: Kopplung): OkHttpClient {
        if (client == null || clientFp != k.fp) {
            client = pinClient(PinTrustManager(k.fp))
            clientFp = k.fp
        }
        return client!!
    }

    /** Probiert alle Adressen des PCs (WLAN, dann Tailscale) und merkt sich die erste, die antwortet. */
    suspend fun hostSuchen(): String? = withContext(Dispatchers.IO) {
        val k = kopplung()
        val c = client(k).newBuilder().connectTimeout(3, TimeUnit.SECONDS).readTimeout(5, TimeUnit.SECONDS).build()
        val reihenfolge = listOfNotNull(k.aktiverHost) + k.hosts.filter { it != k.aktiverHost }
        for (h in reihenfolge) {
            try {
                c.newCall(Request.Builder().url("https://${hostUrl(h)}:${k.port}/api/hallo").build()).execute().use {
                    if (it.isSuccessful) {
                        einst.kopplung = k.copy(aktiverHost = h)
                        return@withContext h
                    }
                }
            } catch (_: IOException) {
            }
        }
        null
    }

    private fun basis(k: Kopplung, host: String) = "https://${hostUrl(host)}:${k.port}"

    private suspend fun ausfuehren(baue: (String) -> Request.Builder): okhttp3.Response = withContext(Dispatchers.IO) {
        val k = kopplung()
        var host = k.aktiverHost ?: hostSuchen() ?: throw ApiFehler(0, keinPc(k))
        repeat(2) { versuch ->
            try {
                val req = baue(basis(k, host)).header("Authorization", "Bearer ${k.token}").build()
                return@withContext client(k).newCall(req).execute()
            } catch (e: SSLHandshakeException) {
                throw ApiFehler(0, "Sichere Verbindung abgelehnt: Das Zertifikat passt nicht zum gekoppelten PC. Bitte neu koppeln.")
            } catch (e: IOException) {
                if (versuch == 1) throw ApiFehler(0, keinPc(k))
                host = hostSuchen() ?: throw ApiFehler(0, keinPc(k))
            }
        }
        throw ApiFehler(0, keinPc(k))
    }

    private fun keinPc(k: Kopplung) =
        "Der PC „${k.name}“ ist nicht erreichbar. Läuft dort `n2p server`? Ist das Handy im selben WLAN " +
            "oder ist Tailscale an?"

    private fun pruefe(r: okhttp3.Response): okhttp3.Response {
        if (r.isSuccessful) return r
        val text = r.body?.string().orEmpty()
        r.close()
        val detail = runCatching { JSON.parseToJsonElement(text).jsonObject["detail"]?.jsonPrimitive?.content }.getOrNull()
        if (r.code == 401) throw ApiFehler(401, detail ?: "Dieses Handy ist nicht (mehr) gekoppelt – bitte neu koppeln.")
        throw ApiFehler(r.code, detail ?: "Fehler ${r.code} vom PC")
    }

    suspend fun text(pfad: String): String = withContext(Dispatchers.IO) {
        pruefe(ausfuehren { Request.Builder().url(it + pfad) }).use { it.body!!.string() }
    }

    suspend fun bytes(pfad: String): Pair<ByteArray, Headers> = withContext(Dispatchers.IO) {
        pruefe(ausfuehren { Request.Builder().url(it + pfad) }).use { it.body!!.bytes() to it.headers }
    }

    suspend fun senden(methode: String, pfad: String, body: JsonElement? = null): String = withContext(Dispatchers.IO) {
        val rb: RequestBody = (body?.toString() ?: "{}").toRequestBody("application/json".toMediaType())
        pruefe(ausfuehren { Request.Builder().url(it + pfad).method(methode, if (methode == "DELETE" && body == null) null else rb) })
            .use { it.body!!.string() }
    }

    suspend fun hochladen(pfad: String, daten: ByteArray, dateiname: String, felder: Map<String, String>): String =
        withContext(Dispatchers.IO) {
            val mb = MultipartBody.Builder().setType(MultipartBody.FORM)
            felder.forEach { (k, v) -> mb.addFormDataPart(k, v) }
            mb.addFormDataPart("datei", dateiname, daten.toRequestBody("image/jpeg".toMediaType()))
            pruefe(ausfuehren { Request.Builder().url(it + pfad).post(mb.build()) }).use { it.body!!.string() }
        }

    // ------------------------------------------------------------------ typisierte Aufrufe
    suspend inline fun <reified T> get(pfad: String): T = JSON.decodeFromString(text(pfad))
    suspend inline fun <reified T> post(pfad: String, body: JsonElement? = null): T = JSON.decodeFromString(senden("POST", pfad, body))
    suspend inline fun <reified T> put(pfad: String, body: JsonElement): T = JSON.decodeFromString(senden("PUT", pfad, body))
    suspend fun delete(pfad: String) { senden("DELETE", pfad) }

    suspend fun status(): ServerStatus = get("/api/status")
    suspend fun projekte(): List<ProjektKurz> = get("/api/projekte")
    suspend fun projekt(pid: String): Projekt = get("/api/projekte/$pid")
    suspend fun vorlagen(): VorlagenAntwort = get("/api/vorlagen")
    suspend fun auftrag(aid: String): Auftrag = get("/api/auftraege/$aid")
    suspend fun erkennen(pid: String, fotos: List<String>? = null): Auftrag =
        post("/api/projekte/$pid/erkennen", JSON.encodeToJsonElement(mapOf("fotos" to (fotos ?: emptyList()))))

    suspend fun fotoHochladen(pid: String, daten: ByteArray, abschnitt: String, nach: String? = null,
                              nahaufnahmeVon: String? = null): FotoAntwort {
        val felder = buildMap {
            put("abschnitt", abschnitt)
            if (nach != null) put("nach", nach)
            if (nahaufnahmeVon != null) put("nahaufnahme_von", nahaufnahmeVon)
        }
        return JSON.decodeFromString(hochladen("/api/projekte/$pid/fotos", daten, "foto.jpg", felder))
    }

    suspend fun blockAendern(pid: String, bid: String, felder: Map<String, JsonElement>): Block =
        put("/api/projekte/$pid/bloecke/$bid", JsonObject(felder))

    companion object {
        fun geraeteName(): String = "${Build.MANUFACTURER} ${Build.MODEL}".trim()

        /** Manuelle oder QR-Kopplung: erst ``/api/hallo`` (mit Pin), dann Code gegen Token tauschen. */
        suspend fun koppeln(einst: Einstellungen, qr: QrInhalt): Kopplung = withContext(Dispatchers.IO) {
            val tm = PinTrustManager(qr.fp)
            val c = pinClient(tm, 3)
            var fehler: String? = null
            for (h in qr.hosts) {
                try {
                    val body = JSON.encodeToString(JsonObject.serializer(), JsonObject(mapOf(
                        "code" to kotlinx.serialization.json.JsonPrimitive(qr.code),
                        "geraet" to kotlinx.serialization.json.JsonPrimitive(geraeteName()))))
                    val req = Request.Builder().url("https://${hostUrl(h)}:${qr.port}/api/koppeln")
                        .post(body.toRequestBody("application/json".toMediaType())).build()
                    c.newCall(req).execute().use { r ->
                        val text = r.body?.string().orEmpty()
                        if (!r.isSuccessful) {
                            val detail = runCatching { JSON.parseToJsonElement(text).jsonObject["detail"]?.jsonPrimitive?.content }.getOrNull()
                            throw ApiFehler(r.code, detail ?: "Kopplung abgelehnt (${r.code}).")
                        }
                        val a = JSON.decodeFromString(KoppelAntwort.serializer(), text)
                        val k = Kopplung(a.name, qr.port, qr.hosts, qr.fp, a.token, h)
                        einst.kopplung = k
                        return@withContext k
                    }
                } catch (e: SSLHandshakeException) {
                    fehler = "Das Zertifikat des PCs passt nicht zum QR-Code."
                } catch (e: IOException) {
                    fehler = fehler ?: "PC unter ${qr.hosts.joinToString()} nicht erreichbar. Läuft `n2p server`, " +
                        "und ist das Handy im selben WLAN (oder Tailscale an)?"
                }
            }
            throw ApiFehler(0, fehler ?: "Kopplung fehlgeschlagen.")
        }

        /** Für die manuelle Kopplung: Fingerabdruck des Zertifikats abfragen (zum Vergleich am PC). */
        suspend fun fingerabdruckHolen(host: String, port: Int): Pair<Hallo, String> = withContext(Dispatchers.IO) {
            val tm = PinTrustManager(null)
            pinClient(tm, 4).newCall(Request.Builder().url("https://${hostUrl(host)}:$port/api/hallo").build()).execute().use {
                if (!it.isSuccessful) throw ApiFehler(it.code, "Unerwartete Antwort vom PC (${it.code}).")
                val hallo = JSON.decodeFromString(Hallo.serializer(), it.body!!.string())
                if (hallo.app != "notiz2paper") throw ApiFehler(0, "Dort läuft kein Notiz2Paper-Server.")
                hallo to (tm.gesehen ?: throw ApiFehler(0, "Kein Zertifikat erhalten."))
            }
        }
    }
}

private fun hostUrl(h: String) = if (h.contains(':') && !h.startsWith("[")) "[$h]" else h

/** Liest den QR-Code-Text; null, wenn es kein Notiz2Paper-Code ist. */
fun qrLesen(text: String): QrInhalt? = runCatching { JSON.decodeFromString(QrInhalt.serializer(), text) }
    .getOrNull()?.takeIf { it.n2p == 1 && it.fp.length == 64 && it.hosts.isNotEmpty() && it.code.isNotBlank() }
