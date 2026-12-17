# Utiliser son téléphone comme micro sous Windows

Il vous faut Windows 11 x64 et Android 8 ou une version ultérieure. Sur le PC, choisissez la langue en haut de la fenêtre AirMic. Le téléphone utilise la langue du système. À partir d’Android 13, vous pouvez la modifier dans Paramètres → Applications → AirMic → Langue.

AirMic reprend le thème clair ou sombre de chaque appareil. Vous pouvez donc utiliser le thème sombre sur le téléphone et le thème clair sur le PC.

Le fichier EXE pour Windows contient Python et les bibliothèques nécessaires. Vous n’avez rien à installer pour Python et aucune commande à saisir.

## Associer le téléphone au PC

1. Connectez les deux appareils au même réseau privé de confiance. Lancez `AirMic.exe` sur le PC. Cette version ne porte pas de signature numérique. Autorisez le pare-feu à laisser passer AirMic sur les réseaux privés uniquement.
2. Copiez `AirMic.apk` sur le téléphone par USB et ouvrez le fichier. Si vous autorisez le gestionnaire de fichiers à installer des applications, retirez-lui cette autorisation après l’installation. Vous pouvez aussi cliquer sur **Appli Android** et scanner le code avec l’appareil photo du téléphone. Ce téléchargement temporaire passe par HTTP sans chiffrement. Revenez ensuite au code d’association.
3. Dans AirMic sur le téléphone, touchez **Scanner le QR d’association**. Autorisez l’accès à l’appareil photo, scannez le code et vérifiez l’adresse du PC. Gardez ce code confidentiel.
4. Touchez **Activer le micro** et autorisez son utilisation. Parlez et vérifiez les deux indicateurs. Autorisez les notifications pour accéder aux commandes **Couper** et **Arrêter**. La seconde libère le micro.

## Faire un essai d’appel

Gardez votre câble audio virtuel si vous en avez un. Sinon, **Configurer le micro** propose [VAC Lite](https://vac.muzychenko.net/en/download.htm). Ce pilote propriétaire est gratuit uniquement pour un usage privé à domicile sans lien avec une activité rémunérée. Vérifiez la sortie audio par défaut après l’installation.

Choisissez **Line 1 (Virtual Audio Cable)** comme **Sortie audio** dans AirMic et comme **micro** dans votre application d’appel. Écoutez votre interlocuteur au casque ou sur vos enceintes. Si les indicateurs bougent mais que le test reste muet, fermez les autres applications qui utilisent le câble et cliquez sur **Actualiser**.

Pour OBS, aucun pilote supplémentaire n’est nécessaire. Cliquez sur **Copier l’URL du flux local** et collez le lien dans une source média après avoir décoché « Fichier local ».

## Adapter la prise de son

Si le téléphone est posé sur le bureau, essayez **Mains libres** dans **Réglages du micro**. Pour utiliser des écouteurs, connectez-les au téléphone, activez les appels Bluetooth et sélectionnez-les sous **Entrée**. Si l’association échoue, relancez AirMic sur le PC et scannez le nouveau code.

OpenAI Codex a généré le code et les traductions d’AirMic sous supervision humaine. Les traductions n’ont pas encore fait l’objet d’une relecture indépendante par des locuteurs natifs.
