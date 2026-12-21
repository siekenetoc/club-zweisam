from django.db import migrations

FAMILIES = [
    (
        "geheimnis-kleine-freude",
        "geheimnis",
        ["neugier", "naehe"],
        "Ein kleines Geheimnis",
        [
            "Erzählt euch heute etwas Kleines, auf das ihr euch heimlich freut – nur so viel, wie sich gut anfühlt.",
            "Teilt ein kleines Geheimnis, das euch in letzter Zeit gute Laune macht, wenn ihr mögt.",
            "Verratet einander eine kleine Vorfreude, die ihr bisher für euch behalten habt.",
        ],
    ),
    (
        "geheimnis-wunsch",
        "geheimnis",
        ["neugier", "naehe"],
        "Ein unausgesprochener Wunsch",
        [
            "Sagt einander einen kleinen Wunsch, den ihr selten aussprecht – ganz ohne Erwartung.",
            "Teilt heute einen Wunsch, der sonst unausgesprochen bleibt, und lasst ihn einfach da stehen.",
            "Flüstert euch einen leisen Wunsch zu, ohne dass daraus gleich ein Plan werden muss.",
        ],
    ),
    (
        "geheimnis-sorge",
        "geheimnis",
        ["neugier", "grenzen"],
        "Eine verborgene Sorge",
        [
            "Teilt eine kleine Sorge, die ihr oft für euch behaltet, wenn ihr mögt – Zuhören genügt.",
            "Erzählt einander etwas, das euch gerade heimlich beschäftigt, nur so weit es sich stimmig anfühlt.",
            "Gebt einer kleinen Sorge einen Platz bei euch beiden, ohne sie lösen zu müssen.",
        ],
    ),
    (
        "geheimnis-bewunderung",
        "geheimnis",
        ["neugier", "naehe"],
        "Heimliche Bewunderung",
        [
            "Verratet dem anderen etwas, das ihr heimlich an ihm bewundert und selten sagt.",
            "Sagt einander eine kleine Bewunderung, die ihr bisher nur gedacht habt.",
            "Teilt heute einen stillen Gedanken, der dem anderen schmeichelt – wenn ihr mögt.",
        ],
    ),
    (
        "geheimnis-geschichte",
        "geheimnis",
        ["neugier", "erinnerung"],
        "Eine unerzählte Geschichte",
        [
            "Erzählt eine kleine Geschichte aus eurem Leben, die der andere noch nicht kennt, wenn ihr mögt.",
            "Teilt eine Begebenheit, die ihr noch nie erzählt habt – kurz, echt und freiwillig.",
            "Nehmt euch Zeit für eine kleine Anekdote, die bisher nur in euch steckte.",
        ],
    ),
    (
        "erinnerung-kennenlernen",
        "erinnerung",
        ["erinnerung", "naehe"],
        "Der erste Moment",
        [
            "Erzählt euch, was ihr beim ersten Kennenlernen als Erstes voneinander gedacht habt.",
            "Erinnert euch an den Moment, in dem ihr das erste Mal neugierig aufeinander wurdet.",
            "Teilt eine kleine Beobachtung von eurem allerersten Beisammensein.",
        ],
    ),
    (
        "erinnerung-reise",
        "erinnerung",
        ["erinnerung", "naehe"],
        "Eine gemeinsame Reise",
        [
            "Denkt an einen gemeinsamen Ausflug oder eine Reise zurück: Was bleibt am stärksten?",
            "Erzählt euch von einem Ort, an dem ihr gemeinsam etwas Neues erlebt habt.",
            "Holt eine gemeinsame Unternehmung in Erinnerung und beschreibt einen kleinen Moment davon.",
        ],
    ),
    (
        "erinnerung-lachen",
        "erinnerung",
        ["erinnerung", "gesten"],
        "Ein gemeinsames Lachen",
        [
            "Erzählt euch von einem Moment, in dem ihr zusammen herzlich gelacht habt.",
            "Teilt eine kleine peinliche oder lustige Erinnerung, die euch beide verbindet.",
            "Ruft euch eine Situation ins Gedächtnis, die euch bis heute zum Lächeln bringt.",
        ],
    ),
    (
        "erinnerung-stolz",
        "erinnerung",
        ["erinnerung", "naehe"],
        "Ein Moment des Stolzes",
        [
            "Erinnert euch an einen Augenblick, in dem ihr stolz auf den anderen wart.",
            "Teilt eine Situation, in der ihr den anderen besonders stark erlebt habt.",
            "Erzählt von einem kleinen Erfolg, den ihr gemeinsam gefeiert habt.",
        ],
    ),
    (
        "erinnerung-kindheit",
        "erinnerung",
        ["erinnerung", "neugier"],
        "Eine Kindheitserinnerung",
        [
            "Teilt eine warme Kindheitserinnerung, die euch bis heute begleitet, wenn ihr mögt.",
            "Erzählt einander von einem Ort oder Geruch aus der Kindheit, der euch sofort zurückholt.",
            "Nehmt den anderen mit in eine kleine Geschichte aus eurer Kindheit.",
        ],
    ),
    (
        "grenze-ruhe",
        "grenze",
        ["grenzen", "naehe"],
        "Bedürfnis nach Ruhe",
        [
            "Sprecht darüber, wann ihr Ruhe braucht und wie der andere das sanft erkennen kann.",
            "Teilt ein kleines Zeichen, das euch zeigt: Ich brauche gerade etwas Rückzug.",
            "Überlegt gemeinsam, wie ihr euch Raum geben könnt, ohne dass sich jemand abgewiesen fühlt.",
        ],
    ),
    (
        "grenze-nein",
        "grenze",
        ["grenzen", "naehe"],
        "Ein kleines Nein",
        [
            "Übt heute, ein freundliches Nein zu sagen – und lasst es beim anderen einfach ankommen.",
            "Erzählt von etwas, bei dem ihr leichter Nein sagen möchtet, ohne euch zu rechtfertigen.",
            "Sprecht darüber, wie ein klares, liebevolles Nein bei euch beiden ankommen kann.",
        ],
    ),
    (
        "grenze-wohlfuehlen",
        "grenze",
        ["grenzen", "naehe"],
        "Was sich stimmig anfühlt",
        [
            "Benennt eine kleine Grenze, die euch wichtig ist, nur so viel wie sich gut anfühlt.",
            "Teilt eine Situation, in der ihr euch wohler fühlt, wenn vorher kurz Absprache passiert.",
            "Sprecht darüber, was euch Sicherheit gibt, wenn ihr Neues ausprobiert.",
        ],
    ),
    (
        "grenze-thema",
        "grenze",
        ["grenzen"],
        "Ein Thema mit Abstand",
        [
            "Nennt ein Thema, bei dem ihr gerade Pause braucht – ohne es heute klären zu müssen.",
            "Sagt einander, wo ihr heute Abstand braucht und wann ein besserer Moment sein könnte.",
            "Überlegt, welches Gespräch warten darf, bis ihr beide wieder mehr Raum habt.",
        ],
    ),
    (
        "grenze-grenze-achten",
        "grenze",
        ["grenzen", "naehe"],
        "Grenzen achten",
        [
            "Tauscht euch aus, woran ihr merkt, dass eine Grenze erreicht ist, und wie ihr stoppt.",
            "Erzählt, was euch hilft, ein Stoppsignal ernst zu nehmen, ohne Diskussion.",
            "Sprecht über eine kleine Regel, die eure Grenzen leichter schützt.",
        ],
    ),
    (
        "wertschaetzung-kleinigkeit",
        "wertschaetzung",
        ["naehe", "gesten"],
        "Eine kleine Eigenschaft",
        [
            "Sagt einander eine kleine Eigenschaft, die ihr am anderen schätzt und selten benennt.",
            "Teilt eine Alltagsgewohnheit des anderen, die euch heimlich guttut.",
            "Benennt etwas Kleines am anderen, das euren Tag leichter macht.",
        ],
    ),
    (
        "wertschaetzung-kompliment",
        "wertschaetzung",
        ["naehe", "gesten"],
        "Ein echtes Kompliment",
        [
            "Macht einander ein Kompliment, das ehrlich ist und nicht nur nach außen wirkt.",
            "Sagt dem anderen, was ihr an seiner Art heute besonders schön findet.",
            "Teilt ein Kompliment, das ihr sonst eher nur denkt.",
        ],
    ),
    (
        "wertschaetzung-kraft",
        "wertschaetzung",
        ["naehe", "erinnerung"],
        "Was euch stark macht",
        [
            "Erzählt, in welcher Situation ihr den anderen als besonders stark erlebt habt.",
            "Sagt einander, welche Qualität euch in schwierigen Momenten Halt gibt.",
            "Teilt, was ihr am anderen bewundert, wenn es gerade nicht leicht ist.",
        ],
    ),
    (
        "wertschaetzung-eigenart",
        "wertschaetzung",
        ["naehe", "gesten"],
        "Eine liebenswerte Eigenart",
        [
            "Benennt eine kleine Eigenart des anderen, über die ihr insgeheim lächelt.",
            "Erzählt, welche besondere Angewohnheit ihr am anderen nicht missen möchtet.",
            "Sagt einander, was euch an der Art des anderen immer wieder berührt.",
        ],
    ),
    (
        "wertschaetzung-wirkung",
        "wertschaetzung",
        ["naehe", "erinnerung"],
        "Was ihr bewirkt",
        [
            "Erzählt, was der andere in eurem Leben verändert hat, ohne es groß zu verkünden.",
            "Sagt, an welchem Punkt ihr merkt, dass der andere euch guttut.",
            "Teilt, welche kleine Sicherheit ihr durch den anderen gewonnen habt.",
        ],
    ),
    (
        "neugier-neue-frage",
        "neugier",
        ["neugier", "naehe"],
        "Eine neue Frage",
        [
            "Stellt einander eine Frage, die ihr euch noch nie gestellt habt, und hört einfach zu.",
            "Fragt den anderen nach etwas, das ihr immer schon wissen wolltet – ohne Bewertung.",
            "Nehmt euch Zeit für eine neugierige Frage, die heute ganz spontan entsteht.",
        ],
    ),
    (
        "neugier-entdecken",
        "neugier",
        ["neugier", "naehe"],
        "Neu entdeckt",
        [
            "Erzählt einander, was ihr in letzter Zeit Neues am anderen bemerkt habt.",
            "Teilt eine kleine Veränderung, die euch an dem anderen aufgefallen ist.",
            "Sagt, welche Seite ihr am anderen gerade neu kennenlernt.",
        ],
    ),
    (
        "neugier-geschmack",
        "neugier",
        ["neugier", "erinnerung"],
        "Kleine Vorliebe",
        [
            "Ratet, welche kleine Vorliebe der andere hat, und lasst euch überraschen.",
            "Fragt einander nach einem Geschmack oder Geruch, der den anderen an früher erinnert.",
            "Tauscht euch über etwas aus, das ihr gern einmal zusammen ausprobieren würdet.",
        ],
    ),
    (
        "neugier-tag",
        "neugier",
        ["neugier", "naehe"],
        "Ein Tag im Leben",
        [
            "Erzählt, wie sich euer Tag angefühlt hat, mit einem Detail, das der andere noch nicht kennt.",
            "Fragt den anderen, was heute in seinem Kopf am lautesten war.",
            "Teilt einen kleinen Moment eures Tages, der sonst unbemerkt vorbeigeht.",
        ],
    ),
    (
        "neugier-zukunft",
        "neugier",
        ["neugier", "naehe"],
        "Ein Blick nach vorn",
        [
            "Erzählt, worauf ihr euch in den nächsten Wochen freut, auch wenn es klein ist.",
            "Fragt einander, was ihr gern einmal gemeinsam wagen würdet.",
            "Teilt einen neugierigen Gedanken an eure nächste gemeinsame Zeit.",
        ],
    ),
    (
        "ritual-morgen",
        "ritual",
        ["gesten", "naehe"],
        "Ein guter Anfang",
        [
            "Überlegt ein kleines Zeichen, mit dem ihr euch morgens bewusst begegnet.",
            "Erfindet einen kurzen Start in den Tag, der euch beiden guttut.",
            "Sucht eine kleine Geste, die euren Morgen leichter miteinander macht.",
        ],
    ),
    (
        "ritual-abend",
        "ritual",
        ["gesten", "naehe"],
        "Ein ruhiger Abend",
        [
            "Gestaltet heute einen kleinen Abschluss für den Abend, ohne Bildschirm und ohne Ziel.",
            "Überlegt, welche kurze Gewohnheit euch abends beim Ankommen hilft.",
            "Probiert ein kleines Abendritual aus, das nur euch beiden gehört.",
        ],
    ),
    (
        "ritual-woche",
        "ritual",
        ["gesten", "naehe"],
        "Ein Wochenritual",
        [
            "Denkt an eine kleine gemeinsame Wiederholung, die eure Woche schöner macht.",
            "Wählt eine kurze Sache, die ihr einmal in der Woche nur füreinander tut.",
            "Überlegt, welcher kleine feste Moment euch in der Woche Halt geben könnte.",
        ],
    ),
    (
        "ritual-draussen",
        "ritual",
        ["gesten", "naehe"],
        "Ein Moment draußen",
        [
            "Verabredet einen kleinen gemeinsamen Moment draußen – kurz und ohne Plan.",
            "Sucht eine Gelegenheit, zusammen an die Luft zu gehen und nur da zu sein.",
            "Macht euch ein kleines Zeichen für einen gemeinsamen Spaziergang.",
        ],
    ),
    (
        "ritual-uebergang",
        "ritual",
        ["gesten", "naehe"],
        "Ein Übergang",
        [
            "Erfindet eine kleine Geste, die euch hilft, vom Alltag in die gemeinsame Zeit zu wechseln.",
            "Überlegt, wie ihr euch nach einem vollen Tag kurz begrüßen könnt.",
            "Teilt eine kleine Handlung, die dem anderen zeigt: Jetzt bin ich da.",
        ],
    ),
    (
        "dankbarkeit-klein",
        "dankbarkeit",
        ["gesten", "erinnerung"],
        "Danke für etwas Kleines",
        [
            "Dankt einander für etwas Kleines, das heute selbstverständlich wirken könnte.",
            "Sagt dem anderen ein leises Danke für eine kleine Hilfe im Alltag.",
            "Benennt etwas, das der andere getan hat und das euch gutgetan hat.",
        ],
    ),
    (
        "dankbarkeit-zeit",
        "dankbarkeit",
        ["gesten", "erinnerung"],
        "Danke für Zeit",
        [
            "Dankt euch für einen gemeinsamen Moment der letzten Tage.",
            "Erinnert euch an eine Zeit, die ihr füreinander freigemacht habt, und sagt Danke.",
            "Teilt, welche gemeinsame Minute zuletzt besonders wertvoll war.",
        ],
    ),
    (
        "dankbarkeit-zuhoeren",
        "dankbarkeit",
        ["gesten", "erinnerung"],
        "Danke fürs Zuhören",
        [
            "Dankt dem anderen für Situationen, in denen er einfach zugehört hat.",
            "Sagt, wann ihr euch zuletzt wirklich gehört gefühlt habt.",
            "Teilt ein kleines Danke für ein Gespräch, das euch entlastet hat.",
        ],
    ),
    (
        "dankbarkeit-alltag",
        "dankbarkeit",
        ["gesten", "erinnerung"],
        "Danke im Alltag",
        [
            "Sagt Danke für etwas, das der andere oft nebenbei erledigt.",
            "Benennt eine kleine Aufgabe, die euch durch den anderen leichter fällt.",
            "Achtet heute auf eine Sache, für die ihr sonst selten Dank aussprecht.",
        ],
    ),
    (
        "dankbarkeit-wachstum",
        "dankbarkeit",
        ["gesten", "erinnerung"],
        "Danke für Entwicklung",
        [
            "Dankt einander für etwas, das ihr in der Beziehung gelernt habt.",
            "Teilt, wofür ihr einander dankbar seid, ohne dass es perfekt sein muss.",
            "Sagt, welche kleine Veränderung euch durch den anderen möglich wurde.",
        ],
    ),
    (
        "leichtigkeit-witz",
        "leichtigkeit",
        ["gesten", "neugier"],
        "Ein schlechter Witz",
        [
            "Erzählt einander den schlechtesten Witz, den ihr kennt, und lacht einfach.",
            "Sucht einen albernen Witz und teilt ihn heute miteinander.",
            "Tauscht einen kleinen Unsinn aus, der euch zum Lachen bringt.",
        ],
    ),
    (
        "leichtigkeit-tanzen",
        "leichtigkeit",
        ["gesten", "neugier"],
        "Eine kleine Bewegung",
        [
            "Spielt einen Song und bewegt euch eine Minute lang gemeinsam.",
            "Tanzt kurz zusammen, ohne es richtig machen zu müssen.",
            "Lasst einen Lieblingssong laufen und nickt einfach im Takt miteinander.",
        ],
    ),
    (
        "leichtigkeit-zeichnen",
        "leichtigkeit",
        ["gesten", "neugier"],
        "Ein gemeinsames Bild",
        [
            "Zeichnet abwechselnd an einem kleinen Bild, ohne zu planen.",
            "Malt zusammen etwas Albernes auf einen Zettel.",
            "Erfindet gemeinsam eine kleine Kritzelei und gebt ihr einen Namen.",
        ],
    ),
    (
        "leichtigkeit-spiel",
        "leichtigkeit",
        ["gesten", "neugier"],
        "Eine Runde Spiel",
        [
            "Spielt eine kurze Runde Schere, Stein, Papier – ohne Einsatz, nur zum Spaß.",
            "Denkt sich eine kleine alberne Regel für eure nächste Minute aus.",
            "Macht eine gemeinsame Minute Quatsch, ohne ein Ziel zu haben.",
        ],
    ),
    (
        "leichtigkeit-ratespiel",
        "leichtigkeit",
        ["gesten", "neugier"],
        "Ein kleines Ratespiel",
        [
            "Ratet abwechselnd, was der andere heute am liebsten machen würde.",
            "Spielt ein kurzes Wortspiel mit einem Begriff, der zu eurem Tag passt.",
            "Erfindet eine kleine Geschichte, die ihr abwechselnd Satz für Satz weitererzählt.",
        ],
    ),
]


def seed_prompts(apps, schema_editor):
    SurprisePrompt = apps.get_model("calendar", "SurprisePrompt")
    for family_key, category, themes, title, variants in FAMILIES:
        for text in variants:
            SurprisePrompt.objects.update_or_create(
                text=text,
                defaults={
                    "family_key": family_key,
                    "category": category,
                    "themes": themes,
                    "title": title,
                    "is_active": True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [
        ("calendar", "0007_surprise_events"),
    ]

    operations = [migrations.RunPython(seed_prompts, migrations.RunPython.noop)]
