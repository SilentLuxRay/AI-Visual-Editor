# Signed updates for AI Visual Editor 3

Updates are optional. A plugin without an update source stays manual. The first installation is manual. Provide the public key fingerprint or the full public key through a separate trusted channel so users can verify the publisher. A signature identifies the signing key. It does not certify that a plugin is safe to run.

## Publisher workflow

1. Install the signing dependency with `python -m pip install cryptography`. Use a private folder outside the repository and distribution directory for the encrypted key. Keep a secure backup.
2. Run `python sign_update.py /private/path/author.pem --generate` and enter a password twice. The tool prints the public Ed25519 key as Base64.
3. Add both fields below to the original plugin.json alongside the normal ID, API and version. Replace the placeholders.

```json
{
  "update_url": "https://example.org/updates.json",
  "update_key": "BASE64_PUBLIC_KEY"
}
```

4. For each release increase the manifest version (X.Y.Z), keep the ID, plugin kind, source URL and key unchanged and run `python SDK/ave.py check plugins/org.example.demo`. A key or URL change requires manual installation and renewed consent.
5. ZIP only plugin.json and either reader.py or workspace.py at the archive root. Use the same ID as the installation folder. Upload the ZIP at a versioned HTTPS URL.
6. From the project folder run the command below. It replaces only this component's entry in the local catalog. Publish the resulting updates.json to the configured HTTPS URL after the package is available. An independent developer may use any HTTPS hosting service.

```text
python sign_update.py /private/path/author.pem --release org.example.demo 1.1.0 https://example.org/demo-1.1.0.zip demo-1.1.0.zip --min-core 3.0.0 --max-core 4.0.0 --feed updates.json
```

The catalog maps each component ID to a release and a Base64 signature. The signed bytes are Python json.dumps(release, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() with the default ASCII escaping. The release includes id, version, api (1), min_core (inclusive), max_core (exclusive), url and sha256 of the entire ZIP. Publish an entry even when the latest version matches the installed one. Maximum feed size 512000 bytes. Maximum archive size 32 MiB both compressed and expanded.

## Host behavior

Settings → Updates lists installed components, including disabled plugins. External checks and automatic installation require separate opt-ins. The registration is bound to the ID, URL and public key. Automatic installation also requires startup checks. The host checks pending packages again at launch. Enabled plugins remain enabled after a verified update. Manual replacement still requires reactivation.

Language packs use ID lang.CODE and store version, update_url and update_key in languages/CODE/core.json. ZIP the JSON catalogs at the root, including core.json. Each file must declare the matching language and component.

Official builds use one pinned FEED in aggiornamenti.py for core, io.github.silentluxray.manga, io.github.silentluxray.media and lang.it. Keep the private key offline. This development build ships without the production URL or key. Use separate versioned ZIPs and one shared catalog. A source core ZIP contains editor.py with its startup hook and application .py modules at the root. Exclude avvia_update.py, tests, SDK, runtime, plugins, languages, profiles, preferences, resources, projects and output. Changes to the stable bootstrap, SDK or runtime need a separate distribution. Frozen executables require a separate installer.

The host stages packages under .updates/pending. Keep .updates private. A backup of replaced files is stored under .updates/backup-*. A failed write restores previous files. If launch stops before the editor signals readiness, the next launch restores the previous files. Backups are retained for manual recovery. Test a launch and rollback on a clean copy before publishing.
