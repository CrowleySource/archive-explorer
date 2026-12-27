// The page in two languages. The English text is the key, so the code stays readable.
const ITALIAN = {
  // general
  "Views": "Sezioni", "Language": "Lingua", "Go to the content": "Vai al contenuto", "Close": "Chiudi",
  "Cancel": "Annulla", "Save": "Salva", "Delete": "Elimina", "Remove": "Togli", "Undo": "Annulla la scelta", "Add": "Aggiungi",
  "Accept": "Accetta", "Reject": "Rifiuta", "Change": "Modifica", "Confirm": "Conferma", "Download": "Scarica",
  "All": "Tutti", "Date": "Data", "Type": "Tipo", "Show": "Mostra", "Actions": "Azioni", "no date": "senza data",
  "Documents": "Documenti", "Names": "Nomi", "Network": "Rete", "Fonds and export": "Fondo ed esportazione",
  "Person": "Persona", "Place": "Luogo", "Organisation": "Ente",
  "People": "Persone", "Places": "Luoghi", "Organisations": "Enti",
  "{reviewed} of {documents} reviewed": "{reviewed} di {documents} revisionati",
  "Add documents": "Aggiungi documenti", "Reading {number} of {total}…": "Lettura {number} di {total}…",
  "Document added": "Documento aggiunto", "{total} documents added": "{total} documenti aggiunti",
  // list
  "List of documents": "Elenco dei documenti", "Document": "Documento",
  "Choose a document from the list.": "Scegli un documento dall'elenco.",
  "Search the documents": "Cerca nei documenti",
  "Search, for example: matrimonio in chiesa": "Cerca, per esempio: matrimonio in chiesa",
  "How to search": "Come cercare", "Similar meaning too": "Anche significato simile", "Exact words only": "Solo parole esatte",
  "Filter and sort": "Filtra e ordina", "From year": "Dall'anno", "To year": "All'anno", "Review": "Revisione",
  "To review": "Da revisionare", "Reviewed": "Revisionato", "Sort by": "Ordina per", "Last added": "Ultimi aggiunti",
  "Most doubtful first": "Prima i più dubbi", "1 document": "1 documento", "{total} documents": "{total} documenti",
  "Best answers first": "Prima le risposte migliori", "Show more": "Mostra altri",
  "Nothing found. Try other words or remove a filter.": "Nessun risultato. Prova altre parole o togli un filtro.",
  "The archive is empty. Add a scan to start.": "L'archivio è vuoto. Aggiungi una scansione per iniziare.",
  "1 doubt": "1 dubbio", "{doubtful} doubts": "{doubtful} dubbi",
  "“{found}” is similar to “{query}”": "«{found}» è simile a «{query}»",
  "Remove the filter {text}": "Togli il filtro {text}",
  // document
  "Parts of the document": "Parti del documento", "Text and names": "Testo e nomi", "Description": "Descrizione",
  "History": "Cronologia", "Back to the list": "Torna all'elenco", "{open} names to check": "{open} nomi da controllare",
  "Open the review again": "Riapri la revisione", "Mark as reviewed": "Segna come revisionato",
  "Marked as reviewed": "Segnato come revisionato", "Review opened again": "Revisione riaperta",
  "Delete this document?": "Eliminare questo documento?",
  "The scan, the text and all corrections of “{name}” are lost. This cannot be undone.":
    "La scansione, il testo e tutte le correzioni di «{name}» andranno persi. Non si può tornare indietro.",
  "Document deleted": "Documento eliminato",
  "Suggested by the program": "Proposto dal programma", "Confirmed by you": "Confermato da te",
  "Correct the text": "Correggi il testo", "Accept all names": "Accetta tutti i nomi",
  "You have corrected this text.": "Hai corretto questo testo.",
  "Go back to the text read by the program": "Torna al testo letto dal programma",
  "Read with {confidence}% confidence: compare it with the scan": "Letto con sicurezza {confidence}%: confrontalo con la scansione",
  "doubtful": "dubbio", "suggested": "proposto", "accepted": "confermato", "Chosen name": "Nome scelto",
  "written “{written}”": "scritto «{written}»", "Confirmed": "Confermato", "Who is it?": "Chi è?",
  "Other documents": "Altri documenti", "“{name}” accepted": "«{name}» accettato", "“{name}” rejected": "«{name}» rifiutato",
  "“{name}” is a suggestion again": "«{name}» è di nuovo una proposta",
  "Full name, or date as 1912-03-12": "Nome completo, o data come 1912-03-12",
  "Mark “{text}” as:": "Segna «{text}» come:", "Name added": "Nome aggiunto",
  "Accept all names?": "Accettare tutti i nomi?",
  "1 name is doubtful. It is better to check it first.": "1 nome è dubbio. È meglio controllarlo prima.",
  "{doubts} names are doubtful. It is better to check them first.": "{doubts} nomi sono dubbi. È meglio controllarli prima.",
  "Check first": "Controlla prima", "Accept all": "Accetta tutti", "All names accepted": "Tutti i nomi accettati",
  "Names in this document": "Nomi in questo documento", "Rejected": "Rifiutati", "Restore this suggestion": "Ripristina questa proposta",
  "These words are not in the text, or already have a name": "Queste parole non sono nel testo, o sono già un nome",
  "Add a name that was missed, as it is written in the text": "Aggiungi un nome mancante, com'è scritto nel testo",
  "Text saved. Names were looked for again, your decisions are kept.": "Testo salvato. I nomi sono stati cercati di nuovo, le tue scelte restano.",
  "Compare with the scan and correct the text": "Confronta con la scansione e correggi il testo", "Save the text": "Salva il testo",
  "The text read by the program is back": "È tornato il testo letto dal programma",
  // why a name was found, and why it was linked
  "Found by a rule for dates": "Trovato da una regola per le date",
  "Found by a rule for the names of institutions": "Trovato da una regola per i nomi di enti",
  "Found by a rule for streets": "Trovato da una regola per le strade",
  "Found because of the title before it": "Trovato grazie al titolo che lo precede",
  "Found in a greeting": "Trovato in un saluto",
  "Found before the date at the start of a line": "Trovato prima della data, a inizio riga",
  "Found in a column of a table": "Trovato in una colonna di una tabella",
  "Found in the list of places": "Trovato nell'elenco dei luoghi",
  "Found in the list of first names": "Trovato nell'elenco dei nomi di battesimo",
  "Found by the language model": "Trovato dal modello linguistico", "Added by you": "Aggiunto da te",
  "The surname is written first": "Il cognome è scritto prima del nome",
  "The spelling is almost the same as another name: check that it is the same":
    "La grafia è quasi uguale a un altro nome: controlla che sia lo stesso",
  "Only one full name in the archive fits": "Un solo nome completo dell'archivio corrisponde",
  "Several full names fit: this one is in the same document": "Più nomi completi corrispondono: questo è nello stesso documento",
  "Several full names fit: this one is by far the most frequent": "Più nomi completi corrispondono: questo è di gran lunga il più frequente",
  "Several full names fit, so nothing was chosen": "Più nomi completi corrispondono, quindi non è stato scelto nulla",
  "The scan is hard to read here ({confidence}% confidence)": "Qui la scansione si legge male (sicurezza {confidence}%)",
  // history
  "File added": "File aggiunto", "Text read by the OCR": "Testo letto dall'OCR", "Names looked for": "Nomi cercati",
  "Text corrected": "Testo corretto", "Original text restored": "Testo originale ripristinato", "Name accepted": "Nome accettato",
  "Name rejected": "Nome rifiutato", "Decision removed": "Scelta annullata", "Description changed": "Descrizione modificata",
  "{confidence}% average confidence": "sicurezza media {confidence}%",
  "{count} new, {decisions_kept} of your decisions kept": "{count} nuovi, {decisions_kept} tue scelte mantenute",
  "When": "Quando", "Who": "Chi", "What": "Che cosa", "archivist": "archivista",
  "Fingerprint of the original file (SHA-256):": "Impronta del file originale (SHA-256):",
  // scan
  "Scan. Use the arrow keys to move when it is enlarged.": "Scansione. Usa le frecce per spostarti quando è ingrandita.",
  "Scan of page {page}. The text is beside it.": "Scansione della pagina {page}. Il testo è accanto.",
  "Smaller": "Rimpicciolisci", "Larger": "Ingrandisci", "Page before": "Pagina precedente", "Next page": "Pagina successiva",
  "Page {page} of {pages}": "Pagina {page} di {pages}", "Click a word to find it in the text": "Clicca una parola per trovarla nel testo",
  // description
  "Reference code": "Segnatura", "Title": "Denominazione o titolo", "Level of description": "Livello di descrizione",
  "Extent": "Consistenza", "Creator": "Soggetto produttore", "Scope and content": "Ambiti e contenuto",
  "Conditions of access": "Condizioni di accesso", "Notes": "Note", "Type of document": "Tipo di documento",
  "Series": "Serie", "Addressee": "Destinatario", "Archive or institution that keeps it": "Istituto di conservazione",
  "Administrative or biographical history": "Storia istituzionale o biografica",
  "from typical words in the text": "da parole tipiche nel testo", "from the date at the start of a line": "dalla data a inizio riga",
  "from a formula of official documents": "da una formula dei documenti ufficiali", "from the heading": "dall'intestazione",
  "the first date in the text": "la prima data nel testo", "from the letterhead": "dalla carta intestata",
  "from the signature": "dalla firma", "from the greeting": "dal saluto",
  "composed from type, names and date": "composto da tipo, nomi e data", "from the names found": "dai nomi trovati",
  "from the number in this archive": "dal numero in questo archivio",
  "one file is taken as one document": "un file è considerato un documento", "from the number of pages": "dal numero di pagine",
  "the language used to read the scan": "la lingua usata per leggere la scansione", "from the type of document": "dal tipo di documento",
  "from the documents in the archive": "dai documenti dell'archivio", "none": "nessun indizio",
  "Suggested": "Proposta", "Show on the scan": "Mostra sulla scansione",
  "The program suggested: {value}": "Il programma proponeva: {value}",
  "Missing: required by the standard": "Manca: richiesto dallo standard", "“{field}” saved": "«{field}» salvato",
  "Still missing: {fields}": "Manca ancora: {fields}",
  "The six essential elements are filled in, but some are only suggestions.": "I sei elementi essenziali sono compilati, ma alcuni valori sono solo proposte.",
  "The six essential elements are confirmed.": "I sei elementi essenziali sono confermati.",
  "Confirm all suggestions": "Conferma tutte le proposte", "All suggestions confirmed": "Tutte le proposte confermate",
  // names
  "The program joins different spellings of the same name. Correct it here: your choice is valid for the whole archive and is never overwritten.":
    "Il programma unisce le diverse grafie dello stesso nome. Correggilo qui: la tua scelta vale per tutto l'archivio e non viene mai sovrascritta.",
  "Find a name": "Trova un nome", "No names found.": "Nessun nome trovato.", "Name": "Nome", "Also written": "Scritto anche",
  "Showing the first {most} of {total}. Write a name above to find the others.": "Sono mostrati i primi {most} di {total}. Scrivi un nome qui sopra per trovare gli altri.",
  "Show the {count} documents about {name}": "Mostra i {count} documenti su {name}", "{name} is someone else": "{name} è un'altra persona",
  "separate": "separa", "Rename or merge": "Rinomina o unisci", "“{name}” is now “{target}”": "«{name}» ora è «{target}»",
  "“{spelling}” is no longer linked to “{name}”": "«{spelling}» non è più collegato a «{name}»",
  "Rename or merge “{name}”": "Rinomina o unisci «{name}»",
  "Write a new name, or choose an existing one to join them": "Scrivi un nuovo nome, o scegline uno esistente per unirli",
  "Your decisions": "Le tue scelte", "“{name}” stays separate": "«{name}» resta separato",
  "“{name}” means “{target}”": "«{name}» sta per «{target}»", "Undo: {name}": "Annulla: {name}",
  // network
  "Two names are linked when they are in the same document. This shows who appears together, not that they knew each other.":
    "Due nomi sono collegati quando sono nello stesso documento. La rete mostra chi compare insieme, non che si conoscessero.",
  "Only the {shown} most frequent of {total} names are drawn.": "Sono disegnati solo i {shown} nomi più frequenti su {total}.",
  "No names to draw.": "Nessun nome da disegnare.", "{name}, {documents} documents": "{name}, {documents} documenti",
  "Network of names": "Rete di nomi",
  "Choose a name to see its links. The view “Names” has the same information as a table.": "Scegli un nome per vedere i suoi collegamenti. La sezione «Nomi» offre un elenco in forma di tabella.",
  "Show the document": "Mostra il documento", "Show the {documents} documents": "Mostra i {documents} documenti",
  "In the same documents:": "Negli stessi documenti:",
  // fonds and export
  "Finding aid for archival software: fonds, series and documents.": "Strumento di ricerca per i software d'archivio: fondo, serie e documenti.",
  "Linked data with the ontology of the International Council on Archives.": "Dati collegati con l'ontologia del Consiglio internazionale degli archivi.",
  "One row for each document, for a spreadsheet.": "Una riga per documento, per un foglio di calcolo.",
  "Describe the archive as a whole. The documents are grouped in series below it.": "Descrivi l'archivio nel suo insieme. I documenti sono raggruppati in serie al suo interno.",
  "Export": "Esportazione", "Only what has been confirmed by an archivist": "Solo ciò che un archivista ha confermato",
  "Without this, the files also contain suggestions. Each document says which values nobody has checked.":
    "Senza questa opzione i file contengono anche le proposte. Ogni documento dice quali valori nessuno ha controllato.",
  "Start of the web addresses": "Inizio degli indirizzi web",
  // messages of the server
  "The program does not answer. Is it still running?": "Il programma non risponde. È ancora in funzione?",
  "Some values are not valid": "Alcuni valori non sono validi", "Document not found": "Documento non trovato",
  "Name not found": "Nome non trovato", "Name not found in this document": "Nome non trovato in questo documento",
  "Page not found": "Pagina non trovata", "This file is already in the archive": "Questo file è già nell'archivio",
  "The file is larger than 20 MB": "Il file supera i 20 MB", "The text cannot be empty": "Il testo non può essere vuoto",
  "Unknown status or type": "Stato o tipo sconosciuto", "Choose a part of the text and a type": "Scegli una parte del testo e un tipo",
  "This part of the text already has a name": "Questa parte del testo è già un nome",
  "Write the date as 1912, 1912-03 or 1912-03-12": "Scrivi la data come 1912, 1912-03 o 1912-03-12",
  "Write the date as 1912, 1912-03, 1912-03-12 or 1912/1915": "Scrivi la data come 1912, 1912-03, 1912-03-12 o 1912/1915",
  "The first date must be before the second": "La prima data deve venire prima della seconda",
  "The level must be fonds, series, file or item": "Il livello deve essere fonds, series, file o item",
  "Write the language as a three-letter code, for example ita": "Scrivi la lingua come codice di tre lettere, per esempio ita",
  "Another document already has this reference code": "Un altro documento ha già questa segnatura",
  "Write the name to use": "Scrivi il nome da usare", "There is no decision about this name": "Non c'è nessuna scelta su questo nome",
  "Reading this page took too long": "La lettura di questa pagina ha richiesto troppo tempo",
  "This is not a text file": "Questo non è un file di testo", "The image has too many pixels": "L'immagine ha troppi pixel",
  "The file is damaged or is not what its name says": "Il file è danneggiato o non è del tipo indicato dal nome",
  "Use a PNG, JPG, TIFF, PDF or TXT file": "Usa un file PNG, JPG, TIFF, PDF o TXT",
  "No text could be read from this file": "Non è stato possibile leggere alcun testo da questo file",
  "The text is too long for one document": "Il testo è troppo lungo per un documento",
  "The file has more than 30 pages": "Il file ha più di 30 pagine",
};
// The names of the document types are Italian in the data.
const ENGLISH = { lettera: "Letter", telegramma: "Telegram", verbale: "Minutes", registro: "Register", ricevuta: "Receipt",
  certificato: "Certificate", avviso: "Notice", documento: "Other" };

let language = read();
export const missing = new Set(); // texts without a translation, used by the tests

function read() {
  try {
    const saved = localStorage.getItem("language");
    if (saved === "it" || saved === "en") return saved;
  } catch { /* storage can be blocked */ }
  return navigator.language.startsWith("it") ? "it" : "en";
}

export const currentLanguage = () => language;

export function setLanguage(code) {
  language = code;
  document.documentElement.lang = code;
  try { localStorage.setItem("language", code); } catch { /* storage can be blocked */ }
}

/** Translate a text and fill in the values: t("{total} documents", { total: 4 }) */
export function t(text, values = {}) {
  let result = text;
  if (text in ENGLISH) result = language === "it" ? text[0].toUpperCase() + text.slice(1) : ENGLISH[text];
  else if (language === "it" && text) {
    if (!(text in ITALIAN)) missing.add(text);
    result = ITALIAN[text] || text;
  }
  return result.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
}
