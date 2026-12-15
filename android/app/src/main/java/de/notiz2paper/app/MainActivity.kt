package de.notiz2paper.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import de.notiz2paper.app.daten.Projekt
import de.notiz2paper.app.ui.FehlerKarte
import de.notiz2paper.app.ui.Laden
import de.notiz2paper.app.ui.Notiz2PaperThema
import de.notiz2paper.app.ui.projekte.Assistent
import de.notiz2paper.app.ui.projekte.Editor
import de.notiz2paper.app.ui.projekte.Einstellungen
import de.notiz2paper.app.ui.projekte.Galerie
import de.notiz2paper.app.ui.projekte.Literatur
import de.notiz2paper.app.ui.projekte.ProjektListe
import de.notiz2paper.app.ui.projekte.ProjektSeite
import de.notiz2paper.app.ui.projekte.Pruefung
import de.notiz2paper.app.ui.projekte.Versionen
import de.notiz2paper.app.ui.rememberLadung
import de.notiz2paper.app.ui.start.FotoSchule
import de.notiz2paper.app.ui.start.Kalibrierung
import de.notiz2paper.app.ui.start.Koppeln
import de.notiz2paper.app.ui.start.Probefoto
import de.notiz2paper.app.ui.start.Willkommen

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            Notiz2PaperThema {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { App() }
            }
        }
    }
}

private const val ERST = "ersterstart"

private fun NavHostController.nurNoch(ziel: String) = navigate(ziel) { popUpTo(0) { inclusive = true } }

@Composable
private fun App() {
    val nav = rememberNavController()
    val e = Dienste.einstellungen
    val start = when {
        !e.onboardingFertig -> "willkommen"
        e.kopplung == null -> "koppeln/neu"
        else -> "projekte"
    }
    NavHost(nav, startDestination = start) {
        // ---------------------------------------------------------- erster Start
        composable("willkommen") { Willkommen { nav.navigate("fotoschule/$ERST") } }
        composable("fotoschule/{modus}") { b ->
            val erst = b.arguments?.getString("modus") == ERST
            FotoSchule(onFertig = {
                e.fotoSchuleGesehen = true
                if (erst) nav.navigate("koppeln/$ERST") else nav.popBackStack()
            }, onZurueck = { nav.popBackStack() })
        }
        composable("koppeln/{modus}") { b ->
            val erst = b.arguments?.getString("modus") == ERST
            Koppeln(onFertig = { if (erst) nav.navigate("kalibrierung/$ERST") else nav.nurNoch("projekte") },
                onUeberspringen = if (erst) ({ e.onboardingFertig = true; nav.nurNoch("koppeln/neu") }) else null)
        }
        composable("kalibrierung/{modus}") { b ->
            val erst = b.arguments?.getString("modus") == ERST
            val weiter = { if (erst) nav.navigate("probefoto/$ERST") else nav.popBackStack() }
            Kalibrierung(onFertig = { e.kalibrierungErledigt = true; weiter() }, onUeberspringen = { weiter() })
        }
        composable("probefoto/{modus}") { b ->
            val erst = b.arguments?.getString("modus") == ERST
            val fertig: (String?) -> Unit = { pid ->
                e.probefotoErledigt = pid != null || e.probefotoErledigt
                if (erst) {
                    e.onboardingFertig = true
                    nav.nurNoch("projekte")
                    if (pid != null) nav.navigate("pruefung/$pid")
                } else nav.popBackStack()
            }
            Probefoto(onFertig = fertig, onUeberspringen = { fertig(null) })
        }

        // ---------------------------------------------------------- Projekte
        composable("projekte") {
            ProjektListe(onOeffnen = { nav.navigate("projekt/$it") }, onNeu = { nav.navigate("galerie") },
                onEinstellungen = { nav.navigate("einstellungen") })
        }
        composable("galerie") {
            Galerie(onWahl = { v, variante -> nav.navigate("assistent/${v.id}/${variante.id}") }, onZurueck = { nav.popBackStack() })
        }
        composable("assistent/{vorlage}/{variante}") { b ->
            Assistent(b.arguments!!.getString("vorlage")!!, b.arguments!!.getString("variante"), null,
                onFertig = { pid -> nav.navigate("projekt/$pid") { popUpTo("projekte") } }, onZurueck = { nav.popBackStack() })
        }
        composable("projekt/{pid}") { b ->
            val pid = b.arguments!!.getString("pid")!!
            ProjektSeite(pid, onZurueck = { nav.popBackStack() },
                onEditor = { foto -> nav.navigate("editor/$pid" + (foto?.let { "?foto=$it" } ?: "")) },
                onPruefen = { nav.navigate("pruefung/$pid") }, onVersionen = { nav.navigate("versionen/$pid") },
                onAngaben = { nav.navigate("angaben/$pid") }, onVorlageWechseln = { nav.navigate("vorlagewechsel/$pid") },
                onLiteratur = { nav.navigate("literatur/$pid") })
        }
        composable("editor/{pid}?foto={foto}", listOf(navArgument("foto") { type = NavType.StringType; nullable = true })) { b ->
            val pid = b.arguments!!.getString("pid")!!
            Editor(pid, b.arguments?.getString("foto"), onZurueck = { nav.popBackStack() }, onPruefen = { nav.navigate("pruefung/$pid") })
        }
        composable("pruefung/{pid}") { b ->
            val pid = b.arguments!!.getString("pid")!!
            Pruefung(pid, onZurueck = { nav.popBackStack() }, onImEditor = { nav.navigate("editor/$pid") })
        }
        composable("versionen/{pid}") { b -> Versionen(b.arguments!!.getString("pid")!!) { nav.popBackStack() } }
        composable("literatur/{pid}") { b -> Literatur(b.arguments!!.getString("pid")!!) { nav.popBackStack() } }
        composable("vorlagewechsel/{pid}") { b ->
            val pid = b.arguments!!.getString("pid")!!
            Galerie("Vorlage wechseln", onWahl = { v, variante -> nav.navigate("angaben/$pid?vorlage=${v.id}&variante=${variante.id}") },
                onZurueck = { nav.popBackStack() })
        }
        composable("angaben/{pid}?vorlage={vorlage}&variante={variante}", listOf(
            navArgument("vorlage") { type = NavType.StringType; nullable = true },
            navArgument("variante") { type = NavType.StringType; nullable = true },
        )) { b ->
            val pid = b.arguments!!.getString("pid")!!
            AngabenBearbeiten(pid, b.arguments?.getString("vorlage"), b.arguments?.getString("variante"),
                onFertig = { nav.navigate("projekt/$pid") { popUpTo("projekt/$pid") { inclusive = true } } },
                onZurueck = { nav.popBackStack() })
        }
        composable("einstellungen") {
            Einstellungen(onZurueck = { nav.popBackStack() }, onKoppeln = { nav.navigate("koppeln/neu") },
                onFotoSchule = { nav.navigate("fotoschule/ansehen") }, onKalibrierung = { nav.navigate("kalibrierung/neu") },
                onProbefoto = { nav.navigate("probefoto/neu") })
        }
    }
}

@Composable
private fun AngabenBearbeiten(pid: String, vorlage: String?, variante: String?, onFertig: () -> Unit, onZurueck: () -> Unit) {
    val p = rememberLadung(pid) { Dienste.api.projekt(pid) }
    val projekt: Projekt? = p.daten
    when {
        p.fehler != null -> FehlerKarte(p.fehler!!) { p.neuLaden() }
        projekt == null -> Laden()
        else -> Assistent(vorlage ?: projekt.layout.vorlage, variante ?: projekt.layout.variante,
            if (vorlage != null && vorlage != projekt.layout.vorlage) projekt.copy(layout = projekt.layout.copy(optionen = kotlinx.serialization.json.JsonObject(emptyMap()))) else projekt,
            onFertig = { onFertig() }, onZurueck = onZurueck)
    }
}
