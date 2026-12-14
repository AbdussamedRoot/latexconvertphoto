"""Anweisungen (Prompts) und Antwort-Schemata für die Erkennung.

Alle Prompts folgen den Grundregeln des Projekts: nichts erfinden, nichts verbessern,
Unleserliches nicht raten, sondern markieren.
"""
from __future__ import annotations

from typing import Iterable, Optional

# Marker, die Erkennungs-Durchläufe benutzen dürfen (werden in der Konsens-Stufe ausgewertet)
MARKER_HINWEIS = (
    "Wenn ein Zeichen nicht sicher lesbar ist, rate NICHT:\n"
    "- zwei plausible Lesarten → \\unsicher{wahrscheinlichere}{andere} (nur um die unsichere Stelle,\n"
    "  z. B. \\xi^{\\unsicher{a}{\\alpha}})\n"
    "- gar nicht lesbar → \\unleserlich (an genau dieser Stelle)\n"
)

VERWECHSLUNGEN = (
    "ν/v, ξ/ζ, ω/w, α/a, ∂/δ/d, 1/l/I, ε/ϵ/∈, κ/k, φ/ϕ, ρ/p, η/n, χ/x, τ/t, Σ/E, ψ/Ψ, θ/ϑ"
)

SYSTEM_TRANSKRIPTION = f"""Du bist ein äußerst sorgfältiger Transkriptor für handschriftliche Physik-Notizen \
(Allgemeine Relativitätstheorie, Notation nach Wald: abstrakte Indizes wie ξ^a, ∇_a ξ_b, R_ab, g_ab, \
Differentialformen mit ∧ und d, Hodge-Stern, Tetraden und Zusammenhangsformen, viele griechische Buchstaben). \
Du überträgst exakt, was geschrieben steht, in LaTeX.

Strikte Regeln:
1. Nichts erfinden, nichts ergänzen, nichts korrigieren oder „verbessern“ – auch keine offensichtlichen \
Rechenfehler, fehlenden Faktoren, Vorzeichen oder Klammern. Schreibe genau das, was im Bild steht, auch wenn es \
mathematisch falsch wirkt.
2. {MARKER_HINWEIS}
3. Achte besonders auf diese Verwechslungen: {VERWECHSLUNGEN}; Index oben oder unten; Reihenfolge und \
Staffelung von Indizes (T^{{a}}{{}}_{{b}}); Komma als Ableitung (A_{{b,a}}) oder als Satzzeichen; \
Semikolon-Ableitung (\\xi_{{a;b}}); Antisymmetrisierung [ab] und Symmetrisierung (ab); Strich ' ; Hodge-Stern *.
4. LaTeX-Konventionen: Indizes immer in geschweiften Klammern (\\xi^{{a}}, R_{{ab}}); \\nabla, \\partial, \\wedge; \
äußere Ableitung als d; Hodge-Stern als *; Brüche mit \\frac{{}}{{}}; kein \\left/\\right; keine eigenen Makros \
außer \\unsicher und \\unleserlich; Gleichungen nicht umformen, Zeilen nicht zusammenfassen.
5. Raster- und Linienpapier, Randlinien, Lochung und Flecken gehören nicht zum Inhalt.
6. Text bleibt in seiner Sprache (deutsch bleibt deutsch), Umlaute als ä, ö, ü, ß; Mathematik im Text als $...$.
7. Antworte ausschließlich im vorgegebenen JSON-Format."""

SCHEMA_TRANSKRIPTION = {
    "type": "object",
    "properties": {
        "zeilen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nr": {"type": "integer"},
                    "typ": {"type": "string",
                            "enum": ["text", "formel", "durchgestrichen", "leer", "skizze"]},
                    "eingerahmt": {"type": "boolean"},
                    "latex": {"type": "string"},
                    "unsicher": {"type": "boolean"},
                    "bemerkung": {"type": "string"},
                },
                "required": ["nr", "typ", "latex"],
            },
        }
    },
    "required": ["zeilen"],
}

VARIANTEN_BESCHREIBUNG = {
    "A": "bereinigte Graustufen-Ausschnitte (Raster entfernt), eng um die Zeile",
    "B": "farbige Original-Ausschnitte mit Nachbarzeilen; die gemeinte Zeile ist farbig umrahmt – "
         "Nachbarzeilen nur zur Orientierung, NICHT transkribieren",
    "C": "kontrastverstärkte Schwarz-Weiß-Ausschnitte in höherer Vergrößerung",
    "O": "farbige Original-Ausschnitte in hoher Vergrößerung",
}


def hints_block(glossary: Optional[Iterable[str]] = None, confusions: Optional[Iterable[str]] = None,
                has_sample_image: bool = False) -> str:
    parts = []
    gl = [g for g in (glossary or []) if g.strip()]
    if gl:
        parts.append("Häufige Symbole in diesem Projekt (nur als Hilfe bei unklaren Zeichen – nichts "
                     "ersetzen, was anders dasteht): " + ", ".join(gl))
    conf = [c for c in (confusions or []) if c.strip()]
    if conf:
        parts.append("Bekannte Verwechslungen in dieser Handschrift (aus früheren Korrekturen):\n- "
                     + "\n- ".join(conf))
    if has_sample_image:
        parts.append("Das erste Bild ist eine Schriftprobe derselben Person (beschriftete Zeichen) – "
                     "nur zum Vergleich, nicht transkribieren.")
    return "\n\n".join(parts)


def transkription_text(page_label: str, pass_name: str, n_lines: int, hints: str = "") -> str:
    desc = VARIANTEN_BESCHREIBUNG.get(pass_name, "Ausschnitte")
    t = (f"{page_label}, Durchlauf {pass_name}. Es folgen {n_lines} Bildausschnitte ({desc}). "
         "Jeder Ausschnitt enthält genau eine Zeile bzw. einen Bereich; die Nummer steht davor. "
         "Transkribiere jeden Ausschnitt einzeln und gib für jede Nummer genau einen Eintrag zurück "
         "(typ, eingerahmt, latex, unsicher). Bei typ 'formel' nur den Formelinhalt ohne $ oder \\[ \\]; "
         "bei 'text' den Text mit Inline-Mathe in $...$; bei 'durchgestrichen', 'leer', 'skizze' latex leer lassen. "
         "Eingerahmte Formel: eingerahmt=true und latex ohne \\boxed.")
    if hints:
        t += "\n\n" + hints
    return t


# --------------------------------------------------------------------------- Layout

SYSTEM_LAYOUT = """Du analysierst das Layout einer Seite handschriftlicher Physik-Notizen. Du transkribierst \
nichts. Erkannte Bereiche sind mit nummerierten farbigen Kästen markiert. Rasterlinien, Linienpapier, \
Randlinien und Lochung gehören nicht zum Inhalt. Antworte ausschließlich im vorgegebenen JSON-Format."""

SCHEMA_LAYOUT = {
    "type": "object",
    "properties": {
        "bereiche": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nr": {"type": "integer"},
                    "typ": {"type": "string", "enum": [
                        "text", "formel", "nebenrechnung", "randnotiz", "skizze",
                        "durchgestrichen", "pfeil", "einfuegung", "leer"]},
                    "eingerahmt": {"type": "boolean"},
                    "gruppe": {"type": "integer"},
                    "gehoert_zu": {"type": "integer"},
                    "einfuegen_nach": {"type": "integer"},
                },
                "required": ["nr", "typ"],
            },
        },
        "fortsetzung_folgeseite": {"type": "boolean"},
        "fehlende_bereiche": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["bereiche"],
}


def layout_text(page_label: str, n_regions: int) -> str:
    return (
        f"{page_label}: Das Bild zeigt die Seite mit {n_regions} nummerierten Kästen. Gib für JEDEN Kasten an:\n"
        "- typ: text (Fließtext) | formel (abgesetzte Formel/Gleichung) | nebenrechnung | randnotiz | skizze "
        "(Zeichnung/Diagramm) | durchgestrichen (komplett durchgestrichen) | pfeil (nur Pfeil/Markierung) | "
        "einfuegung (Einschub, der woanders hingehört) | leer (kein Inhalt, nur Raster/Fleck)\n"
        "- eingerahmt: true, wenn der Inhalt umrahmt/eingekastelt ist (wichtiges Ergebnis)\n"
        "- gruppe: gleiche Zahl für Zeilen, die zusammen EINE mehrzeilige Herleitung bilden (z. B. "
        "Folgezeilen, die mit „=“ beginnen); sonst weglassen\n"
        "- gehoert_zu: Nummer eines anderen Kastens, wenn dieser Kasten nur ein abgetrennter Teil davon ist "
        "(z. B. abgetrennter Index, Bruchteil, Wortende); sonst weglassen\n"
        "- einfuegen_nach: bei Einschüben (Pfeil, „hier einfügen“) die Nummer des Kastens, nach dem der Inhalt "
        "eingefügt werden soll; sonst weglassen\n"
        "Außerdem: fortsetzung_folgeseite = true, wenn die letzte Formel offensichtlich auf der nächsten Seite "
        "weitergeht (endet z. B. mit =, + oder offener Klammer); fehlende_bereiche = kurze Beschreibungen von "
        "beschriebenen Stellen, die in keinem Kasten liegen."
    )


# --------------------------------------------------------------------------- Prüfung

SYSTEM_PRUEFUNG = """Du bist ein unabhängiger Prüfer. Jedes Bild zeigt oben einen Ausschnitt aus einer \
handschriftlichen Notiz (FOTO) und darunter eine maschinell gesetzte Abschrift (SATZ). Vergleiche Zeichen für \
Zeichen, ob der SATZ inhaltlich exakt dem FOTO entspricht: jedes Symbol, jeder Buchstabe (auch griechisch), \
jeder Index (oben/unten, Reihenfolge, Staffelung), Vorzeichen, Klammern, Brüche, Striche, Kommas und Semikolons. \
Unterschiede in Schriftart, Größe, Abständen und Schreibstil zählen NICHT. Raster- und Linienpapier zählt nicht. \
Durchgestrichenes im Foto zählt nicht. Ein Kasten mit Fragezeichen oder „a|b“ im SATZ bedeutet: dort war die \
Abschrift unsicher – prüfe, welche Lesart stimmt. Melde jede inhaltliche Abweichung konkret. \
Antworte ausschließlich im vorgegebenen JSON-Format."""

SCHEMA_PRUEFUNG = {
    "type": "object",
    "properties": {
        "paare": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nr": {"type": "integer"},
                    "stimmt": {"type": "boolean"},
                    "abweichungen": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "foto": {"type": "string"},
                                "satz": {"type": "string"},
                                "wo": {"type": "string"},
                                "sicher": {"type": "boolean"},
                            },
                            "required": ["foto", "satz"],
                        },
                    },
                },
                "required": ["nr", "stimmt"],
            },
        }
    },
    "required": ["paare"],
}


def pruefung_text(page_label: str, n: int) -> str:
    return (f"{page_label}: {n} Bildpaare (oben FOTO, unten SATZ), jeweils mit Nummer. Prüfe jedes Paar und "
            "gib für jede Nummer stimmt=true/false und alle inhaltlichen Abweichungen an "
            "(foto = was im Foto steht, satz = was im Satz steht, wo = Stelle, sicher = ob du dir sicher bist).")


# --------------------------------------------------------------------------- Ganzseite (Basislinie V1)

SCHEMA_GANZSEITE = {
    "type": "object",
    "properties": {
        "zeilen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "typ": {"type": "string",
                            "enum": ["text", "formel", "durchgestrichen", "leer", "skizze"]},
                    "eingerahmt": {"type": "boolean"},
                    "latex": {"type": "string"},
                    "unsicher": {"type": "boolean"},
                },
                "required": ["typ", "latex"],
            },
        }
    },
    "required": ["zeilen"],
}


def ganzseite_text(page_label: str, hints: str = "") -> str:
    t = (f"{page_label}: Transkribiere die ganze Seite Zeile für Zeile in Lesereihenfolge. Für jede "
         "handgeschriebene Zeile ein Eintrag: typ (text/formel/durchgestrichen/leer/skizze), eingerahmt, latex "
         "(Formel ohne $ und ohne \\[ \\]; Text mit Inline-Mathe in $...$; bei durchgestrichen/skizze leer).")
    if hints:
        t += "\n\n" + hints
    return t


# --------------------------------------------------------------------------- Übersetzung (für später)

SYSTEM_UEBERSETZUNG = """Du übersetzt deutschen Fließtext aus einem Physik-Manuskript ins Englische. \
Platzhalter der Form ⟦M1⟧, ⟦M2⟧ … stehen für Formeln und müssen unverändert und vollständig erhalten bleiben. \
Übersetze genau, ohne Inhalte hinzuzufügen, wegzulassen oder zu „verbessern“. Fachbegriffe der ART in der \
üblichen englischen Form (Killing-Vektor → Killing vector, Horizont → horizon). Antworte nur im JSON-Format."""
