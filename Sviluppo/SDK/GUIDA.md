# Plugin Studio · Guida pratica

Plugin Studio serve a creare e provare un plugin in una cartella di lavoro separata. Modifica il codice direttamente in Studio o usa un editor esterno. Non serve avere installato AI Visual Editor.

## API pubblica delle schede · API 1, SDK 0.3

Le schede hanno a disposizione Python con sintassi 3.10+, PySide6 Essentials (QtCore, QtGui, QtWidgets), Pillow (PIL) e le due funzioni pubbliche di lingue. Per sviluppare consigliamo Python 3.13. Ai lettori sono garantiti solo la libreria standard e Pillow. Non occorre scrivere un lettore personalizzato delle intestazioni PNG, JPEG o WebP.

La funzione create_workspace(host) restituisce un nuovo QWidget senza genitore. Richiama i metodi dal thread grafico quando l'utente preme il pulsante, perché la selezione può cambiare. Il documento è sempre quello della scheda Editor. Collage, Manga e Galleria sono indipendenti. Per supportare versioni precedenti verifica hasattr(host, "get_document_size").

| Metodo | Risultato |
|---|---|
| host.get_document_size() | Coppia (larghezza, altezza) in pixel o None. È la scelta più leggera per calcolare le proporzioni. |
| host.get_current_image() | Copia Pillow RGBA della composizione visibile, incluse le sovrapposizioni, oppure None. Modificare la copia lascia intatto il documento. |
| host.get_selected_layer() | Dizionario indipendente con index (da zero), role, x, y, angle, scale, opacity, visible, locked, flip_x, flip_y. None senza selezione. |
| host.get_output_folder() | Percorso pathlib.Path della cartella immagini configurata. Non crea la cartella. |
| host.get_current_language() | Lingua scelta nell'app anche se il plugin usa testi inglesi. |
| host.add_layer(image, save_to=None) | Percorso locale assoluto PNG, JPEG, BMP o WebP oppure immagine Pillow. Per Pillow specifica save_to con un nuovo percorso PNG assoluto o lascia scegliere all'utente. Restituisce il nuovo livello o None se annullato. Conserva il PNG per riaprire il progetto. |
| host.edit_selected_layer(**changes) | Cambia il livello e restituisce il dizionario aggiornato. x e y tra -100000 e 100000 px, scale 1–2000%, angle da -360 a 360 gradi, opacity 0–100%, tutti interi. visible, flip_x e flip_y sono booleani. Specchiamento solo immagini. Rispetta il blocco, niente scala per i testi o rotazione delle cornici. |
| host.resize_canvas(width,height) | Cambia il foglio a partire dall'angolo superiore sinistro. Non ricampiona o elimina i livelli. Restituisce la nuova dimensione. |

Ogni modifica effettiva si annulla separatamente. Annulla non cancella il PNG di supporto. Limiti di 65535 pixel per lato e 64 milioni di pixel totali. Gestisci ValueError, RuntimeError, OSError e MemoryError. L'anteprima simula i metodi su una tavola 640 × 480 e usa una cartella temporanea. Verifica cronologia, resa grafica e riapertura nell'app.

### Lingua e cambio in tempo reale

Importa translator e get_current_language da lingue. Imposta L = translator("org.example.demo") usando l'ID del manifesto. L("Width") cerca una frase e L("Width: {}", w) inserisce il valore. Le traduzioni vuote, mancanti o non valide lasciano visibile l'inglese. get_current_language() restituisce per esempio it o en. Imposta le etichette iniziali nel costruttore. Al cambio lingua l'app carica i cataloghi, aggiorna i controlli standard e chiama language_changed(self) senza argomenti su ogni scheda già creata, anche se nascosta. Aggiorna i testi dinamici conservando selezione, valori e contenuti. Le schede aperte dopo il cambio ricevono subito la lingua corrente. L'anteprima usa la lingua scelta all'avvio.

### Due tipi di ZIP

    python ave.py pack org.example.demo dist/demo-full.zip --full
    python ave.py pack org.example.demo dist/demo-code.zip

Con **Prepara ZIP** scegli Sì per includere le lingue trovate e No per il solo codice. Lo ZIP completo contiene solo i cataloghi languages/<lingua>/<id>.json del plugin. Installalo da Impostazioni → Plugin → Installa plugin da ZIP. I cataloghi identici restano al loro posto. Se sono diversi l'installazione si ferma e puoi scegliere lo ZIP del solo codice per mantenere la traduzione locale. Per attivare una lingua serve anche il corrispondente core.json, distribuito separatamente. Per gli aggiornamenti firmati usa il solo codice.

## Primo avvio su Windows

Estrai tutto lo ZIP. Installa Python 3.10 o successivo con pip. Apri il terminale nella cartella estratta e installa le dipendenze nell'ambiente Python che userai per lo sviluppo.

    python -m pip install PySide6-Essentials Pillow
    python studio.py --it

Per gli avvii successivi puoi usare **Plugin Studio.cmd**. La lingua segue Windows. Usa --en per forzare l'inglese. Per lavorare solo da terminale, i comandi new, check e pack funzionano con la libreria standard.

## Quale tipo scegliere?

- **Lettore** se vuoi ricevere un'immagine e restituire un rapporto di testo. È il punto di partenza più semplice.
- **Scheda** se vuoi una tua interfaccia con pulsanti, controlli o un'area di lavoro. Serve PySide6.
 - Le schede possono leggere la composizione e modificare i livelli con i metodi pubblici dell'API 1.

## Il primo lettore in cinque passaggi

1. Scegli **Lettore**. Inserisci Alice e Dimensions. Controlla l'ID suggerito io.github.alice.dimensions. Prima della distribuzione sostituisci alice con il tuo account o usa il tuo dominio al contrario. Il suggerimento non verifica la proprietà. Mantieni lo stesso ID nelle versioni successive.
2. Premi **Crea in…** e scegli una cartella di lavoro. Il programma crea una sottocartella con il nome dell'ID. Per riprendere il lavoro usa **Apri plugin…** e seleziona la cartella che contiene plugin.json.
3. Premi **Controlla**. Verifica il manifesto e la sintassi senza eseguire il plugin. Premi **Prova** solo con codice fidato. Con il lettore di esempio vedrai il formato PNG e le dimensioni 640 × 480. **Prova con foto…** passa invece il percorso del file che scegli.
4. Premi **Editor codice** e apri reader.py. Dentro main, nel blocco with, sostituisci la riga return con questa, conservando il rientro.

        return {"text": f"{image.width * image.height} pixel"}

5. Salva e premi di nuovo **Prova**. Il risultato atteso è **307200 pixel**. Ora prova un JPEG e un WebP.

Il lettore riceve una riga JSON con il campo path. Scrive su stdout un solo oggetto con un campo text oppure error di tipo stringa. Per i messaggi diagnostici usa stderr. Limiti di 10 secondi e 512000 byte su stdout. Non modificare la sorgente. Evita di memorizzare o trasmettere informazioni private.

## La prima scheda interattiva

Crea un secondo plugin scegliendo **Scheda** e un ID diverso. Apri workspace.py e sostituisci il contenuto con questo esempio.

    from PySide6.QtWidgets import QPushButton

    def create_workspace(host):
        button = QPushButton("Click me")
        button.clicked.connect(lambda: button.setText("It works!"))
        return button

Premi **Prova**. Nella finestra di anteprima fai clic sul pulsante. Deve cambiare la scritta. Chiudi la finestra, modifica il testo nel file, salva e riprova.

Restituisci un nuovo QWidget senza genitore. L'anteprima fornisce una QMainWindow di prova. Simula una composizione e supporta le traduzioni. Per verificarli usa una copia di sviluppo dell'app. Il processo separato usa i tuoi permessi e non isola i file del computer.

## Editor codice e traduzioni

Dopo aver aperto un plugin premi **Editor codice**. Il menu in alto passa dal file Python a plugin.json. I numeri di riga e i colori aiutano a distinguere parole chiave, chiamate, stringhe, numeri e commenti. Tab inserisce spazi. Usa Ctrl+F per cercare, Invio per il risultato successivo, Ctrl+Z per annullare e Ctrl+S per salvare. Se il file cambia sul disco, copia le modifiche in un posto sicuro e riaprilo prima di salvare.

**F4** controlla la sintassi e porta il cursore sulla riga dell'errore, quando disponibile. Con sintassi valida salva il file e controlla il progetto. **F5** esegue questi controlli e chiede conferma prima di avviare il codice. Il risultato della prova compare sotto al sorgente.

### Tradurre una scheda in un minuto

1. Crea una Scheda, apri **Editor codice** e seleziona it. Puoi anche digitare un codice come pt-BR. Per provare l'inglese originale scegli en.
2. In workspace.py fai clic dentro la frase "Hello, Visual Editor". Premi **Segna frase** o Ctrl+L. Studio avvolge la frase in L(...) e inserisce il collegamento al traduttore per l'ID del plugin.
3. Nella tabella scrivi "Ciao, Visual Editor" nella colonna Traduzione. Puoi lasciare vuote le voci ancora da tradurre. **Salva catalogo** scrive solo il file di lingua, mentre Ctrl+S salva il codice. Se annulli la tabella, puoi annullare la modifica al codice con Ctrl+Z.
4. Premi F5 per vedere la scheda nella lingua selezionata. Cambia lingua e premi **Sincronizza traduzioni** per estrarre tutte le chiamate L con una chiave letterale, il nome e la descrizione del plugin. Le voci precedenti restano disponibili anche se la frase originale cambia. La sincronizzazione non traduce automaticamente i testi.
5. Per i valori dinamici scrivi per esempio L("Page {} of {}", page, total) e traduci con "Pagina {} di {}". Conserva i segnaposto nello stesso ordine. Le f-string e le chiavi generate a runtime non vengono estratte. Seleziona solo frasi visibili, mai percorsi, ID o valori di progetto.

In una cartella di lavoro il file è languages/it/<id>.json dentro il plugin. Se lavori sotto plugins/<id>, Studio scrive nella cartella languages accanto a plugins. Verifica sempre il percorso mostrato prima di salvare. Per l'installazione manuale distribuisci i cataloghi separatamente dallo ZIP del codice. Copiali in languages/<codice>/ dell'app con il pacchetto core.json della stessa lingua. Se la traduzione manca, il testo resta in inglese. I lettori sono processi autonomi e non dispongono del traduttore delle schede.

## Preparare la distribuzione

Apri plugin.json e verifica id, author, name, kind, api e version. Puoi aggiungere description su una riga di massimo 500 caratteri. Usa un nome e una descrizione inglesi per la lingua di base. Per la versione del plugin usa tre numeri, ad esempio 0.1.0. Mantieni api a 1.

**Prepara ZIP…** controlla il progetto e include plugin.json e reader.py oppure workspace.py alla radice. Puoi includere i cataloghi del plugin. Controlla comunque il contenuto dei due sorgenti prima di condividerli. Per installare il codice scegli **Impostazioni > Plugin > Installa plugin da ZIP**. Seleziona lo ZIP del plugin e verifica i dati prima di confermare. Il programma usa l'ID del manifesto e seleziona il plugin disattivato. Non sovrascrive i plugin esistenti. Con il pacchetto del solo codice installa le traduzioni separatamente.

Il nome dello ZIP può includere la versione. Se Windows propone una cartella come io.github.alice.studio-0.1.0, togli -0.1.0 dal nome della cartella. Verifica che plugin.json si trovi direttamente in plugins/io.github.alice.studio/. Per l'installazione manuale crea plugins/<id> nell'app ed estrai lì i due file. Abilita il plugin da Impostazioni → Plugin. Dopo una modifica manuale ai file occorre riabilitarlo.

Per le traduzioni e le funzioni facoltative consulta il [riferimento API](README.md). Per le pubblicazioni con aggiornamenti automatici consulta [aggiornamenti firmati](UPDATES.md). La creazione dello ZIP non pubblica nulla.

## Se qualcosa non funziona

- **Invalid ID / reverse-domain**. Usa almeno tre segmenti in minuscolo separati da punti. Ogni segmento deve iniziare con una lettera. Evita spazi e trattini.
- **File già esistente**. Apri il plugin esistente oppure scegli un altro nome. Lo ZIP precedente rimane intatto.
- **ModuleNotFoundError**. Controlla che pip e Studio usino lo stesso Python. Le dipendenze interne all'editor richiedono la prova dentro l'app.
- **SyntaxError**. Apri il file e controlla la riga indicata e quella precedente.
- **Invalid JSON / Extra data**. Togli le stampe diagnostiche da stdout. Il lettore deve restituire un solo oggetto JSON.
- **Timeout**. Prova con il PNG sintetico. Evita richieste interattive e operazioni lunghe nel lettore.

## Tradurre a mano senza Plugin Studio

Ti bastano un editor di testo e i file JSON. Non serve eseguire il codice del plugin per tradurre. Lavora su una copia e conserva l'originale fuori da languages. Un aggiornamento del pacchetto può sostituire le modifiche locali.

### 1. Trova il file giusto

Parti dalla cartella dell'applicazione che contiene plugins e languages. Per l'italiano la struttura di esempio è questa.

    languages/
        it/
            core.json
            io.github.alice.studio.json

- **core.json** contiene i testi dell'app e rende la lingua disponibile nel menu. Se esiste già, conservalo. Per aggiungere la traduzione di una scheda basta il secondo file.
- **io.github.alice.studio.json** contiene i testi di una sola scheda. Sostituisci io.github.alice.studio con il valore esatto di id in plugin.json, sia nel nome del file sia in component. Non usare il nome visibile della scheda.
- Se ricevi un catalogo esistente, traduci solo i valori dentro translations. Conserva gli altri campi, compresi quelli degli aggiornamenti. Non modificare plugin.json o workspace.py.

### 2. Aggiungi una lingua se manca

Per una lingua nuova crea una cartella come fr, ja o pt-BR. Usa lo stesso codice, maiuscole comprese, nel campo language di tutti i file. Il nome visibile nel menu deriva da name di core.json. L'inglese è integrato. Non occorre una cartella en.

Esempio minimo per languages/it/core.json, da usare solo se il file manca. Con un catalogo parziale il resto dell'interfaccia rimane inglese.

```json
{
  "language": "it",
  "name": "Italiano",
  "component": "core",
  "translations": {
    "Review before exporting": "Controlla prima di esportare"
  }
}
```

Per partire da un'altra lingua, copia il relativo catalogo nella nuova cartella, aggiorna language e name e conserva le chiavi inglesi. Svuota i valori che non hai ancora tradotto. Per un pacchetto indipendente usa i quattro campi dell'esempio senza copiare la configurazione degli aggiornamenti di un altro autore.

### 3. Traduci una scheda

Esempio per languages/it/io.github.alice.studio.json. La prima frase è quella della scheda di esempio. Le altre mostrano come gestire valori variabili e testi ancora da tradurre.

```json
{
  "language": "it",
  "name": "Italiano",
  "component": "io.github.alice.studio",
  "translations": {
    "Hello, Visual Editor": "Ciao, Visual Editor",
    "Page {} of {}": "Pagina {} di {}",
    "Author: {NAME}": "Autore: {NAME}",
    "Save image": ""
  }
}
```

La frase a sinistra identifica il testo nel codice. Copiala esattamente, compresi spazi finali, punteggiatura e maiuscole. A destra scrivi la traduzione. Per aggiungere una voce mancante cerca in workspace.py una chiamata come L("Page {} of {}", page, total). Copia solo la frase tra virgolette. Puoi usare come chiavi anche nome e descrizione inglesi del manifesto. Una frase che il plugin non passa al traduttore richiede un intervento dello sviluppatore.

### 4. Controlla prima di salvare

- Mantieni tutti i segnaposto. In Pagina {} di {} il primo valore è la pagina corrente, il secondo è il totale. Non tradurre NAME dentro {NAME}. Il traduttore sostituisce automaticamente solo le coppie {}. I token con nome sono gestiti dal codice che li usa.
- Usa virgolette doppie, una virgola tra le voci e nessuna virgola dopo l'ultima. Evita commenti e chiavi duplicate. Per una virgoletta interna usa \" e per andare a capo usa \n.
- Salva come testo UTF-8 con estensione .json, evitando .json.txt. Il limite è 2.000.000 di byte per file e 4096 caratteri per traduzione. Evita il carattere < e il carattere nullo.
- Facoltativo, dalla cartella dell'app puoi controllare la sintassi senza inviare i testi online con questo comando. Il controllo non verifica i segnaposto o il nome del componente.

    python -m json.tool languages/it/io.github.alice.studio.json

### 5. Verifica nell'app

Chiudi e riapri AI Visual Editor. Scegli Settings → Language → Italiano e apri la scheda abilitata. Con il plugin di esempio dovresti leggere **Ciao, Visual Editor**. Torna all'inglese per confrontare i due testi.

- **La lingua non appare**. Controlla core.json, la corrispondenza tra cartella e language, il campo component impostato a core e un name non vuoto.
- **La scheda resta in inglese**. Verifica il percorso accanto a core.json, l'ID e la sintassi del catalogo. L'anteprima di Studio può leggere un catalogo anche senza core.json, mentre l'app richiede il pacchetto della lingua.
- **Solo alcune frasi restano inglesi**. Controlla chiavi, spazi, valori vuoti e segnaposto. Tre punti e il carattere di sospensione … sono diversi.
- **Vuoi condividere il lavoro**. Consegna al destinatario il solo JSON della scheda se possiede già il pacchetto di lingua. Per una nuova lingua includi anche core.json. I cataloghi sono separati dallo ZIP del codice.
