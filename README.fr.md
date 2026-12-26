<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>Repérez les données sensibles sur votre appareil, vérifiez les résultats et créez une copie anonymisée.</strong></p>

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

Déposez un fichier ou un dossier dans **Folder Cloak**. Vérifiez les résultats et modifiez les remplacements avant de créer la copie. Si vous choisissez un PDF, les autres fichiers du dossier restent hors du traitement.

La page PDF originale apparaît à droite. Parcourez les occurrences dans les documents, les cellules et les noms de fichiers et dossiers. Vérifiez séparément les objets incorporés et les archives.

## Pourquoi est-ce sûr ?

- **100% hors ligne** : Tout s'exécute localement sur votre Mac ou PC Windows. Aucune donnée n'est envoyée sur internet.
- **Originaux intacts** : Le logiciel crée toujours une copie (`<dossier>_masked`) et ne modifie jamais votre dossier source.
- Les suggestions incertaines restent décochées. Les fichiers décochés sont copiés sans modification. Gardez le fichier séparé `*_cloak_map.json` confidentiel. Il ne permet pas de récupérer le contenu effacé des PDF et des images.
- **Restauration en un clic** : Un fichier `*_cloak_map.json` est généré automatiquement pour restaurer les noms d'origine et les contenus Office/texte réversibles à tout moment.

## Formats pris en charge

- **Tous les noms de dossiers et fichiers** : Fonctionne sur toutes les extensions, avec un mode anonyme optionnel (`File_001`, `Dir_001`).
- **Word (`.docx`)** : Paragraphes, tableaux, en-têtes, pieds de page et zones de texte **en conservant la mise en forme**.
- **Excel (`.xlsx` / `.xlsm`)** : Cellules texte et noms d'onglets, **protection automatique des formules `=`** et conservation des macros `.xlsm`.
- **PowerPoint (`.pptx`)** : Zones de texte, tableaux, formes groupées et **notes du présentateur**.
- **PDF** L’application lit localement le texte, les champs modifiables et les images numérisées, même sur une page mixte. Elle efface le texte et les pixels ciblés. Vérifiez les pages signalées et les pièces jointes avant le partage.
- **Texte brut** : `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc.
- **Ancien Office & WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)** : Conversion automatique des copies vers les formats modernes avant anonymisation (via LibreOffice, `textutil` sur macOS ou Office / WPS COM sur Windows).

## Démarrage rapide en 3 étapes

1. **Téléchargez** : Récupérez l'installeur dans **[Releases](../../releases)** (`.dmg` pour macOS, `.exe` / `.msi` pour Windows).
2. Sélectionnez un fichier ou un dossier et les catégories à détecter. Vous pouvez ajouter des règles manuelles.
3. Choisissez **Analyser et vérifier**, relisez les emplacements et les remplacements, puis cliquez sur **Créer une copie anonymisée**.

## Licence

[MIT License](./LICENSE)
