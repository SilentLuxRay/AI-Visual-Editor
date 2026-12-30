# AI Visual Editor • Plugin SDK 0.3

Experimental API 1 for independent developers. Readers process one image per request. Workspaces provide their own interactive Qt page. The two contracts are separate.

## Public workspace contract · API 1, SDK 0.3

The Windows workspace runtime provides Python 3.10+ syntax, PySide6 Essentials (QtCore, QtGui, QtWidgets), Pillow (PIL), and the two public lingue functions below. Use Python 3.13 for the reference development environment. The separate image_reader process provides Pillow and the standard library only. Third-party pip packages are not guaranteed. No custom image header parser is needed.

A workspace exports create_workspace(host) returning a new parentless QWidget. Read the Editor document when the user clicks a button, as the selection may change between calls. Use the GUI thread. Manga, Collage and Gallery have their own documents. These methods operate on the main Editor only. Older hosts may lack these methods. Check hasattr(host,"get_document_size") before enabling a command that needs them.

| Method | Contract |
|---|---|
| host.get_document_size() | (width, height) in pixels or None. No image decoding. |
| host.get_current_image() | Independent Pillow RGBA image of the visible composition including overlays, or None. Editing the copy has no effect on the document. |
| host.get_selected_layer() | Detached dict or None. Keys are index (zero based), role, x, y, angle, scale, opacity, visible, locked, flip_x, flip_y. |
| host.get_output_folder() | pathlib.Path for image publication. May not exist. No files are created. |
| host.get_current_language() | Current app locale even when a plugin falls back to English. |
| host.add_layer(image, save_to=None) | Supply an absolute local PNG, JPEG, BMP or WebP path, or a Pillow image. For Pillow use keyword save_to with a new absolute PNG path, or let the user choose one. Returns the new layer dict or None on cancel. Keep this file for project reopening. |
| host.edit_selected_layer(**changes) | One undo step. Integers x and y from -100000 to 100000 px, scale 1–2000 percent, angle -360 to 360 degrees, opacity 0–100 percent. visible, flip_x and flip_y are bool. Flip only images. No scaling text, rotating frames or modifying locked layers. Returns updated dict. |
| host.resize_canvas(width,height) | Resize canvas from top left without resampling or deleting layers. Returns the new size. |

Each effective write is a separate undo step. Undo does not delete a backing PNG. Dimensions are 1–65535 per axis, up to 64 million pixels. Handle ValueError, RuntimeError, OSError and MemoryError. Do not retain internal editor references or mutate private state. Preview starts with a synthetic 640 x 480 document and temporary output folder. It simulates the methods without project history or pixel-perfect Qt rendering. Verify real projects in the editor.

### Languages and events

Use from lingue import translator, get_current_language. Set L = translator("org.example.demo") using your exact manifest ID. L("Width") looks up a phrase, L("Width: {}", w) substitutes values in order. Missing, invalid and empty translations fall back to English. get_current_language() returns a locale such as en or it. Set initial labels in the constructor. After changing language the editor loads catalogs, refreshes standard controls and calls language_changed(self) without arguments on each already created workspace, including hidden tabs. Rebuild dynamic labels there without resetting fields or editing user data. Unopened workspaces see the current locale on first creation. Preview language is selected on launch.

### Full installation and signed updates

    python ave.py pack org.example.demo dist/demo-full.zip --full
    python ave.py pack org.example.demo dist/demo-code.zip

Full packages add only languages/<locale>/<id>.json for this ID. For installed plugins the source is the sibling languages directory next to plugins. For standalone projects use the languages folder inside the plugin. In Studio choose Yes when prompted to include translations. Install full archives through Settings > Plugins > Install plugin from ZIP. Existing identical catalogs are kept, different ones block installation. No core language is installed. A locale requires an existing core.json in the app. Use code only for signed plugin updates. Existing plugins keep API 1 and their version numbers.

## Plugin Studio

[Guida in italiano](GUIDA.md) · [Signed updates](UPDATES.md)

Extract the kit. Install Python 3.10+ and run these commands from the kit folder.

    python -m pip install PySide6-Essentials Pillow
    python studio.py --en

On Windows you can also double-click Plugin Studio.cmd. The interface follows the system language (English or Italian). Use --it for Italian. You can edit the files in any code editor. The kit does not require the main application.

### Build a reader

1. Select **Image reader**. Enter Alice and Dimensions. Review the suggested ID and replace the example namespace with your own. Choose **Create in…** and select a parent folder. **Open plugin…** resumes work in a folder containing plugin.json.
2. **Check** inspects the manifest and Python syntax. **Run** executes your code with your account permissions. Only run trusted plugins. The sample reports PNG and 640 × 480 pixels. **Choose image…** runs it on an existing file.
3. Open reader.py with **Code editor**. Replace the return line inside the with block with the line below. Preserve indentation. Save and run again. Expect 307200 pixels.

        return {"text": f"{image.width * image.height} pixels"}

### Build a workspace

Create another plugin using **Workspace** and a different ID. Replace workspace.py with this example. Run it, click the button and close the preview before testing again.

    from PySide6.QtWidgets import QPushButton

    def create_workspace(host):
        button = QPushButton("Click me")
        button.clicked.connect(lambda: button.setText("It works!"))
        return button

The preview supplies a plain QMainWindow in a separate process with your user permissions. It simulates the public host API and supports the workspace translator. Verify host-specific features in a development installation.

### Code editor and translation workflow

Open **Code editor** to edit the Python entry or plugin.json. Ctrl+F searches, Enter finds the next match, Ctrl+S saves and Ctrl+Z undoes changes. F4 checks syntax, jumps to a reported error line and saves syntactically valid files before checking the project. F5 checks and runs trusted code. Results appear below the source.

For a workspace select a locale such as it, click inside "Hello, Visual Editor" and press Ctrl+L (**Mark string**). The editor inserts the translator binding and wraps the literal in L(...). Enter a translation in the second column, choose **Save catalog**, then Ctrl+S for the code. Cancel leaves the source edit available to undo. F5 previews the chosen locale. Select en for English.

**Sync translations** collects static L calls, plugin name and description. Existing entries are retained. Empty translations fall back to English. For dynamic text use L("Page {} of {}", page, total) and preserve both placeholders in order. Dynamic keys and f-strings are not extracted. Only mark display strings. Readers run independently without the workspace translator.

For standalone projects the catalog is stored under languages/<code>/<id>.json inside the plugin folder. Under plugins/<id> it is stored in the application's sibling languages directory. Check the displayed destination before saving. For manual installation ship translations separately from the code archive and install next to the matching core.json.

### Package and troubleshoot

Choose **Build ZIP…** to create a new archive with plugin.json and the entry script at its root and optional catalogs. Review both files for personal data. Use **Settings > Plugins > Install plugin from ZIP** for new plugins. Review the ID before confirming. The plugin stays disabled. Existing installations are preserved. For code-only packages install translations separately. Extract into plugins/<id>/ for manual installation. If Windows suggests io.github.alice.studio-0.1.0, remove the version suffix. The expected path is plugins/io.github.alice.studio/plugin.json. Existing archives are preserved. Nothing is uploaded.

For syntax errors check the indicated line and the preceding one. For missing modules install dependencies in the same interpreter as Studio. If a reader returns invalid JSON, send logs to stderr. On timeout try the built-in PNG first. For invalid IDs see the rules below.

### Terminal equivalents

    python ave.py run io.github.alice.dimensions
    python ave.py run io.github.alice.dimensions --image sample.png
    python ave.py run io.github.alice.studio
    python ave.py run io.github.alice.studio --headless
    python ave.py pack io.github.alice.studio studio-0.1.0.zip

Headless mode tests creation of the widget without interaction. Only new, check and pack require just the standard library.

## Quick start

Extract this kit and open a terminal in the folder containing ave.py. Use Python 3.10 or later. No editor source, account or registration is needed.

```text
python ave.py new io.github.alice.dimensions --author Alice --name Dimensions
python ave.py check io.github.alice.dimensions
```

Replace alice with your own namespace before distributing. Edit reader.py, then run check again. The check command reads the manifest and parses Python syntax without running the reader. It cannot certify behavior or safety.

## Identity and installation

Use a domain you control in reverse order or your own GitHub namespace, followed by a stable plugin key. Use at least three dot-separated segments, each starting with a lowercase ASCII letter, then lowercase letters, digits or underscores. Maximum 48 characters per segment and 120 overall. Avoid Windows reserved names. Folder name and id must match exactly. Keep the ID unchanged across releases. Display names may overlap. Author names and IDs are self-declared, not verified.

A reader needs plugin.json and reader.py. A workspace needs plugin.json and workspace.py. Copy it under the development host's plugins directory. Never overwrite another author's folder. Refresh the list, inspect the source, then enable the plugin. Replacing the script or manifest requires reactivation. Legacy short IDs are accepted by the host only for compatibility.

## Manifest

```json
{"id":"io.github.alice.dimensions","api":1,"kind":"image_reader","version":"0.1.0","author":"Alice","name":"Dimensions"}
```

Use UTF-8. Name and author are printable, nonempty strings of up to 60 characters. Version has three numeric components. API is an integer independent of the plugin version. Unsupported APIs are disabled. Keep the manifest within 8192 bytes and the script within 1000000 bytes.

## Process protocol

The Windows host starts a fresh Python 3.10 process using -I -B with Pillow available. Use a single self-contained script. Read one UTF-8 JSON line from stdin with the absolute path of a user-selected PNG, JPEG or WebP.

```json
{"path":"C:/Images/sample.png"}
```

Write exactly one UTF-8 JSON object to stdout. Return either a text report or a user-facing error. Do not print logs to stdout.

```json
{"text":"PNG | 1280 × 720 px"}
```

```json
{"error":"Unable to read this image."}
```

Exit within 10 seconds, with status zero and at most 512000 bytes of output. Test on synthetic files, including malformed inputs. Treat media and metadata as private. Do not modify the source, transmit data or persist personal information. Readers run with user permissions. A separate process is not a security sandbox.


## Workspace API 1 (experimental)

Run these commands from the kit folder.

    python ave.py new io.github.alice.studio --author Alice --name Studio --kind workspace
    python ave.py check io.github.alice.studio

Install the resulting folder in plugins, then enable it in Settings → Plugins. Use the tab or the Other menu. A workspace contains plugin.json and workspace.py. The check command reads the source without executing it. The editor checks the manifest and entry file against the enabled digest before the first launch. Changing either requires enabling the plugin again.

Define create_workspace(host) in workspace.py. Return a new parentless PySide6 QWidget. The host takes ownership. The widget is created on first use and retained between tabs. The host argument is the application window. Its internal attributes are experimental and may change. The optional Manga plugin ships separately from the SDK and uses private editor components.

Project commands require the complete method set new(), openProject(), save(another=False). Optional undo(), redo(), export() and hide_page() receive Ctrl+Z, Ctrl+Y, Ctrl+E and Ctrl+H while this page has focus. Define ok() to handle unsaved work before closing or disabling. Return False to cancel. A workspace without ok() is treated as safe to discard. Release resources when the widget is destroyed.

Workspace code runs inside the editor with the current account's permissions. It can access private data and affect application stability. Only install trusted plugins. Keep executable plugin code in the single entry file. The digest does not cover external dependencies. Validation is not a security review.

### Apertura globale dei progetti

Un workspace può dichiarare nel plugin.json il campo facoltativo `"project_extensions": [".myproject"]` e implementare `openProject(path=None)` sul widget. Ctrl+O elenca i formati dei workspace attivi anche se collocati in Altro. Dopo la selezione, l'app attiva il workspace e passa il percorso come stringa. Il plugin deve verificare il contenuto e chiedere conferma prima di sostituire modifiche non salvate.

Usa fino a 8 estensioni univoche, con punto seguito da una lettera minuscola ASCII e fino a 20 lettere minuscole ASCII o cifre. .avegrid e .aveproject sono riservate. Se due plugin attivi dichiarano lo stesso formato, l'apertura viene bloccata per evitare ambiguità.

### Descrizione e cartelle condivise

Il campo facoltativo description di plugin.json contiene una descrizione in testo semplice, fino a 500 caratteri stampabili su una riga. L'elenco mostra la descrizione quando selezioni il plugin anche se disattivato. Un workspace può implementare can_change_folders() per restituire False o sollevare ValueError durante un lavoro in corso e folders_changed() per aggiornarsi dopo il salvataggio delle cartelle.

### Language packs

English is built in. Install a UTF-8 JSON file in languages/<code>/core.json next to editor.py to make a language available in Settings → Language. Use a short locale code such as it or pt-BR. Add independent plugin translations in languages/<code>/<plugin-id>.json. Restart after adding a new language. Translation packs contain data only and never require plugin activation.

Example for languages/it/io.github.alice.example.json

```json
{
  "language": "it",
  "name": "Italiano",
  "component": "io.github.alice.example",
  "translations": {
    "Open example": "Apri esempio",
    "Selected files: {}": "File selezionati: {}"
  }
}
```

For the application pack use component "core". Preserve the English keys exactly, including whitespace, {} in argument order and named tokens such as {NAME}. Use plain text without markup. The app skips invalid packs and falls back to English for missing strings. Limits are 2 MB per file and 4096 characters per translated string.

In workspace.py use the same component ID as in plugin.json.

```python
from lingue import translator
L = translator("io.github.alice.example")
button.setText(L("Open example"))
label.setText(L("Selected files: {}", count))
```

Keep the plugin name and description in English in plugin.json. Add the same English strings as keys in the translation file. For dynamic controls define language_changed(self) on the returned widget to reapply labels, combo items and counters without changing the model. Never translate user data or use translated UI strings as file format identifiers.

## Optional update feeds

See [Signed updates](UPDATES.md) for signing, hosting and the verified update exception to manual reactivation.

## Manual translation without Studio

Use a UTF-8 text editor. Back up the original files outside languages before editing. Package updates can replace local changes. You do not need to run a plugin to translate its catalog.

### Choose the catalog

Start in the application folder containing languages and plugins. If languages/it/core.json exists, leave it in place when adding a workspace translation. Create languages/it/io.github.alice.studio.json beside it. Replace io.github.alice.studio in the filename and component with the exact id from plugin.json. For an existing catalog edit only the values in translations. Preserve the remaining fields, including any update settings.

### Register a new language

Only if the language is missing, create its directory and core.json. Use the same locale everywhere, including case, for example fr, ja or pt-BR. The name in core.json appears in Settings → Language. English is built in. This minimal Italian example leaves other application strings in English.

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

### Translate the workspace

Use this example for languages/it/io.github.alice.studio.json. The first entry matches the workspace template. The remaining entries illustrate placeholders and English fallback.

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

Copy English keys exactly, including whitespace, case and punctuation. To find missing keys look for literal strings passed to L in workspace.py. For L("Page {} of {}", page, total) use only the quoted text. The English name and description in plugin.json can also be keys. Ask the developer to expose any unmarked UI strings. Do not edit the Python source or manifest to translate them.

Keep all {} placeholders in order and preserve named tokens such as {NAME} exactly. The translator fills {} in sequence. Named tokens are handled by the calling code. Leave unfinished values empty. When creating an independent language pack from another locale, retain the English keys, clear untranslated values, change language and name and omit the original publisher's update settings.

### Validate and install

Use double quotes, escape internal quotes with \" and line breaks with \n. Avoid duplicate keys, comments and trailing commas. Save as UTF-8 JSON, not .json.txt. Limit each file to 2,000,000 bytes and each translation to 4096 characters. Avoid < and NUL. For a local syntax check run this command from the application folder.

    python -m json.tool languages/it/io.github.alice.studio.json

Restart the application. Select Settings → Language → Italiano and open the enabled sample workspace. Expect **Ciao, Visual Editor**. Switch back to English to compare.

- **Missing language**. Check core.json, its name, component and language directory. Studio preview can work without a core catalog. The application requires one.
- **Entire workspace in English**. Check the JSON syntax, filename, location beside core.json and component ID.
- **One untranslated entry**. Check spelling, spaces, empty values and placeholder counts. Three dots differ from … .
- **Sharing**. Send just the workspace JSON if the recipient already has the language. Include core.json for a new language. Keep translations separate from the plugin code ZIP.
