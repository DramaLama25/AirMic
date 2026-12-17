# Utiliser son téléphone comme micro sous Windows

Le micro USB est en cours de test privé avec AirMic 1.4-dev pour Windows et AirMic 1.2 pour Android. La version publique 1.3 pour Windows ne propose pas cette option. Le micro USB est un périphérique virtuel sur le PC. Le téléphone continue à transmettre le son en Wi-Fi.

Il vous faut Windows 11 x64 et Android 8 ou une version ultérieure. Sur le PC, choisissez la langue en haut de la fenêtre AirMic. Le téléphone utilise la langue du système. À partir d’Android 13, vous pouvez la modifier dans Paramètres → Applications → AirMic → Langue.

AirMic reprend le thème clair ou sombre de chaque appareil. Vous pouvez donc utiliser le thème sombre sur le téléphone et le thème clair sur le PC.

Le fichier EXE pour Windows contient Python et les bibliothèques nécessaires. Vous n’avez rien à installer pour Python et aucune commande à saisir.

## Préparer Windows pour les appels

Passez cette étape si vous utilisez uniquement le flux local dans OBS ou si le client USB/IP est déjà installé. Avant l’installation, créez un point de restauration dans Windows et attendez la fin des transferts de fichiers sur vos supports USB. L’installation redémarre les concentrateurs USB 3.0 racine, ce qui peut déconnecter brièvement les périphériques.

Téléchargez séparément le programme d’installation x64 signé sur la page de [usbip-win2 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1). Exécutez-le en tant qu’administrateur et sélectionnez `Main Files` et `Client`. Redémarrez le PC si Windows vous le demande.

## Associer le téléphone au PC

1. Connectez les deux appareils au même réseau privé de confiance. Lancez `AirMic.exe` sur le PC. Cette version ne porte pas de signature numérique. Autorisez le pare-feu à laisser passer AirMic sur les réseaux privés uniquement.
2. Copiez `AirMic.apk` sur le téléphone par USB et ouvrez le fichier. Si vous autorisez le gestionnaire de fichiers à installer des applications, retirez-lui cette autorisation après l’installation. Vous pouvez aussi cliquer sur **Appli Android** et scanner le code avec l’appareil photo du téléphone. Ce téléchargement temporaire passe par HTTP sans chiffrement. Revenez ensuite au code d’association.
3. Dans AirMic sur le téléphone, touchez **Scanner le QR d’association**. Autorisez l’accès à l’appareil photo, scannez le code et vérifiez l’adresse du PC. Gardez ce code confidentiel.
4. Touchez **Activer le micro** et autorisez son utilisation. Parlez et vérifiez les deux indicateurs. Autorisez les notifications pour accéder aux commandes **Couper** et **Arrêter**. La seconde libère le micro.

## Faire un essai d’appel

À chaque ouverture d’AirMic sur le PC, choisissez **Micro USB AirMic** dans **Sortie audio**. Dans votre application d’appel, sélectionnez `Line (AirMic)` comme micro. Windows ajoute parfois un numéro au nom, par exemple `Line (2- AirMic)`. Gardez votre casque ou vos enceintes habituelles pour l’écoute.

Parlez et observez le niveau du micro dans l’application d’appel. Coupez le micro sur le téléphone, vérifiez que le niveau baisse, puis réactivez-le. Si le micro ne figure pas dans la liste, cliquez sur **Actualiser** dans AirMic et rouvrez la liste des micros dans l’application d’appel.

Pour OBS, aucun pilote supplémentaire n’est nécessaire. Cliquez sur **Copier l’URL du flux local** et collez le lien dans une source média après avoir décoché « Fichier local ».

## Adapter la prise de son

Si le téléphone est posé sur le bureau, essayez **Mains libres** dans **Réglages du micro**. Pour utiliser des écouteurs, connectez-les au téléphone, activez les appels Bluetooth et sélectionnez-les sous **Entrée**. Si l’association échoue, relancez AirMic sur le PC et scannez le nouveau code.

OpenAI Codex a généré le code et les traductions d’AirMic sous supervision humaine. Les traductions n’ont pas encore fait l’objet d’une relecture indépendante par des locuteurs natifs.
