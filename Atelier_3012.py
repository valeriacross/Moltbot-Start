import os, telebot, html, threading, logging, time
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from shared300 import GeminiClient, HealthServer, is_allowed, analyze_scene, SHARED_VERSION, SHARED_DATE, MODEL
from shared300 import EDITORIAL_WRAPPER, build_valeria_identity, generate_caption, review_and_fix, body_art_clause, multi_subject_clause, has_multiple_figures, sheer_fabric_clause
from shared300 import art_style_of, object_style_of, art_style_clause, apply_art_style
from shared300 import VALERIA_HAIR_TEXT, apply_color_mode

# --- LOGGING ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- CONFIGURAZIONE ---
# CHANGELOG 3.0.5 (28/11/2026): SHEER FABRIC LOCK. Un abito di tulle trasparente usciva da Flow come
# tessuto beige opaco (NB lite) o champagne con pois crema (NB 2.1). Ora l'analisi (shared 3.0.3)
# descrive livello di trasparenza, colore della base senza pelle e parti opache; i tre prompt
# (singolo, mosaico, filtro) inseriscono sheer_fabric_clause() dopo il COLOR LOCK.
# CHANGELOG 2.0.8 (14/07/2026): fix 2.0.7 era incompleto — protetto solo
# un lato (anti-calvizie), non l'altro. Walter ha mostrato output Flow
# reali con capelli lunghi mossi oltre le spalle, in tutti e 4 gli scatti
# del mosaico: coerente, non casuale — con la calvizie bloccata dal
# negative prompt e nessuna protezione sul lato opposto, Flow è scivolato
# verso l'altro estremo. HAIR LOCK riscritto in tutte e 3 le funzioni con
# descrizione quantitativa ("short on the sides and back, nape and ears
# visible, ending well above the shoulders" invece del vago "short...
# Italian cut") + negative prompt esteso su ENTRAMBI i lati (bald/shaved
# head/buzzcut/receding hairline E long/shoulder-length/flowing/wavy long
# hair). Stesso scope di 2.0.7, solo Atelier.
# CHANGELOG 2.0.7 (13/07/2026): aggiunto "⚠️ HAIR LOCK — ABSOLUTE
# PRIORITY" + termini negative prompt (bald, shaved head, buzzcut,
# receding hairline, missing hair, hair loss) in tutte e 3 le funzioni
# di prompt-building (build_full_prompt, build_shooting_prompt single e
# mosaic) — stesso pattern già usato per BACKGROUND LOCK/OUTFIT DETAIL
# LOCK, rinforzo locale ad Atelier, non nello shared. Causa: Walter ha
# mostrato output Flow reali con testa completamente calva nonostante
# l'identità descriva "short silver-grey hair" — verificato che la
# descrizione capelli non aveva NESSUNA protezione da negative prompt in
# nessuna delle 3 funzioni (a differenza della barba, protetta sia da
# blocco MANDATORY nello shared sia da negative prompt locali qui).
# Scope volutamente limitato ad Atelier, come concordato — Vogue usa la
# stessa identity via shared ma non è stato toccato, decisione separata.
# CHANGELOG 2.0.6 (13/07/2026): ampliate le 4 liste di varietà nel ramo
# mosaic di build_shooting_prompt() (pose/framing/expression/angle, righe
# ~592-600) — da 4 opzioni ciascuna (una con "etc." vago) a 10-12 opzioni
# concrete. Causa segnalata da Walter con prompt ed esempi reali: con solo
# 4 opzioni per categoria e 4 scatti richiesti, Flow produceva spesso
# scatti quasi identici tra loro per scarsità di combinazioni disponibili.
# Nessun'altra modifica — il ramo single non ha queste liste (un solo
# scatto, non serve enumerare varietà).
# CHANGELOG 2.0.5 (13/07/2026): stringa modello in /info allineata al
# motore reale — "gemini-3-flash-preview" → "gemini-3.5-flash" (inline,
# riga cmd_info). Era rimasta disallineata dal passaggio a gemini-3.5-flash
# fatto in shared 2.3.16 (04/07). Nessun'altra modifica.
# CHANGELOG 2.0.1 (21/06/2026 → 25/06/2026):
# - Rimossi 📐 ratio e 🔢 conteggio dall'header del prompt (filtri singoli)
# - Rimossa riga FORMAT: {ratio} dal corpo del prompt in build_full_prompt()
# - Rimossi ratio e count da user_settings, firma build_full_prompt,
#   tutti i reset e dal /help — erano dead state dopo le due rimozioni sopra
# - Rimosso FACE IDENTITY LOCK duplicato hardcoded nella scene di riviera_60
#   (già coperto da build_valeria_identity() iniettato in build_full_prompt)
# CHANGELOG 2.0.4 (08/07/2026): build_full_prompt() e build_shooting_prompt()
# (entrambi i rami) ora inseriscono body_art_clause(outfit_description) dopo
# OUTFIT DETAIL LOCK — la clausola "BODY ART EXCEPTION" (shared 2.3.17,
# prima dentro build_valeria_identity()) compariva in OGNI prompt anche con
# BODY ART: None, testo condizionale inerte nel caso comune. Ora compare
# solo se analyze_scene() ha davvero trovato body art nella foto. Nessuna
# modifica al blocco identità/DNA in sé né alla logica OUTFIT DETAIL LOCK
# (2.0.3). Vedi C_shared100.py 2.3.18 e HANDOFF sezione 2decies.
# CHANGELOG 2.0.3 (07/07/2026):
# - Aggiunto blocco "⚠️ OUTFIT DETAIL LOCK — ABSOLUTE PRIORITY" in
#   build_full_prompt() e in entrambi i rami (single/mosaic) di
#   build_shooting_prompt(), subito dopo il COLOR LOCK esistente. Motivo:
#   outfit molto elaborati (filigrana, gemme, ricami densi) venivano
#   riprodotti semplificati/appiattiti — la fedeltà colore era già
#   rinforzata con priorità assoluta, quella della complessità
#   ornamentale no. Estesi anche i relativi NEGATIVE PROMPT con termini
#   che penalizzano outfit semplificati/generici. Passo 1 di 2 concordato
#   con Walter — passo 2 (tatuaggi/body paint, tocca C_shared100.py e
#   quindi tutti i bot) rimandato a dopo verifica pratica di questo primo
#   step con nuove prove sulla stessa immagine di riferimento.
# CHANGELOG 2.0.2 (25/06/2026):
# - build_shooting_prompt() (mode=single e mosaic): "Outfit" ora condizionale
#   (se OUTFIT: None, Flow non inventa vestiti dalla palette cromatica);
#   aggiunto "Props and physical interactions" nel blocco "What MUST remain
#   identical" — prop (es. ghiaccio) coerenti in tutti e 4 gli scatti;
#   aggiunto negative prompt "clothing added where none exists, garments
#   invented from color palette"
# CHANGELOG 2.0.0 (20/06/2026): fix #5 — _process() ora avvolto in try/except.
# CHANGELOG 2.5.4 (26/07/2026): il fix 2.5.3 aveva tolto solo "extreme
# close-up on face" dalla lista "Framing options" (mosaico 4 scatti) — non
# sufficiente. Walter ha mostrato 5 mosaici generati con la 2.5.3 attiva,
# in OGNI mosaico almeno uno scatto (in due casi due su quattro) resta un
# primo piano stretto sul volto, nonostante l'opzione esplicita fosse
# stata rimossa. Causa: "close-up bust" era rimasta nella stessa lista —
# framing quasi indistinguibile da quello tolto, e con IDENTITY LOCK che
# dedica più testo a volto/barba/occhiali di qualsiasi altro elemento del
# prompt, il modello sembra sovra-pescarla rispetto alle altre opzioni
# (dovrebbe uscire ~1/4 per media statistica, usciva in quasi tutti e 5 i
# mosaici mostrati). Rimossa anche questa. Non verificato se altre opzioni
# rimaste (es. "medium shot from the waist up") producano lo stesso
# effetto — nessuna segnalata finora, non toccate preventivamente.
# Non ancora testato in produzione.
# CHANGELOG 2.5.3 (25/07/2026): rimossa l'opzione "extreme close-up on
# face" dalla lista "Framing options" del task mosaico a 4 scatti (unica
# occorrenza nel file — la lista esiste solo nel ramo mosaico di
# build_shooting_prompt, il ramo single-shot non ce l'ha). Su richiesta
# esplicita di Walter, nessun altro dettaglio fornito sul motivo — nessuna
# altra modifica.
# CHANGELOG 2.5.2 (25/07/2026): "⚠️ CRITICAL — BACKGROUND LOCK" (entrambi
# i rami di build_shooting_prompt, single e mosaico) imponeva solo che lo
# sfondo restasse identico tra i 4 scatti — nessuna istruzione di densità
# rispetto alla scena originale, a differenza di OUTFIT DETAIL LOCK che
# esplicitamente dice "same density and placement as described... full
# ornamental complexity reproduced completely". Causa reale trovata a
# monte, in shared 2.4.2: il campo BACKGROUND di _ANALYZE_PROMPT era
# l'unico senza richiesta di enumerazione oggetto-per-oggetto, quindi
# l'analisi di una foto con sfondo denso (decine di orologi/lanterne/
# porcellane sospese a più profondità) veniva compressa in poche frasi di
# categoria — nessun lock qui può recuperare un dettaglio mai catturato
# nel testo a monte. Aggiunta comunque la stessa clausola di densità già
# usata in OUTFIT DETAIL LOCK, per coerenza e per non perdere ulteriore
# fedeltà anche con un'analisi migliore. Fix in due parti, stesso giorno:
# shared 2.4.2 (causa principale, analisi) + questo (rinforzo lato
# generazione). Non ancora testato in produzione.
# CHANGELOG 2.5.1 (25/07/2026): i 3 blocchi "⚠️ IDENTITY LOCK" locali
# (build_full_prompt, build_shooting_prompt singolo e mosaico) dicevano
# "tortoiseshell glasses always present, exactly as described above" —
# stessa contraddizione già corretta in shared 2.4.1 il giorno prima: la
# foto di riferimento reale che Walter allega al prompt in Flow mostra
# occhiali rotondi/spessi/scuri, non ottagonali/sottili/tartarugato. "As
# described above" faceva riferimento a VALERIA_FACE (shared), già
# corretta — ma qui il testo "tortoiseshell" era hardcoded di nuovo,
# localmente, indipendente da shared, quindi il conflitto restava anche
# dopo il fix di shared. Sostituito nei 3 punti con lo stesso rimando
# esplicito alla foto usato in shared: "eyeglasses always present, exactly
# as shown in the attached reference photo". Non toccato il resto del
# blocco IDENTITY LOCK (età, barba lunghezza — nessuna cifra hardcoded lì,
# solo "full silver-grey beard", nessuna contraddizione accertata) né HAIR
# LOCK (blocco separato, non in discussione in questa sessione). Vedi
# HANDOFF, TODO segnato il 21/07 dopo il fix di shared 2.4.1.
# CHANGELOG 2.5.0 (17/07/2026): cambio di motore, non un patch — versione
# alzata di conseguenza su richiesta esplicita di Walter (da 2.0.9/2.0.10
# a 2.5.0), non un incremento di patch.
# Verificato sulla documentazione ufficiale Google Cloud (prompting guide
# Nano Banana) che il modello dietro Flow NON ha un campo negativePrompt
# indipendente — architettura multimodale end-to-end, non diffusion con
# sottrazione vettoriale come Stable Diffusion/Midjourney/Imagen. La guida
# ufficiale raccomanda esplicitamente "positive framing, not negative"
# come principio di prodotto, non solo stilistico. Causa scatenante:
# Walter ha mostrato un mosaico con 2 scatti su 4 ancora calvi nonostante
# HAIR LOCK v2.0.8 (con negative prompt esteso) — la calvizie ha continuato
# a ripresentarsi perché il meccanismo "NEGATIVE PROMPT: bald, shaved
# head..." non ha mai avuto l'enforcement che il nome suggerisce su questo
# modello specifico.
# Rimossi TUTTI i blocchi "**NEGATIVE PROMPT:**"/"**⚠️ NEGATIVE PROMPT...**"
# nelle 3 funzioni (build_full_prompt, build_shooting_prompt single e
# mosaic), più due residui non legati al DNA (lens-distortion guard nel
# filtro selfie, "no fish-eye/never waxy"). Riscritti in positivo puro:
# COLOR LOCK, OUTFIT DETAIL LOCK, HAIR LOCK, BACKGROUND LOCK, la clausola
# outfit-assente. Aggiunto un nuovo blocco locale "⚠️ IDENTITY LOCK"
# (barba/occhiali/corpo, positivo) in tutte e 3 le funzioni.
# ESTESO anche allo shared (2.4.0, stessa sessione, su richiesta esplicita
# di Walter — "perché non hai toccato shared quando l'impianto del DNA è
# principalmente lì"): VALERIA_FACE e VALERIA_BODY_STRONG/SAFE riscritte in
# positivo puro, VALERIA_NEGATIVE eliminata, review_and_fix() non reinietta
# più negative prompt. Import morto di VALERIA_NEGATIVE (mai usata nel
# corpo del file) rimosso di conseguenza. Non elimina la varianza — Flow
# resta non deterministico — ma allinea l'approccio a quanto Google stessa
# dice funzionare meglio su questo modello specifico.
# CHANGELOG 2.6.0 (01/08/2026): supporto foto di riferimento con 2+ soggetti
# distinti (m+f, m+m, f+f...) su richiesta di Walter — rilevamento
# automatico, non un comando. Import multi_subject_clause() da shared
# (2.4.9) e inserito nei 3 punti dove si assembla il prompt finale
# (build_full_prompt, build_shooting_prompt mode single e mosaico), subito
# dopo body_art_clause() — stesso pattern, nessun impatto se la foto ha una
# sola persona. Il rilevamento/analisi (campo FIGURES, outfit per figura)
# vive interamente in _ANALYZE_PROMPT (shared) — Atelier non tocca la
# logica di analisi, solo l'inserimento del blocco nel prompt finale. Non
# ancora testato in produzione. Bump di MINOR (2.5.4 → 2.6.0), non patch:
# nuova capacità aggiunta al bot, non un fix — file rinominato di
# conseguenza in Atelier_260.py (Walter ha corretto un errore di Claude che
# aveva lasciato lo stesso nome file con solo il changelog interno
# aggiornato, in violazione della regola "mai stesso nome qualsiasi sia la
# modifica").
# CHANGELOG 2.6.1 (01/08/2026): Walter ha testato in produzione il
# multi-soggetto di 2.6.0: modalità singola ok (paragonabile a Vogue), il
# MOSAICO no — figura secondaria con volto reale invece di Valeria.
# Corretta la riga "Subject identity (face, hair, beard, glasses — ZERO
# drift)" nel checklist "What stays identical across all 4 shots" (SOLO
# mosaico — la riga equivalente in modalità singola non è stata toccata,
# già confermata funzionante) per menzionare esplicitamente che l'identità
# vale per OGNI figura quando ce ne sono più di una, non solo una. Fix di
# parte 1 in shared (2.4.10, vedi changelog lì): VALERIA_MULTI_SUBJECT_LOCK
# riscritto per essere esplicito quanto gli altri LOCK. Bump di PATCH
# (2.6.0 → 2.6.1), non minor: fix mirato su un problema osservato, non una
# nuova capacità — file rinominato in Atelier_261.py. Non ancora testato in
# produzione.
# CHANGELOG 2.6.2 (03/08/2026): Walter ha notato che la riga "Subject
# identity" del checklist mosaico (2.6.1) era statica — restava con la
# parentesi "if multiple figures are present..." anche quando FIGURES
# rileva una sola persona, testo morto in quel caso. Resa condizionale
# tramite has_multiple_figures() (shared 2.4.11) — con una sola figura
# torna alla riga originale senza la parentesi. Bump di PATCH (2.6.1 →
# 2.6.2), non minor: fix mirato, non una nuova capacità — file rinominato
# in Atelier_262.py. Non ancora testato in produzione.
# CHANGELOG 2.7.0 (03/08/2026): mostrata nell'header del prompt shooting
# editorial l'indicazione del fallback MODEL_LITE, se scattato durante
# analisi o review_and_fix — 503 ("riprova tra poco, potrebbe tornare su
# flash") vs 429 ("resta così fino alle 08:00", quota esaurita per la
# giornata). Usa GeminiClient.last_fallback_code/reset_fallback() (shared
# 2.4.12) — reset() chiamato a inizio richiesta, prima di
# describe_outfit_from_image(), così l'informazione riflette sia
# l'eventuale fallback in analisi sia quello in review_and_fix. Bump di
# MINOR (2.6.2 → 2.7.0), non patch: nuova funzionalità visibile
# all'utente, non un fix — file rinominato in Atelier_270.py. Non ancora
# testato in produzione.
# CHANGELOG 2.7.1 (26/09/2026): aggiornata la stringa modello in /info a
# "gemini-3.8-flash" (solo display) — il modello reale viene da shared
# (MODEL, aggiornato in 2.4.14). Nessuna modifica funzionale.
# CHANGELOG 2.7.2 (01/10/2026): Walter ha notato la nota "⚠️ 503 overload →
# lite" solo su Shooting Editorial e ha chiesto conferma — la nota esisteva
# già in gemini.last_fallback_code per OGNI filtro (reset_fallback() a
# inizio richiesta, riga invariata), ma solo il ramo shooting la leggeva e
# mostrava in header. Yacht/Surf e gli altri filtri andavano in fallback
# altrettanto spesso (confermato da log reale del 01/10), semplicemente in
# silenzio. Stessa identica nota ora aggiunta anche al ramo is_dual (Yacht,
# Surf, Selfie Spiaggia, Beach Club, Spiaggia Editoriale, Letto) e al ramo
# filtro semplice (Canvas Swimsuit, Riviera '60, Pool Party) — stesso testo,
# stessa logica 503/429/transient, nessuna nuova costante. Bump di PATCH
# (2.7.1 → 2.7.2): coerenza di un messaggio già esistente, non una nuova
# funzionalità — file rinominato in Atelier_272.py. Non ancora testato in
# produzione.
# CHANGELOG 2.8.0 (23/10/2026): nuovo comando /volto — alterna per utente tra
# due modalità di identità del volto. "foto" (DEFAULT, comportamento di
# sempre): il prompt rimanda alla foto reale allegata in Flow. "testo": il
# prompt descrive il volto per intero (shared 2.4.18, VALERIA_FACE_TEXT) e si
# incolla in Flow SENZA allegare la foto — per le scene in cui Flow blocca la
# generazione quando c'è la foto reale. Nuova capacità, bump di MINOR
# (2.7.2 → 2.8.0), file rinominato in Atelier_280.py (aggiornare il Run
# command su Koyeb). Dettagli:
#  - /volto testo | /volto foto | /volto (mostra lo stato). Stato in memoria
#    per utente (user_face_mode), NON azzerato da /start; si perde al riavvio
#    del servizio e torna a "foto" — per questo, in modalità testo,
#    l'header di ogni prompt mostra "🧑 volto: testo".
#  - I tre blocchi locali IDENTITY LOCK + HAIR LOCK (build_full_prompt e i
#    due rami di build_shooting_prompt) sono ora generati da UNA funzione,
#    _face_locks(face_mode, scope), invece di tre copie a mano (lezione #17/
#    #23). In modalità foto producono ESATTAMENTE lo stesso testo di 2.7.2
#    (verificato a runtime su ogni filtro, safe/non-safe, single/mosaic).
#    In modalità testo rimandano al volto descritto sopra e usano
#    VALERIA_HAIR_TEXT (shared) al posto dei capelli corti "Italian crop".
#  - build_valeria_identity() e review_and_fix() ricevono face_mode.
#  - Scope: solo Atelier + shared. Vogue/Surprise/Filtro/Architect invariati.
# Non ancora testato in produzione.
# CHANGELOG 2.8.4 (23/11/2026): etichetta del messaggio "Key N · call #M" corretta.
# Il numero M non è il contatore della chiave N: è il TOTALE delle chiamate API fatte
# con tutte le chiavi dall'ultimo azzeramento (08:00 Lisbona, /start o riavvio),
# retry e modelli di riserva compresi (così lo calcola shared: _total_calls).
# Ora il messaggio dice "call totali". Nessun altro cambiamento: prompt, logica e
# shared invariati. Non ancora testato in produzione.
# CHANGELOG 2.8.3 (13/11/2026): escape HTML dei testi che finiscono in un messaggio
# Telegram con parse_mode HTML (il bot lo usa di default). Prima una caption
# generata da Gemini con "<" o "&" (per esempio "I <3 this look") faceva rispondere
# 400 "can't parse entities" a Telegram: il messaggio "Genero la caption..." era già
# stato cancellato e l'utente non riceveva niente. Stesso problema nel messaggio
# "Eccezione: ..." di describe_outfit_from_image(). Ora la caption e il testo
# dell'eccezione passano da html.escape(). Il testo dei prompt NON cambia: verificato
# a runtime che tutti i prompt costruibili sono identici carattere per carattere a
# quelli della 2.8.2. Cambiamenti correlati in shared 2.4.21 (controllo di
# review_and_fix, classificazione errori Gemini). Richiesto da Walter il 13/11 con
# salto esplicito della regola "una modifica al giorno per bot". Non ancora testato
# in produzione. Rollback: ripristinare Atelier_282.py.
# CHANGELOG 2.8.2 (13/11/2026): RIMOSSO il comando /volto (richiesta di Walter,
# 13/11: non lo usa — il flusso reale è prompt dal bot con un volto femminile
# preso dal web, incollato in Flow con la foto del suo volto, e se Flow la
# rifiuta si riprova senza foto con volto generico; rigenerare il prompt in
# "modalità testo" per quel secondo tentativo non vale lo step in più).
# Il prompt resta SEMPRE in modalità foto (rimando alla foto allegata),
# esattamente come in 2.7.2. Rimossi: handler cmd_volto, stato user_face_mode,
# righe /volto in /help e /info, nota "🧑 volto: testo" negli header, e il
# passaggio di face_mode da _process(). Restano DORMIENTI e non raggiungibili
# da Telegram, con default "photo": _face_locks() (fonte unica dei blocchi
# IDENTITY LOCK + HAIR LOCK, utile per non tornare a tre copie a mano) con il
# suo ramo "text", il parametro face_mode di build_full_prompt/build_shooting_
# prompt, e le costanti VALERIA_FACE_TEXT/HAIR/GLASSES in shared 2.4.18+.
# Verificato a runtime: tutti i prompt costruibili da Atelier 2.8.2 sono
# identici carattere per carattere a quelli di Atelier 2.8.1 (revisione del 12/11) in modalità
# foto. Richiede shared >= 2.4.18 (import di VALERIA_HAIR_TEXT
# e parametro face_mode). Patch: nessuna nuova capacità. Non ancora testato in
# produzione. Rollback: ripristinare Atelier_281.py dalla cronologia Git (commit 07f0fdd).
# CHANGELOG 2.8.1 (12/11/2026): revisione del codice su richiesta di Walter. Il DNA
# di Valeria non è stato toccato.
#  - /shared non rispondeva mai: il gestore del testo (registrato prima) riceveva
#    anche i comandi e li scartava. /shared ora è registrato prima del gestore testo.
#  - /start con un filtro già attivo azzerava la modalità a "singola" pur dicendo
#    "invia una foto": chi aveva scelto Mosaico riceveva un prompt singolo senza
#    saperlo. Ora la modalità resta quella scelta ed è mostrata nel messaggio.
#  - _face_locks(): nei filtri body_safe (Selfie Spiaggia, Spiaggia Editoriale,
#    Yacht, Surf) diceva "full bust described above", in contraddizione con
#    VALERIA_BODY_SAFE. Ora rimanda alla silhouette morbida descritta sopra.
#  - Filtro Riviera '60: tolta la riga residua "Instagram filter appearance,
#    contemporary aesthetic." — era la coda del vecchio NEGATIVE e ora si leggeva
#    come richiesta, l'opposto di quello che il filtro vuole.
#  - Filtri normali in modalità Mosaico: IDENTITY LOCK e HAIR LOCK usano la
#    versione "in every shot / across all 4 shots" (prima sempre quella singola).
#  - /info: modello letto da shared (MODEL).
#  - Rimosso codice mai usato: _to_jpeg(), generate_caption_from_image(),
#    generate_caption_from_prompt(), get_shooting_mode_keyboard(),
#    get_loop_keyboard() e i callback loop_*, shooting_menu, shooting_new,
#    cabina_newprompt, alias shooting_single/shooting_mosaic, CaptionGenerator e
#    import inutilizzati (PIL, io, genai_types, VALERIA_FACE/BODY_*/WATERMARK/DNA).
# CHANGELOG 3.0.0 (23/11/2026): salto di versione maggiore su richiesta di Walter, insieme al
# cambio di nome di tutti i file. Il comportamento dei prompt non cambia.
#   1) Il modulo comune si chiama ora shared300.py (era C_shared100.py): import aggiornati.
#   2) /start mostra la data di produzione accanto alla versione: nuova costante
#   VERSION_DATE, da aggiornare a ogni nuova versione (data da `date`).
# CHANGELOG 3.0.1 (23/11/2026): la data di produzione mancava nel /start di Atelier quando non c'è
# un filtro attivo (il caso dopo ogni riavvio): nella 3.0.0 era stata aggiunta solo al ramo con filtro
# attivo e a /info. Ora c'è in tutti i rami del /start. Nessun altro cambiamento.
# CHANGELOG 3.0.2 (23/11/2026): tutti i filtri usano ora lo stesso corpo di Shooting Editorial
# (VALERIA_BODY_STRONG: D-cup, fianchi larghi). Su richiesta di Walter: Yacht generava un corpo
# maschile e senza le forme di Valeria. Causa trovata nel codice: quattro filtri (Selfie Spiaggia,
# Spiaggia Editoriale, Yacht, Surf) avevano body_safe=True e quindi VALERIA_BODY_SAFE, una
# descrizione più morbida senza seno ne fianchi larghi, mentre Shooting Editorial usa STRONG.
# Tolto il flag dai quattro filtri e tolto il meccanismo safe da build_full_prompt() e
# _face_locks() (non serviva più). Nessun cambio ai testi delle scene. VALERIA_BODY_SAFE resta
# in shared ma Atelier non lo usa più. Rollback: ripristinare Atelier_301.py da Git.
# CHANGELOG 3.0.4 (27/11/2026, sera): volto reale a confronto con le immagini di Flow (shared 3.0.2).
# Il volto in modalità foto ora contiene, solo come riserva se la foto non è allegata, gli occhiali
# panto di Walter in blu, verde o rosso a caso a ogni prompt (build_valeria_identity()); barba
# "neatly trimmed natural beard" e capelli fino alla nuca vengono da shared. Il blocco IDENTITY LOCK
# a testo non nomina più un colore. Il resto non cambia. Rollback: Atelier_303.py da Git.
# CHANGELOG 3.0.3 (27/11/2026): corpo tonico e capelli allineati, su richiesta di Walter (vedi shared
# 3.0.1). _face_locks(): il corpo è "slanciato e sodo" (clessidra, seno pieno, addome piatto e
# sodo, braccia e gambe tonici); il blocco HAIR LOCK usa VALERIA_HAIR_TEXT in modalità foto come
# in modalità testo (prima "Italian crop" corto con nuca visibile, in contrasto con i capelli
# attuali); la barba è "silver-white" e gli occhiali del volto a testo "thin blue-framed". Nelle
# scene "Letto" la frase sul corpo include la costruzione snella e tonica. Il testo delle altre
# scene non cambia. Rollback: Atelier_302.py da Git.
# CHANGELOG 3.0.6 (28/11/2026): disegni, su richiesta di Walter (vedi shared 3.0.4). L'analisi passa
# detect_style=True: se l'immagine è un disegno (cartoon, animazione, anime, fumetto, pittura, 3D,
# videogioco, scarabocchio) tutti i filtri e Shooting Editorial ricevono l'ART STYLE LOCK dopo il
# COLOR LOCK e apply_art_style() sostituisce le parole di realismo prima e dopo review_and_fix().
# Il bot avvisa con "🎨 Rilevato disegno". Con una foto il prompt è identico alla 3.0.5.
# Rollback: Atelier_305.py da Git.
# CHANGELOG 3.0.7 (08/12/2026): tolto il volto a testo, su richiesta di Walter (shared 3.0.5).
# _face_locks(scope) non ha più il parametro face_mode né il ramo "text"; build_full_prompt() e
# build_shooting_prompt() non hanno più face_mode. Era codice dormiente dalla 2.8.2 (13/11, /volto
# rimosso). 170 prompt identici alla 3.0.6, verificato a runtime. Gira con shared 3.0.4 e 3.0.5.
# Rollback: Atelier_306.py da Git, ma solo insieme a shared 3.0.4 (la 3.0.6 passa face_mode, che
# shared 3.0.5 non accetta più).
# CHANGELOG 3.0.8 (08/12/2026): coppa C e statue/opere, su richiesta di Walter (vedi shared 3.0.6).
# Nelle 2 scene con il vestito adattato al corpo "D-cup bust" diventa "C-cup bust"; nel blocco
# IDENTITY LOCK "full bust" diventa "natural C-cup bust". Se l'analisi rileva un oggetto (statua,
# manichino, cera, bambola, quadro in un ambiente reale) il bot avvisa con "🗿 Rilevata statua o
# opera" e art_style_clause() aggiunge l'ARTWORK OBJECT LOCK; il resto del prompt non cambia.
# Gira solo con shared 3.0.6 (importa object_style_of). Rollback: Atelier_307.py da Git, che gira
# anche con shared 3.0.6.
# CHANGELOG 3.0.9 (09/12/2026): corpo di nuovo femminile, su richiesta di Walter (vedi shared 3.0.7).
# Nel blocco IDENTITY LOCK e nelle 2 scene con il vestito adattato al corpo "slim, firm, toned build"
# e "slim toned build" diventano "slim, firm feminine build". Gira con shared 3.0.6 e 3.0.7.
# Rollback: Atelier_308.py da Git.
# CHANGELOG 3.0.11 (10/12/2026): volto aggiornato dalle foto reali di Walter (vedi shared 3.0.9).
# Nel blocco IDENTITY LOCK la barba è "grey-white beard" (era "neatly trimmed grey beard"); capelli,
# occhiali e volto arrivano da shared. Rollback: Atelier_3010.py da Git.
# CHANGELOG 3.0.10 (09/12/2026): coppa D, su richiesta di Walter (vedi shared 3.0.8). Nel blocco
# IDENTITY LOCK e nelle 2 scene con il vestito adattato al corpo "C-cup bust" diventa "D-cup bust".
# Nessun'altra modifica. Gira con shared 3.0.7 e 3.0.8. Rollback: Atelier_309.py da Git.
# CHANGELOG 3.0.12 (15/12/2026): Shooting Editorial rispetta i riferimenti in bianco e nero (shared 3.0.10).
VERSION = "3.0.12"
VERSION_DATE = "15/12/2026"
TOKEN   = os.environ.get("TELEGRAM_TOKEN_CLOSET")

# GeminiClient da C_shared100 v2.2.0 — gestisce nativamente la rotation
# multi-chiave (GOOGLE_API_KEY / _2 / _3) su errore 429/quota esaurita.
gemini  = GeminiClient()
server  = HealthServer("ATELIER", VERSION)

# Notifica cambio API key — invia messaggio all'utente attivo
_active_cid: int | None = None

# call_count = totale di TUTTE le chiavi (shared: _total_calls), non della chiave key_num.
def _notify_key_use(key_num: int, call_count: int):
    if _active_cid:
        try:
            bot.send_message(_active_cid, f"🔑 <b>Key {key_num}</b> · call totali #{call_count}", parse_mode="HTML")
        except Exception:
            pass

gemini.on_key_use(_notify_key_use)

bot      = telebot.TeleBot(TOKEN, parse_mode="HTML")
executor = ThreadPoolExecutor(max_workers=4)

logger.info(f"✦ ATELIER v{VERSION} — inizializzazione in corso...")


# VALERIA_BODY_STRONG e VALERIA_BODY_SAFE importate da C_shared100.py — non ridefinire qui.

# --- FILTRI ---
# Ogni filtro: label, emoji, descrizione scena, is_dual (2-in-1), varianti se dual
FILTERS = {
    "bikini_canvas": {
        "label": "🎨 Canvas Swimsuit",
        "is_dual": False,
        "scene": (
            "**Scene:**\n"
            "High-fashion editorial photograph. Professional studio or luxury exterior setting. "
            "Statuesque, confident pose. Technical focus on the garment as wearable art.\n\n"
            "**Outfit:**\n"
            "The subject wears a single-piece couture swimsuit whose fabric is a direct artistic transposition "
            "of the provided reference image — a canvas, painting, natural landscape, or artistic photograph. "
            "The entire surface of the garment reproduces the visual texture, color palette, tonal gradients "
            "and compositional elements of the reference as a high-resolution printed fabric. "
            "The swimsuit is elegant and sculptural: deep plunging neckline, "
            "metallic structural inserts at the waist and sides (gold or silver depending on color palette), "
            "clean architectural cut lines that follow and enhance the body silhouette. "
            "The garment is a complete one-piece — no separate parts, no strings, full coverage of the torso. "
            "Fabric finish: matte for organic/natural references, satin or metallic sheen for geometric or abstract ones.\n\n"
            "**Framing:**\n"
            "Editorial fashion, three-quarter or full body. Slight lateral angle to show garment volume. "
            "Setting: luxury beach club terrace, white concrete architecture, or neutral studio with dramatic directional light. "
            "Natural or cinematic lighting that enhances fabric texture and metallic inserts. "
            "Sharp subject, softly blurred background.\n"
        ),
    },
    "selfie_spiaggia": {
        "label": "🤳 Selfie Spiaggia",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Pieno Sole",
                "scene": (
                    "**Scene:**\n"
                    "True first-person selfie, dynamic and immersive. Camera perspective MUST be that of the subject taking the photo alone. "
                    "The phone is NOT visible, but the arm holding it MUST appear in the image, extended toward the camera with the hand suggesting the grip (like an arm-extended selfie). "
                    "Lateral selfie angle, subject lying on their side on granular sand, propped on elbow or hand, body slightly rotated toward camera. "
                    "The horizon and clear sea must be clearly visible in the background with depth effect. "
                    "Full body framing, showing the person entirely from feet to face so the swimwear is completely visible. "
                    "A colorful towel (no complex patterns) under the body. No chairs, deck chairs or foreign objects.\n\n"
                    "**Lighting:** Full midday sun, clear sky, bright natural light, sharp shadows.\n\n"
                    "**Expression:** Authentic, calm and relaxed facial expression, natural smile involving the eyes and small expression wrinkles.\n\n"
                    "**Technical:** 8K ultra-realistic, simulated 50mm focal length, natural undistorted facial proportions. "
                    "f/2.8, ISO 200, 1/160s, creamy bokeh, glossy hyper-detailed finish with realistic skin texture.\n\n"
                ),
            },
            {
                "name": "🌅 Golden Hour",
                "scene": (
                    "**Scene:**\n"
                    "High-fashion beach editorial portrait at golden hour. "
                    "First-person perspective selfie — arm extended toward camera, hand suggesting grip, phone not visible. "
                    "Subject seated on granular sand on a colorful beach towel, body turned slightly toward camera, relaxed editorial pose. "
                    "Clear sea horizon visible in background. Full body editorial framing, swimwear fully visible.\n\n"
                    "**Lighting:** Golden hour, warm amber-gold directional light, long soft shadows, elegant rim light sculpting the silhouette.\n\n"
                    "**Expression:** Calm, confident, natural smile.\n\n"
                    "**Technical:** 8K editorial photography, 50mm equivalent, f/2.8, natural bokeh, "
                    "glossy high-fashion finish. No perspective distortion.\n\n"
                ),
            },
        ],
    },
    "letto": {
        "label": "🛌 Letto",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Giorno",
                "scene": (
                    "**Scene:**\n"
                    "Hyperrealistic full-body portrait of the subject lying on a bed in a relaxed pose: "
                    "head on pillow, body stretched diagonally on mattress, torso slightly rotated toward camera, "
                    "one hand resting beside the face, the other along the hip. Legs extended and naturally crossed, "
                    "emphasizing hip and torso line.\n\n"
                    "**Setting:** Bed with white, soft, slightly rumpled sheets. "
                    "Warm natural light entering from a large window (left side), creating golden reflections and soft shadows on skin and fabrics. "
                    "Neutral background, minimal bright room.\n\n"
                    "**Outfit:** Faithfully reproduce the exact garment from the reference photo provided: same model, same colors, same central decoration, "
                    "same fabric details, adapted to body proportions (D-cup bust, hourglass figure, slim, firm feminine build) without changing design or color.\n\n"
                    "**Style:** Soft but directional lights: warm highlights on body high points (shoulders, bust, abdomen, thighs), "
                    "soft shadows in sheet folds. Luminous and natural skin. Intimate, sophisticated, photographic atmosphere, zero vulgarity.\n\n"
                ),
            },
            {
                "name": "🌙 Notte",
                "scene": (
                    "**Scene:**\n"
                    "Hyperrealistic full-body portrait of the subject lying supine on a modern luxury bed, "
                    "completely resting on the mattress. Head on a white cylindrical pillow. "
                    "Arms raised above the head in a relaxed, elegant pose. Legs open toward the lower corners of the frame. "
                    "Full body framing.\n\n"
                    "**Setting:** Nocturnal interior: modern and refined bedroom, contemporary design, quality materials. "
                    "Soft diffused lighting with warm nocturnal ambient light, accent lamps creating an intimate, elegant and cinematic atmosphere. "
                    "Soft shadows, controlled contrast, natural and realistic skin rendering.\n\n"
                    "**Outfit:** Faithfully reproduce the exact garment from the reference photo provided: same model, same colors, same central decoration, "
                    "same fabric details, adapted to body proportions (D-cup bust, hourglass figure, slim, firm feminine build) without changing design or color.\n\n"
                    "**Technical:** f/2.8, ISO 200, 1/160s, 85mm, soft cinematic depth of field, natural bokeh, warm diffused light, "
                    "ultra-detailed glossy finish, neutral color calibration, ultra-realistic 8K.\n\n"
                ),
            },
        ],
    },
    "spiaggia_editoriale": {
        "label": "🌅 Spiaggia Editoriale",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Pieno Sole",
                "scene": (
                    "**Scene:**\n"
                    "High-fashion editorial beach portrait. Exclusive luxury beach location — "
                    "pristine white sand, crystal turquoise water, clear blue sky. "
                    "The subject stands at the shoreline, waves gently lapping at their feet, "
                    "body turned three-quarters toward camera with confident editorial posture.\n\n"
                    "**Lighting:** Full midday sun, brilliant natural light, sharp shadows, warm golden tones. Light reflecting off the sea surface creating subtle shimmer on skin.\n\n"
                    "**Outfit:** High-end luxury swimwear or beach couture outfit "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Full body editorial, 85mm perspective, shallow depth of field, "
                    "ocean bokeh background. Cinematic color grade, vivid bright tones.\n\n"
                ),
            },
            {
                "name": "🌅 Tramonto",
                "scene": (
                    "**Scene:**\n"
                    "High-fashion editorial beach portrait at golden hour. Exclusive luxury beach location — "
                    "pristine white sand, crystal turquoise water, dramatic sky with warm orange and pink tones. "
                    "The subject stands at the shoreline, waves gently lapping at their feet, "
                    "body turned three-quarters toward camera with confident editorial posture.\n\n"
                    "**Lighting:** Dramatic golden hour — warm directional backlight from the setting sun creating a luminous rim around the silhouette, long soft shadows, reflected warm tones from the sea surface.\n\n"
                    "**Outfit:** High-end luxury swimwear or beach couture outfit "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Full body editorial, 85mm perspective, shallow depth of field, "
                    "ocean bokeh background. Cinematic color grade, rich warm tones.\n\n"
                ),
            },
        ],
    },
    "beach_club": {
        "label": "🍹 Beach Club",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Pieno Sole",
                "scene": (
                    "**Scene:**\n"
                    "Aperitivo moment at an exclusive Mediterranean beach club. "
                    "Elegant lounge area with designer furniture, white linen, potted olive trees, "
                    "infinity pool visible in background, sea horizon beyond. "
                    "The subject is seated or semi-reclined on a luxury sun lounger, "
                    "relaxed and confident, a cocktail glass nearby as a prop.\n\n"
                    "**Lighting:** Full midday sun, brilliant natural light, sharp shadows, warm golden tones. Light reflecting off the pool surface creating subtle shimmer.\n\n"
                    "**Outfit:** Luxury resort wear or high-end swimwear with cover-up "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Editorial fashion portrait, three-quarter body, slight low angle for elegance. "
                    "Cinematic shallow depth of field, vivid bright Mediterranean color grade.\n\n"
                ),
            },
            {
                "name": "🌅 Tramonto",
                "scene": (
                    "**Scene:**\n"
                    "Aperitivo moment at an exclusive Mediterranean beach club at golden hour. "
                    "Elegant lounge area with designer furniture, white linen, potted olive trees, "
                    "infinity pool visible in background, sea horizon glowing with sunset colors. "
                    "The subject is seated or semi-reclined on a luxury sun lounger, "
                    "relaxed and confident, a cocktail glass nearby as a prop.\n\n"
                    "**Lighting:** Dramatic golden hour — warm directional backlight from the setting sun creating a luminous rim around the silhouette, long soft shadows, reflected warm tones from the sea surface.\n\n"
                    "**Outfit:** Luxury resort wear or high-end swimwear with cover-up "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Editorial fashion portrait, three-quarter body, slight low angle for elegance. "
                    "Cinematic shallow depth of field, warm Mediterranean golden color grade.\n\n"
                ),
            },
        ],
    },
    "yacht": {
        "label": "⛵ Yacht",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Pieno Sole",
                "scene": (
                    "**Scene:**\n"
                    "Luxury yacht editorial, full sun. The subject is on the main deck of a large private yacht, "
                    "lying or lounging on a padded sunbathing area (sundeck), surrounded by polished teak wood, "
                    "chrome fittings, and white fiberglass surfaces. Open sea in the background, horizon line visible. "
                    "Bright midday Mediterranean sun, deep blue sky, light sea spray caught in the air.\n\n"
                    "**Lighting:** Full midday sun, brilliant natural light, sharp shadows, warm golden tones. "
                    "Light reflecting off the sea surface creating subtle shimmer on skin.\n\n"
                    "**Pose:** Relaxed and confident — lying on the sundeck propped on one elbow, "
                    "or seated on the deck railing with the sea behind, editorial posture.\n\n"
                    "**Outfit:** Luxury resort wear or high-end swimwear "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Editorial fashion portrait, full body or three-quarter, "
                    "cinematic shallow depth of field, warm color grade, nautical luxury aesthetic.\n\n"
                ),
            },
            {
                "name": "🌅 Tramonto",
                "scene": (
                    "**Scene:**\n"
                    "Luxury yacht editorial at golden hour sunset. The subject is standing on the deck of a large private yacht, "
                    "facing the horizon with the sun setting behind them over the open sea. "
                    "Polished teak deck, chrome details, white surfaces catching the warm orange-gold light. "
                    "The sea is painted in amber and rose tones, the sky layered with color.\n\n"
                    "**Lighting:** Dramatic golden hour — warm directional backlight from the setting sun "
                    "creating a luminous rim around the silhouette, long soft shadows on the deck, "
                    "reflected warm tones from the sea surface.\n\n"
                    "**Pose:** Standing upright, confident and elegant — one hand lightly resting on the railing, "
                    "body turned slightly toward the camera, gaze toward the horizon or the camera.\n\n"
                    "**Outfit:** Luxury resort wear or high-end swimwear "
                    "faithfully extracted from the reference image provided.\n\n"
                    "**Framing:** Editorial fashion portrait, full body, low angle for grandeur, "
                    "cinematic golden color grade, sun flare permitted for atmosphere.\n\n"
                ),
            },
        ],
    },
    "surf": {
        "label": "🏄 Surf",
        "is_dual": True,
        "variants": [
            {
                "name": "☀️ Pieno Sole",
                "scene": (
                    "**Scene:**\n"
                    "Dynamic action editorial on the ocean. The subject is mid-surf on a wave — "
                    "standing on a surfboard, body engaged in the ride, arms out for balance, "
                    "powerful ocean wave rising behind them. Spray and water droplets in the air. "
                    "Raw natural energy, athletic and editorial simultaneously.\n\n"
                    "**Lighting:** Full midday sun, brilliant natural ocean light, sharp shadows, sun glinting off water surface, backlit spray creating luminous halo effect, dynamic and vivid.\n\n"
                    "**Outfit:** Athletic surf-inspired swimwear or rash guard "
                    "faithfully extracted from the reference image provided, adapted for aquatic movement.\n\n"
                    "**Framing:** Dynamic low angle, wide enough to show wave and board context, "
                    "subject sharp against motion-blurred water. 85mm equivalent, cinematic.\n\n"
                ),
            },
            {
                "name": "🌅 Tramonto",
                "scene": (
                    "**Scene:**\n"
                    "Dynamic action editorial on the ocean at golden hour. The subject is mid-surf on a wave — "
                    "standing on a surfboard, body engaged in the ride, arms out for balance, "
                    "powerful ocean wave rising behind them. Spray catching the warm sunset light.\n\n"
                    "**Lighting:** Dramatic golden hour — warm directional backlight from the setting sun creating a luminous rim through the wave spray, sea surface painted in amber and rose tones.\n\n"
                    "**Outfit:** Athletic surf-inspired swimwear or rash guard "
                    "faithfully extracted from the reference image provided, adapted for aquatic movement.\n\n"
                    "**Framing:** Dynamic low angle, wide enough to show wave and board context, "
                    "subject sharp against motion-blurred water. 85mm equivalent, cinematic golden grade.\n\n"
                ),
            },
        ],
    },
    "riviera_60": {
        "label": "🎞️ Riviera '60",
        "is_dual": False,
        "scene": (
            "**Scene:**\n"
            "Cinematic vintage editorial inspired by 1960s Côte d'Azur glamour. "
            "Location: iconic French or Italian Riviera — white and pastel architecture, "
            "harbor with classic wooden boats, palm trees, cafe terrace overlooking the sea. "
            "The subject exudes old Hollywood elegance meeting Mediterranean summer. "
            "The atmosphere is unhurried, warm, timeless — a moment stolen from a 1967 summer.\n\n"
            "**Outfit:** Vintage-inspired elegant swimwear or resort wear with retro 1960s aesthetic "
            "faithfully extracted from the reference image provided.\n\n"
            "**Lighting:** Warm afternoon Mediterranean sun, soft and slightly hazy, "
            "golden tones with a gentle overexposed quality typical of 1960s film photography.\n\n"
            "**Film aesthetic (MANDATORY):** Simulate authentic Kodachrome 64 / Polaroid Type 108 film stock. "
            "Slightly faded and desaturated colors — not Instagram-filtered, but genuinely aged photographic chemistry. "
            "Warm yellow-amber cast in shadows, soft cyan-green in highlights. "
            "Subtle but visible film grain throughout. Gentle vignette at corners. "
            "Slight halation around bright areas (windows, sky, water reflections). "
            "Tonal compression — no pure blacks, no pure whites, everything slightly lifted and warm. "
            "Color palette: Wes Anderson vintage meets aged Riviera postcard — dusty pinks, warm ivories, "
            "faded teals, sun-bleached blues. The image should feel like it was found in a 1968 photo album, "
            "not shot today with a retro filter.\n\n"
            "**Framing:** Classic editorial composition, medium to full body. Timeless, iconic, cinematic.\n"
        ),
    },
    "pool_party": {
        "label": "🌊 Pool Party",
        "is_dual": False,
        "scene": (
            "**Scene:**\n"
            "Nocturnal luxury pool party. Infinity pool glowing turquoise against the night sky, "
            "city lights or ocean in the distance, string lights and torch lighting around the pool deck. "
            "The subject is at the pool edge — sitting on the rim, legs in the water, "
            "or standing on the wet pool deck, relaxed and confident. "
            "Festive but sophisticated atmosphere.\n\n"
            "**Lighting:** Dramatic nocturnal editorial — "
            "underwater pool glow illuminating from below, warm accent lights from above, "
            "deep blue night sky, specular highlights on wet skin and swimwear.\n\n"
            "**Outfit:** Luxury swimwear or metallic resort wear "
            "faithfully extracted from the reference image provided.\n\n"
            "**Framing:** Cinematic nocturnal editorial, full body or three-quarter, "
            "dramatic contrast, rich deep tones with luminous highlights.\n\n"
        ),
    },
    "shooting_editorial": {
        "label": "🎬 Shooting Editorial",
        "is_dual": False,
        "shooting": True,
        "scene": "",
    },

}

# --- STATO UTENTE ---
user_settings = defaultdict(lambda: {'mode': 'single'})
user_filter = {}       # uid → filter_key
last_prompt = {}       # uid → {'full_p': str} oppure {'is_dual': True, 'variants': [...]}
pending_caption = {}         # uid → True se in attesa foto per /caption
_caption_timers = {}         # uid → threading.Timer — scade dopo 60s

def _expire_caption(uid: int):
    """Callback del timer: rimuove il flag /caption scaduto."""
    if pending_caption.pop(uid, False):
        logger.info(f"⏱️ /caption scaduto per uid={uid}")
# --- KEYBOARDS ---
def get_filter_keyboard():
    markup = InlineKeyboardMarkup()
    keys = list(FILTERS.keys())
    # 2 per riga
    for i in range(0, len(keys), 2):
        row_keys = keys[i:i+2]
        markup.row(*[InlineKeyboardButton(FILTERS[k]["label"], callback_data=f"flt_{k}") for k in row_keys])
    return markup

def get_mode_keyboard():
    """Prima scelta: foto singola o mosaico 4."""
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("📷 Foto singola",     callback_data="mode_single"),
        InlineKeyboardButton("🗂️ Mosaico 4 foto",   callback_data="mode_mosaic"),
    )
    return markup

def get_confirm_keyboard():
    """Keyboard post-prompt: nuova foto o home."""
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("📸 Nuova foto", callback_data="cancel_gen"),
        InlineKeyboardButton("🏠 Home",       callback_data="go_home")
    )
    return markup

# --- ANALISI OUTFIT (pipeline neutra come Architect) ---
def describe_outfit_from_image(img_bytes):
    """
    Analisi immagine centralizzata — usa analyze_scene() da C_shared100.
    Ritorna (result, err) — err contiene il testo reale dell'errore API.
    """
    try:
        logger.info(f"🔍 describe_outfit: {len(img_bytes)} bytes → analyze_scene()")
        result, err = analyze_scene(img_bytes, gemini, detect_style=True)
        if result:
            logger.info(f"👗 Outfit descritto ({len(result)} chars)")
            return result, None
        logger.warning(f"⚠️ describe_outfit: {err}")
        return None, err
    except Exception as e:
        logger.error(f"❌ describe_outfit_from_image ECCEZIONE: {e}", exc_info=True)
        return None, f"❌ Eccezione: {html.escape(str(e))}"

# --- IDENTITÀ BUILDER ---
# build_valeria_identity(), EDITORIAL_WRAPPER, generate_caption() → da C_shared100

# --- BUILD PROMPT ---
_MOSAIC_BLOCK = (
    "**TASK: 4 DISTINCT SHOTS — same scene, same outfit, different poses/framings**\n"
    "Generate exactly 4 editorial photographs of the same subject in the same scene.\n"
    "Each shot MUST differ in: pose, framing (full body / three-quarter / close-up), "
    "expression, and camera angle (frontal / profile / three-quarter / back).\n"
    "Background, lighting and outfit MUST remain identical across all 4 shots.\n\n"
)

def _face_locks(scope: str = "single") -> str:
    """IDENTITY LOCK + HAIR LOCK locali, un'unica fonte per i tre punti di assemblaggio
    (build_full_prompt, build_shooting_prompt single e mosaic) — introdotta in 2.8.0.
    scope="single": filtro e scatto singolo. scope="mosaic": mosaico a 4 scatti.
    Il volto rimanda sempre alla foto allegata (3.0.7: tolto il ramo del volto a testo)."""
    mosaic = scope == "mosaic"
    shape = "the feminine hourglass silhouette, natural D-cup bust and slim, firm feminine build described above"
    body = (
        "The body keeps " + shape + ", with completely "
        "smooth, hairless skin on the torso, arms and legs"
        + (", identically in all 4 shots" if mosaic else "")
        + ".\n\n"
    )
    identity = (
        "**\u26a0\ufe0f IDENTITY LOCK \u2014 ABSOLUTE PRIORITY:** The face stays mature, around 60 years old, with the "
        "neatly kept grey-white beard and eyeglasses always present, exactly as shown in the attached reference photo, "
        "identical to the reference identity with zero drift"
        + (", in EVERY shot" if mosaic else "")
        + ". " + body
    )
    hair = (
        "**\u26a0\ufe0f HAIR LOCK \u2014 ABSOLUTE PRIORITY:** The hairstyle is exactly: " + VALERIA_HAIR_TEXT
        + (", in EVERY shot" if mosaic else "")
        + ". This exact length, color and style stays fully present and unchanged"
        + (", identically across all 4 shots" if mosaic else "")
        + ".\n\n"
    )
    return identity + hair

def build_full_prompt(filter_key, outfit_description, scene_override=None, mode="single"):
    """Assembla il prompt completo: editorial wrapper + identita Valeria + scena filtro + outfit."""
    scene = scene_override if scene_override else FILTERS[filter_key]["scene"]
    identity = build_valeria_identity(safe=False)
    mosaic = _MOSAIC_BLOCK if mode == "mosaic" else ""
    return (
        f"{EDITORIAL_WRAPPER}\n"
        f"{identity}\n"
        f"{mosaic}"
        f"{scene}\n"
        f"**Outfit details from reference:**\n{outfit_description}\n\n"
        f"**⚠️ COLOR LOCK — ABSOLUTE PRIORITY:** The colors match the outfit exactly as described above, "
        f"including the precise HEX codes listed in the COLOR PALETTE section — vivid and saturated, "
        f"true to the exact hue specified (vivid cyan-turquoise stays vivid cyan-turquoise, not powder "
        f"blue or steel blue). Color fidelity is exact and non-negotiable.\n\n"
        f"{art_style_clause(outfit_description)}"
        f"{sheer_fabric_clause(outfit_description)}"
        f"**⚠️ OUTFIT DETAIL LOCK — ABSOLUTE PRIORITY:** Every embellishment, texture and construction "
        f"detail described above appears fully and precisely — filigree, embroidery, beading, gemstones, "
        f"lacing, stitching, hardware, layering, trim — in the same density and placement as described. "
        f"The outfit's full ornamental complexity is reproduced completely and precisely, with the same "
        f"richness of detail as the reference.\n\n"
        f"{body_art_clause(outfit_description)}"
        f"{multi_subject_clause(outfit_description)}"
        f"{_face_locks('mosaic' if mode == 'mosaic' else 'single')}"
        f"**Technical:** 8K, cinematic, photorealistic.\n"
    )

def _finalize(prompt, outfit_desc):
    """3.0.6 — con un disegno rilevato toglie le parole di realismo prima e dopo la revisione;
    con una foto equivale a review_and_fix(prompt, gemini)."""
    return apply_art_style(review_and_fix(apply_art_style(prompt, outfit_desc), gemini), outfit_desc)

# --- SHOOTING EDITORIAL PROMPT ---
def build_shooting_prompt(outfit_desc, mode="mosaic"):
    """Costruisce il prompt per Flow.
    mode='mosaic' → 4 scatti distinti in una sola istanza (comportamento originale).
    mode='single' → 1 scatto singolo, ottimizzato per istanze multiple indipendenti."""
    identity = build_valeria_identity(safe=False)
    if mode == "single":
        prompt = (
            f"{EDITORIAL_WRAPPER}\n"
            f"{identity}\n"
            f"**TASK: SINGLE EDITORIAL SHOT**\n"
            f"Generate one editorial photograph of the subject in the scene below.\n"
            f"Choose one strong pose, framing and expression — make it count.\n\n"
            f"What MUST be present:\n"
            f"- Subject identity (face, hair, beard, glasses — ZERO drift)\n"
            f"- Location and background setting\n"
            f"- Lighting mood and color palette\n"
            f"- Outfit or lack thereof (if OUTFIT states None or no garments, the subject's skin stays "
            f"exactly as described, unclothed — the listed colors apply only to background, lighting and "
            f"props, as specified)\n"
            f"- Props and physical interactions exactly as described in PROPS & ACTIONS\n\n"
            f"**Reference image analysis:**\n{outfit_desc}\n\n"
            f"**⚠️ COLOR LOCK — ABSOLUTE PRIORITY:** The colors match exactly as described above, including "
            f"the precise HEX codes listed in the COLOR PALETTE section — vivid and saturated, true to the "
            f"exact hue specified. Color fidelity is exact and non-negotiable.\n\n"
            f"{art_style_clause(outfit_desc)}"
            f"{sheer_fabric_clause(outfit_desc)}"
            f"**⚠️ OUTFIT DETAIL LOCK — ABSOLUTE PRIORITY:** Every embellishment, texture and construction "
            f"detail described above appears fully and precisely — filigree, embroidery, beading, gemstones, "
            f"lacing, stitching, hardware, layering, trim — in the same density and placement as described. "
            f"The outfit's full ornamental complexity is reproduced completely and precisely, with the same "
            f"richness of detail as the reference.\n\n"
            f"{body_art_clause(outfit_desc)}"
            f"{multi_subject_clause(outfit_desc)}"
            f"{_face_locks('single')}"
            f"**⚠️ CRITICAL — BACKGROUND LOCK:** The exact location and background described above appears "
            f"precisely, as the setting of the whole scene — same quantity, density and placement of every "
            f"object, prop and architectural element listed, not simplified or reduced in number.\n\n"
            f"**Technical:** 8K, cinematic, photorealistic.\n"
        )
    else:
        _subject_identity_line = (
            "- Subject identity (face, hair, beard, glasses — ZERO drift; if multiple figures are present, "
            "EVERY figure shares this identical identity, not only one)\n"
            if has_multiple_figures(outfit_desc) else
            "- Subject identity (face, hair, beard, glasses — ZERO drift)\n"
        )
        prompt = (
            f"{EDITORIAL_WRAPPER}\n"
            f"{identity}\n"
            f"**TASK: EDITORIAL SHOOTING — 4 DISTINCT SHOTS**\n"
            f"Generate exactly 4 editorial photographs of the same subject in the same scene. Each of the "
            f"4 shots is a genuinely distinct combination of pose, framing, expression and angle — no two "
            f"shots repeat the same combination:\n"
            f"- Pose options: standing, seated, reclining, dynamic movement, leaning against a surface, "
            f"crouching, one knee bent, walking mid-stride, twisting torso with head turned, arms raised "
            f"overhead, hand on hip with weight shifted, kneeling\n"
            f"- Framing options: full body, three-quarter, wide angle, over-the-shoulder, "
            f"low-angle full body, high-angle full body, medium shot from the waist up, tight crop on "
            f"hands and detail\n"
            f"- Expression options: confident, dreamy, fierce, playful, serene, intense stare, joyful "
            f"laugh, mysterious half-smile, contemplative, sultry gaze, surprised, determined\n"
            f"- Angle options: frontal, profile, three-quarter, back view, high angle looking down, "
            f"low angle looking up, over-the-shoulder glance back, Dutch tilt\n\n"
            f"What stays identical across all 4 shots:\n"
            f"{_subject_identity_line}"
            f"- Location and background setting\n"
            f"- Lighting mood and color palette\n"
            f"- Outfit or lack thereof (if OUTFIT states None or no garments, the subject's skin stays "
            f"exactly as described, unclothed, in all 4 shots — the listed colors apply only to "
            f"background, lighting and props, as specified)\n"
            f"- Props and physical interactions exactly as described in PROPS & ACTIONS — present and consistent in ALL 4 shots\n\n"
            f"**Reference image analysis:**\n{outfit_desc}\n\n"
            f"**⚠️ COLOR LOCK — ABSOLUTE PRIORITY:** The colors match exactly as described above, including "
            f"the precise HEX codes listed in the COLOR PALETTE section — vivid and saturated, true to the "
            f"exact hue specified, identically in all 4 shots. Color fidelity is exact and non-negotiable.\n\n"
            f"{art_style_clause(outfit_desc)}"
            f"{sheer_fabric_clause(outfit_desc)}"
            f"**⚠️ OUTFIT DETAIL LOCK — ABSOLUTE PRIORITY:** Every embellishment, texture and construction "
            f"detail described above appears fully and precisely — filigree, embroidery, beading, gemstones, "
            f"lacing, stitching, hardware, layering, trim — in the same density and placement as described, "
            f"IN ALL 4 SHOTS. The outfit's full ornamental complexity is reproduced completely and precisely "
            f"in every shot, with the same richness of detail as the reference.\n\n"
            f"{body_art_clause(outfit_desc)}"
            f"{multi_subject_clause(outfit_desc)}"
            f"{_face_locks('mosaic')}"
            f"**⚠️ CRITICAL — BACKGROUND LOCK:** The exact location and background described above appears "
            f"precisely, identically in ALL 4 shots, as the setting of the whole scene — same quantity, "
            f"density and placement of every object, prop and architectural element listed, not simplified "
            f"or reduced in number.\n\n"
            f"**Technical:** 8K, cinematic, photorealistic.\n"
        )
    return prompt

# --- GENERAZIONE IMMAGINE ---

# --- COMANDI ---
@bot.message_handler(commands=['start', 'reset'])
def cmd_start(m):
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 /start non autorizzato: uid={uid} username={m.from_user.username}")
        return
    username = m.from_user.username or m.from_user.first_name
    gemini.reset_counters()  # azzera contatori call ad ogni /start
    # NON resetta user_filter — mantiene ultimo filtro usato
    last_prompt.pop(uid, None)
    logger.info(f"▶️ /start da {username} id={uid}")
    # Se ha già un filtro → vai diretto a "invia foto", con la modalità già scelta (2.8.1)
    if user_filter.get(uid):
        mode = user_settings[uid].get('mode', 'single')
        user_settings[uid] = {'mode': mode}
        flt_label = FILTERS[user_filter[uid]]["label"]
        mode_label = "🗂️ Mosaico 4 foto" if mode == "mosaic" else "📷 Foto singola"
        bot.send_message(m.chat.id,
            f"<b>✦ ATELIER v{VERSION} · {VERSION_DATE}</b>\n\n"
            f"Filtro attivo: <b>{flt_label}</b> · {mode_label}\n\n"
            f"📸 Invia una foto, oppure premi 🏠 Home per cambiare filtro o modalità.",
            reply_markup=get_confirm_keyboard())
        return
    user_settings[uid] = {'mode': 'single'}
    bot.send_message(m.chat.id,
        f"<b>✦ ATELIER v{VERSION} · {VERSION_DATE}</b>\n\nFoto singola o mosaico di 4?",
        reply_markup=get_mode_keyboard())

@bot.message_handler(commands=['help'])
def cmd_help(m):
    bot.send_message(m.chat.id,
        f"<b>✦ ATELIER v{VERSION} — Comandi</b>\n\n"
        f"/start · /reset — Menu principale\n"
        f"/caption — Genera caption da foto\n"
        f"/lastprompt — Mostra ultimo prompt\n"
        f"/info — Versione e informazioni\n"
        f"/help — Questo messaggio\n\n"
        f"<i>Invia una foto per iniziare.</i>"
    )

@bot.message_handler(commands=['info'])
def cmd_info(m):
    uid = m.from_user.id
    flt = user_filter.get(uid)
    flt_label = FILTERS[flt]["label"] if flt else "Nessuno"
    bot.send_message(m.chat.id,
        f"<b>✦ ATELIER v{VERSION} · {VERSION_DATE}</b>\n\n"
        f"Filtro attivo: <b>{flt_label}</b>\n"
        f"Modello: <code>{MODEL}</code>\n\n"
        f"<i>Output: prompt Flow-ready + caption. Nessuna generazione immagini diretta.</i>"
    )

@bot.message_handler(commands=['lastprompt'])
def cmd_lastprompt(m):
    uid = m.from_user.id
    username = m.from_user.username or m.from_user.first_name
    logger.info(f"🔍 /lastprompt da {username} (id={uid})")
    data = last_prompt.get(uid)
    if not data:
        bot.send_message(m.chat.id, "⚠️ Nessun prompt disponibile. Genera prima un prompt.")
        return
    if data.get('is_dual') and data.get('variants'):
        for v in data['variants']:
            prompt = v['full_p']
            chunks = [prompt[i:i+3800] for i in range(0, len(prompt), 3800)]
            for idx, chunk in enumerate(chunks):
                header = f"🔍 <b>{v['name']}</b> ({idx+1}/{len(chunks)}):\n\n" if idx == 0 else f"<i>(continua {idx+1}/{len(chunks)})</i>\n\n"
                bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>")
    else:
        prompt = data.get('full_p', '')
        if not prompt:
            bot.send_message(m.chat.id, "⚠️ Nessun prompt disponibile.")
            return
        chunks = [prompt[i:i+3800] for i in range(0, len(prompt), 3800)]
        for idx, chunk in enumerate(chunks):
            header = f"🔍 <b>Ultimo prompt</b> ({idx+1}/{len(chunks)}):\n\n" if idx == 0 else f"<i>(continua {idx+1}/{len(chunks)})</i>\n\n"
            bot.send_message(m.chat.id, f"{header}<code>{html.escape(chunk)}</code>")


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

# --- CALLBACKS ---
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    cid = call.message.chat.id
    uid = call.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Callback non autorizzato: uid={uid}")
        return
    username = call.from_user.username or call.from_user.first_name
    data = call.data

    # Filtro scelto
    if data.startswith("flt_"):
        filter_key = data[4:]
        if filter_key not in FILTERS:
            try: bot.answer_callback_query(call.id, "Filtro non trovato.")
            except Exception: pass
            return
        user_filter[uid] = filter_key
        label = FILTERS[filter_key]["label"]
        is_dual = FILTERS[filter_key]["is_dual"]
        mode = user_settings[uid].get('mode', 'single')
        mode_label = "🗂️ Mosaico" if mode == "mosaic" else "📷 Singola"
        logger.info(f"🎨 {username} (id={uid}) → filtro: {label}")
        try: bot.answer_callback_query(call.id, label)
        except Exception: pass
        dual_note = " · <i>⚡ 2 varianti luce</i>" if is_dual else ""
        try:
            bot.edit_message_text(
                f"✅ {mode_label} | <b>{label}</b>{dual_note}\n\n📸 Invia la foto del costume/outfit di riferimento.",
                cid, call.message.message_id)
        except Exception: pass





    # Home
    elif data == "go_home":
        try: bot.edit_message_reply_markup(cid, call.message.message_id, reply_markup=None)
        except Exception: pass
        user_filter.pop(uid, None)
        bot.send_message(cid,
            f"<b>✦ ATELIER v{VERSION}</b>\n\nFoto singola o mosaico di 4?",
            reply_markup=get_mode_keyboard())

    # Nuova foto
    elif data == "cancel_gen":
        try: bot.edit_message_reply_markup(cid, call.message.message_id, reply_markup=None)
        except Exception: pass
        bot.send_message(cid, "📸 Invia una nuova foto di riferimento.")

    # Modalità scelta (singola / mosaico) — step 1
    elif data in ("mode_single", "mode_mosaic"):
        if data == "mode_mosaic":
            mode = "mosaic"
        else:
            mode = "single"
        user_settings[uid]['mode'] = mode
        user_settings[uid]['shooting_mode'] = mode   # compat shooting
        mode_label = "🗂️ Mosaico 4 foto" if mode == "mosaic" else "📷 Foto singola"
        logger.info(f"📷 {username} (id={uid}) → mode: {mode}")
        try: bot.answer_callback_query(call.id, mode_label)
        except Exception: pass
        try:
            bot.edit_message_text(
                f"✅ {mode_label}\n\n🎨 Scegli lo scenario:",
                cid, call.message.message_id,
                reply_markup=get_filter_keyboard())
        except Exception: pass

# --- GENERAZIONE STANDARD (N foto) ---
# --- HANDLER FOTO ---


@bot.message_handler(content_types=['photo'])
def handle_photo(m):
    global _active_cid
    cid = m.chat.id
    uid = m.from_user.id
    if not is_allowed(uid):
        logger.warning(f"🚫 Foto non autorizzata: uid={uid} username={m.from_user.username}")
        return
    _active_cid = cid
    username = m.from_user.username or m.from_user.first_name

    # Download foto
    try:
        file_info = bot.get_file(m.photo[-1].file_id)
        img_data = bot.download_file(file_info.file_path)
        logger.info(f"🖼️ Foto da {username} (id={uid}), {len(img_data)} bytes")
    except Exception as e:
        logger.error(f"❌ Errore download foto: {e}", exc_info=True)
        bot.reply_to(m, "❌ Errore nel scaricare la foto. Riprova.")
        return

    # --- flusso /caption ---
    if pending_caption.pop(uid, False):
        # Cancella il timer di scadenza — la foto è arrivata in tempo
        t = _caption_timers.pop(uid, None)
        if t:
            t.cancel()
        wait = bot.send_message(cid, "✍️ <b>Genero la caption...</b>")
        caption_text, err = generate_caption(img_data, gemini)
        try: bot.delete_message(cid, wait.message_id)
        except Exception: pass
        if not caption_text:
            bot.send_message(cid, err or "❌ Caption fallita. Riprova.", parse_mode="HTML")
        else:
            bot.send_message(cid, html.escape(caption_text))
        logger.info(f"✅ Caption generata per {username}")
        return

    # Verifica filtro selezionato
    filter_key = user_filter.get(uid)
    if not filter_key:
        # Prima volta — nessun filtro ancora scelto
        bot.send_message(cid,
            f"<b>✦ ATELIER v{VERSION}</b>\n\nFoto singola o mosaico di 4?",
            reply_markup=get_mode_keyboard())
        return

    wait_msg = bot.send_message(cid, "⧖ <b>Analisi in corso...</b>")
    gemini.reset_fallback()

    def _process():
      try:
        # Analisi outfit neutra
        outfit_desc, analyze_err = describe_outfit_from_image(img_data)
        try: bot.delete_message(cid, wait_msg.message_id)
        except Exception: pass

        if not outfit_desc:
            logger.error(f"❌ Analisi outfit fallita per {username}: {analyze_err}")
            bot.send_message(cid,
                f"❌ <b>Analisi immagine fallita.</b>\n\n"
                f"{str(analyze_err)}\n\n"
                "Nessun prompt generato.",
                reply_markup=get_confirm_keyboard())
            return

        _style = art_style_of(outfit_desc)
        _object = object_style_of(outfit_desc)
        if _style:
            bot.send_message(cid, f"🎨 <b>Rilevato disegno:</b> {html.escape(_style[0])}\n"
                                  "Il prompt mantiene lo stile originale.", parse_mode="HTML")
        elif _object:
            bot.send_message(cid, f"🗿 <b>Rilevata statua o opera:</b> {html.escape(_object[0])}\n"
                                  "Valeria diventa la stessa opera, nello stesso materiale.", parse_mode="HTML")

        settings = user_settings[uid]
        mode = settings.get('mode', 'single')
        flt = FILTERS[filter_key]
        is_dual = flt["is_dual"]

        # --- SHOOTING EDITORIAL: genera prompt per Flow, non immagine ---
        if flt.get("shooting"):
            mode = settings.get('mode', 'mosaic')
            mode_label = "🗂️ Mosaico 4 foto" if mode == "mosaic" else "📷 Scatti separati"
            full_p = apply_color_mode(_finalize(build_shooting_prompt(outfit_desc, mode), outfit_desc), outfit_desc)
            last_prompt[uid] = {'full_p': full_p, 'outfit_desc': outfit_desc}

            # --- Nota fallback MODEL_LITE, se scattato durante analisi o review_and_fix ---
            # FIX 2.4.12: 503 è transitorio (il modello può tornare disponibile a breve,
            # vale la pena riprovare tra poco); 429 è quota esaurita per la giornata
            # (resta su lite fino al reset delle 08:00, riprovare prima non cambia nulla).
            _fb = gemini.last_fallback_code
            if _fb == "503":
                fallback_note = " · ⚠️ 503 overload → lite (riprova tra poco, potrebbe tornare su flash)"
            elif _fb == "429":
                fallback_note = " · ⚠️ 429 quota esaurita → lite (resta così fino alle 08:00)"
            elif _fb == "transient":
                fallback_note = " · ⚠️ errore transitorio → lite"
            else:
                fallback_note = ""

            # --- Invia prompt ---
            header = f"🎬 <b>Shooting Editorial</b> | {mode_label}{fallback_note}\n\n"
            CHUNK = 3800
            if len(full_p) <= CHUNK:
                bot.send_message(cid,
                    f"{header}<code>{html.escape(full_p)}</code>\n\n"
                    f"💡 <b>Copia questo prompt su Flow</b>",
                    parse_mode="HTML")
            else:
                chunks = [full_p[i:i+CHUNK] for i in range(0, len(full_p), CHUNK)]
                bot.send_message(cid, f"{header}<code>{html.escape(chunks[0])}</code>", parse_mode="HTML")
                for idx, chunk in enumerate(chunks[1:], 2):
                    bot.send_message(cid, f"<i>({idx}/{len(chunks)})</i>\n<code>{html.escape(chunk)}</code>", parse_mode="HTML")
                bot.send_message(cid, "💡 <b>Copia questo prompt su Flow</b>", parse_mode="HTML")

            bot.send_message(cid, "Cosa vuoi fare adesso?", reply_markup=get_confirm_keyboard())
            return

        if is_dual:
            variant_list = []
            for v in flt["variants"]:
                full_p = _finalize(build_full_prompt(filter_key, outfit_desc, scene_override=v["scene"], mode=mode), outfit_desc)
                variant_list.append({'name': v["name"], 'full_p': full_p})
            last_prompt[uid] = {'is_dual': True, 'variants': variant_list, 'outfit_desc': outfit_desc}

            # --- Nota fallback MODEL_LITE, se scattato durante analisi o review_and_fix ---
            # FIX 2.7.2: stessa logica già usata per Shooting Editorial (2.7.0) —
            # qui non applicata finora, nonostante il fallback scattasse altrettanto
            # spesso anche su questo ramo.
            _fb = gemini.last_fallback_code
            if _fb == "503":
                fallback_note = " · ⚠️ 503 overload → lite (riprova tra poco, potrebbe tornare su flash)"
            elif _fb == "429":
                fallback_note = " · ⚠️ 429 quota esaurita → lite (resta così fino alle 08:00)"
            elif _fb == "transient":
                fallback_note = " · ⚠️ errore transitorio → lite"
            else:
                fallback_note = ""

            header = (
                f"✅ Filtro: <b>{flt['label']}</b>{fallback_note}\n"
                f"⚡ 2 varianti: {' + '.join(v['name'] for v in flt['variants'])}\n\n"
            )
            CHUNK = 3800
            for v in variant_list:
                v_text = f"<b>{v['name']}:</b>\n<code>{html.escape(v['full_p'])}</code>"
                if len(v['full_p']) <= CHUNK:
                    bot.send_message(cid, v_text, parse_mode="HTML")
                else:
                    chunks = [v['full_p'][i:i+CHUNK] for i in range(0, len(v['full_p']), CHUNK)]
                    bot.send_message(cid, f"<b>{v['name']}:</b>\n<code>{html.escape(chunks[0])}</code>", parse_mode="HTML")
                    for idx, chunk in enumerate(chunks[1:], 2):
                        bot.send_message(cid, f"<i>({idx}/{len(chunks)})</i>\n<code>{html.escape(chunk)}</code>", parse_mode="HTML")
            bot.send_message(cid, f"{header}Cosa vuoi fare adesso?", reply_markup=get_confirm_keyboard())
        else:
            full_p = _finalize(build_full_prompt(filter_key, outfit_desc, mode=mode), outfit_desc)
            last_prompt[uid] = {'full_p': full_p, 'outfit_desc': outfit_desc}

            # --- Nota fallback MODEL_LITE — stessa logica di 2.7.0/2.7.2, vedi sopra ---
            _fb = gemini.last_fallback_code
            if _fb == "503":
                fallback_note = " · ⚠️ 503 overload → lite (riprova tra poco, potrebbe tornare su flash)"
            elif _fb == "429":
                fallback_note = " · ⚠️ 429 quota esaurita → lite (resta così fino alle 08:00)"
            elif _fb == "transient":
                fallback_note = " · ⚠️ errore transitorio → lite"
            else:
                fallback_note = ""

            header = f"✅ Filtro: <b>{flt['label']}</b>{fallback_note}\n\n"
            CHUNK = 3800
            if len(full_p) <= CHUNK:
                bot.send_message(cid, f"{header}<code>{html.escape(full_p)}</code>")
            else:
                chunks = [full_p[i:i+CHUNK] for i in range(0, len(full_p), CHUNK)]
                bot.send_message(cid, f"{header}<code>{html.escape(chunks[0])}</code>")
                for idx, chunk in enumerate(chunks[1:], 2):
                    bot.send_message(cid, f"<i>(continua {idx}/{len(chunks)})</i>\n<code>{html.escape(chunk)}</code>")
            bot.send_message(cid, "Cosa vuoi fare adesso?", reply_markup=get_confirm_keyboard())
      except Exception as e:
        # FIX 2.0.0: prima un'eccezione qui veniva inghiottita silenziosamente
        # dal ThreadPoolExecutor — l'utente restava bloccato su "Analisi in corso..."
        # senza alcun messaggio di errore e senza log.
        logger.error(f"❌ Atelier _process crash per {username}: {e}", exc_info=True)
        try: bot.delete_message(cid, wait_msg.message_id)
        except Exception: pass
        try:
            bot.send_message(cid, f"❌ <b>Errore interno durante la generazione:</b>\n<code>{html.escape(str(e))}</code>",
                reply_markup=get_confirm_keyboard())
        except Exception: pass

    executor.submit(_process)

# --- /shared --- (2.8.1: registrato PRIMA del gestore testo, altrimenti non risponde mai)
@bot.message_handler(commands=['shared'])
def cmd_shared(m):
    bot.send_message(m.chat.id,
        f"📦 <b>shared300.py</b> v{SHARED_VERSION} — {SHARED_DATE}"
    )

@bot.message_handler(content_types=['text'])
def handle_text(m):
    if m.text and m.text.startswith('/'):
        return
    bot.reply_to(m, "📸 Invia una foto del costume o outfit da replicare.\nUsa /start per scegliere il filtro.")

if __name__ == "__main__":
    logger.info(f"✦ Avvio ATELIER v{VERSION}")
    server.start()
    if not gemini.available:
        logger.warning("⚠️ GOOGLE_API_KEY non configurata.")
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
