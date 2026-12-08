<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>Anonymisez dossiers et documents en un clic — 100% hors ligne, sans jamais toucher aux originaux et réversible.</strong></p>

  <p>
    <a href="./README.md">简体中文</a> ·
    <a href="./README.en.md">English</a> ·
    <a href="./README.ja.md">日本語</a> ·
    <a href="./README.ko.md">한국어</a> ·
    <a href="./README.es.md">Español</a> ·
    <strong>Français</strong>
  </p>
</div>

---

## À quoi sert Folder Cloak ?

Vous souhaitez envoyer des contrats, tableaux Excel ou dossiers complets à une **IA** ou à un **partenaire externe** sans divulguer de noms d'entreprises, de clients ou de projets confidentiels ?

Glissez simplement votre dossier dans **Folder Cloak**, indiquez les mots à masquer (ex. `Société Dupont → Client A`) et lancez le traitement. En quelques secondes, **les noms de dossiers, les noms de fichiers, le contenu des documents et les métadonnées d'auteur** sont automatiquement anonymisés.

## Pourquoi est-ce sûr ?

- **100% hors ligne** : Tout s'exécute localement sur votre Mac ou PC Windows. Aucune donnée n'est envoyée sur internet.
- **Originaux intacts** : Le logiciel crée toujours une copie (`<dossier>_masked`) et ne modifie jamais votre dossier source.
- **Aperçu avant exécution (Dry-Run)** : Vérifiez chaque correspondance, formule Excel ou PDF scanné, et décochez les éléments que vous souhaitez ignorer.
- **Restauration en un clic** : Un fichier `cloak_map.json` est généré automatiquement pour restaurer les noms d'origine et les contenus Office/texte réversibles à tout moment.

## Formats pris en charge

- **Tous les noms de dossiers et fichiers** : Fonctionne sur toutes les extensions, avec un mode anonyme optionnel (`File_001`, `Dir_001`).
- **Word (`.docx`)** : Paragraphes, tableaux, en-têtes, pieds de page et zones de texte **en conservant la mise en forme**.
- **Excel (`.xlsx` / `.xlsm`)** : Cellules texte et noms d'onglets, **protection automatique des formules `=`** et conservation des macros `.xlsm`.
- **PowerPoint (`.pptx`)** : Zones de texte, tableaux, formes groupées et **notes du présentateur**.
- **PDF (`.pdf`)** : **Caviardage physique réel** (suppression définitive du texte sous-jacent, impossible à copier ou rechercher) et alerte sur les pages scannées.
- **Texte brut** : `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc.
- **Ancien Office & WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)** : Conversion automatique des copies vers les formats modernes avant anonymisation (via LibreOffice, `textutil` sur macOS ou Office / WPS COM sur Windows).

## Démarrage rapide en 3 étapes

1. **Téléchargez** : Récupérez l'installeur dans **[Releases](../../releases)** (`.dmg` pour macOS, `.exe` / `.msi` pour Windows).
2. **Glissez le dossier et ajoutez vos règles** : Saisissez vos remplacements (ou importez un fichier CSV/JSON).
3. **Prévisualisez et lancez** : Cliquez sur **Aperçu (Dry-Run)** puis sur **Copier et anonymiser**. Utilisez l'onglet **Restaurer** avec `cloak_map.json` pour revenir en arrière.

## Licence

[MIT License](./LICENSE)
