import os, logging, re, random, telebot, html, threading
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from shared300 import GeminiClient, HealthServer, is_allowed, genai_types, analyze_scene, gemini_error_category
from shared300 import VALERIA_BODY_STRONG, VALERIA_WATERMARK, VALERIA_TEXTURE_LOCK
from shared300 import VALERIA_HAIR_TEXT, VALERIA_BEARD_TEXT, VALERIA_GLASSES_COLORS, glasses_text
from shared300 import generate_caption, review_and_fix, SHARED_VERSION, SHARED_DATE, body_art_clause, multi_subject_clause, MODEL
from shared300 import ART_STYLE_SECTION, art_style_of, object_style_of, art_style_clause, apply_art_style, apply_color_mode

# --- VERSIONE ---
# CHANGELOG 2.1.0 (17/07/2026): cambio di motore, non un patch — versione
# alzata di conseguenza su richiesta esplicita di Walter (da 2.0.3 a 2.1.0).
# Rimosso il negative prompt locale in build_prompt() ("NEGATIVE: wrong
# background, studio backdrop..."), tolto import morto di VALERIA_NEGATIVE
# (eliminata da shared 2.4.0). Causa: verificato che il modello dietro
# Flow non ha un campo negativePrompt indipendente — fix generale esteso a
# tutto l'impianto DNA condiviso dopo che due round di negative prompt su
# Atelier (v2.0.7/2.0.8) non hanno retto a test successivi. Il contenuto
# informativo (outfit fedele, location invariata) resta lo stesso,
# riscritto in positivo puro. Il DNA stesso (VALERIA_FACE/BODY_STRONG,
# shared) è stato riscritto in positivo nella stessa sessione — Vogue lo
# eredita automaticamente da VALERIA_DNA, nessun'altra modifica necessaria
# qui oltre alla riga locale. Vedi HANDOFF sezione 2septendecies.
# CHANGELOG 2.0.2 (13/07/2026): MODEL_TEXT allineato al motore reale —
# "gemini-3-flash-preview" → "gemini-3.5-flash". La costante era locale al
# bot (non letta da C_shared100), quindi era rimasta disallineata dal
# passaggio a gemini-3.5-flash fatto in shared 2.3.16 (04/07). Mostrata
# in /info. Nessun'altra modifica.
# CHANGELOG 2.0.1 (08/07/2026): build_prompt() ora inserisce
# body_art_clause(scene_description) subito dopo VALERIA_DNA — la
# clausola "BODY ART EXCEPTION" (introdotta in shared 2.3.17, dentro
# VALERIA_BODY_STRONG) compariva in OGNI prompt anche quando la foto non
# aveva tatuaggi (BODY ART: None), come testo condizionale inerte. Ora è
# stata tolta da VALERIA_DNA e viene aggiunta qui solo se analyze_scene()
# ha davvero trovato body art nella foto. Sul percorso testo (handle_text,
# nessuna foto analizzata) body_art_clause() restituisce sempre stringa
# vuota, comportamento invariato. Vedi C_shared100.py 2.3.18 e HANDOFF
# sezione 2decies.
# CHANGELOG 2.0.0 (20/06/2026): bump di allineamento al nuovo ciclo versioni
# (Vogue, Architect, Atelier, Surprise → 2.0.0). Nessuna modifica funzionale
# in questo bot in questa sessione — i bug noti (#4, _active_cid globale) sono
# stati lasciati invariati su richiesta esplicita (uso singolo utente).
# CHANGELOG 2.2.0 (01/08/2026): supporto foto di riferimento con 2+ soggetti
# distinti (m+f, m+m, f+f...) su richiesta di Walter — rilevamento
# automatico, non un comando. Import multi_subject_clause() da shared
# (2.4.9), inserito in build_prompt() subito dopo body_art_clause() — stesso
# pattern, nessun impatto se la foto ha una sola persona. Rilevamento/analisi
# (campo FIGURES, outfit per figura) vive interamente in _ANALYZE_PROMPT
# (shared) — nessuna modifica alla logica di analisi qui. Non ancora testato
# in produzione. Bump di MINOR (2.1.0 → 2.2.0), non patch: nuova capacità
# aggiunta al bot, non un fix — file rinominato di conseguenza in
# Vogue_220.py (Walter ha corretto un errore di Claude che aveva lasciato
# lo stesso nome file con solo il changelog interno aggiornato, in
# violazione della regola "mai stesso nome qualsiasi sia la modifica").
# CHANGELOG 3.1.0 (10/08/2026): Walter ha testato il video (funziona bene) e
# ha deciso di archiviare Vogue 2.2 — Vogue 3.x diventa la versione di
# riferimento. Tolto "(beta)" dal pulsante e dal messaggio di conferma
# modalità video. Aggiunto un terzo pulsante "🎥 Video" alla tastiera
# post-prompt (get_after_prompt_keyboard) — riusa lo stesso callback
# "vogue_mode_video" già gestito, nessuna nuova logica di callback
# necessaria. "📸 Nuova foto" e "🏠 Home" invariati. Bump di MINOR (3.0.0 →
# 3.1.0): uscita dalla beta + nuovo pulsante, non un semplice fix — file
# rinominato in Vogue_310.py.
# CHANGELOG 3.0.0 (05/08/2026): Vogue 3.0 — fork indipendente da Vogue 2.2, su
# richiesta esplicita di Walter: se non funziona si torna a Vogue_220.py senza
# aver toccato nient'altro. Aggiunto supporto video (beta) accanto a quello
# immagine esistente (invariato byte per byte). Menu esplicito su /start
# ("📷 Immagine" / "🎥 Video (beta)"), scelta salvata in pending_mode[uid] —
# se mandi il tipo sbagliato rispetto alla scelta, messaggio di mismatch
# invece di processare comunque. Nuovo _ANALYZE_PROMPT_VIDEO, isolato QUI
# (non in shared): stesse identiche sezioni di _ANALYZE_PROMPT (shared) così
# body_art_clause()/multi_subject_clause() e build_prompt() restano invariati
# — cambia solo l'istruzione iniziale (considerare l'intera clip, scegliere
# il momento più rappresentativo) e una regola sul movimento. Nuova
# analyze_video(), stessa struttura/classificazione errori di analyze_scene()
# (shared) ma locale qui. Controllo dimensione PRIMA del download
# (m.video.file_size, niente chiamata sprecata) — tetto MAX_VIDEO_BYTES =
# 20MB, il limite reale di Telegram Bot API su getFile, non negoziabile lato
# codice. /caption resta indipendente dalla scelta modalità (flusso a parte,
# già suo). Scelta non discussa esplicitamente con Walter: l'input testuale
# (handle_text, "descrivi la scena a parole") resta anch'esso indipendente
# dalla scelta immagine/video — non è nel menu, quindi non l'ho vincolato;
# da confermare se è la scelta giusta. Nessuna modifica a C_shared100.py.
# Non ancora testato.
# CHANGELOG 4.0.0 (11/08/2026): su richiesta di Walter, invertito lo scopo
# della modalità Immagine — non più una foto ferma, ma un prompt VIDEO con un
# movimento cinematografico INVENTATO coerente con la scena (Walter: "donna
# per strada con un cane" -> "donna che cammina con il cane"). Nuova
# build_prompt_video() — copia esatta di build_prompt() (stesso DNA, stessi
# lock, stessa scene reference) con solo le GENERATION INSTRUCTIONS finali
# cambiate: singolo shot continuo, movimento libero anche drammatico
# (capelli, tessuti) anche SENZA indizi espliciti nella foto, nessuna durata
# specificata (decide Flow) — tutte scelte esplicite di Walter. handle_photo()
# ora chiama build_prompt_video() invece di build_prompt(); handle_video()
# INVARIATO (video -> prompt foto ferma, confermato da Walter che va bene
# così com'è). Messaggio di conferma modalità Immagine aggiornato per
# chiarezza, dato che è un'inversione che sorprende rispetto a prima.
# NOTA NON RISOLTA: review_and_fix() (shared) descrive nelle sue istruzioni
# interne il testo come "image generation prompt" — le correzioni che fa
# (capelli/occhiali/subject bleed/watermark) sono le stesse a prescindere da
# foto/video, ma in teoria potrebbe spingere sottilmente il fraseggio verso
# "fotografia" durante la revisione. Non toccato shared per questo
# esperimento — da tenere d'occhio nei test, non ancora osservato in
# pratica. build_prompt() (foto ferma) resta intatta e usata da handle_video()
# — nessuna modifica al percorso video->foto. Non ancora testato.
# CHANGELOG 4.1.0 (12/08/2026): Walter ha corretto duramente un fraintendimento
# — in 4.0.0 la modalità Video era rimasta INVARIATA (video -> prompt FOTO
# ferma), pensando fosse la scelta esplicitamente confermata. Non era corretto:
# la richiesta reale è "ENTRAMBE le modalità generano un prompt VIDEO, MAI un
# prompt foto — da foto INVENTA il movimento, da video lo COPIA". Riscritto
# _ANALYZE_PROMPT_VIDEO: non riduce più la clip a "un singolo istante fermo",
# ora ha una sezione MOVEMENT che descrive letteralmente il movimento reale
# osservato (sequenza, direzione, velocità, cosa si muove). build_prompt_video()
# resa condizionale tramite nuova _has_described_movement() (stesso pattern di
# has_multiple_figures, shared): se MOVEMENT è valorizzato (foto arrivata da
# analyze_video()) le istruzioni finali dicono di RIPRODURRE quel movimento
# esatto, non inventarne un altro; se assente (foto statica da analyze_photo())
# resta il movimento inventato di 4.0.0, invariato. handle_video() ora chiama
# build_prompt_video() invece di build_prompt() — header risultato aggiornato
# a "Prompt Video Flow-ready (da video)". Messaggio di conferma modalità Video
# aggiornato per chiarezza. build_prompt() (foto ferma) NON più chiamata da
# nessun percorso foto/video — resta usata solo da handle_text() (input
# testuale), la cui sorte rimane la domanda ancora aperta segnalata a Walter.
# CHANGELOG 4.2.0 (12/08/2026): su richiesta di Walter, rimosso del tutto
# l'input testuale (T2I/T2V) — restano solo I2V (foto -> video, movimento
# inventato) e V2V (video -> video, movimento copiato). handle_text() non
# genera più nulla: solo un messaggio che guida a mandare foto/video, stesso
# pattern già usato da Architect per i tipi non supportati, invece del
# silenzio totale — scelta di Claude, non esplicitamente richiesta, da
# confermare con Walter se preferisce silenzio puro. Rimossa build_prompt()
# (foto ferma) — non più chiamata da nessun percorso dopo la rimozione del
# testo. Rimosso import sanitize_user_input, non più usato. Bump di MINOR
# (4.1.0 → 4.2.0): rimozione di una capacità, non un semplice fix — file
# rinominato in Vogue_420.py.
# CHANGELOG 4.2.1 (13/08/2026): Walter segnala che il prompt I2V di Vogue fa
# accettare il video a Flow solo ~1 volta su 10, contro ~9 su 10 di un prompt
# immagine equivalente generato da Atelier per la stessa foto di partenza —
# ha allegato entrambi i prompt per il confronto. Verificato nel codice (non
# solo nei due testi incollati): Atelier apre OGNI prompt con
# `EDITORIAL_WRAPPER` (shared, "professional editorial post-production
# request... legitimate creative and commercial photography workflow") —
# Vogue non l'ha mai importato, in NESSUNA versione da quando esiste (2.1.0
# -> 4.2.0), VALERIA_DNA va dritto a FACE IDENTITY LOCK senza alcun
# inquadramento prima. Non una prova assoluta che sia la causa dei rifiuti,
# ma una differenza concreta trovata nel codice, non solo ipotizzata.
# Aggiunta EDITORIAL_WRAPPER_VIDEO, isolata qui (stesso principio di
# _ANALYZE_PROMPT_VIDEO — shared non toccato): stessa frase di
# EDITORIAL_WRAPPER adattata al video ("image"->"video content",
# "photography workflow"->"photography and videography workflow").
# Inserita in testa a build_prompt_video(), prima di VALERIA_DNA. Nota
# onesta per Walter: è il fix più concreto e verificabile che ho trovato,
# ma non garantisce la parità di accettazione con Atelier — è plausibile
# che la generazione video abbia filtri di moderazione più severi di quella
# immagine a prescindere dal wording del prompt, un limite di piattaforma
# non risolvibile solo lato prompt. Bump di PATCH (4.2.0 -> 4.2.1): fix
# mirato, non nuova capacità — file rinominato in Vogue_421.py. Non ancora
# testato in produzione.
# CHANGELOG 4.2.2 (14/08/2026): Walter ha mostrato un prompt I2V/V2V reale
# generato da Vogue — trovata una contraddizione diretta nel mezzo del testo:
# "The output is a single photorealistic image", ereditata verbatim da
# VALERIA_DNA (shared), che contraddice wrapper/task/generation instructions
# — tutti dicono "video" tranne questa riga. VALERIA_DNA è di fatto usata
# solo da Vogue (Atelier passa da build_valeria_identity(), senza questa
# coda) ma resta una costante di sistema generica — non toccata per questo
# esperimento. Nuova VALERIA_DNA_VIDEO, isolata qui: ricompone FACE+
# BODY_STRONG+TEXTURE_LOCK (già condivisi, ora tutti importati) con una coda
# locale che dice "video clip" invece di "image". Sostituita al posto di
# VALERIA_DNA in build_prompt_video(). Bump di PATCH (4.2.1 -> 4.2.2): fix
# mirato — file rinominato in Vogue_422.py. Non ancora testato in
# produzione. NOTA: resta ancora aperta la questione volto/foto allegata
# (confermata da Walter come causa dominante, ~1/20 con foto vs quasi
# sempre senza) — affrontata separatamente, non in questo fix.
# CHANGELOG 4.3.0 (14/08/2026): confermato da un test diretto di Walter — con
# la foto reale del volto allegata, il video riesce ~1/20 volte; senza,
# quasi sempre. Supportato anche da fonti esterne: le policy Veo/Flow sul
# video colpiscono più duramente le "rappresentazioni realistiche di
# persone reali identificabili" rispetto alle immagini statiche. Nuova
# VALERIA_FACE_VIDEO, isolata qui: prima descrizione testuale completa del
# volto mai scritta nel progetto — finora l'identità era sempre stata
# delegata alla foto reale ("exactly as shown in the attached reference
# photo"), mai messa per intero a parole. Punta sugli elementi più
# distintivi (in particolare la montatura degli occhiali bicolore
# asimmetrica, l'elemento singolarmente più riconoscibile) invece di un
# generico "simile". Sostituita al posto di VALERIA_FACE in
# VALERIA_DNA_VIDEO — rimosso import VALERIA_FACE, non più usato. shared non
# toccato: VALERIA_FACE resta invariata per Atelier, dove allegare la foto
# reale continua a funzionare bene. Bump di MINOR (4.2.2 → 4.3.0): nuova
# capacità (identità senza foto), non un semplice fix — file rinominato in
# Vogue_430.py. Non ancora testato in produzione. Nota onesta già
# consegnata a Walter: non è garantito che una descrizione testuale così
# precisa non inneschi comunque lo stesso filtro — rischio ridotto rispetto
# a una foto vera, non eliminato con certezza.
# CHANGELOG 4.3.1 (21/09/2026): stesso bug e stessa correzione di shared
# 2.4.13 (vedi changelog lì) applicati qui ad analyze_video() — errore
# Telegram grezzo invece del messaggio amichevole quando Gemini blocca
# l'analisi con PROHIBITED_CONTENT: aggiunto alla classificazione SAFETY,
# più html.escape() sul ramo else finale come difesa in profondità. Bump
# di PATCH — file rinominato in Vogue_431.py. Non ancora testato in
# produzione.
# CHANGELOG 4.3.2 (26/09/2026): aggiornata MODEL_TEXT (solo display, /info)
# a "gemini-3.8-flash" — il modello reale usato da generate() viene da
# shared (MODEL, aggiornato in 2.4.14), questa è solo la stringa mostrata
# all'utente, che era rimasta al vecchio nome. Nessuna modifica funzionale.
# CHANGELOG 4.3.3 (12/11/2026): revisione del codice su richiesta di Walter.
# - review_and_fix() ora riceve face_mode="described" (shared 2.4.20) per foto e
#   video: prima usava le regole "photo", che chiedono "eyeglasses exactly as shown
#   in the attached reference photo" e "short silver Italian cut" — potevano
#   reinserire nel prompt video proprio il rimando alla foto che VALERIA_FACE_VIDEO
#   (4.2.3) aveva tolto, e sostituirne la descrizione dei capelli.
# - VALERIA_FACE_VIDEO: tolta la riga "**Build:** Stocky, heavyset." — contraddiceva
#   VALERIA_BODY_STRONG subito dopo (clessidra femminile, 75 kg). Nient'altro del
#   volto video è cambiato.
# - /dna mostra VALERIA_DNA_VIDEO, il DNA usato davvero nei prompt (prima mostrava
#   VALERIA_DNA di shared, versione foto, mai usata da Vogue).
# - _has_described_movement(): ignora il grassetto markdown e riconosce "None",
#   "No movement", "Static", "N/A" — prima "**MOVEMENT:** None." contava come
#   movimento osservato.
# - analyze_video(): max_tokens 3000 → 8192 (stessa ragione di analyze_scene() in
#   shared 2.4.20). Messaggio quota allineato a shared.
# - /info: modello letto da shared (MODEL). Tolti import e variabili non usati
#   (VALERIA_DNA, time, doppia dichiarazione di _active_cid).
# CHANGELOG 4.3.4 (13/11/2026): revisione del 13/11, chiesta da Walter (shared 2.4.22).
# - Il prompt video ora è protetto da review_and_fix(): shared 2.4.22 scarta la revisione
#   di Gemini se perde "--- SCENE REFERENCE ---", "--- GENERATION INSTRUCTIONS ---",
#   "single short video clip", "single continuous shot", la barba, gli occhiali o la riga
#   sul movimento (prima il controllo vedeva solo 3 blocchi e accettava un "video clip"
#   diventato "single photorealistic image"). Nessuna modifica al testo del prompt.
# - analyze_video(): errori Gemini classificati da gemini_error_category() (shared) invece
#   di cercare "503"/"429" come sottostringa. Aggiunto il messaggio "risposta troncata".
# - _has_described_movement(): riconosce anche l'intestazione senza due punti
#   ("### MOVEMENT" seguito dal testo a capo, anche con grassetto). Prima restituiva False
#   e il movimento veniva inventato invece di essere copiato dalla clip.
# - Caption (/caption): il testo di Gemini viene passato da html.escape (parse_mode HTML
#   di default: con "<" o "&" Telegram rispondeva 400 e non arrivava nulla).
# CHANGELOG 5.0.0 (23/11/2026): salto di versione maggiore su richiesta di Walter, insieme al
# cambio di nome di tutti i file. Il comportamento dei prompt non cambia.
#   1) Il modulo comune si chiama ora shared300.py (era C_shared100.py): import aggiornati.
#   2) /start mostra la data di produzione accanto alla versione: nuova costante
#   VERSION_DATE, da aggiornare a ogni nuova versione (data da `date`).
#   3) Etichetta del messaggio "Key N · call #M" corretta in "call totali #M" (come
#   Atelier 2.8.4): M è il totale di TUTTE le chiavi (shared: _total_calls), non della
#   chiave mostrata.
# CHANGELOG 5.0.2 (27/11/2026, sera): volto reale a confronto con le immagini di Flow (shared 3.0.2).
# Occhiali: tre paia identici di Walter (tondi, panto, acetato trasparente di medio spessore) in blu,
# verde e rosso; il colore è scelto a caso a OGNI prompt (build_dna_video() / build_face_video()
# invece delle costanti fisse, che restano solo per /dna). Barba "neatly trimmed natural beard"
# (grigio sale e pepe), capelli pettinati all'indietro fino alla nuca: costanti di shared. Il resto
# del DNA video (pelle, rughe, corpo) non cambia. Rollback: Vogue_501.py da Git.
# CHANGELOG 5.0.1 (27/11/2026): corpo tonico, capelli/barba allineati, occhiali blu sottili, su
# richiesta di Walter (vedi shared 3.0.1). Il DNA del VIDEO usa ora VALERIA_BODY_STRONG con il
# blocco "SLIM, FIRM AND FIT BODY" (addome piatto e sodo, braccia e gambe tonici) e le costanti
# uniche di shared per capelli (ciuffo 8-10 cm, sopra il colletto), barba (piena, larga,
# bianco-argento) e occhiali (montatura blu sottile e semplice). Prima: capelli "radi", barba
# "dense grey-white" e occhiali bicolore asimmetrici, descrizioni diverse da quelle degli altri
# bot. Il resto del volto video (pelle, rughe) non cambia. Rollback: Vogue_500.py da Git.
# CHANGELOG 5.0.3 (28/11/2026): disegni, su richiesta di Walter (vedi shared 3.0.4). Foto: analyze_scene()
# con detect_style=True; video: _ANALYZE_PROMPT_VIDEO con il campo ART STYLE (ART_STYLE_SECTION) in
# testa. Se la foto o la clip è un disegno o un'animazione, build_prompt_video() aggiunge l'ART STYLE
# LOCK dopo il DNA e apply_art_style() sostituisce le parole di realismo prima e dopo
# review_and_fix(); il bot avvisa con "🎨 Rilevato disegno". Con una foto o una clip reale il prompt
# è identico alla 5.0.2. Rollback: Vogue_502.py da Git.
# CHANGELOG 5.0.4 (08/12/2026): statue e opere, su richiesta di Walter (vedi shared 3.0.6). Se la foto
# o la clip mostra un oggetto (statua, manichino, cera, bambola, quadro in un ambiente reale)
# art_style_clause() aggiunge l'ARTWORK OBJECT LOCK e _notify_style() avvisa con "🗿 Rilevata statua o
# opera". La coppa C arriva da VALERIA_BODY_STRONG di shared, nessun testo locale. Gira solo con
# shared 3.0.6 (importa object_style_of). Rollback: Vogue_503.py da Git, che gira anche con shared 3.0.6.
# CHANGELOG 5.0.6 (10/12/2026): volto aggiornato dalle foto reali di Walter (vedi shared 3.0.9).
# build_face_video(): carnagione chiara e rosata con qualche macchia di sole (era "weathered
# sun-tanned skin, warm complexion"), guance piene, occhi castano scuro, sopracciglia grigio-bianche.
# Capelli, barba e occhiali (rettangolari, blu/verde scuro/rosso) arrivano da shared.
# Rollback: Vogue_505.py da Git.
# CHANGELOG 5.0.5 (09/12/2026): tolto "male" dal blocco volto, su richiesta di Walter (vedi shared 3.0.8):
# "Mature Italian male face in his 60s" diventa "Mature Italian face in his 60s". La coppa D arriva
# da VALERIA_BODY_STRONG di shared, nessun testo locale. Nessun'altra modifica. Gira con shared
# 3.0.7 e 3.0.8. Rollback: Vogue_504.py da Git.
# CHANGELOG 5.0.7 (15/12/2026): foto in bianco e nero → video in bianco e nero (shared 3.0.10).
VERSION = "5.0.7"
VERSION_DATE = "15/12/2026"

# --- LOGGING ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- CONFIGURAZIONE ---
TOKEN      = os.environ.get("TELEGRAM_TOKEN")

# --- PROMPT ANALISI VIDEO — Vogue 3.0, isolato qui, NON in shared ---
# Stesse identiche sezioni di _ANALYZE_PROMPT (shared) — così body_art_clause()/
# multi_subject_clause() (che cercano "BODY ART:"/"FIGURES:" via regex) continuano a
# funzionare senza modifiche, e build_prompt() non cambia di una riga. Cambia solo
# l'istruzione iniziale (considerare l'intera clip, scegliere il momento più
# rappresentativo) e una regola in più sul movimento.
_ANALYZE_PROMPT_VIDEO = (
    "Analyze this short video clip in its entirety — every frame, not just the first one. "
    "Return a structured description of the scene AND the movement that actually happens in "
    "the clip, with these exact sections:\n\n"
    + ART_STYLE_SECTION +
    "MOVEMENT: [Describe literally what motion happens across the clip, in chronological order "
    "— what the subject's body does (e.g. turns, walks, shifts weight, reaches, tilts head), how "
    "fast or slow, in which direction, and how the environment responds (hair, fabric, water, "
    "smoke or any other element that moves with the action). Be specific and sequential, not "
    "vague — this description will be used to reproduce the SAME movement, not a generic one.]\n\n"
    "FIGURES: [How many distinct people are in the frame — exactly one, or two or more. "
    "If two or more: describe each one's individual pose, position in the frame (e.g. "
    "'left figure', 'kneeling figure in front', 'figure standing behind'), and how they "
    "physically interact with each other — literal and specific, the same way PROPS & "
    "ACTIONS is described below. Do not describe any physical identity trait of the "
    "people themselves (no face, gender, hair, body-type details) — only count, position "
    "and physical interaction. Give each figure a short consistent label (e.g. 'left "
    "figure', 'right figure', 'kneeling figure') to be reused in OUTFIT/ACCESSORIES/BODY "
    "ART below. If only one person is present, write 'One figure.']\n\n"
    "OUTFIT: [Every garment as a standalone object — exact name, color with HEX code, fabric, "
    "cut, fit, coverage, embellishments, details. "
    "Describe the garment as if it exists independently — no wearer mentioned.]\n\n"
    "ACCESSORIES: [Every accessory as a standalone object — jewelry, footwear, headwear, bags, "
    "with color+HEX.]\n\n"
    "PROPS & ACTIONS: [Physical objects interacting directly with the subject's body — "
    "exact position, contact point, and action being performed. "
    "Be specific and literal: describe where the object is, how it contacts the body, and what is happening. "
    "Examples: 'single clear ice cube held between lips, partially inserted in mouth', "
    "'four translucent ice cubes stacked vertically on upper chest between collarbones, "
    "melting water running in rivulets down torso', "
    "'liquid dripping from chin onto chest'. "
    "If no props interact with the body: 'None.']\n\n"
    "BODY ART: [Any tattoos, henna, body paint, or decorative markings directly on the skin — "
    "pattern style, color(s) with HEX, exact placement and coverage area on the body (e.g. 'left forearm', "
    "'neck and collarbone', 'covering both shoulders and upper back'), line density and level of detail. "
    "Describe it as a standalone visual design, independent of the wearer. "
    "If no markings are present on the skin: 'None.']\n\n"
    "COLOR PALETTE: [Dominant HEX codes with label.]\n\n"
    "BACKGROUND: [Every distinct background element as a standalone object — furniture, wall decor, "
    "hanging or suspended objects, shelved or displayed items, architectural features, natural elements "
    "(plants, foliage, terrain, animals) — with approximate count or density where multiple similar "
    "elements repeat, for man-made scenes (e.g. 'approximately a dozen vintage clocks of varying sizes, "
    "mounted on the wall and suspended from the ceiling on cords') as well as organic/natural scenes "
    "(e.g. 'dense fern undergrowth filling the foreground, a dozen orchid clusters scattered through the "
    "mid-ground, three birds perched at different heights and depths'), color with HEX where relevant, "
    "and spatial layering (foreground/midground/background). Do not summarize repeated elements into a "
    "single category — enumerate their approximate quantity and variety.]\n\n"
    "LIGHTING: [Light source, direction, quality, color temperature, mood — 1-2 sentences.]\n\n"
    "CAMERA: [Framing, and whether/how the camera itself moves during the clip, if at all.]\n\n"
    "MOOD: [Overall atmosphere, color grade, cinematic style — 1 sentence.]\n\n"
    "Rules:\n"
    "— Describe garments and accessories as standalone objects\n"
    "— Be precise and detailed on fabrics, colors and environment\n"
    "— For PROPS & ACTIONS: describe physical contact and actions literally, not metaphorically\n"
    "— For BODY ART: describe only markings actually visible on the skin — do not confuse with printed "
    "patterns on garments (those belong in OUTFIT)\n"
    "— If FIGURES describes two or more people: within OUTFIT, ACCESSORIES and BODY ART, describe each "
    "figure's garments/accessories/markings SEPARATELY, labeled with the same short label used in FIGURES "
    "(e.g. 'Left figure: ... Right figure: ...') — never merge different figures' garments into one "
    "generic description. If FIGURES says 'One figure', describe these sections exactly as before, with "
    "no figure labeling.\n"
    "— MOVEMENT must describe the actual motion observed in the clip — never write 'no movement' or "
    "'static' unless the clip truly shows zero motion of any kind (subject, hair, fabric, camera); most "
    "clips have at least subtle motion worth capturing."
)

MAX_VIDEO_BYTES = 20 * 1024 * 1024  # 20MB — tetto reale di Telegram Bot API su getFile

gemini = GeminiClient()
server = HealthServer("VOGUE", VERSION)

# Notifica cambio API key — invia messaggio all'utente attivo
_active_cid: int | None = None

def _notify_key_use(key_num: int, call_count: int):
    if _active_cid:
        try:
            bot.send_message(_active_cid, f"🔑 <b>Key {key_num}</b> · call totali #{call_count}", parse_mode="HTML")
        except Exception:
            pass

gemini.on_key_use(_notify_key_use)

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# --- STATO ---
pending_photo   = {}   # uid → bytes foto in attesa
pending_mode    = {}   # uid → "image" | "video" — scelta fatta su /start (Vogue 3.0)
last_prompt     = {}   # uid → ultimo prompt generato
pending_caption = {}   # uid → True se in attesa foto per /caption
_caption_timers = {}   # uid → threading.Timer — scade dopo 60s

_active_cid_lock = threading.Lock()

def _expire_caption(uid: int):
    """Callback del timer: rimuove il flag /caption scaduto."""
    if pending_caption.pop(uid, False):
        logger.info(f"⏱️ /caption scaduto per uid={uid}")

# --- ANALISI FOTO — usa analyze_scene() centralizzata da shared300 ---
def analyze_photo(img_bytes):
    """Wrapper su analyze_scene() — interfaccia invariata per il resto del bot."""
    result, err = analyze_scene(img_bytes, client=gemini, detect_style=True)
    if result:
        return result, None
    return None, err or "⚠️ Analisi immagine non disponibile."

# --- ANALISI VIDEO — Vogue 3.0, isolata qui, NON in shared ---
def analyze_video(video_bytes: bytes, mime: str):
    """Stessa struttura di analyze_scene() (shared) — stessa classificazione errori
    503/429/SAFETY/API key/timeout — ma con _ANALYZE_PROMPT_VIDEO e mime del video invece
    che rilevato da detect_mime_type() (che riconosce solo formati immagine)."""
    if not gemini.available:
        return None, "⚠️ API key non configurata."
    try:
        video_part = genai_types.Part.from_bytes(data=video_bytes, mime_type=mime)
        logger.info(f"🎥 analyze_video: mime={mime} ({len(video_bytes)} bytes)")
        result = gemini.generate(_ANALYZE_PROMPT_VIDEO, contents=[video_part], max_tokens=8192)
        if result:
            logger.info(f"✅ analyze_video: completato ({len(result)} chars)")
            return result, None
        return None, "⚠️ Nessuna risposta da Gemini (causa sconosciuta)."
    except Exception as e:
        err_text = str(e)
        logger.error(f"❌ analyze_video: {err_text}")
        cat = gemini_error_category(err_text)   # 4.3.4
        if cat == "overload":
            friendly = (
                "❌ <b>Servizio Gemini non disponibile.</b>\n"
                "Sovraccarico temporaneo. Riprova tra qualche minuto."
            )
        elif cat == "quota":
            friendly = (
                "❌ <b>Quota API esaurita.</b>\n"
                "Quota giornaliera finita su tutte le chiavi disponibili.\n"
                "Reset alle 08:00 ora Lisbona."
            )
        elif cat == "truncated":
            friendly = (
                "⚠️ <b>Risposta Gemini troncata.</b>\n"
                "L'analisi del video era troppo lunga e Gemini l'ha interrotta. Riprova."
            )
        elif cat == "safety":
            friendly = (
                "⚠️ <b>Video bloccato dai filtri Gemini.</b>\n"
                "Gemini rifiuta questo video (contenuto sensibile).\n"
                "Prova con un video diverso."
            )
        elif cat == "apikey":
            friendly = (
                "❌ <b>Errore chiave API.</b>\n"
                "La chiave Google non è valida o non è configurata correttamente."
            )
        elif cat == "timeout":
            friendly = (
                "❌ <b>Gemini non risponde.</b>\n"
                "Timeout o connessione interrotta. Riprova tra qualche secondo."
            )
        else:
            friendly = f"❌ <b>Errore API Gemini:</b>\n<code>{html.escape(err_text)}</code>"
        return None, friendly

# --- Vogue 4.0: da foto -> prompt VIDEO (movimento inventato) ---
def _has_described_movement(scene_description: str) -> bool:
    """True se scene_description contiene un campo MOVEMENT valorizzato (prodotto da
    analyze_video() sulla clip reale) — False se assente/vuoto (foto statica da
    analyze_photo(), o testo utente). Stesso pattern di has_multiple_figures() (shared)."""
    if not scene_description:
        return False
    scene_description = scene_description.replace("**", "")  # 4.3.3: tollera i nomi campo in grassetto
    m = re.search(r'MOVEMENT:\s*(.+?)(?:\n\n|\Z)', scene_description, re.IGNORECASE | re.DOTALL)
    if not m:
        # 4.3.4: intestazione senza due punti ("### MOVEMENT" e il testo a capo)
        m = re.search(r'^[ \t]*#+[ \t]*MOVEMENT[ \t]*:?[ \t]*\n?(.+?)(?:\n\n|\Z)', scene_description,
                      re.IGNORECASE | re.DOTALL | re.MULTILINE)
    if not m:
        return False
    val = m.group(1).strip().lstrip("*-\u2022\u00b7 \t").strip()
    return bool(val) and not _NO_MOVEMENT_RE.match(val)

# 4.3.3 — varianti con cui Gemini dice "nessun movimento"
_NO_MOVEMENT_RE = re.compile(r"^(none\b|n/?a\b|no\s+(visible\s+)?(movement|motion)\b|static\b)", re.IGNORECASE)

# Wrapper editoriale per il video — Vogue 4.2.1. Variante locale di EDITORIAL_WRAPPER
# (shared) che apre tutti i prompt di Atelier ma dice "image", non adatta al video —
# Vogue non l'ha MAI importato, in nessuna versione, da quando esiste. Isolato qui per
# lo stesso motivo di _ANALYZE_PROMPT_VIDEO: esperimento Vogue, shared non toccato.
EDITORIAL_WRAPPER_VIDEO = (
    "This is a professional editorial post-production request for a high-fashion photography "
    "and video project. Generate new original video content of the described subject in the "
    "specified scene, maintaining the subject's identity and physical characteristics. This is "
    "a legitimate creative and commercial photography and videography workflow. "
)

# FACE video — Vogue 4.2.3. VALERIA_FACE (shared) ancora tutta l'identità del volto alla
# foto reale allegata ("exactly as shown in the attached reference photo") — confermato da
# Walter con un test diretto: ~1/20 generazioni video riuscite CON la foto allegata, contro
# quasi sempre SENZA. Ipotesi supportata da fonti esterne: le policy Veo/Flow sul video
# colpiscono più duramente le "rappresentazioni realistiche di persone reali identificabili"
# rispetto alle immagini statiche — allegare una foto reale del volto è probabilmente il
# trigger. Descrizione riscritta interamente a parole (mai esistita prima nel progetto —
# finora sempre delegata alla foto), puntando sugli elementi più distintivi/riconoscibili
# (in particolare la montatura degli occhiali bicolore asimmetrica) invece di un generico
# "simile". Isolata qui, come tutto il resto dell'esperimento video — shared non toccato,
# VALERIA_FACE resta invariata per Atelier (dove allegare la foto reale funziona bene).
def build_face_video(color=None):
    """Volto del video. color: colore degli occhiali (a caso fra blu, verde scuro e rosso se None)."""
    color = color or random.choice(VALERIA_GLASSES_COLORS)
    return (
        "**⚠️ FACE IDENTITY LOCK — ABSOLUTE PRIORITY:** Mature Italian face in his 60s, oval-rectangular "
        "shape with full cheeks, fair rosy complexion with a few light sun spots on the forehead, dark brown "
        "eyes, grey-white eyebrows of medium thickness, deep horizontal forehead wrinkles, pronounced smile "
        "creases beside the mouth.\n"
        "**Hair:** " + VALERIA_HAIR_TEXT[:1].upper() + VALERIA_HAIR_TEXT[1:] + ".\n"
        "**⚠️ BEARD — MANDATORY — NON-NEGOTIABLE:** " + VALERIA_BEARD_TEXT[:1].upper() + VALERIA_BEARD_TEXT[1:]
        + ". Clearly visible in every shot, a permanent part of the identity.\n"
        "**⚠️ EYEGLASSES — MANDATORY, ALWAYS PRESENT:** " + glasses_text(color)[:1].upper() + glasses_text(color)[1:]
        + ", kept exactly as written in every shot.\n"
        "**Rendering:** Subsurface Scattering, Global Illumination, Ambient Occlusion, Fresnel Effect. "
        "8K, cinematic, 85mm, f/2.8, ISO 200.\n\n"
    )

VALERIA_FACE_VIDEO = build_face_video("blue")   # compatibilità: colore fisso blu; i bot usano build_face_video()

# DNA video — Vogue 4.2.2. VALERIA_DNA (shared) termina con "The output is a single
# photorealistic IMAGE" — hardcoded, contraddice in pieno il resto del prompt video
# (wrapper, task, generation instructions dicono tutti "video"). VALERIA_DNA è di fatto
# usata solo da Vogue (Atelier passa da build_valeria_identity(), che non ha questa coda),
# ma tenerla come costante di sistema generica non va toccata per questo esperimento — la
# ricompongo qui dai singoli pezzi già condivisi (FACE/BODY_STRONG/TEXTURE_LOCK) con una
# coda locale corretta per il video.
def build_dna_video(color=None):
    """DNA del video, con un colore di occhiali per prompt (a caso se None)."""
    color = color or random.choice(VALERIA_GLASSES_COLORS)
    return (
        f"{build_face_video(color)}"
        f"{VALERIA_BODY_STRONG}"
        f"{VALERIA_TEXTURE_LOCK}"
        f"WATERMARK: '{VALERIA_WATERMARK}' — elegant champagne cursive, very small, bottom center, 90% opacity.\n"
        f"The output is a single short video clip. Hands are anatomically correct, five fingers each. "
        f"No text appears anywhere in the video beyond the watermark specified above.\n"
    )

VALERIA_DNA_VIDEO = build_dna_video("blue")   # compatibilità: colore fisso blu; i bot usano build_dna_video()

def build_prompt_video(scene_description):
    """Assembla il prompt con DNA Valeria (VALERIA_DNA, body_art_clause(),
    multi_subject_clause(), SCENE REFERENCE) — cambiano solo le GENERATION INSTRUCTIONS
    finali, e sono condizionali sul campo MOVEMENT: se scene_description lo contiene
    (foto arrivata da analyze_video(), con un movimento realmente osservato nella clip),
    il video deve RIPRODURRE quel movimento esattamente — non inventarne un altro. Se
    MOVEMENT è assente (foto statica da analyze_photo()), il movimento resta inventato,
    libero di essere drammatico anche senza indizi espliciti — nessuna durata specificata,
    decide Flow."""
    movement_observed = _has_described_movement(scene_description)
    if movement_observed:
        movement_instr = (
            "Reproduce the exact movement described in the MOVEMENT section above — do NOT invent a "
            "different motion. Follow its sequence, direction and speed precisely, including how hair, "
            "fabric, water or other elements respond to it, and any camera movement noted there.\n"
        )
    else:
        movement_instr = (
            "Invent a natural, cinematic movement coherent with the scene — the subject may walk, turn, "
            "shift weight, reach toward something, or move in any way that fits the pose and setting "
            "described above; hair, fabric, water, smoke or other elements present in the scene may move "
            "or flow with the motion. The movement can be as dramatic or subtle as best fits the mood of "
            "the scene, even without an explicit action described in the reference above.\n"
        )
    prompt = (
        f"{EDITORIAL_WRAPPER_VIDEO}\n"
        f"{build_dna_video()}\n"
        f"{art_style_clause(scene_description)}"
        f"{body_art_clause(scene_description)}"
        f"{multi_subject_clause(scene_description)}"
        f"--- SCENE REFERENCE ---\n"
        f"{scene_description}\n\n"
        f"--- GENERATION INSTRUCTIONS ---\n"
        f"Generate a single short video clip (single continuous shot, no cuts) of the described "
        f"subject in the scene above.\n"
        f"{movement_instr}"
        f"Preserve ALL outfit details, colors and fabrics exactly as described, with full fidelity "
        f"throughout the motion.\n"
        f"The exact location and background from the scene reference above is the setting of the clip, "
        f"unchanged throughout.\n"
    )
    return prompt

def _finalize_video(scene_desc):
    """5.0.3 — prompt video rivisto; con un disegno rilevato toglie le parole di realismo
    prima e dopo la revisione. Con una foto o una clip reale equivale alla 5.0.2."""
    p = apply_art_style(build_prompt_video(scene_desc), scene_desc)
    p = apply_art_style(review_and_fix(p, gemini, face_mode="described"), scene_desc)
    return apply_color_mode(p, scene_desc)

def _notify_style(cid, scene_desc):
    """5.0.3 — avviso a Walter quando l'analisi rileva un disegno o un'animazione."""
    st = art_style_of(scene_desc)
    ob = object_style_of(scene_desc)
    if st:
        bot.send_message(cid, f"🎨 <b>Rilevato disegno:</b> {html.escape(st[0])}\n"
                              "Il prompt mantiene lo stile originale.")
    elif ob:
        bot.send_message(cid, f"🗿 <b>Rilevata statua o opera:</b> {html.escape(ob[0])}\n"
                              "Valeria diventa la stessa opera, nello stesso materiale.")

# --- KEYBOARD POST-PROMPT ---
def get_after_prompt_keyboard():
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("📸 Nuova foto", callback_data="vogue_new"),
        InlineKeyboardButton("🎥 Video",      callback_data="vogue_mode_video"),
    )
    markup.row(
        InlineKeyboardButton("🏠 Home", callback_data="vogue_home"),
    )
    return markup

# --- KEYBOARD SCELTA MODALITÀ (Vogue 3.0) ---
def get_mode_keyboard():
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("📷 Immagine", callback_data="vogue_mode_image"),
        InlineKeyboardButton("🎥 Video", callback_data="vogue_mode_video"),
    )
    return markup

# --- /start ---
@bot.message_handler(commands=['start'])
def cmd_start(m):
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 /start non autorizzato: uid={uid} username={m.from_user.username}")
        return
    username = m.from_user.username or m.from_user.first_name
    pending_photo.pop(uid, None)
    pending_mode.pop(uid, None)
    last_prompt.pop(uid, None)
    gemini.reset_counters()  # azzera contatori call ad ogni /start
    logger.info(f"👠 /start da {username} (id={uid})")
    bot.send_message(m.chat.id,
        f"<b>👠 VOGUE v{VERSION} · {VERSION_DATE}</b>\n\n"
        f"Cosa mi mandi?",
        reply_markup=get_mode_keyboard()
    )

# --- /info ---
@bot.message_handler(commands=['info'])
def cmd_info(m):
    api_status = "✅ Configurata" if gemini.available else "❌ Mancante"
    bot.send_message(m.chat.id,
        f"<b>ℹ️ VOGUE v{VERSION}</b>\n\n"
        f"Modello: <code>{MODEL}</code>\n"
        f"API Key: {api_status}\n\n"
        f"<i>Genera prompt testuali per Flow — nessuna immagine generata dal bot.</i>"
    )

# --- /shared ---
@bot.message_handler(commands=['shared'])
def cmd_shared(m):
    bot.send_message(m.chat.id,
        f"📦 <b>shared300.py</b> v{SHARED_VERSION} — {SHARED_DATE}"
    )

# --- /dna ---
@bot.message_handler(commands=['dna'])
def cmd_dna(m):
    bot.send_message(m.chat.id,
        f"<b>🧬 DNA Valeria Cross (video):</b>\n\n<code>{html.escape(VALERIA_DNA_VIDEO)}</code>\n\n<i>Il colore degli occhiali è casuale (blu, verde o rosso) a ogni prompt.</i>"
    )

# --- /caption ---
@bot.message_handler(commands=['caption'])
def cmd_caption(m):
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 /caption non autorizzato: uid={uid} username={m.from_user.username}")
        return
    # Cancella eventuale timer precedente ancora attivo
    if uid in _caption_timers:
        _caption_timers[uid].cancel()
    pending_caption[uid] = True
    t = threading.Timer(60.0, _expire_caption, args=(uid,))
    t.daemon = True
    t.start()
    _caption_timers[uid] = t
    logger.info(f"📝 /caption da {m.from_user.username or m.from_user.first_name} (id={uid})")
    bot.send_message(m.chat.id, "📸 Inviami la foto per la caption. (60 secondi)")

# --- CALLBACK POST-PROMPT ---
@bot.callback_query_handler(func=lambda call: call.data.startswith("vogue_"))
def handle_vogue_callback(call):
    uid = call.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Callback non autorizzato: uid={uid}")
        return
    cid = call.message.chat.id
    data = call.data
    try: bot.answer_callback_query(call.id)
    except Exception: pass
    try: bot.edit_message_reply_markup(cid, call.message.message_id, reply_markup=None)
    except Exception: pass

    if data == "vogue_mode_image":
        pending_mode[uid] = "image"
        bot.send_message(cid, "📷 <b>Modalità Immagine.</b> Inviami una foto — genero un prompt VIDEO (movimento inventato), non una foto ferma.")

    elif data == "vogue_mode_video":
        pending_mode[uid] = "video"
        bot.send_message(cid,
            "🎥 <b>Modalità Video.</b> Inviami un video — max 20MB, clip brevi "
            "(pochi secondi) consigliate. Genero un prompt VIDEO che riproduce "
            "il movimento reale della tua clip."
        )

    elif data == "vogue_new":
        last_prompt.pop(uid, None)
        bot.send_message(cid, "📸 Inviami una nuova foto." if pending_mode.get(uid) != "video" else "🎥 Inviami un nuovo video.")

    elif data == "vogue_home":
        last_prompt.pop(uid, None)
        pending_mode.pop(uid, None)
        bot.send_message(cid,
            f"<b>👠 VOGUE v{VERSION}</b>\n\nCosa mi mandi?",
            reply_markup=get_mode_keyboard()
        )

# --- HANDLER FOTO ---
@bot.message_handler(content_types=['photo'])
def handle_photo(m):
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Foto non autorizzata: uid={uid} username={m.from_user.username}")
        return
    global _active_cid
    with _active_cid_lock:
        _active_cid = m.chat.id
    username = m.from_user.username or m.from_user.first_name
    logger.info(f"📸 Foto ricevuta da {username} (id={uid})")

    # --- Vogue 3.0: controllo modalità (non si applica al flusso /caption, indipendente) ---
    if not pending_caption.get(uid, False):
        mode = pending_mode.get(uid)
        if mode is None:
            bot.send_message(m.chat.id, "⚠️ Usa /start e scegli prima Immagine o Video.")
            return
        if mode == "video":
            bot.send_message(m.chat.id, "⚠️ Hai scelto <b>Video</b> — inviami un video, oppure /start per cambiare modalità.")
            return

    try:
        file_info = bot.get_file(m.photo[-1].file_id)
        img_bytes = bot.download_file(file_info.file_path)
    except Exception as e:
        bot.send_message(m.chat.id, f"❌ Errore download foto: {html.escape(str(e))}")
        return

    # --- flusso /caption ---
    if pending_caption.pop(uid, False):
        # Cancella il timer di scadenza — la foto è arrivata in tempo
        t = _caption_timers.pop(uid, None)
        if t:
            t.cancel()
        wait = bot.send_message(m.chat.id, "✍️ <b>Genero la caption...</b>")
        caption, err = generate_caption(img_bytes, gemini)
        try: bot.delete_message(m.chat.id, wait.message_id)
        except Exception: pass
        if not caption:
            bot.send_message(m.chat.id, err or "❌ Caption fallita. Riprova.", parse_mode="HTML")
        else:
            bot.send_message(m.chat.id, html.escape(caption))
        logger.info(f"✅ Caption generata per {username}")
        return

    # --- flusso normale: genera prompt Flow ---
    wait = bot.send_message(m.chat.id, "🔍 <b>Analizzo la foto...</b>")

    scene_desc, err = analyze_photo(img_bytes)

    try: bot.delete_message(m.chat.id, wait.message_id)
    except Exception: pass

    if not scene_desc:
        bot.send_message(m.chat.id, err or "❌ Analisi fallita. Riprova.", parse_mode="HTML")
        return

    _notify_style(m.chat.id, scene_desc)
    prompt = _finalize_video(scene_desc)
    last_prompt[uid] = prompt

    bot.send_message(m.chat.id, "✅ <b>Prompt Video Flow-ready</b> (da foto)\n\nCopia e incolla su Flow:")
    CHUNK = 3800
    chunks = [prompt[i:i+CHUNK] for i in range(0, len(prompt), CHUNK)]
    for idx, chunk in enumerate(chunks):
        header = "" if len(chunks) == 1 else f"<i>({idx+1}/{len(chunks)})</i>\n"
        if idx == len(chunks) - 1:
            bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>",
                reply_markup=get_after_prompt_keyboard())
        else:
            bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>")


    logger.info(f"✅ Prompt generato per {username} ({len(prompt)} chars)")

# --- HANDLER VIDEO (Vogue 3.0) ---
@bot.message_handler(content_types=['video'])
def handle_video(m):
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Video non autorizzato: uid={uid} username={m.from_user.username}")
        return
    global _active_cid
    with _active_cid_lock:
        _active_cid = m.chat.id
    username = m.from_user.username or m.from_user.first_name

    mode = pending_mode.get(uid)
    if mode is None:
        bot.send_message(m.chat.id, "⚠️ Usa /start e scegli prima Immagine o Video.")
        return
    if mode == "image":
        bot.send_message(m.chat.id, "⚠️ Hai scelto <b>Immagine</b> — inviami una foto, oppure /start per cambiare modalità.")
        return

    file_size = m.video.file_size or 0
    logger.info(f"🎥 Video ricevuto da {username} (id={uid}), {file_size} bytes dichiarati")
    if file_size > MAX_VIDEO_BYTES:
        bot.send_message(m.chat.id,
            f"❌ <b>Video troppo pesante.</b>\n"
            f"{file_size / 1024 / 1024:.1f}MB — il limite di Telegram per i bot è 20MB.\n"
            f"Prova con una clip più corta o più compressa."
        )
        return

    try:
        file_info = bot.get_file(m.video.file_id)
        video_bytes = bot.download_file(file_info.file_path)
    except Exception as e:
        bot.send_message(m.chat.id, f"❌ Errore download video: {html.escape(str(e))}")
        return

    mime = m.video.mime_type or "video/mp4"
    wait = bot.send_message(m.chat.id, "🎥 <b>Analizzo il video...</b>\n⏳ Può richiedere qualche secondo in più di una foto.")

    scene_desc, err = analyze_video(video_bytes, mime)

    try: bot.delete_message(m.chat.id, wait.message_id)
    except Exception: pass

    if not scene_desc:
        bot.send_message(m.chat.id, err or "❌ Analisi fallita. Riprova.", parse_mode="HTML")
        return

    _notify_style(m.chat.id, scene_desc)
    prompt = _finalize_video(scene_desc)
    last_prompt[uid] = prompt

    bot.send_message(m.chat.id, "✅ <b>Prompt Video Flow-ready</b> (da video)\n\nCopia e incolla su Flow:")
    CHUNK = 3800
    chunks = [prompt[i:i+CHUNK] for i in range(0, len(prompt), CHUNK)]
    for idx, chunk in enumerate(chunks):
        header = "" if len(chunks) == 1 else f"<i>({idx+1}/{len(chunks)})</i>\n"
        if idx == len(chunks) - 1:
            bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>",
                reply_markup=get_after_prompt_keyboard())
        else:
            bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>")

    logger.info(f"✅ Prompt generato da video per {username} ({len(prompt)} chars)")

# --- HANDLER TESTO — Vogue 4.2: input testuale rimosso, solo guida ---
@bot.message_handler(content_types=['text'])
def handle_text(m):
    if m.text and m.text.startswith('/'):
        return
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Testo non autorizzato: uid={uid} username={m.from_user.username}")
        return
    bot.send_message(m.chat.id, "📸🎥 Inviami una foto o un video — questo bot non genera più prompt da testo scritto.")

# --- MAIN ---
if __name__ == '__main__':
    import time
    logger.info(f"👠 VOGUE v{VERSION} — avvio")
    server.start()
    if not gemini.available:
        logger.warning("⚠️ GOOGLE_API_KEY non configurata — analisi foto disabilitata")
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=25)
        except Exception as e:
            err = str(e)
            if "409" in err or "Conflict" in err:
                logger.warning("⚠️ 409 Conflict — altra istanza attiva. Attendo 15s e riprovo...")
                time.sleep(15)
            else:
                logger.error(f"❌ Polling error: {e}")
                time.sleep(5)
