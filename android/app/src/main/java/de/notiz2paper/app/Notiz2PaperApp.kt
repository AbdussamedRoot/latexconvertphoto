package de.notiz2paper.app

import android.app.Application
import de.notiz2paper.app.daten.Api
import de.notiz2paper.app.daten.Einstellungen

class Notiz2PaperApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Dienste.einstellungen = Einstellungen(this)
        Dienste.api = Api(Dienste.einstellungen)
    }
}

/** App-weite Dienste (eine Instanz pro Prozess). */
object Dienste {
    lateinit var einstellungen: Einstellungen
    lateinit var api: Api
}
