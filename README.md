# AI Visual Editor 3

**Prepare AI artwork for publication on Windows.** Save the prompt in a separate text file, add a signature, make a framed thumbnail and export a clean image. Keep the original file for future edits.

[**Download 3.0.0 for Windows x64**](https://github.com/SilentLuxRay/AI-Visual-Editor/releases/download/v3.0.0/AI-Visual-Editor-3.0.0-Win64.zip) · [Release notes](https://github.com/SilentLuxRay/AI-Visual-Editor/releases/latest) · [Italiano](#italiano) · [Plugin SDK](Sviluppo/SDK/README.md)

![AI Visual Editor 3 with a sunset illustration, signature layer and transform controls](screenshots/v3-editor.png)

## First launch

1. Download the **Win64 ZIP** above. Extract the entire folder somewhere writable. The portable package includes Python and the media tools.
2. Run **AI Visual Editor 3.exe**. Choose **Settings → Language** to switch from English to Italian.
3. Put your transparent PNG signatures in `app/resources/signatures`. Load an image in **Editor**, choose a signature and drag it into position.
4. Choose **Export**. Check the preview and the text report before sharing. The report can contain prompts, model names and links.

**Coming from 2.38?** Install 3.0 in a separate folder. The 2.x updater can replace just one Python script. It cannot install the 3.x runtime. Keep your old installation and copy your personal assets separately. [Version 2.38](https://github.com/SilentLuxRay/AI-Visual-Editor/releases/tag/v2.38) remains available.

## One image, several exports

The Editor reads supported Stable Diffusion and ComfyUI metadata before exporting. Use layers for signatures, frames, rating badges, text and mosaic censorship. Drag handles to resize graphics proportionally or enter exact values in the sidebar. Save an editable project to revisit the composition.

With a source named `Solstice.png`, a signature named `North_minimal.png` and a circular frame with a gold texture, you can get these files.

| File | Contents |
| --- | --- |
| `Solstice_North.png` | Main image with generation metadata removed |
| `Solstice_North.txt` | Formatted report using your publication profile |
| `Solstice_Circle_Gold_North.png` | Separate thumbnail with the chosen shape and texture |

The Editor skips existing filenames, even if the contents differ. Choose a new destination to keep a revised main image. For another thumbnail, change the frame and export again. Visible censorship routes the export to `Immagini/cens` and adds `_censored` to the base name.

## Collage

![Collage with four illustrations and the Layout sidebar](screenshots/v3-collage.png)

Start with a grid, one row, one column or a free layout. **Fit all** keeps each image in view. **Fill all** covers each cell. Adjust spacing, corners, page color and individual borders. Save the layout for future contact sheets. The **Layers** panel collects photos, signatures, copyright and text with controls for the selected item.

## Gallery

![Gallery with the four media sections, search, tags and Open in Editor](screenshots/v3-gallery.png)

Browse images, censored images, videos and 3D models separately. Search filenames or use `#` for tags. The search matches `red_eyes`, `red eyes` and `redeyes`. Copy public tags for posting and keep private tags for local searches.

Select a picture and choose **Open in Editor** to create a fresh composition. **Show in folder** selects the file in Windows Explorer. The Gallery can hide frame crops and thumbnails. An exported image is flattened. Reopen the project to recover editable layers.

## Optional workspaces

Enable the included plugins in **Settings → Plugins**. Choose whether a plugin appears as a tab or under **More**.

| Plugin | What you can do |
| --- | --- |
| Manga | Create a cover, arrange panels and layered artwork, add speech bubbles and page numbers, reorder pages and export an entire book as a PDF or a sequence of images. |
| Video and 3D models | Process MP4, MOV, MKV, GLB and self-contained glTF files. Extract supported ComfyUI workflows into separate JSON files and remove personal notes. Review the JSON before sharing. |

## Updates and local files

Open **Settings → Updates → Check now**. Select individual components or update all, then restart. Startup checks and automatic installation of official updates are optional. The core, Manga, Video and 3D models and Italian language pack have separate versions. Official updates use signed release entries and SHA-256 checks. A runtime change may require a new portable ZIP.

Third-party plugins can provide their own update feeds. Approve only publishers you trust. Workspace plugins run code inside the application.

| Keep when moving or backing up | What it stores |
| --- | --- |
| `app/profilo/` | Publication settings, model links, text presets, parameters and tag archive |
| `app/preferenze.ini` | Local preferences and paths |
| `app/resources/` | Signatures, frames, shapes, masks, extras and ratings |
| `Output/` | Exported media and reports, unless you selected other destinations |

Close the program before copying files. Also back up projects, linked originals and any custom asset folders. When moving from a 3.0 release candidate, transfer your personal data and keep the new application code and official plugins.

## Italiano

[Scarica il pacchetto Windows x64](https://github.com/SilentLuxRay/AI-Visual-Editor/releases/download/v3.0.0/AI-Visual-Editor-3.0.0-Win64.zip), estrailo in una nuova cartella e avvia **AI Visual Editor 3.exe**. Scegli **Settings → Language → Italiano**. Se usi la 2.38, conserva la vecchia installazione separata. Il suo aggiornamento interno non installa il nuovo ambiente della 3.0.

In **Impostazioni → Plugin** puoi attivare Manga e Video e modelli 3D. In **Impostazioni → Aggiornamenti** puoi verificare le nuove versioni e scegliere se effettuare il controllo all’avvio. Prima di spostare l’app conserva profilo, preferenze, risorse, progetti, originali e cartelle di output.

## Developers

The version 3 source is in [Sviluppo](Sviluppo). The root-level `processore_immagini.py` remains available for the legacy 2.x updater. See [build instructions](BUILD.md), [Plugin SDK](Sviluppo/SDK/README.md), [guida italiana](Sviluppo/SDK/GUIDA.md) and [signed updates](Sviluppo/SDK/UPDATES.md).

AI Visual Editor is distributed under the [MIT license](LICENSE). See [third-party notices](THIRD_PARTY.md) for bundled dependencies.
