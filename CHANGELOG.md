# Changelog

## 1.0.10
- Lecteur : bouton lecture/pause noir à l'arrêt, jaune avec pulsation pendant la lecture, sans cercle noir après un appui.

## 1.0.9
- Nouveau style « Audook affiné » : cartes « Reprendre l'écoute » avec le temps restant, rangée d'auteurs, jaquettes carrées, lecteur avec le chapitre en titre et le rappel livre · tome · auteur.
- Livres sans jaquette (ou dont la jaquette ne charge pas) : jaquette générée avec le titre et l'auteur.
- Fiche livre : un seul bouton Lire / Reprendre / Pause et un menu « Plus d'actions ».
- Téléphone : barre de navigation en bas avec libellés ; panneau lecteur masqué quand rien ne joue.
- Corrige deux livres locaux au même nom de dossier qui fusionnaient (progression conservée), le scan manuel qui annonçait un échec et les initiales d'auteur invisibles.
- Sécurité : Electron 44.12.2, Content-Security-Policy. Bibliothèque renvoyée en 304 quand rien n'a changé. APK minifié (R8).
- Réglages : retrait des options « Volume par défaut » et « Synchronisation automatique », qui n'avaient aucun effet.

## 1.0.8
- Mises à jour : proposition automatique dans une fenêtre (« Plus tard » = 24 h), progression du téléchargement avec annulation, puis confirmation avant l'installation.
- Windows : l'installeur téléchargé est enfin lancé (il était tué avec le serveur interne à la fermeture de l'appli) ; Audook ne peut plus être lancé deux fois (un second serveur cassait les deux fenêtres).
- Android : reprise du téléchargement après une coupure, notification de progression, APK déjà téléchargé réutilisé, installation relancée seule après l'autorisation « sources inconnues ».

## 1.0.7
- Chargement plus rapide : jaquettes réduites et gardées en cache sur le NAS et dans l'appli (chargées à l'approche de l'écran), liste des livres allégée, page d'un livre affichée sans attendre Audiobookshelf, synchronisation en une requête par bibliothèque et recherches en ligne non refaites.
- Stabilité : délais d'attente sur tous les appels réseau (NAS et appli), 24 fils pour le serveur NAS (`AUDOOK_THREADS`), flux audio libéré dès la déconnexion.
- Android : Wi-Fi maintenu écran éteint, tampon plus grand et reprise automatique de la lecture après une coupure réseau.
- Résumés et biographies : le HTML venant d'Audiobookshelf est affiché mis en forme au lieu des balises brutes.

## 1.0.6
- Chapitres intégrés aux fichiers m4b : lus par le scanner local et depuis Audiobookshelf (livres en un seul fichier), affichés et navigables sur PC, Chromecast et Android. Relancer un scan de la bibliothèque pour les livres déjà présents ; la progression et les marque-pages sont recalés automatiquement.

## 1.0.5
- Corrige le démarrage de l'application Windows : en 1.0.4, le serveur intégré ne se lançait pas (« Serveur non disponible »), car le module `cryptography` n'était pas embarqué dans l'exécutable.
- Le script de build vérifie maintenant les modules Python nécessaires et teste le démarrage du backend compilé (`/health`) avant de produire l'installeur.

## 1.0.4
- Numéro de version affiché dans Réglages (source unique : `package.json`).
- Mises à jour automatiques (Windows et Android) : vérification au démarrage et bouton « Rechercher une mise à jour » dans Réglages. Le manifeste du dépôt est signé (Ed25519) et chaque fichier téléchargé est vérifié par SHA-256 avant installation ; l'installation demande toujours une confirmation.
- Le NAS (Docker) signale qu'une mise à jour existe mais se met à jour à la main.

## 1.0.3
- Version initiale suivie.
